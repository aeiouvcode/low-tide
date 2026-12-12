import sys, os, subprocess
import numpy as np
from PIL import Image
sys.path.insert(0,'tests')
import sweep
from covmask import COVERAGE_CSS, L, BOX
KEEP = COVERAGE_CSS.replace('text-shadow:none!important;','')
CSS = os.environ.get('FIXCSS','')
def chrome(url,out,dpr,win):
    a=['google-chrome','--headless=new','--no-sandbox','--disable-dev-shm-usage','--user-data-dir=/tmp/c3%d_%s'%(os.getpid(),os.path.basename(out)),
       '--use-angle=swiftshader','--enable-unsafe-swiftshader','--hide-scrollbars','--force-device-scale-factor=%d'%dpr,
       '--window-size='+win,'--virtual-time-budget=3000','--screenshot='+out]
    subprocess.run(a+[url],capture_output=True,text=True,timeout=90)
ch,hr,dpr,win=sys.argv[1],int(sys.argv[2]),int(sys.argv[3]),sys.argv[4]
box=BOX[ch][dpr]
sweep.build(ch)
src=open('S-%s.html'%ch).read()
open('S-%s-ck.html'%ch,'w').write(src.replace('</head>',KEEP+'</head>',1))
fix=src.replace('</head>','<style>%s</style></head>'%CSS,1) if CSS else src
open('S-%s-fx3.html'%ch,'w').write(fix)
nt=open('S-%s-nt.html'%ch).read()
open('S-%s-fx3nt.html'%ch,'w').write(nt.replace('</head>','<style>%s</style></head>'%CSS,1) if CSS else nt)
chrome('http://localhost:8899/S-%s-ck.html?inst=1&clock=freeze&hour=%d&t=12'%(ch,hr),'/tmp/C3-cov.png',dpr,win)
chrome('http://localhost:8899/S-%s-fx3.html?inst=1&clock=freeze&hour=%d&t=12'%(ch,hr),'/tmp/C3-on.png',dpr,win)
chrome('http://localhost:8899/S-%s-fx3nt.html?inst=1&clock=freeze&hour=%d&t=12'%(ch,hr),'/tmp/C3-off.png',dpr,win)
for cut,er in ((0.50,3),(0.95,7)):
    C=L('/tmp/C3-cov.png'); m=C>cut
    crop=np.zeros_like(m); crop[box[1]:box[3],box[0]:box[2]]=True; m&=crop
    e=m.copy()
    for _ in range(er):
        z=e.copy(); z[1:-1,1:-1]=e[1:-1,1:-1]&e[:-2,1:-1]&e[2:,1:-1]&e[1:-1,:-2]&e[1:-1,2:]
        z[0,:]=False;z[-1,:]=False;z[:,0]=False;z[:,-1]=False;e=z
    A=L('/tmp/C3-on.png');B=L('/tmp/C3-off.png')
    hi=np.maximum(A[e],B[e]);lo=np.minimum(A[e],B[e]);r=(hi+.05)/(lo+.05)
    ys,xs=e.nonzero(); s=(ys>=450)&(ys<525); rr=r[s]
    print('cut %.2f er %d: n %6d p1 %.2f %.1f%% | band n %5d p5 %.2f %5.1f%% below'%(
        cut,er,int(e.sum()),np.percentile(r,1),100*(r<3.0).mean(),int(s.sum()),np.percentile(rr,5),100*(rr<3.0).mean()))
