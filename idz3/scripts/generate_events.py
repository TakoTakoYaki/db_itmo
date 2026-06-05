#!/usr/bin/env python3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    sql = (ROOT / "sql" / "02_insert_data.sql").read_text(encoding="utf-8")
    p = subprocess.run(
        ["docker", "exec", "-i", "idz3-ch1", "clickhouse-client", "--multiquery"],
        input=sql,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if p.returncode != 0:
        print(p.stderr, file=sys.stderr)
        sys.exit(1)
    print("inserted 100000 rows on ch1")


if __name__ == "__main__":
    main()
