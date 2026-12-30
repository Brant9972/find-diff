"""Collect named Commons leads, never change the live game or approve an image."""
import datetime
import hashlib
import html
import io
import json
import os
import re
import time
from http.client import HTTPException
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode, quote
from urllib.request import Request, urlopen

from PIL import Image, ImageOps
from discovery import with_suggestions
from focus import MIN_TW, drama_run, select_due
from stage import ROOT, ROLES, dump, key, read, source_key, require

AGENT = "FaceStarReview/1.0 (https://github.com/Brant9972/find-diff; editorial portrait checks)"
LIMIT = 8
MAX_BYTES = 12000000
Image.MAX_IMAGE_PIXELS = 25000000


def get(url):
    with urlopen(Request(url, headers={"User-Agent": AGENT}), timeout=10) as response:
        data = response.read(MAX_BYTES+1)
        require(len(data) <= MAX_BYTES, "oversize")
        return data


def page(domain, **params):
    url = "https://" + domain + "/w/api.php?" + urlencode(dict(action="query",format="json",formatversion=2, **params))
    data = json.loads(get(url))
    if "error" in data:
        raise OSError("wiki_api_" + data["error"].get("code","unknown"))
    return data["query"]["pages"][0]


def draft(name, market, folder, forbidden, named_file=None):
    article = page("zh.wikipedia.org", titles=name, prop="pageimages|pageprops",
                   piprop="name", pilicense="free", redirects=1)
    require("disambiguation" not in article.get("pageprops",{}), "ambiguous")
    title = named_file or article.get("pageimage")
    # Taiwan infoboxes sometimes lack a lead image. Check only the same
    # article's Wikidata image claim, never an arbitrary search result.
    qid = article.get("pageprops",{}).get("wikibase_item","")
    if not title and re.fullmatch(r"Q[0-9]+",qid):
        query = urlencode(dict(action="wbgetclaims", format="json", entity=qid, property="P18"))
        claims = json.loads(get("https://www.wikidata.org/w/api.php?"+query)).get("claims",{}).get("P18",[])
        for claim in sorted(claims,key=lambda x: x.get("rank")!="preferred"):
            if claim.get("rank") != "deprecated":
                title = claim.get("mainsnak",{}).get("datavalue",{}).get("value")
                if title:
                    break
    require(isinstance(title,str) and title.strip(), "no_free_lead")
    file = page("commons.wikimedia.org", titles="File:"+title,
                prop="imageinfo", iiprop="size|mime|url|extmetadata")
    require(file.get("imageinfo"), "no_source")
    info = file["imageinfo"][0]
    url = info["url"]
    source = info["descriptionurl"]
    require(url.startswith("https://upload.wikimedia.org/wikipedia/commons/") and
            source.startswith("https://commons.wikimedia.org/wiki/File:"), "not_commons")
    require(source_key(source) not in forbidden, "duplicate_or_rejected")
    require(info["mime"] in ("image/jpeg","image/png") and 0 < info["size"] <= MAX_BYTES
            and min(info["width"],info["height"]) >= 240, "unsupported_size_or_format")

    def field(k):
        value = info["extmetadata"].get(k,{}).get("value","")
        return html.unescape(re.sub(r"<[^>]+>", "", value)).strip()

    license_name = field("LicenseShortName")
    match = re.fullmatch(r"CC (BY|BY-SA) (2\.0|2\.5|3\.0|4\.0)", license_name)
    lic = field("LicenseUrl").replace("http://creativecommons.org/", "https://creativecommons.org/").rstrip("/")
    require(match and lic == f"https://creativecommons.org/licenses/{match[1].lower()}/{match[2]}", "unconfirmed_licence")
    require(field("Artist") and field("ImageDescription"), "author_or_caption_missing")
    raw = get(url)
    with Image.open(io.BytesIO(raw)) as im:
        require(im.format in ("JPEG","PNG") and im.width*im.height <= 25000000, "bad_format")
        im.load()
        im = ImageOps.exif_transpose(im).convert("RGB")
    digest = hashlib.sha256(raw).hexdigest()
    item = dict(name=name, market=market, article="https://zh.wikipedia.org/wiki/"+quote(article["title"]),
                originalSha256=digest, originalUrl=url, source=source, title=file["title"][5:],
                caption=field("ImageDescription"), artist=field("Artist"), credit=field("Credit") or file["title"],
                attribution=field("Attribution") or field("Artist"), license=license_name, licenseUrl=lic+"/",
                decision="pending", needs=["identity", "drama_credit", "audience", "five_stages"])
    # Keep the exact original for the reviewer. A detection is only a suggested crop.
    dest = folder/digest[:16]
    dest.mkdir(exist_ok=True)
    (dest/("original.png" if info["mime"]=="image/png" else "original.jpg")).write_bytes(raw)
    try:
        from preview import suggest
        item.update(suggest(im, dest))
    except Exception as exc:
        item["manualCrop"] = str(exc)[:100]
    (dest/"source.json").write_text(dump(item))
    forbidden.add(source_key(source))
    return digest[:16], "preview" if "reveal" in item else "needs_crop"


def retry_time(header, now):
    try:
        return now + max(900,int(header))
    except (TypeError, ValueError):
        try:
            return max(now+900,int(parsedate_to_datetime(header).timestamp()))
        except (TypeError, ValueError, OverflowError):
            return now + 3600


def process(queue, state, worker, save, now, limit=LIMIT, budget=150, can_add_korea=False):
    """One attempt per lead per run. Stop network access on a provider cooldown."""
    rows = state.setdefault("rows", {})
    if state.get("resumeAfter",0)>now:
        return "cooldown", []
    due = [(name, market) for name,market in queue if rows.get(name,{}).get("due",0) <= now]
    due.sort(key=lambda item: rows.get(item[0],{}).get("tries",0))
    start = time.monotonic()
    until = start+budget
    changed = []
    for name, market in select_due(due, can_add_korea, limit):
        if time.monotonic() >= until:
            break
        attempts = rows.get(name,{}).get("tries",0)+1
        row = dict(tries=attempts, market=market, due=now+30*86400)
        try:
            ref, status = worker(name,market)
            row.update(status=status, folder=ref, run=os.environ.get("GITHUB_RUN_ID","local"), due=now+14*86400)
        except HTTPError as e:
            row["status"] = "http_"+str(e.code)
            if e.code == 429:
                state["resumeAfter"] = retry_time((e.headers or {}).get("Retry-After"), now+int(time.monotonic()-start))
                row["due"] = state["resumeAfter"]
            elif e.code >= 500:
                row["due"] = now+3600
        except (ValueError, KeyError, IndexError, OSError, TypeError, HTTPException, Image.DecompressionBombError) as e:
            row["status"] = str(e)[:110] if isinstance(e,ValueError) else type(e).__name__
            if isinstance(e,(OSError,HTTPException)):
                row["due"] = now+3600
        if attempts >= 3 and "folder" not in row:
            row["status"] = "hold:"+row["status"]
            row["due"] = 2**40
        rows[name] = row
        changed.append((name,row))
        save(state)
        if state.get("resumeAfter",0)>now:
            break
    return ("cooldown" if state.get("resumeAfter",0)>now else "checked" if changed else "nothing_due"), changed


def collect_batch(queue, state, worker, save, now, manual=False, can_add_korea=False, expand=None):
    version = hashlib.sha256(dump(queue).encode()).hexdigest()
    if state.get("queue") != version or manual:
        state.update(queue=version, emptyRuns=0)
    if state.get("emptyRuns",0) >= 2:
        return "paused", []
    if expand and state.get("resumeAfter",0)<=now:
        queue = expand(queue)
        save(state)
    status, changed = process(queue,state,worker,save,now,can_add_korea=can_add_korea)
    if changed:
        state["emptyRuns"] = 0 if any("folder" in row for _,row in changed) else state.get("emptyRuns",0)+1
    save(state)
    return status, changed


def main():
    folder = Path("review-inbox")
    folder.mkdir(exist_ok=True)
    state_path = folder/"state.json"
    state = read(state_path) if state_path.exists() else {}
    def save(data):
        temp = state_path.with_suffix(".tmp")
        temp.write_text(dump(data))
        temp.replace(state_path)
    leads = read(ROOT/"intake/leads.json")
    names = set()
    forbidden = {source_key(q["source"]) for q in read(ROOT/"photo-review.json")["rejected"]}
    for bank,roster,field in ROLES.values():
        for q in read(ROOT/(roster+".json"))[field]:
            names.update(key(a) for a in [q["name"],*q.get("aliases",[])])
        data = read(ROOT/(bank+".json"))
        for q in data["questions"]+data.get("quarantined",[]):
            names.update(key(a) for a in [q["name"],*q.get("aliases",[])])
            forbidden.add(source_key(q.get("attribution",{}).get("source","")))
    for row in read(ROOT/"eligibility-review.json")["entries"].values():
        names.add(key(row.get("name","")))
    for group in read(ROOT/"photo-variants.json").values():
        forbidden.update(source_key(pic["attribution"]["source"]) for pic in group)
    queue = []
    streak = drama_run(read(ROOT/"intake/latest.json"))
    for market in ("taiwan","korea"):
        for name in leads[market]:
            if name and key(name) not in names:
                queue.append((name,market))
                names.add(key(name))
    names.update(key(n) for n in leads.get("skipDiscovery",[]))
    def worker(name, market):
        time.sleep(1)
        return draft(name, market, folder, forbidden, leads.get("commonsFiles",{}).get(name))
    def expand(items):
        return with_suggestions(items,names,state,int(time.time()),get,key,retry_time)
    status, changed = collect_batch(queue,state,worker,save,int(time.time()),os.environ.get("RESET_EMPTY")=="true",
                                    can_add_korea=len(streak)==MIN_TW,expand=expand)
    save(state)
    stats = dict(status=status, checked=len(changed), approvedTaiwanDramaRun=len(streak),
                 taiwanChecked=sum(r["market"]=="taiwan" for _,r in changed),
                 koreaChecked=sum(r["market"]=="korea" for _,r in changed), sources=sum("folder" in r for _,r in changed),
                 previews=sum(r["status"]=="preview" for _,r in changed), published=0,
                 untried=sum(name not in state.get("rows",{}) for name,_ in queue),
                 untriedTaiwanCast=sum(key(n) not in names and n not in state.get("rows",{})
                                       for n in state.get("suggestions",{})), emptyRuns=state["emptyRuns"])
    if status=="cooldown":
        stats["resumeAfterUTC"] = datetime.datetime.fromtimestamp(state["resumeAfter"],datetime.timezone.utc).isoformat()
    print(dump(stats))
    if not stats["sources"]:
        print("::warning::No new sources. No publication. Check the summary and the queue before retrying.")
    if state["emptyRuns"]>=2:
        print("::warning::Two empty collections. Network requests paused until queue changes or a manual reset.")
    for name,row in changed:
        print(name,row["status"])
    (folder/"summary.json").write_text(dump(stats))
    if "GITHUB_STEP_SUMMARY" in os.environ:
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as report:
            report.write("Source collection only. No live changes.\n\n```json\n"+dump(stats)+"```\n")


if __name__ == "__main__":
    main()
