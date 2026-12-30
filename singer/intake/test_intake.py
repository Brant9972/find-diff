"""Failure isolation using real release metadata and disposable files."""
import copy
import shutil
import tempfile
import unittest
from pathlib import Path

from check_release import classify
from stage import ROOT, read, stage


class IntakeTests(unittest.TestCase):
    def test_only_identical_old_errors_are_classified_as_legacy(self):
        known = ["a: missing evidence", "b: missing evidence"]
        now = known+["a: new problem", "c: missing evidence", "bad baseline"]
        old, fail = classify(now, known, {"a": "same", "b": "edited"}, {"a": "same", "b": "old"})
        self.assertEqual(old, known[:1])
        self.assertEqual(fail, now[1:])

    def test_single_bad_row_and_duplicate_do_not_block_a_good_row_or_repeat_a_write(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            root = path / "singer"
            root.mkdir()
            for file in [*ROOT.glob("*.json"), ROOT/"quiz-catalog.js", ROOT/"index.html"]:
                shutil.copy(file, root/file.name)
            (root/"expansion-1500").mkdir()
            shutil.copy(ROOT/"expansion-1500/rights-audit-20261031.json", root/"expansion-1500")
            # Synthetic data stays inside the test directory. No network or real uploads.
            image = read(ROOT/"batches/pilot-20261230-review.json")["entries"][0]
            image.update(id="test_new", name="檢查流程測試人物", photo="photos/test.jpg",
                         source="https://commons.wikimedia.org/wiki/File:Synthetic.jpg")
            from PIL import Image
            import hashlib
            Image.new("RGB", (600,720), "navy").save(path/"test.jpg")
            image["gameSha256"] = hashlib.sha256((path/"test.jpg").read_bytes()).hexdigest()
            entry = dict(image=image, decision="checked", aliases=[], market="taiwan", tier=1, role="actor",
                         profile="https://example.org/profile", audienceSource="https://example.org/audience",
                         topics=["drama"], reason="This is an offline test fixture only.",
                         work=dict(title="Test", kind="film", source="https://example.org/work"))
            broken = copy.deepcopy(entry)
            broken["image"]["photo"] = "photos/missing.jpg"
            other = copy.deepcopy(entry)
            other["image"]["license"] = "unconfirmed"
            plan = dict(batch="test-batch", reviewedAt="2026-12-30", reviewer="assistant",
                        candidates=[broken,other,entry,entry])
            first = stage(root, plan, path, "a"*40)
            self.assertEqual(first["after"], first["before"]+1)
            self.assertEqual([s["reason"] for s in first["skipped"]], ["missing_image","licence","already_present"])
            self.assertIn("test_new", read(root/"hints.json")["entries"])
            again = stage(root, plan, path, "a"*40)
            self.assertEqual(again["files"], [])
            self.assertEqual(again["result"], "no_change")
