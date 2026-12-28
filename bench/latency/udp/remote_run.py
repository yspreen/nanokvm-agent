from relay import *
import av,threading,time,queue
from kvm.client import KVM
q=queue.Queue()
def stream():
 s=peer('<SERVER_TAILNET_IP>','<KVM_TAILNET_IP>')  # fill in
 s.settimeout(12)
 for pkt in receive(s):
  if pkt[0]==1:
   dec=av.CodecContext.create('h264','r');dec.thread_count=1
  for f in dec.decode(av.Packet(pkt[9:])):
   p=f.planes[0]
   q.put((time.monotonic(),memoryview(p)[520*p.line_size+935]))
threading.Thread(target=stream,daemon=True).start()
k=KVM()
q.get(timeout=12)
k.move(945,540);k.move(960,540);time.sleep(.4)
for i in range(10):
 while not q.empty():_,prev=q.get()
 t=time.monotonic();k.scroll(1 if i%2==0 else -1)
 while True:
  u,v=q.get(timeout=2)
  if u-t>1:raise RuntimeError('no change')
  if u>t and abs(v-prev)>95: break
 print(round((u-t)*1000),v,flush=True)
 time.sleep(.1)
