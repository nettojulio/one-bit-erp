"""Importação e proteção de evidências não devem acessar o HML."""
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]


class HmlToolSafetyTests(unittest.TestCase):
    def test_import_does_not_connect_to_database(self):
        for name in ('populate_hml_demo','validate_hml_flows'):
            with self.subTest(script=name),patch('psycopg.connect',side_effect=AssertionError('Conexão inesperada')) as connect:
                spec=importlib.util.spec_from_file_location(name,ROOT/'scripts'/f'{name}.py')
                spec.loader.exec_module(importlib.util.module_from_spec(spec))
                connect.assert_not_called()

    def test_existing_evidence_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'evidence.json';path.write_text('preservar')
            result=subprocess.run([sys.executable,str(ROOT/'scripts/validate_hml_flows.py'),'--output',str(path)],capture_output=True,text=True)
            self.assertNotEqual(result.returncode,0)
            self.assertEqual(path.read_text(),'preservar')
            self.assertIn('ValueError',result.stderr)
            self.assertNotIn('postgresql://',result.stderr)
