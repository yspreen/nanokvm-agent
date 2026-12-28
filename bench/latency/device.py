import os,sys,time,pathlib
from websockets.sync.client import connect
host=os.environ['KVM_URL'].split('://')[-1]
cookie=pathlib.Path(os.environ['KVM_VIDEO_SESSION']).read_text().strip()
def ws(path):
 return connect('ws://'+host+'/api/'+path,additional_headers={'Cookie':'nano-kvm-token='+cookie},compression=None,close_timeout=.15)
if __name__=='__main__':
 with ws('vm/terminal') as w:
  time.sleep(.12)
  w.send(sys.argv[1]+'; echo _END_\r')
  while True:
   d=w.recv(timeout=10)
   if isinstance(d,bytes):d=d.decode(errors='ignore')
   print(d,end='')
   if '_END_' in d and 'echo' not in d and len(d)>2:break
