"""Scripts de demonstração executáveis no DataGrip, sempre em banco temporário."""

import hashlib
import json
import time

import psycopg
from psycopg import sql

from erp.core.identity import GoogleIdentity
from erp.modules.finance.service import FinanceService
from tests.support.database import DatabaseTestCase, ROOT


CLEAR = (ROOT / 'db/demo/01_clear_local_demo.sql').read_text()
POPULATE = (ROOT / 'db/demo/02_populate_local_demo.sql').read_text()
TABLES = ('categories','customers','suppliers','stock_locations','products','stock_positions',
          'purchases','purchase_items','purchase_events','sales','sale_items','sale_events',
          'assembly_orders','stock_reservations','assembly_events','inventory_counts',
          'stock_movements','financial_titles','settlements','financial_events','catalog_audit')
EXPECTED = dict(categories=7,customers=7,suppliers=5,stock_locations=4,products=13,stock_positions=29,
                purchases=10,purchase_items=35,purchase_events=20,sales=13,sale_items=44,sale_events=30,
                assembly_orders=6,stock_reservations=36,assembly_events=14,inventory_counts=5,
                stock_movements=74,financial_titles=19,settlements=6,financial_events=8,catalog_audit=36)


class DemoSQLTests(DatabaseTestCase):
    def execute(self, source):
        with self.admin() as conn:
            conn.execute(source, prepare=False)

    def setUp(self):
        self.execute(CLEAR)
        with self.admin() as conn:
            conn.execute('DELETE FROM erp.users')
            self.saved_user = conn.execute("INSERT INTO erp.users(google_subject,email,name,active) "
                "VALUES ('sql-preserved','preserved@example.invalid','Usuário preservado',false) RETURNING *").fetchone()
            conn.execute("INSERT INTO sit_internal.schema_migrations(version) VALUES ('sql-demo-test-marker') ON CONFLICT DO NOTHING")

    def counts(self):
        with self.admin() as conn:
            return {name:conn.execute(sql.SQL('SELECT count(*) FROM erp.{}').format(sql.Identifier(name))).fetchone()[0]
                    for name in TABLES}

    def state(self):
        with self.admin() as conn:
            return {name:hashlib.sha256(json.dumps(conn.execute(sql.SQL(
                'SELECT to_jsonb(t)::text FROM erp.{} t ORDER BY to_jsonb(t)::text').format(sql.Identifier(name))).fetchall()).encode()).hexdigest()
                for name in TABLES+('users',)}

    def test_full_cycle_preserves_users_schema_and_next_ids(self):
        with self.admin() as conn:
            grants = conn.execute("SELECT oid,relacl FROM pg_class WHERE relnamespace='erp'::regnamespace ORDER BY oid").fetchall()
        for _ in range(2):
            self.execute(POPULATE)
            self.assertEqual(self.counts(),EXPECTED)
            identity = GoogleIdentity('local-demo-v1','local-demo@example.invalid','Demonstração local · dados fictícios',time.time()+600)
            reconciliation = FinanceService(self.database,[identity.email]).reconcile(identity)
            self.assertEqual(reconciliation,dict(checked=19,inconsistent=0))
            with self.admin() as conn:
                conn.execute("SET LOCAL TIME ZONE 'America/Fortaleza'")
                self.assertEqual(conn.execute("SELECT * FROM erp.users WHERE google_subject='sql-preserved'").fetchone(),self.saved_user)
                self.assertEqual(conn.execute("SELECT oid,relacl FROM pg_class WHERE relnamespace='erp'::regnamespace ORDER BY oid").fetchall(),grants)
                self.assertEqual(conn.execute('SELECT version FROM sit_internal.schema_migrations').fetchall(),[('sql-demo-test-marker',)])
                self.assertEqual(conn.execute("SELECT count(*) FROM erp.catalog_audit WHERE after_data IS NOT NULL AND (after_data->>'created_by')::bigint <> actor_id").fetchone()[0],0)
                self.assertEqual(conn.execute("SELECT min(due_on-current_date), max(due_on-current_date) FROM erp.purchases").fetchone(),(-3,15))
                for table in TABLES:
                    if table=='stock_positions':continue
                    max_id=conn.execute(sql.SQL('SELECT max(id) FROM erp.{}').format(sql.Identifier(table))).fetchone()[0]
                    seq=conn.execute('SELECT pg_get_serial_sequence(%s,%s)',('erp.'+table,'id')).fetchone()[0]
                    self.assertEqual(conn.execute('SELECT nextval(%s::regclass)',(seq,)).fetchone()[0],max_id+1)
            self.execute(CLEAR)
            self.assertTrue(all(n==0 for n in self.counts().values()))
            with self.admin() as conn:
                self.assertEqual(conn.execute('SELECT count(*) FROM erp.cash_movements').fetchone()[0],0)
                self.assertEqual(conn.execute("SELECT * FROM erp.users WHERE google_subject='sql-preserved'").fetchone(),self.saved_user)
        self.execute(CLEAR)  # Limpeza vazia também é válida.

    def test_nonempty_seed_is_rejected_without_changes(self):
        self.execute(POPULATE)
        before=self.state()
        with self.assertRaisesRegex(psycopg.errors.RaiseException,'Execute primeiro'):
            self.execute(POPULATE)
        self.assertEqual(self.state(),before)

    def test_error_in_middle_of_load_rolls_back_all_rows(self):
        before=self.state()
        with self.admin() as conn:
            conn.execute("CREATE FUNCTION erp.fail_demo_load() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'falha induzida'; END $$; "
                         "CREATE TRIGGER fail_demo BEFORE INSERT ON erp.sales FOR EACH ROW EXECUTE FUNCTION erp.fail_demo_load()")
        try:
            with self.assertRaisesRegex(psycopg.errors.RaiseException,'falha induzida'):
                self.execute(POPULATE)
            self.assertEqual(self.state(),before)
        finally:
            with self.admin() as conn:
                conn.execute('DROP TRIGGER fail_demo ON erp.sales; DROP FUNCTION erp.fail_demo_load()')

    def test_application_role_is_rejected_before_clearing_or_loading(self):
        self.execute(POPULATE)
        before=self.state()
        for source in (CLEAR,POPULATE):
            with self.assertRaisesRegex(psycopg.errors.RaiseException,'conexão administrativa local sit_admin'):
                with self.admin() as conn:
                    conn.execute('SET ROLE sit_erp_catalog')
                    conn.execute(source,prepare=False)
            self.assertEqual(self.state(),before)

    def test_wrong_database_is_rejected(self):
        # Outro banco vazio, sem tabelas: a proteção deve atuar antes de qualquer DDL/DML.
        name='sit_demo_denied_'+self.name.removeprefix('sit_test_')
        config={**self.admin_config,'dbname':'postgres'}
        with psycopg.connect(**config,autocommit=True) as conn:
            conn.execute(sql.SQL('CREATE DATABASE {} TEMPLATE template0').format(sql.Identifier(name)))
        try:
            for source in (CLEAR,POPULATE):
                with self.assertRaisesRegex(psycopg.errors.RaiseException,'Script exclusivo do banco local'):
                    with psycopg.connect(**{**config,'dbname':name}) as conn:
                        conn.execute(source,prepare=False)
        finally:
            with psycopg.connect(**config,autocommit=True) as conn:
                conn.execute(sql.SQL('DROP DATABASE {} WITH (FORCE)').format(sql.Identifier(name)))
