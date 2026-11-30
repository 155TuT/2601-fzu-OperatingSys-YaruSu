#!/usr/bin/env python3
"""从标准输入驱动实验程序，用独立的时间戳和物理块指针模型逐次核对。"""
from pathlib import Path
import random
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
BINARY = ROOT / "build" / "paging"
POLICIES = ("lru", "fifo", "clock")
EVENT = re.compile(r"LA=(\d+) page=(\d+) off=(\d+) (HIT|FAULT) block=(\d+) PA=(\d+) evict=(-|\d+)")
EXAMPLE = (ROOT / "examples/references.txt").read_text().splitlines()


def run(args, data):
    return subprocess.run([BINARY, *args], input=data, capture_output=True,
                          text=True, timeout=5)


def reference(policy, size, blocks, nbytes, commands):
    """LRU/FIFO 按时间戳取最小值，CLOCK 用定长块数组上的循环下标。"""
    frames = [None] * blocks
    bits = [0] * blocks
    loaded, touched = {}, {}
    hand = hits = faults = evictions = denied = 0
    count = (nbytes + size - 1) // size
    output = []
    for tick, command in enumerate(commands):
        s = str(command).strip()
        if s == "q":
            break
        if s == "state":
            output.append("page block P A")
            mapping = {p: b for b, p in enumerate(frames) if p is not None}
            for p in range(count):
                b = mapping.get(p, -1)
                output.append(f"{p:4} {b:5} {int(b >= 0)} {bits[b] if b >= 0 else 0}")
            bitmap = "".join("0" if p is None else "1" for p in frames)
            output.append("bitmap (block 0 first): " + bitmap)
            if policy == "clock":
                ring = frames[hand:] + frames[:hand]
                queue = [p for p in reversed(ring) if p is not None]
            else:
                order = touched if policy == "lru" else loaded
                queue = sorted(mapping, key=order.get, reverse=True)
            output.append("queue (head to tail):" + "".join(f" {p}" for p in queue))
            if policy == "clock" and mapping:
                output.append(f"clock hand: block {hand}")
            continue
        if not re.fullmatch(r"[+-]?[0-9]+", s) or not -(2**31) <= int(s) < 2**31:
            output.append("Expected a decimal address, state, or q.")
            continue
        addr = int(s)
        if not 0 <= addr < nbytes:
            denied += 1
            output.append(f"LA={addr} DENIED (valid 0..{nbytes - 1})")
            continue
        page, off = divmod(addr, size)
        victim = "-"
        if page in frames:
            b = frames.index(page)
            bits[b] = 1
            hits += 1
            event = "HIT"
        else:
            event = "FAULT"
            faults += 1
            if None in frames:
                b = frames.index(None)
            else:
                if policy == "clock":
                    while bits[hand]:
                        bits[hand] = 0
                        hand = (hand + 1) % blocks
                    b = hand
                    hand = (hand + 1) % blocks
                else:
                    order = touched if policy == "lru" else loaded
                    b = min(range(blocks), key=lambda index: order[frames[index]])
                evictions += 1
                victim = str(frames[b])
            frames[b], bits[b], loaded[page] = page, 0, tick
        touched[page] = tick
        output.append(f"LA={addr} page={page} off={off} {event} block={b} PA={b*size+off} evict={victim}")
    output.append(f"Summary {policy.upper()}: hits={hits} faults={faults} evictions={evictions} denied={denied}")
    return output


def check(policy, size, blocks, nbytes, commands):
    args = [] if policy is None else [policy]
    policy = policy or "lru"
    data = "\n".join(map(str, [size, blocks, nbytes, *commands])) + "\n"
    result = run(args, data)
    assert (result.returncode, result.stderr) == (0, ""), result
    setup = [f"Policy={policy.upper()} page_size={size} blocks={blocks} bytes={nbytes} "
             f"pages={(nbytes + size - 1) // size}", "Enter a logical address, state, or q:"]
    expected = ["Page size (bytes):", "Number of physical blocks:", "Process size (bytes):",
                *setup, *reference(policy, size, blocks, nbytes, commands)]
    assert result.stdout.splitlines() == expected, (policy, data, result.stdout, expected)
    return [match for line in result.stdout.splitlines() if (match := EVENT.fullmatch(line))]


def example(policy):
    return check(policy, *map(int, EXAMPLE[:3]), EXAMPLE[3:])


def victims(events):
    return [int(e[7]) for e in events if e[7] != "-"]


def check_example(policy, expected_victims):
    events = example(policy)
    assert victims(events) == expected_victims


def compare():
    # 表中每个值取自本次实际运行；reference 只负责核对。
    runs = [example(policy) for policy in POLICIES]
    print(f"Page size={EXAMPLE[0]} B   blocks={EXAMPLE[1]}   process={EXAMPLE[2]} B")
    print("H = hit   F = free block   F/n = evicted page n")
    print("step   LA  page     LRU    FIFO   CLOCK")
    for i, events in enumerate(zip(*runs), 1):
        cells = []
        for e in events:
            cell = "H" if e[4] == "HIT" else "F"
            cells.append(cell if e[7] == "-" else f"F/{e[7]}")
        print(f"{i:4} {events[0][1]:>4} {events[0][2]:>5}" + "".join(f"{c:>8}" for c in cells))
    for policy, events in zip(POLICIES, runs):
        n = sum(e[4] == "FAULT" for e in events)
        print(f"{policy.upper():5}  hits={len(events)-n}  faults={n}  victims=" +
              ",".join(map(str, victims(events))))


def all_modes(size, blocks, nbytes, commands):
    for policy in POLICIES:
        check(policy, size, blocks, nbytes, commands)


def invalid_setup():
    for args, data in [([], "0\n"), ([], "bad\n"), ([], "8\n-1\n"),
                       ([], "8\n3\n0\n"), ([], "8\n3\n"), ([], "1073741824\n3\n"),
                       ([], "1\n1048577\n"), ([], "1\n1\n1048577\n"),
                       (["other"], ""), (["lru", "fifo"], "")]:
        result = run(args, data)
        assert result.returncode != 0 and result.stderr and "Summary" not in result.stdout


def varied_traces():
    rng = random.Random(314159)
    for blocks in (1, 2, 3, 8):
        commands = []
        for _ in range(12):
            commands.extend(rng.randrange(-1, 56) for _ in range(8))
            commands.append("state")
        all_modes(5, blocks, 53, commands)


def verify():
    checks = [
        ("default LRU, empty table and physical address zero",
         lambda: check(None, 8, 3, 24, ["state", 0, 3, "state"])),
        ("partial last page, denied accesses preserve state",
         lambda: all_modes(16, 3, 50, [49, "state", -1, 50, 63, "state"])),
        ("non-power-of-two page size and offsets",
         lambda: all_modes(10, 2, 22, [9, 10, 19, 20, 21, 22, "state"])),
        ("one frame, repeated hits and replacement",
         lambda: all_modes(1, 1, 4, [0, 0, 1, 0, 0, 3, 1, "state"])),
        ("LRU refreshes recency on hits", lambda: check_example("lru", [1, 0])),
        ("FIFO keeps arrival order on hits", lambda: check_example("fifo", [0, 1, 2, 3])),
        ("CLOCK skips referenced pages and wraps a full turn",
         lambda: check_example("clock", [1, 2, 0])),
        ("bitmap crosses a byte boundary and stays full on reuse",
         lambda: all_modes(1, 10, 14, [*range(9), "state", 9, 10, 11, 12, 13, "state"])),
        ("largest int physical address",
         lambda: check("lru", 2**30, 2, 2**31-1, [2**30, 2**30-1, "state"])),
        ("invalid setup, arithmetic limits and policy names", invalid_setup),
        ("malformed input, EOF and q",
         lambda: all_modes(4, 2, 12, ["", "12x", "5.5", "2147483648", "  +03 ", "q", 10])),
        ("lecture reference string with three blocks",
         lambda: all_modes(1, 3, 8, [0, 3, 2, 3, 1, 2, 3, 4, 7, 6, 4, 3, 5, 6, "state"])),
        ("seeded traces match an independent model", varied_traces),
    ]
    for label, case in checks:
        case()
        print("PASS  " + label)
    print(f"All {len(checks)} checks passed.")


if __name__ == "__main__":
    if sys.argv[1:] == ["--compare"]:
        compare()
    elif sys.argv[1:]:
        sys.exit("Usage: verify.py [--compare]")
    else:
        verify()
