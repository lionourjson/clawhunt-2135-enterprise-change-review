#!/usr/bin/env bash
# #2135 全链路验收（真实 PostgreSQL 16）：
# 重建库 → 迁移往返 → alembic check 零漂移 → 幂等种子 → pytest → 真实 uvicorn 冒烟 14 步。
# 用法（包内 venv 解释器，缺省回落 PATH 里的 python）：
#   bash scripts/verify_all.sh
set -euo pipefail
cd "$(dirname "$0")/.."

PY="${PY:-.venv/Scripts/python.exe}"
if [ ! -x "$PY" ]; then PY=python; fi
echo "PY=$PY  $("$PY" --version 2>&1)"

echo "== [1/8] reset dbs (drop+create ecr_2135 / ecr_2135_test)"
"$PY" -m scripts.reset_dbs

echo "== [2/8] alembic upgrade head"
"$PY" -m alembic upgrade head

echo "== [3/8] alembic downgrade base"
"$PY" -m alembic downgrade base

echo "== [4/8] alembic upgrade head (round-trip up)"
"$PY" -m alembic upgrade head

echo "== [5/8] alembic check (models vs migrations, zero drift)"
"$PY" -m alembic check

echo "== [6/8] seed twice (idempotent)"
"$PY" -m scripts.seed_demo
"$PY" -m scripts.seed_demo

echo "== [7/8] pytest (real PostgreSQL 16)"
"$PY" -m pytest -q

echo "== [8/8] live uvicorn + smoke 14 steps"
SMOKE_PORT="${APP_SMOKE_PORT:-8326}"
"$PY" -m uvicorn app.main:app --host 127.0.0.1 --port "$SMOKE_PORT" \
  >"${TMPDIR:-/tmp}/uvicorn_2135.log" 2>&1 &
UVID=$!
trap 'kill "$UVID" 2>/dev/null || true' EXIT
for _ in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:$SMOKE_PORT/healthz" >/dev/null 2>&1; then break; fi
  sleep 0.5
done
APP_SMOKE_BASE_URL="http://127.0.0.1:$SMOKE_PORT" "$PY" -m scripts.smoke_2135
kill "$UVID" 2>/dev/null || true
trap - EXIT
echo "VERIFY_ALL_DONE"
