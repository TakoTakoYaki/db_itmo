# ИДЗ-1. PostgreSQL

Интернет-магазин: от плоской выгрузки до 3NF, потом точечная денормализация под чтение.

## Запуск

```
cd idz1
docker compose up -d
docker compose exec postgres psql -U idz1 -d shop -f /sql/00_orders_raw.sql
docker compose exec postgres psql -U idz1 -d shop -f /sql/01_to_1nf.sql
docker compose exec postgres psql -U idz1 -d shop -f /sql/02_to_2nf.sql
docker compose exec postgres psql -U idz1 -d shop -f /sql/03_to_3nf.sql
docker compose exec postgres psql -U idz1 -d shop -f /sql/04_oltp_queries.sql
docker compose exec postgres psql -U idz1 -d shop -f /sql/05_indexes.sql
docker compose exec postgres psql -U idz1 -d shop -f /sql/06_denorm_mv.sql
docker compose exec postgres psql -U idz1 -d shop -f /sql/07_denorm_table.sql
```

Перегенерация сырых данных:

```
python scripts/generate_data.py
```

Повтор прогонов EXPLAIN:

```
python scripts/run_checks.py
```

Подключение: localhost:5432, база shop, пользователь idz1, пароль idz1.

## Аномалии UNF

Подробные примеры на реальных строках - в checks/anomalies.txt.

Коротко: в orders_raw один заказ = одна строка, товары через запятую в тексте.
Добавить позицию, переименовать клиента или убрать один товар из заказа можно
только правкой нескольких полей сразу. Легко сломать данные.

## Нормализация

1NF - разбил product_names, product_prices, product_quantities через unnest, одна позиция = одна строка.

2NF - вынес customers, products, orders, order_items.
Частичные зависимости были такие: email и телефон зависят только от клиента,
цена товара - от product_id, а не от пары order_id + product_id в составе заказа.
После выноса справочников в order_items остались только атрибуты позиции заказа.

3NF - вынес categories и addresses.
Транзитивные зависимости: категория шла через имя товара, адрес доставки
повторялся в каждом заказе клиента. Теперь категория в products.category_id,
адрес в addresses, заказ ссылается на address_id.

ER-схема: schema.puml.

## Денормализация

Materialized view mv_monthly_sales - для отчетов по месяцам. JOIN четырех
таблиц каждый раз дороже, чем чтение заранее посчитанного среза. Минус: после
новых заказов нужен REFRESH MATERIALIZED VIEW.

Поле order_items.product_name - снимок имени на момент заказа. Чтение заказа
без JOIN к products. Платим триггерами на переименование товара. Имеет смысл,
если название в заказе должно остаться историческим; для текущего каталога хватит JOIN.

Сравнение планов: checks/mv_vs_join.txt.

## Индексы

B-tree на customers.email, order_items.product_id, orders.status.
До/после: checks/explain_before_idx.txt, checks/explain_after_idx.txt.

ILIKE с leading wildcard B-tree не берет - видно на seq scan.
GIN + pg_trgm на customers.name: checks/trgm_demo.txt.

## OLTP vs OLAP

| Характеристика | OLTP (PostgreSQL) | OLAP (ClickHouse) |
|----------------|-------------------|-------------------|
| Модель хранения | построчная, страницы на диске | колоночная, сжатие по столбцам |
| Типичный запрос | INSERT заказа, SELECT по PK, короткий JOIN | GROUP BY на миллионах строк, агрегаты |
| Нормализация | высокая, меньше дублирования | низкая, дубли ради скорости чтения |
| Транзакции | ACID, FOR UPDATE, откат | batch-вставки, без классического UPDATE |
| Вставка | по одной строке в несколько таблиц, дешево | пачками, очень быстро на больших объемах |
| Обновление/удаление | нормальная операция | не основной сценарий |
| Масштабирование | вертикаль + реплики чтения | шарды, реплики, распределенные таблицы |
| Типичный use case | оформление заказа, учет остатков | отчеты, дашборды, воронки |

По этому ИДЗ: транзакция создания заказа и точечные UPDATE логично в PostgreSQL;
ежемесячный отчет по выручке на больших объемах уедет в ClickHouse или в MV.
