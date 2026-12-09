"""Interface de locais de estoque."""

from erp.ui.catalog import render_catalog
from erp.ui.catalog_fields import no_extra_fields


def render(service,identity):
    render_catalog(service,identity,title="Locais de estoque",fields=no_extra_fields)
