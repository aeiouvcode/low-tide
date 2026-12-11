"""Prove the in-image guard fires before trusting it.

A guard that has never been seen to fail is the thing it guards against. This runs the
guard against a page where a declared selector deliberately matches nothing, requires the
magenta marker to appear in the frame AND sweep.assert_no_marker to refuse, and then runs
it against the real page and requires both to pass.

    python3 tests/guard_selftest.py

Exit 0 only when the broken page is caught and the real page is not.
"""
import sys, os, json, subprocess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sweep

CH = 'opening'
HR = 6
URL = 'http://localhost:8899/%s?inst=1&clock=freeze&hour=%d&t=12'


def shot(page, out):
    sweep.chrome(URL % (page, HR), out)


def marker_pixels(png):
    from PIL import Image
    im = Image.open(png).convert('RGB')
    w, h = im.size
    top = im.crop((0, 0, w, min(h, 220))).getdata()
    return sum(1 for r, g, b in top if r > 250 and g < 8 and b > 250)


def main():
    sweep.build(CH)
    good = 'S-%s.html' % CH
    broken = 'S-%s-broken.html' % CH

    # Same page, one declaration deliberately wrong: a selector that matches nothing.
    html = open(good).read()
    bad = json.dumps([{'label': 'opening', 'hide': '.this-selector-matches-nothing', 'expect': 2}])
    start = html.index('<script id="guard-decls" type="application/json">')
    end = html.index('</script>', start) + len('</script>')
    open(broken, 'w').write(
        html[:start] +
        '<script id="guard-decls" type="application/json">%s</script>' % bad +
        html[end:])

    ok = True

    shot(broken, '/tmp/guard-broken.png')
    n_bad = marker_pixels('/tmp/guard-broken.png')
    print('broken page : %d magenta px in the top strip' % n_bad)
    if n_bad <= 200:
        print('PROOF FAILED: the marker did not fire on a selector that matches nothing')
        ok = False
    try:
        sweep.assert_no_marker('/tmp/guard-broken.png', 'selftest-broken')
        print('PROOF FAILED: assert_no_marker accepted a frame carrying the marker')
        ok = False
    except SystemExit as e:
        print('refusal     : %s' % str(e).split('\n')[0])

    shot(good, '/tmp/guard-good.png')
    n_ok = marker_pixels('/tmp/guard-good.png')
    print('real page   : %d magenta px in the top strip' % n_ok)
    if n_ok > 200:
        print('PROOF FAILED: the marker fired on the real page - a declaration does not match the DOM')
        ok = False
    try:
        sweep.assert_no_marker('/tmp/guard-good.png', 'selftest-good')
        print('acceptance  : real page accepted for measurement')
    except SystemExit as e:
        print('PROOF FAILED: real page refused - %s' % str(e).split('\n')[0])
        ok = False

    print('GUARD PROVEN' if ok else 'GUARD NOT PROVEN')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
