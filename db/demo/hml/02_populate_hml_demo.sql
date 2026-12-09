-- SCRIPT EXCLUSIVO PARA HOMOLOGAÇÃO: projeto Supabase erp-project.
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '60s';
SET LOCAL TIME ZONE 'America/Fortaleza';

DO $hml_demo$
DECLARE
    demo_actor bigint;
    demo_table text;
    row_count bigint;
    next_identifier bigint;
    sequence_name text;
    day_shift integer := (CURRENT_TIMESTAMP AT TIME ZONE 'America/Fortaleza')::date - DATE '2026-12-02';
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

    LOCK TABLE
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
    IN ACCESS EXCLUSIVE MODE;
    FOREACH demo_table IN ARRAY ARRAY['categories','customers','suppliers','stock_locations','products','stock_positions','purchases','purchase_items','purchase_events','sales','sale_items','sale_events','assembly_orders','stock_reservations','assembly_events','inventory_counts','stock_movements','financial_titles','settlements','financial_events','catalog_audit'] LOOP
        EXECUTE format('SELECT count(*) FROM erp.%I',demo_table) INTO row_count;
        IF row_count <> 0 THEN RAISE EXCEPTION 'A tabela erp.% contém dados. Execute primeiro 01_clear_hml_demo.sql.',demo_table; END IF;
    END LOOP;
    INSERT INTO erp.users(google_subject,email,name) VALUES ('hml-demo-v1','hml-demo@example.invalid','Demonstração HML · dados fictícios') ON CONFLICT (google_subject) DO NOTHING;
    SELECT id INTO demo_actor FROM erp.users WHERE google_subject='hml-demo-v1' AND email='hml-demo@example.invalid' AND active;
    IF demo_actor IS NULL THEN RAISE EXCEPTION 'Autor técnico conflitante/inativo. Não será alterado nem reativado automaticamente.'; END IF;

    -- categories: 7 registros fictícios.
    INSERT INTO erp.categories (id,name,active,created_at,updated_at,created_by) OVERRIDING SYSTEM VALUE VALUES
        (1,'Demo · Processadores',true,'2026-12-02 14:46:05.854785+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:05.854785+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (2,'Demo · Placas-mãe',true,'2026-12-02 14:46:05.879190+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:05.879190+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (3,'Demo · Memórias',true,'2026-12-02 14:46:05.901172+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:05.901172+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (4,'Demo · Armazenamento',true,'2026-12-02 14:46:05.918563+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:05.918563+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (5,'Demo · Energia e gabinetes',true,'2026-12-02 14:46:05.936120+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:05.936120+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (6,'Demo · Periféricos',true,'2026-12-02 14:46:05.953725+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:05.953725+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (7,'Demo · Arquivado · categories',false,'2026-12-02 14:46:06.566938+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.566938+00:00'::timestamptz + day_shift * interval '1 day',demo_actor);

    -- customers: 7 registros fictícios.
    INSERT INTO erp.customers (id,name,email,phone,active,created_at,updated_at,created_by) OVERRIDING SYSTEM VALUE VALUES
        (1,'Demo · Ana Costa','cliente0@example.invalid',NULL,true,'2026-12-02 14:46:05.974583+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:05.974583+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (2,'Demo · Bruno Lima','cliente1@example.invalid',NULL,true,'2026-12-02 14:46:05.999500+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:05.999500+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (3,'Demo · Carla Souza','cliente2@example.invalid',NULL,true,'2026-12-02 14:46:06.023109+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.023109+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (4,'Demo · Daniel Alves','cliente3@example.invalid',NULL,true,'2026-12-02 14:46:06.045969+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.045969+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (5,'Demo · Escola Horizonte','cliente4@example.invalid',NULL,true,'2026-12-02 14:46:06.066223+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.066223+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (6,'Demo · Oficina Digital','cliente5@example.invalid',NULL,true,'2026-12-02 14:46:06.084485+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.084485+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (7,'Demo · Arquivado · customers',NULL,NULL,false,'2026-12-02 14:46:06.519110+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.519110+00:00'::timestamptz + day_shift * interval '1 day',demo_actor);

    -- suppliers: 5 registros fictícios.
    INSERT INTO erp.suppliers (id,name,email,phone,active,created_at,updated_at,created_by) OVERRIDING SYSTEM VALUE VALUES
        (1,'Demo · Atlas Componentes','fornecedor0@example.invalid',NULL,true,'2026-12-02 14:46:06.102545+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.102545+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (2,'Demo · Aurora Distribuidora','fornecedor1@example.invalid',NULL,true,'2026-12-02 14:46:06.121120+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.121120+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (3,'Demo · Norte Periféricos','fornecedor2@example.invalid',NULL,true,'2026-12-02 14:46:06.141456+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.141456+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (4,'Demo · Horizonte Tecnologia','fornecedor3@example.invalid',NULL,true,'2026-12-02 14:46:06.165736+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.165736+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (5,'Demo · Arquivado · suppliers',NULL,NULL,false,'2026-12-02 14:46:06.543472+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.543472+00:00'::timestamptz + day_shift * interval '1 day',demo_actor);

    -- stock_locations: 4 registros fictícios.
    INSERT INTO erp.stock_locations (id,name,active,created_at,updated_at,created_by) OVERRIDING SYSTEM VALUE VALUES
        (1,'Demo · Almoxarifado A',true,'2026-12-02 14:46:06.190167+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.190167+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (2,'Demo · Vitrine B',true,'2026-12-02 14:46:06.214187+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.214187+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (3,'Demo · Bancada técnica',true,'2026-12-02 14:46:06.237092+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.237092+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (4,'Demo · Arquivado · stock_locations',false,'2026-12-02 14:46:06.588254+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.588254+00:00'::timestamptz + day_shift * interval '1 day',demo_actor);

    -- products: 13 registros fictícios.
    INSERT INTO erp.products (id,sku,name,category_id,sale_price,minimum_stock,active,created_at,updated_at,created_by) OVERRIDING SYSTEM VALUE VALUES
        (1,'DEMO-CPU-01','Demo · Processador 6 núcleos',1,899.90,5,true,'2026-12-02 14:46:06.253869+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.253869+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (2,'DEMO-MB-01','Demo · Placa-mãe AM4',2,649.90,5,true,'2026-12-02 14:46:06.275611+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.275611+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (3,'DEMO-RAM-16','Demo · Memória RAM 16 GB',3,279.90,5,true,'2026-12-02 14:46:06.298402+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.298402+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (4,'DEMO-SSD-1T','Demo · SSD NVMe 1 TB',4,449.90,5,true,'2026-12-02 14:46:06.319803+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.319803+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (5,'DEMO-PSU-650','Demo · Fonte 650 W',5,399.90,5,true,'2026-12-02 14:46:06.344465+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.344465+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (6,'DEMO-CASE-01','Demo · Gabinete ATX',5,299.90,5,true,'2026-12-02 14:46:06.369705+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.369705+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (7,'DEMO-MOUSE-01','Demo · Mouse óptico',6,69.90,5,true,'2026-12-02 14:46:06.393721+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.393721+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (8,'DEMO-KEY-01','Demo · Teclado mecânico',6,229.90,5,true,'2026-12-02 14:46:06.415157+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.415157+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (9,'DEMO-MON-24','Demo · Monitor 24 polegadas',6,799.90,5,true,'2026-12-02 14:46:06.433847+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.433847+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (10,'DEMO-GPU-08','Demo · Placa de vídeo 8 GB',2,1799.90,5,true,'2026-12-02 14:46:06.452788+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.452788+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (11,'DEMO-COOL-01','Demo · Cooler para processador',5,139.90,5,true,'2026-12-02 14:46:06.471222+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.471222+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (12,'DEMO-USB-64','Demo · Pendrive 64 GB',4,49.90,5,true,'2026-12-02 14:46:06.494187+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.494187+00:00'::timestamptz + day_shift * interval '1 day',demo_actor),
        (13,'DEMO-OLD-01','Demo · Adaptador antigo',6,19.90,0,false,'2026-12-02 14:46:06.605976+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:06.605976+00:00'::timestamptz + day_shift * interval '1 day',demo_actor);

    -- stock_positions: 29 registros fictícios.
    INSERT INTO erp.stock_positions (product_id,location_id,quantity,reserved,updated_at,revision) VALUES
        (1,1,26,1,'2026-12-02 14:46:08.884523+00:00'::timestamptz + day_shift * interval '1 day',15),
        (1,2,8,0,'2026-12-02 14:46:06.731194+00:00'::timestamptz + day_shift * interval '1 day',1),
        (1,3,6,0,'2026-12-02 14:46:06.810988+00:00'::timestamptz + day_shift * interval '1 day',1),
        (2,1,27,1,'2026-12-02 14:46:08.727441+00:00'::timestamptz + day_shift * interval '1 day',13),
        (2,2,8,0,'2026-12-02 14:46:06.731194+00:00'::timestamptz + day_shift * interval '1 day',1),
        (2,3,6,0,'2026-12-02 14:46:06.810988+00:00'::timestamptz + day_shift * interval '1 day',1),
        (3,1,27,1,'2026-12-02 14:46:08.727441+00:00'::timestamptz + day_shift * interval '1 day',13),
        (3,2,8,0,'2026-12-02 14:46:06.731194+00:00'::timestamptz + day_shift * interval '1 day',1),
        (3,3,6,0,'2026-12-02 14:46:06.810988+00:00'::timestamptz + day_shift * interval '1 day',1),
        (4,1,26,1,'2026-12-02 14:46:08.727441+00:00'::timestamptz + day_shift * interval '1 day',14),
        (4,2,12,0,'2026-12-02 14:46:07.029399+00:00'::timestamptz + day_shift * interval '1 day',2),
        (4,3,6,0,'2026-12-02 14:46:06.810988+00:00'::timestamptz + day_shift * interval '1 day',1),
        (5,1,27,1,'2026-12-02 14:46:08.727441+00:00'::timestamptz + day_shift * interval '1 day',13),
        (5,2,8,0,'2026-12-02 14:46:06.731194+00:00'::timestamptz + day_shift * interval '1 day',1),
        (6,1,27,1,'2026-12-02 14:46:08.727441+00:00'::timestamptz + day_shift * interval '1 day',13),
        (6,2,8,0,'2026-12-02 14:46:06.731194+00:00'::timestamptz + day_shift * interval '1 day',1),
        (7,1,32,0,'2026-12-02 14:46:07.552898+00:00'::timestamptz + day_shift * interval '1 day',3),
        (7,2,9,0,'2026-12-02 14:46:08.842896+00:00'::timestamptz + day_shift * interval '1 day',3),
        (7,3,12,0,'2026-12-02 14:46:08.986960+00:00'::timestamptz + day_shift * interval '1 day',1),
        (8,1,33,0,'2026-12-02 14:46:07.610200+00:00'::timestamptz + day_shift * interval '1 day',3),
        (8,2,8,0,'2026-12-02 14:46:06.731194+00:00'::timestamptz + day_shift * interval '1 day',1),
        (9,1,30,0,'2026-12-02 14:46:06.653934+00:00'::timestamptz + day_shift * interval '1 day',1),
        (9,2,8,0,'2026-12-02 14:46:06.731194+00:00'::timestamptz + day_shift * interval '1 day',1),
        (10,1,30,0,'2026-12-02 14:46:06.653934+00:00'::timestamptz + day_shift * interval '1 day',1),
        (10,2,8,0,'2026-12-02 14:46:06.731194+00:00'::timestamptz + day_shift * interval '1 day',1),
        (11,1,30,0,'2026-12-02 14:46:06.653934+00:00'::timestamptz + day_shift * interval '1 day',1),
        (11,2,8,0,'2026-12-02 14:46:06.731194+00:00'::timestamptz + day_shift * interval '1 day',1),
        (12,1,33,0,'2026-12-02 14:46:08.935134+00:00'::timestamptz + day_shift * interval '1 day',5),
        (12,2,8,0,'2026-12-02 14:46:07.176131+00:00'::timestamptz + day_shift * interval '1 day',3);

    -- purchases: 10 registros fictícios.
    INSERT INTO erp.purchases (id,request_key,payload_hash,supplier_id,supplier_name,ordered_on,due_on,total,status,created_by,created_at,received_by,received_at,received_on,receipt_key,cancelled_by,cancelled_at,cancel_reason,cancel_key) OVERRIDING SYSTEM VALUE VALUES
        (1,'eef8e419e3855ba681fc3197beb68a95'::uuid,'6ace6aa94d1409223280518300bce795d4a90e931a778a173eae06e5c80b61cc',1,'Demo · Atlas Componentes','2026-11-20'::date + day_shift,'2026-12-17'::date + day_shift,120660.00,'RECEIVED',demo_actor,'2026-12-02 14:46:06.624621+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:06.653934+00:00'::timestamptz + day_shift * interval '1 day','2026-11-22'::date + day_shift,'971b9334786951d89e1b7ae1d65f88f2'::uuid,NULL,NULL,NULL,NULL),
        (2,'29c4fae5697452928deb4171f98ab53b'::uuid,'e6e15c29c1195f3142187b157f35adcf1448942a0d0ac163843b4e568e10488f',2,'Demo · Aurora Distribuidora','2026-11-20'::date + day_shift,'2026-12-01'::date + day_shift,32176.00,'RECEIVED',demo_actor,'2026-12-02 14:46:06.698018+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:06.731194+00:00'::timestamptz + day_shift * interval '1 day','2026-11-22'::date + day_shift,'3770fde977a15794bac5b81c7c878ddc'::uuid,NULL,NULL,NULL,NULL),
        (3,'548ced076ab156d79ba7a7b132064c01'::uuid,'76a07b92fa806ea5f3177d95533e5341dadbef64c7ea39d948df6c8fa8e7dc96',4,'Demo · Horizonte Tecnologia','2026-11-20'::date + day_shift,'2026-12-12'::date + day_shift,9120.00,'RECEIVED',demo_actor,'2026-12-02 14:46:06.781194+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:06.810988+00:00'::timestamptz + day_shift * interval '1 day','2026-11-22'::date + day_shift,'3a252be88a425e109a542ca8a616acf6'::uuid,NULL,NULL,NULL,NULL),
        (4,'e0096a46ae20535da3b823320fd73a85'::uuid,'f0f346c9bd34bfb0d303df1a8d7dbb580114db13d9c20eaba3714724e561c769',3,'Demo · Norte Periféricos','2026-11-20'::date + day_shift,'2026-11-29'::date + day_shift,90.00,'RECEIVED',demo_actor,'2026-12-02 14:46:06.845304+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:06.867360+00:00'::timestamptz + day_shift * interval '1 day','2026-11-22'::date + day_shift,'a10a7055b6675398842dc7a06cd24b67'::uuid,NULL,NULL,NULL,NULL),
        (5,'16e0c3daabea5246937fe5e44353bb22'::uuid,'901516fbef46c2227683202242b686d1ad2535c04eec1ca24c02442aca9e9e0b',3,'Demo · Norte Periféricos','2026-11-20'::date + day_shift,'2026-12-02'::date + day_shift,520.00,'RECEIVED',demo_actor,'2026-12-02 14:46:06.892885+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:06.915158+00:00'::timestamptz + day_shift * interval '1 day','2026-11-22'::date + day_shift,'f490bbc75be952b78e34f74a49d16e66'::uuid,NULL,NULL,NULL,NULL),
        (6,'13612e868be0573cb9db7ef293b0c51d'::uuid,'4c55b6fc6d66b7acb7e25114df1fcf8179d22a20a3038fc574fad8a7575f0973',1,'Demo · Atlas Componentes','2026-11-20'::date + day_shift,'2026-12-02'::date + day_shift,88.00,'RECEIVED',demo_actor,'2026-12-02 14:46:06.943399+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:06.971493+00:00'::timestamptz + day_shift * interval '1 day','2026-11-22'::date + day_shift,'bd8746afef375af0a57cdd33d6462c95'::uuid,NULL,NULL,NULL,NULL),
        (7,'ce8e083c51cf505682cca18854a0c9fe'::uuid,'961535235d7aee27d04525c556444948aa73539c33c681806f5a74b9a30067d0',2,'Demo · Aurora Distribuidora','2026-11-20'::date + day_shift,'2026-12-16'::date + day_shift,1120.00,'RECEIVED',demo_actor,'2026-12-02 14:46:07.001992+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:07.029399+00:00'::timestamptz + day_shift * interval '1 day','2026-11-22'::date + day_shift,'4d6123f60b5652b490f7bd8abd0d71c1'::uuid,NULL,NULL,NULL,NULL),
        (8,'ca832b335ef75776aa8dd5c99a6f0f23'::uuid,'ba5d0aa0960742ab65b59a8e8e3150bc77a9970e96ad7c72382482e9526a3f58',1,'Demo · Atlas Componentes','2026-11-20'::date + day_shift,'2026-12-12'::date + day_shift,1060.00,'DRAFT',demo_actor,'2026-12-02 14:46:07.058028+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL),
        (9,'cba5bf2ad18a53119e14ace35b5a9e84'::uuid,'fc8cabfb1507014ec6686328783e73fd77939c6fd150dd4427e809b68cb703a4',1,'Demo · Atlas Componentes','2026-11-20'::date + day_shift,'2026-12-12'::date + day_shift,44.00,'CANCELLED',demo_actor,'2026-12-02 14:46:07.080467+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL,NULL,NULL,demo_actor,'2026-12-02 14:46:07.101310+00:00'::timestamptz + day_shift * interval '1 day','Demonstração: pedido cancelado e histórico preservado','2bb3ec46f4785015a7c998eedee61efa'::uuid),
        (10,'3d377c8638ea531ba31cc87a5ac79c0c'::uuid,'6765edc8b6757f2f30db49aaf96a293d68fedd1cab57c7804f98978290528d7f',1,'Demo · Atlas Componentes','2026-11-20'::date + day_shift,'2026-12-12'::date + day_shift,44.00,'CANCELLED',demo_actor,'2026-12-02 14:46:07.120709+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:07.145731+00:00'::timestamptz + day_shift * interval '1 day','2026-11-22'::date + day_shift,'ff4ff7db42b75a90800e6b3b789a513c'::uuid,demo_actor,'2026-12-02 14:46:07.176131+00:00'::timestamptz + day_shift * interval '1 day','Demonstração: pedido cancelado e histórico preservado','2bf505e2ae895701a7a21cab0caefcde'::uuid);

    -- purchase_items: 35 registros fictícios.
    INSERT INTO erp.purchase_items (id,purchase_id,product_id,location_id,product_name,product_sku,location_name,quantity,unit_cost) OVERRIDING SYSTEM VALUE VALUES
        (1,1,1,1,'Demo · Processador 6 núcleos','DEMO-CPU-01','Demo · Almoxarifado A',30,640.00),
        (2,1,2,1,'Demo · Placa-mãe AM4','DEMO-MB-01','Demo · Almoxarifado A',30,430.00),
        (3,1,3,1,'Demo · Memória RAM 16 GB','DEMO-RAM-16','Demo · Almoxarifado A',30,170.00),
        (4,1,4,1,'Demo · SSD NVMe 1 TB','DEMO-SSD-1T','Demo · Almoxarifado A',30,280.00),
        (5,1,5,1,'Demo · Fonte 650 W','DEMO-PSU-650','Demo · Almoxarifado A',30,250.00),
        (6,1,6,1,'Demo · Gabinete ATX','DEMO-CASE-01','Demo · Almoxarifado A',30,180.00),
        (7,1,7,1,'Demo · Mouse óptico','DEMO-MOUSE-01','Demo · Almoxarifado A',30,30.00),
        (8,1,8,1,'Demo · Teclado mecânico','DEMO-KEY-01','Demo · Almoxarifado A',30,130.00),
        (9,1,9,1,'Demo · Monitor 24 polegadas','DEMO-MON-24','Demo · Almoxarifado A',30,530.00),
        (10,1,10,1,'Demo · Placa de vídeo 8 GB','DEMO-GPU-08','Demo · Almoxarifado A',30,1290.00),
        (11,1,11,1,'Demo · Cooler para processador','DEMO-COOL-01','Demo · Almoxarifado A',30,70.00),
        (12,1,12,1,'Demo · Pendrive 64 GB','DEMO-USB-64','Demo · Almoxarifado A',30,22.00),
        (13,2,1,2,'Demo · Processador 6 núcleos','DEMO-CPU-01','Demo · Vitrine B',8,640.00),
        (14,2,2,2,'Demo · Placa-mãe AM4','DEMO-MB-01','Demo · Vitrine B',8,430.00),
        (15,2,3,2,'Demo · Memória RAM 16 GB','DEMO-RAM-16','Demo · Vitrine B',8,170.00),
        (16,2,4,2,'Demo · SSD NVMe 1 TB','DEMO-SSD-1T','Demo · Vitrine B',8,280.00),
        (17,2,5,2,'Demo · Fonte 650 W','DEMO-PSU-650','Demo · Vitrine B',8,250.00),
        (18,2,6,2,'Demo · Gabinete ATX','DEMO-CASE-01','Demo · Vitrine B',8,180.00),
        (19,2,7,2,'Demo · Mouse óptico','DEMO-MOUSE-01','Demo · Vitrine B',8,30.00),
        (20,2,8,2,'Demo · Teclado mecânico','DEMO-KEY-01','Demo · Vitrine B',8,130.00),
        (21,2,9,2,'Demo · Monitor 24 polegadas','DEMO-MON-24','Demo · Vitrine B',8,530.00),
        (22,2,10,2,'Demo · Placa de vídeo 8 GB','DEMO-GPU-08','Demo · Vitrine B',8,1290.00),
        (23,2,11,2,'Demo · Cooler para processador','DEMO-COOL-01','Demo · Vitrine B',8,70.00),
        (24,2,12,2,'Demo · Pendrive 64 GB','DEMO-USB-64','Demo · Vitrine B',8,22.00),
        (25,3,1,3,'Demo · Processador 6 núcleos','DEMO-CPU-01','Demo · Bancada técnica',6,640.00),
        (26,3,2,3,'Demo · Placa-mãe AM4','DEMO-MB-01','Demo · Bancada técnica',6,430.00),
        (27,3,3,3,'Demo · Memória RAM 16 GB','DEMO-RAM-16','Demo · Bancada técnica',6,170.00),
        (28,3,4,3,'Demo · SSD NVMe 1 TB','DEMO-SSD-1T','Demo · Bancada técnica',6,280.00),
        (29,4,7,1,'Demo · Mouse óptico','DEMO-MOUSE-01','Demo · Almoxarifado A',3,30.00),
        (30,5,8,1,'Demo · Teclado mecânico','DEMO-KEY-01','Demo · Almoxarifado A',4,130.00),
        (31,6,12,1,'Demo · Pendrive 64 GB','DEMO-USB-64','Demo · Almoxarifado A',4,22.00),
        (32,7,4,2,'Demo · SSD NVMe 1 TB','DEMO-SSD-1T','Demo · Vitrine B',4,280.00),
        (33,8,9,1,'Demo · Monitor 24 polegadas','DEMO-MON-24','Demo · Almoxarifado A',2,530.00),
        (34,9,12,1,'Demo · Pendrive 64 GB','DEMO-USB-64','Demo · Almoxarifado A',2,22.00),
        (35,10,12,2,'Demo · Pendrive 64 GB','DEMO-USB-64','Demo · Vitrine B',2,22.00);

    -- purchase_events: 20 registros fictícios.
    INSERT INTO erp.purchase_events (id,purchase_id,operation_key,action,reason,actor_id,business_on,occurred_at) OVERRIDING SYSTEM VALUE VALUES
        (1,1,'eef8e419e3855ba681fc3197beb68a95'::uuid,'CREATED',NULL,demo_actor,'2026-11-20'::date + day_shift,'2026-12-02 14:46:06.624621+00:00'::timestamptz + day_shift * interval '1 day'),
        (2,1,'971b9334786951d89e1b7ae1d65f88f2'::uuid,'RECEIVED',NULL,demo_actor,'2026-11-22'::date + day_shift,'2026-12-02 14:46:06.653934+00:00'::timestamptz + day_shift * interval '1 day'),
        (3,2,'29c4fae5697452928deb4171f98ab53b'::uuid,'CREATED',NULL,demo_actor,'2026-11-20'::date + day_shift,'2026-12-02 14:46:06.698018+00:00'::timestamptz + day_shift * interval '1 day'),
        (4,2,'3770fde977a15794bac5b81c7c878ddc'::uuid,'RECEIVED',NULL,demo_actor,'2026-11-22'::date + day_shift,'2026-12-02 14:46:06.731194+00:00'::timestamptz + day_shift * interval '1 day'),
        (5,3,'548ced076ab156d79ba7a7b132064c01'::uuid,'CREATED',NULL,demo_actor,'2026-11-20'::date + day_shift,'2026-12-02 14:46:06.781194+00:00'::timestamptz + day_shift * interval '1 day'),
        (6,3,'3a252be88a425e109a542ca8a616acf6'::uuid,'RECEIVED',NULL,demo_actor,'2026-11-22'::date + day_shift,'2026-12-02 14:46:06.810988+00:00'::timestamptz + day_shift * interval '1 day'),
        (7,4,'e0096a46ae20535da3b823320fd73a85'::uuid,'CREATED',NULL,demo_actor,'2026-11-20'::date + day_shift,'2026-12-02 14:46:06.845304+00:00'::timestamptz + day_shift * interval '1 day'),
        (8,4,'a10a7055b6675398842dc7a06cd24b67'::uuid,'RECEIVED',NULL,demo_actor,'2026-11-22'::date + day_shift,'2026-12-02 14:46:06.867360+00:00'::timestamptz + day_shift * interval '1 day'),
        (9,5,'16e0c3daabea5246937fe5e44353bb22'::uuid,'CREATED',NULL,demo_actor,'2026-11-20'::date + day_shift,'2026-12-02 14:46:06.892885+00:00'::timestamptz + day_shift * interval '1 day'),
        (10,5,'f490bbc75be952b78e34f74a49d16e66'::uuid,'RECEIVED',NULL,demo_actor,'2026-11-22'::date + day_shift,'2026-12-02 14:46:06.915158+00:00'::timestamptz + day_shift * interval '1 day'),
        (11,6,'13612e868be0573cb9db7ef293b0c51d'::uuid,'CREATED',NULL,demo_actor,'2026-11-20'::date + day_shift,'2026-12-02 14:46:06.943399+00:00'::timestamptz + day_shift * interval '1 day'),
        (12,6,'bd8746afef375af0a57cdd33d6462c95'::uuid,'RECEIVED',NULL,demo_actor,'2026-11-22'::date + day_shift,'2026-12-02 14:46:06.971493+00:00'::timestamptz + day_shift * interval '1 day'),
        (13,7,'ce8e083c51cf505682cca18854a0c9fe'::uuid,'CREATED',NULL,demo_actor,'2026-11-20'::date + day_shift,'2026-12-02 14:46:07.001992+00:00'::timestamptz + day_shift * interval '1 day'),
        (14,7,'4d6123f60b5652b490f7bd8abd0d71c1'::uuid,'RECEIVED',NULL,demo_actor,'2026-11-22'::date + day_shift,'2026-12-02 14:46:07.029399+00:00'::timestamptz + day_shift * interval '1 day'),
        (15,8,'ca832b335ef75776aa8dd5c99a6f0f23'::uuid,'CREATED',NULL,demo_actor,'2026-11-20'::date + day_shift,'2026-12-02 14:46:07.058028+00:00'::timestamptz + day_shift * interval '1 day'),
        (16,9,'cba5bf2ad18a53119e14ace35b5a9e84'::uuid,'CREATED',NULL,demo_actor,'2026-11-20'::date + day_shift,'2026-12-02 14:46:07.080467+00:00'::timestamptz + day_shift * interval '1 day'),
        (17,9,'2bb3ec46f4785015a7c998eedee61efa'::uuid,'CANCELLED','Demonstração: pedido cancelado e histórico preservado',demo_actor,'2026-12-02'::date + day_shift,'2026-12-02 14:46:07.101310+00:00'::timestamptz + day_shift * interval '1 day'),
        (18,10,'3d377c8638ea531ba31cc87a5ac79c0c'::uuid,'CREATED',NULL,demo_actor,'2026-11-20'::date + day_shift,'2026-12-02 14:46:07.120709+00:00'::timestamptz + day_shift * interval '1 day'),
        (19,10,'ff4ff7db42b75a90800e6b3b789a513c'::uuid,'RECEIVED',NULL,demo_actor,'2026-11-22'::date + day_shift,'2026-12-02 14:46:07.145731+00:00'::timestamptz + day_shift * interval '1 day'),
        (20,10,'2bf505e2ae895701a7a21cab0caefcde'::uuid,'CANCELLED','Demonstração: pedido cancelado e histórico preservado',demo_actor,'2026-12-02'::date + day_shift,'2026-12-02 14:46:07.176131+00:00'::timestamptz + day_shift * interval '1 day');

    -- sales: 13 registros fictícios.
    INSERT INTO erp.sales (id,request_key,payload_hash,customer_id,customer_name,kind,quoted_on,due_on,total,status,created_by,created_at,confirmed_by,confirmed_at,confirmed_on,confirmation_key,delivered_by,delivered_at,delivered_on,delivery_key,cancelled_by,cancelled_at,cancel_reason,cancel_key,service_fee) OVERRIDING SYSTEM VALUE VALUES
        (1,'1ee78e80db6455c38f4acdf09c29e44b'::uuid,'ae8a717f866f23228fc3b7a30db09d7ec51dc2976aa57b6e441a2b3ee50d70cf',1,'Demo · Ana Costa','COMPONENTS','2026-11-25'::date + day_shift,'2026-12-09'::date + day_shift,299.80,'QUOTE',demo_actor,'2026-12-02 14:46:07.373250+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,0.00),
        (2,'915ed170f3f95226a29273e805f4e45e'::uuid,'8fa9f263a2c94343dca7de19a97bc0589817536d5c9c69f849c07b106ea5de7c',2,'Demo · Bruno Lima','COMPONENTS','2026-11-25'::date + day_shift,'2026-12-09'::date + day_shift,449.90,'CONFIRMED',demo_actor,'2026-12-02 14:46:07.402874+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:07.431319+00:00'::timestamptz + day_shift * interval '1 day','2026-11-27'::date + day_shift,'e94c9ad480a15bc9be36b3aad9dbd38c'::uuid,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,0.00),
        (3,'a41ab0d59c80502e973f90426ad61add'::uuid,'e9fced32698daa90aa9fe4e37392287ef3c5309b7bcf1019d51a3e31971a945a',3,'Demo · Carla Souza','COMPONENTS','2026-11-25'::date + day_shift,'2026-11-30'::date + day_shift,899.90,'DELIVERED',demo_actor,'2026-12-02 14:46:07.461798+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:07.485551+00:00'::timestamptz + day_shift * interval '1 day','2026-11-27'::date + day_shift,'2b06c68fca37517199a06754e3ead602'::uuid,demo_actor,'2026-12-02 14:46:07.511997+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02'::date + day_shift,'031c4018e37a5f12b709ed55606fbbdf'::uuid,NULL,NULL,NULL,NULL,0.00),
        (4,'cdfd2e70b04e57878ade6f9459507ec6'::uuid,'cadb1a11d89bdd9aa0a41f519d0d052a84ca0deea11212cc465a78c55b8ce925',4,'Demo · Daniel Alves','COMPONENTS','2026-11-25'::date + day_shift,'2026-12-01'::date + day_shift,69.90,'CONFIRMED',demo_actor,'2026-12-02 14:46:07.531716+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:07.552898+00:00'::timestamptz + day_shift * interval '1 day','2026-11-27'::date + day_shift,'11f3083c7fb059ec954a9d846643d7b8'::uuid,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,0.00),
        (5,'6ebdafc189fb5c3687d034e5336e455a'::uuid,'ba6e6e20d5b765cf007e8dd105c12eb63d538270e5528f5f4cffa4bb4340778f',5,'Demo · Escola Horizonte','COMPONENTS','2026-11-25'::date + day_shift,'2026-12-02'::date + day_shift,229.90,'CONFIRMED',demo_actor,'2026-12-02 14:46:07.582101+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:07.610200+00:00'::timestamptz + day_shift * interval '1 day','2026-11-27'::date + day_shift,'13fc0e79a81f5dc8ae32aa88c69adb38'::uuid,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,0.00),
        (6,'bab76e0f475f5675ae40326cc02a2f00'::uuid,'d3b1f3ac01816001851f19252da1d640f01e823f889691359f49cc42cbe83e52',1,'Demo · Ana Costa','COMPONENTS','2026-11-25'::date + day_shift,'2026-12-09'::date + day_shift,799.90,'CANCELLED',demo_actor,'2026-12-02 14:46:07.642578+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,demo_actor,'2026-12-02 14:46:07.671682+00:00'::timestamptz + day_shift * interval '1 day','Demonstração: desistência fictícia, estoque e título revertidos','31d5795f68435d558a7792a1c95d0137'::uuid,0.00),
        (7,'df42de4a0b5755e69c722edcc15a230f'::uuid,'0e2af1a5cf60fdb9e716a8180b3ab3b784b863e9f0cb7b731cc3b85f3196036d',1,'Demo · Ana Costa','COMPONENTS','2026-11-25'::date + day_shift,'2026-12-09'::date + day_shift,49.90,'CANCELLED',demo_actor,'2026-12-02 14:46:07.693133+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:07.715407+00:00'::timestamptz + day_shift * interval '1 day','2026-11-27'::date + day_shift,'0ea3fa50957155d2863ceab14cd6e7fa'::uuid,NULL,NULL,NULL,NULL,demo_actor,'2026-12-02 14:46:07.739517+00:00'::timestamptz + day_shift * interval '1 day','Demonstração: desistência fictícia, estoque e título revertidos','0664d5a613fd5485844d889cb54d4cb4'::uuid,0.00),
        (8,'40449c6961aa5416ab44bceb570d3a22'::uuid,'b7bac6ed55cfbaf68a9231d4590254b41a0ba2e2baa12a310ed834b87f966efc',1,'Demo · Ana Costa','ASSEMBLY','2026-11-25'::date + day_shift,'2026-12-12'::date + day_shift,3159.40,'CONFIRMED',demo_actor,'2026-12-02 14:46:07.894080+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:07.920880+00:00'::timestamptz + day_shift * interval '1 day','2026-11-27'::date + day_shift,'fa287e58d9ef5857b65d2aea2c3bf776'::uuid,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,180.00),
        (9,'0c2ff526541b5cce959579d4068ce233'::uuid,'c230e9630ae1cb0870174d3b04c34c517053606757cdaabafa043553bc19b3ef',2,'Demo · Bruno Lima','ASSEMBLY','2026-11-25'::date + day_shift,'2026-12-12'::date + day_shift,3159.40,'CONFIRMED',demo_actor,'2026-12-02 14:46:07.979696+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.007827+00:00'::timestamptz + day_shift * interval '1 day','2026-11-27'::date + day_shift,'954681d96eb55ed18e58d00ce5a563d0'::uuid,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,180.00),
        (10,'0afb38d6f2b05fcea20239eb9d6c53ea'::uuid,'62c1b9c5c708989ceb1d12de43adfb58a54038af48ded1b1a61127d007ff45f8',3,'Demo · Carla Souza','ASSEMBLY','2026-11-25'::date + day_shift,'2026-12-12'::date + day_shift,3159.40,'CONFIRMED',demo_actor,'2026-12-02 14:46:08.112270+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.140654+00:00'::timestamptz + day_shift * interval '1 day','2026-11-27'::date + day_shift,'cb46174ea2ab5967a62b3eb2f005cc75'::uuid,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,180.00),
        (11,'47dabfbeb2d9537d9df531d900077f06'::uuid,'517ff54365808d3013a9c04abe56a36c59201bd0129d57b9149dfd19fb35162b',4,'Demo · Daniel Alves','ASSEMBLY','2026-11-25'::date + day_shift,'2026-12-12'::date + day_shift,3159.40,'DELIVERED',demo_actor,'2026-12-02 14:46:08.252344+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.283987+00:00'::timestamptz + day_shift * interval '1 day','2026-11-27'::date + day_shift,'6cc774b0e8265701b34debeaa9eaa86c'::uuid,demo_actor,'2026-12-02 14:46:08.410566+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02'::date + day_shift,'ebb433e6e92e57bd8018c550bc975470'::uuid,NULL,NULL,NULL,NULL,180.00),
        (12,'a2eac25e432c5013b4f631648ac84cb8'::uuid,'a07633f26d69690369a243bdae894120eacb214c609817cb09295ca03b4e59a1',5,'Demo · Escola Horizonte','ASSEMBLY','2026-11-25'::date + day_shift,'2026-12-09'::date + day_shift,3159.40,'CANCELLED',demo_actor,'2026-12-02 14:46:08.485229+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.516690+00:00'::timestamptz + day_shift * interval '1 day','2026-11-27'::date + day_shift,'ffd9ac04f6335e7bb0956f30fedbbf99'::uuid,NULL,NULL,NULL,NULL,demo_actor,'2026-12-02 14:46:08.580534+00:00'::timestamptz + day_shift * interval '1 day','Demonstração: desistência fictícia, estoque e título revertidos','dfa17ec3241f5753a6c702f54d3471c5'::uuid,180.00),
        (13,'51d25833b1935675bcb6ce4327cf4b2e'::uuid,'b1d2f2dec58393365cce8b63add578fc455cfbd15addc089c92aa6c2c483692b',6,'Demo · Oficina Digital','ASSEMBLY','2026-11-25'::date + day_shift,'2026-12-09'::date + day_shift,3159.40,'CANCELLED',demo_actor,'2026-12-02 14:46:08.611299+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.636473+00:00'::timestamptz + day_shift * interval '1 day','2026-11-27'::date + day_shift,'460b8c5b4239560cb01b932695c33dc0'::uuid,NULL,NULL,NULL,NULL,demo_actor,'2026-12-02 14:46:08.727441+00:00'::timestamptz + day_shift * interval '1 day','Demonstração: desistência fictícia, estoque e título revertidos','7ccf223777255df3b3328e4ca9834e79'::uuid,180.00);

    -- sale_items: 44 registros fictícios.
    INSERT INTO erp.sale_items (id,sale_id,product_id,location_id,product_name,product_sku,location_name,quantity,unit_price) OVERRIDING SYSTEM VALUE VALUES
        (1,1,7,1,'Demo · Mouse óptico','DEMO-MOUSE-01','Demo · Almoxarifado A',1,69.90),
        (2,1,8,1,'Demo · Teclado mecânico','DEMO-KEY-01','Demo · Almoxarifado A',1,229.90),
        (3,2,4,1,'Demo · SSD NVMe 1 TB','DEMO-SSD-1T','Demo · Almoxarifado A',1,449.90),
        (4,3,1,1,'Demo · Processador 6 núcleos','DEMO-CPU-01','Demo · Almoxarifado A',1,899.90),
        (5,4,7,1,'Demo · Mouse óptico','DEMO-MOUSE-01','Demo · Almoxarifado A',1,69.90),
        (6,5,8,1,'Demo · Teclado mecânico','DEMO-KEY-01','Demo · Almoxarifado A',1,229.90),
        (7,6,9,1,'Demo · Monitor 24 polegadas','DEMO-MON-24','Demo · Almoxarifado A',1,799.90),
        (8,7,12,1,'Demo · Pendrive 64 GB','DEMO-USB-64','Demo · Almoxarifado A',1,49.90),
        (9,8,1,1,'Demo · Processador 6 núcleos','DEMO-CPU-01','Demo · Almoxarifado A',1,899.90),
        (10,8,2,1,'Demo · Placa-mãe AM4','DEMO-MB-01','Demo · Almoxarifado A',1,649.90),
        (11,8,3,1,'Demo · Memória RAM 16 GB','DEMO-RAM-16','Demo · Almoxarifado A',1,279.90),
        (12,8,4,1,'Demo · SSD NVMe 1 TB','DEMO-SSD-1T','Demo · Almoxarifado A',1,449.90),
        (13,8,5,1,'Demo · Fonte 650 W','DEMO-PSU-650','Demo · Almoxarifado A',1,399.90),
        (14,8,6,1,'Demo · Gabinete ATX','DEMO-CASE-01','Demo · Almoxarifado A',1,299.90),
        (15,9,1,1,'Demo · Processador 6 núcleos','DEMO-CPU-01','Demo · Almoxarifado A',1,899.90),
        (16,9,2,1,'Demo · Placa-mãe AM4','DEMO-MB-01','Demo · Almoxarifado A',1,649.90),
        (17,9,3,1,'Demo · Memória RAM 16 GB','DEMO-RAM-16','Demo · Almoxarifado A',1,279.90),
        (18,9,4,1,'Demo · SSD NVMe 1 TB','DEMO-SSD-1T','Demo · Almoxarifado A',1,449.90),
        (19,9,5,1,'Demo · Fonte 650 W','DEMO-PSU-650','Demo · Almoxarifado A',1,399.90),
        (20,9,6,1,'Demo · Gabinete ATX','DEMO-CASE-01','Demo · Almoxarifado A',1,299.90),
        (21,10,1,1,'Demo · Processador 6 núcleos','DEMO-CPU-01','Demo · Almoxarifado A',1,899.90),
        (22,10,2,1,'Demo · Placa-mãe AM4','DEMO-MB-01','Demo · Almoxarifado A',1,649.90),
        (23,10,3,1,'Demo · Memória RAM 16 GB','DEMO-RAM-16','Demo · Almoxarifado A',1,279.90),
        (24,10,4,1,'Demo · SSD NVMe 1 TB','DEMO-SSD-1T','Demo · Almoxarifado A',1,449.90),
        (25,10,5,1,'Demo · Fonte 650 W','DEMO-PSU-650','Demo · Almoxarifado A',1,399.90),
        (26,10,6,1,'Demo · Gabinete ATX','DEMO-CASE-01','Demo · Almoxarifado A',1,299.90),
        (27,11,1,1,'Demo · Processador 6 núcleos','DEMO-CPU-01','Demo · Almoxarifado A',1,899.90),
        (28,11,2,1,'Demo · Placa-mãe AM4','DEMO-MB-01','Demo · Almoxarifado A',1,649.90),
        (29,11,3,1,'Demo · Memória RAM 16 GB','DEMO-RAM-16','Demo · Almoxarifado A',1,279.90),
        (30,11,4,1,'Demo · SSD NVMe 1 TB','DEMO-SSD-1T','Demo · Almoxarifado A',1,449.90),
        (31,11,5,1,'Demo · Fonte 650 W','DEMO-PSU-650','Demo · Almoxarifado A',1,399.90),
        (32,11,6,1,'Demo · Gabinete ATX','DEMO-CASE-01','Demo · Almoxarifado A',1,299.90),
        (33,12,1,1,'Demo · Processador 6 núcleos','DEMO-CPU-01','Demo · Almoxarifado A',1,899.90),
        (34,12,2,1,'Demo · Placa-mãe AM4','DEMO-MB-01','Demo · Almoxarifado A',1,649.90),
        (35,12,3,1,'Demo · Memória RAM 16 GB','DEMO-RAM-16','Demo · Almoxarifado A',1,279.90),
        (36,12,4,1,'Demo · SSD NVMe 1 TB','DEMO-SSD-1T','Demo · Almoxarifado A',1,449.90),
        (37,12,5,1,'Demo · Fonte 650 W','DEMO-PSU-650','Demo · Almoxarifado A',1,399.90),
        (38,12,6,1,'Demo · Gabinete ATX','DEMO-CASE-01','Demo · Almoxarifado A',1,299.90),
        (39,13,1,1,'Demo · Processador 6 núcleos','DEMO-CPU-01','Demo · Almoxarifado A',1,899.90),
        (40,13,2,1,'Demo · Placa-mãe AM4','DEMO-MB-01','Demo · Almoxarifado A',1,649.90),
        (41,13,3,1,'Demo · Memória RAM 16 GB','DEMO-RAM-16','Demo · Almoxarifado A',1,279.90),
        (42,13,4,1,'Demo · SSD NVMe 1 TB','DEMO-SSD-1T','Demo · Almoxarifado A',1,449.90),
        (43,13,5,1,'Demo · Fonte 650 W','DEMO-PSU-650','Demo · Almoxarifado A',1,399.90),
        (44,13,6,1,'Demo · Gabinete ATX','DEMO-CASE-01','Demo · Almoxarifado A',1,299.90);

    -- sale_events: 30 registros fictícios.
    INSERT INTO erp.sale_events (id,sale_id,operation_key,action,reason,actor_id,business_on,occurred_at) OVERRIDING SYSTEM VALUE VALUES
        (1,1,'1ee78e80db6455c38f4acdf09c29e44b'::uuid,'CREATED',NULL,demo_actor,'2026-11-25'::date + day_shift,'2026-12-02 14:46:07.373250+00:00'::timestamptz + day_shift * interval '1 day'),
        (2,2,'915ed170f3f95226a29273e805f4e45e'::uuid,'CREATED',NULL,demo_actor,'2026-11-25'::date + day_shift,'2026-12-02 14:46:07.402874+00:00'::timestamptz + day_shift * interval '1 day'),
        (3,2,'e94c9ad480a15bc9be36b3aad9dbd38c'::uuid,'CONFIRMED',NULL,demo_actor,'2026-11-27'::date + day_shift,'2026-12-02 14:46:07.431319+00:00'::timestamptz + day_shift * interval '1 day'),
        (4,3,'a41ab0d59c80502e973f90426ad61add'::uuid,'CREATED',NULL,demo_actor,'2026-11-25'::date + day_shift,'2026-12-02 14:46:07.461798+00:00'::timestamptz + day_shift * interval '1 day'),
        (5,3,'2b06c68fca37517199a06754e3ead602'::uuid,'CONFIRMED',NULL,demo_actor,'2026-11-27'::date + day_shift,'2026-12-02 14:46:07.485551+00:00'::timestamptz + day_shift * interval '1 day'),
        (6,3,'031c4018e37a5f12b709ed55606fbbdf'::uuid,'DELIVERED',NULL,demo_actor,'2026-12-02'::date + day_shift,'2026-12-02 14:46:07.511997+00:00'::timestamptz + day_shift * interval '1 day'),
        (7,4,'cdfd2e70b04e57878ade6f9459507ec6'::uuid,'CREATED',NULL,demo_actor,'2026-11-25'::date + day_shift,'2026-12-02 14:46:07.531716+00:00'::timestamptz + day_shift * interval '1 day'),
        (8,4,'11f3083c7fb059ec954a9d846643d7b8'::uuid,'CONFIRMED',NULL,demo_actor,'2026-11-27'::date + day_shift,'2026-12-02 14:46:07.552898+00:00'::timestamptz + day_shift * interval '1 day'),
        (9,5,'6ebdafc189fb5c3687d034e5336e455a'::uuid,'CREATED',NULL,demo_actor,'2026-11-25'::date + day_shift,'2026-12-02 14:46:07.582101+00:00'::timestamptz + day_shift * interval '1 day'),
        (10,5,'13fc0e79a81f5dc8ae32aa88c69adb38'::uuid,'CONFIRMED',NULL,demo_actor,'2026-11-27'::date + day_shift,'2026-12-02 14:46:07.610200+00:00'::timestamptz + day_shift * interval '1 day'),
        (11,6,'bab76e0f475f5675ae40326cc02a2f00'::uuid,'CREATED',NULL,demo_actor,'2026-11-25'::date + day_shift,'2026-12-02 14:46:07.642578+00:00'::timestamptz + day_shift * interval '1 day'),
        (12,6,'31d5795f68435d558a7792a1c95d0137'::uuid,'CANCELLED','Demonstração: desistência fictícia, estoque e título revertidos',demo_actor,'2026-12-02'::date + day_shift,'2026-12-02 14:46:07.671682+00:00'::timestamptz + day_shift * interval '1 day'),
        (13,7,'df42de4a0b5755e69c722edcc15a230f'::uuid,'CREATED',NULL,demo_actor,'2026-11-25'::date + day_shift,'2026-12-02 14:46:07.693133+00:00'::timestamptz + day_shift * interval '1 day'),
        (14,7,'0ea3fa50957155d2863ceab14cd6e7fa'::uuid,'CONFIRMED',NULL,demo_actor,'2026-11-27'::date + day_shift,'2026-12-02 14:46:07.715407+00:00'::timestamptz + day_shift * interval '1 day'),
        (15,7,'0664d5a613fd5485844d889cb54d4cb4'::uuid,'CANCELLED','Demonstração: desistência fictícia, estoque e título revertidos',demo_actor,'2026-12-02'::date + day_shift,'2026-12-02 14:46:07.739517+00:00'::timestamptz + day_shift * interval '1 day'),
        (16,8,'40449c6961aa5416ab44bceb570d3a22'::uuid,'CREATED',NULL,demo_actor,'2026-11-25'::date + day_shift,'2026-12-02 14:46:07.894080+00:00'::timestamptz + day_shift * interval '1 day'),
        (17,8,'fa287e58d9ef5857b65d2aea2c3bf776'::uuid,'CONFIRMED',NULL,demo_actor,'2026-11-27'::date + day_shift,'2026-12-02 14:46:07.920880+00:00'::timestamptz + day_shift * interval '1 day'),
        (18,9,'0c2ff526541b5cce959579d4068ce233'::uuid,'CREATED',NULL,demo_actor,'2026-11-25'::date + day_shift,'2026-12-02 14:46:07.979696+00:00'::timestamptz + day_shift * interval '1 day'),
        (19,9,'954681d96eb55ed18e58d00ce5a563d0'::uuid,'CONFIRMED',NULL,demo_actor,'2026-11-27'::date + day_shift,'2026-12-02 14:46:08.007827+00:00'::timestamptz + day_shift * interval '1 day'),
        (20,10,'0afb38d6f2b05fcea20239eb9d6c53ea'::uuid,'CREATED',NULL,demo_actor,'2026-11-25'::date + day_shift,'2026-12-02 14:46:08.112270+00:00'::timestamptz + day_shift * interval '1 day'),
        (21,10,'cb46174ea2ab5967a62b3eb2f005cc75'::uuid,'CONFIRMED',NULL,demo_actor,'2026-11-27'::date + day_shift,'2026-12-02 14:46:08.140654+00:00'::timestamptz + day_shift * interval '1 day'),
        (22,11,'47dabfbeb2d9537d9df531d900077f06'::uuid,'CREATED',NULL,demo_actor,'2026-11-25'::date + day_shift,'2026-12-02 14:46:08.252344+00:00'::timestamptz + day_shift * interval '1 day'),
        (23,11,'6cc774b0e8265701b34debeaa9eaa86c'::uuid,'CONFIRMED',NULL,demo_actor,'2026-11-27'::date + day_shift,'2026-12-02 14:46:08.283987+00:00'::timestamptz + day_shift * interval '1 day'),
        (24,11,'ebb433e6e92e57bd8018c550bc975470'::uuid,'DELIVERED',NULL,demo_actor,'2026-12-02'::date + day_shift,'2026-12-02 14:46:08.410566+00:00'::timestamptz + day_shift * interval '1 day'),
        (25,12,'a2eac25e432c5013b4f631648ac84cb8'::uuid,'CREATED',NULL,demo_actor,'2026-11-25'::date + day_shift,'2026-12-02 14:46:08.485229+00:00'::timestamptz + day_shift * interval '1 day'),
        (26,12,'ffd9ac04f6335e7bb0956f30fedbbf99'::uuid,'CONFIRMED',NULL,demo_actor,'2026-11-27'::date + day_shift,'2026-12-02 14:46:08.516690+00:00'::timestamptz + day_shift * interval '1 day'),
        (27,12,'dfa17ec3241f5753a6c702f54d3471c5'::uuid,'CANCELLED','Demonstração: desistência fictícia, estoque e título revertidos',demo_actor,'2026-12-02'::date + day_shift,'2026-12-02 14:46:08.580534+00:00'::timestamptz + day_shift * interval '1 day'),
        (28,13,'51d25833b1935675bcb6ce4327cf4b2e'::uuid,'CREATED',NULL,demo_actor,'2026-11-25'::date + day_shift,'2026-12-02 14:46:08.611299+00:00'::timestamptz + day_shift * interval '1 day'),
        (29,13,'460b8c5b4239560cb01b932695c33dc0'::uuid,'CONFIRMED',NULL,demo_actor,'2026-11-27'::date + day_shift,'2026-12-02 14:46:08.636473+00:00'::timestamptz + day_shift * interval '1 day'),
        (30,13,'7ccf223777255df3b3328e4ca9834e79'::uuid,'CANCELLED','Demonstração: desistência fictícia, estoque e título revertidos',demo_actor,'2026-12-02'::date + day_shift,'2026-12-02 14:46:08.727441+00:00'::timestamptz + day_shift * interval '1 day');

    -- assembly_orders: 6 registros fictícios.
    INSERT INTO erp.assembly_orders (id,sale_id,status,opened_on,created_by,created_at,started_on,started_by,started_at,start_key,completed_on,completed_by,completed_at,completion_notes,complete_key,cancelled_by,cancelled_at,cancel_reason,cancel_key) OVERRIDING SYSTEM VALUE VALUES
        (1,8,'OPEN','2026-11-27'::date + day_shift,demo_actor,'2026-12-02 14:46:07.920880+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL),
        (2,9,'IN_PROGRESS','2026-11-27'::date + day_shift,demo_actor,'2026-12-02 14:46:08.007827+00:00'::timestamptz + day_shift * interval '1 day','2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.073287+00:00'::timestamptz + day_shift * interval '1 day','0fe796d9fcf9540387a8d9b672f57912'::uuid,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL),
        (3,10,'COMPLETED','2026-11-27'::date + day_shift,demo_actor,'2026-12-02 14:46:08.140654+00:00'::timestamptz + day_shift * interval '1 day','2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.195423+00:00'::timestamptz + day_shift * interval '1 day','a683b5664d0355ca8f7c6bc929c69beb'::uuid,'2026-12-01'::date + day_shift,demo_actor,'2026-12-02 14:46:08.228216+00:00'::timestamptz + day_shift * interval '1 day','Demonstração: componentes conferidos, cabos organizados, inicialização e teste funcional aprovados.','de003340b7b259249c44b9be4355ba43'::uuid,NULL,NULL,NULL,NULL),
        (4,11,'COMPLETED','2026-11-27'::date + day_shift,demo_actor,'2026-12-02 14:46:08.283987+00:00'::timestamptz + day_shift * interval '1 day','2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.350097+00:00'::timestamptz + day_shift * interval '1 day','fbb6c0aaf3055cdab754a2b56b21e9ca'::uuid,'2026-12-01'::date + day_shift,demo_actor,'2026-12-02 14:46:08.389418+00:00'::timestamptz + day_shift * interval '1 day','Demonstração: componentes conferidos, cabos organizados, inicialização e teste funcional aprovados.','ad7b04985c185ee0bd7229d852d2ae87'::uuid,NULL,NULL,NULL,NULL),
        (5,12,'CANCELLED','2026-11-27'::date + day_shift,demo_actor,'2026-12-02 14:46:08.516690+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,demo_actor,'2026-12-02 14:46:08.580534+00:00'::timestamptz + day_shift * interval '1 day','Demonstração: desistência fictícia, estoque e título revertidos','dfa17ec3241f5753a6c702f54d3471c5'::uuid),
        (6,13,'CANCELLED','2026-11-27'::date + day_shift,demo_actor,'2026-12-02 14:46:08.636473+00:00'::timestamptz + day_shift * interval '1 day','2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.691657+00:00'::timestamptz + day_shift * interval '1 day','5f1fe1b39a7a52a0b76e8a832d7c55ea'::uuid,NULL,NULL,NULL,NULL,NULL,demo_actor,'2026-12-02 14:46:08.727441+00:00'::timestamptz + day_shift * interval '1 day','Demonstração: desistência fictícia, estoque e título revertidos','7ccf223777255df3b3328e4ca9834e79'::uuid);

    -- stock_reservations: 36 registros fictícios.
    INSERT INTO erp.stock_reservations (id,assembly_id,sale_id,sale_item_id,product_id,location_id,quantity,status,created_by,created_at,updated_by,updated_at) OVERRIDING SYSTEM VALUE VALUES
        (1,1,8,9,1,1,1,'ACTIVE',demo_actor,'2026-12-02 14:46:07.920880+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:07.920880+00:00'::timestamptz + day_shift * interval '1 day'),
        (2,1,8,10,2,1,1,'ACTIVE',demo_actor,'2026-12-02 14:46:07.920880+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:07.920880+00:00'::timestamptz + day_shift * interval '1 day'),
        (3,1,8,11,3,1,1,'ACTIVE',demo_actor,'2026-12-02 14:46:07.920880+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:07.920880+00:00'::timestamptz + day_shift * interval '1 day'),
        (4,1,8,12,4,1,1,'ACTIVE',demo_actor,'2026-12-02 14:46:07.920880+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:07.920880+00:00'::timestamptz + day_shift * interval '1 day'),
        (5,1,8,13,5,1,1,'ACTIVE',demo_actor,'2026-12-02 14:46:07.920880+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:07.920880+00:00'::timestamptz + day_shift * interval '1 day'),
        (6,1,8,14,6,1,1,'ACTIVE',demo_actor,'2026-12-02 14:46:07.920880+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:07.920880+00:00'::timestamptz + day_shift * interval '1 day'),
        (7,2,9,15,1,1,1,'CONSUMED',demo_actor,'2026-12-02 14:46:08.007827+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.073287+00:00'::timestamptz + day_shift * interval '1 day'),
        (8,2,9,16,2,1,1,'CONSUMED',demo_actor,'2026-12-02 14:46:08.007827+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.073287+00:00'::timestamptz + day_shift * interval '1 day'),
        (9,2,9,17,3,1,1,'CONSUMED',demo_actor,'2026-12-02 14:46:08.007827+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.073287+00:00'::timestamptz + day_shift * interval '1 day'),
        (10,2,9,18,4,1,1,'CONSUMED',demo_actor,'2026-12-02 14:46:08.007827+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.073287+00:00'::timestamptz + day_shift * interval '1 day'),
        (11,2,9,19,5,1,1,'CONSUMED',demo_actor,'2026-12-02 14:46:08.007827+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.073287+00:00'::timestamptz + day_shift * interval '1 day'),
        (12,2,9,20,6,1,1,'CONSUMED',demo_actor,'2026-12-02 14:46:08.007827+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.073287+00:00'::timestamptz + day_shift * interval '1 day'),
        (13,3,10,21,1,1,1,'CONSUMED',demo_actor,'2026-12-02 14:46:08.140654+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.195423+00:00'::timestamptz + day_shift * interval '1 day'),
        (14,3,10,22,2,1,1,'CONSUMED',demo_actor,'2026-12-02 14:46:08.140654+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.195423+00:00'::timestamptz + day_shift * interval '1 day'),
        (15,3,10,23,3,1,1,'CONSUMED',demo_actor,'2026-12-02 14:46:08.140654+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.195423+00:00'::timestamptz + day_shift * interval '1 day'),
        (16,3,10,24,4,1,1,'CONSUMED',demo_actor,'2026-12-02 14:46:08.140654+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.195423+00:00'::timestamptz + day_shift * interval '1 day'),
        (17,3,10,25,5,1,1,'CONSUMED',demo_actor,'2026-12-02 14:46:08.140654+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.195423+00:00'::timestamptz + day_shift * interval '1 day'),
        (18,3,10,26,6,1,1,'CONSUMED',demo_actor,'2026-12-02 14:46:08.140654+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.195423+00:00'::timestamptz + day_shift * interval '1 day'),
        (19,4,11,27,1,1,1,'CONSUMED',demo_actor,'2026-12-02 14:46:08.283987+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.350097+00:00'::timestamptz + day_shift * interval '1 day'),
        (20,4,11,28,2,1,1,'CONSUMED',demo_actor,'2026-12-02 14:46:08.283987+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.350097+00:00'::timestamptz + day_shift * interval '1 day'),
        (21,4,11,29,3,1,1,'CONSUMED',demo_actor,'2026-12-02 14:46:08.283987+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.350097+00:00'::timestamptz + day_shift * interval '1 day'),
        (22,4,11,30,4,1,1,'CONSUMED',demo_actor,'2026-12-02 14:46:08.283987+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.350097+00:00'::timestamptz + day_shift * interval '1 day'),
        (23,4,11,31,5,1,1,'CONSUMED',demo_actor,'2026-12-02 14:46:08.283987+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.350097+00:00'::timestamptz + day_shift * interval '1 day'),
        (24,4,11,32,6,1,1,'CONSUMED',demo_actor,'2026-12-02 14:46:08.283987+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.350097+00:00'::timestamptz + day_shift * interval '1 day'),
        (25,5,12,33,1,1,1,'RELEASED',demo_actor,'2026-12-02 14:46:08.516690+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.580534+00:00'::timestamptz + day_shift * interval '1 day'),
        (26,5,12,34,2,1,1,'RELEASED',demo_actor,'2026-12-02 14:46:08.516690+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.580534+00:00'::timestamptz + day_shift * interval '1 day'),
        (27,5,12,35,3,1,1,'RELEASED',demo_actor,'2026-12-02 14:46:08.516690+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.580534+00:00'::timestamptz + day_shift * interval '1 day'),
        (28,5,12,36,4,1,1,'RELEASED',demo_actor,'2026-12-02 14:46:08.516690+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.580534+00:00'::timestamptz + day_shift * interval '1 day'),
        (29,5,12,37,5,1,1,'RELEASED',demo_actor,'2026-12-02 14:46:08.516690+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.580534+00:00'::timestamptz + day_shift * interval '1 day'),
        (30,5,12,38,6,1,1,'RELEASED',demo_actor,'2026-12-02 14:46:08.516690+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.580534+00:00'::timestamptz + day_shift * interval '1 day'),
        (31,6,13,39,1,1,1,'RETURNED',demo_actor,'2026-12-02 14:46:08.636473+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.727441+00:00'::timestamptz + day_shift * interval '1 day'),
        (32,6,13,40,2,1,1,'RETURNED',demo_actor,'2026-12-02 14:46:08.636473+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.727441+00:00'::timestamptz + day_shift * interval '1 day'),
        (33,6,13,41,3,1,1,'RETURNED',demo_actor,'2026-12-02 14:46:08.636473+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.727441+00:00'::timestamptz + day_shift * interval '1 day'),
        (34,6,13,42,4,1,1,'RETURNED',demo_actor,'2026-12-02 14:46:08.636473+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.727441+00:00'::timestamptz + day_shift * interval '1 day'),
        (35,6,13,43,5,1,1,'RETURNED',demo_actor,'2026-12-02 14:46:08.636473+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.727441+00:00'::timestamptz + day_shift * interval '1 day'),
        (36,6,13,44,6,1,1,'RETURNED',demo_actor,'2026-12-02 14:46:08.636473+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,'2026-12-02 14:46:08.727441+00:00'::timestamptz + day_shift * interval '1 day');

    -- assembly_events: 14 registros fictícios.
    INSERT INTO erp.assembly_events (id,assembly_id,operation_key,action,notes,actor_id,business_on,occurred_at) OVERRIDING SYSTEM VALUE VALUES
        (1,1,'fa287e58d9ef5857b65d2aea2c3bf776'::uuid,'OPENED',NULL,demo_actor,'2026-11-27'::date + day_shift,'2026-12-02 14:46:07.920880+00:00'::timestamptz + day_shift * interval '1 day'),
        (2,2,'954681d96eb55ed18e58d00ce5a563d0'::uuid,'OPENED',NULL,demo_actor,'2026-11-27'::date + day_shift,'2026-12-02 14:46:08.007827+00:00'::timestamptz + day_shift * interval '1 day'),
        (3,2,'0fe796d9fcf9540387a8d9b672f57912'::uuid,'STARTED',NULL,demo_actor,'2026-11-29'::date + day_shift,'2026-12-02 14:46:08.073287+00:00'::timestamptz + day_shift * interval '1 day'),
        (4,3,'cb46174ea2ab5967a62b3eb2f005cc75'::uuid,'OPENED',NULL,demo_actor,'2026-11-27'::date + day_shift,'2026-12-02 14:46:08.140654+00:00'::timestamptz + day_shift * interval '1 day'),
        (5,3,'a683b5664d0355ca8f7c6bc929c69beb'::uuid,'STARTED',NULL,demo_actor,'2026-11-29'::date + day_shift,'2026-12-02 14:46:08.195423+00:00'::timestamptz + day_shift * interval '1 day'),
        (6,3,'de003340b7b259249c44b9be4355ba43'::uuid,'COMPLETED','Demonstração: componentes conferidos, cabos organizados, inicialização e teste funcional aprovados.',demo_actor,'2026-12-01'::date + day_shift,'2026-12-02 14:46:08.228216+00:00'::timestamptz + day_shift * interval '1 day'),
        (7,4,'6cc774b0e8265701b34debeaa9eaa86c'::uuid,'OPENED',NULL,demo_actor,'2026-11-27'::date + day_shift,'2026-12-02 14:46:08.283987+00:00'::timestamptz + day_shift * interval '1 day'),
        (8,4,'fbb6c0aaf3055cdab754a2b56b21e9ca'::uuid,'STARTED',NULL,demo_actor,'2026-11-29'::date + day_shift,'2026-12-02 14:46:08.350097+00:00'::timestamptz + day_shift * interval '1 day'),
        (9,4,'ad7b04985c185ee0bd7229d852d2ae87'::uuid,'COMPLETED','Demonstração: componentes conferidos, cabos organizados, inicialização e teste funcional aprovados.',demo_actor,'2026-12-01'::date + day_shift,'2026-12-02 14:46:08.389418+00:00'::timestamptz + day_shift * interval '1 day'),
        (10,5,'ffd9ac04f6335e7bb0956f30fedbbf99'::uuid,'OPENED',NULL,demo_actor,'2026-11-27'::date + day_shift,'2026-12-02 14:46:08.516690+00:00'::timestamptz + day_shift * interval '1 day'),
        (11,5,'dfa17ec3241f5753a6c702f54d3471c5'::uuid,'CANCELLED','Demonstração: desistência fictícia, estoque e título revertidos',demo_actor,'2026-12-02'::date + day_shift,'2026-12-02 14:46:08.580534+00:00'::timestamptz + day_shift * interval '1 day'),
        (12,6,'460b8c5b4239560cb01b932695c33dc0'::uuid,'OPENED',NULL,demo_actor,'2026-11-27'::date + day_shift,'2026-12-02 14:46:08.636473+00:00'::timestamptz + day_shift * interval '1 day'),
        (13,6,'5f1fe1b39a7a52a0b76e8a832d7c55ea'::uuid,'STARTED',NULL,demo_actor,'2026-11-29'::date + day_shift,'2026-12-02 14:46:08.691657+00:00'::timestamptz + day_shift * interval '1 day'),
        (14,6,'7ccf223777255df3b3328e4ca9834e79'::uuid,'CANCELLED','Demonstração: desistência fictícia, estoque e título revertidos',demo_actor,'2026-12-02'::date + day_shift,'2026-12-02 14:46:08.727441+00:00'::timestamptz + day_shift * interval '1 day');

    -- inventory_counts: 5 registros fictícios.
    INSERT INTO erp.inventory_counts (id,request_key,payload_hash,product_id,location_id,product_name,product_sku,location_name,quantity_before,reserved_before,counted_quantity,revision_before,reason,corrects_id,business_on,created_by,created_at) OVERRIDING SYSTEM VALUE VALUES
        (1,'817ac5ba9eaf5e939d4f37b12264d534'::uuid,'c2a6384c3e1c47faadf5afcdef567c12569750eeb5883af7f87fc7b46400b0df',7,2,'Demo · Mouse óptico','DEMO-MOUSE-01','Demo · Vitrine B',8,0,10,1,'Demonstração local: sobras encontradas na vitrine',NULL,'2026-12-02'::date + day_shift,demo_actor,'2026-12-02 14:46:08.794674+00:00'::timestamptz + day_shift * interval '1 day'),
        (2,'e62038a87e5d5223a97a1d5d390a1c22'::uuid,'4b41c789e3c5a0282cff84649c56c96b2d2339fe0176be95957731abb315cafd',7,2,'Demo · Mouse óptico','DEMO-MOUSE-01','Demo · Vitrine B',10,0,9,2,'Demonstração local: correção da contagem de sobras',1,'2026-12-02'::date + day_shift,demo_actor,'2026-12-02 14:46:08.842896+00:00'::timestamptz + day_shift * interval '1 day'),
        (3,'5efdb7d1603e5ea5ae85cbdfd38bae4d'::uuid,'e0ea87850a45200ca95123ffe1b96911b9f3f5a4ee2aa937bbdd3ee649607324',1,1,'Demo · Processador 6 núcleos','DEMO-CPU-01','Demo · Almoxarifado A',26,1,26,14,'Demonstração local: conferência sem divergência',NULL,'2026-12-02'::date + day_shift,demo_actor,'2026-12-02 14:46:08.884523+00:00'::timestamptz + day_shift * interval '1 day'),
        (4,'f450db6c3b755beca5e5e571238d5c0c'::uuid,'d15e6fbd301638bfc7f7817e6152c040525b389197f961bf02b009f0125c861d',12,1,'Demo · Pendrive 64 GB','DEMO-USB-64','Demo · Almoxarifado A',34,0,33,4,'Demonstração local: avaria identificada',NULL,'2026-12-02'::date + day_shift,demo_actor,'2026-12-02 14:46:08.935134+00:00'::timestamptz + day_shift * interval '1 day'),
        (5,'95445ec03d3653e2a3e373c0bd3e8022'::uuid,'f0c4ce3b2cf75f50c0130bb7e9852f4f3647de37023c6d85fa5395782d60ccf6',7,3,'Demo · Mouse óptico','DEMO-MOUSE-01','Demo · Bancada técnica',0,0,12,0,'Demonstração local: peças localizadas na bancada',NULL,'2026-12-02'::date + day_shift,demo_actor,'2026-12-02 14:46:08.986960+00:00'::timestamptz + day_shift * interval '1 day');

    -- stock_movements: 74 registros fictícios.
    INSERT INTO erp.stock_movements (id,product_id,location_id,purchase_item_id,kind,quantity,reversal_of,business_on,created_by,created_at,sale_item_id,inventory_count_id) OVERRIDING SYSTEM VALUE VALUES
        (1,1,1,1,'PURCHASE_IN',30,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.653934+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (2,2,1,2,'PURCHASE_IN',30,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.653934+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (3,3,1,3,'PURCHASE_IN',30,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.653934+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (4,4,1,4,'PURCHASE_IN',30,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.653934+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (5,5,1,5,'PURCHASE_IN',30,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.653934+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (6,6,1,6,'PURCHASE_IN',30,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.653934+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (7,7,1,7,'PURCHASE_IN',30,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.653934+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (8,8,1,8,'PURCHASE_IN',30,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.653934+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (9,9,1,9,'PURCHASE_IN',30,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.653934+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (10,10,1,10,'PURCHASE_IN',30,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.653934+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (11,11,1,11,'PURCHASE_IN',30,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.653934+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (12,12,1,12,'PURCHASE_IN',30,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.653934+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (13,1,2,13,'PURCHASE_IN',8,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.731194+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (14,2,2,14,'PURCHASE_IN',8,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.731194+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (15,3,2,15,'PURCHASE_IN',8,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.731194+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (16,4,2,16,'PURCHASE_IN',8,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.731194+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (17,5,2,17,'PURCHASE_IN',8,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.731194+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (18,6,2,18,'PURCHASE_IN',8,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.731194+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (19,7,2,19,'PURCHASE_IN',8,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.731194+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (20,8,2,20,'PURCHASE_IN',8,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.731194+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (21,9,2,21,'PURCHASE_IN',8,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.731194+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (22,10,2,22,'PURCHASE_IN',8,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.731194+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (23,11,2,23,'PURCHASE_IN',8,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.731194+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (24,12,2,24,'PURCHASE_IN',8,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.731194+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (25,1,3,25,'PURCHASE_IN',6,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.810988+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (26,2,3,26,'PURCHASE_IN',6,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.810988+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (27,3,3,27,'PURCHASE_IN',6,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.810988+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (28,4,3,28,'PURCHASE_IN',6,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.810988+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (29,7,1,29,'PURCHASE_IN',3,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.867360+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (30,8,1,30,'PURCHASE_IN',4,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.915158+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (31,12,1,31,'PURCHASE_IN',4,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:06.971493+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (32,4,2,32,'PURCHASE_IN',4,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:07.029399+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (33,12,2,35,'PURCHASE_IN',2,NULL,'2026-11-22'::date + day_shift,demo_actor,'2026-12-02 14:46:07.145731+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (34,12,2,35,'PURCHASE_REVERSAL', -2,33,'2026-12-02'::date + day_shift,demo_actor,'2026-12-02 14:46:07.176131+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL),
        (35,4,1,NULL,'SALE_OUT', -1,NULL,'2026-11-27'::date + day_shift,demo_actor,'2026-12-02 14:46:07.431319+00:00'::timestamptz + day_shift * interval '1 day',3,NULL),
        (36,1,1,NULL,'SALE_OUT', -1,NULL,'2026-11-27'::date + day_shift,demo_actor,'2026-12-02 14:46:07.485551+00:00'::timestamptz + day_shift * interval '1 day',4,NULL),
        (37,7,1,NULL,'SALE_OUT', -1,NULL,'2026-11-27'::date + day_shift,demo_actor,'2026-12-02 14:46:07.552898+00:00'::timestamptz + day_shift * interval '1 day',5,NULL),
        (38,8,1,NULL,'SALE_OUT', -1,NULL,'2026-11-27'::date + day_shift,demo_actor,'2026-12-02 14:46:07.610200+00:00'::timestamptz + day_shift * interval '1 day',6,NULL),
        (39,12,1,NULL,'SALE_OUT', -1,NULL,'2026-11-27'::date + day_shift,demo_actor,'2026-12-02 14:46:07.715407+00:00'::timestamptz + day_shift * interval '1 day',8,NULL),
        (40,12,1,NULL,'SALE_REVERSAL',1,39,'2026-12-02'::date + day_shift,demo_actor,'2026-12-02 14:46:07.739517+00:00'::timestamptz + day_shift * interval '1 day',8,NULL),
        (41,1,1,NULL,'ASSEMBLY_OUT', -1,NULL,'2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.073287+00:00'::timestamptz + day_shift * interval '1 day',15,NULL),
        (42,2,1,NULL,'ASSEMBLY_OUT', -1,NULL,'2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.073287+00:00'::timestamptz + day_shift * interval '1 day',16,NULL),
        (43,3,1,NULL,'ASSEMBLY_OUT', -1,NULL,'2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.073287+00:00'::timestamptz + day_shift * interval '1 day',17,NULL),
        (44,4,1,NULL,'ASSEMBLY_OUT', -1,NULL,'2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.073287+00:00'::timestamptz + day_shift * interval '1 day',18,NULL),
        (45,5,1,NULL,'ASSEMBLY_OUT', -1,NULL,'2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.073287+00:00'::timestamptz + day_shift * interval '1 day',19,NULL),
        (46,6,1,NULL,'ASSEMBLY_OUT', -1,NULL,'2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.073287+00:00'::timestamptz + day_shift * interval '1 day',20,NULL),
        (47,1,1,NULL,'ASSEMBLY_OUT', -1,NULL,'2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.195423+00:00'::timestamptz + day_shift * interval '1 day',21,NULL),
        (48,2,1,NULL,'ASSEMBLY_OUT', -1,NULL,'2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.195423+00:00'::timestamptz + day_shift * interval '1 day',22,NULL),
        (49,3,1,NULL,'ASSEMBLY_OUT', -1,NULL,'2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.195423+00:00'::timestamptz + day_shift * interval '1 day',23,NULL),
        (50,4,1,NULL,'ASSEMBLY_OUT', -1,NULL,'2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.195423+00:00'::timestamptz + day_shift * interval '1 day',24,NULL),
        (51,5,1,NULL,'ASSEMBLY_OUT', -1,NULL,'2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.195423+00:00'::timestamptz + day_shift * interval '1 day',25,NULL),
        (52,6,1,NULL,'ASSEMBLY_OUT', -1,NULL,'2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.195423+00:00'::timestamptz + day_shift * interval '1 day',26,NULL),
        (53,1,1,NULL,'ASSEMBLY_OUT', -1,NULL,'2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.350097+00:00'::timestamptz + day_shift * interval '1 day',27,NULL),
        (54,2,1,NULL,'ASSEMBLY_OUT', -1,NULL,'2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.350097+00:00'::timestamptz + day_shift * interval '1 day',28,NULL),
        (55,3,1,NULL,'ASSEMBLY_OUT', -1,NULL,'2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.350097+00:00'::timestamptz + day_shift * interval '1 day',29,NULL),
        (56,4,1,NULL,'ASSEMBLY_OUT', -1,NULL,'2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.350097+00:00'::timestamptz + day_shift * interval '1 day',30,NULL),
        (57,5,1,NULL,'ASSEMBLY_OUT', -1,NULL,'2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.350097+00:00'::timestamptz + day_shift * interval '1 day',31,NULL),
        (58,6,1,NULL,'ASSEMBLY_OUT', -1,NULL,'2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.350097+00:00'::timestamptz + day_shift * interval '1 day',32,NULL),
        (59,1,1,NULL,'ASSEMBLY_OUT', -1,NULL,'2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.691657+00:00'::timestamptz + day_shift * interval '1 day',39,NULL),
        (60,2,1,NULL,'ASSEMBLY_OUT', -1,NULL,'2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.691657+00:00'::timestamptz + day_shift * interval '1 day',40,NULL),
        (61,3,1,NULL,'ASSEMBLY_OUT', -1,NULL,'2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.691657+00:00'::timestamptz + day_shift * interval '1 day',41,NULL),
        (62,4,1,NULL,'ASSEMBLY_OUT', -1,NULL,'2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.691657+00:00'::timestamptz + day_shift * interval '1 day',42,NULL),
        (63,5,1,NULL,'ASSEMBLY_OUT', -1,NULL,'2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.691657+00:00'::timestamptz + day_shift * interval '1 day',43,NULL),
        (64,6,1,NULL,'ASSEMBLY_OUT', -1,NULL,'2026-11-29'::date + day_shift,demo_actor,'2026-12-02 14:46:08.691657+00:00'::timestamptz + day_shift * interval '1 day',44,NULL),
        (65,1,1,NULL,'ASSEMBLY_REVERSAL',1,59,'2026-12-02'::date + day_shift,demo_actor,'2026-12-02 14:46:08.727441+00:00'::timestamptz + day_shift * interval '1 day',39,NULL),
        (66,2,1,NULL,'ASSEMBLY_REVERSAL',1,60,'2026-12-02'::date + day_shift,demo_actor,'2026-12-02 14:46:08.727441+00:00'::timestamptz + day_shift * interval '1 day',40,NULL),
        (67,3,1,NULL,'ASSEMBLY_REVERSAL',1,61,'2026-12-02'::date + day_shift,demo_actor,'2026-12-02 14:46:08.727441+00:00'::timestamptz + day_shift * interval '1 day',41,NULL),
        (68,4,1,NULL,'ASSEMBLY_REVERSAL',1,62,'2026-12-02'::date + day_shift,demo_actor,'2026-12-02 14:46:08.727441+00:00'::timestamptz + day_shift * interval '1 day',42,NULL),
        (69,5,1,NULL,'ASSEMBLY_REVERSAL',1,63,'2026-12-02'::date + day_shift,demo_actor,'2026-12-02 14:46:08.727441+00:00'::timestamptz + day_shift * interval '1 day',43,NULL),
        (70,6,1,NULL,'ASSEMBLY_REVERSAL',1,64,'2026-12-02'::date + day_shift,demo_actor,'2026-12-02 14:46:08.727441+00:00'::timestamptz + day_shift * interval '1 day',44,NULL),
        (71,7,2,NULL,'INVENTORY_ADJUSTMENT',2,NULL,'2026-12-02'::date + day_shift,demo_actor,'2026-12-02 14:46:08.794674+00:00'::timestamptz + day_shift * interval '1 day',NULL,1),
        (72,7,2,NULL,'INVENTORY_ADJUSTMENT', -1,NULL,'2026-12-02'::date + day_shift,demo_actor,'2026-12-02 14:46:08.842896+00:00'::timestamptz + day_shift * interval '1 day',NULL,2),
        (73,12,1,NULL,'INVENTORY_ADJUSTMENT', -1,NULL,'2026-12-02'::date + day_shift,demo_actor,'2026-12-02 14:46:08.935134+00:00'::timestamptz + day_shift * interval '1 day',NULL,4),
        (74,7,3,NULL,'INVENTORY_ADJUSTMENT',12,NULL,'2026-12-02'::date + day_shift,demo_actor,'2026-12-02 14:46:08.986960+00:00'::timestamptz + day_shift * interval '1 day',NULL,5);

    -- financial_titles: 19 registros fictícios.
    INSERT INTO erp.financial_titles (id,purchase_id,kind,amount,due_on,status,created_by,created_at,cancelled_at,cancelled_by,sale_id) OVERRIDING SYSTEM VALUE VALUES
        (1,1,'PAYABLE',120660.00,'2026-12-17'::date + day_shift,'SETTLED',demo_actor,'2026-12-02 14:46:06.653934+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL,NULL),
        (2,2,'PAYABLE',32176.00,'2026-12-01'::date + day_shift,'OPEN',demo_actor,'2026-12-02 14:46:06.731194+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL,NULL),
        (3,3,'PAYABLE',9120.00,'2026-12-12'::date + day_shift,'OPEN',demo_actor,'2026-12-02 14:46:06.810988+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL,NULL),
        (4,4,'PAYABLE',90.00,'2026-11-29'::date + day_shift,'OPEN',demo_actor,'2026-12-02 14:46:06.867360+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL,NULL),
        (5,5,'PAYABLE',520.00,'2026-12-02'::date + day_shift,'SETTLED',demo_actor,'2026-12-02 14:46:06.915158+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL,NULL),
        (6,6,'PAYABLE',88.00,'2026-12-02'::date + day_shift,'OPEN',demo_actor,'2026-12-02 14:46:06.971493+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL,NULL),
        (7,7,'PAYABLE',1120.00,'2026-12-16'::date + day_shift,'OPEN',demo_actor,'2026-12-02 14:46:07.029399+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL,NULL),
        (8,10,'PAYABLE',44.00,'2026-12-12'::date + day_shift,'CANCELLED',demo_actor,'2026-12-02 14:46:07.145731+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:07.176131+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,NULL),
        (9,NULL,'RECEIVABLE',449.90,'2026-12-09'::date + day_shift,'OPEN',demo_actor,'2026-12-02 14:46:07.431319+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL,2),
        (10,NULL,'RECEIVABLE',899.90,'2026-11-30'::date + day_shift,'SETTLED',demo_actor,'2026-12-02 14:46:07.485551+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL,3),
        (11,NULL,'RECEIVABLE',69.90,'2026-12-01'::date + day_shift,'OPEN',demo_actor,'2026-12-02 14:46:07.552898+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL,4),
        (12,NULL,'RECEIVABLE',229.90,'2026-12-02'::date + day_shift,'OPEN',demo_actor,'2026-12-02 14:46:07.610200+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL,5),
        (13,NULL,'RECEIVABLE',49.90,'2026-12-09'::date + day_shift,'CANCELLED',demo_actor,'2026-12-02 14:46:07.715407+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:07.739517+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,7),
        (14,NULL,'RECEIVABLE',3159.40,'2026-12-12'::date + day_shift,'OPEN',demo_actor,'2026-12-02 14:46:07.920880+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL,8),
        (15,NULL,'RECEIVABLE',3159.40,'2026-12-12'::date + day_shift,'OPEN',demo_actor,'2026-12-02 14:46:08.007827+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL,9),
        (16,NULL,'RECEIVABLE',3159.40,'2026-12-12'::date + day_shift,'OPEN',demo_actor,'2026-12-02 14:46:08.140654+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL,10),
        (17,NULL,'RECEIVABLE',3159.40,'2026-12-12'::date + day_shift,'SETTLED',demo_actor,'2026-12-02 14:46:08.283987+00:00'::timestamptz + day_shift * interval '1 day',NULL,NULL,11),
        (18,NULL,'RECEIVABLE',3159.40,'2026-12-09'::date + day_shift,'CANCELLED',demo_actor,'2026-12-02 14:46:08.516690+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:08.580534+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,12),
        (19,NULL,'RECEIVABLE',3159.40,'2026-12-09'::date + day_shift,'CANCELLED',demo_actor,'2026-12-02 14:46:08.636473+00:00'::timestamptz + day_shift * interval '1 day','2026-12-02 14:46:08.727441+00:00'::timestamptz + day_shift * interval '1 day',demo_actor,13);

    -- settlements: 6 registros fictícios.
    INSERT INTO erp.settlements (id,title_id,kind,amount,request_key,settled_on,method,notes,created_by,created_at,status,reversed_on,reversed_by,reversed_at,reversal_key,reversal_reason) OVERRIDING SYSTEM VALUE VALUES
        (1,1,'PAYABLE',120660.00,'67b25319b94652a1b597e84a99a562c0'::uuid,'2026-11-24'::date + day_shift,'TRANSFER','Operação fictícia para demonstração local',demo_actor,'2026-12-02 14:46:07.237494+00:00'::timestamptz + day_shift * interval '1 day','ACTIVE',NULL,NULL,NULL,NULL,NULL),
        (2,2,'PAYABLE',32176.00,'001c1464f9d357f1affbdf856a1cb3a8'::uuid,'2026-11-28'::date + day_shift,'PIX','Operação fictícia para demonstração local',demo_actor,'2026-12-02 14:46:07.287100+00:00'::timestamptz + day_shift * interval '1 day','REVERSED','2026-12-02'::date + day_shift,demo_actor,'2026-12-02 14:46:07.308502+00:00'::timestamptz + day_shift * interval '1 day','319555c2da885b279ecefb0ddd33cec1'::uuid,'Demonstração: correção do meio de pagamento e reabertura'),
        (3,5,'PAYABLE',520.00,'af239cc5448a54ca977d7e0d1c1e6cdd'::uuid,'2026-12-02'::date + day_shift,'PIX','Operação fictícia para demonstração local',demo_actor,'2026-12-02 14:46:07.347139+00:00'::timestamptz + day_shift * interval '1 day','ACTIVE',NULL,NULL,NULL,NULL,NULL),
        (4,10,'RECEIVABLE',899.90,'4fe66324aa8a547ea3168aa194a57171'::uuid,'2026-12-02'::date + day_shift,'CARD','Operação fictícia para demonstração local',demo_actor,'2026-12-02 14:46:07.787185+00:00'::timestamptz + day_shift * interval '1 day','ACTIVE',NULL,NULL,NULL,NULL,NULL),
        (5,9,'RECEIVABLE',449.90,'dc07dfa16c3f540095bdb540fbfe2129'::uuid,'2026-11-30'::date + day_shift,'CASH','Operação fictícia para demonstração local',demo_actor,'2026-12-02 14:46:07.840004+00:00'::timestamptz + day_shift * interval '1 day','REVERSED','2026-12-02'::date + day_shift,demo_actor,'2026-12-02 14:46:07.868251+00:00'::timestamptz + day_shift * interval '1 day','37024adce2ae55d1aa249145d5490b21'::uuid,'Demonstração: correção do meio de pagamento e reabertura'),
        (6,17,'RECEIVABLE',3159.40,'8d9a8079af175e7e8bf908cbea05319c'::uuid,'2026-12-02'::date + day_shift,'TRANSFER','Operação fictícia para demonstração local',demo_actor,'2026-12-02 14:46:08.450539+00:00'::timestamptz + day_shift * interval '1 day','ACTIVE',NULL,NULL,NULL,NULL,NULL);

    -- financial_events: 8 registros fictícios.
    INSERT INTO erp.financial_events (id,settlement_id,action,operation_key,business_on,actor_id,notes,occurred_at) OVERRIDING SYSTEM VALUE VALUES
        (1,1,'SETTLED','67b25319b94652a1b597e84a99a562c0'::uuid,'2026-11-24'::date + day_shift,demo_actor,'Operação fictícia para demonstração local','2026-12-02 14:46:07.237494+00:00'::timestamptz + day_shift * interval '1 day'),
        (2,2,'SETTLED','001c1464f9d357f1affbdf856a1cb3a8'::uuid,'2026-11-28'::date + day_shift,demo_actor,'Operação fictícia para demonstração local','2026-12-02 14:46:07.287100+00:00'::timestamptz + day_shift * interval '1 day'),
        (3,2,'REVERSED','319555c2da885b279ecefb0ddd33cec1'::uuid,'2026-12-02'::date + day_shift,demo_actor,'Demonstração: correção do meio de pagamento e reabertura','2026-12-02 14:46:07.308502+00:00'::timestamptz + day_shift * interval '1 day'),
        (4,3,'SETTLED','af239cc5448a54ca977d7e0d1c1e6cdd'::uuid,'2026-12-02'::date + day_shift,demo_actor,'Operação fictícia para demonstração local','2026-12-02 14:46:07.347139+00:00'::timestamptz + day_shift * interval '1 day'),
        (5,4,'SETTLED','4fe66324aa8a547ea3168aa194a57171'::uuid,'2026-12-02'::date + day_shift,demo_actor,'Operação fictícia para demonstração local','2026-12-02 14:46:07.787185+00:00'::timestamptz + day_shift * interval '1 day'),
        (6,5,'SETTLED','dc07dfa16c3f540095bdb540fbfe2129'::uuid,'2026-11-30'::date + day_shift,demo_actor,'Operação fictícia para demonstração local','2026-12-02 14:46:07.840004+00:00'::timestamptz + day_shift * interval '1 day'),
        (7,5,'REVERSED','37024adce2ae55d1aa249145d5490b21'::uuid,'2026-12-02'::date + day_shift,demo_actor,'Demonstração: correção do meio de pagamento e reabertura','2026-12-02 14:46:07.868251+00:00'::timestamptz + day_shift * interval '1 day'),
        (8,6,'SETTLED','8d9a8079af175e7e8bf908cbea05319c'::uuid,'2026-12-02'::date + day_shift,demo_actor,'Operação fictícia para demonstração local','2026-12-02 14:46:08.450539+00:00'::timestamptz + day_shift * interval '1 day');

    -- catalog_audit: 36 registros fictícios.
    INSERT INTO erp.catalog_audit (id,actor_id,entity,record_id,action,before_data,after_data,occurred_at) OVERRIDING SYSTEM VALUE VALUES
        (1,demo_actor,'categories',1,'create',NULL,'{"id": 1, "name": "Demo · Processadores", "active": true, "created_at": "2026-12-02 14:46:05.854785+00:00", "created_by": 1, "updated_at": "2026-12-02 14:46:05.854785+00:00"}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:05.854785+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:05.854785+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:05.854785+00:00'::timestamptz + day_shift * interval '1 day'),
        (2,demo_actor,'categories',2,'create',NULL,'{"id": 2, "name": "Demo · Placas-mãe", "active": true, "created_at": "2026-12-02 14:46:05.879190+00:00", "created_by": 1, "updated_at": "2026-12-02 14:46:05.879190+00:00"}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:05.879190+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:05.879190+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:05.879190+00:00'::timestamptz + day_shift * interval '1 day'),
        (3,demo_actor,'categories',3,'create',NULL,'{"id": 3, "name": "Demo · Memórias", "active": true, "created_at": "2026-12-02 14:46:05.901172+00:00", "created_by": 1, "updated_at": "2026-12-02 14:46:05.901172+00:00"}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:05.901172+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:05.901172+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:05.901172+00:00'::timestamptz + day_shift * interval '1 day'),
        (4,demo_actor,'categories',4,'create',NULL,'{"id": 4, "name": "Demo · Armazenamento", "active": true, "created_at": "2026-12-02 14:46:05.918563+00:00", "created_by": 1, "updated_at": "2026-12-02 14:46:05.918563+00:00"}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:05.918563+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:05.918563+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:05.918563+00:00'::timestamptz + day_shift * interval '1 day'),
        (5,demo_actor,'categories',5,'create',NULL,'{"id": 5, "name": "Demo · Energia e gabinetes", "active": true, "created_at": "2026-12-02 14:46:05.936120+00:00", "created_by": 1, "updated_at": "2026-12-02 14:46:05.936120+00:00"}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:05.936120+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:05.936120+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:05.936120+00:00'::timestamptz + day_shift * interval '1 day'),
        (6,demo_actor,'categories',6,'create',NULL,'{"id": 6, "name": "Demo · Periféricos", "active": true, "created_at": "2026-12-02 14:46:05.953725+00:00", "created_by": 1, "updated_at": "2026-12-02 14:46:05.953725+00:00"}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:05.953725+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:05.953725+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:05.953725+00:00'::timestamptz + day_shift * interval '1 day'),
        (7,demo_actor,'customers',1,'create',NULL,'{"id": 1, "name": "Demo · Ana Costa", "email": "cliente0@example.invalid", "phone": null, "active": true, "created_at": "2026-12-02 14:46:05.974583+00:00", "created_by": 1, "updated_at": "2026-12-02 14:46:05.974583+00:00"}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:05.974583+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:05.974583+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:05.974583+00:00'::timestamptz + day_shift * interval '1 day'),
        (8,demo_actor,'customers',2,'create',NULL,'{"id": 2, "name": "Demo · Bruno Lima", "email": "cliente1@example.invalid", "phone": null, "active": true, "created_at": "2026-12-02 14:46:05.999500+00:00", "created_by": 1, "updated_at": "2026-12-02 14:46:05.999500+00:00"}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:05.999500+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:05.999500+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:05.999500+00:00'::timestamptz + day_shift * interval '1 day'),
        (9,demo_actor,'customers',3,'create',NULL,'{"id": 3, "name": "Demo · Carla Souza", "email": "cliente2@example.invalid", "phone": null, "active": true, "created_at": "2026-12-02 14:46:06.023109+00:00", "created_by": 1, "updated_at": "2026-12-02 14:46:06.023109+00:00"}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.023109+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.023109+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.023109+00:00'::timestamptz + day_shift * interval '1 day'),
        (10,demo_actor,'customers',4,'create',NULL,'{"id": 4, "name": "Demo · Daniel Alves", "email": "cliente3@example.invalid", "phone": null, "active": true, "created_at": "2026-12-02 14:46:06.045969+00:00", "created_by": 1, "updated_at": "2026-12-02 14:46:06.045969+00:00"}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.045969+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.045969+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.045969+00:00'::timestamptz + day_shift * interval '1 day'),
        (11,demo_actor,'customers',5,'create',NULL,'{"id": 5, "name": "Demo · Escola Horizonte", "email": "cliente4@example.invalid", "phone": null, "active": true, "created_at": "2026-12-02 14:46:06.066223+00:00", "created_by": 1, "updated_at": "2026-12-02 14:46:06.066223+00:00"}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.066223+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.066223+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.066223+00:00'::timestamptz + day_shift * interval '1 day'),
        (12,demo_actor,'customers',6,'create',NULL,'{"id": 6, "name": "Demo · Oficina Digital", "email": "cliente5@example.invalid", "phone": null, "active": true, "created_at": "2026-12-02 14:46:06.084485+00:00", "created_by": 1, "updated_at": "2026-12-02 14:46:06.084485+00:00"}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.084485+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.084485+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.084485+00:00'::timestamptz + day_shift * interval '1 day'),
        (13,demo_actor,'suppliers',1,'create',NULL,'{"id": 1, "name": "Demo · Atlas Componentes", "email": "fornecedor0@example.invalid", "phone": null, "active": true, "created_at": "2026-12-02 14:46:06.102545+00:00", "created_by": 1, "updated_at": "2026-12-02 14:46:06.102545+00:00"}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.102545+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.102545+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.102545+00:00'::timestamptz + day_shift * interval '1 day'),
        (14,demo_actor,'suppliers',2,'create',NULL,'{"id": 2, "name": "Demo · Aurora Distribuidora", "email": "fornecedor1@example.invalid", "phone": null, "active": true, "created_at": "2026-12-02 14:46:06.121120+00:00", "created_by": 1, "updated_at": "2026-12-02 14:46:06.121120+00:00"}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.121120+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.121120+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.121120+00:00'::timestamptz + day_shift * interval '1 day'),
        (15,demo_actor,'suppliers',3,'create',NULL,'{"id": 3, "name": "Demo · Norte Periféricos", "email": "fornecedor2@example.invalid", "phone": null, "active": true, "created_at": "2026-12-02 14:46:06.141456+00:00", "created_by": 1, "updated_at": "2026-12-02 14:46:06.141456+00:00"}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.141456+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.141456+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.141456+00:00'::timestamptz + day_shift * interval '1 day'),
        (16,demo_actor,'suppliers',4,'create',NULL,'{"id": 4, "name": "Demo · Horizonte Tecnologia", "email": "fornecedor3@example.invalid", "phone": null, "active": true, "created_at": "2026-12-02 14:46:06.165736+00:00", "created_by": 1, "updated_at": "2026-12-02 14:46:06.165736+00:00"}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.165736+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.165736+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.165736+00:00'::timestamptz + day_shift * interval '1 day'),
        (17,demo_actor,'stock_locations',1,'create',NULL,'{"id": 1, "name": "Demo · Almoxarifado A", "active": true, "created_at": "2026-12-02 14:46:06.190167+00:00", "created_by": 1, "updated_at": "2026-12-02 14:46:06.190167+00:00"}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.190167+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.190167+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.190167+00:00'::timestamptz + day_shift * interval '1 day'),
        (18,demo_actor,'stock_locations',2,'create',NULL,'{"id": 2, "name": "Demo · Vitrine B", "active": true, "created_at": "2026-12-02 14:46:06.214187+00:00", "created_by": 1, "updated_at": "2026-12-02 14:46:06.214187+00:00"}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.214187+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.214187+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.214187+00:00'::timestamptz + day_shift * interval '1 day'),
        (19,demo_actor,'stock_locations',3,'create',NULL,'{"id": 3, "name": "Demo · Bancada técnica", "active": true, "created_at": "2026-12-02 14:46:06.237092+00:00", "created_by": 1, "updated_at": "2026-12-02 14:46:06.237092+00:00"}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.237092+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.237092+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.237092+00:00'::timestamptz + day_shift * interval '1 day'),
        (20,demo_actor,'products',1,'create',NULL,'{"id": 1, "sku": "DEMO-CPU-01", "name": "Demo · Processador 6 núcleos", "active": true, "created_at": "2026-12-02 14:46:06.253869+00:00", "created_by": 1, "sale_price": "899.90", "updated_at": "2026-12-02 14:46:06.253869+00:00", "category_id": 1, "minimum_stock": 5}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.253869+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.253869+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.253869+00:00'::timestamptz + day_shift * interval '1 day'),
        (21,demo_actor,'products',2,'create',NULL,'{"id": 2, "sku": "DEMO-MB-01", "name": "Demo · Placa-mãe AM4", "active": true, "created_at": "2026-12-02 14:46:06.275611+00:00", "created_by": 1, "sale_price": "649.90", "updated_at": "2026-12-02 14:46:06.275611+00:00", "category_id": 2, "minimum_stock": 5}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.275611+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.275611+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.275611+00:00'::timestamptz + day_shift * interval '1 day'),
        (22,demo_actor,'products',3,'create',NULL,'{"id": 3, "sku": "DEMO-RAM-16", "name": "Demo · Memória RAM 16 GB", "active": true, "created_at": "2026-12-02 14:46:06.298402+00:00", "created_by": 1, "sale_price": "279.90", "updated_at": "2026-12-02 14:46:06.298402+00:00", "category_id": 3, "minimum_stock": 5}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.298402+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.298402+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.298402+00:00'::timestamptz + day_shift * interval '1 day'),
        (23,demo_actor,'products',4,'create',NULL,'{"id": 4, "sku": "DEMO-SSD-1T", "name": "Demo · SSD NVMe 1 TB", "active": true, "created_at": "2026-12-02 14:46:06.319803+00:00", "created_by": 1, "sale_price": "449.90", "updated_at": "2026-12-02 14:46:06.319803+00:00", "category_id": 4, "minimum_stock": 5}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.319803+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.319803+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.319803+00:00'::timestamptz + day_shift * interval '1 day'),
        (24,demo_actor,'products',5,'create',NULL,'{"id": 5, "sku": "DEMO-PSU-650", "name": "Demo · Fonte 650 W", "active": true, "created_at": "2026-12-02 14:46:06.344465+00:00", "created_by": 1, "sale_price": "399.90", "updated_at": "2026-12-02 14:46:06.344465+00:00", "category_id": 5, "minimum_stock": 5}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.344465+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.344465+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.344465+00:00'::timestamptz + day_shift * interval '1 day'),
        (25,demo_actor,'products',6,'create',NULL,'{"id": 6, "sku": "DEMO-CASE-01", "name": "Demo · Gabinete ATX", "active": true, "created_at": "2026-12-02 14:46:06.369705+00:00", "created_by": 1, "sale_price": "299.90", "updated_at": "2026-12-02 14:46:06.369705+00:00", "category_id": 5, "minimum_stock": 5}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.369705+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.369705+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.369705+00:00'::timestamptz + day_shift * interval '1 day'),
        (26,demo_actor,'products',7,'create',NULL,'{"id": 7, "sku": "DEMO-MOUSE-01", "name": "Demo · Mouse óptico", "active": true, "created_at": "2026-12-02 14:46:06.393721+00:00", "created_by": 1, "sale_price": "69.90", "updated_at": "2026-12-02 14:46:06.393721+00:00", "category_id": 6, "minimum_stock": 5}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.393721+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.393721+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.393721+00:00'::timestamptz + day_shift * interval '1 day'),
        (27,demo_actor,'products',8,'create',NULL,'{"id": 8, "sku": "DEMO-KEY-01", "name": "Demo · Teclado mecânico", "active": true, "created_at": "2026-12-02 14:46:06.415157+00:00", "created_by": 1, "sale_price": "229.90", "updated_at": "2026-12-02 14:46:06.415157+00:00", "category_id": 6, "minimum_stock": 5}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.415157+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.415157+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.415157+00:00'::timestamptz + day_shift * interval '1 day'),
        (28,demo_actor,'products',9,'create',NULL,'{"id": 9, "sku": "DEMO-MON-24", "name": "Demo · Monitor 24 polegadas", "active": true, "created_at": "2026-12-02 14:46:06.433847+00:00", "created_by": 1, "sale_price": "799.90", "updated_at": "2026-12-02 14:46:06.433847+00:00", "category_id": 6, "minimum_stock": 5}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.433847+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.433847+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.433847+00:00'::timestamptz + day_shift * interval '1 day'),
        (29,demo_actor,'products',10,'create',NULL,'{"id": 10, "sku": "DEMO-GPU-08", "name": "Demo · Placa de vídeo 8 GB", "active": true, "created_at": "2026-12-02 14:46:06.452788+00:00", "created_by": 1, "sale_price": "1799.90", "updated_at": "2026-12-02 14:46:06.452788+00:00", "category_id": 2, "minimum_stock": 5}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.452788+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.452788+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.452788+00:00'::timestamptz + day_shift * interval '1 day'),
        (30,demo_actor,'products',11,'create',NULL,'{"id": 11, "sku": "DEMO-COOL-01", "name": "Demo · Cooler para processador", "active": true, "created_at": "2026-12-02 14:46:06.471222+00:00", "created_by": 1, "sale_price": "139.90", "updated_at": "2026-12-02 14:46:06.471222+00:00", "category_id": 5, "minimum_stock": 5}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.471222+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.471222+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.471222+00:00'::timestamptz + day_shift * interval '1 day'),
        (31,demo_actor,'products',12,'create',NULL,'{"id": 12, "sku": "DEMO-USB-64", "name": "Demo · Pendrive 64 GB", "active": true, "created_at": "2026-12-02 14:46:06.494187+00:00", "created_by": 1, "sale_price": "49.90", "updated_at": "2026-12-02 14:46:06.494187+00:00", "category_id": 4, "minimum_stock": 5}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.494187+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.494187+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.494187+00:00'::timestamptz + day_shift * interval '1 day'),
        (32,demo_actor,'customers',7,'create',NULL,'{"id": 7, "name": "Demo · Arquivado · customers", "email": null, "phone": null, "active": false, "created_at": "2026-12-02 14:46:06.519110+00:00", "created_by": 1, "updated_at": "2026-12-02 14:46:06.519110+00:00"}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.519110+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.519110+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.519110+00:00'::timestamptz + day_shift * interval '1 day'),
        (33,demo_actor,'suppliers',5,'create',NULL,'{"id": 5, "name": "Demo · Arquivado · suppliers", "email": null, "phone": null, "active": false, "created_at": "2026-12-02 14:46:06.543472+00:00", "created_by": 1, "updated_at": "2026-12-02 14:46:06.543472+00:00"}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.543472+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.543472+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.543472+00:00'::timestamptz + day_shift * interval '1 day'),
        (34,demo_actor,'categories',7,'create',NULL,'{"id": 7, "name": "Demo · Arquivado · categories", "active": false, "created_at": "2026-12-02 14:46:06.566938+00:00", "created_by": 1, "updated_at": "2026-12-02 14:46:06.566938+00:00"}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.566938+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.566938+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.566938+00:00'::timestamptz + day_shift * interval '1 day'),
        (35,demo_actor,'stock_locations',4,'create',NULL,'{"id": 4, "name": "Demo · Arquivado · stock_locations", "active": false, "created_at": "2026-12-02 14:46:06.588254+00:00", "created_by": 1, "updated_at": "2026-12-02 14:46:06.588254+00:00"}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.588254+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.588254+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.588254+00:00'::timestamptz + day_shift * interval '1 day'),
        (36,demo_actor,'products',13,'create',NULL,'{"id": 13, "sku": "DEMO-OLD-01", "name": "Demo · Adaptador antigo", "active": false, "created_at": "2026-12-02 14:46:06.605976+00:00", "created_by": 1, "sale_price": "19.90", "updated_at": "2026-12-02 14:46:06.605976+00:00", "category_id": 6, "minimum_stock": 0}'::jsonb || jsonb_build_object('created_at','2026-12-02 14:46:06.605976+00:00'::timestamptz + day_shift * interval '1 day','created_by',demo_actor,'updated_at','2026-12-02 14:46:06.605976+00:00'::timestamptz + day_shift * interval '1 day'),'2026-12-02 14:46:06.605976+00:00'::timestamptz + day_shift * interval '1 day');

    -- Conferência independente: estoque, reservas, contagens, títulos e liquidações.
    IF EXISTS (SELECT 1 FROM erp.stock_positions p LEFT JOIN (SELECT product_id,location_id,sum(quantity) n FROM erp.stock_movements GROUP BY 1,2) m USING(product_id,location_id) LEFT JOIN (SELECT product_id,location_id,sum(quantity) n FROM erp.stock_reservations WHERE status='ACTIVE' GROUP BY 1,2) r USING(product_id,location_id) WHERE p.quantity<>coalesce(m.n,0) OR p.reserved<>coalesce(r.n,0)) THEN RAISE EXCEPTION 'Estoque ou reservas não conciliam.'; END IF;
    IF EXISTS (SELECT 1 FROM erp.inventory_counts c LEFT JOIN erp.stock_movements m ON m.inventory_count_id=c.id WHERE (c.delta=0 AND m.id IS NOT NULL) OR (c.delta<>0 AND (m.id IS NULL OR m.quantity<>c.delta))) THEN RAISE EXCEPTION 'Contagens não conciliam.'; END IF;
    IF EXISTS (SELECT 1 FROM erp.financial_titles f LEFT JOIN erp.purchases p ON p.id=f.purchase_id LEFT JOIN erp.sales s ON s.id=f.sale_id WHERE f.amount<>coalesce(p.total,s.total)) THEN RAISE EXCEPTION 'Títulos divergem das origens.'; END IF;
    IF EXISTS (SELECT 1 FROM erp.financial_titles f LEFT JOIN erp.settlements l ON l.title_id=f.id AND l.status='ACTIVE' GROUP BY f.id HAVING (f.status='SETTLED' AND count(l.id)<>1) OR (f.status<>'SETTLED' AND count(l.id)<>0)) THEN RAISE EXCEPTION 'Liquidações divergem do estado dos títulos.'; END IF;
    -- Reinício transacional das sequências comerciais, sem tocar a sequência users.
    FOREACH demo_table IN ARRAY ARRAY['categories','customers','suppliers','stock_locations','products','purchases','purchase_items','purchase_events','sales','sale_items','sale_events','assembly_orders','stock_reservations','assembly_events','inventory_counts','stock_movements','financial_titles','settlements','financial_events','catalog_audit'] LOOP
        sequence_name := pg_get_serial_sequence('erp.'||demo_table,'id');
        EXECUTE format('SELECT coalesce(max(id),0)+1 FROM erp.%I',demo_table) INTO next_identifier;
        EXECUTE format('ALTER SEQUENCE %s RESTART WITH %s',sequence_name,next_identifier);
    END LOOP;
    RAISE NOTICE 'Demonstração carregada e conciliada. Atualize o Streamlit; OAuth e contas reais preservados.';
END
$hml_demo$;
COMMIT;
