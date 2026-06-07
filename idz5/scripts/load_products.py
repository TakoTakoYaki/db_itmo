#!/usr/bin/env python3
import json
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANTICORE_HTTP = "http://127.0.0.1:9308"
TOTAL = 100_000
BATCH = 500
SEED = 42

CATEGORIES = [
    "electronics",
    "gaming",
    "home",
    "sport",
    "audio",
    "computers",
    "phones",
]
BRANDS = [
    "Sony",
    "Samsung",
    "Apple",
    "Logitech",
    "JBL",
    "ASUS",
    "Xiaomi",
    "DemoBrand",
]
COLORS = ["black", "white", "red", "blue", "silver"]

PHRASES = [
    "wireless bluetooth headphones with noise cancelling",
    "portable speaker for outdoor parties",
    "gaming laptop with rtx graphics",
    "smart phone with oled screen",
    "noise cancelling over ear headset",
    "portable bluetooth speaker waterproof",
    "wireless earbuds long battery life",
    "gaming mouse rgb lightweight",
    "laptop ultrabook for work and travel",
    "phone case shockproof black edition",
    "bluetooth наушники беспроводные шумоподавление",
    "игровой ноутбук мощная видеокарта",
    "портативная колонка для дачи",
]

TITLES = [
    "Wireless BT Headphones Pro",
    "Noise Cancelling Studio Headset",
    "Portable Speaker Mini",
    "Gaming Laptop 15",
    "Smart Phone X",
    "Bluetooth Earbuds Lite",
    "Ultrabook Work Edition",
    "Gaming Mouse Pro",
    "Phone Shell Armor",
    "Wireless Headphones Sport",
]


def http_sql(query: str) -> str:
    body = f"mode=raw&query={urllib.parse.quote(query)}"
    req = urllib.request.Request(
        f"{MANTICORE_HTTP}/sql",
        data=body.encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read().decode("utf-8", errors="replace")


def bulk_insert(lines: list[str]) -> None:
    payload = "\n".join(lines).encode("utf-8")
    req = urllib.request.Request(
        f"{MANTICORE_HTTP}/bulk",
        data=payload,
        method="POST",
        headers={"Content-Type": "application/x-ndjson"},
    )
    with urllib.request.urlopen(req, timeout=300) as resp:
        text = resp.read().decode("utf-8", errors="replace")
        if '"errors":true' in text.replace(" ", ""):
            raise RuntimeError(f"bulk errors: {text[:500]}")


def wait_manticore() -> None:
    for _ in range(60):
        try:
            http_sql("SHOW TABLES")
            return
        except (urllib.error.URLError, TimeoutError):
            time.sleep(2)
    raise TimeoutError("manticore not ready on :9308")


def make_product(i: int) -> dict:
    rng = random.Random(SEED + i)
    phrase = rng.choice(PHRASES)
    title = rng.choice(TITLES) + f" #{i}"
    if i == 1:
        title = "Demo UPDATE target demo marker update"
        phrase = "demo marker update special product for idz5 mutations"
    desc = (
        f"{phrase}. "
        f"Brand quality item for {rng.choice(CATEGORIES)}. "
        f"Reviews mention wireless bluetooth headphones and gaming features."
    )
    if rng.random() < 0.15:
        desc += " Includes noise cancelling technology."
    if rng.random() < 0.12:
        desc += " Portable speaker compatible."
    color = rng.choice(COLORS)
    if i % 17 == 0:
        color = "black"
    tags = {"color": color, "warranty": rng.choice(["1y", "2y"])}
    ts = int(datetime(2024, 1, 1, tzinfo=timezone.utc).timestamp()) + i * 37
    return {
        "id": i,
        "title": title,
        "description": desc,
        "category": rng.choice(CATEGORIES),
        "brand": rng.choice(BRANDS),
        "price": round(rng.uniform(1500, 120000), 2),
        "rating": round(rng.uniform(2.5, 5.0), 2),
        "reviews_count": rng.randint(0, 5000),
        "in_stock": rng.choice([0, 1]),
        "tags": tags,
        "created_at": ts,
    }


def main() -> None:
    wait_manticore()

    try:
        raw = http_sql("SELECT COUNT(*) FROM products")
        if raw.strip().startswith("["):
            data = json.loads(raw)
            cnt = int(next(iter(data[0]["data"][0].values())))
        else:
            cnt = int(raw.strip().split("\n")[-1])
    except Exception:
        cnt = 0

    if cnt >= TOTAL:
        print(f"already loaded: {cnt}")
        return

    if cnt == 0:
        ddl = (ROOT / "sql" / "01_create_index.sql").read_text(encoding="utf-8")
        for stmt in ddl.split(";"):
            s = stmt.strip()
            if s and not s.startswith("--"):
                http_sql(s)

    start_id = cnt + 1 if cnt else 1
    print(f"loading from id {start_id} to {TOTAL}...")
    t0 = time.time()
    batch_lines: list[str] = []

    for i in range(start_id, TOTAL + 1):
        doc = make_product(i)
        payload = {
            "insert": {
                "index": "products",
                "id": i,
                "doc": {k: v for k, v in doc.items() if k != "id"},
            }
        }
        batch_lines.append(json.dumps(payload, ensure_ascii=False))
        if len(batch_lines) >= BATCH:
            bulk_insert(batch_lines)
            batch_lines = []
            if i % 10000 == 0:
                print(f"  {i}/{TOTAL}")

    if batch_lines:
        bulk_insert(batch_lines)

    final = http_sql("SELECT COUNT(*) FROM products").strip()
    print(f"done in {time.time() - t0:.1f}s, count:\n{final}")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(e, file=sys.stderr)
        sys.exit(1)
