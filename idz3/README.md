# ИДЗ-3. Репликация ClickHouse

Один шард, три реплики, координация через три Keeper-узла (отдельно от CH - так проще для лабы).

## Запуск

```
cd idz3
docker compose up -d
python scripts/run_experiments.py
```

HTTP: ch1 8131, ch2 8132, ch3 8133. Keeper: 9181, 9182, 9183.
Пароль default - clickhouse.

Только залить 100k событий без экспериментов:

```
python scripts/generate_events.py
```

## Топология

keeper1, keeper2, keeper3 - кворум Raft.
ch1, ch2, ch3 - реплики одного шарда, таблица events_db.events на ReplicatedMergeTree.

Keeper вынесен отдельно, а не на тех же контейнерах что CH: так проще перезапускать реплику
не трогая кворум и наоборот.

## Таблица

sql/01_create_table.sql - ON CLUSTER repl_cluster, путь в keeper /clickhouse/tables/{shard}/events.
sql/02_insert_data.sql - 100000 строк через numbers(), грузил в ch1.

## Проверки

keeper_health.txt - ruok/mntr с трех keeper.
replicas_status_node1..3.txt - system.replicas после синка.
replication_queue.txt - очередь на ch3 сразу после поднятия в эксперименте A (пока тянет части с ch1/ch2).

## Эксперименты

A (experiment_a.txt) - остановил ch3, insert на ch1, ch2 подхватил, ch3 после start догнал до queue_size=0.

B (experiment_b.txt) - один keeper down, insert ок. Два keeper down - insert падает с TABLE_IS_READ_ONLY, select жив.

C (experiment_c.txt) - ch2 down, insert на ch1, после start ch2 подтянул те же данные, конфликтов нет - порядок из keeper log.

## Вывод

ReplicatedMergeTree не мержит "как получится": все реплики читают один log из Keeper.
Потеря реплики или keeper без кворума - разные симптомы, это видно в experiment_a/b/c.txt.
