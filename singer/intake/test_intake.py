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

    def test_rate_limit_saves_progress_and_never_hammers_host(self):
        from collect import process
        from urllib.error import HTTPError
        visited, saved = [], []
        def lookup(name, _):
            visited.append(name)
            if name == "busy":
                raise HTTPError("https://example.org",429,"busy",{"Retry-After":"1800"},None)
            return "file", "preview"
        def checkpoint(data):
            saved.append(copy.deepcopy(data))
        leads = [(n,"taiwan") for n in ("good","busy","later")]
        self.assertEqual(process(leads,{},lookup,checkpoint,1000)[0], "cooldown")
        self.assertEqual(visited, ["good","busy"])
        restored = saved[-1]
        self.assertEqual(restored["rows"]["good"]["status"],"preview")
        self.assertEqual(restored["resumeAfter"],2800)
        self.assertEqual(process(leads,restored,lookup,checkpoint,2799),("cooldown",[]))
        process(leads,restored,lookup,checkpoint,2801,limit=1)
        self.assertEqual(visited,["good","busy","later"])

    def test_timeout_moves_to_next_and_caps_retries(self):
        from collect import process
        state = {}
        def worker(name,market):
            if name == "bad":
                raise TimeoutError()
            return "file","preview"
        queue = [("bad","taiwan"),("ok","taiwan")]
        for now in (1000,5000,9000,13000):
            process(queue,state,worker,lambda _:None,now)
        self.assertEqual(state["rows"]["ok"]["tries"],1)
        self.assertEqual(state["rows"]["bad"]["tries"],3)
        self.assertEqual(state["rows"]["bad"]["status"],"hold:TimeoutError")

    def test_two_empty_batches_pause_only_network_until_queue_change_or_manual_resume(self):
        from collect import collect_batch
        state = {}
        visited = []
        def failing(name,market):
            visited.append(name)
            raise TimeoutError()
        def lookup(name,market):
            return "file","preview"
        queue = [("stuck","taiwan")]
        for now in (1000,5000,9000):
            result = collect_batch(queue,state,failing,lambda _:None,now)
        self.assertEqual((result,visited), (("paused",[]),["stuck","stuck"]))
        manual = copy.deepcopy(state)
        collect_batch(queue,manual,lookup,lambda _:None,9000,manual=True)
        self.assertEqual(manual["emptyRuns"],0)
        collect_batch(queue+[("new","taiwan")],state,lookup,lambda _:None,9000)
        self.assertEqual(state["rows"]["new"]["status"],"preview")
        self.assertEqual(state["emptyRuns"],0)
