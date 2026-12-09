ALTER TABLE erp.sales DROP CONSTRAINT sales_kind_check;
ALTER TABLE erp.sales ADD CONSTRAINT sales_kind_check CHECK (kind IN ('COMPONENTS','ASSEMBLY'));
ALTER TABLE erp.sales ADD COLUMN service_fee numeric(14,2) NOT NULL DEFAULT 0;
ALTER TABLE erp.sales ADD CONSTRAINT sales_service_fee_check CHECK (
    (kind='COMPONENTS' AND service_fee=0) OR (kind='ASSEMBLY' AND service_fee>0)
);

CREATE TABLE erp.assembly_orders (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sale_id bigint NOT NULL UNIQUE REFERENCES erp.sales(id),
    status text NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','IN_PROGRESS','COMPLETED','CANCELLED')),
    opened_on date NOT NULL,
    created_by bigint NOT NULL REFERENCES erp.users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    started_on date CHECK (started_on>=opened_on),
    started_by bigint REFERENCES erp.users(id),
    started_at timestamptz,
    start_key uuid UNIQUE,
    completed_on date CHECK (completed_on>=started_on),
    completed_by bigint REFERENCES erp.users(id),
    completed_at timestamptz,
    completion_notes text,
    complete_key uuid UNIQUE,
    cancelled_by bigint REFERENCES erp.users(id),
    cancelled_at timestamptz,
    cancel_reason text,
    cancel_key uuid UNIQUE,
    UNIQUE(id,sale_id),
    CHECK ((started_at IS NULL AND started_by IS NULL AND started_on IS NULL AND start_key IS NULL)
        OR (started_at IS NOT NULL AND started_by IS NOT NULL AND started_on IS NOT NULL AND start_key IS NOT NULL)),
    CHECK ((completed_at IS NULL AND completed_by IS NULL AND completed_on IS NULL AND complete_key IS NULL AND completion_notes IS NULL)
        OR (completed_at IS NOT NULL AND completed_by IS NOT NULL AND completed_on IS NOT NULL AND complete_key IS NOT NULL
             AND started_at IS NOT NULL AND completion_notes IS NOT NULL AND length(btrim(completion_notes))>=3)),
    CHECK ((status='OPEN' AND started_at IS NULL AND completed_at IS NULL)
        OR (status='IN_PROGRESS' AND started_at IS NOT NULL AND completed_at IS NULL)
        OR (status='COMPLETED' AND completed_at IS NOT NULL)
        OR status='CANCELLED'),
    CHECK ((status='CANCELLED' AND cancelled_at IS NOT NULL AND cancelled_by IS NOT NULL
            AND cancel_key IS NOT NULL AND cancel_reason IS NOT NULL AND length(btrim(cancel_reason))>=3)
        OR (status<>'CANCELLED' AND cancelled_at IS NULL AND cancelled_by IS NULL AND cancel_reason IS NULL AND cancel_key IS NULL))
);
ALTER TABLE erp.sale_items ADD UNIQUE(id,sale_id,product_id,location_id,quantity);
CREATE TABLE erp.stock_reservations (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    assembly_id bigint NOT NULL,
    sale_id bigint NOT NULL,
    sale_item_id bigint NOT NULL UNIQUE,
    product_id bigint NOT NULL,
    location_id bigint NOT NULL,
    quantity integer NOT NULL CHECK (quantity>0),
    status text NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','CONSUMED','RELEASED','RETURNED')),
    created_by bigint NOT NULL REFERENCES erp.users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_by bigint NOT NULL REFERENCES erp.users(id),
    updated_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY(assembly_id,sale_id) REFERENCES erp.assembly_orders(id,sale_id),
    FOREIGN KEY(sale_item_id,sale_id,product_id,location_id,quantity)
        REFERENCES erp.sale_items(id,sale_id,product_id,location_id,quantity),
    FOREIGN KEY(product_id,location_id) REFERENCES erp.stock_positions(product_id,location_id)
);
CREATE INDEX stock_reservations_position_idx ON erp.stock_reservations(product_id,location_id,status);
CREATE INDEX stock_reservations_assembly_idx ON erp.stock_reservations(assembly_id);
CREATE TABLE erp.assembly_events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    assembly_id bigint NOT NULL REFERENCES erp.assembly_orders(id),
    operation_key uuid NOT NULL UNIQUE,
    action text NOT NULL CHECK (action IN ('OPENED','STARTED','COMPLETED','CANCELLED')),
    notes text,
    actor_id bigint NOT NULL REFERENCES erp.users(id),
    business_on date NOT NULL,
    occurred_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE(assembly_id,action)
);

ALTER TABLE erp.stock_movements DROP CONSTRAINT stock_movements_origin_sign_check;
ALTER TABLE erp.stock_movements ADD CONSTRAINT stock_movements_origin_sign_check CHECK (
    (kind='PURCHASE_IN' AND purchase_item_id IS NOT NULL AND sale_item_id IS NULL AND quantity>0 AND reversal_of IS NULL)
    OR (kind='PURCHASE_REVERSAL' AND purchase_item_id IS NOT NULL AND sale_item_id IS NULL AND quantity<0 AND reversal_of IS NOT NULL)
    OR (kind IN ('SALE_OUT','ASSEMBLY_OUT') AND sale_item_id IS NOT NULL AND purchase_item_id IS NULL AND quantity<0 AND reversal_of IS NULL)
    OR (kind IN ('SALE_REVERSAL','ASSEMBLY_REVERSAL') AND sale_item_id IS NOT NULL AND purchase_item_id IS NULL AND quantity>0 AND reversal_of IS NOT NULL)
);

GRANT SELECT,INSERT ON erp.assembly_orders,erp.stock_reservations,erp.assembly_events TO sit_erp_catalog;
GRANT UPDATE (status,started_on,started_by,started_at,start_key,completed_on,completed_by,completed_at,completion_notes,complete_key,
    cancelled_by,cancelled_at,cancel_reason,cancel_key) ON erp.assembly_orders TO sit_erp_catalog;
GRANT UPDATE (status,updated_by,updated_at) ON erp.stock_reservations TO sit_erp_catalog;
GRANT USAGE ON SEQUENCE erp.assembly_orders_id_seq,erp.stock_reservations_id_seq,erp.assembly_events_id_seq TO sit_erp_catalog;
