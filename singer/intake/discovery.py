"""Find potential Taiwan TV cast photos. Suggestions cannot approve a release."""
import json
import re
import time
from urllib.parse import urlencode
from urllib.error import HTTPError
from http.client import HTTPException

CATEGORIES = ("臺灣電視女演員", "臺灣電視男演員")


def discover(fetch, seen, state, normalize, sleep=time.sleep):
    """Inspect up to 200 title/thumbnail records, in four bounded metadata requests."""
    pool = state.setdefault("suggestions", {})
    cursors = state.setdefault("categoryCursor", {})
    existing = set(seen) | {normalize(k) for k in pool} | {normalize(k) for k in state.get("rows",{})}
    for category in CATEGORIES:
        if cursors.get(category) == "end":
            continue
        for _ in range(2):
            params = dict(action="query", format="json", formatversion=2,
                          generator="categorymembers", gcmtitle="Category:"+category, gcmnamespace=0,
                          gcmtype="page", gcmlimit=50, prop="pageimages|pageprops", piprop="name",
                          pilicense="free", pilimit=50, ppprop="wikibase_item|disambiguation")
            if cursors.get(category):
                params["gcmcontinue"] = cursors[category]
            sleep(1)
            data = json.loads(fetch("https://zh.wikipedia.org/w/api.php?"+urlencode(params)))
            if "error" in data:
                raise OSError("wiki_category_"+str(data["error"].get("code","unknown")))
            for row in data.get("query",{}).get("pages",[]):
                name = row.get("title","")
                props = row.get("pageprops",{})
                if (not re.fullmatch(r"[一-鿿]{2,5}",name) or normalize(name) in existing
                        or not row.get("pageimage") or "disambiguation" in props
                        or not re.fullmatch(r"Q[0-9]+",props.get("wikibase_item",""))):
                    continue
                pool[name] = row["pageimage"]
                existing.add(normalize(name))
            cursors[category] = data.get("continue",{}).get("gcmcontinue","end")
            if cursors[category] == "end":
                break
    return pool


def with_suggestions(queue, seen, state, now, fetch, normalize, retry_time):
    """Prefer editorial leads. Only fill remaining slots from untried names."""
    rows = state.get("rows",{})
    def waiting():
        return [name for name in state.get("suggestions",{}) if normalize(name) not in seen and name not in rows]
    if len(waiting()) < 12:
        try:
            discover(fetch,seen,state,normalize)
        except HTTPError as exc:
            if exc.code == 429:
                state["resumeAfter"] = retry_time((exc.headers or {}).get("Retry-After"),int(time.time()))
            print("::warning::Taiwan cast index HTTP",exc.code)
        except (ValueError, KeyError, IndexError, OSError, TypeError, HTTPException) as exc:
            print("::warning::Taiwan cast index unavailable",type(exc).__name__)
    names = waiting()
    print("Untried Taiwan cast leads with a linked photo:",len(names))
    return queue + [(name,"taiwan") for name in names]
