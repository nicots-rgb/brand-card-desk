# brand-card-desk

> **Personal software / reference repo.** I built this pipeline for my own daily Windows workflow so five fresh, brand-accurate X card candidates and human-style captions are waiting in a local browser gallery each morning (roughly $0.30/day in image API spend). Shared as-is as a readable reference and plug-in-your-brand starter: swap `brand/brand.json`, `brand/logos/`, and `brand/CREATIVE-COMPASS.md` for your own company, then fork and adapt it to your stack. It does not try to be a cross-platform SaaS product, and I am not taking feature requests.

## What It Does

Every morning (or on demand), a scheduled headless agent reads your brand's creative compass, checks recent runs to enforce a 14-day cliché cooldown, runs a quick 4-lens research pass, renders **5 casual X visual cards** across multiple image engines, inspects every rendered PNG pixel-by-pixel, writes **3 short caption options per card** after seeing the final image, and compiles a zero-server 5-column `gallery.html` for manual review and posting.

Nothing auto-posts. A human always picks, copies a caption, and posts manually.

```text
brand/brand.json + brand/CREATIVE-COMPASS.md + brand/logos/
                        │
                        ▼
               run_pack.py (PID lock + status.js)
                        │
                        ▼
         Headless Agent (claude -p, 4-lens research)
                        │
        ┌───────────────┼───────────────┐
        ▼               ▼               ▼
   render_card.py   render_card.py  render_card.py
    nb3 (2K refs     sunburst (high   html (Playwright
    + surgical fix)   macro/photo)    headless shell)
        └───────────────┼───────────────┘
                        ▼
        Deterministic PIL --corner-mark auto
                        │
                        ▼
     Pixel QA -> Captions -> pack.json -> build_gallery.py
                        │
                        ▼
     Zero-server 5-col gallery.html (lightbox, Copy, Used/Hide)
```

## Design Choices Worth Borrowing

1. **Multi-engine routing beats forcing one model to do everything.**
   - `nb3` (`gemini-nano-banana-3`, `2K`) handles strict multi-reference brand geometry (logos, merch, mascots) and **surgical edits** (passing a rendered card plus the official logo ref to fix one localized flaw without throwing away a strong composition).
   - `sunburst` (`gpt-image-2.6-sunburst`, `high`) handles tactile photography, physical signage, and moody editorial lighting.
   - `html` captures bespoke HTML/CSS/SVG layouts at 2x scale through Playwright's `chrome-headless-shell`.
2. **Deterministic corner marks beat AI-drawn watermarks.** Asking an image model to paint a tiny brand logo in the bottom corner almost always warps it. On pure visual/humor cards where the brand mark is absent from the scene, `render_card.py --corner-mark auto` measures the local brightness of the bottom-right corner and alpha-composites the exact official light or dark PNG at crisp LANCZOS resolution.
3. **Caption after inspecting the final pixels.** Writing captions at brainstorm time produces awkward mismatches when the final render shifts slightly. The prompt enforces opening every PNG first, verifying geometry and text, and drafting 3 distinct short options strictly against the rendered image.
4. **Zero-server review UI.** `build_gallery.py` writes one standalone `gallery.html` with `localStorage` Used/Hide state, `?v=<mtime>` image cache-busting, 1-click Copy buttons, and a collapsible Morning Research Brief strip. Optional `status.js` polling lets a local custom URI protocol button trigger a fresh pack without running a background web server.

## Plug In Your Own Brand (3 Steps)

1. **Install Python dependencies** (Python 3.11+):
   ```bash
   pip install -r requirements.txt
   ```
   Set `GEMINI_API_KEY` and/or `OPENAI_API_KEY` in your environment (on Windows, `--dpapi-key-file` is also supported if you store keys encrypted with DPAPI).
2. **Replace the sample `Orbit Labs` brand files in `brand/`:**
   - Edit `brand/brand.json` (brand name, handle, domain focus, palette accent, logo paths, exact `logo_geometry_rules`, optional mascot refs and anatomy rules, and research lenses).
   - Drop your real transparent PNG marks into `brand/logos/` (`logo-light.png`, `logo-dark.png`, `logo-accent.png`).
   - Edit `brand/CREATIVE-COMPASS.md` with your brand's voice, humor lanes, and concrete "never do this" guardrails.
3. **Inspect the compiled prompt and run:**
   ```bash
   # Preview the compiled prompt without spending API credits
   python run_pack.py --dry-run

   # Render one card directly (example: Nano Banana 3 with logo ref)
   python render_card.py nb3 --prompt "Warm morning light..." --refs brand/logos/logo-dark.png --out output/test-card.png

   # Stamp an auto-contrast corner mark on an existing image
   python render_card.py watermark --image output/test-card.png --mode auto

   # Rebuild the static 5-column gallery from output/runs/*/pack.json
   python build_gallery.py

   # Run the full unattended pack via Claude Code CLI (requires `claude` CLI on PATH)
   python run_pack.py --trigger manual
   ```

## Repo Layout

| File | Role |
|---|---|
| `brand/brand.json` | Single declarative brand config (sample brand: fictional `Orbit Labs`). |
| `brand/CREATIVE-COMPASS.md` | Lean 10-rule taste and visual-QA rubric. |
| `brand/logos/` | Placeholder transparent PNG marks (`light`, `dark`, `accent`) for out-of-the-box testing. |
| `render_card.py` | Multi-engine CLI (`nb3`, `sunburst`, `html`, `watermark`) + auto-contrast PIL corner mark. |
| `build_gallery.py` | Compiles `output/runs/*/pack.json` into a zero-server 5-column `gallery.html`. |
| `run_pack.py` | Scheduled / on-demand runner with PID lockfile, `status.js`, `LAST-STATUS.txt`, and `--dry-run`. |
| `prompt_template.md` | Parameterized 4-lens research, engine routing, pixel-QA, and captioning prompt. |
| `tests/test_pipeline.py` | Offline `unittest` suite (zero network calls or API spend). |

## What counts as a successful run

The runner checks the agent verdict, the current run ID, `cards_per_run` (default 5), distinct card IDs, titles, three nonempty caption options per card, and a readable PNG for every numbered image. Only then does it replace `gallery.html` and check that the new cards appear in it.

A failed run returns a nonzero exit code. Check `LAST-STATUS.txt` and the run log for the failing stage. Partial runs stay on disk for inspection. A later attempt uses a fresh directory. Standalone gallery rebuilds can still read older packs of different sizes.

## Running Tests

```bash
python -m unittest discover -s tests -v
```

## License

MIT (`LICENSE`).
