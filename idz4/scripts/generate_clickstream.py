#!/usr/bin/env python3
import random
import subprocess
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from io import StringIO
from pathlib import Path

random.seed(42)

ROOT = Path(__file__).resolve().parent.parent
TARGET = 2_000_000
BATCH = 100_000
CH_URL = "http://127.0.0.1:8141/"
AUTH = {"user": "default", "password": "clickhouse"}

PAGES = ["/", "/catalog", "/item", "/cart", "/checkout"]
TYPES = ["view", "click", "scroll", "purchase"]


def ch(sql: str, body: str | None = None) -> str:
    params = {"query": sql, **AUTH}
    url = CH_URL + "?" + urllib.parse.urlencode(params)
    data = body.encode("utf-8") if body is not None else b""
    req = urllib.request.Request(url, data=data, method="POST")
    with urllib.request.urlopen(req, timeout=600) as resp:
        return resp.read().decode("utf-8")


def row(i: int) -> str:
    uid = i % 100_000
    d = date(2024, 6, 1) + timedelta(days=(i // 100_000) % 60)
    t = datetime.combine(d, datetime.min.time()) + timedelta(seconds=i % 86400)
    return (
        f"{d}\t{t}\t{uid}\t"
        f"sess_{uid}_{i // 1000}\t"
        f"{random.choice(TYPES)}\t"
        f"{random.choice(PAGES)}\t"
        f"{random.randint(10, 5000)}"
    )


def main() -> None:
    buf = StringIO()
    for i in range(TARGET):
        buf.write(row(i) + "\n")
        if (i + 1) % BATCH == 0:
            ch("INSERT INTO events_distributed FORMAT TabSeparated", buf.getvalue())
            buf = StringIO()
            print(f"inserted {i + 1}")
    if buf.tell():
        ch("INSERT INTO events_distributed FORMAT TabSeparated", buf.getvalue())
    try:
        print("total:", ch("SELECT count() FROM events_distributed").strip())
    except Exception as e:
        print("insert done, count check skipped:", e)


if __name__ == "__main__":
    main()
