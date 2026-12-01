#!/bin/bash
# run_sync.sh <beta|stable> — timed fresh testnet sync with disk guard.
# Samples height/free disk/state size every 30s into a CSV.
# Stops the node if free disk falls under 3.0 GB, or when the height
# plateaus (unchanged across 6 samples = 3 min), or after 4 hours.
set -u
NAME="$1"
BASE="$HOME/zpop-run/zebra-beta-test-2026-11-28"
BIN="$BASE/$NAME/bin/zebrad"
CFG="$BASE/$NAME/zebrad.toml"
LOG="$BASE/logs/$NAME-testnet.log"
CSV="$BASE/logs/$NAME-sync-progress.csv"
STATE="$BASE/$NAME/state"
mkdir -p "$BASE/logs"
echo "epoch,height,free_gb,state_gb" > "$CSV"
START=$(date +%s)
echo "$START" > "$BASE/logs/$NAME-sync-start.epoch"
nohup "$BIN" -c "$CFG" start >> "$LOG" 2>&1 &
PID=$!
echo "$PID" > "$BASE/logs/$NAME-zebrad.pid"
echo "launched $NAME pid $PID at $START"
LAST_HEIGHT=-1
PLATEAU=0
while kill -0 "$PID" 2>/dev/null; do
  sleep 30
  NOW=$(date +%s)
  ELAPSED=$(( NOW - START ))
  HEIGHT=$(curl -s --noproxy '*' -X POST -H 'Content-Type: application/json' \
    --data '{"jsonrpc":"2.0","id":"sync","method":"getblockchaininfo","params":[]}' \
    "http://127.0.0.1:$( [ "$NAME" = beta ] && echo 18232 || echo 18233 )/" 2>/dev/null \
    | jq -r '.result.blocks // empty' 2>/dev/null)
  FREE_GB=$(df -BG --output=avail "$HOME" | tail -1 | tr -dc '0-9')
  STATE_GB=$(du -sBG "$STATE" 2>/dev/null | cut -f1 | tr -dc '0-9')
  echo "$NOW,${HEIGHT:-},${FREE_GB:-},${STATE_GB:-}" >> "$CSV"
  if [ -n "${FREE_GB:-}" ] && [ "$FREE_GB" -lt 3 ]; then
    echo "DISK_GUARD_STOP free=${FREE_GB}GB at epoch $NOW" >> "$LOG"
    kill "$PID" 2>/dev/null
    echo "disk_stop" > "$BASE/logs/$NAME-sync-end.reason"
    break
  fi
  if [ -n "${HEIGHT:-}" ] && [ "$HEIGHT" = "$LAST_HEIGHT" ]; then
    PLATEAU=$(( PLATEAU + 1 ))
  else
    PLATEAU=0
    LAST_HEIGHT="${HEIGHT:--1}"
  fi
  if [ "$PLATEAU" -ge 6 ]; then
    echo "plateau" > "$BASE/logs/$NAME-sync-end.reason"
    break
  fi
  if [ "$ELAPSED" -gt 14400 ]; then
    echo "time_cap" > "$BASE/logs/$NAME-sync-end.reason"
    break
  fi
done
date +%s > "$BASE/logs/$NAME-sync-end.epoch"
echo "harness done for $NAME"
