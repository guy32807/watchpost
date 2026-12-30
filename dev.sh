#!/bin/bash
# For development: the data stores run in Docker, and our own code runs from this folder. Ctrl+C stops our code.
# It starts every part that exists, so it also works while you're still building Watchpost.
set -e
cd "$(dirname "$0")"

for port in 8700 8701 3701; do
  if lsof -nP -iTCP:$port -sTCP:LISTEN >/dev/null; then
    echo "Port $port is in use. If the containers are running, stop them first: docker compose down"
    exit 1
  fi
done

docker compose up -d --wait kafka postgres mongo
export WATCHPOST_PRACTICE_KEY=practice-only-source-key
(cd services && uv sync -q && .venv/bin/python -m watchpost.setup)

pids=""
trap 'kill $pids 2>/dev/null; wait' EXIT
trap 'exit 0' INT TERM

serve() { # NAME PORT
  [ -f "services/watchpost/$1.py" ] || return 0
  (cd services && exec .venv/bin/uvicorn "watchpost.$1:app" --port "$2" --no-access-log --reload --reload-dir watchpost) &
  pids="$pids $!"
}
work() { # NAME HEALTH_PORT
  [ -f "services/watchpost/$1.py" ] || return 0
  (cd services && WATCHPOST_HEALTH_PORT=$2 exec .venv/bin/python -m "watchpost.$1") &
  pids="$pids $!"
}

serve ingest 8701
serve console 8700
work detector 9001
work relay 9002
work triage 9003
work practice 9004
if [ -f web/index.html ]; then
  [ -d web/node_modules ] || (cd web && npm install --no-audit --no-fund)
  (cd web && exec node_modules/.bin/vite) &
  pids="$pids $!"
  echo "Open http://localhost:3701 in a few seconds."
fi
echo "Running. Press Ctrl+C to stop. The workers don't reload: after changing one, start this again."
wait
