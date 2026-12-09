"""Pagamentos, recebimentos, estornos e caixa vinculados às origens comerciais."""

from erp.modules.finance.rules import settlement_input,reversal_input,period
from erp.core.pagination import paginate, validate_page
from erp.core.validation import positive_id,operation_key,today
from erp.core.authorization import AuthorizedService,ServiceError


class FinanceService(AuthorizedService):
    def settle(self,identity,title_id,settled_on,method,request_key,*,notes=""):
        with self._authorized(identity) as (connection,actor):
            notes = settlement_input(settled_on,method,notes)
            key = operation_key(request_key)
            connection.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,501))",(str(key),))
            title = self._locked_title(connection,title_id)
            existing = connection.execute("SELECT * FROM erp.settlements WHERE request_key=%s",(key,)).fetchone()
            if existing:
                if (existing["title_id"],existing["settled_on"],existing["method"],existing["notes"],existing["created_by"]) != (title["id"],settled_on,method,notes,actor):
                    raise ServiceError("Essa chave de liquidação já foi usada com outros dados.")
                return existing  # Mesmo após estorno: retry antigo não liquida novamente.
            if title["status"] == "SETTLED":
                raise ServiceError("Título já liquidado. Consulte o histórico; para corrigir, estorne primeiro.")
            if title["status"] != "OPEN":
                raise ServiceError("Somente título aberto pode ser liquidado.")
            latest = connection.execute("SELECT max(reversed_on) AS last_on FROM erp.settlements WHERE title_id=%s",(title["id"],)).fetchone()["last_on"]
            if settled_on < title["origin_on"] or (latest and settled_on < latest):
                raise ServiceError("Liquidação deve ser posterior ou igual à confirmação/recebimento e ao último estorno.")
            row = connection.execute("INSERT INTO erp.settlements(title_id,kind,amount,request_key,settled_on,method,notes,created_by) "
                                     "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
                                     (title["id"],title["kind"],title["amount"],key,settled_on,method,notes,actor)).fetchone()
            connection.execute("UPDATE erp.financial_titles SET status='SETTLED' WHERE id=%s",(title["id"],))
            self._event(connection,row["id"],key,"SETTLED",actor,settled_on,notes)
            return row

    def reverse(self,identity,settlement_id,reversed_on,reason,request_key):
        with self._authorized(identity) as (connection,actor):
            reason = reversal_input(reversed_on,reason)
            key = operation_key(request_key)
            connection.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,501))",(str(key),))
            initial = connection.execute("SELECT title_id FROM erp.settlements WHERE id=%s",(positive_id(settlement_id),)).fetchone()
            if not initial:
                raise ServiceError("Liquidação não encontrada.")
            title = self._locked_title(connection,initial["title_id"])
            row = connection.execute("SELECT * FROM erp.settlements WHERE id=%s FOR UPDATE",(settlement_id,)).fetchone()
            if reversed_on < row["settled_on"]:
                raise ServiceError("Estorno não pode ter data anterior à liquidação.")
            if row["status"] == "REVERSED":
                if row["reversed_on"] != reversed_on or row["reversal_reason"] != reason:
                    raise ServiceError("Liquidação já estornada com outros dados. Histórico preservado.")
                return row
            if title["status"] != "SETTLED":
                raise ServiceError("O título deve estar liquidado para estornar.")
            result = connection.execute("UPDATE erp.settlements SET status='REVERSED',reversed_on=%s,reversed_by=%s,reversed_at=now(),reversal_key=%s,reversal_reason=%s "
                                        "WHERE id=%s RETURNING *",(reversed_on,actor,key,reason,row["id"])).fetchone()
            connection.execute("UPDATE erp.financial_titles SET status='OPEN' WHERE id=%s",(title["id"],))
            self._event(connection,row["id"],key,"REVERSED",actor,reversed_on,reason)
            return result

    def titles_page(self,identity,kind=None,status=None,due=None,*,page=1,page_size=25):
        with self._authorized(identity) as (connection,_):
            if kind not in {None,"PAYABLE","RECEIVABLE"} or status not in {None,"OPEN","SETTLED","CANCELLED"} or due not in {None,"OVERDUE","TODAY","FUTURE"}:
                raise ServiceError("Filtro financeiro inválido.")
            return paginate(connection,
                "SELECT f.*,coalesce(s.customer_name,p.supplier_name) AS party, "
                "CASE WHEN f.status='OPEN' THEN f.amount ELSE 0 END AS balance, "
                "(f.status='OPEN' AND f.due_on<%s) AS overdue "
                "FROM erp.financial_titles f LEFT JOIN erp.sales s ON s.id=f.sale_id LEFT JOIN erp.purchases p ON p.id=f.purchase_id "
                "WHERE (%s::text IS NULL OR f.kind=%s) AND (%s::text IS NULL OR f.status=%s) "
                "AND (%s::text IS NULL OR (f.status='OPEN' AND ((%s='OVERDUE' AND f.due_on<%s) OR (%s='TODAY' AND f.due_on=%s) OR (%s='FUTURE' AND f.due_on>%s)))) "
                "",(today(),kind,kind,status,status,due,due,today(),due,today(),due,today()),
                order=(("due_on","ASC"),("id","ASC")),page=page,page_size=page_size,
                metrics={"balance":"coalesce(sum(balance),0)","overdue":"count(*) FILTER (WHERE overdue)"},
            )

    def titles(self,identity,kind=None,status=None,due=None):
        with self._authorized(identity) as (connection,_):
            if kind not in {None,"PAYABLE","RECEIVABLE"} or status not in {None,"OPEN","SETTLED","CANCELLED"} or due not in {None,"OVERDUE","TODAY","FUTURE"}:
                raise ServiceError("Filtro financeiro inválido.")
            return connection.execute(
                "SELECT f.*,coalesce(s.customer_name,p.supplier_name) AS party, "
                "CASE WHEN f.status='OPEN' THEN f.amount ELSE 0 END AS balance, "
                "(f.status='OPEN' AND f.due_on<%s) AS overdue "
                "FROM erp.financial_titles f LEFT JOIN erp.sales s ON s.id=f.sale_id LEFT JOIN erp.purchases p ON p.id=f.purchase_id "
                "WHERE (%s::text IS NULL OR f.kind=%s) AND (%s::text IS NULL OR f.status=%s) "
                "AND (%s::text IS NULL OR (f.status='OPEN' AND ((%s='OVERDUE' AND f.due_on<%s) OR (%s='TODAY' AND f.due_on=%s) OR (%s='FUTURE' AND f.due_on>%s)))) "
                "ORDER BY f.due_on,f.id LIMIT 500",(today(),kind,kind,status,status,due,due,today(),due,today(),due,today()),
            ).fetchall()

    def detail(self,identity,title_id):
        with self._authorized(identity) as (connection,_):
            title = connection.execute("SELECT f.*,coalesce(s.customer_name,p.supplier_name) AS party,coalesce(s.confirmed_on,p.received_on) AS origin_on "
                                       "FROM erp.financial_titles f LEFT JOIN erp.sales s ON s.id=f.sale_id LEFT JOIN erp.purchases p ON p.id=f.purchase_id "
                                       "WHERE f.id=%s",(positive_id(title_id),)).fetchone()
            if not title:
                raise ServiceError("Título não encontrado.")
            return dict(title=title,settlements=connection.execute("SELECT * FROM erp.settlements WHERE title_id=%s ORDER BY id DESC",(title_id,)).fetchall(),
                        events=connection.execute("SELECT e.* FROM erp.financial_events e JOIN erp.settlements l ON l.id=e.settlement_id "
                                                  "WHERE l.title_id=%s ORDER BY e.id",(title_id,)).fetchall())

    def overview(self,identity):
        with self._authorized(identity) as (connection,_):
            return connection.execute(
                "SELECT coalesce(sum(amount) FILTER (WHERE kind='PAYABLE' AND status='OPEN'),0) AS payable, "
                "coalesce(sum(amount) FILTER (WHERE kind='RECEIVABLE' AND status='OPEN'),0) AS receivable, "
                "coalesce(sum(amount) FILTER (WHERE kind='PAYABLE' AND status='OPEN' AND due_on<%s),0) AS overdue_payable, "
                "coalesce(sum(amount) FILTER (WHERE kind='RECEIVABLE' AND status='OPEN' AND due_on<%s),0) AS overdue_receivable "
                "FROM erp.financial_titles",(today(),today()),
            ).fetchone()

    def cashflow(self,identity,start,end,*,page=1,page_size=500):
        period(start,end)
        validate_page(page,page_size)
        with self._authorized(identity) as (connection,_):
            # Um SELECT: totais e linhas têm o mesmo snapshot, sem somar apenas as linhas da página.
            rows = connection.execute(
                "WITH totals AS (SELECT coalesce(sum(signed_amount) FILTER (WHERE business_on<%s),0) AS opening, "
                "coalesce(sum(signed_amount) FILTER (WHERE business_on BETWEEN %s AND %s AND signed_amount>0),0) AS inflows, "
                "coalesce(-sum(signed_amount) FILTER (WHERE business_on BETWEEN %s AND %s AND signed_amount<0),0) AS outflows, "
                "count(*) FILTER (WHERE business_on BETWEEN %s AND %s) AS movement_count FROM erp.cash_movements), "
                "movements AS (SELECT m.*,f.purchase_id,f.sale_id,coalesce(s.customer_name,p.supplier_name) AS party "
                "FROM erp.cash_movements m JOIN erp.financial_titles f ON f.id=m.title_id "
                "LEFT JOIN erp.sales s ON s.id=f.sale_id LEFT JOIN erp.purchases p ON p.id=f.purchase_id "
                "WHERE m.business_on BETWEEN %s AND %s ORDER BY m.business_on DESC,m.occurred_at DESC,m.settlement_id DESC,m.action LIMIT %s "
                "OFFSET (LEAST(%s::bigint,GREATEST(1,((SELECT movement_count FROM totals)+%s-1)/%s))-1)*%s) "
                "SELECT t.*,m.* FROM totals t LEFT JOIN movements m ON true "
                "ORDER BY m.business_on DESC,m.occurred_at DESC,m.settlement_id DESC,m.action",
                (start,start,end,start,end,start,end,start,end,page_size,page,page_size,page_size,page_size),
            ).fetchall()
            first = rows[0]
            result = {key:first[key] for key in ("opening","inflows","outflows","movement_count")}
            result["closing"] = result["opening"]+result["inflows"]-result["outflows"]
            result["movements"] = [{key:value for key,value in row.items() if key not in result} for row in rows if row["settlement_id"] is not None]
            result["pages"] = max(1,(result["movement_count"]+page_size-1)//page_size)
            result["page"] = min(page,result["pages"])
            result["page_size"] = page_size
            return result

    def reconcile(self,identity):
        with self._authorized(identity) as (connection,_):
            return connection.execute(
                "SELECT count(*) AS checked,count(*) FILTER (WHERE "
                "f.amount<>coalesce(s.total,p.total) OR (f.status='SETTLED' AND a.n<>1) OR (f.status<>'SETTLED' AND a.n<>0) "
                "OR coalesce(c.net,0)<>CASE WHEN f.status='SETTLED' THEN CASE f.kind WHEN 'RECEIVABLE' THEN f.amount ELSE -f.amount END ELSE 0 END) AS inconsistent "
                "FROM erp.financial_titles f LEFT JOIN erp.sales s ON s.id=f.sale_id LEFT JOIN erp.purchases p ON p.id=f.purchase_id "
                "LEFT JOIN LATERAL (SELECT count(*) AS n FROM erp.settlements l WHERE l.title_id=f.id AND l.status='ACTIVE') a ON true "
                "LEFT JOIN LATERAL (SELECT sum(signed_amount) AS net FROM erp.cash_movements c WHERE c.title_id=f.id) c ON true",
            ).fetchone()

    @staticmethod
    def _locked_title(connection,title_id):
        title_id = positive_id(title_id)
        row = connection.execute("SELECT * FROM erp.financial_titles WHERE id=%s",(title_id,)).fetchone()
        if not row:
            raise ServiceError("Título não encontrado.")
        # Mesma ordem de bloqueio dos cancelamentos: origem → título → liquidação.
        if row["sale_id"] is not None:
            origin = connection.execute("SELECT status,confirmed_on AS business_on FROM erp.sales WHERE id=%s FOR UPDATE",(row["sale_id"],)).fetchone()
            allowed = {"CONFIRMED","DELIVERED"}
        else:
            origin = connection.execute("SELECT status,received_on AS business_on FROM erp.purchases WHERE id=%s FOR UPDATE",(row["purchase_id"],)).fetchone()
            allowed = {"RECEIVED"}
        title = connection.execute("SELECT * FROM erp.financial_titles WHERE id=%s FOR UPDATE",(title_id,)).fetchone()
        # Canceladas podem ser lidas para retry de operação já estornada, mas não liquidadas.
        if not origin or (origin["status"] not in allowed and title["status"] != "CANCELLED"):
            raise ServiceError("Origem financeira inconsistente. Contate o responsável.")
        title["origin_on"] = origin["business_on"]
        return title

    @staticmethod
    def _event(connection,settlement_id,key,action,actor,business_on,notes):
        connection.execute("INSERT INTO erp.financial_events(settlement_id,operation_key,action,actor_id,business_on,notes) VALUES (%s,%s,%s,%s,%s,%s)",
                           (settlement_id,key,action,actor,business_on,notes))
