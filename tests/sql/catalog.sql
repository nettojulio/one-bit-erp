-- Fixtures isoladas: nenhuma linha deste teste deve persistir.
\set ON_ERROR_STOP on
BEGIN;
DO $$
DECLARE
    author_id bigint;
    cat_id bigint;
    product_id bigint;
BEGIN
    INSERT INTO erp.users(google_subject, email, name)
    VALUES ('test-catalog-only', 'catalog@example.invalid', 'Teste isolado') RETURNING id INTO author_id;
    INSERT INTO erp.categories(name, created_by)
    VALUES ('Categoria teste isolado', author_id) RETURNING id INTO cat_id;
    INSERT INTO erp.products(sku, name, category_id, sale_price, created_by)
    VALUES ('TEST-ISOLATED', 'Componente teste', cat_id, 123.45, author_id) RETURNING id INTO product_id;
    IF (SELECT sale_price FROM erp.products WHERE id = product_id) <> 123.45 THEN
        RAISE EXCEPTION 'Precisão monetária incorreta';
    END IF;
    BEGIN
        INSERT INTO erp.products(sku, name, category_id, sale_price, created_by)
        VALUES ('test-isolated', 'Duplicado', cat_id, 10, author_id);
        RAISE EXCEPTION 'SKU duplicado foi aceito';
    EXCEPTION WHEN unique_violation THEN NULL;
    END;
    BEGIN
        UPDATE erp.products SET sale_price = -1 WHERE id = product_id;
        RAISE EXCEPTION 'Preço negativo foi aceito';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    BEGIN
        DELETE FROM erp.categories WHERE id = cat_id;
        RAISE EXCEPTION 'Exclusão de categoria referenciada foi aceita';
    EXCEPTION WHEN foreign_key_violation THEN NULL;
    END;
    BEGIN
        INSERT INTO erp.customers(name, created_by) VALUES ('  ', author_id);
        RAISE EXCEPTION 'Nome vazio foi aceito';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    BEGIN
        INSERT INTO erp.users(google_subject, email, name)
        VALUES ('test-another-subject', 'CATALOG@EXAMPLE.INVALID', 'Duplicado');
        RAISE EXCEPTION 'Email duplicado foi aceito';
    EXCEPTION WHEN unique_violation THEN NULL;
    END;
    UPDATE erp.products SET updated_at = '2000-01-01' WHERE id = product_id;
    IF (SELECT updated_at FROM erp.products WHERE id = product_id) <> now() THEN
        RAISE EXCEPTION 'Timestamp de atualização não protegido pelo trigger';
    END IF;
    UPDATE erp.products SET active = false WHERE id = product_id;
    IF NOT EXISTS (SELECT 1 FROM erp.products WHERE id = product_id AND NOT active) THEN
        RAISE EXCEPTION 'Inativação não preservou registro';
    END IF;
END;
$$;
ROLLBACK;
SELECT NOT EXISTS(SELECT 1 FROM erp.users WHERE google_subject = 'test-catalog-only') AS fixtures_rolled_back;
