"""Strict visual agreement. Never use a fallback point."""
import re
from concurrent.futures import ThreadPoolExecutor
from PIL import ImageChops
from .zoomutil import fit_box


def reject(reason):
    return {"x": None, "reason": reason}


def locate(img, instruction, ctx):
    if not instruction.strip() or ctx.kvm is None:
        return reject("missing target or live frame")
    def predict(view, width, box):
        w,h = view.size
        view = view.resize((width, round(h*width/w)))
        fmt = "tight clickable rectangle left,top,right,bottom" if box else "center x,y"
        reply = ctx.ask(f"{view.width}x{view.height}. Unique visible enabled target: {instruction}. "
                        f"Only {fmt} in integer pixels or NONE if uncertain, clipped or ambiguous.", [view])
        reply = reply.strip()
        if (reply[:1], reply[-1:]) in (("(", ")"), ("[", "]")):
            reply = reply[1:-1].strip()
        if not re.fullmatch(r'\d{1,5}'+r'(?:\s*,\s*\d{1,5})'*(3 if box else 1), reply.strip()):
            return None
        values = list(map(int, reply.split(',')))
        if any(v >= view.size[i%2] for i,v in enumerate(values)):
            return None
        return tuple(round(v*(w/view.width if i%2==0 else h/view.height)) for i,v in enumerate(values))
    with ThreadPoolExecutor(2) as pool:
        future = pool.submit(predict,img,1280,False)
        bounds = predict(img,1440,True)
        point = future.result()
    if not point or not bounds:
        return reject("missing or malformed prediction")
    x,y = point
    def agrees(box):
        l,t,r,b = box
        return (l+5 <= x <= r-5 and t+5 <= y <= b-5 and
                abs(x-(l+r)/2)<=6 and abs(y-(t+b)/2)<=6)
    if not agrees(bounds):
        return reject("unsafe margin or disagreement")
    crop = fit_box(x,y,480,280,*img.size)
    local = predict(img.crop(crop),720,True)
    if not local or not agrees(tuple(v+crop[i%2] for i,v in enumerate(local))):
        return reject("crop did not confirm")
    fresh = ctx.kvm.screenshot()
    if fresh.size != img.size or ImageChops.difference(img.convert("RGB"),fresh.convert("RGB")).getbbox():
        return reject("screen changed")
    return {"x":x,"y":y}
