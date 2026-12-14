"""Give the CHROME Popen (not the http.server one) its own session, in every sea harness."""
import glob, re

pat = re.compile(r"(ch = subprocess\.Popen\(\[(?:.|\n)*?stdout=subprocess\.DEVNULL, stderr=subprocess\.DEVNULL)\)")
n = 0
for f in sorted(glob.glob('tests/sea*.py')):
    t = open(f).read()
    before = t
    t = pat.sub(lambda m: m.group(1) + ", start_new_session=True)", t, count=1)
    if t != before:
        open(f, 'w').write(t)
        n += 1
print('chrome Popens given their own session:', n)
for f in sorted(glob.glob('tests/sea*.py')):
    t = open(f).read()
    ch = 'ch = subprocess.Popen(' in t
    ok = re.search(r"ch = subprocess\.Popen\(\[(?:.|\n)*?start_new_session=True\)", t) is not None
    print('%-14s has_chrome_popen=%s own_session=%s' % (f, ch, ok))
