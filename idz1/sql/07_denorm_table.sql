ALTER TABLE order_items ADD COLUMN product_name TEXT;

UPDATE order_items oi
SET product_name = p.name
FROM products p
WHERE p.product_id = oi.product_id;

ALTER TABLE order_items ALTER COLUMN product_name SET NOT NULL;

CREATE OR REPLACE FUNCTION sync_order_item_product_name()
RETURNS TRIGGER AS $$
BEGIN
    IF TG_OP = 'INSERT' OR NEW.product_id IS DISTINCT FROM OLD.product_id THEN
        SELECT name INTO NEW.product_name FROM products WHERE product_id = NEW.product_id;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_order_items_product_name
    BEFORE INSERT OR UPDATE OF product_id ON order_items
    FOR EACH ROW
    EXECUTE FUNCTION sync_order_item_product_name();

CREATE OR REPLACE FUNCTION sync_product_name_on_rename()
RETURNS TRIGGER AS $$
BEGIN
    IF NEW.name IS DISTINCT FROM OLD.name THEN
        UPDATE order_items SET product_name = NEW.name WHERE product_id = NEW.product_id;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_products_rename
    AFTER UPDATE OF name ON products
    FOR EACH ROW
    EXECUTE FUNCTION sync_product_name_on_rename();
