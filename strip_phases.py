"""Strip the PHASES instrumentation out of sea9.py (it broke the diagnostic print)."""
s = open('tests/sea9.py').read()
for frag in ("PH = {}\n_t0 = time.time()\n", "\nPH['load'] = round(time.time() - _t0, 1)",
             "_t1 = time.time()\n", "\nPH['running_pair'] = round(time.time() - _t1, 1)",
             "_t2 = time.time()\n", "\nPH['paused_pair'] = round(time.time() - _t2, 1)",
             "_t3 = time.time()\n", "\nPH['resumed_pair'] = round(time.time() - _t3, 1)",
             "\nPH['total_before_exit'] = round(time.time() - _t0, 1)",
             "\nprint('PHASES ' + json.dumps(PH))"):
    s = s.replace(frag, "")
open('tests/sea9.py', 'w').write(s)
print('PHASES gone:', 'PHASES' not in s, '| PH[ refs:', s.count('PH['))
