#!/bin/bash
# The gate: every check in tests/ that can run unattended, one summary at the end.
#
# A check is gated here only if it runs with no scenario chosen by hand. The instruments that need a
# chapter, an hour, a DPR, a window or a set of timestamps are NOT gated: their arguments are the
# measurement, and picking one silently would turn a scenario into a regression test. They are listed
# at the bottom of this file so the split stays visible.
#
# Conventions, learned the hard way:
#   - chrome needs --enable-unsafe-swiftshader here or there is no WebGL at all and the page falls
#     back to body.no-webgl, which makes every pixel reading a reading of the gradient;
#   - CDP emulation must use mobile:false, because mobile:true lays out at 1.23x the visual width;
#   - the viewport is 143 px shorter than --window-size in this build.
#
# TWO TIERS, and the names mean what they say:
#   smoke  - 24 s warm / 36 s cold, unconditional, run it before anything else.
#            WHAT IT PROVES: build and layout sanity - the page lays out, the shader agrees with the DOM,
#            and the harness is measuring the shape it asked for.
#            WHAT IT DOES NOT PROVE: behaviour. The bug that started this tier work - a pause check that
#            passed on a dirty pair - would sail through smoke green. SMOKE-GREEN IS NOT SHIPPABLE, and
#            nothing in the pipeline may treat it as the gate before a deploy.
#   full   - about 400 s, before a deploy. Everything that can run unattended.
#   bash tests/run.sh smoke   |   bash tests/run.sh full   (default)
set -u
TIER=${1:-full}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
PORT=${PORT:-8899}
cd "$ROOT" || exit 1
python3 -m http.server "$PORT" >/dev/null 2>&1 & SRV=$!
trap 'kill $SRV 2>/dev/null' EXIT
sleep 0.7
OUT=${OUT:-/tmp/gate}
mkdir -p "$OUT"
fail=0
n=0
declare -a SUMMARY

run() {                       # run <name> <command...>
  local name=$1; shift
  n=$((n+1))
  local t0=$(date +%s)
  if timeout 150 "$@" >"$OUT/$name.log" 2>&1; then
    SUMMARY+=("PASS  $name  $(( $(date +%s) - t0 ))s")
  else
    local rc=$?
    SUMMARY+=("FAIL  $name  rc=$rc  $(( $(date +%s) - t0 ))s  $OUT/$name.log")
    fail=1
  fi
  echo "${SUMMARY[-1]}"
}

# 1. the page regression, both breakpoints (unchanged from the first version of this file)
wl_check() {
  local bad=0
  for wh in "390 987" "1440 1043"; do
    set -- $wh
    local title
    prof=/tmp/wltest-$$
    title=$(google-chrome --headless=new --no-sandbox --disable-dev-shm-usage \
      --user-data-dir=$prof --hide-scrollbars --enable-unsafe-swiftshader \
      --force-device-scale-factor=1 --window-size=$1,$2 --virtual-time-budget=3000 --dump-dom \
      "http://localhost:$PORT/tests/wl.html" 2>/dev/null | grep -o '<title>[^<]*</title>' | head -1)
    rm -rf "$prof"        # the gate's own check leaked a profile per breakpoint until now
    echo "$1 x $2: $title"
    case "$title" in *"WL PASS"*) ;; *) bad=1;; esac
  done
  return $bad
}
# a shell function cannot be handed to timeout, so it is timed by hand
n=$((n+1)); t0=$(date +%s)
if wl_check >"$OUT/wl-at-two-breakpoints.log" 2>&1; then
  SUMMARY+=("PASS  wl-at-two-breakpoints  $(( $(date +%s) - t0 ))s")
else
  SUMMARY+=("FAIL  wl-at-two-breakpoints  rc=$?  $(( $(date +%s) - t0 ))s  $OUT/wl-at-two-breakpoints.log"); fail=1
fi
echo "${SUMMARY[-1]}"

# 2. the in-image guard, against a page where a declaration deliberately matches nothing
if [ "$TIER" != smoke ]; then run guard-selftest python3 tests/guard_selftest.py; fi

# 3. the sea has WebGL and the PAUSE control freezes it (precondition, positive control, paused pair)
if [ "$TIER" != smoke ]; then run pause-freezes python3 tests/sea8.py "$OUT/sea8" 412 915 2.626; fi
# the stronger pause test: three states, and every pair is discarded and retaken if the canvas
# resized inside it, so a paused frame cannot be credited with a resize it did not cause
# NOT WIRED - sea9 now REFUSES on this box (exit 8): the running pair never holds a stable canvas in
# three tries (245x544 -> 196x435) because the adaptive render scale is still falling, and a pair that
# spans a resize measures the resize. It used to be used anyway, which is how this check was passing.
# Fix: wait for __renderScale to settle before the first pair, or take the positive control from the
# resumed state only. Until then the gate stays six checks.
# now honest: it waits for __renderScale to hold still (15 s window, 95 s deadline) and refuses a pair
# that spans a resize. 88 s on this box, the long pole of the gate.
if [ "$TIER" != smoke ]; then run pause-freezes-pairs env MOTION_GAP=3 python3 tests/sea9.py "$OUT/sea9" 412 915 2.626; fi
# the forecast line may only appear when a response arrived and parsed: these two states must show
# none, and PLANT=1 proves the assertion can fail
if [ "$TIER" != smoke ]; then run forecast-absent-blocked python3 tests/sea3.py blocked "$OUT/sea3-blocked" 412 915 2.626; fi
if [ "$TIER" != smoke ]; then run forecast-absent-offline python3 tests/sea3.py offline "$OUT/sea3-offline" 412 915 2.626; fi
# the three adopted scenarios, each with a plant that must make it refuse:
#   covmask  --plant   dims the stage   -> CONTRAST REFUSED (p1 2.43 against a 3.0 floor)
#   dense    --plant   dims the stage   -> MASK EMPTY - refusing (the mask is the text/field difference)
#   viewport 390 987 3 is itself the plant: headless clamps to 500 px and the assert fails
if [ "$TIER" != smoke ]; then run contrast-night python3 tests/covmask.py night 21 3 412x915 12; fi
if [ "$TIER" != smoke ]; then run contrast-dense python3 tests/dense.py opening 18 3 412x915 12,18,24; fi
# 412 is UNREACHABLE through --window-size: this chrome clamps the window to 500 px wide, which is the
# defect viewport.py was written to expose. The phone shape is 500 px here; a true 412 needs CDP
# emulation, which is what the tests/sea*.py harnesses use.
run viewport-phone-clamped python3 tests/viewport.py 500 915 2
run viewport-desktop python3 tests/viewport.py 1440 900 1

echo
echo "---- gate summary ($TIER) ----"
printf '%s\n' "${SUMMARY[@]}"
echo "$n checks, $fail failed"
echo
cat <<'NOTE'
NOT WIRED, and why - each of these needs a scenario chosen before it can gate anything:
  covmask.py    chapter, hour, DPR, window, t          (and optional --below-cut/--band)
  dense.py      chapter, hour, DPR, window, timestamps
  meas6.py      two images plus a region and a floor
  viewport.py   width, height, DPR
  wdebug.py     a shader in and out - a build step, not a check
  guard.js      runs inside the page being measured, driven by sweep.py
  sweep.py      the library those use; no entry point of its own
  sea3.py       needs a state and an output prefix, and state=success needs the live endpoint
NOTE
exit $fail
