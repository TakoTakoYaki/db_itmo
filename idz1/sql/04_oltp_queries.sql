BEGIN;

WITH new_order AS (
    INSERT INTO orders (order_id, customer_id, address_id, order_date, status, total_amount)
    VALUES (
        (SELECT COALESCE(MAX(order_id), 0) + 1 FROM orders),
        1,
        1,
        CURRENT_DATE,
        'pending',
        0
    )
    RETURNING order_id
),
locked AS (
    SELECT p.product_id, p.price, p.stock
    FROM products p
    WHERE p.product_id = 1
    FOR UPDATE
),
item AS (
    INSERT INTO order_items (order_id, product_id, quantity, price_at_order)
    SELECT
        n.order_id,
        l.product_id,
        1,
        l.price
    FROM new_order n, locked l
    WHERE l.stock >= 1
    RETURNING order_id, quantity * price_at_order AS line_total
)
UPDATE orders o
SET total_amount = (SELECT SUM(line_total) FROM item)
FROM item
WHERE o.order_id = item.order_id;

UPDATE products SET stock = stock - 1 WHERE product_id = 1;

COMMIT;

UPDATE orders SET status = 'shipped' WHERE order_id = 1;

EXPLAIN ANALYZE
SELECT
    o.order_id,
    o.order_date,
    o.status,
    o.total_amount,
    c.name AS customer_name,
    c.email,
    p.name AS product_name,
    oi.quantity,
    oi.price_at_order
FROM orders o
JOIN customers c ON c.customer_id = o.customer_id
JOIN order_items oi ON oi.order_id = o.order_id
JOIN products p ON p.product_id = oi.product_id
WHERE o.order_id = 1;

EXPLAIN ANALYZE
SELECT
    p.name,
    SUM(oi.quantity) AS total_qty,
    SUM(oi.quantity * oi.price_at_order) AS revenue
FROM order_items oi
JOIN products p ON p.product_id = oi.product_id
GROUP BY p.name
ORDER BY revenue DESC
LIMIT 10;

EXPLAIN ANALYZE
SELECT customer_id, name, email
FROM customers
WHERE email = 'ivanov@example.com';

EXPLAIN ANALYZE
SELECT customer_id, name, email
FROM customers
WHERE name ILIKE '%Иванов%';
