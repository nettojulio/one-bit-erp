"""Interface de fornecedores."""

from erp.ui.catalog import render_catalog
from erp.ui.catalog_fields import contact_fields


def render(service,identity):
    render_catalog(service,identity,title="Fornecedores",fields=contact_fields)
