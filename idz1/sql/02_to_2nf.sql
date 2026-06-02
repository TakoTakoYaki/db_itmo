DROP TABLE IF EXISTS order_items CASCADE;
DROP TABLE IF EXISTS orders CASCADE;
DROP TABLE IF EXISTS products CASCADE;
DROP TABLE IF EXISTS customers CASCADE;

CREATE TABLE customers (
    customer_id SERIAL PRIMARY KEY,
    name        TEXT NOT NULL,
    email       TEXT NOT NULL UNIQUE,
    phone       TEXT NOT NULL
);

CREATE TABLE products (
    product_id SERIAL PRIMARY KEY,
    name       TEXT NOT NULL UNIQUE,
    price      NUMERIC(12, 2) NOT NULL,
    stock      INTEGER NOT NULL DEFAULT 100
);

CREATE TABLE orders (
    order_id     INTEGER PRIMARY KEY,
    customer_id  INTEGER NOT NULL REFERENCES customers(customer_id),
    order_date   DATE NOT NULL,
    status       TEXT NOT NULL,
    total_amount NUMERIC(12, 2) NOT NULL,
    delivery_address TEXT NOT NULL
);

CREATE TABLE order_items (
    order_id       INTEGER NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
    product_id     INTEGER NOT NULL REFERENCES products(product_id),
    quantity       INTEGER NOT NULL CHECK (quantity > 0),
    price_at_order NUMERIC(12, 2) NOT NULL,
    PRIMARY KEY (order_id, product_id)
);

INSERT INTO customers (name, email, phone)
SELECT DISTINCT ON (customer_email)
    customer_name, customer_email, customer_phone
FROM orders_1nf
ORDER BY customer_email, order_id;

INSERT INTO products (name, price)
SELECT DISTINCT ON (product_name)
    product_name, product_price
FROM orders_1nf
ORDER BY product_name, order_id;

INSERT INTO orders (order_id, customer_id, order_date, status, total_amount, delivery_address)
SELECT DISTINCT
    o.order_id,
    c.customer_id,
    o.order_date,
    o.status,
    o.total_amount,
    o.delivery_address
FROM orders_1nf o
JOIN customers c ON c.email = o.customer_email;

INSERT INTO order_items (order_id, product_id, quantity, price_at_order)
SELECT
    o.order_id,
    p.product_id,
    o.product_quantity,
    o.product_price
FROM orders_1nf o
JOIN products p ON p.name = o.product_name;
