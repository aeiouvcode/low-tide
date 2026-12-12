import sys, os, subprocess
import numpy as np
from PIL import Image
sys.path.insert(0, 'tests')
import sweep
from covmask import COVERAGE_CSS, L, BOX

def render(url, out, dpr, win):
    a = ['google-chrome','--headless=new','--no-sandbox','--disable-dev-shm-usage',
         '--user-data-dir=/tmp/cf%d_%s'%(os.getpid(), os.path.basename(out)),
         '--use-angle=swiftshader','--enable-unsafe-swiftshader','--hide-scrollbars',
         '--force-device-scale-factor=%d'%dpr,'--window-size='+win,
         '--virtual-time-budget=3000','--screenshot='+out]
    return subprocess.Popen(a+[url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def erode(m, n=3):
    e = m.copy()
    for _ in range(n):
        z = e.copy()
        z[1:-1,1:-1] = e[1:-1,1:-1]&e[:-2,1:-1]&e[2:,1:-1]&e[1:-1,:-2]&e[1:-1,2:]
        z[0,:]=False; z[-1,:]=False; z[:,0]=False; z[:,-1]=False; e=z
    return e

ch, hr, dpr, win = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
ts = [int(x) for x in sys.argv[5].split(',')]
band_row = int(sys.argv[sys.argv.index('--band-at')+1]) if '--band-at' in sys.argv else None
half = int(sys.argv[sys.argv.index('--band')+1]) if '--band' in sys.argv else 45
CSS = os.environ.get('FIXCSS','')
box = BOX[ch][dpr]
sweep.build(ch)
src = open('S-%s.html'%ch).read()
if CSS: src = src.replace('</head>','<style>%s</style></head>'%CSS,1)
open('S-%s-fx.html'%ch,'w').write(src)
open('S-%s-fxcov.html'%ch,'w').write(src.replace('</head>',COVERAGE_CSS+'</head>',1))
open('S-%s-fxnt.html'%ch,'w').write(src.replace('</head>',COVERAGE_CSS+'</head>',1).replace('</head>','',0))

todo=[]
for t in ts:
    q='?inst=1&clock=freeze&hour=%d&t=%d'%(hr,t)
    todo.append((t,'cov','http://localhost:8899/S-%s-fxcov.html%s'%(ch,q),'/tmp/FX-%d-cov.png'%t))
    todo.append((t,'on','http://localhost:8899/S-%s-fx.html%s'%(ch,q),'/tmp/FX-%d-on.png'%t))
    todo.append((t,'nt','http://localhost:8899/S-%s-nt.html%s'%(ch,q),'/tmp/FX-%d-nt.png'%t))
running=[]
for item in todo:
    while len(running)>=1:
        running[0][1].wait(); running.pop(0)
    running.append((item[0], render(item[2], item[3], dpr, win)))
for _,p in running: p.wait()
rows=[]
for t in ts:
    C=L('/tmp/FX-%d-cov.png'%t); m=C>0.50
    crop=np.zeros_like(m); crop[box[1]:box[3],box[0]:box[2]]=True; m&=crop
    e=erode(m)
    if e.sum()==0: print('t%-3d MASK EMPTY - refusing'%t,flush=True); continue
    A=L('/tmp/FX-%d-on.png'%t); B=L('/tmp/FX-%d-nt.png'%t)
    hi=np.maximum(A[e],B[e]); lo=np.minimum(A[e],B[e]); r=(hi+.05)/(lo+.05)
    ys,xs=e.nonzero()
    near=np.abs(ys-band_row)<=half if band_row is not None else np.zeros(len(ys),bool)
    bs=100.0*float((r[near]<3.0).mean()) if near.sum() else float('nan')
    bp1=np.percentile(r[near],1) if near.sum() else float('nan')
    rows.append((t,float(np.percentile(r,1)),int(e.sum()),float(np.median(r)),bs,bp1,int(near.sum())))
    print('t%-3d p1 %.2f p5 %.2f med %.2f n %6d | %5.2f%% below | band n %5d p1 %.2f %5.2f%% below'%(
        t,np.percentile(r,1),np.percentile(r,5),np.median(r),int(e.sum()),100.0*float((r<3.0).mean()),int(near.sum()),bp1,bs),flush=True)
if rows:
    w=min(rows,key=lambda x:x[1]); wb=max(rows,key=lambda x:x[4])
    print('\nCELL p1 min %.2f at t%d | worst band share %.2f%% at t%d (band p1 %.2f) | %d instants'%(w[1],w[0],wb[4],wb[0],wb[5],len(rows)))
