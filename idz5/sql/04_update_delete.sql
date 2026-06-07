SELECT id, title, price, rating FROM products WHERE MATCH('demo marker update') LIMIT 1;

UPDATE products SET price = 49999.0, rating = 4.9 WHERE id = 0;
SELECT id, title, price, rating FROM products WHERE id = 0;

DELETE FROM products WHERE id = 0;
SELECT COUNT(*) FROM products WHERE id = 0;
SELECT id, title FROM products WHERE MATCH('demo marker update') LIMIT 5;

REPLACE INTO products (id, title, description, category, brand, price, rating, reviews_count, in_stock, tags, created_at)
VALUES (0, 'replaced title', 'replaced description demo marker replace', 'electronics', 'DemoBrand', 12345.0, 5.0, 1, 1, '{"color":"red"}', 1700000000);
SELECT id, title, price FROM products WHERE id = 0;
