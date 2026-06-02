import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SQL = ROOT / "sql"
CHECKS = ROOT / "checks"
ENV = {**os.environ, "PGCLIENTENCODING": "UTF8", "PYTHONIOENCODING": "utf-8"}

PSQL = [
    "docker", "compose", "exec", "-T", "postgres",
    "psql", "-U", "idz1", "-d", "shop", "-v", "ON_ERROR_STOP=1",
]


def run_sql(text: str) -> str:
    r = subprocess.run(
        PSQL,
        input=text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=ENV,
        cwd=ROOT,
    )
    if r.returncode != 0:
        print(r.stderr, file=sys.stderr)
        raise SystemExit(r.returncode)
    return r.stdout


def run_file(name: str) -> None:
    r = subprocess.run(
        PSQL + ["-f", f"/sql/{name}"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=ENV,
        cwd=ROOT,
    )
    if r.returncode != 0:
        print(r.stderr, file=sys.stderr)
        raise SystemExit(r.returncode)


def explain(label: str, query: str) -> str:
    out = run_sql(f"EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT) {query}")
    return f"=== {label} ===\n{out}\n"


def main() -> None:
    run_sql("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
    for f in [
        "00_orders_raw.sql",
        "01_to_1nf.sql",
        "02_to_2nf.sql",
        "03_to_3nf.sql",
    ]:
        run_file(f)

    before = []
    before.append(explain(
        "customer by email",
        "SELECT customer_id, name, email FROM customers WHERE email = 'ivanov@example.com'",
    ))
    before.append(explain(
        "customer by name ILIKE",
        "SELECT customer_id, name, email FROM customers WHERE name ILIKE '%Иванов%'",
    ))
    before.append(explain(
        "order with joins",
        """SELECT o.order_id, c.name, p.name, oi.quantity
           FROM orders o
           JOIN customers c ON c.customer_id = o.customer_id
           JOIN order_items oi ON oi.order_id = o.order_id
           JOIN products p ON p.product_id = oi.product_id
           WHERE o.order_id = 1""",
    ))
    before.append(explain(
        "top-10 products",
        """SELECT p.name, SUM(oi.quantity) AS qty
           FROM order_items oi
           JOIN products p ON p.product_id = oi.product_id
           GROUP BY p.name
           ORDER BY qty DESC
           LIMIT 10""",
    ))
    CHECKS.joinpath("explain_before_idx.txt").write_text("".join(before), encoding="utf-8")

    run_file("05_indexes.sql")

    after = []
    after.append(explain(
        "customer by email (index)",
        "SELECT customer_id, name, email FROM customers WHERE email = 'ivanov@example.com'",
    ))
    after.append(explain(
        "customer by name ILIKE without trgm",
        "SELECT customer_id, name, email FROM customers WHERE name ILIKE '%Иванов%'",
    ))
    after.append(explain(
        "customer by name ILIKE with trgm",
        "SELECT customer_id, name, email FROM customers WHERE name % 'Иванов'",
    ))
    after.append(explain(
        "order with joins",
        """SELECT o.order_id, c.name, p.name, oi.quantity
           FROM orders o
           JOIN customers c ON c.customer_id = o.customer_id
           JOIN order_items oi ON oi.order_id = o.order_id
           JOIN products p ON p.product_id = oi.product_id
           WHERE o.order_id = 1""",
    ))
    CHECKS.joinpath("explain_after_idx.txt").write_text("".join(after), encoding="utf-8")

    trgm = []
    trgm.append(explain(
        "ILIKE leading wildcard (seq scan)",
        "SELECT customer_id, name FROM customers WHERE name ILIKE '%нов%'",
    ))
    trgm.append(explain(
        "trgm similarity",
        "SELECT customer_id, name FROM customers WHERE name % 'нов'",
    ))
    CHECKS.joinpath("trgm_demo.txt").write_text("".join(trgm), encoding="utf-8")

    run_file("06_denorm_mv.sql")

    mv = []
    mv.append(explain(
        "normalized join report",
        """SELECT date_trunc('month', o.order_date) AS month,
                  p.name, c.name,
                  SUM(oi.quantity * oi.price_at_order) AS revenue
           FROM order_items oi
           JOIN orders o ON o.order_id = oi.order_id
           JOIN products p ON p.product_id = oi.product_id
           JOIN categories c ON c.category_id = p.category_id
           GROUP BY 1, 2, 3
           ORDER BY 1, revenue DESC
           LIMIT 20""",
    ))
    mv.append(explain(
        "materialized view",
        """SELECT month, product_name, category_name, total_revenue
           FROM mv_monthly_sales
           ORDER BY month, total_revenue DESC
           LIMIT 20""",
    ))
    CHECKS.joinpath("mv_vs_join.txt").write_text("".join(mv), encoding="utf-8")

    run_file("07_denorm_table.sql")
    print("checks written")


if __name__ == "__main__":
    main()
