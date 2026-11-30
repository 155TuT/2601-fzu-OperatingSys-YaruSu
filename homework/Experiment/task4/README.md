# 操作系统实验四

实验四模拟请求分页内存管理。单篇沿用课程要求第 5 页的模板，四次实验合订稿按实验编号另起一页。实验四位于合订稿第 13—15 页。[实验四 Word 报告](052403137_王智壹_OSEX4.docx) · [四次实验合订稿](052403137_王智壹_OSEX1234.docx) · [可编辑 Markdown 正文](report.md)

## 编译与运行

在本目录执行以下命令。默认算法为 LRU，也可以在启动时选择 `fifo` 或 `clock`。[C 源码](src/paging.c)

```sh
make
./build/paging
```

先逐行输入页大小、物理块数和进程大小，页大小和进程大小均以字节为单位。随后每行输入一个十进制逻辑地址。输入 `state` 查看页表、位示图和驻留页队列，CLOCK 还显示下一候选块。输入 `q` 或结束标准输入后，程序输出本轮的命中、缺页、置换和越界次数。

报告示例采用 16 字节的页、3 个物理块和 50 字节的进程，合法逻辑地址为 0～49。程序使用 C 的 `int` 表示地址，初始化时检查最高物理地址。页表和物理块表各支持 1～1,048,576 项。

## 重现实验结果

以下三次运行读取同一份[示例输入](examples/references.txt)。其中的两条 `state` 用于查看第 9 次访问前后的状态。

```sh
./build/paging lru   < examples/references.txt
./build/paging fifo  < examples/references.txt
./build/paging clock < examples/references.txt
python3 scripts/verify.py --compare
make check
```

| 算法 | 命中 | 缺页 | 依次换出的页号 |
| --- | --- | --- | --- |
| LRU | 5 | 5 | 1、0 |
| FIFO | 3 | 7 | 0、1、2、3 |
| CLOCK | 4 | 6 | 1、2、0 |

首次调入空闲块也计一次缺页。对这 10 次有效访问，每种算法的命中数与缺页数之和均为 10。[逐步对照记录](logs/04-compare.txt)

| 实验内容 | 白底终端截图 | 原始终端记录 |
| --- | --- | --- |
| 查看版本、严格编译 | [图 2](screenshots/01-build.png) | [编译记录](logs/01-build.txt) |
| 地址重定位和末页越界 | [图 3](screenshots/02-relocate.png) | [交互记录](logs/02-relocate.txt) |
| 13 项自动检查 | [图 4](screenshots/03-check.png) | [检查结果](logs/03-check.txt) |
| 三种算法逐次比较 | [图 5](screenshots/04-compare.png) | [比较结果](logs/04-compare.txt) |
| CLOCK 扫描一圈 | [图 6](screenshots/05-clock.png) | [页表与指针](logs/05-clock.txt) |

## 截图和报告

在有 X11 显示的 Linux 环境中，用 `python3 scripts/capture.py` 可重新录制五个白底 xterm 会话。脚本使用 xterm、util-linux 的 script、Pillow 和 python-xlib。编辑 `report.md` 后，运行 `python3 scripts/build_report.py` 即可用 python-docx 生成单篇与合订稿。合订稿读取现有的实验一、二 Word 和实验三 Word，沿用其中的正文和插图。

实验步骤见[《计算机操作系统实验要求》第 5 页](../task-requirement/计算机操作系统实验要求.docx)和[《计算机操作系统上机作业》第 16—23 页](../task-requirement/计算机操作系统上机作业.pptx)。P、A 的取值及二次机会算法的处理顺序见[《存储管理》课件第 46—55 页](../../../ppt/5_MemoryManagement.pdf)。
