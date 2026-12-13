"""共享工具：配置、空闲时长、前台窗口、日志。全部标准库，无第三方依赖。"""
import ctypes
import ctypes.wintypes as wt
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
CONFIG_FILE = BASE / "config.json"
LOCAL_FILE = BASE / "config.local.json"
DATA = BASE / "data"
LOGS = DATA / "logs"

kernel32 = ctypes.windll.kernel32
user32 = ctypes.windll.user32


def load_config():
    cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    if LOCAL_FILE.exists():
        try:
            cfg.update(json.loads(LOCAL_FILE.read_text(encoding="utf-8")))
        except Exception:
            pass
    return cfg


def ensure_dirs():
    LOGS.mkdir(parents=True, exist_ok=True)


class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.UINT), ("dwTime", wt.DWORD)]


def idle_seconds() -> float:
    lii = _LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(_LASTINPUTINFO)
    if not user32.GetLastInputInfo(ctypes.byref(lii)):
        return 0.0
    tick = kernel32.GetTickCount()
    return ((tick - lii.dwTime) & 0xFFFFFFFF) / 1000.0


def _process_name(pid: int) -> str:
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wt.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value)
    finally:
        kernel32.CloseHandle(h)
    return ""


def foreground() -> dict:
    hwnd = user32.GetForegroundWindow()
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buf, 512)
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return {"hwnd": int(hwnd), "pid": int(pid.value), "process": _process_name(pid.value),
            "title": buf.value.strip()}


def now_ts() -> float:
    return time.time()


def iso(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


def log_event(kind: str, **fields):
    ensure_dirs()
    rec = {"kind": kind, "ts": now_ts(), "time": iso(now_ts())}
    rec.update(fields)
    path = LOGS / f"{datetime.now():%Y-%m-%d}.jsonl"
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def write_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def chrome_time_to_unix(us: int) -> float:
    """Chromium 时间：1601-01-01 起的微秒数。"""
    return us / 1_000_000 - 11644473600


def emit(obj):
    """供各 collect_*.py 统一输出 JSON。"""
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(obj, ensure_ascii=False, default=str))
