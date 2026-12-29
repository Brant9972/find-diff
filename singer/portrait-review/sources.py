"""Check exact Commons sources for consideration. Does not touch live files."""
import html, json, re, time, urllib.parse as parse, urllib.request as http
from pathlib import Path
from urllib.error import HTTPError

names = """竇智孔 劉書宏 許仁杰 曾昱嘉 簡廷芮 宇珊 祝釩剛 黃玉榮 陳建寧 黃瀞怡 郭婕祈 簡愷樂 林舒語 楊千霈 黃小柔 賴琳恩 杜力 小炳 大炳 白家綺 艾成 汪建民 曾子余 潘若迪 蕭秉治 羅美玲 曾靜玟 倪子鈞 廖威廉 江宏傑 林莎 張家瑋 謝瓊煖 海裕芬 洪百榕 林健寰 江祖平 霍正奇 林佑星 陳孝萱 郭碧婷 楊雅筑 謝佳見 蔡詩芸 紀言愷 蔡瑞雪 王家梁 何篤霖 陳子強 林昀希""".split()
out = Path("draft")
out.mkdir(exist_ok=True)
def get(url):
    request = http.Request(url, headers={"User-Agent":"FaceStarPhotoReview/1.0 (https://github.com/Brant9972/find-diff; Wikimedia Commons attribution review)"})
    for retry in range(3):
        try:
            with http.urlopen(request, timeout=40) as response:
                data = response.read(16_000_001)
                if len(data)>16_000_000: raise ValueError("File exceeds review size limit")
                return data
        except HTTPError as e:
            if e.code not in (429,502,503,504) or retry==2: raise
            delay = max(15*2**retry, int(e.headers.get("Retry-After") or "60"))
            if delay>120: raise
            print("Transient HTTP", e.code, "waiting", delay, flush=True)
            time.sleep(delay)

candidates={}
p={"action":"query","format":"json","formatversion":2,"prop":"pageimages|pageprops","piprop":"name","pilicense":"free","pilimit":50,"redirects":1,"titles":"|".join(names)}
result=json.loads(get("https://zh.wikipedia.org/w/api.php?"+parse.urlencode(p)))["query"]
for page in result["pages"]:
    name=page["title"]
    if "pageimage" not in page or "disambiguation" in page.get("pageprops",{}): continue
    candidates[name]=page["pageimage"].replace("_"," ")
(out/"index.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
if not candidates: raise SystemExit("No exact articles")
params={"action":"query","prop":"imageinfo","iiprop":"url|mime|size|extmetadata","format":"json","formatversion":2,"iilimit":1,
        "titles":"|".join("File:"+f for f in candidates.values())}
pages=json.loads(get("https://commons.wikimedia.org/w/api.php?"+parse.urlencode(params)))["query"]["pages"]
for page in pages:
    title=page["title"][5:]
    if title not in candidates.values() or not page.get("imageinfo"):
        print("Missing:", title)
        continue
    name=next(n for n,f in candidates.items() if f==title)
    info=page["imageinfo"][0]
    meta=info["extmetadata"]
    def field(k): return html.unescape(re.sub(r"<[^>]+>", "", meta.get(k,{}).get("value",""))).strip()
    item={k:field(k) for k in ("Artist","Credit","Attribution","LicenseShortName","LicenseUrl","ImageDescription")}
    item.update(name=name, title=title, url=info["url"], source=info["descriptionurl"], approved=False)
    print(name, title, item["LicenseShortName"], item["Artist"][:120],item["ImageDescription"][:150], flush=True)
    (out/(name+".json")).write_text(json.dumps(item,ensure_ascii=False,indent=2))
    if not item["Artist"] or not re.fullmatch("CC (BY|BY-SA) (2.0|2.5|3.0|4.0)",item["LicenseShortName"]): continue
    if not item["LicenseUrl"].startswith("https://creativecommons.org/licenses/"): continue
    if not info["url"].startswith("https://upload.wikimedia.org/wikipedia/commons/"): continue
    if info["mime"] not in ("image/jpeg","image/png"): continue
    if info.get("size",0)>12000000 or min(info["width"],info["height"])<200: continue
    time.sleep(2)
    try:
        data=get(info["url"])
    except HTTPError as exc:
        if exc.code == 429: raise
        print("skipped", exc)
        continue
    (out/(name+Path(title).suffix.lower())).write_bytes(data)
    print("downloaded for review",name,len(data),flush=True)
if not any(p.suffix in (".png",".jpg",".jpeg") for p in out.iterdir()): raise SystemExit("No source downloaded")
