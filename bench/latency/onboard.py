from device import *
import base64,zlib
code=pathlib.Path(sys.argv[1]).read_text()
if 'fragments(' in code:code=pathlib.Path('udp/relay.py').read_text()+'\n'+code
with ws('vm/terminal') as w:
 time.sleep(.2)
 w.send("stty -echo; echo READY\r")
 data=''
 while 'READY\r\n' not in data:
  d=w.recv(timeout=3)
  data+=d if isinstance(d,str) else d.decode()
 blob=base64.b64encode(zlib.compress(code.encode())).decode()
 w.send("python3 -c 'import zlib,base64;exec(zlib.decompress(base64.b64decode(\""+blob+"\")))'; echo FINISHED\r")
 for _ in range(12):
  d=str(w.recv(timeout=6))
  if "TOKEN_REQUIRED" in d:break
  print(d[:120])
 else:raise RuntimeError()
 w.send(cookie+'\r')
 while True:
  d=w.recv(timeout=25)
  d=d.decode() if isinstance(d,bytes) else d
  print(d.replace(cookie,'[removed]'),end='',flush=True)
  if 'FINISHED' in d:break
