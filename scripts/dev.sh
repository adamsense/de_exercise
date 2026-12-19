#!/usr/bin/env bash
# Run the API and the UI together (make dev). Ctrl-C stops both and frees their ports,
# even if the API is stuck in a request: anything of this project's still listening after 3 s is killed.
set -u
cd "$(dirname "$0")/.."
ROOT=$(pwd)
API_PORT=${API_PORT:-8000}
UI_PORT=${UI_PORT:-5173}

listeners() { lsof -t -nP -iTCP:"$1" -sTCP:LISTEN 2>/dev/null; }

for port in "$API_PORT" "$UI_PORT"; do
  if [ -n "$(listeners "$port")" ]; then
    echo "Port $port is already in use:"
    lsof -nP -iTCP:"$port" -sTCP:LISTEN | tail -n +2
    echo "Stop it (Ctrl-C in its terminal, or kill <PID>) and run make dev again."
    exit 1
  fi
done

cleanup() {
  trap - INT TERM EXIT
  echo; echo "Stopping the API and the UI..."
  pkill -TERM -P $$ 2>/dev/null
  local end=$((SECONDS + 3))
  while [ "$SECONDS" -lt "$end" ]; do
    [ -z "$(listeners "$API_PORT")$(listeners "$UI_PORT")" ] && return
    sleep 0.2
  done
  for port in "$API_PORT" "$UI_PORT"; do
    for pid in $(listeners "$port"); do  # only this project's processes, never another app's
      ps -o command= -p "$pid" | grep -q "$ROOT" && kill -9 "$pid" 2>/dev/null
    done
  done
}
trap cleanup INT TERM EXIT

uv run uvicorn backend.api.main:app --reload --port "$API_PORT" &
npm --prefix frontend run dev -- --port "$UI_PORT" --strictPort &
wait
