import time,io,requests
from PIL import Image
print('TOKEN_REQUIRED',flush=True)
token=input()
r=requests.get('http://127.0.0.1/api/stream/mjpeg',cookies={'nano-kvm-token':token},stream=True,timeout=3)
r.raise_for_status()
def frame():
 while True:
  line=r.raw.readline()
  if not line:raise EOFError
  if line.lower().startswith(b'content-length:'):
   n=int(line.split(b':')[1])
   while r.raw.readline().strip():pass
   d=r.raw.read(n)
   t=time.monotonic()
   img=Image.open(io.BytesIO(d))
   img.draft('L',(240,135))
   img.load()
   return img.getpixel((int(935*img.width/1920),int(520*img.height/1080))),round((time.monotonic()-t)*1000)
with open('/dev/hidg1','wb',buffering=0) as hid:
 for i in range(6):
  prev,_=frame()
  t=time.monotonic()
  hid.write(bytes([0,0,0,255 if i%2==0 else 1]))
  while True:
   val,decode=frame()
   if time.monotonic()-t>1.5:raise RuntimeError('no update')
   if abs(val-prev)>95:break
  print(round(1000*(time.monotonic()-t)),decode,val,flush=True)
r.close()
