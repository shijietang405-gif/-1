"""UserAssist：程序启动次数与最后运行时间（ROT13 名称 + FILETIME）。"""
import sys
import time
import winreg
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import emit

KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\UserAssist"


def _rot13(s: str) -> str:
    out = []
    for ch in s:
        c = ord(ch)
        if 97 <= c <= 122:
            out.append(chr((c - 97 + 13) % 26 + 97))
        elif 65 <= c <= 90:
            out.append(chr((c - 65 + 13) % 26 + 65))
        else:
            out.append(ch)
    return "".join(out)


def _filetime(values: bytes) -> float:
    if len(values) < 68:
        return 0.0
    ft = int.from_bytes(values[60:68], "little", signed=False)
    if ft == 0:
        return 0.0
    return ft / 10_000_000 - 11644473600


def collect(window_hours=2.0):
    since = time.time() - window_hours * 3600
    rows = []
    try:
        parent = winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY)
    except OSError as e:
        return {"ok": False, "error": str(e), "data": []}
    with parent:
        i = 0
        while True:
            try:
                sub_name = winreg.EnumKey(parent, i)
            except OSError:
                break
            i += 1
            try:
                with winreg.OpenKey(parent, sub_name + r"\Count") as ck:
                    n = 0
                    while True:
                        try:
                            name, values, _ = winreg.EnumValue(ck, n)
                        except OSError:
                            break
                        n += 1
                        if not isinstance(values, bytes):
                            continue
                        ts = _filetime(values)
                        if ts <= 0:
                            continue
                        runs = int.from_bytes(values[4:8], "little") if len(values) >= 8 else 0
                        rows.append({"ts": ts, "time": time.strftime("%H:%M", time.localtime(ts)),
                                     "runs": runs, "name": _rot13(name)})
            except OSError:
                continue
    rows = [r for r in rows if r["ts"] >= since]
    rows.sort(key=lambda r: r["ts"], reverse=True)
    return {"ok": True, "window_hours": window_hours, "data": rows[:60]}


if __name__ == "__main__":
    hours = float(sys.argv[1]) if len(sys.argv) > 1 else 2.0
    emit(collect(hours))
