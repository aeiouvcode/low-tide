"""review: the standard frame set for a design review, at every width the page is judged at.

WHY THIS EXISTS. The opening copy overflowed the viewport by 30.7 px at 1024 wide and the twelve frames
that had been used for every design decision were 412 wide, so the review set could not have shown it.
A phone-only review set cannot see a desktop-only defect, and the reverse is true as well. The widths are
therefore part of the instrument, not something a reviewer remembers to add:

    412 x 915  dpr 2   the phone, twelve even scroll intervals
   1024 x 768  dpr 1   the narrow desktop, same twelve
   1440 x 1043 dpr 1   the wide desktop, same twelve

Each frame is a fresh load so the adaptive render scale starts from the same place, and the scroll position,
the scene value and the panel are printed beside every frame so a defect can be located without guessing
which frame it was.

    python3 tests/review.py 1440 1043 1 --out /downloads/rev
"""
import json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp

PIN_H = 1.0      # metres; 1.0 is the neutral value (sea.x = 1.00) and the timeout default
PIN_P = 10.0     # seconds; 10 s is the neutral value (sea.y = 1.00)
PIN_DIR = 289.0  # degrees; 289 is the bearing that resolves to zero rotation

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WIDTHS = [(412, 915, 2), (1024, 768, 1), (1440, 1043, 1)]

SET = """JSON.stringify((function(){
  var st=document.getElementById('__nosmooth');
  if(!st){st=document.createElement('style');st.id='__nosmooth';
    st.textContent='html{scroll-behavior:auto!important}';document.head.appendChild(st);}
  var m=document.documentElement.scrollHeight-innerHeight;
  document.scrollingElement.scrollTop=Math.round(%f*m);
  return {max:m, got:Math.round(scrollY)};})())"""
# THE SEA PIN. The field is multiplied by sea.x = clamp(0.6 + 0.4h, 0.7, 1.6) on a live Open-Meteo wave
# height and rotated up to 20 degrees by the forecast direction, so two runs taken at different weather are
# two different seas and a before-and-after across them is void. Pin h=1.0 m, period 10 s, direction 289
# degrees, which resolves to sea = (1.00, 1.00, 0.000) - the same vector the shader initialises and the same
# one a timed-out fetch leaves behind. Replacing __setSea with a no-op afterwards stops a late fetch from
# overwriting the pin mid-frame. The value is printed with every frame.
PIN = """(function(){
  if(!window.__setSea) return 'NO-PIN: __setSea absent';
  window.__setSea(%f,%f,%f);
  window.__setSea=function(){};
  var x=Math.max(.7,Math.min(1.6,.6+.4*%f)), y=Math.max(.6,Math.min(1.5,10/%f));
  var a=Math.max(-.35,Math.min(.35,(((%f-289)+540)%%360-180)*Math.PI/180));
  return 'h=%g p=%g dir=%g sea=('+x.toFixed(2)+','+y.toFixed(2)+','+a.toFixed(3)+')';})()"""

PROBE = """JSON.stringify((function(){
  var ps=[].slice.call(document.querySelectorAll('.panel'));
  var best=null,bd=1e9;
  for(var j=0;j<ps.length;j++){var r=ps[j].getBoundingClientRect();
    var d=Math.abs((r.top+r.bottom)/2-innerHeight/2); if(d<bd){bd=d;best=ps[j];}}
  var t=best?(best.innerText||'').replace(/[\\r\\n\\t ]+/g,' ').trim().slice(0,120):'';
  // Two exclusions, both found by running this and reading the frames:
  //   aria-hidden decorative layers (.scrim, .plate, .wm) are wider than the frame on purpose;
  //   a panel is taller than the frame by design, so its own children sit past the bottom edge when the
  //   panel is not centred. Overflow is therefore horizontal for anything on screen, and vertical only
  //   for an element that STARTS inside the frame and runs off the bottom of it.
  var over=[], clipped=[];
  if(best) [].slice.call(best.querySelectorAll('*')).forEach(function(e){
    if(e.getAttribute&&e.getAttribute('aria-hidden')==='true') return;
    if(e.classList&&e.classList.contains('stage')) return;
    if(!(e.textContent||'').replace(/\s+/g,'')) return;
    var b=e.getBoundingClientRect();
    if(b.width<=0) return;
    if(b.bottom<0||b.top>innerHeight||b.right<0||b.left>innerWidth) return;
    var bad=[];
    if(b.right>innerWidth+0.5) bad.push('right'+Math.round(b.right));
    if(b.left<-0.5) bad.push('left'+Math.round(b.left));
    // a panel is taller than the frame by design, so a long paragraph that starts on screen and runs
    // past the bottom edge is the page scrolling, not a defect: reported, never counted.
    if(b.top>=-0.5&&b.height<innerHeight&&b.bottom>innerHeight+0.5) clipped.push((e.className||e.tagName)+':'+Math.round(b.bottom));
    if(bad.length) over.push((e.className||e.tagName)+':'+bad.join(','));
  });
  // scoped to the panel at the centre of the frame: a panel entering from below is not a defect
  return {y:Math.round(scrollY), scene:Math.round(window.__scene*1000)/1000,
          chapter:document.body.dataset.chapter, panel:ps.indexOf(best),
          scale:window.__renderScale, overflow:over.slice(0,4), clipped:clipped.slice(0,3), text:t};})())"""


def run(w, h, dpr, out, n=12, at=None, only=None):
    os.makedirs(out, exist_ok=True)
    idx = only if only is not None else list(range(n))
    positions = [(i, (at if at is not None else i / float(max(n - 1, 1)))) for i in idx]

    def go(s):
        rows = []
        for i, pos in positions:
            p = pos
            s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.2)
            pin = s.evaluate(PIN % (PIN_H, PIN_P, PIN_DIR, PIN_H, PIN_P, PIN_DIR, PIN_H, PIN_P, PIN_DIR))
            a = json.loads(s.evaluate(SET % p))
            time.sleep(0.7)
            d = json.loads(s.evaluate(PROBE))
            d['pin'] = pin
            path = os.path.join(out, '%d-%02d.png' % (w, i))
            s.screenshot(path)
            rows.append(d)
            print('  %d-%02d  y=%4d/%4d  scene %-6s ch%s panel %d scale %-5s overflow %-22s runs-past-bottom %-40s %s'
                  % (w, i, d['y'], a['max'], d['scene'], d['chapter'], d['panel'],
                     d['scale'], d['overflow'] if d['overflow'] else 'none',
                     d.get('clipped') if d.get('clipped') else '-', d['pin']))
        return rows

    print('--- %dx%d dpr %d ---' % (w, h, dpr))
    rows = cdp.with_session(w, h, dpr, go)
    bad = sum(1 for r in rows if r['overflow'])
    print('  %d frames, %d with an element past the viewport edge' % (len(rows), bad))
    return bad


if __name__ == '__main__':
    a = sys.argv[1:]
    if a and a[0] == '--all':
        total = 0
        for (w, h, d) in WIDTHS:
            total += run(w, h, d, '/downloads/rev')
        raise SystemExit(1 if total else 0)
    w, h, dpr = int(a[0]), int(a[1]), int(a[2])
    out = a[a.index('--out') + 1] if '--out' in a else '/downloads/rev'
    if '--pin-h' in a: PIN_H = float(a[a.index('--pin-h') + 1])
    if '--pin-dir' in a: PIN_DIR = float(a[a.index('--pin-dir') + 1])
    n = int(a[a.index('--n') + 1]) if '--n' in a else 12
    at = float(a[a.index('--at') + 1]) if '--at' in a else None
    only = [int(x) for x in a[a.index('--only') + 1].split(',')] if '--only' in a else None
    raise SystemExit(1 if run(w, h, dpr, out, n, at, only) else 0)
