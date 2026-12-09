"""Consultas paginadas: filtros, totais e página no mesmo snapshot SQL."""
from psycopg import sql

from erp.core.errors import ServiceError


def validate_page(page, page_size):
    if type(page) is not int or page < 1 or type(page_size) is not int or not 1 <= page_size <= 500:
        raise ServiceError("Página ou tamanho de página inválido.")


def paginate(connection, query, params=(), *, order, page=1, page_size=25, metrics=None):
    validate_page(page, page_size)
    metrics = metrics or {}
    # Query, métricas e ordenação são definidos pelos serviços; dados do usuário são parâmetros.
    aggregates = sql.SQL("").join(sql.SQL(", {} AS {}").format(sql.SQL(expression), sql.Identifier("_summary_"+name))
                                  for name, expression in metrics.items())
    def ordering(alias):
        return sql.SQL(", ").join(sql.SQL("{} {}").format(sql.Identifier(alias, name), sql.SQL(direction))
                                  for name, direction in order)
    statement = sql.SQL("""
        WITH filtered AS MATERIALIZED ({query}),
        meta AS (SELECT count(*) AS _total {aggregates} FROM filtered),
        bounds AS (SELECT *, LEAST(%s::bigint, GREATEST(1, (_total+%s-1)/%s)) AS _number FROM meta)
        SELECT b.*, r.* FROM bounds b LEFT JOIN LATERAL (
            SELECT f.*, true AS _present FROM filtered f ORDER BY {inner_order}
            LIMIT %s OFFSET (b._number-1)*%s
        ) r ON true ORDER BY {outer_order}
    """).format(query=query if isinstance(query, sql.Composable) else sql.SQL(query),
                aggregates=aggregates, inner_order=ordering("f"), outer_order=ordering("r"))
    result = connection.execute(statement, (*params, page, page_size, page_size, page_size, page_size)).fetchall()
    first = result[0]
    total = first["_total"]
    metadata = {"_total", "_number", "_present", *("_summary_"+key for key in metrics)}
    return dict(rows=[{key:value for key,value in row.items() if key not in metadata}
                      for row in result if row["_present"]], total=total, page=first["_number"],
                page_size=page_size, pages=max(1, (total+page_size-1)//page_size),
                summary={key:first["_summary_"+key] for key in metrics})
