"""Loopback test and deterministic simulated delivery. No live screen or Internet."""
import random, statistics, socket, time
from relay import Receiver, fragments

def packets():
    rng=random.Random(20)
    for i in range(3600):
        yield bytes([int(i%30==0)])+i.to_bytes(8,'little')+rng.randbytes(24000 if i%30==0 else 1500)

def loop():
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
        sock.bind(('127.0.0.1',0))
        sock.settimeout(1)
        rx=Receiver()
        times=[]
        for i,p in enumerate(packets()):
            begin=time.perf_counter()
            result=None
            for d in fragments(i,p):
                sock.sendto(d,sock.getsockname())
                result=rx.accept(sock.recv(2048)) or result
            assert result==p
            times.append((time.perf_counter()-begin)*1000)
        print('loopback ms median/p95', statistics.median(times),sorted(times)[3420])

def sim(loss):
    rng=random.Random(32)
    rx=Receiver()
    arrivals=[]
    originals=list(packets())
    tcp=[]
    queue=0
    for i,p in enumerate(originals):
        t=i*1000/60
        arrival=t+36+rng.uniform(0,3)
        for j,d in enumerate(fragments(i,p)):
            lost=rng.random()<loss
            if not lost:
                arrivals.append((t+36+rng.uniform(0,3),d))
            if j*1152 < len(p) and lost:
                arrival=t+108
        queue=max(queue,arrival)
        tcp.append((queue,t))
    udp=[]
    for arrival,d in sorted(arrivals):
        p=rx.accept(d)
        if p:
            i=int.from_bytes(p[1:9],'little')
            assert p==originals[i]
            udp.append((arrival,i*1000/60))
    for name,frames in [('TCP model',tcp),('UDP FEC',udp)]:
        ages=[]
        k=-1
        for i in range(60,3600):
            now=i*1000/60
            while k+1<len(frames) and frames[k+1][0]<=now:
                k+=1
            if k>=0:
                ages.append(now-frames[k][1])
        print(loss,name,len(frames),*[round(sorted(ages)[int(q*len(ages))],1) for q in (.5,.95,.99)])
if __name__=='__main__':
    loop()
    for rate in [0,.001,.01,.03]: sim(rate)
