"""AI 会话：按工具分离 adapter，只取最近消息的元数据与摘要。"""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import emit

HOME = Path(os.environ.get("USERPROFILE", ""))


def _recent_files(root: Path, since: float, limit=8):
    if not root.is_dir():
        return []
    found = []
    for p in root.rglob("*"):
        try:
            if p.is_file() and p.stat().st_mtime >= since:
                found.append((p.stat().st_mtime, p))
        except OSError:
            continue
    found.sort(reverse=True)
    return [p for _, p in found[:limit]]


def _adapter_dsh(since):
    out = []
    for f in _recent_files(HOME / ".dsh" / "sessions", since):
        try:
            from compression import zstd
            raw = zstd.decompress(f.read_bytes()).decode("utf-8", "replace")
        except Exception:
            continue
        msgs = 0
        for line in raw.splitlines()[-80:]:
            try:
                if json.loads(line).get("type") == "assistant/message":
                    msgs += 1
            except Exception:
                pass
        out.append({"tool": "dsh", "session": f.parent.name, "ts": f.stat().st_mtime,
                    "messages": msgs})
    return out


def _adapter_codex(since):
    out = []
    for f in _recent_files(HOME / ".codex" / "sessions", since):
        last_user = ""
        try:
            for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    o = json.loads(line)
                except Exception:
                    continue
                p = o.get("payload") or {}
                if o.get("type") == "event_msg" and p.get("type") == "user_message":
                    t = (p.get("message") or "").strip()
                    if t and not t.startswith("<environment"):
                        last_user = t[:200]
        except Exception:
            continue
        out.append({"tool": "codex", "session": f.name[:40], "ts": f.stat().st_mtime,
                    "last_user_message": last_user})
    return out


def _adapter_claude(since):
    out = []
    for f in _recent_files(HOME / ".claude" / "projects", since):
        out.append({"tool": "claude", "session": f.stem[:40], "ts": f.stat().st_mtime})
    return out


ADAPTERS = {"dsh": _adapter_dsh, "codex": _adapter_codex, "claude": _adapter_claude}


def collect(window_hours=2.0):
    since = time.time() - window_hours * 3600
    data, errors = [], []
    for name, fn in ADAPTERS.items():
        try:
            data.extend(fn(since))
        except Exception as e:
            errors.append({name: str(e)})
    for d in data:
        d["time"] = time.strftime("%H:%M", time.localtime(d["ts"]))
    data.sort(key=lambda d: d["ts"], reverse=True)
    return {"ok": True, "data": data[:20], "errors": errors}


if __name__ == "__main__":
    hours = float(sys.argv[1]) if len(sys.argv) > 1 else 2.0
    emit(collect(hours))
