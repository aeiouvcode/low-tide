import sys
from PIL import Image
import numpy as np
def lin(c): return np.where(c<=0.04045,c/12.92,((c+0.055)/1.055)**2.4)
def L(p):
    a=np.asarray(Image.open(p).convert('RGB'),dtype=np.float32)/255.
    l=lin(a); return 0.2126*l[...,0]+0.7152*l[...,1]+0.0722*l[...,2]
on,off,y0,y1,x0,x1,er=sys.argv[1],sys.argv[2],*map(int,sys.argv[3:8])
A=L(on);B=L(off)
m=np.abs(A-B)>0.10
crop=np.zeros_like(m); crop[y0:y1,x0:x1]=True; m&=crop
e=m.copy()
for _ in range(er):
    t=e.copy(); t[1:-1,1:-1]=e[1:-1,1:-1]&e[:-2,1:-1]&e[2:,1:-1]&e[1:-1,:-2]&e[1:-1,2:]; t[0,:]=False;t[-1,:]=False;t[:,0]=False;t[:,-1]=False; e=t
if e.sum()==0: print('mask empty'); sys.exit()
X=A; hi=np.maximum(X[e],B[e]); lo=np.minimum(X[e],B[e]); r=(hi+.05)/(lo+.05)
print('px %d eroded %d | p1 %.2f p5 %.2f median %.2f min %.2f'%(int(m.sum()),int(e.sum()),np.percentile(r,1),np.percentile(r,5),np.median(r),r.min()))
