#!/usr/bin/env python3
import json
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECKS = ROOT / "checks"
SQL = ROOT / "sql"
MANTICORE_HTTP = "http://127.0.0.1:9308"
MANTICORE = "idz5-manticore"
PG = "idz5-postgres"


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


def mysql(query: str) -> str:
    p = subprocess.run(
        ["docker", "exec", MANTICORE, "mysql", "-h0", "-P9306", "-e", query],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    out = (p.stdout or "") + (p.stderr or "")
    if p.returncode != 0 and "ERROR" in out:
        return f"ERROR: {out.strip()}\n"
    return out


def curl_http_show_tables() -> str:
    body = b"mode=raw&query=SHOW%20TABLES"
    p = subprocess.run(
        [
            "curl",
            "-s",
            "-X",
            "POST",
            f"{MANTICORE_HTTP}/sql",
            "-d",
            body.decode(),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return p.stdout or p.stderr


def pg_sql(sql: str) -> str:
    p = subprocess.run(
        [
            "docker",
            "exec",
            "-i",
            PG,
            "psql",
            "-U",
            "idz5",
            "-d",
            "search_cmp",
            "-v",
            "ON_ERROR_STOP=1",
        ],
        input=sql,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if p.returncode != 0:
        return f"ERROR: {p.stderr.strip()}\n"
    return p.stdout


def parse_count(raw: str) -> int:
    raw = raw.strip()
    if raw.startswith("["):
        data = json.loads(raw)
        if data and "data" in data[0]:
            row = data[0]["data"][0]
            return int(next(iter(row.values())))
    for line in raw.split("\n"):
        line = line.strip()
        if line.isdigit():
            return int(line)
    return 0


def fetch_products(limit: int = 50000) -> list[dict]:
    rows: list[dict] = []
    last_id = 0
    chunk = 1000
    while len(rows) < limit:
        take = min(chunk, limit - len(rows))
        q = (
            "SELECT id, title, description, category, brand, price, rating "
            f"FROM products WHERE id > {last_id} ORDER BY id ASC LIMIT {take}"
        )
        raw = http_sql(q)
        if not raw.strip().startswith("["):
            break
        part = json.loads(raw)[0]["data"]
        if not part:
            break
        rows.extend(part)
        last_id = part[-1]["id"]
        if len(part) < take:
            break
    return rows


def save(name: str, text: str) -> None:
    CHECKS.mkdir(exist_ok=True)
    CHECKS.joinpath(name).write_text(text.rstrip() + "\n", encoding="utf-8")


def timed_search(label: str, query: str) -> str:
    t0 = time.perf_counter()
    result = http_sql(query)
    ms = (time.perf_counter() - t0) * 1000
    meta = ""
    try:
        meta = http_sql("SHOW META")
    except Exception:
        pass
    return (
        f"=== {label} ===\n"
        f"query:\n{query.strip()}\n\n"
        f"time_ms: {ms:.2f}\n\n"
        f"result:\n{result.strip()}\n\n"
        f"meta:\n{meta.strip()}\n"
    )


def wait_services() -> None:
    for _ in range(60):
        try:
            http_sql("SHOW TABLES")
            return
        except Exception:
            time.sleep(2)
    raise TimeoutError("manticore not ready")


def ensure_index_and_data() -> None:
    ddl = (SQL / "01_create_index.sql").read_text(encoding="utf-8")
    for stmt in ddl.split(";"):
        s = stmt.strip()
        if not s or s.startswith("--"):
            continue
        if s.upper().startswith("DROP TABLE"):
            continue
        try:
            http_sql(s)
        except Exception:
            pass

    cnt_line = http_sql("SELECT COUNT(*) FROM products")
    cnt = parse_count(cnt_line)
    if cnt < 100_000:
        subprocess.run([sys.executable, str(ROOT / "scripts" / "load_products.py")], check=True)


def connectivity() -> str:
    mysql_out = mysql("SHOW TABLES")
    http_out = curl_http_show_tables()
    return (
        "=== MySQL protocol (docker exec mysql -h0 -P9306) ===\n"
        f"{mysql_out.strip()}\n\n"
        "=== HTTP API (POST /sql query=SHOW TABLES) ===\n"
        f"{http_out.strip()}\n"
    )


def search_checks() -> dict[str, str]:
    queries = {
        "basic_search.txt": (
            "basic",
            "SELECT id, title, WEIGHT() AS w FROM products "
            "WHERE MATCH('wireless bluetooth headphones') ORDER BY w DESC LIMIT 10",
        ),
        "phrase_search.txt": (
            "phrase",
            'SELECT id, title, WEIGHT() AS w FROM products WHERE MATCH(\'"noise cancelling"\') LIMIT 10',
        ),
        "proximity_search.txt": (
            "proximity",
            'SELECT id, title, WEIGHT() AS w FROM products WHERE MATCH(\'"portable speaker"~3\') LIMIT 10',
        ),
        "filtered_search.txt": (
            "filtered",
            "SELECT id, title, price, rating FROM products "
            "WHERE MATCH('laptop') AND price BETWEEN 30000 AND 80000 AND rating >= 4.0 "
            "ORDER BY rating DESC LIMIT 10",
        ),
        "json_search.txt": (
            "json",
            "SELECT id, title, tags FROM products "
            "WHERE MATCH('phone') AND tags.color = 'black' LIMIT 10",
        ),
    }
    return {fname: timed_search(label, q) for fname, (label, q) in queries.items()}


def facets_check() -> str:
    q1 = (
        "SELECT category, COUNT(*) AS cnt, AVG(price) AS avg_price "
        "FROM products WHERE MATCH('gaming') GROUP BY category ORDER BY cnt DESC"
    )
    q2 = (
        "SELECT id, title, price FROM products WHERE MATCH('gaming') "
        "FACET category ORDER BY COUNT(*) DESC "
        "FACET brand ORDER BY COUNT(*) DESC"
    )
    parts = [timed_search("group by category", q1), timed_search("facet category brand", q2)]
    return "\n".join(parts)


def update_delete_check() -> str:
    demo_id = http_sql(
        "SELECT id FROM products WHERE MATCH('demo marker update') LIMIT 1"
    ).strip().split("\n")[-1]
    try:
        did = int(demo_id)
    except ValueError:
        did = 1

    steps = []
    steps.append(f"target id: {did}\n")
    steps.append("--- before ---")
    steps.append(http_sql(f"SELECT id, title, price, rating FROM products WHERE id = {did}"))

    t0 = time.perf_counter()
    http_sql(f"UPDATE products SET price = 49999.0, rating = 4.9 WHERE id = {did}")
    steps.append(f"\nUPDATE time_ms: {(time.perf_counter()-t0)*1000:.2f}")
    steps.append(http_sql(f"SELECT id, title, price, rating FROM products WHERE id = {did}"))

    t0 = time.perf_counter()
    http_sql(f"DELETE FROM products WHERE id = {did}")
    steps.append(f"\nDELETE time_ms: {(time.perf_counter()-t0)*1000:.2f}")
    steps.append(http_sql(f"SELECT COUNT(*) FROM products WHERE id = {did}"))
    steps.append(
        "search after delete:\n"
        + http_sql(
            f"SELECT id, title FROM products WHERE MATCH('demo marker update') LIMIT 5"
        )
    )

    replace_q = (
        f"REPLACE INTO products (id, title, description, category, brand, price, rating, "
        f"reviews_count, in_stock, tags, created_at) VALUES ({did}, "
        f"'replaced title', 'replaced description demo marker replace', 'electronics', "
        f"'DemoBrand', 12345.0, 5.0, 1, 1, '{{\"color\":\"red\"}}', 1700000000)"
    )
    t0 = time.perf_counter()
    http_sql(replace_q)
    steps.append(f"\nREPLACE time_ms: {(time.perf_counter()-t0)*1000:.2f}")
    steps.append(http_sql(f"SELECT id, title, price FROM products WHERE id = {did}"))

    return "\n".join(steps)


def pg_comparison() -> str:
    rows = fetch_products(50000)
    pg_sql("DROP TABLE IF EXISTS pg_products CASCADE;")
    pg_sql(
        """
CREATE TABLE pg_products (
    id integer PRIMARY KEY,
    title text NOT NULL,
    description text NOT NULL,
    category text,
    brand text,
    price numeric(12,2),
    rating numeric(3,2)
);
"""
    )

    values = []
    for row in rows:
        pid = row["id"]
        title = str(row["title"]).replace("'", "''")
        desc = str(row["description"]).replace("'", "''")
        cat = str(row["category"]).replace("'", "''")
        brand = str(row["brand"]).replace("'", "''")
        price = row["price"]
        rating = row["rating"]
        values.append(
            f"({pid}, '{title}', '{desc}', '{cat}', '{brand}', {price}, {rating})"
        )
        if len(values) >= 500:
            pg_sql(
                "INSERT INTO pg_products (id, title, description, category, brand, price, rating) VALUES "
                + ",\n".join(values)
                + ";"
            )
            values = []
    if values:
        pg_sql(
            "INSERT INTO pg_products (id, title, description, category, brand, price, rating) VALUES "
            + ",\n".join(values)
            + ";"
        )

    pg_sql(
        """
ALTER TABLE pg_products ADD COLUMN tsv tsvector
    GENERATED ALWAYS AS (to_tsvector('english', title || ' ' || description)) STORED;
CREATE INDEX idx_pg_products_tsv ON pg_products USING GIN(tsv);
"""
    )

    pg_q = (
        "SELECT title, ts_rank(tsv, q) AS rank "
        "FROM pg_products, to_tsquery('english', 'wireless & bluetooth & headphones') q "
        "WHERE tsv @@ q ORDER BY rank DESC LIMIT 10"
    )
    t0 = time.perf_counter()
    pg_result = pg_sql(pg_q)
    pg_ms = (time.perf_counter() - t0) * 1000

    ms_q = (
        "SELECT id, title, WEIGHT() AS w FROM products "
        "WHERE MATCH('wireless bluetooth headphones') ORDER BY w DESC LIMIT 10"
    )
    t0 = time.perf_counter()
    ms_result = http_sql(ms_q)
    ms_ms = (time.perf_counter() - t0) * 1000

    return (
        f"PostgreSQL subset rows: {len(rows)}\n\n"
        f"=== ManticoreSearch (100k docs) ===\n"
        f"time_ms: {ms_ms:.2f}\n"
        f"{ms_result.strip()}\n\n"
        f"=== PostgreSQL tsvector + GIN ({len(rows)} docs) ===\n"
        f"time_ms: {pg_ms:.2f}\n"
        f"{pg_result.strip()}\n"
    )


def main() -> None:
    wait_services()
    ensure_index_and_data()

    save("connectivity.txt", connectivity())
    for fname, text in search_checks().items():
        save(fname, text)
    save("facets.txt", facets_check())
    save("update_delete.txt", update_delete_check())
    save("pg_vs_manticore.txt", pg_comparison())
    print("checks written")


if __name__ == "__main__":
    main()
