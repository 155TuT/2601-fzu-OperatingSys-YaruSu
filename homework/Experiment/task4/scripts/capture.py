#!/usr/bin/env python3
"""在白底 xterm 中执行 Bash 会话，保存窗口像素及同一会话的文本记录。"""
import errno
import os
from pathlib import Path
import subprocess
import tempfile
import time

from PIL import Image
from Xlib import X
from Xlib.display import Display

ROOT = Path(__file__).resolve().parents[1]
PROMPT = "$ "
CASES = {
    "01-build": (108, 10, [("uname -smr", PROMPT), ("gcc -dumpfullversion", PROMPT),
                          ("make -B", PROMPT)]),
    "02-relocate": (60, 33, [("./build/paging", "Page size (bytes):"),
                              ("16", "Number of physical blocks:"), ("3", "Process size (bytes):"),
                              ("50", "Enter a logical address, state, or q:"),
                              ("35", "PA=3 evict=-"), ("38", "PA=6 evict=-"),
                              ("49", "PA=17 evict=-"), ("50", "DENIED (valid 0..49)"),
                              ("-1", "DENIED (valid 0..49)"), ("state", "queue (head to tail): 3 2"),
                              ("q", PROMPT)]),
    "03-check": (65, 18, [("make check", PROMPT)]),
    "04-compare": (54, 19, [("python3 scripts/verify.py --compare", PROMPT)]),
    "05-clock": (78, 22, [("./build/paging clock < examples/references.txt | sed -n '/^page block/,$p'",
                           PROMPT)]),
}


def open_input(pipe, proc):
    deadline = time.monotonic() + 10
    while proc.poll() is None and time.monotonic() < deadline:
        try:
            return os.fdopen(os.open(pipe, os.O_WRONLY | os.O_NONBLOCK), "wb", buffering=0)
        except OSError as error:
            if error.errno != errno.ENXIO:
                raise
            time.sleep(.05)
    raise RuntimeError("xterm did not open its input")


def wait_for(log, start, marker, proc):
    deadline = time.monotonic() + 20
    while proc.poll() is None and time.monotonic() < deadline:
        if log.exists():
            # script 的首行为会话元数据，其后是 Bash 实际显示的命令和回显。
            text = log.read_bytes().partition(b"\n")[2].replace(b"\r", b"").decode()
            if marker in text[start:]:
                return text
        time.sleep(.03)
    raise RuntimeError(f"terminal output did not reach {marker!r}")


def save_window(display, title, path):
    candidates = [display.screen().root]
    while candidates:
        window = candidates.pop()
        if window.get_wm_name() == title:
            time.sleep(.2)
            g = window.get_geometry()
            pixels = window.get_image(0, 0, g.width, g.height, X.ZPixmap, 0xffffffff)
            Image.frombytes("RGB", (g.width, g.height), pixels.data, "raw", "BGRX").save(path)
            return
        candidates.extend(window.query_tree().children)
    raise RuntimeError(f"xterm window missing: {title}")


def capture(display, name, cols, rows, steps):
    with tempfile.TemporaryDirectory(prefix="ex4-terminal-") as directory:
        work = Path(directory)
        pipe, log = work / "input", work / "transcript"
        os.mkfifo(pipe)
        title = f"OS EX4 {name} {os.getpid()}"
        shell = "env PS1='$ ' TERM=dumb HISTFILE=/dev/null bash --noprofile --norc -i"
        driver = 'exec script -qef --echo always -c "$1" "$2" < "$3"'
        cmd = ["xterm", "-title", title, "-bg", "white", "-fg", "black", "+sb",
               "-fa", "DejaVu Sans Mono", "-fs", "13", "-b", "12",
               "-geometry", f"{cols}x{rows}+10+10", "-e", "sh", "-c", driver,
               "capture", shell, str(log), str(pipe)]
        with subprocess.Popen(cmd, cwd=ROOT) as proc:
            try:
                with open_input(pipe, proc) as keys:
                    text = wait_for(log, 0, PROMPT, proc)
                    for command, marker in steps:
                        keys.write((command + "\n").encode())
                        text = wait_for(log, len(text), marker, proc)
                    save_window(display, title, ROOT / "screenshots" / (name + ".png"))
                    (ROOT / "logs" / (name + ".txt")).write_text(text.rstrip() + "\n")
                    keys.write(b"exit\n")
                if proc.wait(timeout=5) != 0:
                    raise RuntimeError(f"{name} exited with an error")
            finally:
                if proc.poll() is None:
                    proc.terminate()


if __name__ == "__main__":
    (ROOT / "logs").mkdir(exist_ok=True)
    (ROOT / "screenshots").mkdir(exist_ok=True)
    display = Display()
    try:
        for name, (cols, rows, steps) in CASES.items():
            capture(display, name, cols, rows, steps)
    finally:
        display.close()
