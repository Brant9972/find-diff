"""Run the full evidence validator. Report exactly unchanged historical issues separately."""
import hashlib
import json
import os
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "singer/expansion-1500"))
from rights_release_gate import validate, BANKS

REFERENCE = "007ecdde2e4f48e12cf0979ff3f204a9e5861993"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def fingerprints(root, ids):
    bank_records = defaultdict(list)
    for role, rel in BANKS:
        for q in load(root / rel)["questions"]:
            if q["id"] in ids:
                bank_records[q["id"]].append((role, q))
    s = root / "singer"
    hints = load(s / "hints.json")["entries"]
    variants = load(s / "photo-variants.json")
    out = {}
    for pid, rows in bank_records.items():
        images = [q for _, q in rows] + variants.get(pid, [])
        paths = [(s / q["photo"]).resolve() for q in images]
        if any(not p.is_relative_to((s / "photos").resolve()) or not p.is_file() for p in paths):
            continue
        out[pid] = (rows, hints.get(pid), variants.get(pid), [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths])
    return out


def classify(errors, previous_errors, current, previous):
    remaining = Counter(previous_errors)
    inherited, failures = [], []
    for line in errors:
        pid = line.split(":", 1)[0]
        if pid in previous and previous[pid] == current.get(pid) and remaining[line]:
            remaining[line] -= 1
            inherited.append(line)
        else:
            failures.append(line)
    return inherited, failures


def run(reference):
    sha = subprocess.check_output(["git", "-C", str(reference), "rev-parse", "HEAD"], text=True).strip()
    if sha != REFERENCE:
        raise SystemExit("Wrong reference checkout")
    subprocess.run(["git", "-C", str(reference), "diff", "--exit-code", "HEAD", "--", "singer"], check=True)
    previous_errors, _ = validate(reference)
    errors, _ = validate(ROOT)
    ids = {line.split(":", 1)[0] for line in previous_errors}
    current, previous = fingerprints(ROOT, ids), fingerprints(reference, ids)
    prior, failures = classify(errors, previous_errors, current, previous)
    total = len({line.split(":", 1)[0] for line in prior})
    for line in prior:
        print("HISTORICAL", line)
    for line in failures:
        print("FAIL", line)
    summary = f"Unchanged historical findings: {len(prior)} across {total} IDs. New or changed failures: {len(failures)}."
    print(("::warning::" if prior else "") + summary)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as report:
            report.write(summary+"\n\nFull inventory remains available via manual workflow dispatch.\n")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve())
