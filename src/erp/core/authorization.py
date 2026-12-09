"""Fronteira comum de autorização e transação dos serviços."""

from contextlib import contextmanager

import psycopg

from erp.core.identity import AccessDenied
from erp.core.errors import ServiceError


class AuthorizedService:
    def __init__(self, database, allowed_emails):
        self.database = database
        self.allowed_emails = tuple(allowed_emails)

    @contextmanager
    def _authorized(self, identity):
        if identity is None:
            raise AccessDenied("É necessário entrar com Google.")
        identity.require_access(self.allowed_emails)
        try:
            with self.database.transaction() as connection:
                user = connection.execute(
                    "INSERT INTO erp.users(google_subject,email,name) VALUES (%s,%s,%s) "
                    "ON CONFLICT (google_subject) DO UPDATE SET email=excluded.email,name=excluded.name "
                    "RETURNING id, active", (identity.subject,identity.email,identity.name),
                ).fetchone()
                if not user["active"]:
                    raise AccessDenied("Seu acesso foi desativado. Contate o responsável pelo projeto.")
                access = connection.execute(
                    "SELECT active, demonstration FROM erp.user_access WHERE email=%s", (identity.email,),
                ).fetchone()
                if access and (not access["active"] or access["demonstration"]):
                    raise AccessDenied("Seu acesso foi desativado ou esta conta é apenas demonstrativa.")
                yield connection, user["id"]
        except psycopg.errors.UniqueViolation:
            raise ServiceError("Já existe um registro com esses identificadores. Confira os dados antes de repetir.") from None
        except psycopg.errors.ForeignKeyViolation:
            raise ServiceError("O registro possui vínculos ou uma referência inválida. Confira os dados; para preservar vínculos, inative o cadastro.") from None
        except (psycopg.errors.CheckViolation, psycopg.errors.NumericValueOutOfRange):
            raise ServiceError("Os dados não atendem às regras desta operação.") from None
        except psycopg.Error:
            raise ServiceError("Não foi possível concluir a operação no banco. Tente novamente ou contate o responsável.") from None
