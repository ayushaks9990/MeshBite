#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH="$PWD/backend:$PWD"
port="${PORT:-10000}"
[[ "$port" =~ ^[0-9]+$ ]] && ((port >= 1 && port <= 65535)) || { echo "Invalid PORT" >&2; exit 1; }
api_port=8000
if [[ "$port" == 8000 ]]; then api_port=8001; fi
test -s public/index.html || { echo "Missing React build. Build the render Docker stage." >&2; exit 1; }
sed -e "s/PORT_NUMBER/$port/" -e "s/API_PORT/$api_port/" nginx/render.conf >/tmp/dm.conf
nginx_args=(-e stderr -p "$PWD/" -c /tmp/dm.conf)
nginx "${nginx_args[@]}" -t
# Render checks /health through NGINX. Wait for real migrations and the API before passing.
for attempt in 1 2 3 4; do
  if alembic upgrade head && python seed/seed_database.py; then break; fi
  if ((attempt == 4)); then echo "Database setup failed" >&2; exit 1; fi
  sleep "$((attempt*2))"
done
pids=()
cleanup() {
  trap - EXIT TERM INT
  kill "${pids[@]}" 2>/dev/null || true
  wait || true
}
trap cleanup EXIT TERM INT
uvicorn app.main:app --host 127.0.0.1 --port "$api_port" --no-date-header & pids+=($!)
python -m workers.run & pids+=($!)
# The public socket opens only after Uvicorn and the database are ready.
python - "$api_port" <<'PYTHON'
import json
import sys
import time
from urllib.request import ProxyHandler, build_opener

local = build_opener(ProxyHandler({}))
for _ in range(100):
    try:
        with local.open(f"http://127.0.0.1:{sys.argv[1]}/health", timeout=2) as res:
            if json.load(res).get("ok"):
                break
    except (OSError, ValueError):
        pass
    time.sleep(.4)
else:
    sys.exit("FastAPI did not become ready. Inspect the API and database logs.")
PYTHON
nginx "${nginx_args[@]}" -g 'daemon off;' & pids+=($!)
wait -n
exit 1
