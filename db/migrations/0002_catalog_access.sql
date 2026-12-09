-- Papel de grupo sem login: privilégios do recorte atual, sem administração.
CREATE ROLE sit_erp_catalog NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
GRANT USAGE ON SCHEMA erp TO sit_erp_catalog;
GRANT SELECT ON erp.users TO sit_erp_catalog;
GRANT INSERT (google_subject, email, name) ON erp.users TO sit_erp_catalog;
GRANT UPDATE (email, name) ON erp.users TO sit_erp_catalog;
GRANT SELECT, INSERT, DELETE ON erp.customers, erp.suppliers, erp.categories,
    erp.stock_locations, erp.products TO sit_erp_catalog;
GRANT UPDATE (name, email, phone, active) ON erp.customers, erp.suppliers TO sit_erp_catalog;
GRANT UPDATE (name, active) ON erp.categories, erp.stock_locations TO sit_erp_catalog;
GRANT UPDATE (sku, name, category_id, sale_price, minimum_stock, active)
    ON erp.products TO sit_erp_catalog;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA erp TO sit_erp_catalog;

CREATE TABLE erp.catalog_audit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    actor_id bigint NOT NULL REFERENCES erp.users(id),
    entity text NOT NULL CHECK (entity IN ('customers','suppliers','categories','stock_locations','products')),
    record_id bigint NOT NULL,
    action text NOT NULL CHECK (action IN ('create','update','delete')),
    before_data jsonb,
    after_data jsonb,
    occurred_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX catalog_audit_record_idx ON erp.catalog_audit(entity, record_id, occurred_at);
GRANT SELECT, INSERT ON erp.catalog_audit TO sit_erp_catalog;
GRANT USAGE ON SEQUENCE erp.catalog_audit_id_seq TO sit_erp_catalog;
-- Sem UPDATE/DELETE/TRUNCATE no histórico e sem acesso a sit_internal.
