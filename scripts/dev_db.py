"""Ferramentas locais de PostgreSQL; somente biblioteca padrão Python."""

import argparse
import hashlib
import os
from pathlib import Path
import secrets
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
COMPOSE = ["docker", "compose", "--project-directory", str(ROOT), "-f", str(ROOT / "docker-compose-dev.yml")]


def compose(*args, **kwargs):
    return subprocess.run(COMPOSE + list(args), cwd=ROOT, check=True, **kwargs)


def sql(source):
    # A senha é expandida dentro do container, nunca incluída nos argumentos locais.
    return compose(
        "exec", "-T", "db", "sh", "-c",
        'export PGPASSWORD="$POSTGRES_PASSWORD"; '
        'exec psql -X -h 127.0.0.1 -U "$POSTGRES_USER" '
        '-d "$POSTGRES_DB" -v ON_ERROR_STOP=1',
        input=source, text=True,
    )


def initialize():
    target = ROOT / ".env"
    try:
        # Criação exclusiva: jamais troca senha de ambiente já configurado.
        with open(target, "x", encoding="utf-8", opener=lambda path, flags: os.open(path, flags, 0o600)) as output:
            output.write(
                "POSTGRES_DB=sit_erp\nPOSTGRES_USER=sit_admin\n"
                f"POSTGRES_PASSWORD={secrets.token_hex(32)}\nPOSTGRES_PORT=5432\n"
            )
        print(".env criado com permissão 0600; senha não exibida.")
    except FileExistsError:
        print(".env já existe; preservado sem alterações.")


def migrate():
    migrations = sorted((ROOT / "db" / "migrations").glob("*.sql"))
    if not migrations:
        raise ValueError("Nenhuma migração encontrada.")
    statements = [
        "BEGIN;",
        "SELECT pg_advisory_xact_lock(73510427);",
        "CREATE SCHEMA IF NOT EXISTS sit_internal;",
        "REVOKE ALL ON SCHEMA sit_internal FROM PUBLIC;",
        "CREATE TABLE IF NOT EXISTS sit_internal.schema_migrations ("
        "version text PRIMARY KEY, checksum text NOT NULL, "
        "applied_at timestamptz NOT NULL DEFAULT now());",
    ]
    for path in migrations:
        version = path.name
        if not all(char.isalnum() or char in "_.-" for char in version):
            raise ValueError("Nome de migração inválido.")
        content = path.read_bytes()
        checksum = hashlib.sha256(content).hexdigest()
        statements.extend([
            f"SELECT EXISTS(SELECT 1 FROM sit_internal.schema_migrations WHERE version = '{version}') AS applied, "
            f"EXISTS(SELECT 1 FROM sit_internal.schema_migrations WHERE version = '{version}' AND checksum <> '{checksum}') AS changed \\gset",
            "\\if :changed",
            f"\\echo Migração aplicada foi alterada: {version}",
            # Erro SQL garante rollback e saída diferente de zero.
            "DO $$ BEGIN RAISE EXCEPTION 'Checksum de migração divergente'; END $$;",
            "\\endif",
            "\\if :applied",
            f"\\echo Já aplicada: {version}",
            "\\else",
            content.decode("utf-8"),
            f"INSERT INTO sit_internal.schema_migrations(version, checksum) VALUES ('{version}', '{checksum}');",
            "\\endif",
        ])
    statements.append("COMMIT;")
    sql("\n".join(statements))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["init", "up", "check", "migrate", "down"])
    command = parser.parse_args().command
    if command == "init":
        initialize()
    elif command == "up":
        compose("up", "-d", "--wait", "--wait-timeout", "90", "db")
    elif command == "check":
        sql("SELECT current_database(), current_user, current_setting('server_version'), "
            "current_setting('data_directory');\nSELECT 1 AS connection_ok;\n")
    elif command == "migrate":
        migrate()
    elif command == "down":
        compose("down")  # Preserva volume: nunca passa -v.


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError):
        print("Operação não concluída. Verifique o Docker e a configuração local; nenhum segredo foi exibido pelo script.", file=sys.stderr)
        sys.exit(1)
