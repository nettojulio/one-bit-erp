-- Provisionamento técnico idempotente, separado das migrações comerciais.
-- Executar como administrador no banco escolhido; não inclui senha/login.
BEGIN;
SELECT pg_advisory_xact_lock(73510427);
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='sit_erp_monitor') THEN
        CREATE ROLE sit_erp_monitor NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
    END IF;
END $$;
CREATE SCHEMA IF NOT EXISTS sit_maintenance;
REVOKE ALL ON SCHEMA sit_maintenance FROM PUBLIC;
CREATE TABLE IF NOT EXISTS sit_maintenance.probe (
    id smallint PRIMARY KEY CHECK (id=1),
    purpose text NOT NULL
);
INSERT INTO sit_maintenance.probe(id,purpose) VALUES (1,'SIT ERP: verificação técnica de acesso') ON CONFLICT (id) DO NOTHING;
REVOKE ALL ON sit_maintenance.probe FROM PUBLIC;
GRANT USAGE ON SCHEMA sit_maintenance TO sit_erp_monitor;
GRANT SELECT ON sit_maintenance.probe TO sit_erp_monitor;
DO $$ BEGIN
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO sit_erp_monitor',current_database());
END $$;
COMMIT;
