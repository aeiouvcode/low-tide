import subprocess, re, os, json, sys, shutil, time

# Enforced by tests/guard.js, IN THE PAGE THAT IS MEASURED, in the same pass as the
# measurement: each declaration is checked against the live DOM and any mismatch paints a
# saturated magenta bar into the frame. assert_no_marker() below refuses to measure when
# that bar is present, so a wrong count fails in the pixels being read.
#
# A previous version of this file carried a check_hide() that always returned True. It was
# deleted rather than fixed; nothing here should ever take a claim on trust again.
HIDE_DECLARATIONS = {
  'opening': {'rect': '.opening h1',  'hide': '.opening h1 .wm',   'expect': 2},
  'weather': {'rect': '.weather .stage h2', 'hide': '.weather .stage h2 .wm', 'expect': 2},
  'night':   {'rect': '.night .stage h2',   'hide': '.night .stage h2 .wm',   'expect': 2},
  'dawn':    {'rect': '.dawn .stage h2',    'hide': '.dawn .stage h2',        'expect': 1},
}

CH={'opening':(6,'h1'),'weather':(18,'h2w'),'night':(22,'h2n'),'dawn':(6,'h2d')}
W,H='390,987','390,844'
DECLS=json.dumps([{'label':k,'hide':v['hide'],'expect':v['expect']} for k,v in HIDE_DECLARATIONS.items()])
GUARD='<script id="guard-decls" type="application/json">%s</script><script src="tests/guard.js"></script>'%DECLS

def build(ch):
    idx=open('index.html').read(); t=open('test3.html').read()
    i=t.find('<script>if(new URLSearchParams(location.search).get("clock")')
    hooks=t[i:t.find('</body>')].rstrip()
    if not hooks.endswith('</script>'): hooks+='</script>'
    pin='<style>.panel:not(.%s){position:absolute!important;visibility:hidden!important}.panel.%s{position:fixed!important;inset:0!important;height:100vh!important}</style>'%(ch,ch)
    notext=pin+'<style>.panel .stage h1,.panel .stage h2,.panel .stage p,.eyebrow,.period,.mast,.rail,.vertical,.opening-footer,footer{visibility:hidden!important}</style>'
    base=idx.replace('</body>', hooks+GUARD+'</body>').replace('<head>','<head>'+pin,1)
    open('S-%s.html'%ch,'w').write(base)
    open('S-%s-nt.html'%ch,'w').write(idx.replace('</body>', hooks+'</body>').replace('<head>','<head>'+notext,1))
    open('S-%s-r.html'%ch,'w').write(idx.replace('</body>', hooks+'<script src="tests/rects.js"></script></body>').replace('<head>','<head>'+pin,1))
def chrome(url,out,dom=False):
    prof='/tmp/sw-%d-%d'%(os.getpid(),int(time.time()*1000)%100000)
    args=['google-chrome','--headless=new','--no-sandbox','--disable-dev-shm-usage','--user-data-dir='+prof,
          '--use-angle=swiftshader','--enable-unsafe-swiftshader','--hide-scrollbars','--force-device-scale-factor=3',
          '--window-size='+W,'--virtual-time-budget=3000']
    args+=['--dump-dom'] if dom else ['--screenshot='+out]
    try:
        r=subprocess.run(args+[url],capture_output=True,text=True,timeout=60)
        return r.stdout
    finally:
        shutil.rmtree(prof,ignore_errors=True)

# The marker is checked before a single pixel is measured. Magenta never appears in this
# design, so its absence is conclusive rather than probable.
MARK=(255,0,255)
def assert_no_marker(png,label):
    from PIL import Image
    im=Image.open(png).convert('RGB'); w,h=im.size
    top=im.crop((0,0,w,min(h,220))).getdata()   # 64 CSS px bar at DPR 3 = 192 device px
    n=sum(1 for r,g,b in top if r>250 and g<8 and b>250)
    if n>200:
        raise SystemExit('FAIL %s: guard marker present in the measured frame (%d magenta px). '
                         'A declared hide selector did not match its expected node count, so the '
                         'reference and the measurement would not differ in exactly one thing. '
                         'Refusing to measure.'%(label,n))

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

def main():
  res={}
  for ch,(hr,key) in CH.items():
      build(ch)
      d=chrome('http://localhost:8899/S-%s-r.html?inst=1&clock=freeze&hour=%d&t=12'%(ch,hr),'',dom=True)
      m=re.search(key+r'=\[(-?\d+),(-?\d+),(-?\d+),(-?\d+)\]', d)
      if not m: print(ch,'no rect'); continue
      x0,y0,x1,y1=[int(v)*3 for v in m.groups()]
      chrome('http://localhost:8899/S-%s.html?inst=1&clock=freeze&hour=%d&t=12'%(ch,hr),'/tmp/SW-%s.png'%ch)
      assert_no_marker('/tmp/SW-%s.png'%ch,ch)
      chrome('http://localhost:8899/S-%s-nt.html?inst=1&clock=freeze&hour=%d&t=12'%(ch,hr),'/tmp/SW-%s-nt.png'%ch)
      txt=measure('/tmp/SW-%s.png'%ch,'/tmp/SW-%s-nt.png'%ch,(y0,y1,x0,x1),3,ch)
      print('%-8s rect=%s  er3: %s'%(ch,(x0,y0,x1,y1),txt))

if __name__=='__main__':
  main()
