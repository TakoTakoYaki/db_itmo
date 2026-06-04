# ИДЗ-2. ClickHouse

Те же заказы интернет-магазина, что в idz1, но в плоской таблице под аналитику.

## Запуск

```
cd idz2
docker compose up -d
python scripts/generate_data.py
python scripts/run_checks.py
```

Подключение: HTTP на 8123, native на 9009.
Заходил под default с паролем clickhouse, для проверки readonly - analyst/analyst.

Если из idz1 postgres еще жив на 5432, можно вытащить оттуда строки:

```
python scripts/pg_to_ch.py
```

## Почему денормализация

В ClickHouse JOIN на лету по большим таблицам дорогой: каждый столбец читается отдельно,
связи лучше заранее развернуть в строку заказа. Дублирование имени клиента и категории
на каждой позиции компенсируется сжатием. LowCardinality на email, region, category, status
хранит словарь отдельно - по сути замена справочнику без отдельной таблицы.

ORDER BY (category, toStartOfHour(order_datetime), order_status) - типичные фильтры
отчетов по категории и периоду; одинаковые значения рядом лучше сжимаются.

## Таблицы

orders_flat - MergeTree, 1M строк, одна строка = одна позиция заказа.
orders_ttl - то же + TTL order_date + 90 DAY DELETE.
monthly_sales - SummingMergeTree, агрегат по месяцу/категории/региону.

## Запросы

SQL в sql/05_queries.sql, результаты и время - top10_products.txt, monthly_sales.txt, p99_order_value.txt, summing_vs_raw.txt.

SummingMergeTree отвечает быстрее сырого GROUP BY - см. summing_vs_raw.txt.

## TTL

В orders_ttl вставлена строка с датой 120 дней назад. После OPTIMIZE TABLE FINAL
строки старше 90 дней пропали - ttl_demo.txt, system.parts до и после.

## Сжатие

На 1M строк orders_flat занимает около 31 MB на диске (compression_stats.txt).

Лучше всего сжимаются LowCardinality-поля (category, region, status) - повторяющиеся
строки превращаются в словарь. customer_name и product_name длиннее и разнообразнее -
ratio ниже. ORDER BY с группировкой одинаковых category/status в одном granule тоже
помогает codec-ам.

## PostgreSQL vs ClickHouse

| Запрос / операция | PostgreSQL (3NF) | ClickHouse (flat) | вывод |
|-------------------|------------------|-------------------|-------|
| Вставка 1 строки | ~2-5 ms, несколько таблиц | batch, пачками | PG для OLTP |
| Топ-10 товаров (1M) | ~7-15 ms, JOIN+GROUP BY | ~19 ms, один проход | сопоставимо, без JOIN |
| JOIN 4 таблиц | нужен | не нужен | flat проще читать |
| Обновление статуса | UPDATE нормально | мутации, не для OLTP | PG |
| Размер 1M строк | десятки MB в 3NF | ~31 MB flat | CH сжимает колонки |
| Поиск по подстроке email | ILIKE, seq scan | LIKE по flat | оба без хорошего индекса |

Подробнее с замерами: checks/pg_vs_ch_comparison.txt.
