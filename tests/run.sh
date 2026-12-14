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
set -u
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
    title=$(google-chrome --headless=new --no-sandbox --disable-dev-shm-usage \
      --user-data-dir=/tmp/wltest-$RANDOM --hide-scrollbars --enable-unsafe-swiftshader \
      --force-device-scale-factor=1 --window-size=$1,$2 --virtual-time-budget=3000 --dump-dom \
      "http://localhost:$PORT/tests/wl.html" 2>/dev/null | grep -o '<title>[^<]*</title>' | head -1)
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
run guard-selftest python3 tests/guard_selftest.py

# 3. the sea has WebGL and the PAUSE control freezes it (precondition, positive control, paused pair)
run pause-freezes python3 tests/sea8.py "$OUT/sea8" 412 915 2.626
# the stronger pause test: three states, and every pair is discarded and retaken if the canvas
# resized inside it, so a paused frame cannot be credited with a resize it did not cause
run pause-freezes-pairs env MOTION_GAP=3 python3 tests/sea9.py "$OUT/sea9" 412 915 2.626
# the forecast line may only appear when a response arrived and parsed: these two states must show
# none, and PLANT=1 proves the assertion can fail
run forecast-absent-blocked python3 tests/sea3.py blocked "$OUT/sea3-blocked" 412 915 2.626
run forecast-absent-offline python3 tests/sea3.py offline "$OUT/sea3-offline" 412 915 2.626

echo
echo "---- gate summary ----"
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
