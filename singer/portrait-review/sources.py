"""Check exact Commons sources for consideration. Does not touch live files."""
import html, json, re, time, urllib.parse as parse, urllib.request as http
from pathlib import Path
from urllib.error import HTTPError

candidates = {
    "施柏宇": "Shih Bo-Yu 20200726.jpg",
    "王大陸": "TaLu.jpg",
    "莎莎": "品木宣言莎莎一日店長.jpg",
    "朴敏英": "Park Min-young May 2018.png",
    "安孝燮": "2021 (홍천기) Lovers Of The Red Sky (안효섭) Ahn Hyo-seop (1).jpg",
    "南柱赫": "Nam Joo-hyuk at Asian Star Awards 2018.jpg",
    "孔曉振": "Gong Hyo Jin (Sep 2016).png",
    "李東海": "171115 슈퍼주니어 동해.jpg",
    "金希澈": "김희철.jpg",
    "林依晨": "ELLE 2月封面人物林依晨.jpg",
}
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

params={"action":"query","prop":"imageinfo","iiprop":"url|mime|size|extmetadata","format":"json","formatversion":2,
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
    time.sleep(1)
    data=get(info["url"])
    (out/(name+Path(title).suffix.lower())).write_bytes(data)
    print("downloaded for review",name,len(data),flush=True)
if not any(p.suffix in (".png",".jpg",".jpeg") for p in out.iterdir()): raise SystemExit("No source downloaded")
