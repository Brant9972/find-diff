"""Fail closed for NEW or MODIFIED expansion-1500 live portraits.

The 2026-11-02 baseline freezes old metadata debt, NOT legal clearance.
It allows unchanged historical entries to remain playable while preventing
future unreviewed or rights-unclear expansion photos from silently landing.
"""
import argparse
import copy
import hashlib
import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image, UnidentifiedImageError
from portrait_evidence import source_and_stages_checked

BANKS = ("questions.json", "actors.json", "variety.json")
SNAPSHOT_FIELDS = ("id", "name", "photo", "photoStatus", "eligibility",
                   "humanReviewed", "gameSha256", "photoSha256", "reveal")
ATTR_FIELDS = ("source", "artist", "license", "licenseUrl")
STAGES = ("eyes", "nose", "mouth", "chin", "full")
CC = re.compile(r"^CC (BY|BY-SA) (1\.0|2\.0|2\.5|3\.0|4\.0)$", re.I)
SHA256 = re.compile(r"^[0-9a-f]{64}$", re.I)
QID = re.compile(r"^Q[1-9][0-9]*$")
IDENTITY_BASELINE_GIT_BLOB = "ff9e80a8e586f34113d2b32174ed08530c643c69"


def normalized_answer(value):
    """Match whole playable answers, never substrings (家家 != 家家美食)."""
    return unicodedata.normalize("NFKC", str(value or "")).strip().casefold()


def playable_answers(entry):
    aliases = entry.get("aliases")
    if not isinstance(aliases, list):
        aliases = []
    return {normalized_answer(answer) for answer in
            [entry.get("name"), *aliases] if isinstance(answer, str)
            and normalized_answer(answer)}


def identity_snapshot(bank, entry):
    """Frozen accepted answers and identity IDs, separate from photo rights."""
    return {
        "id": entry.get("id"),
        "bank": bank,
        "name": entry.get("name"),
        "aliases": copy.deepcopy(entry.get("aliases") or []),
        "wikidataId": entry.get("wikidataId") or None,
        "wikidataQid": entry.get("wikidataQid") or None,
    }


def snapshot(bank, entry):
    row = {"bank": bank}
    for key in SNAPSHOT_FIELDS:
        row[key] = copy.deepcopy(entry.get(key))
    attribution = entry.get("attribution") or {}
    for key in ATTR_FIELDS:
        row[key] = attribution.get(key)
    return row


def git_blob_sha(path):
    """Git blob identity for unchanged-file detection; not a rights proof."""
    data = path.read_bytes()
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\x00" + data).hexdigest()


def license_ok(attribution):
    label = str(attribution.get("license") or "").strip()
    url = str(attribution.get("licenseUrl") or "").strip()
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname not in (
            "creativecommons.org", "www.creativecommons.org"):
        return False
    path = parsed.path.rstrip("/")
    if label.upper() in ("CC0", "CC0 1.0"):
        return path == "/publicdomain/zero/1.0"
    match = CC.fullmatch(label)
    if not match:
        return False
    family, version = match.groups()
    return path == f"/licenses/{family.lower()}/{version}"


def verify_reveal(reveal):
    if not isinstance(reveal, dict):
        return False
    for stage in STAGES:
        coords = reveal.get(stage)
        if not isinstance(coords, list) or len(coords) != 4:
            return False
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool)
                   and 0 <= v <= 1 for v in coords):
            return False
        if coords[0] >= coords[2] or coords[1] >= coords[3]:
            return False
    return reveal["full"] == [0, 0, 1, 1] and all(
        a[0] >= b[0] and a[1] >= b[1] and a[2] <= b[2] and a[3] < b[3]
        for a, b in zip((reveal[s] for s in STAGES[:-1]),
                        (reveal[s] for s in STAGES[1:])))


def validate(banks, baseline, root, hints, identity_baseline=None):
    if baseline.get("schemaVersion") != 1 or not re.fullmatch(
            r"[0-9a-f]{40}", baseline.get("baselineMainSha", "")):
        raise ValueError("Invalid pinned baseline SHA")
    old = {}
    for item in baseline.get("people", []):
        pid = item["id"]
        if pid in old:
            raise ValueError(f"Duplicate baseline ID: {pid}")
        old[pid] = item
    found = {}
    # Include ALL playable banks and aliases before testing a new/changed
    # expansion portrait. A former name can already be an accepted answer
    # even when the other person's canonical name is different.
    answer_index, qid_index = {}, {}
    for source_bank in BANKS:
        for existing in banks[source_bank]:
            existing_id = str(existing.get("id") or "")
            for answer in playable_answers(existing):
                answer_index.setdefault(answer, set()).add(existing_id)
            for field in ("wikidataId", "wikidataQid"):
                qid = existing.get(field)
                if isinstance(qid, str) and QID.fullmatch(qid):
                    qid_index.setdefault(qid, set()).add(existing_id)
    errors, new_ids, legacy_debt = [], [], []
    for bank in BANKS:
        for entry in banks[bank]:
            pid = str(entry.get("id") or "")
            if not pid.startswith("t1500_"):
                continue
            if pid in found:
                errors.append(f"{pid}: duplicate ID across banks")
                continue
            found[pid] = bank
            previous = old.get(pid)
            if previous is not None:
                pinned = previous.get("photoGitBlobSha")
                if not isinstance(pinned, str) or not re.fullmatch(r"[0-9a-f]{40}", pinned):
                    errors.append(f"{pid}: missing or invalid baseline photo Git blob SHA")
                photo_path = (root / str(entry.get("photo") or "")).resolve()
                same_pixels = (isinstance(pinned, str)
                               and bool(re.fullmatch(r"[0-9a-f]{40}", pinned))
                               and photo_path.is_relative_to(root.resolve())
                               and photo_path.is_file()
                               and git_blob_sha(photo_path) == pinned)
                same_metadata = snapshot(bank, entry) == {
                    key: value for key, value in previous.items()
                    if key != "photoGitBlobSha"
                }
                if identity_baseline is not None:
                    pinned_identity = identity_baseline.get(pid)
                    if pinned_identity is None:
                        errors.append(f"{pid}: missing frozen identity snapshot")
                        same_metadata = False
                    elif identity_snapshot(bank, entry) != pinned_identity:
                        # Alias-only or QID-only edits must not bypass the
                        # historical portrait release gate.
                        same_metadata = False
            else:
                same_pixels = same_metadata = False
            # A JPEG overwritten at the same path, or altered reveal geometry,
            # must not inherit an old metadata-only release exemption.
            if previous is not None and same_pixels and same_metadata:
                if entry.get("humanReviewed") is not True or not license_ok(entry.get("attribution") or {}):
                    legacy_debt.append(pid)
                continue
            new_ids.append(pid)
            if pid in old and old[pid]["bank"] != bank:
                errors.append(f"{pid}: unexpected bank move requires manual review")
            aliases = entry.get("aliases")
            if (not isinstance(aliases, list)
                    or normalized_answer(entry.get("name")) not in playable_answers(
                        {"aliases": aliases})):
                errors.append(f"{pid}: canonical name missing from accepted aliases")
            for answer in sorted(playable_answers(entry)):
                others = sorted(answer_index.get(answer, set()) - {pid})
                if others:
                    errors.append(
                        f"{pid}: playable name/alias {answer!r} already belongs to {others}")
            for field in ("wikidataId", "wikidataQid"):
                qid = entry.get(field)
                if qid is not None and qid != "":
                    if not isinstance(qid, str) or not QID.fullmatch(qid):
                        errors.append(f"{pid}: invalid {field}")
                    else:
                        others = sorted(qid_index.get(qid, set()) - {pid})
                        if others:
                            errors.append(f"{pid}: Wikidata {qid} already belongs to {others}")
            attr = entry.get("attribution") or {}
            human = entry.get("humanReviewed") is True and entry.get("photoStatus") in ("reviewed", "manually_reviewed_source_and_photo")
            if not human and not source_and_stages_checked(root, entry):
                errors.append(f"{pid}: human-reviewed portrait flag/status missing or source/stage evidence incomplete")
            if entry.get("eligibility") not in ("approved", "curated_reviewed"):
                errors.append(f"{pid}: eligibility must be approved")
            if not license_ok(attr) or not str(attr.get("artist") or "").strip():
                errors.append(f"{pid}: valid CC license URL and named author required")
            source = urlsplit(str(attr.get("source") or ""))
            if source.scheme != "https" or not source.hostname:
                errors.append(f"{pid}: HTTPS source page required")
            if not verify_reveal(entry.get("reveal")):
                errors.append(f"{pid}: invalid five-stage reveal")
            path = str(entry.get("photo") or "")
            target = (root / path).resolve()
            if not path.startswith("photos/") or target.suffix.lower() not in (".jpg", ".jpeg") or not target.is_relative_to(root.resolve()) or not target.is_file():
                errors.append(f"{pid}: actual JPEG portrait missing or outside photos/")
            else:
                actual = hashlib.sha256(target.read_bytes()).hexdigest()
                declared = entry.get("gameSha256") or entry.get("photoSha256")
                if not isinstance(declared, str) or not SHA256.fullmatch(declared) or actual != declared.lower():
                    errors.append(f"{pid}: game JPEG SHA-256 missing or differs from actual bytes")
                # A matching hash does not prove that a file is a usable game
                # portrait. Validate the actual encoded pixels, not just its
                # .jpg extension or metadata, before allowing a new release.
                try:
                    with Image.open(target) as image:
                        if image.format != "JPEG":
                            errors.append(f"{pid}: game portrait must be JPEG")
                        if image.size != (600, 720):
                            errors.append(f"{pid}: game JPEG must be 600x720, got {image.size}")
                        image.verify()
                    with Image.open(target) as image:
                        image.load()
                except (OSError, ValueError, UnidentifiedImageError,
                        Image.DecompressionBombError) as exc:
                    errors.append(f"{pid}: game JPEG cannot be decoded: {exc}")
            mode = {"questions.json": "singer", "actors.json": "actor", "variety.json": "variety"}[bank]
            hint = (hints.get("entries") or {}).get(pid, {}).get(mode) or {}
            if not str(hint.get("title") or "").strip():
                errors.append(f"{pid}: verified work hint missing for {mode}")
    for pid in old:
        if pid not in found:
            errors.append(f"{pid}: baseline expansion person removed; manual release review required")
    return {"baselineMainSha": baseline["baselineMainSha"],
            "baselinePeople": len(old), "newOrChangedEntries": sorted(new_ids),
            "unchangedLegacyMetadataDebt": sorted(legacy_debt),
            "errors": errors, "certifiesPhotoRights": False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("singer"))
    args = parser.parse_args()
    root = args.root
    banks = {b: json.loads((root / b).read_text(encoding="utf-8"))["questions"] for b in BANKS}
    baseline = json.loads((root / "qa-expansion-baseline-20261102.json").read_text(encoding="utf-8"))
    hints = json.loads((root / "hints.json").read_text(encoding="utf-8"))
    identity_path = root / "qa-expansion-identity-baseline-20261102.json"
    if git_blob_sha(identity_path) != IDENTITY_BASELINE_GIT_BLOB:
        raise ValueError("Frozen identity baseline was changed")
    identity_data = json.loads(identity_path.read_text(encoding="utf-8"))
    if (identity_data.get("schemaVersion") != 1
            or identity_data.get("baselineMainSha") !=
            "de474b7b1b691ac3a98444bdbff48731fe568764"):
        raise ValueError("Invalid frozen identity baseline")
    identity_rows = identity_data.get("people", [])
    identity_baseline = {row["id"]: row for row in identity_rows}
    if len(identity_rows) != len(identity_baseline):
        raise ValueError("Duplicate IDs in frozen identity baseline")
    result = validate(banks, baseline, root, hints, identity_baseline)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
