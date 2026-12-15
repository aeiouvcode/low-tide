#!/bin/sh
# THE LANE'S GATE. TWO CONDITIONS AND NOTHING ELSE, so it never becomes a tax on an ordinary commit.
#
#   1. THE CALIBRATION STRIP must read IDENTITY - the framebuffer holds the values the shader wrote, and the shader's own
#      output path carries no transfer function. Every number in this lane rests on that, and the case this exists for is
#      the commit where the instrument has been quietly changed and the numbers that follow would be recorded as results.
#   2. THE POSITIVE CONTROL must produce DISTINCT HASHES for every build in the canonical sweep - four identical builds
#      once produced a tidy table showing that a term does nothing, and the table read as a finding.
#
# Run it directly before committing, or let the pre-commit hook run it. Local only: no network, no credential.
#   sh tests/gate.sh          # both conditions, exit 0 only if both hold
#
# IN THIS ENVIRONMENT GIT IS INVOKED WITH core.hooksPath=/dev/null (GIT_CONFIG_PARAMETERS), SO AN INSTALLED HOOK DOES NOT
# RUN BY DEFAULT. Commit through the gate with:
#   git -c core.hooksPath=.git/hooks commit -m "..."
# A hook that never runs is not a gate; this line is here so the next reader does not have to rediscover that.

ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT" || exit 1

echo "gate: calibration strip ..."
if ! python3 tests/strip.py; then
  echo "gate: REFUSED - the calibration strip does not read IDENTITY."
  echo "gate: every bright-share number in this lane assumes an untagged framebuffer. See tests/output-encode.txt."
  exit 1
fi

echo "gate: positive control ..."
if ! python3 tests/poscontrol.py; then
  echo "gate: REFUSED - the canonical sweep does not produce distinct builds."
  echo "gate: a sweep of identical builds reports that a term does nothing, and that reads as a finding."
  exit 1
fi

echo "gate: both conditions hold."
exit 0
