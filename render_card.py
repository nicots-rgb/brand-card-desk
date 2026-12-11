#!/usr/bin/env python3
"""Brand Card Desk - Multi-Engine Hybrid Card Renderer.

Supports four subcommands:
  1. `nb3`       Google `gemini-nano-banana-3` (multi-reference generation,
                 2K/4K crisp output, and surgical localized edits).
  2. `sunburst`  OpenAI `gpt-image-2.6-sunburst` (with `gpt-image-2.6-flare`
                 fallback; tactile photography, physical objects, editorial scenes).
  3. `html`      Lockout-safe headless capture via Playwright `chrome-headless-shell`
                 for razor-sharp HTML/CSS/SVG graphic cards ($0.00).
  4. `watermark` Apply deterministic pixel-exact official corner logo to an existing PNG.

Reads brand logo paths from `--config` (default: `brand/brand.json`).
API keys are read from `GEMINI_API_KEY` / `OPENAI_API_KEY` environment variables,
or optionally from a Windows DPAPI `.sec` file via `--dpapi-key-file`.
"""
from __future__ import annotations

import argparse
import base64
import ctypes
import ctypes.wintypes as wt
import io
import json
import mimetypes
import os
import pathlib
import subprocess
import sys
import time
import urllib.error
import urllib.request
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
DEFAULT_CONFIG = HERE / "brand" / "brand.json"

GEMINI_PRIMARY = "gemini-nano-banana-3"
OPENAI_PRIMARY = "gpt-image-2.6-sunburst"
OPENAI_FALLBACK = "gpt-image-2.6-flare"
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

OPENAI_PRICING = {
    "text_in": 5.0 / 1_000_000,
    "image_in": 8.0 / 1_000_000,
    "image_out": 30.0 / 1_000_000,
}
NB3_EST_USD = {"1K": 0.034, "2K": 0.050, "4K": 0.113}

if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
elif hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def load_config(config_path: str | pathlib.Path) -> tuple[dict[str, Any], pathlib.Path]:
    p = pathlib.Path(config_path).resolve()
    if not p.is_file():
        raise FileNotFoundError(f"Brand config not found: {p}")
    data = json.loads(p.read_text(encoding="utf-8-sig"))
    return data, p.parent.parent if p.parent.name == "brand" else p.parent


def resolve_repo_path(base: pathlib.Path, rel_or_abs: str) -> pathlib.Path:
    p = pathlib.Path(rel_or_abs)
    return p if p.is_absolute() else (base / p).resolve()


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def read_dpapi_secret(path: pathlib.Path) -> str:
    """Optional Windows DPAPI helper for local encrypted key files."""
    if os.name != "nt":
        raise RuntimeError("--dpapi-key-file is supported on Windows only; use env vars instead.")
    if not path.is_file():
        raise FileNotFoundError(f"DPAPI secret file not found: {path}")
    raw = bytes.fromhex(path.read_text(encoding="utf-8-sig").strip())
    buf = ctypes.create_string_buffer(raw, len(raw))
    in_blob = _DATA_BLOB(len(raw), buf)
    out_blob = _DATA_BLOB()
    ok = ctypes.windll.crypt32.CryptUnprotectData(
        ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)
    )
    if not ok:
        raise RuntimeError(f"DPAPI CryptUnprotectData failed for {path}")
    try:
        plain = ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out_blob.pbData)
    return plain.decode("utf-16-le").strip()


def resolve_api_key(env_name: str, dpapi_file: str | None = None) -> str:
    if dpapi_file:
        return read_dpapi_secret(pathlib.Path(dpapi_file).resolve())
    val = os.environ.get(env_name, "").strip()
    if not val:
        raise RuntimeError(
            f"Missing {env_name}. Set the {env_name} environment variable (or pass --dpapi-key-file on Windows)."
        )
    return val


def apply_corner_mark(
    img_path: pathlib.Path,
    mode: str,
    cfg: dict[str, Any],
    base_dir: pathlib.Path,
    size_pct: float = 0.062,
    opacity: float = 0.86,
) -> str | None:
    """Composite the exact configured brand PNG mark cleanly into the bottom-right corner."""
    if not mode or mode == "none":
        return None
    from PIL import Image, ImageStat

    im = Image.open(img_path).convert("RGBA")
    w, h = im.size
    mark_px = max(44, int(round(min(w, h) * size_pct)))
    margin = max(24, int(round(min(w, h) * 0.036)))
    x = w - margin - mark_px
    y = h - margin - mark_px

    chosen = mode
    if mode == "auto":
        patch = im.crop(
            (max(0, x - 8), max(0, y - 8), min(w, x + mark_px + 8), min(h, y + mark_px + 8))
        ).convert("L")
        mean_luma = ImageStat.Stat(patch).mean[0]
        chosen = "light" if mean_luma < 145 else "dark"

    logos = cfg.get("logos") or {}
    rel_logo = logos.get(chosen)
    if not rel_logo:
        raise FileNotFoundError(f"Logo variant '{chosen}' is not configured in brand.json -> logos")
    logo_file = resolve_repo_path(base_dir, rel_logo)
    if not logo_file.is_file():
        raise FileNotFoundError(f"Configured logo file not found: {logo_file}")

    mark = Image.open(logo_file).convert("RGBA")
    bbox = mark.getbbox()
    if bbox:
        mark = mark.crop(bbox)
    scale = mark_px / max(1, max(mark.width, mark.height))
    mw = max(1, int(round(mark.width * scale)))
    mh = max(1, int(round(mark.height * scale)))
    mark = mark.resize((mw, mh), Image.Resampling.LANCZOS)
    if opacity < 1.0:
        alpha = mark.getchannel("A").point(lambda a: int(round(a * opacity)))
        mark.putalpha(alpha)

    im.alpha_composite(mark, (w - margin - mw, h - margin - mh))
    im.convert("RGB").save(img_path, format="PNG")
    return chosen


def find_headless_shell() -> pathlib.Path:
    """Locate Playwright's bundled chrome-headless-shell (avoids system Chrome lockout quirks)."""
    candidates: list[pathlib.Path] = []
    if os.name == "nt":
        candidates.append(pathlib.Path.home() / "AppData" / "Local" / "ms-playwright")
    else:
        candidates.append(pathlib.Path.home() / ".cache" / "ms-playwright")
    exe_name = "chrome-headless-shell.exe" if os.name == "nt" else "chrome-headless-shell"
    for base in candidates:
        if base.is_dir():
            matches = sorted(base.rglob(exe_name), reverse=True)
            if matches:
                return matches[0]
    raise FileNotFoundError(f"{exe_name} not found under Playwright cache (run `playwright install chromium`).")


def load_prompt_text(args: argparse.Namespace) -> str:
    return (
        pathlib.Path(args.prompt_file).read_text(encoding="utf-8-sig").strip()
        if args.prompt_file
        else args.prompt.strip()
    )


def estimate_openai_cost(usage: Any) -> dict[str, Any]:
    if not usage:
        return {"usd": None}
    in_det = getattr(usage, "input_tokens_details", None)
    text_in = int(getattr(in_det, "text_tokens", 0) or 0)
    image_in = int(getattr(in_det, "image_tokens", 0) or 0)
    total_in = int(getattr(usage, "input_tokens", 0) or (text_in + image_in))
    if text_in == 0 and image_in == 0 and total_in > 0:
        text_in = total_in
    img_out = int(getattr(usage, "output_tokens", 0) or 0)
    usd = (
        text_in * OPENAI_PRICING["text_in"]
        + image_in * OPENAI_PRICING["image_in"]
        + img_out * OPENAI_PRICING["image_out"]
    )
    return {"text_in": text_in, "image_in": image_in, "image_out": img_out, "usd": round(usd, 4)}


def render_sunburst(args: argparse.Namespace, cfg: dict[str, Any], base_dir: pathlib.Path) -> dict[str, Any]:
    from openai import OpenAI
    from PIL import Image

    prompt = load_prompt_text(args)
    refs = [pathlib.Path(r).resolve() for r in (args.refs or [])]
    for rp in refs:
        if not rp.is_file():
            raise FileNotFoundError(f"Reference image not found: {rp}")

    client = OpenAI(api_key=resolve_api_key("OPENAI_API_KEY", args.dpapi_key_file))
    out_path = pathlib.Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    t0 = time.monotonic()
    last_err = None
    used_model = args.model or OPENAI_PRIMARY
    models_to_try = [used_model] + ([OPENAI_FALLBACK] if used_model == OPENAI_PRIMARY else [])

    resp = None
    for mdl in models_to_try:
        try:
            used_model = mdl
            if refs:
                handles = [open(rp, "rb") for rp in refs]
                try:
                    kwargs: dict[str, Any] = {
                        "model": mdl,
                        "image": handles if len(handles) > 1 else handles[0],
                        "prompt": prompt,
                        "size": args.size,
                        "quality": args.quality,
                    }
                    if args.fidelity:
                        kwargs["input_fidelity"] = args.fidelity
                    resp = client.images.edit(**kwargs)
                finally:
                    for h in handles:
                        h.close()
            else:
                resp = client.images.generate(model=mdl, prompt=prompt, size=args.size, quality=args.quality)
            break
        except Exception as e:
            last_err = e
            continue

    if resp is None:
        raise RuntimeError(f"OpenAI image render failed: {last_err}")

    im = Image.open(io.BytesIO(base64.b64decode(resp.data[0].b64_json)))
    im.save(out_path, format="PNG")
    mark_applied = apply_corner_mark(out_path, args.corner_mark, cfg, base_dir)
    w, h = im.size
    return {
        "ok": True,
        "engine": "sunburst",
        "model": used_model,
        "quality": args.quality,
        "size": f"{w}x{h}",
        "bytes": out_path.stat().st_size,
        "refs": [str(r) for r in refs],
        "corner_mark": mark_applied,
        "elapsed_s": round(time.monotonic() - t0, 2),
        "cost": estimate_openai_cost(getattr(resp, "usage", None)),
        "out": str(out_path),
    }


def render_nb3(args: argparse.Namespace, cfg: dict[str, Any], base_dir: pathlib.Path) -> dict[str, Any]:
    from PIL import Image

    prompt = load_prompt_text(args)
    refs = [pathlib.Path(r).resolve() for r in (args.refs or [])]
    for rp in refs:
        if not rp.is_file():
            raise FileNotFoundError(f"Reference image not found: {rp}")

    parts: list[dict[str, Any]] = []
    for rp in refs:
        mime = mimetypes.guess_type(str(rp))[0] or "image/png"
        b64 = base64.b64encode(rp.read_bytes()).decode("ascii")
        parts.append({"inlineData": {"mimeType": mime, "data": b64}})
    parts.append({"text": prompt})

    image_cfg: dict[str, Any] = {"aspectRatio": args.aspect}
    if args.res:
        image_cfg["imageSize"] = args.res

    payload = {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "responseModalities": ["IMAGE", "TEXT"],
            "imageConfig": image_cfg,
        },
    }

    key = resolve_api_key("GEMINI_API_KEY", args.dpapi_key_file)
    model = args.model or GEMINI_PRIMARY
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    out_path = pathlib.Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    t0 = time.monotonic()
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")[:800]
        raise RuntimeError(f"Gemini {model} HTTP {e.code}: {err_body}") from e

    img_bytes = None
    notes = []
    for cand in data.get("candidates", []):
        for part in (cand.get("content") or {}).get("parts", []):
            if "inlineData" in part and part["inlineData"].get("data"):
                img_bytes = base64.b64decode(part["inlineData"]["data"])
            elif "text" in part and part["text"]:
                notes.append(part["text"].strip())

    if not img_bytes:
        raise RuntimeError(f"Gemini {model} returned no image data. Notes: {' | '.join(notes)[:400]}")

    im = Image.open(io.BytesIO(img_bytes))
    im.save(out_path, format="PNG")
    mark_applied = apply_corner_mark(out_path, args.corner_mark, cfg, base_dir)
    w, h = im.size

    usage = data.get("usageMetadata") or {}
    in_tok = int(usage.get("promptTokenCount", 0) or 0)
    out_tok = int(usage.get("candidatesTokenCount", 0) or 0)
    est_usd = (
        round((in_tok * 1.5 / 1_000_000) + (out_tok * 30.0 / 1_000_000), 4)
        if out_tok
        else NB3_EST_USD.get(args.res, 0.05)
    )

    return {
        "ok": True,
        "engine": "nb3",
        "model": model,
        "resolution": args.res,
        "aspect": args.aspect,
        "size": f"{w}x{h}",
        "bytes": out_path.stat().st_size,
        "refs": [str(r) for r in refs],
        "corner_mark": mark_applied,
        "elapsed_s": round(time.monotonic() - t0, 2),
        "cost": {"in_tokens": in_tok, "out_tokens": out_tok, "usd": est_usd},
        "out": str(out_path),
    }


def render_html(args: argparse.Namespace, cfg: dict[str, Any], base_dir: pathlib.Path) -> dict[str, Any]:
    shell_exe = find_headless_shell()
    html_path = pathlib.Path(args.html).resolve()
    if not html_path.is_file():
        raise FileNotFoundError(f"HTML file not found: {html_path}")
    out_path = pathlib.Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    t0 = time.monotonic()
    cmd = [
        str(shell_exe),
        "--headless",
        "--disable-gpu",
        "--hide-scrollbars",
        "--force-color-profile=srgb",
        f"--window-size={args.width},{args.height}",
        f"--force-device-scale-factor={args.scale}",
        f"--screenshot={out_path}",
        html_path.as_uri(),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, creationflags=CREATE_NO_WINDOW, timeout=60)
    if r.returncode != 0 or not out_path.is_file():
        raise RuntimeError(f"chrome-headless-shell failed (rc={r.returncode}): {r.stderr.strip()}")

    mark_applied = apply_corner_mark(out_path, args.corner_mark, cfg, base_dir)
    w, h = args.width * args.scale, args.height * args.scale
    try:
        from PIL import Image
        with Image.open(out_path) as im:
            w, h = im.size
    except Exception:
        pass

    return {
        "ok": True,
        "engine": "html",
        "model": "chrome-headless-shell",
        "size": f"{w}x{h}",
        "bytes": out_path.stat().st_size,
        "corner_mark": mark_applied,
        "elapsed_s": round(time.monotonic() - t0, 2),
        "cost": {"usd": 0.0},
        "out": str(out_path),
    }


def cmd_watermark(args: argparse.Namespace, cfg: dict[str, Any], base_dir: pathlib.Path) -> dict[str, Any]:
    p = pathlib.Path(args.image).resolve()
    if not p.is_file():
        raise FileNotFoundError(f"Image not found: {p}")
    chosen = apply_corner_mark(p, args.mode, cfg, base_dir, size_pct=args.size_pct, opacity=args.opacity)
    return {"ok": True, "image": str(p), "corner_mark": chosen, "bytes": p.stat().st_size}


def main() -> None:
    ap = argparse.ArgumentParser(description="Brand Card Desk multi-engine card renderer")
    ap.add_argument("--config", default=str(DEFAULT_CONFIG), help="Path to brand/brand.json")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_nb = sub.add_parser("nb3", help="Render or surgically edit via Google gemini-nano-banana-3")
    p_nb.add_argument("--out", required=True)
    grp_n = p_nb.add_mutually_exclusive_group(required=True)
    grp_n.add_argument("--prompt")
    grp_n.add_argument("--prompt-file")
    p_nb.add_argument("--refs", nargs="*", default=[])
    p_nb.add_argument("--model", default=GEMINI_PRIMARY)
    p_nb.add_argument("--res", default="2K", choices=["1K", "2K", "4K"])
    p_nb.add_argument("--aspect", default="1:1")
    p_nb.add_argument("--corner-mark", default="none", choices=["none", "auto", "light", "dark", "accent"])
    p_nb.add_argument("--dpapi-key-file", default=None)

    p_sun = sub.add_parser("sunburst", help="Render via OpenAI gpt-image-2.6-sunburst")
    p_sun.add_argument("--out", required=True)
    grp_s = p_sun.add_mutually_exclusive_group(required=True)
    grp_s.add_argument("--prompt")
    grp_s.add_argument("--prompt-file")
    p_sun.add_argument("--refs", nargs="*", default=[])
    p_sun.add_argument("--model", default=OPENAI_PRIMARY)
    p_sun.add_argument("--quality", default="high", choices=["low", "medium", "high"])
    p_sun.add_argument("--size", default="1024x1024", choices=["1024x1024", "1536x1024", "1024x1536"])
    p_sun.add_argument("--fidelity", default="high", choices=["low", "high", ""])
    p_sun.add_argument("--corner-mark", default="none", choices=["none", "auto", "light", "dark", "accent"])
    p_sun.add_argument("--dpapi-key-file", default=None)

    p_ht = sub.add_parser("html", help="Render HTML/CSS/SVG via Playwright chrome-headless-shell")
    p_ht.add_argument("--out", required=True)
    p_ht.add_argument("--html", required=True)
    p_ht.add_argument("--width", type=int, default=1080)
    p_ht.add_argument("--height", type=int, default=1080)
    p_ht.add_argument("--scale", type=int, default=2)
    p_ht.add_argument("--corner-mark", default="none", choices=["none", "auto", "light", "dark", "accent"])

    p_wm = sub.add_parser("watermark", help="Stamp deterministic brand corner mark on an existing PNG")
    p_wm.add_argument("--image", required=True)
    p_wm.add_argument("--mode", default="auto", choices=["auto", "light", "dark", "accent"])
    p_wm.add_argument("--size-pct", type=float, default=0.062)
    p_wm.add_argument("--opacity", type=float, default=0.86)

    args = ap.parse_args()
    cfg, base_dir = load_config(args.config)
    dispatch = {
        "nb3": render_nb3,
        "sunburst": render_sunburst,
        "html": render_html,
        "watermark": cmd_watermark,
    }
    res = dispatch[args.cmd](args, cfg, base_dir)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
