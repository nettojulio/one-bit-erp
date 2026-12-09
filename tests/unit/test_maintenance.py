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

from scripts.maintain_supabase import MaintenanceError,check_once,main


class MaintenanceRulesTests(unittest.TestCase):
    def test_missing_or_insecure_configuration_rejected_before_connect(self):
        for dsn in ("","bad configuration", "host=remote.invalid sslmode=disable", "host=localhost", "host=localhost,remote.invalid sslmode=require",
                    "host=remote.invalid hostaddr=127.0.0.1 sslmode=require"):
            with self.subTest(dsn=dsn),patch('scripts.maintain_supabase.psycopg.connect') as connect:
                with self.assertRaises(MaintenanceError):
                    check_once(dsn)
                connect.assert_not_called()

    def test_missing_secret_fails_without_retry(self):
        output = StringIO()
        with patch.dict(os.environ,{"SUPABASE_MAINTENANCE_DSN":""}),redirect_stdout(output),patch('scripts.maintain_supabase.time.sleep') as sleep:
            self.assertEqual(main([]),1)
        self.assertEqual(json.loads(output.getvalue())["status"],"configuration")
        sleep.assert_not_called()

    def test_connection_failure_retries_and_never_prints_exception(self):
        output = StringIO()
        secret = "secret-that-must-not-appear"
        with patch('scripts.maintain_supabase.check_once',side_effect=psycopg.OperationalError(secret)) as check, \
                patch('scripts.maintain_supabase.time.sleep') as sleep,redirect_stdout(output):
            self.assertEqual(main([]),1)
        self.assertEqual(check.call_count,3)
        self.assertEqual(sleep.call_count,2)
        self.assertNotIn(secret,output.getvalue())
        rows = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual([r["attempt"] for r in rows],[1,2,3])
        self.assertTrue(all(r["status"] == "connection" for r in rows))

    def test_database_permission_failure_is_not_retried_or_printed(self):
        output = StringIO()
        with patch('scripts.maintain_supabase.check_once',side_effect=psycopg.errors.InsufficientPrivilege("sensitive-host")) as check,redirect_stdout(output):
            self.assertEqual(main([]),1)
        self.assertEqual(check.call_count,1)
        self.assertNotIn("sensitive-host",output.getvalue())
        self.assertEqual(json.loads(output.getvalue())["status"],"database")

    def test_transient_failure_then_success(self):
        output = StringIO()
        with patch('scripts.maintain_supabase.check_once',side_effect=[psycopg.OperationalError(),None]), \
                patch('scripts.maintain_supabase.time.sleep'),redirect_stdout(output):
            self.assertEqual(main([]),0)
        self.assertEqual(json.loads(output.getvalue().splitlines()[-1])["status"],"ok")


