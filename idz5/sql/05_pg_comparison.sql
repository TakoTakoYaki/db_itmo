DROP TABLE IF EXISTS pg_products;

CREATE TABLE pg_products (
    id serial PRIMARY KEY,
    title text NOT NULL,
    description text NOT NULL,
    category text,
    brand text,
    price numeric(12,2),
    rating numeric(3,2)
);

ALTER TABLE pg_products ADD COLUMN tsv tsvector
    GENERATED ALWAYS AS (to_tsvector('english', title || ' ' || description)) STORED;

CREATE INDEX idx_pg_products_tsv ON pg_products USING GIN(tsv);

SELECT title, ts_rank(tsv, q) AS rank
FROM pg_products, to_tsquery('english', 'wireless & bluetooth & headphones') q
WHERE tsv @@ q
ORDER BY rank DESC
LIMIT 10;
