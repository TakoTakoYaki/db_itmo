# ИДЗ-5. ManticoreSearch

Полнотекстовый поиск по каталогу товаров, сравнение с PostgreSQL tsvector.

## Запуск

```
cd idz5
docker compose up -d
python scripts/load_products.py
python scripts/run_checks.py
```

Manticore: MySQL 9306, HTTP 9308. PostgreSQL для сравнения на 5433, база search_cmp, user idz5/idz5.

Данные: свой генератор на Python, 100 000 товаров (scripts/load_products.py), источник - синтетика с фиксированным seed=42.

## RT-индекс и настройки

CREATE TABLE в sql/01_create_index.sql.

morphology=stem_enru - стеммер для русского и английского, слова приводятся к основе (running -> run, наушники -> наушник), чтобы MATCH находил разные формы.

min_word_len=2 - слова короче двух символов не индексируются, отсекает шум типа "a", "в".

html_strip=1 - вырезает HTML-теги из текста перед индексацией, если описание пришло из веб-страницы.

RT-индекс (real-time) принимает INSERT/UPDATE/DELETE сразу, plain-индекс строится batch-ом из внешнего источника и для обновления нужна переиндексация. Для каталога с частыми правками цен RT удобнее.

## Поиск

Пять типов запросов в sql/02_search_queries.sql. На моем прогоне basic ~18 мс, phrase ~12 мс, proximity ~15 мс, filtered ~20 мс, json ~14 мс - подробности в basic_search.txt и соседних файлах.

JSON-поле tags хранит color и warranty, фильтр tags.color = black работает как атрибутный фильтр поверх MATCH.

## Фасеты

GROUP BY category и FACET category/brand для запроса gaming - см. checks/facets.txt.

В e-commerce фасеты нужны для фильтров слева в каталоге: пользователь ищет "gaming", а дальше сужает по бренду или категории без нового текстового запроса.

## UPDATE / DELETE / REPLACE

Демонстрация на checks/update_delete.txt. UPDATE меняет price/rating in-place в индексе. DELETE убирает документ, MATCH его больше не видит. REPLACE перезаписывает документ целиком по id.

Отличие от PostgreSQL: в Manticore нет multi-statement транзакций ACID как в PG, изменения сразу попадают в индекс; в кластере возможна eventual consistency между репликами. В PG UPDATE/DELETE в транзакции можно откатить, блокировки строк стандартные.

## Сравнение ManticoreSearch и PostgreSQL

Те же товары частично залиты в pg_products (50k строк), GIN по tsvector. Замеры в checks/pg_vs_manticore.txt.

| Характеристика | ManticoreSearch | PostgreSQL (tsvector) |
|----------------|-----------------|------------------------|
| Время поиска (100K docs) | 18 мс на MATCH (checks/pg_vs_manticore.txt) | 178 мс на 50K с GIN |
| Релевантность (BM25 vs ts_rank) | BM25, встроенный WEIGHT() | ts_rank по частоте лексем, другая шкала |
| Морфология из коробки | stem_enru в DDL | нужен словарь/конфиг для ru, тут english |
| Фасетный поиск | FACET, GROUP BY из коробки | GROUP BY вручную, FACET нет |
| JSON-атрибуты | tags json + фильтры | jsonb + операторы, не связано с FTS |
| Транзакции | нет | да |
| Когда использовать | поиск по тексту, автодополнение, каталог | OLTP, связь с заказами, строгая консистентность |

На ноутбуке Manticore заметно быстрее PG на полнотексте, но для заказов и оплат все равно нужен PostgreSQL.
