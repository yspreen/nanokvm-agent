import cv2,numpy as np,base64
from kvm.document import align
ims=[cv2.imdecode(np.frombuffer(base64.b64decode(l),np.uint8),0) for l in open('bench/results/samples.txt')]
for a,b in zip(ims,ims[1:]):
 x=cv2.matchTemplate(a,b[:-60],cv2.TM_CCOEFF_NORMED).ravel();d=int(x.argmax())
 diff=cv2.absdiff(a[d:],b[:len(a)-d])
 print(d,align(a,b),round(x[d],3),round(diff.mean(),2),round((diff>40).mean(),3),round(cv2.matchTemplate(a,b,cv2.TM_CCOEFF_NORMED)[0,0],3))
for a,b in zip(ims,ims[1:]):
 a,b=[cv2.GaussianBlur(im,(5,5),1) for im in (a,b)]
 print(align(a,b),cv2.absdiff(a[10:],b[:-10]).mean(),(cv2.absdiff(a[10:],b[:-10])>40).mean())
