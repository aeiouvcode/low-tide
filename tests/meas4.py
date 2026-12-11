import sys
from PIL import Image
import numpy as np
def lin(c): return np.where(c<=0.04045,c/12.92,((c+0.055)/1.055)**2.4)
def L(p):
    a=np.asarray(Image.open(p).convert('RGB'),dtype=np.float32)/255.
    l=lin(a); return 0.2126*l[...,0]+0.7152*l[...,1]+0.0722*l[...,2]
on,pl,y0,y1,x0,x1=sys.argv[1],sys.argv[2],*map(int,sys.argv[3:7])
cut=int(sys.argv[7]) if len(sys.argv)>7 else None
A=L(on);B=L(pl)
m=np.abs(A-B)>0.10
crop=np.zeros_like(m); crop[y0:y1,x0:x1]=True; m&=crop
e=m.copy()
e[1:-1,1:-1]=m[1:-1,1:-1]&m[:-2,1:-1]&m[2:,1:-1]&m[1:-1,:-2]&m[1:-1,2:]
def stats(mm):
    hi=np.maximum(A[mm],B[mm]); lo=np.minimum(A[mm],B[mm]); r=(hi+.05)/(lo+.05)
    return r.min(),np.percentile(r,1),np.percentile(r,5),np.median(r)
print('mask px',int(m.sum()),'eroded',int(e.sum()))
mn,p1,p5,med=stats(e)
print('core: min %.2f p1 %.2f p5 %.2f median %.2f'%(mn,p1,p5,med))
if cut is not None:
    ys,xs=np.where(e); band=(ys>=cut-2)&(ys<cut+8)
    e2=e.copy(); e2[ys[band],xs[band]]=False
    mn2,p12,p52,med2=stats(e2)
    hi=np.maximum(A[e],B[e]); lo=np.minimum(A[e],B[e]); ex=(hi+.05)/(lo+.05)
    print('interior (band cut-2..cut+8 excluded): min %.2f p1 %.2f p5 %.2f median %.2f'%(mn2,p12,p52,med2))
    print('excluded worst %.2f'%ex[band].min())
