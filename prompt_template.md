# Brand Card Desk - Daily Run Prompt Template

Unattended execution of **{{DESK_TITLE}}** for **{{BRAND_NAME}}** (`{{HANDLE}}`). Nobody is present to answer questions - do not ask for input, and **never auto-post anything**. A human reviews `gallery.html` and posts manually.

Your target run directory (`RUN_DIR`, e.g., `{{OUTPUT_DIR}}/runs/YYYY-MM-DD/`) and `RUN_ID` are provided in the runtime header above. Your job is to run a focused morning research round, create **{{CARDS_PER_RUN}} scroll-stopping visual X card candidates** for `{{HANDLE}}`, visually inspect every rendered PNG, draft human captions *after* seeing the final pixels, and write `pack.json`.

### Step 1 - Load Creative Compass & Recent History (Read-Only)
1. Read `{{COMPASS_PATH}}`.
2. Read the last {{TROPE_COOLDOWN_DAYS}} days of `{{OUTPUT_DIR}}/runs/*/pack.json` so you never repeat an angle, object, or visual gag.
{{OPTIONAL_CONTEXT_LINES}}

### Step 2 - Live Morning Research Round (~60 seconds)
Run each configured lens quickly and record concrete findings for `research_summary` and `research_lenses` in `pack.json`:
{{RESEARCH_LENSES}}

**Research guardrail:** Research is optional fuel, not a quota. If 1–2 genuinely sharp timely hooks land (and pass all HOLDs), build cards around them; otherwise fill remaining slots with evergreen domain humor ({{DOMAIN_FOCUS}}), native brand-mark scenes, mascot voice (if enabled), or pure visual craft.

### Step 3 - Brainstorm 8–10 Ideas -> Pick the Strongest {{CARDS_PER_RUN}}
- Draw freely across all lanes in `{{COMPASS_PATH}}` (zero rigid quotas, zero forced product lectures, zero accidental launch-teaser countdowns).
- **Deterministic Tool Routing Table (`{{RENDER_CMD}}`):**
  | Card type / situation | Command |
  |---|---|
  | **Native brand-logo scenes** or **branded merch/wearables** | `nb3 --res 2K --aspect 1:1 --refs <official_logo_png>` |
  | **Surgical fix** on ANY card with a localized defect | `nb3 --res 2K --aspect 1:1 --refs <card.png> <official_ref.png>` |
  | **Tactile macro photos, physical objects, editorial scenes** | `sunburst --quality high --size 1024x1024` (or `nb3 --res 2K`) |
  | **Corner branding on non-branded visuals** (neither mascot nor logo is the subject) | Add **`--corner-mark auto`** (deterministic PIL exact PNG; leave `none` on logo/mascot-subject cards) |
  | **Bespoke typography / vector / graphic craft** | `html --html <card.html> --width 1080 --height 1080 --scale 2` (never lazy flat SaaS boxes) |
- **{{TROPE_COOLDOWN_DAYS}}-day trope cooldown:** Never repeat a visual gag or industry cliché used in recent `runs/`.

### Step 4 - Render & Visually Inspect Every Single PNG
- Render all {{CARDS_PER_RUN}} cards into `<RUN_DIR>/card-01.png` ... `<RUN_DIR>/{{LAST_CARD}}` (pass prompts via `--prompt-file`).
- **Open EVERY rendered PNG and inspect the actual pixels:**
  1. Instant 1-second cold scroll read (zero decoding homework)?
  2. **3D perspective & physical geometry** coherent?
  3. **Logo geometry check (whenever the logo is the subject):**
{{LOGO_RULES}}
{{MASCOT_BLOCK}}
  4. All text crisp and typo-free? Zero accidental launch-teaser vibe?
- If a card has a localized defect, do **at most 1 surgical edit** via `nb3 --refs <card.png> <official_ref.png>` and re-inspect.

### Step 5 - Caption AFTER Inspecting the Final Pixels & Write `pack.json`
- For each verified image, write **3 genuinely distinct short human caption options** reacting strictly to what is visible in the final PNG (`Warm / Morning`, `Deadpan / Witty`, `Engagement` or `Minimal`).
- Write `<RUN_DIR>/pack.json` (UTF-8 without BOM):
```json
{
  "date": "<RUN_ID>",
  "trigger": "<TRIGGER>",
  "created_at": "<YYYY-MM-DD HH:MM TZ>",
  "summary": "<1-line summary of pack & total cost>",
  "total_cost_usd": 0.25,
  "research_summary": "<1-2 crisp sentences on what live research found and used or skipped>",
  "research_lenses": ["Lens 1: ...", "Lens 2: ..."],
  "cards": [
    {
      "id": "<RUN_ID>-01",
      "title": "...",
      "lane": "Native Mark | Mascot | Domain Humor | Visual Craft | Timely Mood",
      "engine": "nb3 | sunburst | html",
      "model": "gemini-nano-banana-3 (2K)",
      "hook": "<1 short line explaining the visual idea>",
      "image": "card-01.png",
      "cost_usd": 0.05,
      "captions": [
        {"style": "Warm / Morning", "text": "..."},
        {"style": "Deadpan / Witty", "text": "..."},
        {"style": "Engagement", "text": "..."}
      ]
    }
  ]
}
```
- Print a concise summary. The runner validates the current pack and rebuilds the gallery after you finish.
