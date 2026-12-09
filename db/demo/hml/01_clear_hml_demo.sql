-- SCRIPT EXCLUSIVO PARA HOMOLOGAÇÃO: projeto Supabase erp-project.
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '60s';
SET LOCAL TIME ZONE 'America/Fortaleza';
DO $hml_demo$
BEGIN
    IF current_database() <> 'postgres' OR current_user <> 'postgres' THEN
        RAISE EXCEPTION 'HML: use a conexão administrativa postgres no database postgres do projeto erp-project.';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='sit_erp_hml_app' AND rolcanlogin
        AND NOT rolsuper AND NOT rolcreatedb AND NOT rolcreaterole AND NOT rolbypassrls)
        OR NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='sit_erp_hml_monitor' AND rolcanlogin) THEN
        RAISE EXCEPTION 'HML: marcadores de ambiente ausentes/incompatíveis; operação recusada.';
    END IF;
    IF to_regclass('sit_internal.schema_migrations') IS NULL THEN
        RAISE EXCEPTION 'HML: controle de migrações ausente.';
    END IF;
    IF EXISTS (
        SELECT 1 FROM (VALUES
            ('0001_catalog.sql','2059b49d9435a49ee993f0b70f8513387e2ae444ab59df182e07e6ce29d26353'),
            ('0002_catalog_access.sql','47ddb608e18c1a5ba961c896c74d7603ce0365428deb8ea61cd537eeff18c7c2'),
            ('0003_purchases.sql','15dac473728f6b60ac467a699014065a79b2fbe296056b46b4851b3de58b0009'),
            ('0004_sales.sql','6d74b1f5c8b9bbb9fd5cf3d154b3bb0350221962ec906b45d8f2dad7e5699063'),
            ('0005_assembly.sql','c08c463c54f246a40a5907ad684d12839043f7e9f6a6cd1321eaa2567c89cc1f'),
            ('0006_finance.sql','a4c7be7aa74ad95b312048e3864fb6cb43fea5c2be71791d314ee71c017cb781'),
            ('0007_inventory.sql','6d301e0c3b8d9f949b079c12c6c52399d21ad964420ceaae80d894381951abd0'),
            ('0008_access_governance.sql','5fa706eddc0878e0075358526829632b5d3e0b4ca31d13afb7e7a00c16eed12a')
        ) AS expected(version,checksum)
        LEFT JOIN sit_internal.schema_migrations actual USING(version)
        WHERE actual.checksum IS DISTINCT FROM expected.checksum
    ) OR (SELECT count(*) FROM sit_internal.schema_migrations) <> 8 THEN
        RAISE EXCEPTION 'HML: versões/checksums das oito migrações divergem.';
    END IF;
    IF to_regclass('erp.inventory_counts') IS NULL THEN
        RAISE EXCEPTION 'Aplique as migrações 0001 a 0008 antes deste script.';
    END IF;
    PERFORM pg_advisory_xact_lock(73510427);
    TRUNCATE TABLE
        erp.categories,
        erp.customers,
        erp.suppliers,
        erp.stock_locations,
        erp.products,
        erp.stock_positions,
        erp.purchases,
        erp.purchase_items,
        erp.purchase_events,
        erp.sales,
        erp.sale_items,
        erp.sale_events,
        erp.assembly_orders,
        erp.stock_reservations,
        erp.assembly_events,
        erp.inventory_counts,
        erp.stock_movements,
        erp.financial_titles,
        erp.settlements,
        erp.financial_events,
        erp.catalog_audit
    RESTART IDENTITY RESTRICT;
    RAISE NOTICE 'Dados comerciais removidos. Usuários, permissões e migrações preservados.';
END
$hml_demo$;
COMMIT;
