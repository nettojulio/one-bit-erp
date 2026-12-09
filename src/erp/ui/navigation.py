"""Entrada Streamlit: autenticação Google antes de qualquer dado operacional."""

import psycopg
import streamlit as st

from erp.core.identity import AccessDenied, InvalidSession, identity_from_claims
from erp.core.database import Database
from erp.core.settings import database_url, google_configured
from erp.core.catalog import CatalogError
from erp.modules.catalogs import CatalogRegistry
from erp.modules.overview.service import OverviewService
from erp.modules.overview.ui import render_home
from erp.modules.inventory.service import InventoryService
from erp.modules.inventory.ui import render_stock
from erp.modules.purchases.service import PurchaseService
from erp.modules.sales.service import SaleService
from erp.modules.assembly.service import AssemblyService
from erp.modules.finance.service import FinanceService
from erp.modules.finance.ui import render_titles,render_cashflow
from erp.modules.assembly.ui import render_assembly
from erp.modules.customers.ui import render as render_customers
from erp.modules.suppliers.ui import render as render_suppliers
from erp.modules.categories.ui import render as render_categories
from erp.modules.stock_locations.ui import render as render_stock_locations
from erp.modules.products.ui import render as render_products
from erp.modules.purchases.ui import render_purchases
from erp.modules.sales.ui import render_sales
from erp.modules.users.service import UserService
from erp.modules.users.ui import render_users
from erp.ui.design import ASSETS,apply_design,brand,welcome_user,login_page,page_heading


AREA_ICONS = {"Início":"home","Cadastros":"category","Compras":"shopping_bag","Vendas":"shopping_cart",
              "Montagem":"build","Estoque":"inventory_2","Contas a pagar":"north_east",
              "Contas a receber":"south_west","Fluxo de caixa":"account_balance_wallet",
              "Usuários e perfis":"manage_accounts","BI":"monitoring"}


def _logout():
    # O redirect nativo remove o cookie e abre uma nova sessão na entrada.
    # Interromper explicitamente: st.logout não encerra o script atual.
    st.session_state.clear()
    st.logout()
    st.stop()


def _authenticated_header():
    with st.container(key="erp_brandbar"):
        left,middle,right = st.columns([4,3,1],vertical_alignment="center")
        with left:
            brand()
        greeting = middle.empty()
        with right:
            if st.button("Sair",icon=":material/logout:",width="stretch"):
                _logout()
        return greeting


def main():
    st.set_page_config(page_title="One Bit · ERP", page_icon=str(ASSETS / "one-bit-icon.png"), layout="wide")
    apply_design()
    with st.container(key="erp_shell"):
        _application()


def _application():
    try:
        settings = st.secrets.to_dict()
    except (FileNotFoundError, st.errors.StreamlitSecretNotFoundError):
        settings = {}
    greeting = None
    if st.user.get("is_logged_in", False):
        greeting = _authenticated_header()
    if not google_configured(settings):
        if not st.user.get("is_logged_in", False):
            brand()
        st.info("O acesso com Google ainda não foi configurado. Os cadastros permanecem protegidos.")
        st.caption("O responsável pelo projeto precisa concluir a configuração de acesso.")
        st.stop()
    if not st.user.get("is_logged_in", False):
        if "_erp_subject" in st.session_state:
            st.session_state.clear()
        login_page()
        st.stop()
    allowed = settings.get("access", {}).get("allowed_emails", [])
    if not isinstance(allowed, list) or any(not isinstance(email, str) for email in allowed):
        st.error("A configuração de contas autorizadas precisa ser revisada pelo responsável.")
        st.stop()
    try:
        identity = identity_from_claims(dict(st.user), allowed)
        previous_subject = st.session_state.get("_erp_subject")
        if previous_subject is not None and previous_subject != identity.subject:
            st.session_state.clear()
        st.session_state["_erp_subject"] = identity.subject
        with greeting.container():
            welcome_user(st.user.get("name"),identity.email)
        database = Database(database_url(settings))
        service = CatalogRegistry(database, allowed)
        inventory = InventoryService(database,allowed)
        purchases = PurchaseService(database, allowed)
        sales = SaleService(database,allowed)
        assembly = AssemblyService(database,allowed)
        finance = FinanceService(database,allowed)
        admin_emails = settings.get("access",{}).get("admin_emails",[])
        if not isinstance(admin_emails,list) or any(not isinstance(email,str) for email in admin_emails):
            raise ValueError("Configuração administrativa inválida.")
        users = UserService(database,allowed,admin_emails)
        with st.container(key="erp_navigation"):
            area = st.pills("Área",list(AREA_ICONS),default=None if "module" in st.session_state else "Início",required=True,key="module",
                            format_func=lambda value:f":material/{AREA_ICONS[value]}: {value}",label_visibility="collapsed")
        if area == "Início":
            render_home(OverviewService(database,allowed),identity)
        elif area == "Cadastros":
            entities = {"Clientes":"customers","Fornecedores":"suppliers","Categorias":"categories","Locais de estoque":"stock_locations","Produtos":"products"}
            label = st.pills("Cadastros",list(entities),default=None if "catalog_entity" in st.session_state else "Clientes",required=True,key="catalog_entity",label_visibility="collapsed")
            entity = entities[label]
            if entity == "products":
                render_products(service.for_entity(entity),service.for_entity("categories"),identity)
            else:
                renderers = {"customers":render_customers,"suppliers":render_suppliers,"categories":render_categories,"stock_locations":render_stock_locations}
                renderers[entity](service.for_entity(entity),identity)
        elif area == "Compras":
            render_purchases(purchases,service,identity)
        elif area == "Montagem":
            render_assembly(assembly,identity)
        elif area == "Estoque":
            render_stock(inventory,service,identity)
        elif area == "Contas a pagar":
            render_titles(finance,identity,"PAYABLE")
        elif area == "Vendas":
            render_sales(sales,service,identity)
        elif area == "Contas a receber":
            render_titles(finance,identity,"RECEIVABLE")
        elif area == "Usuários e perfis":
            render_users(users,identity)
        elif area == "BI":
            # Mesmo uma página informativa exige usuário interno ativo.
            users.current(identity)
            page_heading("Inteligência de negócios","Uma nova visão sobre os dados da One Bit.",section="Em breve")
            st.info("O módulo BI será implementado na próxima etapa do projeto acadêmico.")
            st.write("Indicadores e análises serão construídos exclusivamente a partir das operações registradas no ERP.")
        else:
            render_cashflow(finance,identity)
    except InvalidSession:
        _logout()
    except AccessDenied as error:
        st.error(str(error))
        st.stop()
    except CatalogError as error:
        st.error(str(error))
        st.stop()
    except (ValueError, PermissionError, psycopg.Error):
        st.error("Não foi possível abrir o ERP. Confira a configuração da aplicação e do banco com o responsável pelo projeto.")
        st.stop()
