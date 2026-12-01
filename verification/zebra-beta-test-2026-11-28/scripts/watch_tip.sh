#!/bin/bash
# watch_tip.sh <name> <rpc_port> — append samples to the sync CSV until
# the height plateaus (6 unchanged samples = 3 min) or 90 min pass.
set -u
NAME="$1"; PORT="$2"
BASE="$HOME/zpop-run/zebra-beta-test-2026-11-28"
CSV="$BASE/logs/$NAME-sync-progress.csv"
STATE="$BASE/$NAME/state"
LAST=-1; PLATEAU=0; START=$(date +%s)
while true; do
  sleep 30
  NOW=$(date +%s)
  HEIGHT=$(curl -s --noproxy '*' -X POST -H 'Content-Type: application/json' \
    --data '{"jsonrpc":"2.0","id":"sync","method":"getblockchaininfo","params":[]}' \
    "http://127.0.0.1:$PORT/" 2>/dev/null | jq -r '.result.blocks // empty' 2>/dev/null)
  FREE_GB=$(df -BG --output=avail "$HOME" | tail -1 | tr -dc '0-9')
  STATE_GB=$(du -sBG "$STATE" 2>/dev/null | cut -f1 | tr -dc '0-9')
  echo "$NOW,${HEIGHT:-},${FREE_GB:-},${STATE_GB:-}" >> "$CSV"
  if [ -n "${HEIGHT:-}" ] && [ "$HEIGHT" = "$LAST" ]; then
    PLATEAU=$(( PLATEAU + 1 ))
  else
    PLATEAU=0; LAST="${HEIGHT:--1}"
  fi
  if [ "$PLATEAU" -ge 6 ]; then echo "plateau" > "$BASE/logs/$NAME-tip.reason"; break; fi
  if [ $(( NOW - START )) -gt 5400 ]; then echo "watch_cap" > "$BASE/logs/$NAME-tip.reason"; break; fi
done
date +%s > "$BASE/logs/$NAME-tip.epoch"
echo "tip watch done for $NAME: $(cat "$BASE/logs/$NAME-tip.reason")"
