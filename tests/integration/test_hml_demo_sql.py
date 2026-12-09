"""SQLs HML devem recusar conexões locais antes de tocar nos dados."""

import psycopg

from tests.support.database import DatabaseTestCase, ROOT


SOURCES = [(ROOT / 'db/demo/hml' / name).read_text() for name in
           ('01_clear_hml_demo.sql', '02_populate_hml_demo.sql')]


class HmlDemoBoundaryTests(DatabaseTestCase):
    def test_hml_scripts_reject_local_database_and_preserve_user(self):
        with self.admin() as conn:
            conn.execute("INSERT INTO erp.users(google_subject,email,name) "
                         "VALUES ('hml-boundary','hml-boundary@example.invalid','Preservar')")
            before = conn.execute('SELECT * FROM erp.users').fetchall()
        for source in SOURCES:
            with self.subTest(script=source.splitlines()[0]):
                with self.assertRaisesRegex(psycopg.errors.RaiseException, 'HML: use a conexão administrativa'):
                    with self.admin() as conn:
                        conn.execute(source, prepare=False)
                with self.admin() as conn:
                    self.assertEqual(conn.execute('SELECT * FROM erp.users').fetchall(), before)

    def test_postgres_database_name_alone_does_not_allow_local_admin(self):
        for source in SOURCES:
            with self.assertRaisesRegex(psycopg.errors.RaiseException, 'HML: use a conexão administrativa'):
                with psycopg.connect(**self.admin_config) as conn:
                    conn.execute(source, prepare=False)

    def test_eight_migration_fixture_cycles_preserve_governance(self):
        """Somente o corpo SQL é ensaiado no banco temporário; guardas reais são testadas acima."""
        import hashlib
        def body(source):
            source=source[source.index('DO $hml_demo$'):source.rindex('COMMIT;')]
            start=source.index('    IF current_database()')
            end=source.index("    IF to_regclass('sit_internal.schema_migrations')",start)
            return source[:start]+source[end:]
        with self.admin() as conn:
            conn.execute('ALTER TABLE sit_internal.schema_migrations ADD COLUMN checksum text')
            for path in sorted((ROOT/'db/migrations').glob('*.sql')):
                conn.execute('INSERT INTO sit_internal.schema_migrations(version,checksum) VALUES (%s,%s)',(path.name,hashlib.sha256(path.read_bytes()).hexdigest()))
            actor=conn.execute("INSERT INTO erp.users(google_subject,email,name) VALUES ('preserve-governance','preserve@example.invalid','Preservar') RETURNING id").fetchone()[0]
            access=conn.execute("INSERT INTO erp.user_access(email,name,profile,demonstration,created_by,updated_by) VALUES ('demo@example.invalid','Preservar','ADMIN',true,%s,%s) RETURNING id",(actor,actor)).fetchone()[0]
            conn.execute("INSERT INTO erp.access_audit(actor_id,access_id,after_data) VALUES (%s,%s,'{}')",(actor,access))
            before=[conn.execute('SELECT * FROM erp.'+name+' ORDER BY id').fetchall() for name in ('user_access','access_audit')]
            for _ in range(2):
                conn.execute(body(SOURCES[1]),prepare=False)
                self.assertEqual(conn.execute('SELECT count(*) FROM erp.financial_titles').fetchone()[0],19)
                self.assertEqual(conn.execute('SELECT count(*) FROM erp.products').fetchone()[0],13)
                conn.execute(body(SOURCES[0]),prepare=False)
                self.assertEqual(conn.execute('SELECT count(*) FROM erp.products').fetchone()[0],0)
                self.assertEqual([conn.execute('SELECT * FROM erp.'+name+' ORDER BY id').fetchall() for name in ('user_access','access_audit')],before)
