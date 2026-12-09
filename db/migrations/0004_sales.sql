CREATE TABLE erp.sales (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    request_key uuid NOT NULL UNIQUE,
    payload_hash text NOT NULL,
    customer_id bigint NOT NULL REFERENCES erp.customers(id),
    customer_name text NOT NULL,
    kind text NOT NULL DEFAULT 'COMPONENTS' CHECK (kind='COMPONENTS'),
    quoted_on date NOT NULL,
    due_on date NOT NULL CHECK (due_on >= quoted_on),
    total numeric(14,2) NOT NULL CHECK (total > 0),
    status text NOT NULL DEFAULT 'QUOTE' CHECK (status IN ('QUOTE','CONFIRMED','DELIVERED','CANCELLED')),
    created_by bigint NOT NULL REFERENCES erp.users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    confirmed_by bigint REFERENCES erp.users(id),
    confirmed_at timestamptz,
    confirmed_on date CHECK (confirmed_on >= quoted_on),
    confirmation_key uuid UNIQUE,
    delivered_by bigint REFERENCES erp.users(id),
    delivered_at timestamptz,
    delivered_on date CHECK (delivered_on >= confirmed_on),
    delivery_key uuid UNIQUE,
    cancelled_by bigint REFERENCES erp.users(id),
    cancelled_at timestamptz,
    cancel_reason text,
    cancel_key uuid UNIQUE,
    CHECK ((confirmed_at IS NULL AND confirmed_by IS NULL AND confirmed_on IS NULL AND confirmation_key IS NULL)
        OR (confirmed_at IS NOT NULL AND confirmed_by IS NOT NULL AND confirmed_on IS NOT NULL AND confirmation_key IS NOT NULL)),
    CHECK ((delivered_at IS NULL AND delivered_by IS NULL AND delivered_on IS NULL AND delivery_key IS NULL)
        OR (delivered_at IS NOT NULL AND delivered_by IS NOT NULL AND delivered_on IS NOT NULL AND delivery_key IS NOT NULL)),
    CHECK ((status='QUOTE' AND confirmed_at IS NULL AND delivered_at IS NULL)
        OR (status='CONFIRMED' AND confirmed_at IS NOT NULL AND delivered_at IS NULL)
        OR (status='DELIVERED' AND confirmed_at IS NOT NULL AND delivered_at IS NOT NULL)
        OR (status='CANCELLED' AND delivered_at IS NULL)),
    CHECK ((status='CANCELLED' AND cancelled_at IS NOT NULL AND cancelled_by IS NOT NULL
            AND cancel_key IS NOT NULL AND cancel_reason IS NOT NULL AND length(btrim(cancel_reason))>0)
        OR (status<>'CANCELLED' AND cancelled_at IS NULL AND cancelled_by IS NULL AND cancel_key IS NULL AND cancel_reason IS NULL))
);
CREATE INDEX sales_customer_idx ON erp.sales(customer_id);
CREATE TABLE erp.sale_items (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sale_id bigint NOT NULL REFERENCES erp.sales(id),
    product_id bigint NOT NULL REFERENCES erp.products(id),
    location_id bigint NOT NULL REFERENCES erp.stock_locations(id),
    product_name text NOT NULL,
    product_sku text NOT NULL,
    location_name text NOT NULL,
    quantity integer NOT NULL CHECK (quantity>0),
    unit_price numeric(14,2) NOT NULL CHECK (unit_price>0),
    line_total numeric(14,2) GENERATED ALWAYS AS (quantity::numeric * unit_price) STORED,
    UNIQUE(sale_id,product_id,location_id),
    UNIQUE(id,product_id,location_id)
);
CREATE INDEX sale_items_product_idx ON erp.sale_items(product_id);
CREATE INDEX sale_items_location_idx ON erp.sale_items(location_id);
CREATE TABLE erp.sale_events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sale_id bigint NOT NULL REFERENCES erp.sales(id),
    operation_key uuid NOT NULL UNIQUE,
    action text NOT NULL CHECK (action IN ('CREATED','CONFIRMED','DELIVERED','CANCELLED')),
    reason text,
    actor_id bigint NOT NULL REFERENCES erp.users(id),
    business_on date NOT NULL,
    occurred_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE(sale_id,action)
);

ALTER TABLE erp.financial_titles ALTER COLUMN purchase_id DROP NOT NULL;
ALTER TABLE erp.financial_titles ADD COLUMN sale_id bigint UNIQUE REFERENCES erp.sales(id);
ALTER TABLE erp.financial_titles DROP CONSTRAINT financial_titles_kind_check;
ALTER TABLE erp.financial_titles ADD CONSTRAINT financial_titles_origin_check CHECK (
    (kind='PAYABLE' AND purchase_id IS NOT NULL AND sale_id IS NULL)
    OR (kind='RECEIVABLE' AND sale_id IS NOT NULL AND purchase_id IS NULL)
);

ALTER TABLE erp.stock_movements ALTER COLUMN purchase_item_id DROP NOT NULL;
ALTER TABLE erp.stock_movements ADD COLUMN sale_item_id bigint REFERENCES erp.sale_items(id);
ALTER TABLE erp.stock_movements DROP CONSTRAINT stock_movements_kind_check;
ALTER TABLE erp.stock_movements DROP CONSTRAINT stock_movements_check;
ALTER TABLE erp.stock_movements ADD CONSTRAINT stock_movements_origin_sign_check CHECK (
    (kind='PURCHASE_IN' AND purchase_item_id IS NOT NULL AND sale_item_id IS NULL AND quantity>0 AND reversal_of IS NULL)
    OR (kind='PURCHASE_REVERSAL' AND purchase_item_id IS NOT NULL AND sale_item_id IS NULL AND quantity<0 AND reversal_of IS NOT NULL)
    OR (kind='SALE_OUT' AND sale_item_id IS NOT NULL AND purchase_item_id IS NULL AND quantity<0 AND reversal_of IS NULL)
    OR (kind='SALE_REVERSAL' AND sale_item_id IS NOT NULL AND purchase_item_id IS NULL AND quantity>0 AND reversal_of IS NOT NULL)
);
ALTER TABLE erp.stock_movements ADD UNIQUE(sale_item_id,kind);
ALTER TABLE erp.stock_movements ADD UNIQUE(id,sale_item_id);
ALTER TABLE erp.stock_movements ADD FOREIGN KEY(sale_item_id,product_id,location_id)
    REFERENCES erp.sale_items(id,product_id,location_id);
ALTER TABLE erp.stock_movements ADD FOREIGN KEY(reversal_of,sale_item_id)
    REFERENCES erp.stock_movements(id,sale_item_id);

GRANT SELECT,INSERT ON erp.sales,erp.sale_items,erp.sale_events TO sit_erp_catalog;
GRANT UPDATE (status,confirmed_by,confirmed_at,confirmed_on,confirmation_key,
    delivered_by,delivered_at,delivered_on,delivery_key,
    cancelled_by,cancelled_at,cancel_reason,cancel_key) ON erp.sales TO sit_erp_catalog;
GRANT USAGE ON SEQUENCE erp.sales_id_seq,erp.sale_items_id_seq,erp.sale_events_id_seq TO sit_erp_catalog;
