# ИДЗ-4. Шардирование ClickHouse

Clickstream на кластере 2x2, потом добавил третий шард в конфиг.

## Запуск

```
cd idz4
docker compose up -d
python scripts/run_checks.py
```

Только залить 2M строк:

```
python scripts/generate_clickstream.py
```

HTTP на ch-s1-r1: 8141, пароль default/clickhouse.
Keeper на 9191-9193.

## Кластер

2 шарда x 2 реплики + 3 keeper отдельно.
Имена как в задании: ch-s1-r1, ch-s1-r2, ch-s2-r1, ch-s2-r2.
Макросы shard/replica в config/clickhouse/s*_macros.xml.

В cluster.xml для каждой реплики прописал user/password - без этого distributed insert падал с auth error между нодами.

## Ключ шардирования

events_distributed шардирует по xxHash64(user_id).
user_id - логично: все события одного юзера на одном шарде, GROUP BY user_id не тащит shuffle.
event_date гонит весь день на один шард - перекос.
rand() каждый раз кидал бы строки куда попало, нельзя было бы проверить "один user_id = один шард".

## Данные

2M строк через events_distributed, на шардах примерно пополам (~1M и ~998k), см. data_distribution.txt.
uniq(user_id) на каждом шарде меньше 100k - значит юзеры не смешиваются между шардами.

## Запросы

checks/distributed_queries.txt:
- count через distributed = сумма локальных
- top users - ок по шард-ключу
- top pages - shuffle между шардами, потому что page_url не в ключе
- JOIN с user_dict без GLOBAL - каждый шард джойнит локально, неполная картина
- GLOBAL JOIN - справочник разъехался на все шарды, результат сходится

## Третий шард

config/clickhouse/cluster_3shards_full.xml - тот же кластер + shard 03 (ch-s3-r1/r2).
run_checks.py копирует его поверх cluster.xml, рестартует CH, создает таблицы ON CLUSTER, льет 200k новых строк.

Старые ~2M остались на шардах 1-2, на шард 3 ушла только часть новых - reshard_demo.txt.
Перенести старые данные можно INSERT SELECT между нодами или clickhouse-copier, автоматом не едет.

## Вывод

Distributed - прокси, данные живут в events_local на каждом шарде.
Добавление шарда меняет только маршрутизацию новых insert, старые партиции сами не переезжают.
