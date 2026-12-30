"""Produce a proposed 600 by 720 crop and a small mask sheet. Never verify identity."""
import hashlib
from PIL import Image


def suggest(im, dest):
    import cv2
    import numpy as np

    small = im.copy()
    small.thumbnail((1050,1050))
    gray = cv2.cvtColor(np.asarray(small), cv2.COLOR_RGB2GRAY)
    detect = cv2.CascadeClassifier(cv2.data.haarcascades+"haarcascade_frontalface_default.xml")
    faces = detect.detectMultiScale(gray, 1.12, 6, minSize=(64,64))
    if len(faces) != 1:
        raise ValueError(f"needs individual framing ({len(faces)} detections)")
    scale = im.width/small.width
    x,y,w,h = [int(v*scale) for v in faces[0]]
    if w<150:
        raise ValueError("small face")
    width = int(min(w*1.45,im.width,im.height/1.2))//5*5
    height = round(width*1.2)
    left = max(0,min(im.width-width,x+w//2-width//2))
    top = max(0,min(im.height-height,y+h//2-height//2))
    crop = im.crop((left,top,left+width,top+height)).resize((600,720), Image.Resampling.LANCZOS)
    path = dest/"crop.jpg"
    crop.save(path,quality=93)
    sheet = Image.new("RGB",(760,180),"#1b1528")
    masks = {}
    start = max(.04,(y-top+.22*h)/height)
    with Image.open(path) as final:
        for i,(name,ratio) in enumerate(zip(["eyes","nose","mouth","chin","full"],[.48,.71,.94,1.18,1])):
            rect = [.045,round(start,5),.955,round(min(.99,(y-top+ratio*h)/height),5)] if i!=4 else [0,0,1,1]
            masks[name] = rect
            l,t,r,b = (round(x*k) for x,k in zip(rect,[150,180,150,180]))
            sheet.paste(final.resize((150,180)).crop((l,t,r,b)), (i*152+l,t))
    sheet.save(dest/"stages.jpg",quality=94)
    return dict(crop=[left,top,width,height], reveal=masks, gameSha256=hashlib.sha256(path.read_bytes()).hexdigest())
