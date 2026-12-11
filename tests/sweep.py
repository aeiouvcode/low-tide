import subprocess, re, os, json, sys

# DATA ONLY. Nothing in this file enforces these counts and nothing in this file reads
# this table. It is the declaration set for the in-image marker guard, which is NOT
# BUILT. Do not read this table as a check, and do not describe it as one: a previous
# version of this file carried a check_hide() that always returned True, which is worse
# than nothing because its shape said it validated. That function is deleted, not fixed.
HIDE_DECLARATIONS = {
  'opening': {'rect': '.opening h1',  'hide': '.opening h1 .wm',   'expect': 2},
  'weather': {'rect': '.weather .stage h2', 'hide': '.weather .stage h2 .wm', 'expect': 2},
  'night':   {'rect': '.night .stage h2',   'hide': '.night .stage h2 .wm',   'expect': 2},
  'dawn':    {'rect': '.dawn .stage h2',    'hide': '.dawn .stage h2',        'expect': 1},
}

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

# A mask that matched nothing is a failure, not a result. Same for a hide selector
# that matches no element: the reference must differ from the measured image in
# exactly one thing, and "nothing" is not one thing.
def measure(on, off, box, er, label):
    out=subprocess.run(['python3','tests/meas6.py',on,off,*map(str,box),str(er)],capture_output=True,text=True)
    txt=(out.stdout or '').strip()
    if 'mask empty' in txt or not txt:
        raise SystemExit('FAIL %s: mask is empty - the hide selector matched nothing, so the '
                         'reference and the measurement are the same image' % label)
    return txt

res={}
for ch,(hr,key) in CH.items():
    build(ch)
    d=chrome('http://localhost:8899/S-%s-r.html?inst=1&clock=freeze&hour=%d&t=12'%(ch,hr),'',dom=True)
    m=re.search(key+r'=\[(-?\d+),(-?\d+),(-?\d+),(-?\d+)\]', d)
    if not m: print(ch,'no rect'); continue
    x0,y0,x1,y1=[int(v)*3 for v in m.groups()]
    chrome('http://localhost:8899/S-%s.html?inst=1&clock=freeze&hour=%d&t=12'%(ch,hr),'/tmp/SW-%s.png'%ch)
    chrome('http://localhost:8899/S-%s-nt.html?inst=1&clock=freeze&hour=%d&t=12'%(ch,hr),'/tmp/SW-%s-nt.png'%ch)
    txt=measure('/tmp/SW-%s.png'%ch,'/tmp/SW-%s-nt.png'%ch,(y0,y1,x0,x1),3,ch)
    print('%-8s rect=%s  er3: %s'%(ch,(x0,y0,x1,y1),txt))
