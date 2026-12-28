from detector import Detector
import time,statistics
a=bytes([96])*1920*1080
noise=bytes([104])*len(a)
outside=bytearray(a)
outside[:1920*160]=bytes(1920*160)
b=bytearray(a)
for i in range(250,278):
    b[1920*i+400:1920*i+900]=bytes(500)
d=Detector((300,200,900,600),1920,1080)
d.arm(1,a)
assert not d.changed(1,b)
assert not d.changed(2,noise)
assert not d.changed(3,outside)
assert d.changed(4,b)
assert not d.changed(5,b)
try:d.arm(6,a[:40])
except ValueError:pass
else:raise AssertionError()
for frame in (a,noise,b):
    data=[]
    for i in range(100):
        d.arm(0,a)
        t=time.perf_counter()
        result=d.changed(1,frame)
        data.append((time.perf_counter()-t)*1000)
    print(result,round(statistics.median(data),3),'ms')
