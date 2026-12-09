"""CRUD autorizado e auditado; interface não executa SQL."""

from erp.core.pagination import paginate

import json

from psycopg import sql
from psycopg.types.json import Jsonb

from erp.core.authorization import AuthorizedService, ServiceError
from erp.core.validation import positive_id


CatalogError = ServiceError


def snapshot(row):
    return Jsonb(json.loads(json.dumps(row, default=str))) if row is not None else None


class CatalogService(AuthorizedService):
    """CRUD comum; regras e referências são definidas pelos módulos cadastrais."""

    entity = None
    fields = ()

    def normalize(self,data):
        raise NotImplementedError

    def validate_references(self,connection,values,before):
        pass

    def page(self, identity, search="", *, active_only=False, page=1, page_size=25):
        with self._authorized(identity) as (connection, _):
            query = sql.SQL("SELECT * FROM erp.{} WHERE name ILIKE %s AND (NOT %s OR active)").format(sql.Identifier(self.entity))
            return paginate(connection, query, ("%"+search.strip()+"%", active_only),
                            order=(("id", "DESC"),), page=page, page_size=page_size,
                            metrics={"active":"count(*) FILTER (WHERE active)","inactive":"count(*) FILTER (WHERE NOT active)"})

    def list(self, identity, search="", *, active_only=False):
        entity = self.entity
        with self._authorized(identity) as (connection, _):
            return connection.execute(
                sql.SQL("SELECT * FROM erp.{} WHERE name ILIKE %s AND (NOT %s OR active) ORDER BY id DESC LIMIT 500").format(sql.Identifier(entity)),
                ("%" + search.strip() + "%", active_only),
            ).fetchall()

    def save(self, identity, data, *, record_id=None, expected_updated_at=None):
        entity = self.entity
        with self._authorized(identity) as (connection, actor):
            values = self.normalize(data)
            before = None
            if record_id is not None:
                before = connection.execute(
                    sql.SQL("SELECT * FROM erp.{} WHERE id=%s FOR UPDATE").format(sql.Identifier(entity)), (record_id,),
                ).fetchone()
                if before is None or before["updated_at"] != expected_updated_at:
                    raise CatalogError("O registro foi alterado ou removido. Atualize a página antes de salvar.")
            self.validate_references(connection,values,before)
            if before:
                assignments = sql.SQL(",").join(sql.SQL("{}=%s").format(sql.Identifier(key)) for key in values)
                statement = sql.SQL("UPDATE erp.{} SET {} WHERE id=%s RETURNING *").format(sql.Identifier(entity), assignments)
                params = [*values.values(), record_id]
            else:
                values["created_by"] = actor
                statement = sql.SQL("INSERT INTO erp.{} ({}) VALUES ({}) RETURNING *").format(
                    sql.Identifier(entity), sql.SQL(",").join(map(sql.Identifier, values)),
                    sql.SQL(",").join(sql.Placeholder() for _ in values),
                )
                params = list(values.values())
            after = connection.execute(statement, params).fetchone()
            self._audit(connection, actor, entity, after["id"], "update" if before else "create", before, after)
            return after

    def get(self, identity, record_id):
        with self._authorized(identity) as (connection, _):
            row = connection.execute(
                sql.SQL("SELECT * FROM erp.{} WHERE id=%s").format(sql.Identifier(self.entity)),
                (positive_id(record_id),),
            ).fetchone()
            if row is None:
                raise CatalogError("Cadastro não encontrado. Atualize a página.")
            return row

    def delete(self, identity, record_id, expected_updated_at):
        entity = self.entity
        with self._authorized(identity) as (connection, actor):
            before = connection.execute(
                sql.SQL("SELECT * FROM erp.{} WHERE id=%s FOR UPDATE").format(sql.Identifier(entity)), (record_id,),
            ).fetchone()
            if before is None or before["updated_at"] != expected_updated_at:
                raise CatalogError("O registro foi alterado ou removido. Atualize a página antes de excluir.")
            connection.execute(sql.SQL("DELETE FROM erp.{} WHERE id=%s").format(sql.Identifier(entity)), (record_id,))
            self._audit(connection, actor, entity, record_id, "delete", before, None)

    @staticmethod
    def _audit(connection, actor, entity, record_id, action, before, after):
        connection.execute(
            "INSERT INTO erp.catalog_audit(actor_id,entity,record_id,action,before_data,after_data) "
            "VALUES (%s,%s,%s,%s,%s,%s)",
            (actor, entity, record_id, action, snapshot(before), snapshot(after)),
        )
