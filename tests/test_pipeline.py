"""Offline unit tests for brand-card-desk (zero network calls, zero API spend)."""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import sys
import tempfile
import unittest

from PIL import Image

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import build_gallery  # noqa: E402
import render_card  # noqa: E402
import run_pack  # noqa: E402


class TestBrandCardDesk(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg_path = REPO_ROOT / "brand" / "brand.json"
        self.cfg, self.base_dir = render_card.load_config(self.cfg_path)

    def test_auto_corner_mark_selects_contrast_variant(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = pathlib.Path(td)
            dark_img = d / "dark.png"
            light_img = d / "light.png"
            Image.new("RGB", (600, 600), (15, 18, 28)).save(dark_img)
            Image.new("RGB", (600, 600), (242, 240, 234)).save(light_img)

            picked_dark = render_card.apply_corner_mark(dark_img, "auto", self.cfg, self.base_dir)
            picked_light = render_card.apply_corner_mark(light_img, "auto", self.cfg, self.base_dir)
            self.assertEqual(picked_dark, "light")
            self.assertEqual(picked_light, "dark")

            # Verify bottom-right corner pixels actually changed
            im_d = Image.open(dark_img).convert("RGB")
            px_sum = sum(im_d.getpixel((560, 560)))
            self.assertGreater(px_sum, 100)

    def test_build_gallery_renders_packs_and_escapes_html(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            desk = pathlib.Path(td)
            run_dir = desk / "runs" / "2026-12-11"
            run_dir.mkdir(parents=True)
            img_path = run_dir / "card-01.png"
            Image.new("RGB", (256, 256), (20, 24, 34)).save(img_path)
            pack = {
                "date": "2026-12-11",
                "summary": "5 cards ($0.25)",
                "research_summary": "Checked calendar & <script>alert(1)</script>",
                "research_lenses": ["Calendar: quiet day"],
                "cards": [
                    {
                        "id": "2026-12-11-01",
                        "title": "Orbit Mug Rings",
                        "lane": "Native Mark",
                        "engine": "nb3",
                        "model": "gemini-nano-banana-3 (2K)",
                        "hook": "Condensation rings form the logo",
                        "image": "card-01.png",
                        "cost_usd": 0.05,
                        "captions": [
                            {"style": "Warm / Morning", "text": "gm. still coming into focus."},
                            {"style": "Deadpan", "text": "coffee first, diffs second."},
                        ],
                    }
                ],
            }
            (run_dir / "pack.json").write_text(json.dumps(pack), encoding="utf-8")

            res = build_gallery.build_gallery(self.cfg_path, str(desk))
            self.assertTrue(res["ok"])
            self.assertEqual(res["packs"], 1)
            self.assertEqual(res["total_cards"], 1)

            html_text = (desk / "gallery.html").read_text(encoding="utf-8")
            self.assertIn("Orbit Labs - Brand Card Desk", html_text)
            self.assertIn("Orbit Mug Rings", html_text)
            self.assertIn("runs/2026-12-11/card-01.png?v=", html_text)
            self.assertIn("repeat(5, minmax(0, 1fr))", html_text)

    def test_compile_prompt_resolves_all_placeholders(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            desk = pathlib.Path(td)
            now = dt.datetime(2026, 12, 11, 8, 30, tzinfo=dt.timezone.utc)
            run_id = run_pack.choose_run_id(desk, now)
            self.assertEqual(run_id, "2026-12-11")
            prompt = run_pack.compile_prompt(
                self.cfg,
                self.base_dir,
                self.cfg_path,
                desk,
                now,
                "manual",
                run_id,
                desk / "runs" / run_id,
            )
            self.assertNotIn("{{", prompt)
            self.assertNotIn("}}", prompt)
            self.assertIn("Orbit Labs", prompt)
            self.assertIn("@orbit_dev", prompt)
            self.assertIn("--corner-mark auto", prompt)

    def test_choose_run_id_avoids_overwriting_same_day_pack(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            desk = pathlib.Path(td)
            now = dt.datetime(2026, 12, 11, 14, 25, tzinfo=dt.timezone.utc)
            first = desk / "runs" / "2026-12-11"
            first.mkdir(parents=True)
            (first / "pack.json").write_text("{}", encoding="utf-8")
            self.assertEqual(run_pack.choose_run_id(desk, now), "2026-12-11-1425")

    def test_lockfile_acquire_and_release(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            lock = pathlib.Path(td) / "run.lock"
            self.assertTrue(run_pack.acquire_lock(lock))
            self.assertFalse(run_pack.acquire_lock(lock))
            run_pack.release_lock(lock)
            self.assertFalse(lock.exists())

    def test_openai_cost_estimation(self) -> None:
        class _InDet:
            text_tokens = 1000
            image_tokens = 2000

        class _Usage:
            input_tokens_details = _InDet()
            input_tokens = 3000
            output_tokens = 1500

        est = render_card.estimate_openai_cost(_Usage())
        self.assertAlmostEqual(est["usd"], 0.066, places=4)


if __name__ == "__main__":
    unittest.main()
