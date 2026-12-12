#!/usr/bin/env python3
"""Brand Card Desk - Scheduled & On-Demand Runner.

Builds the brand-parameterized prompt from `brand/brand.json` + `prompt_template.md`,
prevents overlapping runs with a PID lockfile, writes zero-server live progress to
`status.js`, invokes headless Claude Code (`claude -p`), rebuilds `gallery.html`,
and writes `LAST-STATUS.txt`.

Use `--dry-run` to render and inspect the compiled prompt with zero API calls.
"""
from __future__ import annotations

import argparse
import ctypes
import datetime as dt
import glob
import json
import os
import pathlib
import shutil
import subprocess
import sys
import time
from typing import Any

from build_gallery import build_gallery, load_config

HERE = pathlib.Path(__file__).resolve().parent
DEFAULT_CONFIG = HERE / "brand" / "brand.json"
PROMPT_TEMPLATE = HERE / "prompt_template.md"
NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        h = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(h)
        return bool(ok and code.value == 259)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def acquire_lock(lock_file: pathlib.Path) -> bool:
    lock_file.parent.mkdir(parents=True, exist_ok=True)
    if lock_file.exists():
        try:
            old = json.loads(lock_file.read_text(encoding="utf-8"))
            if pid_alive(int(old.get("pid", 0))):
                return False
        except Exception:
            pass
    lock_file.write_text(json.dumps({"pid": os.getpid(), "started": time.time()}), encoding="utf-8")
    return True


def release_lock(lock_file: pathlib.Path) -> None:
    try:
        if lock_file.exists():
            data = json.loads(lock_file.read_text(encoding="utf-8"))
            if int(data.get("pid", -1)) == os.getpid():
                lock_file.unlink()
    except Exception:
        pass


def write_status_js(status_js: pathlib.Path, payload: dict[str, Any]) -> None:
    status_js.parent.mkdir(parents=True, exist_ok=True)
    tmp = status_js.with_suffix(".tmp")
    tmp.write_text(
        "window.BRAND_CARD_DESK_STATUS = " + json.dumps(payload, ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )
    os.replace(tmp, status_js)


def find_claude_exe(override: str | None = None) -> str:
    if override:
        return override
    if os.name == "nt":
        local = os.environ.get("LOCALAPPDATA", "")
        cands = sorted(
            glob.glob(os.path.join(local, "Claude-Data", "*claude_*", "claude-code", "*", "*", "claude.exe")),
            reverse=True,
        )
        cands += glob.glob(str(pathlib.Path.home() / ".local" / "bin" / "claude.exe"))
        if cands:
            return cands[0]
    found = shutil.which("claude")
    if found:
        return found
    raise FileNotFoundError("Could not locate `claude` CLI on PATH (or pass --agent-exe).")


def choose_run_id(desk: pathlib.Path, now: dt.datetime) -> str:
    base = now.strftime("%Y-%m-%d")
    if not (desk / "runs" / base).exists():
        return base
    candidate = now.strftime("%Y-%m-%d-%H%M")
    if (desk / "runs" / candidate).exists():
        return now.strftime("%Y-%m-%d-%H%M%S-%f")
    return candidate


def resolve_path(base: pathlib.Path, val: str) -> pathlib.Path:
    p = pathlib.Path(val)
    return p if p.is_absolute() else (base / p).resolve()


def compile_prompt(
    cfg: dict[str, Any],
    base_dir: pathlib.Path,
    config_path: pathlib.Path,
    desk: pathlib.Path,
    now: dt.datetime,
    trigger: str,
    run_id: str,
    run_dir: pathlib.Path,
) -> str:
    tpl = PROMPT_TEMPLATE.read_text(encoding="utf-8-sig")
    tz_label = str(cfg.get("timezone_label") or "UTC")
    compass = resolve_path(base_dir, str(cfg.get("creative_compass") or "brand/CREATIVE-COMPASS.md"))

    opt = cfg.get("optional_context") or {}
    opt_lines = []
    if opt.get("recent_posts_json"):
        opt_lines.append(f"3. Read recent shipped posts from `{resolve_path(base_dir, opt['recent_posts_json'])}` for voice and recent-topic awareness.")
    if opt.get("holds_markdown"):
        opt_lines.append(f"4. Read `{resolve_path(base_dir, opt['holds_markdown'])}` to respect active launches and explicit HOLDs.")

    lenses = cfg.get("research_lenses") or []
    lenses_md = "\n".join(f"{i}. {line}" for i, line in enumerate(lenses, 1))

    logo_rules = cfg.get("logo_geometry_rules") or ["Matches the official logo file exactly."]
    logo_md = "\n".join(f"     - {r}" for r in logo_rules)

    mascot = cfg.get("mascot") or {}
    if mascot.get("enabled"):
        m_name = mascot.get("name") or "Mascot"
        m_refs = ", ".join(str(resolve_path(base_dir, r)) for r in (mascot.get("refs") or []))
        m_rules = "; ".join(mascot.get("anatomy_rules") or ["Match official reference PNGs strictly."])
        mascot_block = f"  - **Mascot check ({m_name}):** attach refs ({m_refs}) and verify: {m_rules}\n"
    else:
        mascot_block = ""

    py = sys.executable
    render_cmd = f'"{py}" "{HERE / "render_card.py"}" --config "{config_path}"'

    replacements = {
        "{{DESK_TITLE}}": str(cfg.get("desk_title") or "Brand Card Desk"),
        "{{BRAND_NAME}}": str(cfg.get("brand_name") or "Brand"),
        "{{HANDLE}}": str(cfg.get("handle") or "@brand"),
        "{{DOMAIN_FOCUS}}": str(cfg.get("domain_focus") or "technology"),
        "{{OUTPUT_DIR}}": str(desk),
        "{{CARDS_PER_RUN}}": str(int(cfg.get("cards_per_run", 5))),
        "{{TROPE_COOLDOWN_DAYS}}": str(int(cfg.get("trope_cooldown_days", 14))),
        "{{COMPASS_PATH}}": str(compass),
        "{{OPTIONAL_CONTEXT_LINES}}": "\n".join(opt_lines),
        "{{RESEARCH_LENSES}}": lenses_md,
        "{{LOGO_RULES}}": logo_md,
        "{{MASCOT_BLOCK}}": mascot_block,
        "{{RENDER_CMD}}": render_cmd,
        "{{LAST_CARD}}": f"card-{int(cfg.get('cards_per_run', 5)):02}.png",
    }
    body = tpl
    for k, v in replacements.items():
        body = body.replace(k, v)

    header = (
        f"RUNTIME HEADER:\n"
        f"- TODAY_DATE: {now.strftime('%Y-%m-%d (%A)')}\n"
        f"- NOW: {now.strftime(f'%Y-%m-%d %H:%M {tz_label}')}\n"
        f"- TRIGGER: {trigger}\n"
        f"- RUN_ID: {run_id}\n"
        f"- RUN_DIR: {run_dir}\n\n"
    )
    return header + body


def main() -> int:
    ap = argparse.ArgumentParser(description="Run Brand Card Desk daily pack pipeline")
    ap.add_argument("--config", default=str(DEFAULT_CONFIG), help="Path to brand/brand.json")
    ap.add_argument("--desk", default=None, help="Optional override for output directory")
    ap.add_argument("--trigger", default="manual", choices=["manual", "scheduled"])
    ap.add_argument("--timeout", type=int, default=1200)
    ap.add_argument("--agent-exe", default=None, help="Optional path to `claude` CLI executable")
    ap.add_argument("--dry-run", action="store_true", help="Print compiled prompt and exit without running")
    args = ap.parse_args()

    cfg_path = pathlib.Path(args.config).resolve()
    cfg, base_dir = load_config(cfg_path)
    desk = resolve_path(base_dir, args.desk or str(cfg.get("output_dir") or "output"))
    if int(cfg.get("cards_per_run", 5)) < 1:
        ap.error("cards_per_run must be positive")
    tz_hours = float(cfg.get("timezone_offset_hours", 0))
    tz_label = str(cfg.get("timezone_label") or "UTC")
    tz = dt.timezone(dt.timedelta(hours=tz_hours))
    now = dt.datetime.now(tz)
    run_id = choose_run_id(desk, now)
    run_dir = desk / "runs" / run_id

    full_prompt = compile_prompt(cfg, base_dir, cfg_path, desk, now, args.trigger, run_id, run_dir)
    if args.dry_run:
        print(full_prompt)
        return 0

    lock_file = desk / "run.lock"
    if not acquire_lock(lock_file):
        print("Another run is already in progress; exiting.", file=sys.stderr)
        return 0

    try:
        return run_locked(args, cfg_path, base_dir, desk, tz, tz_label, now, run_id, run_dir, full_prompt)
    finally:
        release_lock(lock_file)


def run_locked(args, cfg_path, base_dir, desk, tz, tz_label, now, run_id, run_dir, full_prompt) -> int:
    logs_dir = desk / "logs"
    status_js = desk / "status.js"
    last_status = desk / "LAST-STATUS.txt"
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_file = logs_dir / f"run-{run_id}.log"

    write_status_js(status_js, {
        "running": True,
        "run_id": run_id,
        "trigger": args.trigger,
        "phase": "research + rendering + visual QA",
        "started_at": now.strftime(f"%Y-%m-%d %H:%M {tz_label}"),
        "started_epoch": int(time.time()),
    })

    ok = False
    err_msg = ""
    stage = "setup"
    try:
        run_dir.mkdir(parents=True, exist_ok=False)
        stage = "generator"
        agent_exe = find_claude_exe(args.agent_exe)
        cmd = [agent_exe, "-p", "--permission-mode", "bypassPermissions", "--output-format", "json", full_prompt]
        proc = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=str(base_dir),
            timeout=args.timeout,
            creationflags=NO_WINDOW,
        )
        log_file.write_text(
            f"=== Brand Card Desk ({run_id}, trigger={args.trigger}) ===\n"
            f"Agent: {agent_exe}\nReturn code: {proc.returncode}\n"
            f"--- STDOUT ---\n{proc.stdout or ''}\n--- STDERR ---\n{proc.stderr or ''}\n",
            encoding="utf-8",
        )
        if proc.returncode:
            raise RuntimeError(f"exit {proc.returncode} (see {log_file.name})")
        data = json.loads(proc.stdout)
        if not isinstance(data, dict) or data.get("is_error") is not False:
            raise RuntimeError("missing success verdict or agent error")

        stage = "pack"
        pack = json.loads((run_dir / "pack.json").read_text(encoding="utf-8-sig"))
        cards = pack["cards"]
        stage = "pack validation / gallery"
        result = build_gallery(cfg_path, str(desk), require_run=run_id)
        gallery = desk / "gallery.html"
        if result.get("ok") is not True or not gallery.is_file():
            raise RuntimeError("gallery build did not confirm success")
        page = gallery.read_text(encoding="utf-8")
        if not all(f"runs/{run_id}/{card['image']}" in page for card in cards):
            raise RuntimeError("gallery does not include the current run")
        stage = "status"
        titles = " | ".join(c.get("title", "?") for c in cards)
        last_status.write_text(
            f"Status: OK\nDate: {run_id}\nTrigger: {args.trigger}\n"
            f"Timestamp: {dt.datetime.now(tz).strftime(f'%Y-%m-%d %H:%M {tz_label}')}\n"
            f"Cards: {len(cards)}\nCost_USD: {pack.get('total_cost_usd', 0.0)}\n"
            f"Gallery: {desk / 'gallery.html'}\nLog: {log_file}\nTitles: {titles}\n",
            encoding="utf-8",
        )
        ok = True
    except Exception as e:
        err_msg = f"{stage}: {e}".replace("\n", " ")[:300]
        with log_file.open("a", encoding="utf-8") as log:
            log.write(f"\nFAILED: {err_msg}\n")
    finally:
        finished = dt.datetime.now(tz)
        if not ok:
            last_status.write_text(
                f"Status: FAILED\nDate: {run_id}\nTrigger: {args.trigger}\n"
                f"Timestamp: {finished.strftime(f'%Y-%m-%d %H:%M {tz_label}')}\n"
                f"Error: {err_msg}\nLog: {log_file}\n",
                encoding="utf-8",
            )
        write_status_js(status_js, {
            "running": False,
            "run_id": run_id,
            "trigger": args.trigger,
            "last_status": "OK" if ok else "FAILED",
            "error": err_msg,
            "completed_at": finished.strftime(f"%Y-%m-%d %H:%M {tz_label}"),
            "completed_epoch": int(time.time()),
        })

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
