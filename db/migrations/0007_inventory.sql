-- Contagem física imutável; ajuste e saldo confirmados na mesma transação.
ALTER TABLE erp.stock_positions ADD COLUMN revision bigint NOT NULL DEFAULT 0 CHECK (revision>=0);
CREATE FUNCTION erp.advance_stock_revision() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
    NEW.revision = OLD.revision + 1;
    RETURN NEW;
END;
$$;
REVOKE EXECUTE ON FUNCTION erp.advance_stock_revision() FROM PUBLIC;
CREATE TRIGGER stock_positions_revision BEFORE UPDATE ON erp.stock_positions
FOR EACH ROW EXECUTE FUNCTION erp.advance_stock_revision();

CREATE TABLE erp.inventory_counts (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    request_key uuid NOT NULL UNIQUE,
    payload_hash text NOT NULL,
    product_id bigint NOT NULL,
    location_id bigint NOT NULL,
    product_name text NOT NULL,
    product_sku text NOT NULL,
    location_name text NOT NULL,
    quantity_before bigint NOT NULL CHECK (quantity_before>=0),
    reserved_before bigint NOT NULL CHECK (reserved_before>=0 AND reserved_before<=quantity_before),
    counted_quantity bigint NOT NULL CHECK (counted_quantity>=reserved_before),
    delta bigint GENERATED ALWAYS AS (counted_quantity-quantity_before) STORED,
    revision_before bigint NOT NULL CHECK (revision_before>=0),
    reason text NOT NULL CHECK (length(btrim(reason)) BETWEEN 3 AND 500),
    corrects_id bigint CHECK (corrects_id<id),
    business_on date NOT NULL,
    created_by bigint NOT NULL REFERENCES erp.users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY(product_id,location_id) REFERENCES erp.stock_positions(product_id,location_id),
    UNIQUE(id,product_id,location_id),
    UNIQUE(id,product_id,location_id,delta),
    FOREIGN KEY(corrects_id,product_id,location_id) REFERENCES erp.inventory_counts(id,product_id,location_id)
);
CREATE INDEX inventory_counts_position_idx ON erp.inventory_counts(product_id,location_id,id DESC);
REVOKE ALL ON erp.inventory_counts FROM PUBLIC;
GRANT SELECT,INSERT ON erp.inventory_counts TO sit_erp_catalog;
GRANT USAGE ON SEQUENCE erp.inventory_counts_id_seq TO sit_erp_catalog;

ALTER TABLE erp.stock_movements ALTER COLUMN quantity TYPE bigint;
ALTER TABLE erp.stock_movements ADD COLUMN inventory_count_id bigint UNIQUE;
ALTER TABLE erp.stock_movements ADD CONSTRAINT stock_movements_inventory_origin_fk
    FOREIGN KEY(inventory_count_id,product_id,location_id,quantity)
    REFERENCES erp.inventory_counts(id,product_id,location_id,delta);
ALTER TABLE erp.stock_movements DROP CONSTRAINT stock_movements_origin_sign_check;
ALTER TABLE erp.stock_movements ADD CONSTRAINT stock_movements_origin_sign_check CHECK (
    (inventory_count_id IS NULL AND (
        (kind='PURCHASE_IN' AND purchase_item_id IS NOT NULL AND sale_item_id IS NULL AND quantity>0 AND reversal_of IS NULL)
        OR (kind='PURCHASE_REVERSAL' AND purchase_item_id IS NOT NULL AND sale_item_id IS NULL AND quantity<0 AND reversal_of IS NOT NULL)
        OR (kind IN ('SALE_OUT','ASSEMBLY_OUT') AND sale_item_id IS NOT NULL AND purchase_item_id IS NULL AND quantity<0 AND reversal_of IS NULL)
        OR (kind IN ('SALE_REVERSAL','ASSEMBLY_REVERSAL') AND sale_item_id IS NOT NULL AND purchase_item_id IS NULL AND quantity>0 AND reversal_of IS NOT NULL)
    ))
    OR (kind='INVENTORY_ADJUSTMENT' AND inventory_count_id IS NOT NULL AND purchase_item_id IS NULL
        AND sale_item_id IS NULL AND reversal_of IS NULL AND quantity<>0)
);
