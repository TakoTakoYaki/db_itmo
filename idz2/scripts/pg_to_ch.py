#!/usr/bin/env python3
import os
import subprocess
import sys

try:
    import psycopg2
except ImportError:
    print("psycopg2 not installed, skip pg export", file=sys.stderr)
    sys.exit(0)

PG = dict(
    host=os.getenv("PGHOST", "127.0.0.1"),
    port=int(os.getenv("PGPORT", "5432")),
    user=os.getenv("PGUSER", "idz1"),
    password=os.getenv("PGPASSWORD", "idz1"),
    dbname=os.getenv("PGDATABASE", "shop"),
)

CH = [
    "docker", "compose", "exec", "-T", "clickhouse",
    "clickhouse-client", "--query",
]

SQL = """
SELECT
    o.order_date,
    toDateTime(o.order_date) AS order_datetime,
    o.order_id,
    c.customer_id,
    c.name,
    c.email,
    'Москва' AS region,
    p.product_id,
    p.name,
    cat.name,
    oi.quantity,
    oi.price_at_order,
    oi.quantity * oi.price_at_order,
    o.status
FROM orders o
JOIN customers c ON c.customer_id = o.customer_id
JOIN order_items oi ON oi.order_id = o.order_id
JOIN products p ON p.product_id = oi.product_id
JOIN categories cat ON cat.category_id = p.category_id
"""


def main() -> None:
    conn = psycopg2.connect(**PG)
    cur = conn.cursor()
    cur.execute(SQL)
    rows = cur.fetchall()
    if not rows:
        print("no rows in postgres")
        return
    lines = []
    for r in rows:
        lines.append("\t".join(str(x) for x in r))
    data = "\n".join(lines) + "\n"
    subprocess.run(
        CH + ["INSERT INTO shop.orders_flat FORMAT TabSeparated"],
        input=data,
        text=True,
        encoding="utf-8",
        check=True,
        cwd=os.path.dirname(os.path.dirname(__file__)),
    )
    print(f"loaded {len(rows)} rows from postgres")


if __name__ == "__main__":
    main()
