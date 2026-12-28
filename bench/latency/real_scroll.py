import os,sys,io,json
from kvm.client import KVM
k=KVM()
orig=k.call
def only(tool,**kw):
    assert tool in ('cube_scroll_mouse','cube_screenshot')
    if tool=="cube_scroll_mouse":
        import socket
        with socket.create_connection(("127.0.0.1",32597),2) as c:
            if c.recv(2)!=b"ok": raise RuntimeError("pointer or event guard")
    return orig(tool,**kw)
k.call=only
im=k.screenshot()
print(im.size, k.live.error,file=sys.stderr)
if sys.argv[1]=="sample":
    import time,base64
    for i in range(9):
        if i: k.scroll(1)
        time.sleep(.21)
        b=io.BytesIO();k.screenshot().crop((847,425,1040,655)).save(b,"PNG");print(base64.b64encode(b.getvalue()).decode(),flush=True)
    exit()
if sys.argv[1]=="probe":
    k.scroll(1)
elif sys.argv[1]=="show":
    im.crop((780,380,1140,700)).save(sys.stdout.buffer,'PNG')
else:
    from kvm.script import run
    k.move=lambda *a:None
    print(json.dumps(run(k,"capture down",list(map(int,sys.argv[1:])))))
