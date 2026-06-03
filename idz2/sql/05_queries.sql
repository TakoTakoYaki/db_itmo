SELECT
    product_name,
    sum(line_total) AS revenue,
    sum(quantity) AS qty
FROM shop.orders_flat
GROUP BY product_name
ORDER BY revenue DESC
LIMIT 10;

SELECT
    toStartOfMonth(order_date) AS month,
    category,
    sum(line_total) AS revenue
FROM shop.orders_flat
GROUP BY month, category
ORDER BY month, category;

SELECT
    quantile(0.95)(order_total) AS p95,
    quantile(0.99)(order_total) AS p99
FROM (
    SELECT order_id, sum(line_total) AS order_total
    FROM shop.orders_flat
    GROUP BY order_id
);

SELECT
    customer_id,
    customer_name,
    customer_email
FROM shop.orders_flat
WHERE customer_email LIKE '%ivanov%'
LIMIT 20;

SELECT
    month,
    category,
    region,
    sum(total_revenue) AS revenue
FROM shop.monthly_sales
GROUP BY month, category, region
ORDER BY month, category, region
LIMIT 20;

SELECT
    toStartOfMonth(order_date) AS month,
    category,
    region,
    sum(line_total) AS revenue
FROM shop.orders_flat
GROUP BY month, category, region
ORDER BY month, category, region
LIMIT 20;
