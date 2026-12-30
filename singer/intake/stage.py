"""Stage one small, explicitly reviewed batch in a disposable checkout. Never pushes."""
import argparse
import collections
import datetime
import hashlib
import io
import json
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import unquote, urlsplit

from PIL import Image
from focus import TW_KINDS, allow_person, drama_run

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "expansion-1500"))
import rights_audit

ROLES = {"singer": ("questions", "roster", "singers"),
         "actor": ("actors", "actors-roster", "actors"),
         "variety": ("variety", "variety-roster", "variety")}
STAGES = ["eyes", "nose", "mouth", "chin", "full"]


def key(value):
    return "".join(c for c in unicodedata.normalize("NFKC", value).casefold() if c.isalnum())


def source_key(url):
    return unquote(url.split("/wiki/")[-1]).replace("_", " ").casefold()


def require(condition, why):
    if not condition:
        raise ValueError(why)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump(obj, spaces=2):
    return json.dumps(obj, indent=spaces, ensure_ascii=False) + "\n"


def check_image(m, folder):
    require(m["stagesChecked"] == STAGES and len(m["reviewNote"].strip()) >= 25, "five_stage_review")
    require(m["source"].startswith("https://commons.wikimedia.org/wiki/File:") and
            m["originalUrl"].startswith("https://upload.wikimedia.org/wikipedia/commons/") and
            re.fullmatch(r"[a-f0-9]{64}", m["originalSha256"]), "original_evidence")
    require(all(m[k].strip() for k in ["caption", "artist", "title", "credit"]), "missing_credit")
    match = re.fullmatch(r"CC (BY|BY-SA) (2\.0|2\.5|3\.0|4\.0)", m["license"])
    require(match and m["licenseUrl"].rstrip("/") ==
            f"https://creativecommons.org/licenses/{match[1].lower()}/{match[2]}", "licence")
    crop = m["crop"]
    require(len(crop) == 4 and all(type(x) is int and x >= 0 for x in crop) and
            crop[2] >= 160 and crop[3] == round(1.2 * crop[2]), "crop")
    previous = None
    for name in STAGES:
        r = m["reveal"][name]
        l, t, right, b = r
        require(0 <= l < right <= 1 and 0 <= t < b <= 1, "mask_bounds")
        if previous:
            require(l <= previous[0] and t <= previous[1] and right >= previous[2] and b > previous[3], "mask_order")
        previous = r
    require(previous == [0, 0, 1, 1], "full_mask")
    path = folder / Path(m["photo"]).name
    require(path.is_file() and not path.is_symlink(), "missing_image")
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == m["gameSha256"], "changed_image")
    with Image.open(io.BytesIO(raw)) as img:
        require(img.format == "JPEG" and img.size == (600, 720), "bad_jpeg")
        img.load()
    return raw


def stage(root, plan, assets, base):
    batch, stamp = plan["batch"], plan["reviewedAt"]
    require(re.fullmatch("[a-z0-9-]+", batch) and plan["reviewer"] == "assistant", "review_identity")
    datetime.date.fromisoformat(stamp)
    require(re.fullmatch("[0-9a-f]{40}", base), "base_sha")
    require(1 <= len(plan["candidates"]) <= 25, "batch_size")
    names = [n for bank, roster, _ in ROLES.values() for n in (bank, roster)]
    names += ["photo-variants", "eligibility-review", "hints", "hint-candidates",
              "primary-market-audit", "regional-draw-policy"]
    data = {n: read(root / (n + ".json")) for n in names}
    script = (root / "quiz-catalog.js").read_text()
    prefix, rest = script.split("const catalog=", 1)
    obj, suffix = rest.split(";\n if(typeof module", 1)
    catalog = json.loads(obj)
    topics = {t["mode"]: t["ids"] for t in catalog["topics"]}
    people, blocked, files, sources, hashes = {}, set(), set(), set(), set()

    def remember_image(q):
        files.add(q["photo"])
        sources.add(source_key(q["attribution"]["source"]))
        hashes.add(q.get("gameSha256") or q.get("photoSha256"))

    for bank, roster, field in ROLES.values():
        for q in data[bank]["questions"]:
            people[q["id"]] = q
            remember_image(q)
        for q in data[bank]["questions"] + data[bank].get("quarantined", []) + data[roster][field]:
            blocked.update(key(n) for n in [q["name"], *q.get("aliases", [])])
    for q in data["eligibility-review"]["entries"].values():
        if q.get("name"):
            blocked.add(key(q["name"]))
    for images in data["photo-variants"].values():
        for q in images:
            remember_image(q)
    rejected = {source_key(q["source"]) for q in read(root / "photo-review.json")["rejected"]}
    markets = data["regional-draw-policy"]["primaryMarketsById"]
    audit = data["primary-market-audit"]
    run = drama_run(read(root/"intake/latest.json"))
    actors = {q["id"] for q in data["actors"]["questions"]}
    for pid in run:
        require(pid in actors and markets.get(pid) == "taiwan" and pid in topics["drama"]
                and data["hints"]["entries"].get(pid,{}).get("actor",{}).get("kind") in TW_KINDS,
                "invalid_taiwan_drama_history")
    start = len(people)
    report = {"batch": batch, "before": start, "accepted": [], "skipped": [], "files": []}
    evidence = {"schemaVersion": 1, "batch": batch, "reviewedAt": stamp, "reviewer": "assistant", "entries": []}
    images, used = {}, set()
    for i, row in enumerate(plan["candidates"]):
        pid = f"row-{i+1}"
        try:
            m = row["image"]
            pid, name, photo = m["id"], m["name"], m["photo"]
            require(re.fullmatch(r"[A-Za-z0-9_-]+", pid) and key(name), "identity")
            require(re.fullmatch(r"photos/[a-zA-Z0-9_-]+\.jpg", photo), "unsafe_path")
            require(photo not in files and not (root / photo).exists(), "already_present")
            require(pid not in used and row["decision"] == "checked", "not_reviewed_or_duplicate")
            require(source_key(m["source"]) not in rejected, "rejected_source")
            require(source_key(m["source"]) not in sources and m["gameSha256"] not in hashes, "used_source")
            raw = check_image(m, assets)
            variant = row.get("variant") is True
            if variant:
                require(pid in people and people[pid]["name"] == name and markets[pid] in ("taiwan", "korea"), "variant_identity")
            else:
                require(pid not in people and pid not in markets and pid not in data["eligibility-review"]["entries"]
                        and pid not in data["hints"]["entries"], "used_id")
                role, market = row["role"], row["market"]
                bank, roster, field = ROLES[role]
                require(market in ("taiwan", "korea"), "market")
                require(isinstance(row["aliases"], list), "aliases")
                aliases = list(dict.fromkeys([name, *row["aliases"]]))
                require(all(key(n) and key(n) not in blocked for n in aliases), "identity_collision")
                require(row["tier"] in (0, 1, 2) and isinstance(row["topics"], list) and
                        set(row["topics"]) <= topics.keys() and ("korea" not in row["topics"] or market == "korea"), "topic")
                h = row["work"]
                links = [h["source"], row["audienceSource"], row["profile"], m["source"]]
                require(len(set(links)) == 4 and all(urlsplit(u).scheme == "https" and urlsplit(u).hostname for u in links)
                        and 0 < len(h["title"].strip()) <= 160 and h["kind"].strip() and len(row["reason"]) >= 15, "hint_or_sources")
            attr = {k: m[k] for k in ("artist", "credit", "source", "license", "licenseUrl")}
            attr["attribution"] = m.get("attribution") or m["artist"]
            pic = dict(photo=photo, reveal=m["reveal"], gameSha256=m["gameSha256"], attribution=attr,
                       photoStatus="source_and_stages_checked", humanReviewed=False, reviewBatch=batch,
                       recognitionContext=m["reviewNote"], transform="Cropped and resized to 600 × 720 JPEG. Five reveal masks.")
            if m.get("shadowLift"):
                require(m["shadowLift"] == 0.64, "unsupported_shadow_adjustment")
                pic["transform"] += " Shadows brightened using a luminance curve (power 0.64)."
            # Every new identity must follow the mix even if only Korean sources succeeded.
            if not variant:
                allow_person(run, pid, role, market, row["topics"], h["kind"])
        except (KeyError, ValueError, TypeError, AttributeError, OSError, Image.DecompressionBombError) as exc:
            report["skipped"].append({"id": pid, "reason": str(exc)[:128]})
            continue
        # Nothing is mutated until the candidate has passed every per-row check.
        if variant:
            data["photo-variants"].setdefault(pid, []).append(pic)
        else:
            attr["article"] = row["profile"]
            who = dict(id=pid, name=name, aliases=aliases)
            q = dict(**who, **pic, eligibleForLive=True, processorVersion=2, batchId=batch,
                     eligibility="approved", bioExcerpt=row["reason"])
            people[pid] = q
            blocked.update(key(a) for a in aliases)
            data[bank]["questions"].append(q)
            data[bank].update(playable=len(data[bank]["questions"]), updatedAt=stamp)
            data[roster][field].append(who)
            if "updatedAt" in data[roster]:
                data[roster]["updatedAt"] = stamp
            work = {role: dict(title=h["title"], kind=h["kind"], source=h["source"], review="editorial_work_verified_"+batch)}
            data["hints"]["entries"][pid] = work
            data["hint-candidates"]["entries"].append(dict(id=pid, name=name, mode=role, title=h["title"], kind=h["kind"], article=h["source"]))
            data["eligibility-review"]["entries"][pid] = dict(id=pid, name=name, status="approved",
                basis="taiwan_audience_editorial", reason=row["reason"], sources=links,
                profileSource=row["profile"], representativeWorks=work)
            markets[pid] = market
            audit["entries"].append(dict(id=pid, name=name, category=bank, primaryMarket=market,
                reviewStatus="editorial_classified", reviewBasis="primary_career_and_representative_work", sourceUrls=links[:3]))
            catalog["tierById"][pid] = row["tier"]
            for mode in dict.fromkeys(row["topics"]):
                topics[mode].append(pid)
        evidence["entries"].append(m)
        images[photo] = raw
        used.add(pid)
        remember_image(pic)
        report["accepted"].append({"id": pid, "name": name, "variant": variant})

    report["after"] = len(people)
    if not images:
        report["result"] = "no_change"
        return report
    evidence_path = f"batches/{batch}-review.json"
    require(not (root / evidence_path).exists(), "batch id already used, choose a new id")
    if start != len(people):
        audit.update(uniquePersonIds=len(markets), reviewedAt=stamp, uniqueMarketCounts=dict(collections.Counter(markets.values())),
                     counts=dict(collections.Counter(q["primaryMarket"] for q in audit["entries"])))
    # Prepare in a clean worktree. The caller must commit the complete file list together after QA.
    def write(rel, raw):
        dest = root / rel
        if not dest.exists() or dest.read_bytes() != raw:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(raw)
            report["files"].append("singer/" + rel)
    for n, value in data.items():
        write(n+".json", dump(value).encode())
    for rel, raw in images.items():
        write(rel, raw)
    write(evidence_path, dump(evidence).encode())
    write("intake/latest.json", dump({"batch": batch, "before": start, "after": len(people), "taiwanDramaRun": list(run)}).encode())
    if start != len(people):
        code = prefix + "const catalog=" + dump(catalog, 1).rstrip() + ";\n if(typeof module" + suffix
        write("quiz-catalog.js", code.encode())
        html = (root/"index.html").read_text()
        html, count = re.subn(r'quiz-catalog\.js\?v=[a-zA-Z0-9_-]+', "quiz-catalog.js?v="+batch, html)
        require(count == 1, "catalog cache key missing")
        write("index.html", html.encode())
        audit_file = "expansion-1500/rights-audit-20261031.json"
        rights = read(root / audit_file)
        rights.update(baselineMainSha=base, **rights_audit.collect(root.parent))
        write(audit_file, dump(rights).encode())
    report["result"] = "staged_pending_tests"
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("decisions", type=Path)
    p.add_argument("--base", required=True)
    args = p.parse_args()
    print(json.dumps(stage(ROOT, read(args.decisions), args.decisions.parent, args.base), ensure_ascii=False))
