"""Check that a recorded alternative review belongs to this exact portrait."""
import json
import re
from pathlib import Path

STAGES = ["eyes", "nose", "mouth", "chin", "full"]


def source_and_stages_checked(singer: Path, q: dict) -> bool:
    """A software-assisted review may never claim the human-reviewed flag."""
    batch = q.get("reviewBatch")
    if (not isinstance(batch, str) or not re.fullmatch(r"[a-z0-9-]+", batch)
            or q.get("humanReviewed") is not False
            or q.get("photoStatus") != "source_and_stages_checked"):
        return False
    try:
        doc = json.loads((singer / "batches" / f"{batch}-review.json").read_text(encoding="utf-8"))
        if (doc["schemaVersion"] != 1 or doc["batch"] != batch or doc["reviewer"] != "assistant"
                or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", doc["reviewedAt"])):
            return False
        rows = [e for e in doc["entries"] if e["photo"] == q["photo"]]
        if len(rows) != 1:
            return False
        e = rows[0]
        a = q["attribution"]
        return bool(
            all(e[k] == q[k] for k in ("id", "name", "gameSha256", "reveal"))
            and all(e[k] == a[k] for k in ("source", "artist", "license"))
            and e["source"].startswith("https://commons.wikimedia.org/wiki/File:")
            and e["originalUrl"].startswith("https://upload.wikimedia.org/wikipedia/commons/")
            and e["title"].strip() and e["caption"].strip()
            and re.fullmatch(r"[a-f0-9]{64}", e["originalSha256"])
            and e["stagesChecked"] == STAGES
            and e["reviewNote"] == q["recognitionContext"] and len(e["reviewNote"].strip()) >= 25
            and len(e["crop"]) == 4 and all(type(v) is int and v >= 0 for v in e["crop"])
            and e["crop"][2] > 0 and e["crop"][3] == round(e["crop"][2] * 1.2)
        )
    except (OSError, ValueError, AttributeError, KeyError, TypeError):
        return False
