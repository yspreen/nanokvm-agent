from device import *
import av, queue, threading, statistics, httpx, os
from kvm.client import KVM
k=KVM("http://"+host)
q=queue.Queue()
def pump():
 with ws("stream/h264/direct?flow=8") as w:
  dec=av.CodecContext.create("h264","r");dec.thread_count=1
  for d in w:
   if not isinstance(d,bytes) or len(d)<10: continue
   w.send(b"\x02"+d[1:9])
   if not dec.is_open and d[0]!=1:continue
   for frame in dec.decode(av.Packet(d[9:])):
    plane=frame.planes[0]
    q.put((time.monotonic(),memoryview(plane)[520*plane.line_size+935]))
def setopt(key,v):
 r=httpx.post('http://'+host+'/api/vm/screen',cookies={'nano-kvm-token':cookie},json={'type':key,'value':v})
 assert r.json()['code']==0
def run():
 k.move(945,540);time.sleep(.1);k.move(960,540);time.sleep(.3)
 threading.Thread(target=pump,daemon=True).start()
 q.get(timeout=5)
 with ws('vm/terminal') as term:
  term.send("stty -echo; for i in $(seq 1 64); do read d || break; case $d in p) printf '\\000\\000\\000\\001' >/dev/hidg1;; m) printf '\\000\\000\\000\\377' >/dev/hidg1;; *) break;; esac; done; stty echo\r")
  try:
   for gop in [10,30,100]:
    setopt("gop",gop)
    name,fps,quality="hid",60,1000
    print("gop",gop)
    #[('stock',60,1000),('hid',60,1000),('hid',30,1000),('hid',60,3000),('hid',60,1000)]:
    setopt('fps',fps);setopt('quality',quality);time.sleep(.55)
    vals=[]
    for i in range(10):
     while not q.empty(): _,prev=q.get()
     t=time.monotonic()
     if name=='stock': k.scroll(1 if i%2==0 else -1)
     else:term.send(('m' if i%2==0 else 'p')+'\r')
     while True:
      u,v=q.get(timeout=2)
      if u-t>1:raise RuntimeError('panel did not change')
      if u>t and abs(v-prev)>95:break
     vals.append(round((u-t)*1000));time.sleep(.075)
    print(name,fps,quality,statistics.median(vals),vals,flush=True)
  finally:
   setopt('gop',30);setopt('fps',60);setopt('quality',1000)
if __name__=='__main__':run()
