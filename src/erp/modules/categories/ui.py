"""Interface de categorias."""

from erp.ui.catalog import render_catalog
from erp.ui.catalog_fields import no_extra_fields


def render(service,identity):
    render_catalog(service,identity,title="Categorias",fields=no_extra_fields)
