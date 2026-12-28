"""Motion detector for a decoded Y plane. No screen capture or input."""
from math import ceil

class Detector:
    """Arm against the last complete frame. Reject stale sequence numbers."""
    def __init__(self, box, stride, height, delta=28, fraction=.005):
        x,y,w,h=box
        if min(x,y)<0 or min(w,h)<=0 or x+w>stride or y+h>height:
            raise ValueError("invalid observation area")
        dx,dy=max(1,ceil(w/64)),max(1,ceil(h/36))
        self.rows=[slice(i*stride+x,i*stride+x+w,dx) for i in range(y,y+h,dy)]
        self.length=stride*height
        self.delta,self.fraction=delta,fraction
        self.ref=None

    def sample(self, plane):
        if len(plane)!=self.length:
            raise ValueError("frame geometry changed")
        return b''.join(plane[s] for s in self.rows)

    def arm(self, seq, plane):
        self.ref=self.sample(plane)
        self.limit=max(3,ceil(len(self.ref)*self.fraction))
        self.seq=seq

    def changed(self, seq, plane):
        if self.ref is None or seq<=self.seq:
            return False
        self.seq=seq
        sample=self.sample(plane)
        if sample==self.ref:
            return False
        count=0
        for a,b in zip(self.ref,sample):
            if abs(a-b)>=self.delta:
                count+=1
                if count>=self.limit:
                    self.ref=None
                    return True
        return False
