#!/usr/bin/env python3
import random
import subprocess
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from decimal import Decimal
from io import StringIO
from pathlib import Path

random.seed(42)

ROOT = Path(__file__).resolve().parent.parent
TARGET = 1_000_000
BATCH = 100_000
CH_URL = "http://127.0.0.1:8123/"
CH_AUTH = {"user": "default", "password": "clickhouse"}

PRODUCTS = [
    (1, "Ноутбук", "Компьютеры", Decimal("85000")),
    (2, "Мышь", "Периферия", Decimal("1500")),
    (3, "Коврик", "Аксессуары", Decimal("500")),
    (4, "Клавиатура", "Периферия", Decimal("3200")),
    (5, "Монитор", "Компьютеры", Decimal("24000")),
    (6, "Наушники", "Аудио", Decimal("5600")),
    (7, "SSD 1TB", "Накопители", Decimal("7800")),
    (8, "Webcam", "Периферия", Decimal("4100")),
    (9, "Колонки", "Аудио", Decimal("6200")),
    (10, "USB-хаб", "Периферия", Decimal("890")),
]

REGIONS = ["Москва", "СПб", "Казань", "Новосибирск", "Екатеринбург"]
STATUSES = ["pending", "paid", "shipped", "delivered", "cancelled"]
FIRST = ["Иван", "Петр", "Анна", "Мария", "Сергей"]
LAST = ["Иванов", "Петров", "Сидоров", "Козлова", "Смирнов"]


def ch(sql: str, body: str | None = None) -> str:
    params = {"query": sql, **CH_AUTH}
    url = CH_URL + "?" + urllib.parse.urlencode(params)
    data = body.encode("utf-8") if body is not None else b""
    req = urllib.request.Request(url, data=data, method="POST")
    with urllib.request.urlopen(req, timeout=600) as resp:
        return resp.read().decode("utf-8")


def make_row(i: int) -> str:
    pid, pname, cat, price = random.choice(PRODUCTS)
    qty = random.randint(1, 3)
    line = price * qty
    od = date(2024, 1, 1) + timedelta(days=random.randint(0, 400))
    odt = datetime.combine(od, datetime.min.time()) + timedelta(hours=random.randint(8, 22))
    cid = random.randint(1, 50_000)
    name = f"{random.choice(LAST)} {random.choice(FIRST)}"
    email = f"user{cid}@example.com"
    region = random.choice(REGIONS)
    status = random.choice(STATUSES)
    oid = i // 2 + 1
    return (
        f"{od}\t{odt}\t{oid}\t{cid}\t{name}\t{email}\t{region}\t"
        f"{pid}\t{pname}\t{cat}\t{qty}\t{price}\t{line}\t{status}"
    )


def main() -> None:
    for f in ["01_create_db.sql", "02_orders_flat.sql", "03_orders_ttl.sql", "04_monthly_sales.sql"]:
        subprocess.run(
            [
                "docker", "exec", "-i", "idz2-clickhouse-1",
                "clickhouse-client", "--multiquery",
            ],
            input=(ROOT / "sql" / f).read_text(encoding="utf-8"),
            text=True,
            encoding="utf-8",
            check=True,
        )

    ch("TRUNCATE TABLE IF EXISTS shop.orders_flat")
    ch("TRUNCATE TABLE IF EXISTS shop.orders_ttl")

    buf = StringIO()
    for i in range(TARGET):
        buf.write(make_row(i) + "\n")
        if (i + 1) % BATCH == 0:
            ch("INSERT INTO shop.orders_flat FORMAT TabSeparated", buf.getvalue())
            buf = StringIO()
            print(f"inserted {i + 1}")
    if buf.tell():
        ch("INSERT INTO shop.orders_flat FORMAT TabSeparated", buf.getvalue())

    cnt = ch("SELECT count() FROM shop.orders_flat").strip()
    print(f"orders_flat rows: {cnt}")

    ch("INSERT INTO shop.orders_ttl SELECT * FROM shop.orders_flat")
    ch("TRUNCATE TABLE IF EXISTS shop.monthly_sales")
    ch(
        "INSERT INTO shop.monthly_sales "
        "SELECT toStartOfMonth(order_date), category, region, "
        "sum(quantity), sum(line_total) "
        "FROM shop.orders_flat GROUP BY 1, 2, 3"
    )


if __name__ == "__main__":
    main()
