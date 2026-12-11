import subprocess, re, os, json, sys
CH={'opening':(6,'h1'),'weather':(18,'h2w'),'night':(22,'h2n'),'dawn':(6,'h2d')}
W,H='390,987','390,844'
def build(ch):
    idx=open('index.html').read(); t=open('test3.html').read()
    i=t.find('<script>if(new URLSearchParams(location.search).get("clock")')
    hooks=t[i:t.find('</body>')].rstrip()
    if not hooks.endswith('</script>'): hooks+='</script>'
    pin='<style>.panel:not(.%s){position:absolute!important;visibility:hidden!important}.panel.%s{position:fixed!important;inset:0!important;height:100vh!important}</style>'%(ch,ch)
    notext=pin+'<style>.panel .stage h1,.panel .stage h2,.panel .stage p,.eyebrow,.period,.mast,.rail,.vertical,.opening-footer,footer{visibility:hidden!important}</style>'
    base=idx.replace('</body>', hooks+'</body>').replace('<head>','<head>'+pin,1)
    open('S-%s.html'%ch,'w').write(base)
    open('S-%s-nt.html'%ch,'w').write(idx.replace('</body>', hooks+'</body>').replace('<head>','<head>'+notext,1))
    open('S-%s-r.html'%ch,'w').write(idx.replace('</body>', hooks+'<script src="tests/rects.js"></script></body>').replace('<head>','<head>'+pin,1))
def chrome(url,out,dom=False):
    args=['google-chrome','--headless=new','--no-sandbox','--disable-dev-shm-usage','--user-data-dir=/tmp/sw%d'%os.getpid(),
          '--use-angle=swiftshader','--enable-unsafe-swiftshader','--hide-scrollbars','--force-device-scale-factor=3',
          '--window-size='+W,'--virtual-time-budget=3000']
    args+=['--dump-dom'] if dom else ['--screenshot='+out]
    r=subprocess.run(args+[url],capture_output=True,text=True,timeout=60)
    return r.stdout
res={}
for ch,(hr,key) in CH.items():
    build(ch)
    d=chrome('http://localhost:8899/S-%s-r.html?inst=1&clock=freeze&hour=%d&t=12'%(ch,hr),'',dom=True)
    m=re.search(key+r'=\[(-?\d+),(-?\d+),(-?\d+),(-?\d+)\]', d)
    if not m: print(ch,'no rect'); continue
    x0,y0,x1,y1=[int(v)*3 for v in m.groups()]
    chrome('http://localhost:8899/S-%s.html?inst=1&clock=freeze&hour=%d&t=12'%(ch,hr),'/tmp/SW-%s.png'%ch)
    chrome('http://localhost:8899/S-%s-nt.html?inst=1&clock=freeze&hour=%d&t=12'%(ch,hr),'/tmp/SW-%s-nt.png'%ch)
    o=subprocess.run(['python3','/tmp/lt/meas6.py','/tmp/SW-%s.png'%ch,'/tmp/SW-%s-nt.png'%ch,str(y0),str(y1),str(x0),str(x1),'3'],capture_output=True,text=True)
    print('%-8s rect=%s  er3: %s'%(ch,(x0,y0,x1,y1),o.stdout.strip() or o.stderr.strip()[-80:]))
