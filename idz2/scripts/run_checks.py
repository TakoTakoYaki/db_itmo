import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECKS = ROOT / "checks"
CH_URL = "http://127.0.0.1:8123/"
CH_AUTH = {"user": "default", "password": "clickhouse"}


def ch(sql: str, user: str = "default", password: str = "clickhouse") -> tuple[str, float]:
    params = {"query": sql, "user": user, "password": password}
    url = CH_URL + "?" + urllib.parse.urlencode(params)
    t0 = time.perf_counter()
    req = urllib.request.Request(url, data=b"", method="POST")
    with urllib.request.urlopen(req, timeout=600) as resp:
        out = resp.read().decode("utf-8")
    return out, time.perf_counter() - t0


def save(name: str, header: str, body: str) -> None:
    CHECKS.mkdir(exist_ok=True)
    CHECKS.joinpath(name).write_text(f"{header}{body}\n", encoding="utf-8")


def main() -> None:
    out_def, _ = ch("SELECT currentUser(), version() FORMAT Vertical")
    out_an, _ = ch("SELECT currentUser() FORMAT Vertical", user="analyst", password="analyst")
    save("connectivity.txt", "default:\n", out_def + "\nanalyst:\n" + out_an)

    q_top = """
SELECT product_name, sum(line_total) AS revenue
FROM shop.orders_flat
GROUP BY product_name
ORDER BY revenue DESC
LIMIT 10
FORMAT PrettyCompact
"""
    out, sec = ch(q_top)
    save("top10_products.txt", f"query time: {sec:.3f} s\n\n", out)

    q_month = """
SELECT toStartOfMonth(order_date) AS month, category, sum(line_total) AS revenue
FROM shop.orders_flat
GROUP BY month, category
ORDER BY month, category
LIMIT 15
FORMAT PrettyCompact
"""
    out, sec = ch(q_month)
    save("monthly_sales.txt", f"query time: {sec:.3f} s\n\n", out)

    q_p = """
SELECT
    quantile(0.95)(order_total) AS p95,
    quantile(0.99)(order_total) AS p99
FROM (
    SELECT order_id, sum(line_total) AS order_total
    FROM shop.orders_flat
    GROUP BY order_id
)
FORMAT Vertical
"""
    out, sec = ch(q_p)
    save("p99_order_value.txt", f"query time: {sec:.3f} s\n\n", out)

    q_raw = """
SELECT toStartOfMonth(order_date) AS m, category, region, sum(line_total) AS rev
FROM shop.orders_flat
WHERE toStartOfMonth(order_date) = toStartOfMonth(today() - 30)
GROUP BY m, category, region
ORDER BY rev DESC
LIMIT 5
FORMAT PrettyCompact
"""
    q_sum = """
SELECT month, category, region, sum(total_revenue) AS rev
FROM shop.monthly_sales
WHERE month = toStartOfMonth(today() - 30)
GROUP BY month, category, region
ORDER BY rev DESC
LIMIT 5
FORMAT PrettyCompact
"""
    out_raw, t_raw = ch(q_raw)
    out_sum, t_sum = ch(q_sum)
    save(
        "summing_vs_raw.txt",
        f"raw query: {t_raw:.3f} s\nsummed table: {t_sum:.3f} s\n\n--- raw ---\n",
        out_raw + "\n--- monthly_sales ---\n" + out_sum,
    )

    parts_before, _ = ch(
        "SELECT partition, rows, bytes_on_disk FROM system.parts "
        "WHERE database='shop' AND table='orders_ttl' AND active "
        "ORDER BY partition FORMAT PrettyCompact"
    )
    ch(
        "INSERT INTO shop.orders_ttl SELECT "
        "toDate(today() - 120) AS order_date, "
        "toDateTime(today() - 120) AS order_datetime, "
        "999999999 AS order_id, 1 AS customer_id, 'test' AS customer_name, "
        "'old@test.com' AS customer_email, 'Москва' AS region, "
        "1 AS product_id, 'Ноутбук' AS product_name, 'Компьютеры' AS category, "
        "1 AS quantity, toDecimal64(100, 2) AS price, toDecimal64(100, 2) AS line_total, "
        "'delivered' AS order_status"
    )
    cnt_old_before, _ = ch(
        "SELECT count() FROM shop.orders_ttl WHERE order_date < today() - 90 FORMAT TabSeparated"
    )
    ch("OPTIMIZE TABLE shop.orders_ttl FINAL")
    parts_after, _ = ch(
        "SELECT partition, rows, bytes_on_disk FROM system.parts "
        "WHERE database='shop' AND table='orders_ttl' AND active "
        "ORDER BY partition FORMAT PrettyCompact"
    )
    cnt_old_after, _ = ch(
        "SELECT count() FROM shop.orders_ttl WHERE order_date < today() - 90 FORMAT TabSeparated"
    )
    save(
        "ttl_demo.txt",
        "parts before optimize:\n",
        parts_before
        + f"\nrows older than 90 days before: {cnt_old_before.strip()}\n"
        + "parts after optimize:\n"
        + parts_after
        + f"\nrows older than 90 days after: {cnt_old_after.strip()}\n",
    )

    parts = []
    for q in (ROOT / "sql" / "06_system_tables.sql").read_text(encoding="utf-8").split(";"):
        q = q.strip()
        if not q:
            continue
        out, _ = ch(q)
        parts.append(out)
    save("compression_stats.txt", "", "\n\n".join(parts))

    _, t_ch_top = ch(
        "SELECT product_name, sum(line_total) FROM shop.orders_flat "
        "GROUP BY product_name ORDER BY sum(line_total) DESC LIMIT 10 FORMAT Null"
    )
    comp = f"""Запрос / операция | PostgreSQL (idz1) | ClickHouse (flat) | вывод
Вставка 1 строки | ~2-5 ms транзакция | batch insert | PG точечно, CH пачками
Топ-10 товаров (1M строк) | ~7-15 ms с JOIN/GROUP BY | {t_ch_top*1000:.1f} ms без JOIN | CH быстрее на агрегате
JOIN 4 таблиц | нужен, ~0.1 ms на 1 заказ | не нужен | денормализация убрала JOIN
Обновление статуса | UPDATE ~0.1 ms | мутации, не OLTP | PG для статусов
Размер на диске (1M строк) | десятки MB в 3NF | см. compression_stats.txt | CH сжимает колонки
Поиск по подстроке email | ILIKE seq scan | LIKE по flat | оба без индекса на substring
"""
    save("pg_vs_ch_comparison.txt", "", comp)
    print("checks written")


if __name__ == "__main__":
    main()
