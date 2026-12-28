import Quartz as Q, socket, time
def target():
 for w in Q.CGWindowListCopyWindowInfo(17,0):
  b=w["kCGWindowBounds"]
  if w["kCGWindowLayer"]<1000 and b["X"]<=960<b["X"]+b["Width"] and b["Y"]<=558<b["Y"]+b["Height"]:
   if w['kCGWindowOwnerName']=='TextEdit' and b['Width']<650 and b['Height']<650:
    return (w['kCGWindowNumber'],dict(b))
   return None
first=target()
print(first,flush=True)
if not first: exit(1)
Q.CGWarpMouseCursorPosition((960,558))
with socket.socket() as s:
 s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
 s.bind(('127.0.0.1',32597));s.listen();s.settimeout(300)
 while True:
  c,_=s.accept()
  with c:
   p=Q.CGEventGetLocation(Q.CGEventCreate(None))
   if abs(p.x-960)<12 and abs(p.y-558)<12 and target()==first: c.sendall(b'ok')
