DROP TABLE IF EXISTS orders_1nf CASCADE;

CREATE TABLE orders_1nf (
    order_id         INTEGER NOT NULL,
    order_date       DATE NOT NULL,
    customer_name    TEXT NOT NULL,
    customer_email   TEXT NOT NULL,
    customer_phone   TEXT NOT NULL,
    delivery_address TEXT NOT NULL,
    product_name     TEXT NOT NULL,
    product_price    NUMERIC NOT NULL,
    product_quantity INTEGER NOT NULL,
    total_amount     NUMERIC NOT NULL,
    status           TEXT NOT NULL
);

INSERT INTO orders_1nf (
    order_id, order_date, customer_name, customer_email, customer_phone,
    delivery_address, product_name, product_price, product_quantity,
    total_amount, status
)
SELECT
    r.order_id,
    r.order_date,
    r.customer_name,
    r.customer_email,
    r.customer_phone,
    r.delivery_address,
    trim(pn.name) AS product_name,
    trim(pp.price)::NUMERIC AS product_price,
    trim(pq.qty)::INTEGER AS product_quantity,
    r.total_amount,
    r.status
FROM orders_raw r
CROSS JOIN LATERAL unnest(string_to_array(r.product_names, ',')) WITH ORDINALITY AS pn(name, ord)
JOIN LATERAL unnest(string_to_array(r.product_prices, ',')) WITH ORDINALITY AS pp(price, ord)
    ON pn.ord = pp.ord
JOIN LATERAL unnest(string_to_array(r.product_quantities, ',')) WITH ORDINALITY AS pq(qty, ord)
    ON pn.ord = pq.ord;
