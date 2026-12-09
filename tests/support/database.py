"""Banco temporário vazio e app real com identidade fornecida só pelo AppTest."""

from pathlib import Path
import time
import unittest
import uuid

from dotenv import dotenv_values
import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from streamlit.testing.v1 import AppTest

from erp.core.identity import GoogleIdentity
from erp.core.database import Database
from erp.modules.catalogs import CatalogRegistry
from erp.modules.inventory.service import InventoryService


ROOT = Path(__file__).resolve().parents[2]


class DatabaseTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        config = dotenv_values(ROOT / ".env")
        if not config.get("SIT_DATABASE_URL"):
            raise unittest.SkipTest("Configure a credencial local restrita antes da integração.")
        app = conninfo_to_dict(config["SIT_DATABASE_URL"])
        if app.get("host") not in {"127.0.0.1","localhost","::1"}:
            raise unittest.SkipTest("Integração permitida somente no PostgreSQL local.")
        cls.admin_config = dict(host="127.0.0.1",port=int(config["POSTGRES_PORT"]),
                                user=config["POSTGRES_USER"],password=config["POSTGRES_PASSWORD"],dbname="postgres")
        cls.name = "sit_test_" + uuid.uuid4().hex[:12]
        with psycopg.connect(**cls.admin_config,autocommit=True) as admin:
            admin.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(cls.name)))
        cls.addClassCleanup(cls.drop_database)
        with psycopg.connect(**{**cls.admin_config,"dbname":cls.name}) as admin:
            admin.execute("CREATE SCHEMA sit_internal; REVOKE ALL ON SCHEMA sit_internal FROM PUBLIC; "
                          "CREATE TABLE sit_internal.schema_migrations(version text PRIMARY KEY)")
            for path in sorted((ROOT / "db/migrations").glob("*.sql")):
                source = path.read_text()
                if path.name == "0002_catalog_access.sql":
                    # Papel global já provisionado no cluster. Grants/DDL são por banco.
                    source = source[source.index("GRANT USAGE ON SCHEMA erp"):]
                admin.execute(source)
        app["dbname"] = cls.name
        cls.url = make_conninfo(**app)
        cls.database = Database(cls.url)
        cls.email = "catalog-test@example.invalid"
        cls.identity = GoogleIdentity("catalog-test",cls.email,"Teste isolado",time.time()+1800)
        cls.service = CatalogRegistry(cls.database,[cls.email])
        cls.inventory = InventoryService(cls.database,[cls.email])

    @classmethod
    def drop_database(cls):
        with psycopg.connect(**cls.admin_config,autocommit=True) as admin:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(cls.name)))

    def admin(self):
        return psycopg.connect(**{**self.admin_config,"dbname":self.name})

    def app(self):
        app = AppTest.from_file(str(ROOT / "app.py"),default_timeout=15)
        # Os testes cadastrais começam aqui; no servidor a página inicial é Início.
        app.session_state["module"] = "Cadastros"
        app.secrets["auth"] = {"redirect_uri":"http://localhost:8501/oauth2callback","cookie_secret":"test-only",
                               "client_id":"test-client","client_secret":"test-secret",
                               "server_metadata_url":"https://accounts.google.com/.well-known/openid-configuration"}
        app.secrets["access"] = {"allowed_emails":[self.email]}
        app.secrets["database"] = {"url":self.url}
        app.user = {"is_logged_in":True,"iss":"https://accounts.google.com","email_verified":True,
                    "sub":self.identity.subject,"email":self.email,"name":"Teste","exp":time.time()+1800}
        return app
