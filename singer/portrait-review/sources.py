"""Check exact Commons sources for consideration. Does not touch live files."""
import html, json, re, time, urllib.parse as parse, urllib.request as http
from pathlib import Path
from urllib.error import HTTPError

names = """張甯兒 郭婕祈 翁滋蔓 周渝民 鄭元暢 賀軍翔 言承旭 陳喬恩 許光漢 田馥甄 任家萱 陳嘉樺 蕭亞軒 孫燕姿 梁靜茹 林俊傑 盧廣仲 潘瑋柏 陶喆 張韶涵 張惠妹 徐熙娣 徐熙媛 蔡康永 羅志祥 邱澤 炎亞綸 汪東城 吳尊 邱勝翊 敖犬 吳映潔 曾之喬 劉品言 張鈞甯 柯佳嬿 阮經天 林志玲 王淨 楊謹華 林心如 彭于晏 陳柏霖 林宥嘉 吳青峰 王力宏 阿信 謝金燕 蔡依林 王心凌""".split()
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
    item["LicenseUrl"]=item["LicenseUrl"].replace("http://creativecommons.org/","https://creativecommons.org/")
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
