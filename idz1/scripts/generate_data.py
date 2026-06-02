#!/usr/bin/env python3
import random
import sys
from datetime import date, timedelta
from pathlib import Path

random.seed(42)

PRODUCTS = [
    ("Ноутбук", 85000),
    ("Мышь", 1500),
    ("Коврик", 500),
    ("Клавиатура", 3200),
    ("Монитор", 24000),
    ("Наушники", 5600),
    ("SSD 1TB", 7800),
    ("Webcam", 4100),
    ("Колонки", 6200),
    ("USB-хаб", 890),
]

FIRST = ["Иван", "Петр", "Анна", "Мария", "Сергей", "Ольга", "Дмитрий", "Елена"]
LAST = ["Иванов", "Петров", "Сидоров", "Козлова", "Смирнов", "Новикова", "Морозов"]
PATR = ["Иванович", "Петрович", "Сергеевич", "Андреевич", "Николаевич"]
STREETS = ["Ленина", "Пушкина", "Гагарина", "Мира", "Садовая"]
STATUSES = ["pending", "paid", "shipped", "delivered", "cancelled"]


def esc(s: str) -> str:
    return s.replace("'", "''")


def gen_customer(i: int) -> tuple[str, str, str, str]:
    if i == 1:
        return (
            "Иванов Иван Иванович",
            "ivanov@example.com",
            "+7-900-111-22-33",
            "г. Москва, ул. Ленина, д. 1",
        )
    if i == 2:
        return (
            "Иванов И.И.",
            "ivanov@example.com",
            "+7-900-111-22-33",
            "г. Москва, ул. Ленина, д. 1",
        )
    fn = random.choice(FIRST)
    ln = random.choice(LAST)
    name = f"{ln} {fn} {random.choice(PATR)}"
    email = f"user{i}@example.com"
    phone = f"+7-9{random.randint(10, 99)}-{random.randint(100, 999)}-{random.randint(10, 99)}-{random.randint(10, 99)}"
    addr = f"г. Москва, ул. {random.choice(STREETS)}, д. {random.randint(1, 120)}"
    return name, email, phone, addr


def order_lines(order_id: int) -> tuple[str, str, str, float]:
    if order_id == 1001:
        items = [("Ноутбук", 85000, 1), ("Мышь", 1500, 1)]
    else:
        n = random.randint(1, 4)
        picked = random.sample(PRODUCTS, n)
        items = [(n, p, random.randint(1, 3)) for n, p in picked]
    names = ", ".join(x[0] for x in items)
    prices = ", ".join(str(x[1]) for x in items)
    qtys = ", ".join(str(x[2]) for x in items)
    total = sum(p * q for _, p, q in items)
    return names, prices, qtys, total


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent.parent / "sql" / "00_orders_raw_data.sql"
    rows = []
    start = date(2024, 1, 1)
    for i in range(1, 1001):
        od = start + timedelta(days=random.randint(0, 400))
        name, email, phone, addr = gen_customer(i)
        pn, pp, pq, total = order_lines(i)
        status = random.choice(STATUSES)
        rows.append(
            f"({i}, '{od.isoformat()}', '{esc(name)}', '{esc(email)}', "
            f"'{esc(phone)}', '{esc(addr)}', '{esc(pn)}', '{esc(pp)}', "
            f"'{esc(pq)}', {total:.2f}, '{status}')"
        )
    out.write_text(
        "INSERT INTO orders_raw VALUES\n" + ",\n".join(rows) + ";\n",
        encoding="utf-8",
    )
    print(f"written {len(rows)} rows to {out}")


if __name__ == "__main__":
    main()
