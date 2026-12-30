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
            (root/"intake").mkdir()
            (root/"intake/latest.json").write_text("{}")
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
                         work=dict(title="Test", kind="台劇", source="https://example.org/work"))
            broken = copy.deepcopy(entry)
            broken["image"]["photo"] = "photos/missing.jpg"
            other = copy.deepcopy(entry)
            other["image"]["license"] = "unconfirmed"
            korea = copy.deepcopy(entry)
            korea.update(market="korea", topics=["korea"])
            korea["work"]["kind"] = "韓劇"
            plan = dict(batch="test-batch", reviewedAt="2026-12-30", reviewer="assistant",
                        candidates=[broken,other,korea,entry,entry])
            first = stage(root, plan, path, "a"*40)
            self.assertEqual(first["after"], first["before"]+1)
            self.assertEqual([s["reason"] for s in first["skipped"]], ["missing_image","licence","needs_seven_taiwan_drama_actors","already_present"])
            self.assertIn("test_new", read(root/"hints.json")["entries"])
            again = stage(root, plan, path, "a"*40)
            self.assertEqual(again["files"], [])
            self.assertEqual(again["result"], "no_change")
            self.assertEqual(read(root/"intake/latest.json")["taiwanDramaRun"], ["test_new"])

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

    def test_cross_batch_drama_priority_no_extra_quota_or_non_drama_korea(self):
        from focus import allow_person, drama_run
        run = drama_run({})
        for i in range(6):
            allow_person(run,str(i),"actor","taiwan",["drama"],"台劇")
        run = drama_run({"taiwanDramaRun":list(run)})
        with self.assertRaisesRegex(ValueError,"needs_seven"):
            allow_person(run,"kr","actor","korea",["korea"],"韓劇")
        with self.assertRaisesRegex(ValueError,"needs_seven"):
            allow_person(run,"tw","singer","taiwan",[],"歌曲")
        for i in range(6,16):
            allow_person(run,str(i),"actor","taiwan",["drama"],"台劇")
        self.assertEqual(len(run),7)
        for role,topics,kind in [("singer",["korea"],"歌曲"),("actor",["korea"],"電影"),("actor",["drama"],"韓劇")]:
            with self.assertRaisesRegex(ValueError,"korean_drama_only"):
                allow_person(run,"bad",role,"korea",topics,kind)
        allow_person(run,"kr","actor","korea",["korea"],"韓劇")
        with self.assertRaisesRegex(ValueError,"needs_seven"):
            allow_person(run,"kr2","actor","korea",["korea"],"韓劇")
        self.assertFalse(run)

    def test_no_korea_backfill_for_missing_taiwan_photos(self):
        from collect import process
        visited = []
        def worker(name, market):
            visited.append(market)
            if market == "taiwan":
                raise ValueError("no_free_lead")
            return "picture","preview"
        queue = [("kr"+str(i),"korea") for i in range(9)]+[("tw"+str(i),"taiwan") for i in range(9)]
        process(queue,{},worker,lambda _:None,1000)
        self.assertEqual(visited,["taiwan"]*8)
        visited.clear()
        process(queue,{},worker,lambda _:None,1000,can_add_korea=True)
        self.assertEqual(visited,["taiwan"]*7+["korea"])
        visited.clear()
        process(queue[:9],{},worker,lambda _:None,1000)
        self.assertEqual(visited,[])

    def test_discovery_filters_existing_people_and_uses_a_saved_cursor(self):
        import json
        from discovery import discover, CATEGORIES
        from urllib.parse import parse_qs, urlparse
        state = {"rows":{"查過":{"status":"no_free_lead"}}}
        requests = []
        def get(url):
            fields = parse_qs(urlparse(url).query)
            requests.append(fields)
            def row(name):
                return {"title":name,"pageimage":"file.jpg","pageprops":{"wikibase_item":"Q21"}}
            result = {"query":{"pages":[row("新人"),row("舊題"),row("查過"),row("藤岡靛"),
                      dict(row("無照"),pageimage=""),dict(row("同名"),pageprops={"disambiguation":"","wikibase_item":"Q1"})]}}
            if len(requests)==1:
                result["continue"]={"gcmcontinue":"resume"}
            return json.dumps(result)
        self.assertEqual(discover(get,{"舊題","藤岡靛"},state,str,lambda _:None),{"新人":"file.jpg"})
        self.assertEqual(requests[1]["gcmcontinue"],["resume"])
        self.assertEqual(len(requests),3)
        self.assertEqual(set(state["categoryCursor"]),set(CATEGORIES))
        discover(get,set(),state,str,lambda _:None)
        self.assertEqual(len(requests),3)

    def test_directory_rate_limit_and_pause_apply_to_all_network_calls(self):
        from discovery import with_suggestions
        from collect import collect_batch, retry_time
        from unittest.mock import patch
        from urllib.error import HTTPError
        state = {}
        def refill(queue):
            return with_suggestions(queue,set(),state,1000,None,str,retry_time)
        with patch("builtins.print"), patch("discovery.discover",side_effect=HTTPError("https://example.org",429,"busy",{"Retry-After":"1200"},None)) as fetch, patch("discovery.time.time",return_value=1000):
            queue = [("演員","taiwan")]
            for now in (1000,1200):
                self.assertEqual(collect_batch(queue,state,None,lambda _:None,now,expand=refill),("cooldown",[]))
            self.assertEqual(state["resumeAfter"],2200)
            state["emptyRuns"] = 2
            self.assertEqual(collect_batch(queue,state,None,lambda _:None,2300,expand=refill),("paused",[]))
            self.assertEqual(fetch.call_count,1)

    def test_filtered_cast_suggestions_do_not_bypass_manual_or_market_limits(self):
        from discovery import with_suggestions
        from focus import select_due
        from unittest.mock import patch
        queue = [(str(i),"taiwan") for i in range(8)]+[("韓星","korea")]
        state = {"suggestions":{k:"file.jpg" for k in ["甲","乙","丙","丁","戊","己","庚"]},
                 "rows":{"己":{"due":5000}, "庚":{"due":999}}}
        with patch("builtins.print"), patch("discovery.discover"):
            result = with_suggestions(queue,{"甲"},state,1000,None,str,None)
        self.assertNotIn(("甲","taiwan"),result)
        self.assertNotIn(("己","taiwan"),result)
        self.assertIn(("庚","taiwan"),result)
        self.assertEqual([p for p,m in select_due(result,False,8)],["0","1","2","3","乙","丙","丁","戊"])
        self.assertEqual(sum(m=="korea" for p,m in select_due(result,True,8)),1)
