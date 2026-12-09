"""Uma conexão/transação por caso de uso; credencial administrativa é recusada."""

from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row


class Database:
    def __init__(self, url):
        self._url = url

    @contextmanager
    def transaction(self):
        with psycopg.connect(self._url, connect_timeout=5, row_factory=dict_row) as connection:
            role = connection.execute(
                "SELECT rolsuper, rolcreatedb, rolcreaterole, rolbypassrls "
                "FROM pg_roles WHERE rolname = current_user"
            ).fetchone()
            if not role or any(role.values()):
                raise PermissionError("Use uma credencial restrita para a aplicação.")
            connection.execute("SET LOCAL statement_timeout = '10s'")
            connection.execute("SET LOCAL lock_timeout = '3s'")
            yield connection
