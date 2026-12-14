"""Fix the 'is there a sea' precondition in sea8 and sea13: canvas width is not the test.

The adaptive render scale legitimately settles at 0.35, which makes the canvas 144 px wide, and a
`canvas[0] <= 300` test called that 'no sea' three times. The shader sets window.__renderScale and
nothing else does, so that is the honest test.
"""
import glob

fixed = []
for f in ('tests/sea8.py', 'tests/sea13.py'):
    s = open(f).read()
    for key in ('pre', 'start'):
        old = "if out['%s']['noWebgl'] or (out['%s']['canvas'] or [0])[0] <= 300:" % (key, key)
        if s.count(old) == 1:
            s = s.replace(old, "if out['%s']['noWebgl'] or out['%s']['scale'] is None:" % (key, key))
            fixed.append('%s (%s)' % (f, key))
    open(f, 'w').write(s)
print('preconditions fixed:', fixed)
for f in sorted(glob.glob('tests/sea*.py')):
    t = open(f).read()
    if 'canvas' in t and '] <= 300' in t:
        print('STILL HAS A WIDTH TEST:', f)
