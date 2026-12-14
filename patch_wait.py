"""Replace sea9's three-retry guess with a bounded wait on a measured condition.

Measured with tests/scale_probe.py: the adaptive scale converges monotonically - 0.85 for 11 s, then
0.744, 0.5952, 0.47616, and 0.380928 from about 33 s onward, stable for the rest of a 45 s window. It
does not oscillate, so a wait works and pinning is not needed.
"""
s = open('tests/sea9.py').read()

old = "PH = {}\ntime.sleep(10)"
if old in s:
    s = s.replace(old, "time.sleep(10)")
old2 = "time.sleep(10)"
assert s.count(old2) == 1, s.count(old2)

new = '''def wait_for_scale(interval=6, deadline=75, poll=1.0):
    """Wait until __renderScale has held still across `interval` seconds, or give up at `deadline`.

    Three retries was a guess about how long convergence takes; the probe measured it: the scale falls
    0.85 -> 0.744 -> 0.5952 -> 0.47616 -> 0.380928 and holds, settling about 33 s after load on this
    box. So wait on the condition with a deadline, and refuse if the deadline passes rather than
    measuring a moving canvas.
    """
    t0 = time.time()
    series = []
    while time.time() - t0 < deadline:
        time.sleep(poll)
        r = json.loads(send('Runtime.evaluate', {'expression':
            "JSON.stringify({s:(window.__renderScale===undefined?null:window.__renderScale)})",
            'returnByValue': True}, session=sess)['result']['value'])
        series.append(r['s'])
        if len(series) >= interval and len(set(series[-int(interval):])) == 1:
            return series
    return series


SCALE_SERIES = wait_for_scale()'''
s = s.replace(old2, new, 1)
s = s.replace("out = {'mode': 'webgl' if not NOGL else 'nogl', 'pre': probe()}",
              "out = {'mode': 'webgl' if not NOGL else 'nogl', 'pre': probe(), 'scale_series': SCALE_SERIES}")
open('tests/sea9.py', 'w').write(s)
print('wait_for_scale installed:', 'wait_for_scale' in s)
