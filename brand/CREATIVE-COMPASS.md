# Creative Compass (Template)

> Replace this file with your own brand's taste rules, visual lanes, and "never do this" guardrails. Keep it short (~2–3 KB) so an agent actually obeys it.

---

## 1. Ten Rules for Casual Brand X Cards

1. **Image first; 1-second scroll test.** Judge the visual before reading a single word of caption. If a cold viewer scrolling X does not immediately get the joke, mood, or visual pleasure - or has to decode what a prop symbolizes - cut it.
2. **Never lecture or pitch the product.** Daily vibe cards are brand presence, not product explainers. Avoid twisting everyday objects into forced technical analogies.
3. **Earn the right to live on your account.** Every card needs a natural reason *your brand* is posting it: (a) your logo or mascot natively in the scene, (b) shared culture from your real domain (`brand.json` -> `domain_focus`), or (c) a striking visual mood that fits a casual morning post. Never fabricate fake product UI widgets or progress bars in brand colors that look like an accidental launch teaser.
4. **Five open lanes, zero rigid quotas.** Pick whichever five ideas are strongest today:
   - **Native brand mark** - sunlight, condensation, shadows, reflections, or physical craft naturally *forming* your exact logo (never awkwardly pasted on).
   - **Mascot voice** *(if `mascot.enabled` is true)* - a relatable domain moment carried by your mascot, anchored to official reference PNGs.
   - **Domain / builder observation** - deadpan, instantly recognizable insider humor from your field.
   - **Clever graphic / sign / format spoof** - familiar real-world sign, notebook, keycap, calendar, or notice that lands in one beat.
   - **Pure visual craft** - tactile macro photography, surreal minimalist still life, or atmospheric mood piece that stops the scroll on its own.
5. **Exact logo geometry & deterministic corner marks.**
   - When your logo is the *subject*, pass the official logo PNG in `--refs` and verify every rule in `brand.json` -> `logo_geometry_rules`.
   - When a card is a pure visual or humor scene *without* your logo/mascot as the subject, pass `--corner-mark auto` so `render_card.py` composites your exact official PNG mark cleanly into the bottom-right corner using automatic contrast detection (never ask an image model to hallucinate a tiny corner watermark).
6. **Kill cozy sameness and stale clichés.** Vary mediums boldly across the 5 cards (macro photo, deadpan signage, editorial illustration, surreal still life, graphic design). Enforce the `trope_cooldown_days` window across recent `runs/*/pack.json` files so you never repeat the same visual gag twice in two weeks.
7. **Match real-world facts.** Any timely or market/industry joke must match actual current conditions rather than stale stereotypes.
8. **Route each card to the right engine:**
   - **`nb3` (`gemini-nano-banana-3`, `2K`)** - strongest for multi-reference brand fidelity (logos, merch, mascots) and **surgical edits** (fixing one localized defect on an otherwise strong render via `--refs card.png official_ref.png`).
   - **`sunburst` (`gpt-image-2.6-sunburst`, `high`)** - strong workhorse for tactile macro photography, physical objects, and moody editorial lighting.
   - **`html` (headless Chromium capture)** - reserved for razor-sharp typography, data graphics, or bespoke graphic layouts (never lazy flat boxes).
9. **Inspect every rendered PNG before writing captions.** Check: (a) 1-second cold read, (b) coherent 3D perspective and physics, (c) exact logo/mascot anatomy, (d) crisp typo-free text, (e) zero accidental launch-teaser vibe. Do at most 1 surgical fix per defective card.
10. **Captions react to the final pixels like a human.** Write 3 genuinely distinct short options *after* viewing the final image (`Warm / Morning`, `Deadpan / Witty`, `Engagement` or `Minimal`). Avoid AI-sounding slogans, em-dash chains, and explaining the joke.
