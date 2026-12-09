"""Ensaio local com dados mantidos: serviços, formulários AppTest e conciliação.

A identidade fictícia existe apenas no harness AppTest e no povoamento local.
Não altera st.user do servidor, secrets, allowlist ou o fluxo Google real.
"""

import argparse
from datetime import date, timedelta
from decimal import Decimal
import json
import time

from streamlit.testing.v1 import AppTest

from populate_local_demo import DemoPopulation, DEMO_EMAIL, local_context, operation
from erp.core.settings import ROOT
from erp.core.validation import today


REPORT = ROOT / "docs/evidence/LOCAL_DEMO_VALIDATION.json"


class DemoValidation:
    def __init__(self):
        self.demo = DemoPopulation()
        if not self.demo.manifest["complete"]:
            raise ValueError("Conclua o povoamento antes do ensaio.")
        self.database, self.identity, self.url = local_context()
        self.checks = []

    def check(self, condition, description):
        if not condition:
            raise AssertionError(description)
        self.checks.append(description)

    def app(self, area="Cadastros"):
        ui = AppTest.from_file(str(ROOT/"app.py"),default_timeout=20)
        ui.secrets["auth"] = dict(redirect_uri="http://localhost:8501/oauth2callback",cookie_secret="local-harness-only",
            client_id="local-harness",client_secret="local-harness",server_metadata_url="https://accounts.google.com/.well-known/openid-configuration")
        ui.secrets["access"] = {"allowed_emails":[DEMO_EMAIL]}
        ui.secrets["database"] = {"url":self.url}
        ui.user = dict(is_logged_in=True,iss="https://accounts.google.com",email_verified=True,
            sub=self.identity.subject,email=DEMO_EMAIL,name=self.identity.name,exp=time.time()+7200)
        ui.run()
        ui.button_group(key="module").set_value(area).run()
        self.healthy(ui, "Abrir "+area)
        return ui

    def healthy(self, ui, label):
        self.check(not ui.exception and not ui.error, label)

    @staticmethod
    def widget(collection, label):
        return next(item for item in collection if item.label == label)

    def saved(self, label, identifier):
        self.demo.manifest.setdefault("ui_operations",{})[label] = identifier
        self.demo.save()

    def catalog_forms(self):
        for label,entity,noun in (("Categorias","categories","Categoria"),("Clientes","customers","Cliente"),
                                  ("Fornecedores","suppliers","Fornecedor"),("Locais de estoque","stock_locations","Local"),
                                  ("Produtos","products","Produto")):
            name = "Demo · Interface · "+noun
            existing = [row for row in self.demo.catalog.list(self.identity,entity,name) if row["name"].startswith(name)]
            ui = self.app()
            ui.button_group(key="catalog_entity").set_value(label).run()
            if not existing:
                ui.button_group(key="catalog_view_"+entity).set_value("Novo").run()
                self.widget(ui.text_input,"Nome").set_value("")
                self.widget(ui.button,"Salvar cadastro").click().run()
                self.check(bool(ui.error) and not ui.exception,"Nome vazio rejeitado: "+label)
                self.widget(ui.text_input,"Nome").set_value(name)
                if entity in {"customers","suppliers"}:
                    self.widget(ui.text_input,"E-mail (opcional)").set_value(entity+"@example.invalid")
                    self.widget(ui.text_input,"Telefone (opcional)").set_value("(00) 00000-0000 · fictício")
                if entity == "products":
                    self.widget(ui.text_input,"SKU").set_value("DEMO-UI-01")
                    category = self.demo.manifest["steps"]["categories/Periféricos"]["id"]
                    self.widget(ui.selectbox,"Categoria").set_value(category)
                    self.widget(ui.text_input,"Preço de venda (R$)").set_value("89,90")
                    self.widget(ui.number_input,"Estoque mínimo").set_value(3)
                self.widget(ui.button,"Salvar cadastro").click().run()
                self.healthy(ui,"Criar pelo formulário: "+label)
                existing = self.demo.catalog.list(self.identity,entity,name)
            identifier = existing[0]["id"]
            ui.selectbox(key="record_"+entity).set_value(identifier).run()
            self.widget(ui.text_input,"Nome").set_value(name+" revisado")
            self.widget(ui.checkbox,"Ativo").uncheck()
            self.widget(ui.button,"Salvar cadastro").click().run()
            self.healthy(ui,"Editar/inativar pelo formulário: "+label)
            row = self.demo.catalog.for_entity(entity).get(self.identity,identifier)
            self.check(not row["active"] and row["name"] == name+" revisado","Edição persistida: "+label)
            self.widget(ui.checkbox,"Ativo").check()
            self.widget(ui.button,"Salvar cadastro").click().run()
            self.healthy(ui,"Reativar pelo formulário: "+label)
            ui.button(key=f"record_{entity}_back").click().run()
            for search in ("a",name.upper(),"  Interface  ","zz-sem-correspondencia-zz"):
                ui.text_input(key="search_"+entity).set_value(search).run()
                self.healthy(ui,"Busca cadastral: "+label+" / "+search)
                expected = self.demo.catalog.list(self.identity,entity,search)
                shown = list(ui.dataframe[0].value["ID"]) if expected else []
                self.check(shown == [row["id"] for row in expected],"Tabela coincide com busca: "+label+" / "+search)
            ui.text_input(key="search_"+entity).set_value("").run()
            ui.selectbox(key="record_"+entity).set_value(identifier).run()
            self.healthy(ui,"Consultar cadastro selecionado: "+label)
            self.saved("catalog/"+entity,identifier)

    def commercial_forms(self):
        operations = self.demo.manifest.get("ui_operations",{})
        product = self.demo.manifest["steps"]["products/MOUSE-01"]["id"]
        location = self.demo.manifest["steps"]["stock_locations/Almoxarifado A"]["id"]
        supplier = self.demo.manifest["steps"]["suppliers/Atlas Componentes"]["id"]
        customer = self.demo.manifest["steps"]["customers/Ana Costa"]["id"]
        if "purchase" not in operations:
            ui = self.app("Compras")
            ui.button_group(key="purchase_view").set_value("Novo pedido de compra").run()
            ui.selectbox(key="purchase_supplier").set_value(supplier)
            ui.selectbox(key="line_product").set_value(product)
            ui.selectbox(key="line_location").set_value(location)
            ui.number_input(key="line_quantity").set_value(3)
            ui.text_input(key="line_cost").set_value("0")
            ui.button(key="purchase_add_line").click().run()
            self.check(bool(ui.error) and not ui.exception,"Compra: custo zero rejeitado sem criar item")
            ui.text_input(key="line_cost").set_value("30,00")
            ui.button(key="purchase_add_line").click().run()
            self.healthy(ui,"Compra: adicionar item com decimal por vírgula")
            ui.button(key="purchase_remove_line").click().run()
            self.check(not ui.session_state["purchase_lines"],"Compra: remover item do rascunho")
            ui.button(key="purchase_add_line").click().run()
            ui.button(key="purchase_save_draft").click().run()
            self.healthy(ui,"Compra: registrar pedido pelo formulário")
            purchase = ui.session_state["purchase_selected"]
            self.saved("purchase",purchase)
        else:
            purchase = operations["purchase"]
        detail = self.demo.purchases.detail(self.identity,purchase)
        ui = self.app("Compras")
        ui.selectbox(key="purchase_selected").set_value(purchase).run()
        if detail["purchase"]["status"] == "DRAFT":
            ui.button(key=f"receipt_submit_{purchase}").click().run()
            self.check(bool(ui.error),"Compra: recebimento exige confirmação")
            ui.checkbox(key=f"receipt_confirm_{purchase}").check()
            ui.button(key=f"receipt_submit_{purchase}").click().run()
        self.healthy(ui,"Compra: recebimento e histórico pela interface")
        payable = self.demo.purchases.detail(self.identity,purchase)["title"]["id"]
        self.finance_form(payable,"PAYABLE",reverse=True)
        for kind in ("COMPONENTS","ASSEMBLY"):
            label = "sale/"+kind
            if label not in self.demo.manifest.get("ui_operations",{}):
                ui = self.app("Vendas")
                ui.button_group(key="sale_view").set_value("Novo orçamento/pedido").run()
                ui.selectbox(key="sale_kind").set_value(kind).run()
                ui.selectbox(key="sale_customer").set_value(customer)
                ui.selectbox(key="sale_line_product").set_value(product).run()
                ui.selectbox(key="sale_line_location").set_value(location)
                ui.number_input(key="sale_line_quantity").set_value(1)
                ui.text_input(key=f"sale_line_price_{product}").set_value("69,90")
                if kind == "ASSEMBLY":
                    ui.text_input(key="sale_service_fee").set_value("150,00")
                ui.button(key="sale_add_line").click().run()
                ui.button(key="sale_save_quote").click().run()
                self.healthy(ui,"Venda: registrar orçamento "+kind)
                sale = ui.session_state["sale_selected"]
                self.saved(label,sale)
            else:
                sale = self.demo.manifest["ui_operations"][label]
            ui = self.app("Vendas")
            ui.selectbox(key="sale_selected").set_value(sale).run()
            detail = self.demo.sales.detail(self.identity,sale)
            if detail["sale"]["status"] == "QUOTE":
                ui.button(key=f"sale_confirm_submit_{sale}").click().run()
                self.check(bool(ui.error),"Venda: confirmação exige consentimento "+kind)
                ui.checkbox(key=f"sale_confirm_consent_{sale}").check()
                ui.button(key=f"sale_confirm_submit_{sale}").click().run()
                self.healthy(ui,"Venda: confirmar e gerar título "+kind)
            detail = self.demo.sales.detail(self.identity,sale)
            if kind == "ASSEMBLY":
                order = detail["assembly"]["id"]
                ui = self.app("Montagem")
                ui.selectbox(key="assembly_selected").set_value(order).run()
                if detail["assembly"]["status"] == "OPEN":
                    ui.checkbox(key=f"assembly_start_consent_{order}").check()
                    ui.button(key=f"assembly_start_submit_{order}").click().run()
                    self.healthy(ui,"Montagem: iniciar e consumir reserva")
                current = self.demo.assembly.detail(self.identity,order)["order"]
                if current["status"] == "IN_PROGRESS":
                    ui.checkbox(key=f"assembly_complete_consent_{order}").check()
                    ui.button(key=f"assembly_complete_submit_{order}").click().run()
                    self.check(bool(ui.error),"Montagem: conclusão exige conferência final preenchida")
                    ui.text_area(key=f"assembly_notes_{order}").set_value("Demonstração do formulário: conferência, montagem e teste funcional fictícios.")
                    ui.button(key=f"assembly_complete_submit_{order}").click().run()
                    self.healthy(ui,"Montagem: concluir com testes registrados")
            ui = self.app("Vendas")
            ui.selectbox(key="sale_selected").set_value(sale).run()
            if self.demo.sales.detail(self.identity,sale)["sale"]["status"] == "CONFIRMED":
                ui.checkbox(key=f"sale_delivery_consent_{sale}").check()
                ui.button(key=f"sale_delivery_submit_{sale}").click().run()
            self.healthy(ui,"Venda: entrega e comprovante interno "+kind)
            self.check(bool(ui.code),"Comprovante renderizado: "+kind)
            self.finance_form(detail["title"]["id"],"RECEIVABLE",reverse=kind == "COMPONENTS")

    def finance_form(self, identifier, kind, reverse=False):
        ui = self.app("Contas a pagar" if kind == "PAYABLE" else "Contas a receber")
        ui.selectbox(key="finance_title_"+kind).set_value(identifier).run()
        detail = self.demo.finance.detail(self.identity,identifier)
        if detail["title"]["status"] == "OPEN":
            cycle = detail["settlements"][0]["id"] if detail["settlements"] else "initial"
            ui.button(key=f"finance_settle_submit_{identifier}_{cycle}").click().run()
            self.check(bool(ui.error),"Financeiro: liquidação exige consentimento "+kind)
            ui.selectbox(key=f"finance_method_{identifier}_{cycle}").set_value("PIX")
            ui.text_area(key=f"finance_notes_{identifier}_{cycle}").set_value("Demonstração preenchida pelo formulário")
            ui.checkbox(key=f"finance_settle_consent_{identifier}_{cycle}").check()
            ui.button(key=f"finance_settle_submit_{identifier}_{cycle}").click().run()
            self.healthy(ui,"Financeiro: liquidar pelo formulário "+kind)
        if reverse and "reverse-ui/"+kind not in self.demo.manifest.get("ui_operations",{}):
            detail = self.demo.finance.detail(self.identity,identifier)
            active = next(row for row in detail["settlements"] if row["status"] == "ACTIVE")["id"]
            ui.text_area(key=f"finance_reason_{active}").set_value("Demonstração: estorno pela interface, com nova liquidação posterior")
            ui.checkbox(key=f"finance_reverse_consent_{active}").check()
            ui.button(key=f"finance_reverse_submit_{active}").click().run()
            self.healthy(ui,"Financeiro: estornar e reabrir pelo formulário "+kind)
            self.saved("reverse-ui/"+kind,active)
            self.finance_form(identifier,kind)

    def queries(self):
        for entity in ("customers","suppliers","categories","stock_locations","products"):
            all_rows = self.demo.catalog.list(self.identity,entity)
            for query in ("", "a", "A", "  a  ", "Demo", "zz-inexistente", "' OR 1=1 --"):
                rows = self.demo.catalog.list(self.identity,entity,query)
                expected = [row["id"] for row in all_rows if query.strip().lower() in row["name"].lower()]
                self.check([row["id"] for row in rows] == expected,"Serviço cadastral parametrizado: "+entity+" / "+query)
            self.check(all(row["active"] for row in self.demo.catalog.list(self.identity,entity,active_only=True)),"Ativos filtrados: "+entity)
        for area,service,key,detail_key in (("Compras",self.demo.purchases,"purchase_selected","purchase"),
            ("Vendas",self.demo.sales,"sale_selected","sale"),("Montagem",self.demo.assembly,"assembly_selected","order")):
            ui = self.app(area)
            for row in service.list(self.identity):
                ui.selectbox(key=key).set_value(row["id"]).run()
                self.healthy(ui,area+": consultar #"+str(row["id"]))
                self.check(service.detail(self.identity,row["id"])[detail_key]["id"] == row["id"],area+": detalhe persistido #"+str(row["id"]))
        ui = self.app("Estoque")
        stock = self.demo.inventory.stock(self.identity)
        for query in ("a","A","  mouse  ","DEMO-SSD", "zz-inexistente", "' OR 1=1 --", ""):
            ui.text_input(key="stock_search").set_value(query).run()
            self.healthy(ui,"Estoque: busca "+query)
            expected = [row for row in stock if query.strip().lower() in row["name"].lower() or query.strip().lower() in row["sku"].lower()]
            found = self.demo.inventory.stock(self.identity,query)
            self.check({(row["product_id"],row["location_id"]) for row in found} == {(row["product_id"],row["location_id"]) for row in expected},"Estoque: nomes/SKUs conferidos / "+query)
            self.check(bool(ui.dataframe) if found else bool(ui.info),"Resultado da consulta de estoque apresentado / "+query)
        ui.button(key="inventory_new").click().run()
        for key,term in (("inventory_product_search","Processador"),("inventory_location_search","Vitrine")):
            for query in (term,"zz-inexistente",""):
                ui.text_input(key=key).set_value(query).run()
                self.healthy(ui,"Contagem: filtro "+key+" / "+query)
        ui.button(key="inventory_back").click().run()
        ui.button_group(key="inventory_view").set_value("Histórico de contagens").run()
        self.healthy(ui,"Histórico de contagens acessível pela navegação local")
        for kind in ("PAYABLE","RECEIVABLE"):
            all_titles = self.demo.finance.titles(self.identity,kind)
            ui = self.app("Contas a pagar" if kind == "PAYABLE" else "Contas a receber")
            for status in (None,"OPEN","SETTLED","CANCELLED"):
                for due in (None,"OVERDUE","TODAY","FUTURE"):
                    ui.selectbox(key="finance_status_"+kind).set_value(status).run()
                    ui.selectbox(key="finance_due_"+kind).set_value(due).run()
                    self.healthy(ui,f"Financeiro: filtro {kind}/{status}/{due}")
                    expected = [r for r in all_titles if (status is None or r["status"] == status) and (due is None or
                        r["status"] == "OPEN" and ((due == "OVERDUE" and r["due_on"] < today()) or
                        (due == "TODAY" and r["due_on"] == today()) or (due == "FUTURE" and r["due_on"] > today())))]
                    found = self.demo.finance.titles(self.identity,kind,status,due)
                    self.check([r["id"] for r in found] == [r["id"] for r in expected],f"Filtro financeiro conferido {kind}/{status}/{due}")
                    shown = list(ui.dataframe[0].value["Título"]) if found else []
                    self.check(shown == [r["id"] for r in found],f"Tabela financeira conferida {kind}/{status}/{due}")
            ui.selectbox(key="finance_status_"+kind).set_value(None).run()
            ui.selectbox(key="finance_due_"+kind).set_value(None).run()
            for title in all_titles:
                ui.selectbox(key="finance_title_"+kind).set_value(title["id"]).run()
                self.healthy(ui,kind+": detalhe de cada título #"+str(title["id"]))
        ui = self.app("Fluxo de caixa")
        for start,end in ((today().replace(day=1),today()),(today()-timedelta(days=30),today()),(today(),today())):
            ui.date_input(key="finance_cash_start").set_value(start)
            ui.date_input(key="finance_cash_end").set_value(end).run()
            self.healthy(ui,"Caixa: consulta de período "+str(start)+" / "+str(end))
            report = self.demo.finance.cashflow(self.identity,start,end)
            amounts = [Decimal(str(item.value).replace("R$ ","")) for item in ui.metric][-4:]
            self.check(amounts == [report[k] for k in ("opening","inflows","outflows","closing")],"Caixa: quatro indicadores conferidos / "+str(start))
        ui.date_input(key="finance_cash_start").set_value(today())
        ui.date_input(key="finance_cash_end").set_value(today()-timedelta(days=1)).run()
        self.check(bool(ui.error) and not ui.exception,"Caixa: intervalo invertido rejeitado")

    def inventory_form(self):
        if "inventory-count" in self.demo.manifest.get("ui_operations",{}):
            return
        product = self.demo.manifest["steps"]["products/MOUSE-01"]["id"]
        location = self.demo.manifest["steps"]["stock_locations/Vitrine B"]["id"]
        before = self.demo.inventory.position(self.identity,product,location)
        ui = self.app("Estoque")
        ui.button(key="inventory_new").click().run()
        ui.selectbox(key="inventory_product").set_value(product).run()
        ui.selectbox(key="inventory_location").set_value(location).run()
        self.widget(ui.text_input,"Quantidade física contada").set_value("abc").run()
        self.check(bool(ui.error) and ui.button(key="inventory_submit").disabled,"Inventário: texto não inteiro bloqueado")
        self.widget(ui.text_input,"Quantidade física contada").set_value(str(before["quantity"]+1))
        self.widget(ui.text_area,"Justificativa da contagem").set_value("Demonstração: conferência física preenchida pelo formulário").run()
        self.check(ui.button(key="inventory_submit").disabled,"Inventário: ajuste exige consentimento")
        self.widget(ui.checkbox,"Confirmo a quantidade, a justificativa e o ajuste apresentado").check().run()
        ui.button(key="inventory_submit").click().run()
        self.healthy(ui,"Inventário: contagem e histórico gravados pela interface")
        after = self.demo.inventory.position(self.identity,product,location)
        self.check(after["quantity"] == before["quantity"]+1,"Inventário: saldo persistido após formulário")
        count = self.demo.inventory.history(self.identity,product,location)[0]["id"]
        self.saved("inventory-count",count)

    def cancellation_forms(self):
        product = self.demo.manifest["steps"]["products/USB-64"]["id"]
        location = self.demo.manifest["steps"]["stock_locations/Almoxarifado A"]["id"]
        supplier = self.demo.manifest["steps"]["suppliers/Atlas Componentes"]["id"]
        customer = self.demo.manifest["steps"]["customers/Ana Costa"]["id"]
        for received in (False,True):
            label = "ui-cancel-purchase/"+str(received)
            identifier = self.demo.step(label,lambda: self.demo.purchases.create(self.identity,supplier,today(),today(),
                [dict(product_id=product,location_id=location,quantity=2,unit_cost="22.00")],operation(label)))
            detail = self.demo.purchases.detail(self.identity,identifier)
            if detail["purchase"]["status"] != "CANCELLED":
                ui = self.app("Compras")
                ui.selectbox(key="purchase_selected").set_value(identifier).run()
                if received and detail["purchase"]["status"] == "DRAFT":
                    ui.checkbox(key=f"receipt_confirm_{identifier}").check()
                    ui.button(key=f"receipt_submit_{identifier}").click().run()
                    self.healthy(ui,"Cancelamento: compra recebida antes da reversão")
                self.check(ui.button(key=f"cancel_submit_{identifier}").disabled,"Cancelar compra exige consentimento")
                ui.checkbox(key=f"cancel_confirm_{identifier}").check().run()
                ui.button(key=f"cancel_submit_{identifier}").click().run()
                self.check(bool(ui.error),"Cancelar compra exige justificativa")
                ui.text_area(key=f"cancel_reason_{identifier}").set_value("Demonstração: cancelamento de compra pelo formulário")
                ui.button(key=f"cancel_submit_{identifier}").click().run()
                self.healthy(ui,"Compra cancelada pelo formulário / recebida="+str(received))
            self.check(self.demo.purchases.detail(self.identity,identifier)["purchase"]["status"] == "CANCELLED","Cancelamento da compra persistido")
        for kind,stage in (("COMPONENTS","QUOTE"),("COMPONENTS","CONFIRMED"),("ASSEMBLY","OPEN"),("ASSEMBLY","IN_PROGRESS")):
            label = "ui-cancel-sale/"+kind+"/"+stage
            identifier = self.demo.step(label,lambda: self.demo.sales.create(self.identity,customer,today(),today(),
                [dict(product_id=product,location_id=location,quantity=1,unit_price="49.90")],operation(label),
                kind=kind,service_fee="100.00" if kind == "ASSEMBLY" else "0.00"))
            detail = self.demo.sales.detail(self.identity,identifier)
            if detail["sale"]["status"] != "CANCELLED":
                ui = self.app("Vendas")
                ui.selectbox(key="sale_selected").set_value(identifier).run()
                if stage != "QUOTE" and detail["sale"]["status"] == "QUOTE":
                    ui.checkbox(key=f"sale_confirm_consent_{identifier}").check()
                    ui.button(key=f"sale_confirm_submit_{identifier}").click().run()
                    self.healthy(ui,"Cancelamento: confirmação da venda pela interface")
                if stage == "IN_PROGRESS":
                    order = self.demo.sales.detail(self.identity,identifier)["assembly"]["id"]
                    ui = self.app("Montagem")
                    ui.selectbox(key="assembly_selected").set_value(order).run()
                    ui.checkbox(key=f"assembly_start_consent_{order}").check()
                    ui.button(key=f"assembly_start_submit_{order}").click().run()
                    self.healthy(ui,"Cancelamento: montagem iniciada pela interface")
                    ui = self.app("Vendas")
                    ui.selectbox(key="sale_selected").set_value(identifier).run()
                self.check(ui.button(key=f"sale_cancel_submit_{identifier}").disabled,"Cancelar venda exige consentimento")
                ui.checkbox(key=f"sale_cancel_consent_{identifier}").check().run()
                ui.button(key=f"sale_cancel_submit_{identifier}").click().run()
                self.check(bool(ui.error),"Cancelar venda exige justificativa/restituição")
                ui.text_area(key=f"sale_cancel_reason_{identifier}").set_value("Demonstração: cancelamento de venda pelo formulário")
                if stage == "IN_PROGRESS":
                    ui.checkbox(key=f"sale_components_returned_{identifier}").check()
                ui.button(key=f"sale_cancel_submit_{identifier}").click().run()
                self.healthy(ui,"Venda cancelada pela interface / "+kind+" / "+stage)
            detail = self.demo.sales.detail(self.identity,identifier)
            self.check(detail["sale"]["status"] == "CANCELLED","Cancelamento da venda persistido / "+stage)
            if kind == "ASSEMBLY":
                self.check(detail["assembly"]["status"] == "CANCELLED","Ordem cancelada junto à venda / "+stage)

    def inventory_correction(self):
        if "inventory-correction" in self.demo.manifest.get("ui_operations",{}):
            return
        product = self.demo.manifest["steps"]["products/CPU-01"]["id"]
        location = self.demo.manifest["steps"]["stock_locations/Almoxarifado A"]["id"]
        before = self.demo.inventory.position(self.identity,product,location)
        self.check(before["reserved"] > 0,"Demonstração mantém reserva ativa para validar inventário")
        ui = self.app("Estoque")
        ui.button(key="inventory_new").click().run()
        ui.selectbox(key="inventory_product").set_value(product).run()
        ui.selectbox(key="inventory_location").set_value(location).run()
        self.widget(ui.text_input,"Quantidade física contada").set_value(str(before["reserved"]-1))
        self.widget(ui.text_area,"Justificativa da contagem").set_value("Demonstração: quantidade inferior à reserva").run()
        self.check(bool(ui.error) and ui.button(key="inventory_submit").disabled,"Contagem inferior à reserva bloqueada na interface")
        self.widget(ui.text_input,"Quantidade física contada").set_value(str(before["quantity"]))
        self.widget(ui.text_area,"Justificativa da contagem").set_value("Demonstração: correção vinculada pela interface")
        self.widget(ui.text_input,"ID da contagem anterior corrigida (opcional)").set_value(str(self.demo.manifest["ui_operations"]["inventory-count"])).run()
        self.widget(ui.checkbox,"Confirmo a quantidade, a justificativa e o ajuste apresentado").check().run()
        ui.button(key="inventory_submit").click().run()
        self.check(any("mesmo produto e local" in item.value for item in ui.error),"Correção em outra posição rejeitada pelo serviço na interface")
        previous = self.demo.manifest["steps"]["count/conferência sem divergência"]["id"]
        self.widget(ui.text_input,"ID da contagem anterior corrigida (opcional)").set_value(str(previous)).run()
        self.widget(ui.checkbox,"Confirmo a quantidade, a justificativa e o ajuste apresentado").check().run()
        ui.button(key="inventory_submit").click().run()
        self.healthy(ui,"Correção vinculada de inventário registrada pelo formulário")
        count = self.demo.inventory.history(self.identity,product,location)[0]
        self.check(count["corrects_id"] == previous and count["delta"] == 0,"Correção sem divergência preserva vínculo e saldo")
        self.saved("inventory-correction",count["id"])

    def reconcile(self):
        with self.database.transaction() as conn:
            # Consultas independentes das agregações apresentadas na tela.
            positions = conn.execute("SELECT p.*,coalesce(m.net,0) AS movements,coalesce(r.reserved,0) AS reservations FROM erp.stock_positions p "
                "LEFT JOIN (SELECT product_id,location_id,sum(quantity) AS net FROM erp.stock_movements GROUP BY product_id,location_id) m USING(product_id,location_id) "
                "LEFT JOIN (SELECT product_id,location_id,sum(quantity) AS reserved FROM erp.stock_reservations WHERE status='ACTIVE' GROUP BY product_id,location_id) r USING(product_id,location_id)").fetchall()
            self.check(all(p["quantity"] == p["movements"] and p["reserved"] == p["reservations"] and 0 <= p["reserved"] <= p["quantity"] for p in positions),"Todas as posições conciliam com movimentos e reservas ativas")
            self.check(conn.execute("SELECT count(*) AS n FROM erp.inventory_counts c LEFT JOIN erp.stock_movements m ON m.inventory_count_id=c.id "
                "WHERE (c.delta=0 AND m.id IS NOT NULL) OR (c.delta<>0 AND (m.id IS NULL OR m.quantity<>c.delta))").fetchone()["n"] == 0,"Contagens conciliam com ajustes, incluindo ausência de movimento quando delta zero")
            self.check(conn.execute("SELECT count(*) AS n FROM erp.financial_titles f JOIN erp.purchases p ON p.id=f.purchase_id WHERE f.amount<>p.total").fetchone()["n"] == 0,"Títulos a pagar iguais às compras")
            self.check(conn.execute("SELECT count(*) AS n FROM erp.financial_titles f JOIN erp.sales s ON s.id=f.sale_id WHERE f.amount<>s.total").fetchone()["n"] == 0,"Títulos a receber iguais às vendas")
            tables = ("categories","customers","suppliers","stock_locations","products","purchases","purchase_items","purchase_events",
                "sales","sale_items","sale_events","assembly_orders","assembly_events","stock_reservations","stock_positions","stock_movements",
                "inventory_counts","financial_titles","settlements","financial_events","catalog_audit")
            counts = {table:conn.execute("SELECT count(*) AS n FROM erp."+table).fetchone()["n"] for table in tables}
            states = {table:conn.execute("SELECT status,count(*) AS count FROM erp."+table+" GROUP BY status ORDER BY status").fetchall()
                      for table in ("purchases","sales","assembly_orders","financial_titles","settlements")}
            expected_cash = conn.execute("SELECT coalesce(sum(signed_amount),0) AS total FROM erp.cash_movements").fetchone()["total"]
        reconciliation = self.demo.finance.reconcile(self.identity)
        self.check(reconciliation["inconsistent"] == 0,"Conciliação financeira: zero inconsistências")
        report = self.demo.finance.cashflow(self.identity,date(2000,1,1),today())
        self.check(report["closing"] == expected_cash,"Caixa total conferido com soma independente dos movimentos")
        result = dict(executed_on=str(today()),fictional=True,auth="AppTest com identidade técnica fictícia; Google do servidor inalterado",
            checks=len(self.checks),passed=self.checks,counts=counts,states=states,
            reconciliation=reconciliation,overview=self.demo.finance.overview(self.identity),
            cash={k:v for k,v in report.items() if k != "movements"})
        REPORT.write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str)+"\n")
        print(json.dumps({"checks_passed":len(self.checks),"counts":counts,"reconciliation":reconciliation},ensure_ascii=False))

    def run(self):
        self.catalog_forms()
        print("Formulários e buscas dos cinco cadastros conferidos.",flush=True)
        self.commercial_forms()
        self.inventory_form()
        self.cancellation_forms()
        self.inventory_correction()
        print("Entradas de compra, vendas, montagem, inventário e financeiro conferidas.",flush=True)
        self.queries()
        self.reconcile()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply",action="store_true",help="Autoriza manter as operações fictícias dos formulários no banco local")
    if not parser.parse_args().apply:
        parser.error("Este ensaio grava operações fictícias. Informe --apply para executar localmente.")
    DemoValidation().run()
