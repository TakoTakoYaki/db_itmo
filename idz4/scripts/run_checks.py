#!/usr/bin/env python3
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECKS = ROOT / "checks"
SQL = ROOT / "sql"
CFG = ROOT / "config" / "clickhouse"

NODES = [
    "idz4-ch-s1-r1",
    "idz4-ch-s1-r2",
    "idz4-ch-s2-r1",
    "idz4-ch-s2-r2",
    "idz4-ch-s3-r1",
    "idz4-ch-s3-r2",
]
PRIMARY = ["idz4-ch-s1-r1", "idz4-ch-s2-r1", "idz4-ch-s3-r1"]


def ch(container: str, sql: str) -> str:
    p = subprocess.run(
        ["docker", "exec", container, "clickhouse-client", "--query", sql],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if p.returncode != 0:
        return f"ERROR: {p.stderr.strip()}\n"
    return p.stdout


def ch_multi(container: str, text: str) -> None:
    p = subprocess.run(
        ["docker", "exec", "-i", container, "clickhouse-client", "--multiquery"],
        input=text,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if p.returncode != 0:
        raise RuntimeError(p.stderr)


def save(name: str, text: str) -> None:
    CHECKS.mkdir(exist_ok=True)
    CHECKS.joinpath(name).write_text(text.rstrip() + "\n", encoding="utf-8")


def wait_nodes() -> None:
    for _ in range(90):
        ok = all(ch(c, "SELECT 1").strip() == "1" for c in NODES[:4])
        if ok:
            return
        time.sleep(3)
    raise TimeoutError("cluster not ready")


def local_counts(label: str) -> str:
    lines = [label]
    for c in PRIMARY[:2]:
        lines.append(f"--- {c} ---")
        lines.append(
            ch(
                c,
                "SELECT hostName() AS host, count() AS rows FROM events_local FORMAT PrettyCompact",
            )
        )
        lines.append(
            ch(
                c,
                "SELECT hostName(), uniq(user_id), count() FROM events_local FORMAT PrettyCompact",
            )
        )
    return "\n".join(lines)


def main() -> None:
    wait_nodes()

    save(
        "cluster_info.txt",
        ch("idz4-ch-s1-r1", "SELECT * FROM system.clusters WHERE cluster='cluster_2x2' FORMAT Vertical"),
    )

    ch_multi("idz4-ch-s1-r1", (SQL / "01_create_local.sql").read_text(encoding="utf-8"))
    time.sleep(5)
    ch_multi("idz4-ch-s1-r1", (SQL / "02_create_distributed.sql").read_text(encoding="utf-8"))
    time.sleep(3)

    cnt = ch("idz4-ch-s1-r1", "SELECT count() FROM events_distributed").strip()
    if not cnt.isdigit() or int(cnt) < 2_000_000:
        subprocess.run([sys.executable, str(ROOT / "scripts" / "generate_clickstream.py")], check=True)
    else:
        print(f"already have {cnt} rows, skip generate")
    time.sleep(5)

    save("data_distribution.txt", local_counts("after 2M insert (2 shards)"))

    ch_multi("idz4-ch-s1-r1", (SQL / "03_user_dict.sql").read_text(encoding="utf-8"))
    time.sleep(3)

    qlog = ["=== distributed queries ===\n"]
    queries = [
        ("global count", "SELECT count() FROM events_distributed"),
        (
            "sum local s1+s2",
            "SELECT (SELECT count() FROM remote('ch-s1-r1', default.events_local)) + "
            "(SELECT count() FROM remote('ch-s2-r1', default.events_local))",
        ),
        (
            "top users",
            "SELECT user_id, count() c FROM events_distributed GROUP BY user_id ORDER BY c DESC LIMIT 10 FORMAT PrettyCompact",
        ),
        (
            "top pages",
            "SELECT page_url, count() c FROM events_distributed GROUP BY page_url ORDER BY c DESC LIMIT 10 FORMAT PrettyCompact",
        ),
        (
            "join local IN (shuffle risk)",
            "SELECT e.user_id, d.segment, count() c FROM events_distributed e "
            "JOIN user_dict d ON e.user_id = d.user_id GROUP BY e.user_id, d.segment "
            "ORDER BY c DESC LIMIT 5 FORMAT PrettyCompact",
        ),
        (
            "global join",
            "SELECT e.user_id, d.segment, count() c FROM events_distributed e "
            "GLOBAL JOIN user_dict d ON e.user_id = d.user_id GROUP BY e.user_id, d.segment "
            "ORDER BY c DESC LIMIT 5 FORMAT PrettyCompact",
        ),
    ]
    for title, sql in queries:
        qlog.append(f"--- {title} ---\n{sql}\n")
        qlog.append(ch("idz4-ch-s1-r1", sql))
    save("distributed_queries.txt", "\n".join(qlog))

    before = local_counts("before add shard 3")
    shutil.copy(CFG / "cluster_3shards_full.xml", CFG / "cluster.xml")

    for c in NODES:
        subprocess.run(["docker", "restart", c], check=True)
    time.sleep(25)
    wait_nodes()

    ch_multi("idz4-ch-s1-r1", (SQL / "01_create_local.sql").read_text(encoding="utf-8"))
    time.sleep(5)
    ch(
        "idz4-ch-s1-r1",
        "INSERT INTO events_distributed "
        "SELECT today(), now(), number + 900000000, 'new_sess', 'view', '/new', 100 "
        "FROM numbers(200000)",
    )
    time.sleep(8)

    after_lines = [before, "", "after shard 3 in config + 200k new rows:"]
    for c in PRIMARY:
        after_lines.append(f"--- {c} ---")
        after_lines.append(
            ch(c, "SELECT hostName(), count() FROM events_local FORMAT PrettyCompact")
        )
    after_lines.append(
        "old rows stay on shards 1-2, rebalance = INSERT SELECT between nodes or clickhouse copier"
    )
    save("reshard_demo.txt", "\n".join(after_lines))

    print("checks written")


if __name__ == "__main__":
    main()
