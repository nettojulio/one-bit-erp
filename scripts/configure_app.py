"""Provisiona somente a credencial local restrita da aplicação."""

import os
from pathlib import Path
import secrets
import sys
from urllib.parse import quote

from dotenv import dotenv_values
import psycopg
from psycopg import sql


ROOT = Path(__file__).resolve().parents[1]


def main():
    target = ROOT / ".env"
    config = dotenv_values(target)
    if config.get("SIT_DATABASE_URL"):
        print("Conexão da aplicação já configurada; credencial preservada.")
        return
    password = secrets.token_hex(32)
    database = config.get("POSTGRES_DB", "sit_erp")
    port = int(config.get("POSTGRES_PORT", "5432"))
    # SQL administrativo fica neste utilitário; nunca é importado pela aplicação.
    with psycopg.connect(
        host="127.0.0.1", port=port, dbname=database,
        user=config["POSTGRES_USER"], password=config["POSTGRES_PASSWORD"], connect_timeout=5,
    ) as connection:
        if connection.execute("SELECT 1 FROM pg_roles WHERE rolname='sit_erp_app'").fetchone():
            raise ValueError("Papel já existe sem configuração correspondente; não foi alterado.")
        connection.execute(sql.SQL(
            "CREATE ROLE sit_erp_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {}"
        ).format(sql.Literal(password)))
        connection.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO sit_erp_app").format(sql.Identifier(database)))
        connection.execute("GRANT sit_erp_catalog TO sit_erp_app")
    url = f"postgresql://sit_erp_app:{password}@127.0.0.1:{port}/{quote(database, safe='')}?sslmode=disable"
    with target.open("a", encoding="utf-8") as output:
        output.write(f"\nSIT_DATABASE_URL={url}\n")
    os.chmod(target, 0o600)
    print("Papel restrito criado e conexão adicionada ao .env; senha não exibida.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, psycopg.Error):
        print("Configuração não concluída. Confira banco ativo, migrações e .env. Nenhuma credencial foi exibida.", file=sys.stderr)
        sys.exit(1)
