#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 generate_data.py ../sql/00_orders_raw_data.sql
