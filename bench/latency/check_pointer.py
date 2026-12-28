import Quartz as Q
def window(pt):
 for w in Q.CGWindowListCopyWindowInfo(17,0):
  b=w["kCGWindowBounds"]
  if w["kCGWindowLayer"]<1000 and b["X"]<=pt.x<b["X"]+b["Width"] and b["Y"]<=1117-pt.y<b["Y"]+b["Height"]: return w["kCGWindowNumber"]
import AppKit as A,socket,time
from pathlib import Path
p=Path("bench/results/panel-real.log")
with socket.socket() as s:
 s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
 s.bind(('127.0.0.1',32597));s.listen();s.settimeout(400)
 last=0
 while True:
  c,_=s.accept()
  with c:
   pt=A.NSEvent.mouseLocation()
   n=p.stat().st_size
   if window(pt)==int(p.read_text().splitlines()[0].split()[1]) and abs(pt.x-864)<110 and abs(pt.y-559)<90 and n>last and time.time()-p.stat().st_mtime<420:
    c.sendall(b'ok')
   last=n
