#!/bin/bash
# run_supervised.sh <name> <rpc_port>
# Fresh/resumed testnet sync that heals itself: if zebrad exits
# (including an external SIGTERM), it is relaunched after 10s and
# resumes from its on-disk state. Sampling is continuous across
# restarts. Ends on: plateau at tip (6 unchanged samples), free
# disk < 3 GB, or an 8-hour overall cap. Every exit is logged.
set -u
NAME="$1"; PORT="$2"
BASE="$HOME/zpop-run/zebra-beta-test-2026-11-28"
BIN="$BASE/$NAME/bin/zebrad"
CFG="$BASE/$NAME/zebrad.toml"
LOG="$BASE/logs/$NAME-testnet.log"
CSV="$BASE/logs/$NAME-sync-progress.csv"
STATE="$BASE/$NAME/state"
EVENTS="$BASE/logs/$NAME-supervisor.log"
mkdir -p "$BASE/logs"
[ -f "$CSV" ] || echo "epoch,height,free_gb,state_gb" > "$CSV"
START=$(date +%s)
echo "$START" > "$BASE/logs/$NAME-sync-start.epoch"
echo "$(date -Is) supervisor start" >> "$EVENTS"
LAST=-1; PLATEAU=0
while true; do
  "$BIN" -c "$CFG" start >> "$LOG" 2>&1 &
  PID=$!
  echo "$(date -Is) zebrad launched pid $PID" >> "$EVENTS"
  while kill -0 "$PID" 2>/dev/null; do
    sleep 30
    NOW=$(date +%s)
    HEIGHT=$(curl -s --noproxy '*' -X POST -H 'Content-Type: application/json' \
      --data '{"jsonrpc":"2.0","id":"sync","method":"getblockchaininfo","params":[]}' \
      "http://127.0.0.1:$PORT/" 2>/dev/null | jq -r '.result.blocks // empty' 2>/dev/null)
    FREE_GB=$(df -BG --output=avail "$HOME" | tail -1 | tr -dc '0-9')
    STATE_GB=$(du -sBG "$STATE" 2>/dev/null | cut -f1 | tr -dc '0-9')
    echo "$NOW,${HEIGHT:-},${FREE_GB:-},${STATE_GB:-}" >> "$CSV"
    if [ -n "${FREE_GB:-}" ] && [ "$FREE_GB" -lt 3 ]; then
      echo "disk_stop" > "$BASE/logs/$NAME-sync-end.reason"
      kill "$PID" 2>/dev/null
      echo "$(date -Is) disk guard stop" >> "$EVENTS"
      break 2
    fi
    if [ -n "${HEIGHT:-}" ] && [ "$HEIGHT" = "$LAST" ]; then
      PLATEAU=$(( PLATEAU + 1 ))
    else
      PLATEAU=0; LAST="${HEIGHT:--1}"
    fi
    if [ "$PLATEAU" -ge 6 ]; then
      echo "plateau" > "$BASE/logs/$NAME-sync-end.reason"
      kill "$PID" 2>/dev/null
      echo "$(date -Is) plateau stop at height $LAST" >> "$EVENTS"
      break 2
    fi
    if [ $(( NOW - START )) -gt 28800 ]; then
      echo "time_cap_8h" > "$BASE/logs/$NAME-sync-end.reason"
      kill "$PID" 2>/dev/null
      echo "$(date -Is) 8h cap stop" >> "$EVENTS"
      break 2
    fi
  done
  wait "$PID" 2>/dev/null
  echo "$(date -Is) zebrad exited; relaunching in 10s" >> "$EVENTS"
  sleep 10
done
date +%s > "$BASE/logs/$NAME-sync-end.epoch"
echo "$(date -Is) supervisor done: $(cat "$BASE/logs/$NAME-sync-end.reason" 2>/dev/null)" >> "$EVENTS"
