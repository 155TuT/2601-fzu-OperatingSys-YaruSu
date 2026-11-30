#include <ctype.h>
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct Page {
    int pNo, bNo;
    bool P, A;                 /* P=1 表示驻留，A 记录调入或上次清位后的再次访问。 */
} Page;

typedef struct PCB {
    Page *pHead;
    int pCount, bytes;         /* bytes 给出末页内的实际边界。 */
} PCB;

typedef struct PQNode {
    Page *page;
    struct PQNode *pre, *next;
} PQNode;

enum Policy { LRU, FIFO, CLOCK };
enum { MAX_ENTRIES = 1024 * 1024 };   /* 页表与物理块表各最多 2^20 项。 */
static const char *const names[] = {"LRU", "FIFO", "CLOCK"};
static enum Policy policy = LRU;
static int pSize, bCount;
static PQNode *pqHead, *pqTail;
static unsigned char *bmp;

static PCB process;
static PQNode *nodes;          /* nodes[b] 即块 b 的驻留页结点，命中时可直接定位。 */
static int freeCursor, victim;
static unsigned long hits, faults, evictions, denied;
static char *line;
static size_t lineCapacity;

static void finish(void)
{
    free(line);
    free(process.pHead);
    free(nodes);
    free(bmp);
}

static void fail(const char *message)
{
    fprintf(stderr, "%s\n", message);
    exit(EXIT_FAILURE);
}

static void *array(size_t count, size_t size)
{
    void *p = calloc(count, size);
    if (!p)
        fail("Could not allocate the simulation tables.");
    return p;
}

static char *read_line(void)
{
    ssize_t n = getline(&line, &lineCapacity, stdin);
    if (n < 0) {
        if (ferror(stdin))
            fail("Could not read standard input.");
        return NULL;
    }
    while (n > 0 && isspace((unsigned char)line[n - 1]))
        line[--n] = '\0';
    char *s = line;
    while (isspace((unsigned char)*s))
        ++s;
    return s;
}

static bool parse_int(const char *s, int *result)
{
    if (!s || *s == '\0')
        return false;
    char *end;
    errno = 0;
    long n = strtol(s, &end, 10);
    if (errno || *end != '\0' || n < INT_MIN || n > INT_MAX)
        return false;
    *result = (int)n;
    return true;
}

static int read_positive(const char *prompt)
{
    int value;
    puts(prompt);
    if (!parse_int(read_line(), &value) || value <= 0)
        fail("Expected a positive decimal integer.");
    return value;
}

static void SysInit(void)
{
    pSize = read_positive("Page size (bytes):");
    bCount = read_positive("Number of physical blocks:");
    if (bCount > MAX_ENTRIES)
        fail("Physical block count exceeds 1048576.");
    if ((int64_t)pSize * bCount - 1 > INT_MAX)
        fail("Highest physical address exceeds INT_MAX.");
    bmp = array(((size_t)bCount + CHAR_BIT - 1) / CHAR_BIT, sizeof *bmp);
    nodes = array((size_t)bCount, sizeof *nodes);
    pqHead = pqTail = NULL;
}

static PCB *NewProc(void)
{
    process.bytes = read_positive("Process size (bytes):");
    process.pCount = 1 + (process.bytes - 1) / pSize;
    if (process.pCount > MAX_ENTRIES)
        fail("Page table length exceeds 1048576.");
    process.pHead = array((size_t)process.pCount, sizeof *process.pHead);
    for (int i = 0; i < process.pCount; ++i)
        process.pHead[i] = (Page){.pNo = i, .bNo = -1};
    return &process;
}

/* 队首接收新结点。摘下尾结点后，前一个结点成为新队尾。 */
static void InsertNode(PQNode *node)
{
    node->pre = NULL;
    node->next = pqHead;
    if (pqHead)
        pqHead->pre = node;
    else
        pqTail = node;
    pqHead = node;
}

static void RemoveNode(PQNode *node)
{
    if (node->pre)
        node->pre->next = node->next;
    else
        pqHead = node->next;
    if (node->next)
        node->next->pre = node->pre;
    else
        pqTail = node->pre;
    node->pre = node->next = NULL;
}

static int claim_free_block(void)
{
    /* 置换直接复用原块；分配新块时接着上次的位置扫描位示图。 */
    while (freeCursor < bCount) {
        int b = freeCursor++;
        unsigned char mask = (unsigned char)(1u << (b % CHAR_BIT));
        if ((bmp[b / CHAR_BIT] & mask) == 0) {
            bmp[b / CHAR_BIT] |= mask;
            return b;
        }
    }
    return -1;
}

static void LackPage(Page *page)
{
    int b = claim_free_block();
    victim = -1;
    if (b < 0) {
        /* CLOCK 的队尾就是指针。清 A 后转到队首，下一候选自然成为队尾。 */
        while (policy == CLOCK && pqTail->page->A) {
            PQNode *candidate = pqTail;
            candidate->page->A = false;
            RemoveNode(candidate);
            InsertNode(candidate);
        }
        Page *old = pqTail->page;
        b = old->bNo;
        victim = old->pNo;
        RemoveNode(pqTail);
        old->P = old->A = false;
        old->bNo = -1;
        ++evictions;
    }
    page->bNo = b;
    page->P = true;
    page->A = false;            /* 按课程讲义，调入时清零，再次命中时置 1。 */
    nodes[b].page = page;
    InsertNode(&nodes[b]);
    ++faults;
}

static void NonLackPage(Page *page)
{
    PQNode *node = &nodes[page->bNo];
    if (policy == LRU && node != pqHead) {
        RemoveNode(node);
        InsertNode(node);
    }
    ++hits;
}

static int Relocate(PCB *p, int logAddr)
{
    if (logAddr < 0 || logAddr >= p->bytes)
        return -1;
    Page *page = &p->pHead[logAddr / pSize];
    if (page->P) {
        page->A = true;
        NonLackPage(page);
    } else {
        LackPage(page);
    }
    return page->bNo * pSize + logAddr % pSize;
}

static void show_state(const PCB *p)
{
    puts("page block P A");
    for (int i = 0; i < p->pCount; ++i) {
        const Page *page = &p->pHead[i];
        printf("%4d %5d %d %d\n", page->pNo, page->bNo, page->P, page->A);
    }
    printf("bitmap (block 0 first): ");
    for (int b = 0; b < bCount; ++b)
        putchar('0' + ((bmp[b / CHAR_BIT] >> (b % CHAR_BIT)) & 1));
    printf("\nqueue (head to tail):");
    for (PQNode *node = pqHead; node; node = node->next)
        printf(" %d", node->page->pNo);
    putchar('\n');
    if (policy == CLOCK && pqTail)
        printf("clock hand: block %d\n", pqTail->page->bNo);
}

static void Access(PCB *p)
{
    printf("Policy=%s page_size=%d blocks=%d bytes=%d pages=%d\n",
           names[policy], pSize, bCount, p->bytes, p->pCount);
    puts("Enter a logical address, state, or q:");
    char *s;
    while ((s = read_line()) != NULL && strcmp(s, "q") != 0) {
        if (strcmp(s, "state") == 0) {
            show_state(p);
            continue;
        }
        int addr;
        if (!parse_int(s, &addr)) {
            puts("Expected a decimal address, state, or q.");
            continue;
        }
        unsigned long before = faults;
        int phyAddr = Relocate(p, addr);
        if (phyAddr < 0) {
            ++denied;
            printf("LA=%d DENIED (valid 0..%d)\n", addr, p->bytes - 1);
            continue;
        }
        bool fault = faults != before;
        printf("LA=%d page=%d off=%d %s block=%d PA=%d evict=",
               addr, addr / pSize, addr % pSize, fault ? "FAULT" : "HIT",
               phyAddr / pSize, phyAddr);
        if (fault && victim >= 0)
            printf("%d\n", victim);
        else
            puts("-");
    }
    printf("Summary %s: hits=%lu faults=%lu evictions=%lu denied=%lu\n",
           names[policy], hits, faults, evictions, denied);
}

int main(int argc, char **argv)
{
    if (argc == 2 && strcmp(argv[1], "fifo") == 0)
        policy = FIFO;
    else if (argc == 2 && strcmp(argv[1], "clock") == 0)
        policy = CLOCK;
    else if (argc != 1 && (argc != 2 || strcmp(argv[1], "lru") != 0)) {
        fprintf(stderr, "Usage: %s [lru|fifo|clock]\n", argv[0]);
        return EXIT_FAILURE;
    }
    if (atexit(finish) != 0)
        fail("Could not register cleanup.");
    setvbuf(stdout, NULL, _IOLBF, 0);
    SysInit();
    PCB *p = NewProc();
    Access(p);
    return EXIT_SUCCESS;
}
