#!/usr/bin/env python3
"""Build zero-server static 5-column gallery.html for Brand Card Desk."""
from __future__ import annotations

import argparse
import datetime as dt
import html as html_lib
import json
import pathlib
import tempfile
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
DEFAULT_CONFIG = HERE / "brand" / "brand.json"


def load_config(config_path: str | pathlib.Path) -> tuple[dict[str, Any], pathlib.Path]:
    p = pathlib.Path(config_path).resolve()
    data = json.loads(p.read_text(encoding="utf-8-sig"))
    base = p.parent.parent if p.parent.name == "brand" else p.parent
    return data, base


def validate_pack(pack: dict[str, Any], folder: pathlib.Path, count: int) -> None:
    """Check the current run before replacing the gallery. Historical packs can vary."""
    from PIL import Image

    cards = pack.get("cards")
    if pack.get("date") != folder.name or not isinstance(cards, list) or len(cards) != count or count < 1:
        raise ValueError(f"{folder.name}: expected the current run ID and {count} cards")
    ids = set()
    images = {f"card-{i:02}.png" for i in range(1, count + 1)}
    for i, card in enumerate(cards, 1):
        key = card.get("id")
        if not isinstance(key, str) or not key.strip() or key in ids:
            raise ValueError(f"card {i}: missing or duplicate ID")
        ids.add(key)
        if not isinstance(card.get("title"), str) or not card["title"].strip():
            raise ValueError(f"card {i}: missing title")
        captions = card.get("captions")
        if not isinstance(captions, list) or len(captions) != 3 or not all(
            isinstance(c, dict) and isinstance(c.get("text"), str) and c["text"].strip()
            for c in captions
        ):
            raise ValueError(f"card {i}: expected three nonempty captions")
        name = card.get("image")
        if name not in images:
            raise ValueError(f"card {i}: missing, unexpected or duplicate image {name!r}")
        images.remove(name)
        path = folder / name
        if path.resolve().parent != folder.resolve() or not path.is_file():
            raise ValueError(f"card {i}: missing or out-of-run image {name}")
        with Image.open(path, formats=["PNG"]) as image:
            image.load()


def load_packs(desk: pathlib.Path, require_run: str | None = None, count: int = 5) -> list[dict[str, Any]]:
    found = False
    packs: list[dict[str, Any]] = []
    runs_dir = desk / "runs"
    if runs_dir.is_dir():
        for pack_file in sorted(runs_dir.glob("*/pack.json"), reverse=True):
            try:
                data = json.loads(pack_file.read_text(encoding="utf-8-sig"))
                run_name = pack_file.parent.name
                if run_name == require_run:
                    validate_pack(data, pack_file.parent, count)
                    found = True
                for c in data.get("cards", []):
                    img_rel = c.get("image", "")
                    rel_path = f"runs/{run_name}/{img_rel}" if (img_rel and not img_rel.startswith("runs/")) else img_rel
                    full_img = desk / rel_path
                    v = int(full_img.stat().st_mtime) if full_img.is_file() else 0
                    c["image_url"] = f"{rel_path}?v={v}" if v else rel_path
                data.setdefault("date", run_name)
                packs.append(data)
            except Exception:
                if pack_file.parent.name == require_run:
                    raise
                continue
    if require_run is not None and not found:
        raise ValueError(f"missing pack.json for {require_run}")
    return packs


HTML_TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>__DESK_TITLE__</title>
<style>
  :root {
    --bg: #111218;
    --panel: #191b24;
    --panel2: #222534;
    --border: #2c3044;
    --text: #f6f4ee;
    --muted: #9aa0b8;
    --accent: __ACCENT_HEX__;
    --secondary: __SECONDARY_HEX__;
    --yellow: #FFB830;
    --green: #3ddc97;
    --red: #ff6b6b;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.45;
  }
  header {
    position: sticky; top: 0; z-index: 20;
    background: rgba(17,18,24,0.94); backdrop-filter: blur(10px);
    border-bottom: 1px solid var(--border);
    padding: 13px 22px;
    display: flex; flex-wrap: wrap; gap: 12px; align-items: center; justify-content: space-between;
  }
  .brand { display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 17px; }
  .dot { width: 12px; height: 12px; border-radius: 50%; background: var(--accent); box-shadow: 0 0 12px var(--accent); }
  .meta { font-size: 12.5px; color: var(--muted); font-weight: 400; }
  .controls { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  select, button {
    background: var(--panel2); color: var(--text); border: 1px solid var(--border);
    border-radius: 8px; padding: 6px 11px; font-size: 13px; cursor: pointer;
  }
  button:hover, select:hover { border-color: var(--accent); }
  button.active { background: var(--accent); color: #111; border-color: var(--accent); font-weight: 600; }
  .run-btn {
    background: var(--accent); color: #111; border-color: var(--accent); font-weight: 700;
    padding: 7px 14px; display: inline-flex; align-items: center; gap: 6px;
  }
  .run-btn:hover { filter: brightness(1.08); }
  .run-btn.running {
    background: rgba(244,122,0,0.18); color: var(--yellow); border-color: var(--yellow);
    animation: pulse 1.6s ease-in-out infinite;
  }
  .run-btn.err { background: rgba(255,107,107,0.16); color: var(--red); border-color: var(--red); }
  @keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.65; } }
  .run-banner {
    display: none; background: #1e2130; border-bottom: 1px solid var(--border);
    padding: 9px 22px; font-size: 13px; color: var(--yellow);
    align-items: center; justify-content: space-between; gap: 12px;
  }
  .run-banner.show { display: flex; }
  .run-banner.err { color: var(--red); }
  main { max-width: 100%; margin: 0 auto; padding: 16px 20px 60px; }
  .pack-head {
    display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline;
    margin: 10px 0 10px; padding-bottom: 8px; border-bottom: 1px solid var(--border);
  }
  .pack-head h2 { margin: 0; font-size: 19px; }
  .pack-note { color: var(--muted); font-size: 13px; }
  .research-box {
    background: var(--panel); border: 1px solid var(--border); border-left: 3px solid var(--secondary);
    border-radius: 10px; padding: 10px 14px; margin: 0 0 16px; font-size: 13px;
  }
  .research-box summary { cursor: pointer; color: var(--secondary); font-weight: 600; list-style: none; }
  .research-box summary::-webkit-details-marker { display: none; }
  .research-sum { color: var(--text); margin-top: 4px; }
  .research-list { margin: 8px 0 2px; padding-left: 18px; color: var(--muted); }
  .research-list li { margin: 3px 0; }
  .grid {
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 14px;
  }
  @media (max-width: 1320px) { .grid { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
  @media (max-width: 820px) { .grid { grid-template-columns: 1fr; } }
  .card {
    background: var(--panel); border: 1px solid var(--border); border-radius: 14px;
    overflow: hidden; display: flex; flex-direction: column; transition: transform .12s;
  }
  .card.used { border-color: var(--green); opacity: 0.82; }
  .card.hidden-card { opacity: 0.45; }
  .img-wrap {
    position: relative; background: #0c0d12; aspect-ratio: 1 / 1; overflow: hidden; cursor: zoom-in;
    display: flex; align-items: center; justify-content: center;
  }
  .img-wrap img { width: 100%; height: 100%; object-fit: contain; display: block; }
  .badges { position: absolute; top: 10px; left: 10px; display: flex; gap: 6px; flex-wrap: wrap; }
  .badge {
    font-size: 11px; font-weight: 600; padding: 3px 8px; border-radius: 999px;
    background: rgba(17,18,24,0.82); border: 1px solid rgba(255,255,255,0.14); color: var(--text);
    backdrop-filter: blur(4px);
  }
  .badge.html { color: var(--secondary); border-color: rgba(142,202,230,0.4); }
  .badge.ai { color: var(--yellow); border-color: rgba(255,184,48,0.4); }
  .badge.status-used { background: rgba(61,220,151,0.2); color: var(--green); border-color: var(--green); }
  .body { padding: 11px 12px 12px; display: flex; flex-direction: column; gap: 8px; flex: 1; }
  .title-row { display: flex; justify-content: space-between; align-items: flex-start; gap: 6px; }
  .card-title { font-weight: 650; font-size: 14px; margin: 0; }
  .cost-tag { font-size: 11px; color: var(--muted); white-space: nowrap; }
  .angle { font-size: 12px; color: var(--muted); margin: 0; }
  .captions { display: flex; flex-direction: column; gap: 6px; }
  .cap-row {
    background: var(--panel2); border: 1px solid var(--border); border-radius: 8px;
    padding: 7px 8px; display: flex; justify-content: space-between; align-items: center; gap: 8px;
  }
  .cap-text { font-size: 12.5px; color: var(--text); word-break: break-word; }
  .cap-label { font-size: 10px; text-transform: uppercase; letter-spacing: .04em; color: var(--accent); display: block; margin-bottom: 2px; }
  .copy-btn { padding: 3px 8px; font-size: 11px; flex-shrink: 0; }
  .actions { display: flex; gap: 8px; margin-top: auto; padding-top: 6px; border-top: 1px solid var(--border); }
  .actions button { flex: 1; font-size: 12.5px; padding: 6px; }
  .actions button.used-on { background: rgba(61,220,151,0.18); border-color: var(--green); color: var(--green); }
  .lightbox {
    position: fixed; inset: 0; background: rgba(0,0,0,0.88); z-index: 50;
    display: none; align-items: center; justify-content: center; padding: 24px; cursor: zoom-out;
  }
  .lightbox.open { display: flex; }
  .lightbox img { max-width: 95vw; max-height: 92vh; border-radius: 10px; box-shadow: 0 20px 60px rgba(0,0,0,0.6); }
  .toast {
    position: fixed; bottom: 20px; right: 20px; background: var(--accent); color: #111;
    font-weight: 650; padding: 8px 14px; border-radius: 9px; font-size: 13px;
    opacity: 0; pointer-events: none; transition: opacity .15s; z-index: 60;
  }
  .toast.show { opacity: 1; }
  .empty { text-align: center; padding: 60px 20px; color: var(--muted); }
</style>
</head>
<body>
<header>
  <div class="brand">
    <span class="dot"></span>
    <span>__DESK_TITLE__</span>
    <span class="meta" id="statsMeta"></span>
  </div>
  <div class="controls">
    __RUN_BUTTON_HTML__
    <select id="dateSelect"></select>
    <button id="fActive" class="active" onclick="setFilter('active')">Active</button>
    <button id="fAll" onclick="setFilter('all')">All</button>
    <button id="fUsed" onclick="setFilter('used')">Used</button>
    <button id="fHidden" onclick="setFilter('hidden')">Hidden</button>
  </div>
</header>
<div class="run-banner" id="runBanner">
  <span id="runBannerText"></span>
  <button onclick="location.reload()">Refresh Now</button>
</div>
<main id="app"></main>
<div class="lightbox" id="lightbox" onclick="closeZoom()"><img id="zoomImg" alt="" /></div>
<div class="toast" id="toast">Copied</div>
<script>
const PACKS = __PACKS_JSON__;
const PAGE_BUILT_EPOCH = __BUILT_EPOCH__;
const LS_KEY = __LS_KEY_JSON__;
const RUN_URI = __RUN_URI_JSON__;
let state = JSON.parse(localStorage.getItem(LS_KEY) || '{}');
let currentFilter = 'active';
let currentDate = 'ALL';
let wasRunning = false;

function saveState() { localStorage.setItem(LS_KEY, JSON.stringify(state)); }
function cardStatus(id) { return state[id] || 'active'; }
function toggleStatus(id, target) {
  state[id] = (cardStatus(id) === target) ? 'active' : target;
  saveState(); render();
}
function toast(msg) {
  const el = document.getElementById('toast');
  el.textContent = msg; el.classList.add('show');
  setTimeout(() => el.classList.remove('show'), 1600);
}
function copyText(txt) {
  navigator.clipboard.writeText(txt).then(() => toast('Copied caption'));
}
function openZoom(src) {
  document.getElementById('zoomImg').src = src;
  document.getElementById('lightbox').classList.add('open');
}
function closeZoom() { document.getElementById('lightbox').classList.remove('open'); }
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeZoom(); });

function triggerRun() {
  if (!RUN_URI) return;
  const btn = document.getElementById('runNowBtn');
  if (btn && btn.classList.contains('running')) {
    toast('A pack run is already in progress');
    return;
  }
  if (btn) {
    btn.classList.add('running');
    btn.innerHTML = '&#9203; Starting full run...';
  }
  const banner = document.getElementById('runBanner');
  banner.className = 'run-banner show';
  document.getElementById('runBannerText').textContent = 'Launching pack run (research + rendering + visual QA). This page auto-reloads on completion.';
  wasRunning = true;
  window.location.href = RUN_URI;
}

function pollStatus() {
  if (!RUN_URI) return;
  const old = document.getElementById('statusScript');
  if (old) old.remove();
  const s = document.createElement('script');
  s.id = 'statusScript';
  s.src = 'status.js?t=' + Date.now();
  s.onload = () => {
    const st = window.BRAND_CARD_DESK_STATUS;
    if (!st) return;
    const btn = document.getElementById('runNowBtn');
    const banner = document.getElementById('runBanner');
    const btxt = document.getElementById('runBannerText');
    if (st.running) {
      wasRunning = true;
      const mins = st.started_epoch ? Math.max(0, Math.floor((Date.now()/1000 - st.started_epoch)/60)) : 0;
      const secs = st.started_epoch ? Math.max(0, Math.floor((Date.now()/1000 - st.started_epoch)%60)) : 0;
      const el = `${mins}m ${String(secs).padStart(2,'0')}s`;
      if (btn) { btn.className = 'run-btn running'; btn.innerHTML = `&#9203; Running (${el})...`; }
      banner.className = 'run-banner show';
      btxt.textContent = `Running pack ${st.run_id || ''} (${st.phase || 'working'}) - elapsed ${el}. Page will auto-reload when complete.`;
    } else if (st.completed_epoch && st.completed_epoch > PAGE_BUILT_EPOCH + 1) {
      location.reload();
    } else if (wasRunning && st.last_status === 'FAILED') {
      wasRunning = false;
      if (btn) { btn.className = 'run-btn err'; btn.innerHTML = '&#9654; Retry Run'; }
      banner.className = 'run-banner show err';
      btxt.textContent = `Last run failed: ${st.error || 'check logs folder'}`;
    } else if (wasRunning) {
      location.reload();
    }
  };
  document.body.appendChild(s);
}
if (RUN_URI) {
  setInterval(pollStatus, 4000);
  setTimeout(pollStatus, 500);
}

function setFilter(f) {
  currentFilter = f;
  for (const k of ['active','all','used','hidden']) {
    document.getElementById('f' + k[0].toUpperCase() + k.slice(1)).classList.toggle('active', k === f);
  }
  render();
}

function initDates() {
  const sel = document.getElementById('dateSelect');
  sel.innerHTML = '';
  const allOpt = document.createElement('option');
  allOpt.value = 'ALL'; allOpt.textContent = `All runs (${PACKS.length})`;
  sel.appendChild(allOpt);
  for (const p of PACKS) {
    const o = document.createElement('option');
    o.value = p.date; o.textContent = `${p.date} (${(p.cards||[]).length} cards)`;
    sel.appendChild(o);
  }
  sel.value = currentDate;
  sel.onchange = () => { currentDate = sel.value; render(); };
}

function esc(s) {
  return String(s || '').replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
}

function render() {
  const app = document.getElementById('app');
  const shownPacks = currentDate === 'ALL' ? PACKS : PACKS.filter(p => p.date === currentDate);
  let totalCards = 0, visibleCards = 0, usedCount = 0;
  for (const p of PACKS) for (const c of (p.cards||[])) {
    totalCards++;
    if (cardStatus(c.id) === 'used') usedCount++;
  }
  document.getElementById('statsMeta').textContent = `· ${totalCards} cards · ${usedCount} used · built __BUILT_AT__`;

  let html = '';
  for (const p of shownPacks) {
    const cards = (p.cards || []).filter(c => {
      const st = cardStatus(c.id);
      if (currentFilter === 'all') return true;
      return st === currentFilter;
    });
    if (!cards.length) continue;
    visibleCards += cards.length;
    html += `<div class="pack-head"><h2>${esc(p.date)}</h2><span class="pack-note">${esc(p.summary || '')}</span></div>`;
    if (p.research_summary || (p.research_lenses && p.research_lenses.length)) {
      const lenses = (p.research_lenses || []).map(l => `<li>${esc(l)}</li>`).join('');
      html += `<details class="research-box">
        <summary>Morning Research Brief (click to expand lenses)</summary>
        ${p.research_summary ? `<div class="research-sum">${esc(p.research_summary)}</div>` : ''}
        ${lenses ? `<ul class="research-list">${lenses}</ul>` : ''}
      </details>`;
    }
    html += '<div class="grid">';
    for (const c of cards) {
      const st = cardStatus(c.id);
      const cls = st === 'used' ? 'card used' : (st === 'hidden' ? 'card hidden-card' : 'card');
      const eng = c.engine === 'html' ? 'html' : 'ai';
      const costStr = c.cost_usd !== undefined && c.cost_usd !== null ? `$${Number(c.cost_usd).toFixed(3)}` : '';
      const caps = (c.captions || []).map((cap, idx) => {
        const label = cap.style || `Option ${idx + 1}`;
        const text = cap.text || cap;
        return `<div class="cap-row">
          <div class="cap-text"><span class="cap-label">${esc(label)}</span>${esc(text)}</div>
          <button class="copy-btn" onclick="copyText(${JSON.stringify(text).replace(/"/g, '&quot;')})">Copy</button>
        </div>`;
      }).join('');
      html += `<article class="${cls}">
        <div class="img-wrap" onclick="openZoom('${esc(c.image_url)}')">
          <img src="${esc(c.image_url)}" alt="${esc(c.title)}" loading="lazy" />
          <div class="badges">
            <span class="badge">${esc(c.lane || 'visual')}</span>
            <span class="badge ${eng}">${eng === 'html' ? 'HTML' : esc(c.model || 'ai')}</span>
            ${st === 'used' ? '<span class="badge status-used">USED</span>' : ''}
          </div>
        </div>
        <div class="body">
          <div class="title-row">
            <h3 class="card-title">${esc(c.title)}</h3>
            <span class="cost-tag">${esc(costStr)}</span>
          </div>
          ${c.hook ? `<p class="angle">${esc(c.hook)}</p>` : ''}
          <div class="captions">${caps}</div>
          <div class="actions">
            <button class="${st === 'used' ? 'used-on' : ''}" onclick="toggleStatus('${esc(c.id)}','used')">${st === 'used' ? 'Unmark Used' : 'Mark Used'}</button>
            <button onclick="toggleStatus('${esc(c.id)}','hidden')">${st === 'hidden' ? 'Unhide' : 'Hide'}</button>
          </div>
        </div>
      </article>`;
    }
    html += '</div>';
  }
  app.innerHTML = visibleCards ? html : '<div class="empty">No cards match this filter.</div>';
}

initDates();
render();
</script>
</body>
</html>
"""


def build_gallery(config_path: str | pathlib.Path, desk_override: str | None = None,
                  *, require_run: str | None = None) -> dict[str, Any]:
    cfg, base_dir = load_config(config_path)
    out_rel = desk_override or cfg.get("output_dir") or "output"
    desk = pathlib.Path(out_rel)
    if not desk.is_absolute():
        desk = (base_dir / desk).resolve()
    desk.mkdir(parents=True, exist_ok=True)

    packs = load_packs(desk, require_run, int(cfg.get("cards_per_run", 5)))
    tz_hours = float(cfg.get("timezone_offset_hours", 0))
    tz_label = str(cfg.get("timezone_label") or "UTC")
    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=tz_hours)))
    built_at = now.strftime(f"%Y-%m-%d %H:%M {tz_label}")

    g_cfg = cfg.get("gallery") or {}
    desk_title = html_lib.escape(str(cfg.get("desk_title") or f"{cfg.get('brand_name', 'Brand')} Card Desk"))
    accent = str(g_cfg.get("accent_hex") or "#F47A00")
    secondary = str(g_cfg.get("secondary_hex") or "#8ECAE6")
    ls_key = str(g_cfg.get("storage_key") or "brand_card_desk_state")
    run_uri = str(g_cfg.get("run_protocol_uri") or "").strip()
    run_btn_html = (
        '<button id="runNowBtn" class="run-btn" onclick="triggerRun()">&#9654; Run New Pack Now</button>'
        if run_uri
        else ""
    )

    page = (
        HTML_TEMPLATE
        .replace("__DESK_TITLE__", desk_title)
        .replace("__ACCENT_HEX__", accent)
        .replace("__SECONDARY_HEX__", secondary)
        .replace("__RUN_BUTTON_HTML__", run_btn_html)
        .replace("__PACKS_JSON__", json.dumps(packs, ensure_ascii=False))
        .replace("__BUILT_AT__", html_lib.escape(built_at))
        .replace("__BUILT_EPOCH__", str(int(now.timestamp())))
        .replace("__LS_KEY_JSON__", json.dumps(ls_key))
        .replace("__RUN_URI_JSON__", json.dumps(run_uri))
    )
    out = desk / "gallery.html"
    total = sum(len(p.get("cards", [])) for p in packs)
    if require_run is not None and not all(
        f"runs/{require_run}/card-{i:02}.png" in page for i in range(1, int(cfg.get("cards_per_run", 5)) + 1)
    ):
        raise ValueError("gallery is missing images from this run")
    with tempfile.NamedTemporaryFile(dir=desk, delete=False) as tmp:
        tmp.write(page.encode("utf-8"))
    pathlib.Path(tmp.name).replace(out)
    return {"ok": True, "gallery": str(out), "packs": len(packs), "total_cards": total}


def main() -> None:
    ap = argparse.ArgumentParser(description="Build static gallery.html for Brand Card Desk")
    ap.add_argument("--config", default=str(DEFAULT_CONFIG), help="Path to brand/brand.json")
    ap.add_argument("--desk", default=None, help="Optional override for output directory")
    args = ap.parse_args()
    print(json.dumps(build_gallery(args.config, args.desk), indent=2))


if __name__ == "__main__":
    main()
