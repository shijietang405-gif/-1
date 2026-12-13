"""浏览器历史：复制 History + WAL + SHM 后只读查询，避免漏掉未合并记录。"""
import os
import shutil
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BASE, chrome_time_to_unix, emit, load_config

BROWSER_ROOTS = {
    "edge": Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/Edge/User Data",
    "chrome": Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/User Data",
}


def _profiles(root: Path):
    if not root.is_dir():
        return []
    return [p for p in root.iterdir() if p.is_dir() and (p / "History").is_file()]


def _query(profile: Path, since: float, limit: int):
    tmp_root = BASE / "data" / "tmp"
    tmp_root.mkdir(parents=True, exist_ok=True)
    tmp = tmp_root / f"hist_{os.getpid()}_{int(time.time() * 1000)}"
    tmp.mkdir(parents=True, exist_ok=True)
    try:
        for name in ("History", "History-wal", "History-shm"):
            src = profile / name
            if src.exists():
                shutil.copy2(src, tmp / name)
        db = tmp / "History"
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            rows = con.execute(
                """SELECT u.title, u.url, v.visit_time FROM visits v
                   JOIN urls u ON u.id = v.url WHERE v.visit_time > 0
                   ORDER BY v.visit_time DESC LIMIT ?""", (limit,)).fetchall()
        finally:
            con.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    out = []
    for title, url, vt in rows:
        ts = chrome_time_to_unix(vt)
        if ts >= since:
            out.append({"time": time.strftime("%H:%M", time.localtime(ts)), "ts": ts,
                        "title": (title or "")[:120], "url": (url or "")[:200]})
    return out


def collect(window_hours=2.0, limit=120):
    cfg = load_config()
    since = time.time() - window_hours * 3600
    found, sources = [], []
    for btype in cfg.get("browser_types", ["edge", "chrome"]):
        root = BROWSER_ROOTS.get(btype)
        if not root:
            continue
        for prof in _profiles(root):
            try:
                items = _query(prof, since, limit)
            except Exception as e:
                sources.append({"browser": btype, "profile": prof.name, "error": str(e)})
                continue
            if items:
                sources.append({"browser": btype, "profile": prof.name, "count": len(items)})
                for it in items:
                    it["browser"] = btype
                    it["profile"] = prof.name
                found.extend(items)
    found.sort(key=lambda x: x["ts"], reverse=True)
    ok = bool(found) or not sources
    return {"ok": ok, "window_hours": window_hours, "sources": sources,
            "data": found[:limit]}


if __name__ == "__main__":
    hours = float(sys.argv[1]) if len(sys.argv) > 1 else 2.0
    emit(collect(hours))
