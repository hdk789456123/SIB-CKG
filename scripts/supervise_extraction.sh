#!/usr/bin/env bash
# Keep the full-corpus extraction alive across kills (plan v2, R2).
#
# ``run_full_extraction.py`` already walks the corpus in resumable rounds, but it cannot
# survive being killed itself: the driver also died with its child around 14:04, leaving
# no round record. This wrapper restarts it after any exit and stops only once no paper is
# left. Each finished round is already on disk (manifest + predictions), and the response
# cache makes an interrupted round cheap to redo, so a restart loses at most one round.
#
# Launch (idle sleep would suspend the API calls):
#   nohup caffeinate -i scripts/supervise_extraction.sh > /dev/null 2>&1 &
#
# Tunables: PER_ROUND (papers per subprocess, default 40), CONCURRENCY (default 4),
# LOG (default /tmp/full_extraction.log).
set -u
cd "$(dirname "$0")/.." || exit 1

LOG=${LOG:-/tmp/full_extraction.log}
PER_ROUND=${PER_ROUND:-40}
CONCURRENCY=${CONCURRENCY:-4}
PYTHON=${PYTHON:-python3}
MAX_COST_CNY=${MAX_COST_CNY:-600}
LOCK=outputs/runs/.full_extraction_supervisor.lock
mkdir -p outputs/runs
if ! mkdir "$LOCK" 2>/dev/null; then
  lock_pid=$(cat "$LOCK/pid" 2>/dev/null || true)
  if [ -n "$lock_pid" ] && kill -0 "$lock_pid" 2>/dev/null; then
    echo "extraction supervisor already running (pid $lock_pid)" >&2
    exit 1
  fi
  rm -f "$LOCK/pid"
  rmdir "$LOCK" 2>/dev/null || exit 1
  mkdir "$LOCK" || exit 1
fi
echo "$$" > "$LOCK/pid"
trap 'rm -f "$LOCK/pid"; rmdir "$LOCK" 2>/dev/null || true' EXIT

remaining_papers() {
  "$PYTHON" scripts/run_full_extraction.py --status-json |
    "$PYTHON" -c 'import json,sys; print(json.load(sys.stdin)["remaining"])'
}

restarts=0
while true; do
  "$PYTHON" -u scripts/run_full_extraction.py --per-round "$PER_ROUND" --concurrency "$CONCURRENCY" --max-cost-cny "$MAX_COST_CNY" >>"$LOG" 2>&1
  rc=$?
  remaining=$(remaining_papers)
  echo "[supervisor] rc=$rc remaining=$remaining $(date '+%F %T')" >>"$LOG"
  [ "$remaining" = "0" ] && break
  # Budget, persistent failures and an explicit graceful stop require review, not restart.
  if [ "$rc" = "3" ] || [ "$rc" = "4" ] || [ "$rc" = "5" ]; then exit "$rc"; fi
  restarts=$((restarts + 1))
  if [ "$restarts" -ge 3 ]; then
    echo "[supervisor] stopped after three unsuccessful restarts" >>"$LOG"
    exit 2
  fi
  sleep 30
done
