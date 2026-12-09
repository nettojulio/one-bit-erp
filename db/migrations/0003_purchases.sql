CREATE TABLE erp.purchases (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    request_key uuid NOT NULL UNIQUE,
    payload_hash text NOT NULL,
    supplier_id bigint NOT NULL REFERENCES erp.suppliers(id),
    supplier_name text NOT NULL,
    ordered_on date NOT NULL,
    due_on date NOT NULL CHECK (due_on >= ordered_on),
    total numeric(14,2) NOT NULL CHECK (total > 0),
    status text NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT','RECEIVED','CANCELLED')),
    created_by bigint NOT NULL REFERENCES erp.users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    received_by bigint REFERENCES erp.users(id),
    received_at timestamptz,
    received_on date CHECK (received_on >= ordered_on),
    receipt_key uuid UNIQUE,
    cancelled_by bigint REFERENCES erp.users(id),
    cancelled_at timestamptz,
    cancel_reason text,
    cancel_key uuid UNIQUE,
    CHECK ((received_at IS NULL AND received_by IS NULL AND received_on IS NULL AND receipt_key IS NULL)
        OR (received_at IS NOT NULL AND received_by IS NOT NULL AND received_on IS NOT NULL AND receipt_key IS NOT NULL)),
    CHECK ((status='DRAFT' AND received_at IS NULL) OR (status='RECEIVED' AND received_at IS NOT NULL) OR status='CANCELLED'),
    CHECK ((status='CANCELLED' AND cancelled_at IS NOT NULL AND cancelled_by IS NOT NULL
             AND cancel_key IS NOT NULL AND cancel_reason IS NOT NULL AND length(btrim(cancel_reason)) > 0)
        OR (status<>'CANCELLED' AND cancelled_at IS NULL AND cancelled_by IS NULL AND cancel_key IS NULL AND cancel_reason IS NULL))
);
CREATE INDEX purchases_supplier_idx ON erp.purchases(supplier_id);
CREATE TABLE erp.purchase_items (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    purchase_id bigint NOT NULL REFERENCES erp.purchases(id),
    product_id bigint NOT NULL REFERENCES erp.products(id),
    location_id bigint NOT NULL REFERENCES erp.stock_locations(id),
    product_name text NOT NULL,
    product_sku text NOT NULL,
    location_name text NOT NULL,
    quantity integer NOT NULL CHECK (quantity > 0),
    unit_cost numeric(14,2) NOT NULL CHECK (unit_cost > 0),
    line_total numeric(14,2) GENERATED ALWAYS AS (quantity::numeric * unit_cost) STORED,
    UNIQUE(purchase_id, product_id, location_id),
    UNIQUE(id,product_id,location_id)
);
CREATE INDEX purchase_items_product_idx ON erp.purchase_items(product_id);
CREATE INDEX purchase_items_location_idx ON erp.purchase_items(location_id);

CREATE TABLE erp.stock_positions (
    product_id bigint NOT NULL REFERENCES erp.products(id),
    location_id bigint NOT NULL REFERENCES erp.stock_locations(id),
    quantity bigint NOT NULL DEFAULT 0 CHECK (quantity >= 0),
    reserved bigint NOT NULL DEFAULT 0 CHECK (reserved >= 0 AND reserved <= quantity),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(product_id,location_id)
);
CREATE TRIGGER stock_positions_updated BEFORE UPDATE ON erp.stock_positions
FOR EACH ROW EXECUTE FUNCTION erp.set_updated_at();

CREATE TABLE erp.stock_movements (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    product_id bigint NOT NULL,
    location_id bigint NOT NULL,
    purchase_item_id bigint NOT NULL REFERENCES erp.purchase_items(id),
    kind text NOT NULL CHECK (kind IN ('PURCHASE_IN','PURCHASE_REVERSAL')),
    quantity integer NOT NULL,
    reversal_of bigint UNIQUE REFERENCES erp.stock_movements(id),
    business_on date NOT NULL,
    created_by bigint NOT NULL REFERENCES erp.users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY(product_id,location_id) REFERENCES erp.stock_positions(product_id,location_id),
    FOREIGN KEY(purchase_item_id,product_id,location_id) REFERENCES erp.purchase_items(id,product_id,location_id),
    UNIQUE(purchase_item_id,kind),
    UNIQUE(id,purchase_item_id),
    FOREIGN KEY(reversal_of,purchase_item_id) REFERENCES erp.stock_movements(id,purchase_item_id),
    CHECK ((kind='PURCHASE_IN' AND quantity>0 AND reversal_of IS NULL)
        OR (kind='PURCHASE_REVERSAL' AND quantity<0 AND reversal_of IS NOT NULL))
);
CREATE INDEX stock_movements_position_idx ON erp.stock_movements(product_id,location_id,id);

-- Neste recorte, títulos têm origem em compra; vendas acrescentarão sua origem em outra migração.
CREATE TABLE erp.financial_titles (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    purchase_id bigint NOT NULL UNIQUE REFERENCES erp.purchases(id),
    kind text NOT NULL DEFAULT 'PAYABLE' CHECK (kind='PAYABLE'),
    amount numeric(14,2) NOT NULL CHECK (amount > 0),
    due_on date NOT NULL,
    status text NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','SETTLED','CANCELLED')),
    created_by bigint NOT NULL REFERENCES erp.users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    cancelled_at timestamptz,
    cancelled_by bigint REFERENCES erp.users(id),
    CHECK ((status='CANCELLED' AND cancelled_at IS NOT NULL AND cancelled_by IS NOT NULL)
        OR (status<>'CANCELLED' AND cancelled_at IS NULL AND cancelled_by IS NULL))
);
CREATE INDEX financial_titles_due_idx ON erp.financial_titles(status,due_on);
CREATE TABLE erp.purchase_events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    purchase_id bigint NOT NULL REFERENCES erp.purchases(id),
    operation_key uuid NOT NULL UNIQUE,
    action text NOT NULL CHECK (action IN ('CREATED','RECEIVED','CANCELLED')),
    reason text,
    actor_id bigint NOT NULL REFERENCES erp.users(id),
    business_on date NOT NULL,
    occurred_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE(purchase_id,action)
);

GRANT SELECT, INSERT ON erp.purchases, erp.purchase_items, erp.stock_positions,
    erp.stock_movements, erp.financial_titles, erp.purchase_events TO sit_erp_catalog;
GRANT UPDATE (status,received_by,received_at,received_on,receipt_key,
    cancelled_by,cancelled_at,cancel_reason,cancel_key) ON erp.purchases TO sit_erp_catalog;
GRANT UPDATE (quantity,reserved) ON erp.stock_positions TO sit_erp_catalog;
GRANT UPDATE (status,cancelled_by,cancelled_at) ON erp.financial_titles TO sit_erp_catalog;
GRANT USAGE ON SEQUENCE erp.purchases_id_seq, erp.purchase_items_id_seq,
    erp.stock_movements_id_seq, erp.financial_titles_id_seq, erp.purchase_events_id_seq TO sit_erp_catalog;
-- Sem exclusão de transações, alteração de itens ou edição de eventos/movimentos.
