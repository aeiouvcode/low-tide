"""Patch cdp.py and the sea harnesses: own session, SIGTERM-then-wait, killpg as the fallback."""
import glob, re

s = open('tests/cdp.py').read()
s = s.replace(
    "             '--remote-debugging-port=%d' % self.port, 'about:blank'],\n"
    "            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)",
    "             '--remote-debugging-port=%d' % self.port, 'about:blank'],\n"
    "            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)")
s = s.replace(
    "        try:\n"
    "            self.proc.kill()\n"
    "            self.proc.wait(timeout=5)\n"
    "        except Exception:\n"
    "            pass",
    "        # SIGTERM first and wait: chrome must reap its own children. A SIGKILLed chrome leaves every\n"
    "        # renderer, zygote and crashpad orphaned, and this container's PID 1 does not reap them - 723\n"
    "        # zombies accumulated in one session and new browsers then failed to start a GPU process.\n"
    "        # killpg is only the fallback, and it is safe because the browser owns its own session.\n"
    "        try:\n"
    "            self.proc.terminate()\n"
    "            self.proc.wait(timeout=10)\n"
    "        except Exception:\n"
    "            try:\n"
    "                os.killpg(os.getpgid(self.proc.pid), signal.SIGKILL)\n"
    "            except Exception:\n"
    "                pass\n"
    "            try:\n"
    "                self.proc.wait(timeout=5)\n"
    "            except Exception:\n"
    "                pass")
open('tests/cdp.py', 'w').write(s)
print('cdp patched:', 'start_new_session=True' in s, 'killpg' in s)

OLD_KILL = "            if hasattr(o, 'kill'):\n                o.kill()"
NEW_KILL = ("            if name == 'ch' and hasattr(o, 'terminate'):\n"
            "                # SIGTERM and wait: a SIGKILLed chrome orphans its renderers, and this\n"
            "                # container's PID 1 does not reap them, so they pile up as zombies until\n"
            "                # forks start failing.\n"
            "                o.terminate()\n"
            "                try:\n"
            "                    o.wait(timeout=10)\n"
            "                except Exception:\n"
            "                    import signal as _sig\n"
            "                    os.killpg(os.getpgid(o.pid), _sig.SIGKILL)\n"
            "            elif hasattr(o, 'kill'):\n"
            "                o.kill()")
pat = re.compile(r"subprocess\.Popen\((?:.|\n)*?stdout=subprocess\.DEVNULL, stderr=subprocess\.DEVNULL\)")
n = 0
for f in sorted(glob.glob('tests/sea*.py')):
    t = open(f).read()
    before = t
    t = pat.sub(lambda m: m.group(0)[:-1] + ", start_new_session=True)", t, count=1)
    t = t.replace(OLD_KILL, NEW_KILL)
    if t != before:
        open(f, 'w').write(t)
        n += 1
print('harnesses patched:', n)
