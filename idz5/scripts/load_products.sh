#!/bin/sh
cd "$(dirname "$0")/.."
docker compose up -d
python scripts/load_products.py
