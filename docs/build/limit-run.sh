#!/bin/bash
# usage: limit-run.sh <command...>
# Runs the command at the lowest CPU priority and only when one of SLOTS machine-wide slots is free, so the
# owner's Mac stays under about 60% CPU. All test runs (every author) go through this script.
SLOTS=${BW_SLOTS:-2}
# a `-k <pattern>` subset run is short: it skips the queue (still niced) so it never waits behind a 10 minute full run
for a in "$@"; do [ "$a" = "-k" ] && exec nice -n 19 "$@"; done
D="/private/tmp/claude-501/-Users-jacobstarcke-business-workspace/2d010d06-bff0-48e9-9720-4ca50f35380c/scratchpad/slots"
mkdir -p "$D"
while true; do
  for i in $(seq 1 "$SLOTS"); do
    if mkdir "$D/slot$i" 2>/dev/null; then
      echo $$ > "$D/slot$i/pid"
      trap 'rm -rf "$D/slot'"$i"'"' EXIT
      nice -n 19 "$@"
      exit $?
    else
      p=$(cat "$D/slot$i/pid" 2>/dev/null)
      if [ -n "$p" ] && ! kill -0 "$p" 2>/dev/null; then rm -rf "$D/slot$i"; fi
    fi
  done
  sleep 5
done
