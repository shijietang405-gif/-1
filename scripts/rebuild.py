"""编排：并行采集 → 生成四行判断 → 写日志 → 推送通知。"""
import argparse
import importlib
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BASE, load_config, log_event, now_ts

SOURCES = {
    "foreground": ("collect_foreground", 10),
    "browser": ("collect_browser", 30),
    "programs": ("collect_programs", 20),
    "desktop": ("collect_desktop", 10),
    "ai_sessions": ("collect_ai_sessions", 30),
}


def _run(name, modname, hours):
    try:
        mod = importlib.import_module(modname)
        if name == "foreground":
            return name, {"ok": True, "data": mod.collect()}
        return name, mod.collect(hours)
    except Exception as e:
        return name, {"ok": False, "error": f"{type(e).__name__}: {e}", "data": []}


def collect_all(hours: float) -> dict:
    out = {}
    with ThreadPoolExecutor(max_workers=len(SOURCES)) as ex:
        futs = [ex.submit(_run, n, m, hours) for n, (m, _) in SOURCES.items()]
        for f in futs:
            n, r = f.result()
            out[n] = r
    return out


def build_context(raw: dict, hours: float) -> str:
    lines = [f"时间窗：最近 {hours:g} 小时"]
    fg = raw.get("foreground") or {}
    if fg.get("ok"):
        d = fg.get("data", {})
        lines.append(f"前台窗口：{d.get('process','')} — {d.get('title','')}（空闲 {d.get('idle_seconds',0)} 秒）")

    br = raw.get("browser") or {}
    visits = (br.get("data") or [])[:15]
    if visits:
        lines.append("浏览器最近访问：")
        for v in visits:
            lines.append(f"  {v.get('time')} [{v.get('browser')}] {v.get('title','')[:60]} | {v.get('url','')[:90]}")
    else:
        lines.append("浏览器最近访问：无记录")

    ai = raw.get("ai_sessions") or {}
    sessions = (ai.get("data") or [])[:8]
    if sessions:
        lines.append("AI 会话：")
        for s in sessions:
            extra = s.get("last_user_message") or ""
            lines.append(f"  {s.get('time')} {s.get('tool')} {s.get('session','')[:24]} {extra[:80]}")
    else:
        lines.append("AI 会话：无记录")

    pr = raw.get("programs") or {}
    progs = (pr.get("data") or [])[:12]
    if progs:
        lines.append("程序启动：")
        for p in progs:
            lines.append(f"  {p.get('time')} {p.get('name','')[:60]}（累计 {p.get('runs')} 次）")

    dk = raw.get("desktop") or {}
    if dk.get("data"):
        lines.append("桌面快捷方式变动：" + "、".join(x.get("name", "") for x in dk["data"][:6]))
    return "\n".join(lines)


def call_model(prompt: str, context: str, cfg: dict):
    import urllib.request
    key_env = cfg.get("api_key_env", "OPENAI_API_KEY")
    key = os.environ.get(key_env)
    if not key:
        return None
    base = (cfg.get("api_base") or os.environ.get("OPENAI_BASE_URL")
            or "https://api.openai.com/v1").rstrip("/")
    model = cfg.get("model") or "gpt-4o-mini"
    body = {"model": model, "temperature": 0.2,
            "messages": [{"role": "system", "content": prompt},
                         {"role": "user", "content": context}]}
    req = urllib.request.Request(
        base + "/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            payload = json.loads(r.read().decode("utf-8"))
        return payload["choices"][0]["message"]["content"].strip()
    except Exception as e:
        log_event("MODEL_ERROR", error=f"{type(e).__name__}: {e}")
        return None


def fallback(raw: dict) -> str:
    """没有模型 key 时的规则版：前三行可用，第 4 行说明缺配置。"""
    fg = ((raw.get("foreground") or {}).get("data") or {})
    proc = fg.get("process") or "未知程序"
    title = (fg.get("title") or "").strip()
    visits = ((raw.get("browser") or {}).get("data") or [])
    ai = ((raw.get("ai_sessions") or {}).get("data") or [])
    progs = ((raw.get("programs") or {}).get("data") or [])

    l1 = f"1. 你此刻在干什么：在 {proc} 里操作「{title[:50]}」[检测到]" if title else \
         f"1. 你此刻在干什么：正在使用 {proc} [检测到]"

    bg = []
    if visits:
        bg.append(f"浏览器停在「{visits[0].get('title','')[:40]}」")
    if ai:
        bg.append(f"AI 会话 {ai[0].get('tool')} 最近活跃于 {ai[0].get('time')}")
    l2 = "2. 背景里没结束的：" + ("；".join(bg) if bg else "未检测到其它活跃线") + " [检测到]"

    last = ""
    if visits:
        last = f"最近一次浏览器访问是 {visits[0].get('time')} 的「{visits[0].get('title','')[:40]}」"
    elif progs:
        last = f"最近启动的程序是 {progs[0].get('name','')[:40]}（{progs[0].get('time')}）"
    l3 = f"3. 你停在哪：{last or '没有足够痕迹判断停在哪'} [{'检测到' if last else '痕迹不足'}]"

    l4 = "4. 下一步：未配置模型，无法推断；可设置 OPENAI_API_KEY 后重试 [请选]"
    return "\n".join([l1, l2, l3, l4])


def integrity(raw: dict) -> str:
    def mark(name):
        return "✓" if (raw.get(name) or {}).get("ok") else "✗"
    return (f"数据完整性：前台窗口 {mark('foreground')}，浏览器历史 {mark('browser')}"
            f"（含WAL），AI会话 {mark('ai_sessions')}，程序启动 {mark('programs')}，终端历史 ✗（不参与判断）\n"
            f"采集范围：仅元数据，不含页面内容")


def notify(text: str):
    ps = BASE / "scripts" / "notify.ps1"
    if not ps.exists():
        return
    try:
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                        "-File", str(ps), "-Text", text],
                       capture_output=True, timeout=20)
    except Exception as e:
        log_event("NOTIFY_ERROR", error=str(e))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--window", type=float, default=2.0)
    ap.add_argument("--no-model", action="store_true")
    ap.add_argument("--no-notify", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    cfg = load_config()
    raw = collect_all(args.window)
    context = build_context(raw, args.window)

    prompt_file = BASE / "prompts" / "rebuild.txt"
    prompt = prompt_file.read_text(encoding="utf-8") if prompt_file.exists() else ""

    text = None
    if not args.no_model:
        text = call_model(prompt, context, cfg)
    if not text:
        text = fallback(raw)

    full = text + "\n\n" + integrity(raw)
    if args.json:
        print(json.dumps({"text": full, "context": context, "raw_ok": {k: (v or {}).get("ok") for k, v in raw.items()}},
                         ensure_ascii=False, indent=2))
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(full)

    log_event("REBUILD", text=text[:800])
    if not args.no_notify:
        notify(text)


if __name__ == "__main__":
    main()
