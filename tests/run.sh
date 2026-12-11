#!/bin/bash
# Runs the --wl regression test at both breakpoints.
# NOTE: this chrome build's viewport is 143px shorter than --window-size, so the
# runner adds 143 to the requested height. Verify with tests/wl.html's own report.
set -u
ROOT=$(cd "$(dirname "$0")/.." && pwd)
PORT=${PORT:-8899}
cd "$ROOT" || exit 1
python3 -m http.server "$PORT" >/dev/null 2>&1 & SRV=$!
sleep 0.7
fail=0
for wh in "390 987" "1440 1043"; do
  set -- $wh
  W=$1; H=$2
  title=$(google-chrome --headless=new --no-sandbox --disable-dev-shm-usage \
    --user-data-dir=/tmp/wltest-$RANDOM --hide-scrollbars --force-device-scale-factor=1 \
    --window-size=$W,$H --virtual-time-budget=3000 --dump-dom \
    "http://localhost:$PORT/tests/wl.html" 2>/dev/null | grep -o '<title>[^<]*</title>' | head -1)
  echo "$W x $H: $title"
  case "$title" in *"WL PASS"*) ;; *) fail=1;; esac
done
kill $SRV 2>/dev/null
exit $fail
