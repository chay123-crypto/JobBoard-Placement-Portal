#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_DIR"

export SECRET_KEY="${SECRET_KEY:-bench-only-secret-key}"
export ADMIN_PASSWORD="${ADMIN_PASSWORD:-bench-admin-password}"
export BENCH_DB_PATH="${BENCH_DB_PATH:-$HOME/jb-bench/bench.db}"
export FASTEMBED_CACHE_PATH="${FASTEMBED_CACHE_PATH:-$HOME/jb-bench/fastembed_cache}"
VENV="${VENV:-$HOME/.venvs/jb-bench/bin}"
OUT_DIR="${OUT_DIR:-$HOME/jb-bench}"

mkdir -p "$OUT_DIR" "$FASTEMBED_CACHE_PATH"

echo "Ensuring FastEmbed model is cached locally..."
"$VENV/python" -c 'from backend.matching import get_model; get_model()'

echo "Starting Gunicorn (4 workers, timeout=120s)..."
"$VENV/gunicorn" -w 4 -b 127.0.0.1:5000 --timeout 120 bench.wsgi:app > "$OUT_DIR/gunicorn.log" 2>&1 &
GPID=$!
trap 'kill "$GPID" 2>/dev/null || true' EXIT

for _ in $(seq 1 30); do
  if "$VENV/python" -c 'import requests; r=requests.get("http://127.0.0.1:5000/", timeout=2); assert r.status_code==200' 2>/dev/null; then
    break
  fi
  sleep 1
done

echo "=== WARMUP ==="
"$VENV/python" - <<'PY'
import requests
for idx in range(1, 13):
    s = requests.Session()
    r1 = s.post("http://127.0.0.1:5000/auth/login", json={"email": f"student_{idx:05d}@bench.local", "password": "BenchPassword123!"}, timeout=30)
    assert r1.status_code == 200, f"Login failed: {r1.status_code} {r1.text}"
    r2 = s.get("http://127.0.0.1:5000/student/drives/eligible", timeout=60)
    assert r2.status_code == 200, f"Eligible failed: {r2.status_code} {r2.text}"
print("Warmup complete: 12 requests OK")
PY

for USERS in 10 50 100; do
  RATE=$USERS
  if [ "$USERS" -gt 50 ]; then RATE=50; fi
  echo "=== LOCUST ${USERS} USERS (60s) ==="
  "$VENV/locust" -f bench/locustfile.py --headless --host http://127.0.0.1:5000 -u "$USERS" -r "$RATE" -t 60s --csv "$OUT_DIR/locust_${USERS}u" --only-summary
  echo "--- CSV STATS (${USERS}u) ---"
  cat "$OUT_DIR/locust_${USERS}u_stats.csv"
done
