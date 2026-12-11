import sys
from PIL import Image
import numpy as np
def lin(c): return np.where(c<=0.04045,c/12.92,((c+0.055)/1.055)**2.4)
def L(p):
    a=np.asarray(Image.open(p).convert('RGB'),dtype=np.float32)/255.
    l=lin(a); return 0.2126*l[...,0]+0.7152*l[...,1]+0.0722*l[...,2]
base_on,base_off,y0,y1,x0,x1=sys.argv[1],sys.argv[2],*map(int,sys.argv[3:7])
cut=int(sys.argv[7])
A=L(base_on);B=L(base_off)
m=np.abs(A-B)>0.10
crop=np.zeros_like(m); crop[y0:y1,x0:x1]=True; m&=crop
e=m.copy(); e[1:-1,1:-1]=m[1:-1,1:-1]&m[:-2,1:-1]&m[2:,1:-1]&m[1:-1,:-2]&m[1:-1,2:]
ys,xs=np.where(e); band=(ys>=cut-2)&(ys<cut+8); e[ys[band],xs[band]]=False
print('FIXED MASK px',int(e.sum()))
for p in sys.argv[8:]:
    X=L(p); hi=np.maximum(X[e],B[e]); lo=np.minimum(X[e],B[e]); r=(hi+.05)/(lo+.05)
    print('%-28s p1 %.2f p5 %.2f median %.2f min %.2f'%(p.split('/')[-1],np.percentile(r,1),np.percentile(r,5),np.median(r),r.min()))
