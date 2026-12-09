"""Pendências atuais em uma única fotografia SQL, sem limites de listagem."""
from erp.core.authorization import AuthorizedService
from erp.core.validation import today


class OverviewService(AuthorizedService):
    def summary(self, identity):
        with self._authorized(identity) as (connection, _):
            return connection.execute("""
                SELECT
                  (SELECT count(*) FROM erp.purchases WHERE status='DRAFT') AS purchases,
                  (SELECT count(*) FROM erp.sales WHERE status='QUOTE') AS quotes,
                  (SELECT count(*) FROM erp.sales WHERE status='CONFIRMED') AS deliveries,
                  (SELECT count(*) FROM erp.assembly_orders WHERE status='OPEN') AS assembly_open,
                  (SELECT count(*) FROM erp.assembly_orders WHERE status='IN_PROGRESS') AS assembly_running,
                  (SELECT count(*) FROM erp.stock_positions s
                   JOIN erp.products p ON p.id=s.product_id
                   JOIN erp.stock_locations l ON l.id=s.location_id
                   WHERE p.active AND l.active AND s.quantity-s.reserved<p.minimum_stock) AS low_stock,
                  count(*) FILTER (WHERE kind='PAYABLE') AS overdue_payable,
                  count(*) FILTER (WHERE kind='RECEIVABLE') AS overdue_receivable,
                  coalesce(sum(amount) FILTER (WHERE kind='PAYABLE'),0) AS payable_amount,
                  coalesce(sum(amount) FILTER (WHERE kind='RECEIVABLE'),0) AS receivable_amount
                FROM erp.financial_titles WHERE status='OPEN' AND due_on<%s
                """, (today(),)).fetchone()
