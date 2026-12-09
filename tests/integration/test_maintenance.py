from contextlib import redirect_stdout
from io import StringIO
import json
import os
import secrets
import unittest
from unittest.mock import patch
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from tests.support.database import DatabaseTestCase,ROOT
from scripts.maintain_supabase import MaintenanceError,check_once,main


class MaintenanceIntegrationTests(DatabaseTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.monitor_name = "sit_monitor_test_"+uuid4().hex[:12]
        password = secrets.token_hex(24)
        with psycopg.connect(**{**cls.admin_config,"dbname":cls.name},autocommit=True) as admin:
            source = (ROOT / 'db/operations/maintenance.sql').read_text()
            admin.execute(source)
            admin.execute(source)  # Setup idempotente, sem papel LOGIN/segredo no SQL versionado.
            admin.execute(sql.SQL("CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {} IN ROLE sit_erp_monitor").format(
                sql.Identifier(cls.monitor_name),sql.Literal(password)))
        cls.addClassCleanup(cls.drop_monitor)
        cls.monitor_url = make_conninfo(host='127.0.0.1',port=cls.admin_config['port'],dbname=cls.name,user=cls.monitor_name,password=password)

    @classmethod
    def drop_monitor(cls):
        with psycopg.connect(**cls.admin_config,autocommit=True) as admin:
            admin.execute(sql.SQL('DROP ROLE {}').format(sql.Identifier(cls.monitor_name)))

    def test_probe_real_query_and_sanitized_cli_success(self):
        check_once(self.monitor_url,allow_local=True)
        output = StringIO()
        with patch.dict(os.environ,{"SUPABASE_MAINTENANCE_DSN":self.monitor_url}),redirect_stdout(output):
            self.assertEqual(main(['--allow-local']),0)
        self.assertEqual(json.loads(output.getvalue())["status"],"ok")
        self.assertNotIn(self.monitor_url,output.getvalue())

    def test_role_cannot_read_erp_write_probe_or_create_schema(self):
        for statement in ('SELECT * FROM erp.users','SELECT * FROM erp.financial_titles',
                          "UPDATE sit_maintenance.probe SET purpose='changed'",'DELETE FROM sit_maintenance.probe',
                          'CREATE TABLE sit_maintenance.extra(id int)','SELECT * FROM sit_internal.schema_migrations'):
            with self.subTest(statement=statement),self.assertRaises(psycopg.errors.InsufficientPrivilege):
                with psycopg.connect(self.monitor_url) as connection:
                    connection.execute(statement)

    def test_administrative_or_application_role_is_refused(self):
        with self.assertRaises(MaintenanceError):
            check_once(make_conninfo(**{**self.admin_config,'dbname':self.name}),allow_local=True)
        with self.assertRaises(MaintenanceError):
            check_once(self.url,allow_local=True)
