"""桌面 .lnk 修改时间（B 级辅助源）。"""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import emit


def collect(window_hours=2.0):
    since = time.time() - window_hours * 3600
    dirs = [Path(os.environ.get("USERPROFILE", "")) / "Desktop",
            Path("C:/Users/Public/Desktop")]
    rows = []
    for d in dirs:
        if not d.is_dir():
            continue
        for f in d.glob("*.lnk"):
            try:
                mtime = f.stat().st_mtime
            except OSError:
                continue
            if mtime >= since:
                rows.append({"time": time.strftime("%H:%M", time.localtime(mtime)),
                             "ts": mtime, "name": f.stem})
    rows.sort(key=lambda r: r["ts"], reverse=True)
    return {"ok": True, "data": rows[:30]}


if __name__ == "__main__":
    hours = float(sys.argv[1]) if len(sys.argv) > 1 else 2.0
    emit(collect(hours))
