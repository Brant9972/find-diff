"""Check the current assistant-reviewed batch even if old portraits lack evidence."""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from rights_release_gate import validate, source_and_stages_checked

SINGER = ROOT / "singer"
BATCH = "tw-kr-20261229"


def read(name):
    return json.loads((SINGER / name).read_text(encoding="utf-8"))


class PortraitRelease(unittest.TestCase):
    def test_review_is_bound_to_exact_portrait(self):
        row = next(q for q in read("actors.json")["questions"] if q.get("reviewBatch") == BATCH)
        self.assertTrue(source_and_stages_checked(SINGER, row))
        for key, change in [("name", "other"), ("humanReviewed", True), ("reviewBatch", "../bad"),
                            ("gameSha256", "0"*64), ("photo", "photos/other.jpg"),
                            ("recognitionContext", "unverified")]:
            self.assertFalse(source_and_stages_checked(SINGER, dict(row, **{key: change})), key)
        for field in ("license", "artist", "source"):
            other = copy.deepcopy(row)
            other["attribution"][field] = "other"
            self.assertFalse(source_and_stages_checked(SINGER, other))
        other = copy.deepcopy(row)
        other["reveal"]["eyes"][1] += .01
        self.assertFalse(source_and_stages_checked(SINGER, other))

    def test_every_batch_photo_passes_release_checks(self):
        evidence = read(f"batches/{BATCH}-review.json")["entries"]
        roster = {q["id"]: q for f in ("questions", "actors", "variety")
                  for q in read(f + ".json")["questions"]}
        alternates = read("photo-variants.json")
        items = [q for q in roster.values() if q.get("reviewBatch") == BATCH]
        self.assertEqual(len(items), 30)
        for pid, rows in alternates.items():
            for pic in rows:
                if pic.get("reviewBatch") == BATCH:
                    items.append({**pic, "id": pid, "name": roster[pid]["name"]})
        self.assertEqual(len(items), 37)
        self.assertCountEqual([(q["id"], q["photo"]) for q in items],
                              [(e["id"], e["photo"]) for e in evidence])
        self.assertEqual(len({p["gameSha256"] for p in items}), len(items))
        self.assertEqual(len({p["attribution"]["source"] for p in items}), len(items))
        for q in items:
            self.assertTrue(source_and_stages_checked(SINGER, q), q["id"])
        errors, _ = validate(ROOT)
        ids = {q["id"] for q in items}
        self.assertFalse([e for e in errors if any(pid in e for pid in ids)])
        print(f"Validated {len(items)} reviewed images. Full historical checks are separate.")


if __name__ == "__main__":
    unittest.main()
