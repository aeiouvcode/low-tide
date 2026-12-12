import subprocess, functools, numpy as np
from PIL import Image
print=functools.partial(print,flush=True)
scenes=[round(0.55+0.03*i,2) for i in range(18)]
imgs=[]
for i,sc in enumerate(scenes):
    out='/tmp/dn-%02d.png'%i
    subprocess.run(['google-chrome','--headless=new','--no-sandbox','--disable-dev-shm-usage',
      '--user-data-dir=/tmp/dn%d'%i,'--use-angle=swiftshader','--enable-unsafe-swiftshader',
      '--hide-scrollbars','--force-device-scale-factor=1.5','--window-size=411,914',
      '--virtual-time-budget=4000','--screenshot='+out,
      'http://localhost:8899/tests/light.html?travel=20&scene=%.2f&t=12'%sc],
      capture_output=True,text=True,timeout=120)
    imgs.append(np.asarray(Image.open(out).convert('RGB'),dtype=np.float32)/255.)
print('captured',len(imgs))
d=[]
for i in range(1,len(imgs)):
    d.append((scenes[i], float(np.abs(imgs[i]-imgs[i-1]).mean())))
for sc,v in d: print('  scene %.2f  mean|d| %.5f'%(sc,v))
mx=max(d,key=lambda x:x[1]); idx=d.index(mx)
nb=[round(d[j][1],5) for j in range(max(0,idx-2),min(len(d),idx+3))]
print()
print('largest step at scene %.2f = %.5f ; window %s'%(mx[0],mx[1],nb))
