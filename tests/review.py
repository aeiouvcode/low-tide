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


def run(w, h, dpr, out, n=12):
    os.makedirs(out, exist_ok=True)

    def go(s):
        rows = []
        for i in range(n):
            p = i / float(n - 1)
            s.goto('file://' + os.path.join(ROOT, 'index.html'), 2.2)
            a = json.loads(s.evaluate(SET % p))
            time.sleep(0.7)
            d = json.loads(s.evaluate(PROBE))
            path = os.path.join(out, '%d-%02d.png' % (w, i))
            s.screenshot(path)
            rows.append(d)
            print('  %d-%02d  y=%4d/%4d  scene %-6s ch%s panel %d scale %-5s overflow %-22s runs-past-bottom %s'
                  % (w, i, d['y'], a['max'], d['scene'], d['chapter'], d['panel'],
                     d['scale'], d['overflow'] if d['overflow'] else 'none',
                     d.get('clipped') if d.get('clipped') else '-'))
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
    raise SystemExit(1 if run(w, h, dpr, out) else 0)
