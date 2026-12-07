#!/bin/bash
# Starts the full benchmark (sandbox/fullbench.py) in its own systemd user unit, as Studio's service runs, so it sees what
# the service sees (AppArmor, the environment). Progress in OUT/runner.log; stop it with
# `systemctl --user stop fullbench-<stamp>`.
#
#   sandbox/fullbench.sh OUT UNTIL [fullbench.py options]
set -e
cd "$(dirname "$0")/.."
OUT=$(realpath -m "$1"); UNTIL=$2; shift 2
mkdir -p "$OUT"
UNIT=fullbench-$(date +%m%d-%H%M)
systemd-run --user --unit "$UNIT" --collect -p WorkingDirectory="$PWD" \
  -p StandardOutput=append:"$OUT/runner.log" -p StandardError=append:"$OUT/runner.log" \
  /usr/bin/python3 "$PWD/sandbox/fullbench.py" "$OUT" --until "$UNTIL" "$@"
echo "started $UNIT; log in $OUT/runner.log"
