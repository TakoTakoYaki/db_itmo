CREATE TABLE categories (
    category_id SERIAL PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE
);

INSERT INTO categories (name) VALUES
    ('Компьютеры'),
    ('Периферия'),
    ('Аксессуары'),
    ('Аудио'),
    ('Накопители');

CREATE TABLE addresses (
    address_id  SERIAL PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(customer_id),
    address     TEXT NOT NULL,
    UNIQUE (customer_id, address)
);

INSERT INTO addresses (customer_id, address)
SELECT DISTINCT o.customer_id, o.delivery_address
FROM orders o;

CREATE TABLE products_3nf (
    product_id  INTEGER PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,
    category_id INTEGER NOT NULL REFERENCES categories(category_id),
    price       NUMERIC(12, 2) NOT NULL,
    stock       INTEGER NOT NULL DEFAULT 100
);

INSERT INTO products_3nf (product_id, name, category_id, price, stock)
SELECT
    p.product_id,
    p.name,
    CASE
        WHEN p.name IN ('Ноутбук', 'Монитор') THEN (SELECT category_id FROM categories WHERE name = 'Компьютеры')
        WHEN p.name = 'SSD 1TB' THEN (SELECT category_id FROM categories WHERE name = 'Накопители')
        WHEN p.name IN ('Мышь', 'Клавиатура', 'Webcam', 'USB-хаб') THEN (SELECT category_id FROM categories WHERE name = 'Периферия')
        WHEN p.name = 'Коврик' THEN (SELECT category_id FROM categories WHERE name = 'Аксессуары')
        WHEN p.name IN ('Наушники', 'Колонки') THEN (SELECT category_id FROM categories WHERE name = 'Аудио')
        ELSE (SELECT category_id FROM categories WHERE name = 'Аксессуары')
    END,
    p.price,
    p.stock
FROM products p;

CREATE TABLE orders_3nf (
    order_id     INTEGER PRIMARY KEY,
    customer_id  INTEGER NOT NULL REFERENCES customers(customer_id),
    address_id   INTEGER NOT NULL REFERENCES addresses(address_id),
    order_date   DATE NOT NULL,
    status       TEXT NOT NULL,
    total_amount NUMERIC(12, 2) NOT NULL
);

INSERT INTO orders_3nf (order_id, customer_id, address_id, order_date, status, total_amount)
SELECT
    o.order_id,
    o.customer_id,
    a.address_id,
    o.order_date,
    o.status,
    o.total_amount
FROM orders o
JOIN addresses a ON a.customer_id = o.customer_id AND a.address = o.delivery_address;

ALTER TABLE order_items DROP CONSTRAINT order_items_product_id_fkey;
ALTER TABLE order_items DROP CONSTRAINT order_items_order_id_fkey;

DROP TABLE orders;
DROP TABLE products;

ALTER TABLE products_3nf RENAME TO products;
ALTER TABLE orders_3nf RENAME TO orders;

ALTER TABLE order_items
    ADD CONSTRAINT order_items_order_id_fkey
        FOREIGN KEY (order_id) REFERENCES orders(order_id) ON DELETE CASCADE,
    ADD CONSTRAINT order_items_product_id_fkey
        FOREIGN KEY (product_id) REFERENCES products(product_id);
