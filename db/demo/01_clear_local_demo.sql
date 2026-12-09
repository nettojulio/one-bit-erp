-- SCRIPT EXCLUSIVO PARA LIMPEZA DO BANCO LOCAL (sit_erp).
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '60s';
SET LOCAL TIME ZONE 'America/Fortaleza';
DO $local_demo$
BEGIN
    IF current_database() <> 'sit_erp' AND current_database() !~ '^sit_test_[0-9a-f]{12}$' THEN
        RAISE EXCEPTION 'Script exclusivo do banco local sit_erp (ou banco temporário de testes). Conexão atual: %', current_database();
    END IF;
    IF current_user <> 'sit_admin' THEN
        RAISE EXCEPTION 'Use a conexão administrativa local sit_admin; nunca a credencial da aplicação.';
    END IF;
    IF to_regclass('erp.inventory_counts') IS NULL THEN
        RAISE EXCEPTION 'Aplique as migrações 0001 a 0007 antes deste script.';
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
$local_demo$;
COMMIT;
