"""状态机：每 2 分钟由计划任务调用一次，判定 ACTIVE / AWAY / RETURNING，必要时触发重建。"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA, idle_seconds, foreground, load_config, log_event, now_ts, read_json, write_json

STATE_FILE = DATA / "state.json"
DEFAULT = {"state": "ACTIVE", "since": 0, "away_since": 0, "return_at": 0,
           "last_rebuild_at": 0, "away_foreground": ""}


def excluded(proc: str, cfg: dict) -> bool:
    p = (proc or "").lower()
    return any(p == x.lower() for x in cfg.get("exclude_foreground", []))


def has_new_traces(since: float) -> bool:
    """粗略的有效工作信号：AI 会话文件或浏览器历史在 since 之后被写过。"""
    import os
    from pathlib import Path as P
    home = P(os.environ.get("USERPROFILE", ""))
    candidates = [home / ".codex" / "sessions", home / ".dsh" / "sessions"]
    for c in candidates:
        if not c.is_dir():
            continue
        for f in c.rglob("*"):
            try:
                if f.is_file() and f.stat().st_mtime >= since:
                    return True
            except OSError:
                continue
    return False


def main():
    cfg = load_config()
    st = read_json(STATE_FILE, dict(DEFAULT))
    idle = idle_seconds()
    fg = foreground()
    now = now_ts()
    idle_need = cfg.get("idle_threshold_min", 10) * 60
    wait = cfg.get("return_wait_min", 3) * 60
    cooldown = cfg.get("rebuild_cooldown_min", 30) * 60

    if st["state"] == "ACTIVE":
        if idle >= idle_need and not excluded(fg["process"], cfg):
            st.update(state="AWAY", away_since=now, away_foreground=fg["process"],
                      idle_gap_min=round(idle / 60, 1), foreground=fg["title"][:80])
            log_event("AWAY", **st)

    elif st["state"] == "AWAY":
        if idle < 5:
            st.update(state="RETURNING", return_at=now,
                      away_duration_min=round((now - st.get("away_since", now)) / 60, 1))
            log_event("RETURN", **st)

    elif st["state"] == "RETURNING":
        if idle >= idle_need:
            st.update(state="AWAY", away_since=now)
            log_event("AWAY", **st)
        elif now - st.get("return_at", now) >= wait:
            if has_new_traces(st.get("return_at", now)):
                st.update(state="ACTIVE")
                log_event("RETURN_ACTIVE", signal="new_traces")
            elif now - st.get("last_rebuild_at", 0) >= cooldown:
                st.update(state="ACTIVE", last_rebuild_at=now)
                log_event("REBUILD_SHOWN", wait_min=round((now - st.get("return_at", now)) / 60, 1))
                try:
                    import subprocess
                    subprocess.run([sys.executable, str(Path(__file__).parent / "rebuild.py")],
                                   timeout=180, creationflags=0x08000000)
                except Exception as e:
                    log_event("REBUILD_ERROR", error=str(e))
            else:
                st.update(state="ACTIVE")
                log_event("COOLDOWN_SKIP")
    st["since"] = now
    write_json(STATE_FILE, st)


if __name__ == "__main__":
    main()
