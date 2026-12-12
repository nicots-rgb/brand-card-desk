"""Exercise the runner with synthetic packs, the real gallery and no network."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_pack


class PackTests(unittest.TestCase):
    def exercise(self, fault="", count=2, trigger="scheduled"):
        with tempfile.TemporaryDirectory() as tmp:
            desk = Path(tmp)
            config = desk / "sample.json"
            config.write_text(json.dumps(dict(cards_per_run=count)), encoding="utf-8")
            gallery = desk / "gallery.html"
            gallery.write_text("previous", encoding="utf-8")

            def generator(cmd, **kwargs):
                if fault == "timeout":
                    raise subprocess.TimeoutExpired(cmd, 60)
                folder, = (desk / "runs").iterdir()
                self.assertIn(f"card-{count:02}.png", cmd[-1])
                cards = []
                for i in range(1, count + 1):
                    image = folder / f"card-{i:02}.png"
                    Image.new("RGB", (8, 8)).save(image)
                    cards.append(dict(id=str(i), title="sample", image=image.name,
                                      captions=[dict(text=str(j)) for j in range(3)]))
                if fault == "short":
                    cards.pop()
                if fault == "caption":
                    cards[0]["captions"][0]["text"] = " "
                if fault == "corrupt":
                    image.write_bytes(b"bad")
                if fault == "duplicate":
                    cards[1]["image"] = cards[0]["image"]
                if fault == "outside":
                    cards[0]["image"] = "../card-01.png"
                if fault != "missing":
                    pack = dict(date=folder.name, cards=cards)
                    (folder / "pack.json").write_text(json.dumps(pack), encoding="utf-8")
                output = "bad json" if fault == "json" else json.dumps({"is_error": fault == "agent"})
                return subprocess.CompletedProcess(cmd, 1 if fault == "exit" else 0, output, "retained")

            def build(*args, **kwargs):
                if fault == "gallery":
                    raise OSError("gallery unavailable")
                if fault == "stale":
                    return {"ok": True}
                return real_gallery(*args, **kwargs)

            real_gallery = run_pack.build_gallery
            argv = ["desk", "--config", str(config), "--desk", str(desk),
                    "--trigger", trigger, "--agent-exe", "fake"]
            with patch.object(sys, "argv", argv), patch.object(subprocess, "run", side_effect=generator), \
                    patch.object(run_pack, "build_gallery", side_effect=build):
                self.assertEqual(run_pack.main(), int(bool(fault)))
            self.assertFalse((desk / "run.lock").exists())
            status = (desk / "LAST-STATUS.txt").read_text(encoding="utf-8")
            js = (desk / "status.js").read_text(encoding="utf-8").split(" = ", 1)[1]
            verdict = "FAILED" if fault else "OK"
            self.assertTrue(status.startswith("Status: " + verdict), status)
            self.assertEqual(json.loads(js.rstrip(";\n"))["last_status"], verdict)
            page = gallery.read_text(encoding="utf-8")
            if fault:
                self.assertEqual(page, "previous")
                log = next((desk / "logs").glob("*.log")).read_text(encoding="utf-8")
                if fault != "timeout":
                    self.assertIn("retained", log)
                self.assertIn("FAILED:", log)
            else:
                self.assertIn(f"Cards: {count}", status)
                self.assertIn(f"card-{count:02}.png?v=", page)

    def test_manual(self): self.exercise(trigger="manual", count=10)
    def test_scheduled(self): self.exercise(count=5)
    def test_nonzero(self): self.exercise("exit")
    def test_bad_response(self): self.exercise("json")
    def test_agent_error(self): self.exercise("agent")
    def test_missing_pack(self): self.exercise("missing")
    def test_partial_pack(self): self.exercise("short")
    def test_blank_caption(self): self.exercise("caption")
    def test_corrupt_png(self): self.exercise("corrupt")
    def test_duplicate_image(self): self.exercise("duplicate")
    def test_path_outside_run(self): self.exercise("outside")
    def test_gallery_failure(self): self.exercise("gallery")
    def test_stale_gallery(self): self.exercise("stale")
    def test_timeout(self): self.exercise("timeout")
