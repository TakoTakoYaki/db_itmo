#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose exec -T clickhouse clickhouse-client --multiquery < sql/01_create_db.sql
docker compose exec -T clickhouse clickhouse-client --multiquery < sql/02_orders_flat.sql
docker compose exec -T clickhouse clickhouse-client --multiquery < sql/03_orders_ttl.sql
python3 scripts/generate_data.py
