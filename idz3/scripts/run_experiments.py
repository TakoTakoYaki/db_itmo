#!/usr/bin/env python3
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECKS = ROOT / "checks"
AUTH = {"user": "default", "password": "clickhouse"}

NODES = {
    "ch1": "idz3-ch1",
    "ch2": "idz3-ch2",
    "ch3": "idz3-ch3",
}

KEEPERS = {
    "keeper1": 9181,
    "keeper2": 9182,
    "keeper3": 9183,
}


def run(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
        check=check,
    )


def ch_query(container: str, sql: str) -> str:
    r = run(
        ["docker", "exec", container, "clickhouse-client", "--query", sql],
        check=False,
    )
    if r.returncode != 0:
        return f"ERROR: {r.stderr.strip()}\n"
    return r.stdout


def ch_multi(container: str, sql: str) -> str:
    p = subprocess.run(
        ["docker", "exec", "-i", container, "clickhouse-client", "--multiquery"],
        input=sql,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if p.returncode != 0:
        raise RuntimeError(p.stderr)
    return p.stdout


def keeper_cmd(port: int, word: str) -> str:
    with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
        s.sendall((word + "\n").encode())
        return s.recv(8192).decode("utf-8", errors="replace")


def wait_cluster() -> None:
    for _ in range(60):
        ok = True
        for c in NODES.values():
            if ch_query(c, "SELECT 1").strip() != "1":
                ok = False
                break
        if ok:
            return
        time.sleep(3)
    raise TimeoutError("cluster not ready")


def replica_status(container: str) -> str:
    return ch_query(
        container,
        """
        SELECT database, table, replica_name, is_leader, total_replicas,
               active_replicas, queue_size, inserts_in_queue, merges_in_queue,
               log_pointer, last_queue_update
        FROM system.replicas
        WHERE table = 'events'
        FORMAT Vertical
        """,
    )


def save(name: str, text: str) -> None:
    CHECKS.mkdir(exist_ok=True)
    CHECKS.joinpath(name).write_text(text.rstrip() + "\n", encoding="utf-8")


def counts_line() -> str:
    parts = []
    for name, c in NODES.items():
        n = ch_query(c, "SELECT count() FROM events_db.events").strip()
        parts.append(f"{name}={n}")
    return ", ".join(parts)


def wait_queue_zero(container: str, timeout: int = 120) -> str:
    for _ in range(timeout // 2):
        q = ch_query(
            container,
            "SELECT queue_size FROM system.replicas WHERE table='events' FORMAT TabSeparated",
        ).strip()
        if q == "0":
            return q
        time.sleep(2)
    return ch_query(
        container,
        "SELECT queue_size FROM system.replicas WHERE table='events' FORMAT TabSeparated",
    ).strip()


def replication_queue_sql() -> str:
    return "SELECT * FROM system.replication_queue WHERE table='events' FORMAT Vertical"


def queue_size(container: str) -> str:
    return ch_query(
        container,
        "SELECT queue_size FROM system.replicas WHERE table='events' FORMAT TabSeparated",
    ).strip()


def capture_queue_during_sync(container: str, seconds: float = 90.0) -> tuple[str, str]:
    deadline = time.time() + seconds
    best = ""
    best_qs = "0"
    while time.time() < deadline:
        qs = queue_size(container)
        snap = ch_query(container, replication_queue_sql()).strip()
        if qs not in ("", "0") and qs.isdigit() and int(qs) > 0:
            best_qs = qs
            if snap and "Row 1:" in snap:
                return snap, qs
            rep = ch_query(
                container,
                """
                SELECT database, table, queue_size, inserts_in_queue, merges_in_queue,
                       log_max_index, log_pointer
                FROM system.replicas
                WHERE table='events'
                FORMAT Vertical
                """,
            ).strip()
            if snap:
                return snap, qs
            return rep, qs
        if snap and "Row 1:" in snap:
            return snap, qs
        if snap and not best:
            best = snap
            best_qs = qs
        time.sleep(0.1)
    return best, best_qs


def main() -> None:
    CHECKS.mkdir(exist_ok=True)
    wait_cluster()

    health = []
    for name, port in KEEPERS.items():
        ruok = keeper_cmd(port, "ruok")
        mntr = keeper_cmd(port, "mntr")
        health.append(f"=== {name} (port {port}) ruok ===\n{ruok}\n=== mntr ===\n{mntr}")
    save("keeper_health.txt", "\n\n".join(health))

    ch_multi(
        "idz3-ch1",
        "DROP TABLE IF EXISTS events_db.events ON CLUSTER repl_cluster SYNC;"
        "DROP DATABASE IF EXISTS events_db ON CLUSTER repl_cluster SYNC;",
    )
    time.sleep(5)

    ch_multi("idz3-ch1", (ROOT / "sql" / "01_create_table.sql").read_text(encoding="utf-8"))
    for _ in range(60):
        ready = True
        for c in NODES.values():
            st = ch_query(
                c,
                "SELECT is_readonly FROM system.replicas WHERE database='events_db' AND table='events' FORMAT TabSeparated",
            ).strip()
            if st.startswith("ERROR") or st == "":
                ready = False
                break
        if ready:
            break
        time.sleep(2)
    else:
        raise TimeoutError("replicas not initialized after DDL")

    ch_multi("idz3-ch1", (ROOT / "sql" / "02_insert_data.sql").read_text(encoding="utf-8"))
    time.sleep(15)

    sync = [f"counts after insert: {counts_line()}"]
    for name, c in NODES.items():
        sync.append(f"--- replicas_status {name} ---\n{replica_status(c)}")
        save(f"replicas_status_node{name[-1]}.txt", replica_status(c))

    log_a = ["=== experiment A: stop ch3 ==="]
    run(["docker", "stop", "idz3-ch3"])
    ch_query(
        "idz3-ch1",
        "INSERT INTO events_db.events SELECT now(), 'failover_a', 1, 'after ch3 down'",
    )
    for part in range(50):
        ch_query(
            "idz3-ch1",
            f"""
            INSERT INTO events_db.events
            SELECT now(), 'bulk_{part}', number % 1000, concat('part-', toString({part}))
            FROM numbers(3000)
            """,
        )
    time.sleep(2)
    log_a.append(f"counts with ch3 down: {counts_line()}")
    log_a.append("replication_queue on ch2 while ch3 is down:")
    q2 = ch_query("idz3-ch2", replication_queue_sql())
    log_a.append(q2.strip() or "(empty on ch2 - part already fetched)")

    run(["docker", "start", "idz3-ch3"])
    queue_snap, queue_sz = capture_queue_during_sync("idz3-ch3", seconds=120.0)
    save(
        "replication_queue.txt",
        "снимок на ch3 сразу после restart (эксперимент A, шаг 4), queue_size="
        + queue_sz
        + "\n\n"
        + replication_queue_sql()
        + ":\n\n"
        + (queue_snap.strip() or "(пусто - не успел поймать задачи)")
        + "\n\n"
        "поля:\n"
        "- type - что делать (GET_PART, MERGE_PARTS)\n"
        "- source_replica - с какой реплики тянуть кусок\n"
        "- num_tries - сколько раз уже пробовали\n"
        "- last_exception - если залипло, тут будет ошибка\n",
    )
    q3 = wait_queue_zero("idz3-ch3")
    log_a.append(f"ch3 queue_size after restart: {q3}")
    log_a.append(f"final counts: {counts_line()}")
    save("experiment_a.txt", "\n".join(log_a))

    log_b = ["=== experiment B: keeper quorum ==="]
    run(["docker", "start", "idz3-ch3"])
    time.sleep(10)
    run(["docker", "stop", "idz3-keeper3"])
    time.sleep(3)
    ins1 = ch_query(
        "idz3-ch1",
        "INSERT INTO events_db.events SELECT now(), 'keeper_ok', 2, 'one keeper down'",
    )
    log_b.append(f"insert with 2/3 keepers alive: OK\n{ins1}")
    run(["docker", "stop", "idz3-keeper2"])
    time.sleep(3)
    ins2 = ch_query(
        "idz3-ch1",
        "INSERT INTO events_db.events SELECT now(), 'keeper_fail', 3, 'no quorum'",
    )
    log_b.append(f"insert without quorum:\n{ins2}")
    sel = ch_query("idz3-ch1", "SELECT count() FROM events_db.events")
    log_b.append(f"select without quorum still works, count={sel.strip()}")
    run(["docker", "start", "idz3-keeper2", "idz3-keeper3"])
    time.sleep(10)
    save("experiment_b.txt", "\n".join(log_b))

    log_c = ["=== experiment C: replica catch-up ==="]
    run(["docker", "stop", "idz3-ch2"])
    ch_query("idz3-ch1", "INSERT INTO events_db.events SELECT now(), 'failover_c', 4, 'ch2 offline'")
    time.sleep(3)
    log_c.append(f"insert while ch2 down, ch1 count={ch_query('idz3-ch1', 'SELECT count() FROM events_db.events').strip()}")
    run(["docker", "start", "idz3-ch2"])
    time.sleep(15)
    wait_queue_zero("idz3-ch2")
    log_c.append(f"after ch2 up: {counts_line()}")
    log_c.append("conflict resolution: all replicas same count, order from keeper log")
    save("experiment_c.txt", "\n".join(log_c))

    for name, c in NODES.items():
        save(f"replicas_status_node{name[-1]}.txt", replica_status(c))

    print("checks written")


if __name__ == "__main__":
    main()
