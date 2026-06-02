CREATE INDEX idx_customers_email ON customers (email);

CREATE INDEX idx_customers_name_pattern ON customers (name);

CREATE INDEX idx_orders_status ON orders (status);

CREATE INDEX idx_order_items_product_id ON order_items (product_id);

CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE INDEX idx_customers_name_trgm ON customers USING gin (name gin_trgm_ops);
