"""kvm: drive a NanoKVM from the shell. Env: KVM_URL (e.g. http://kvm-xxxx), KVM_KEY (MCP API key).

  kvm shot [out.jpg] [--region x,y,w,h] [--width 1280]   screenshot to a file (prints path + size)
  kvm ocr [x,y,w,h] [--fast] [--json]                     OCR the screen or a region
  kvm click X Y [--right] [--double]                      click screen pixels (1920x1080 space)
  kvm move X Y
  kvm scroll N                                            N notches, positive = down
  kvm script "click 400 500; hit down; repeat 3x" [--dry-run]
  kvm document x,y,w,h [--top] --output both --max 200  stitched document capture (--top: from the beginning)
  kvm read [x,y,w,h] [--max N]                            scroll + OCR + stitch until the end
  kvm find "description" [--strategy guarded]                locate an element, print x,y (no click)
  kvm tap "description" [--strategy guarded]                 locate and click it
  kvm type english "text" | kvm type japanese "あいう"    Windows JIS
  kvm keys ControlLeft KeyL                               press a shortcut (KeyboardEvent.code names)
"""
import argparse, json, os, sys, tempfile, time
from kvm.client import KVM


def region(s):
    return tuple(int(v) for v in s.split(",")) if s else None


def main(argv=None):
    ap = argparse.ArgumentParser(prog="kvm", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd")
    ap.add_argument("args", nargs="*")
    ap.add_argument("--dry-run",action="store_true")
    ap.add_argument("--reading", help="complete kana reading for Japanese kanji")
    ap.add_argument("--region")
    ap.add_argument("--output",default="images")
    ap.add_argument("--seconds",type=float,default=120)
    ap.add_argument("--top",action="store_true")
    ap.add_argument("--end-text",default="")
    ap.add_argument("--width", type=int)
    ap.add_argument("--fast", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--right", action="store_true")
    ap.add_argument("--double", action="store_true")
    ap.add_argument("--max", type=int, default=None)
    ap.add_argument("--strategy", default=os.environ.get("KVM_STRATEGY", "guarded"))
    ap.add_argument("--model", default=os.environ.get("KVM_MODEL", "sonnet"))
    a = ap.parse_args(argv)
    k, c, args = KVM(), a.cmd, a.args

    if a.dry_run and c != "script":
        ap.error("--dry-run requires script")
    if c == "script":
        from kvm.script import run
        if len(args)!=1:
            ap.error("pass a quoted script or - for stdin")
        result=run(k,sys.stdin.read(4097) if args[0]=="-" else args[0],region(a.region),a.output,a.end_text,a.dry_run)
        print(json.dumps(result))
        if result.get("status")=="stopped":
            raise SystemExit(1)
    elif c == "shot":
        img = k.screenshot()
        if r := region(a.region):
            img = img.crop((r[0], r[1], r[0] + r[2], r[1] + r[3]))
        if a.width and img.width > a.width:
            img = img.resize((a.width, round(img.height * a.width / img.width)))
        out = args[0] if args else os.path.join(tempfile.gettempdir(), f"kvm-{int(time.time() * 1000)}.png")
        img.save(out)
        print(f"{out} {img.width}x{img.height} (screen {k.size[0]}x{k.size[1]})")
    elif c == "ocr":
        from kvm.ocr import ocr, text_of
        lines = ocr(k.screenshot(), region(args[0] if args else a.region), level="fast" if a.fast else "accurate")
        print(json.dumps(lines, ensure_ascii=False) if a.json else
              "\n".join(f"{l['box'][0]},{l['box'][1]} {l['box'][2]}x{l['box'][3]}  {l['text']}" for l in lines))
    elif c in ("click", "move"):
        x, y = int(args[0]), int(args[1])
        k.screenshot()  # refresh the pixel->normalized mapping to the current resolution
        if c == "move":
            k.move(x, y)
        else:
            k.click(x, y, button="right" if a.right else "left", clicks=2 if a.double else 1)
        print("ok")
    elif c == "scroll":
        k.scroll(int(args[0]))
        print("ok")
    elif c == "document":
        from kvm.document import capture
        rect=region(args[0] if args else a.region)
        if not rect or len(rect)!=4:
            ap.error("document needs x,y,w,h")
        print(json.dumps(capture(k,rect,200 if a.max is None else a.max,a.seconds,a.output,a.end_text,top=a.top)))
    elif c == "read":
        from kvm.read import read
        res = read(k, region(args[0] if args else a.region), max_scrolls=20 if a.max is None else a.max)
        print(res["text"] if isinstance(res, dict) else res)
    elif c in ("find", "tap"):
        from kvm.ground import Ctx, get
        img = k.screenshot()
        r = get(a.strategy)(img, " ".join(args), Ctx(k, a.model))
        if r.get("x") is None:
            print("not found", json.dumps({kk: v for kk, v in r.items() if kk != "x"}, default=str)[:300])
            sys.exit(1)
        if c == "tap":
            k.click(r["x"], r["y"])
        print(f"{r['x']},{r['y']}")
    elif c == "type":
        if len(args) != 2 or args[0] not in ("english", "japanese"):
            ap.error('use type english "text" or type japanese "あいう"')
        try:
            print(k.type(args[1], args[0], a.reading))
        except (ValueError, RuntimeError) as exc:
            ap.error(str(exc))
    elif c == "keys":
        k.keys(*args)
        print("ok")
    else:
        ap.error(f"unknown command {c}")


if __name__ == "__main__":
    main()
