"""前台窗口：标题 + 进程。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import emit, foreground, idle_seconds


def collect():
    fg = foreground()
    fg["idle_seconds"] = round(idle_seconds(), 1)
    return fg


if __name__ == "__main__":
    emit({"ok": True, "data": collect()})
