"""Consulta, criação e edição cadastral em telas focadas; SQL nos serviços."""

import streamlit as st

from erp.ui.tables import display_table, record_table
from erp.ui.pagination import requested_page, page_controls

from erp.core.catalog import CatalogError
from erp.ui.sections import task_menu,record_picker,focus_key,clear_selection
from erp.ui.design import page_heading,summary,form_panel,primary_button


def render_catalog(service, identity, *, title, fields):
    entity = service.entity
    selection = f"record_{entity}"
    menu = f"catalog_view_{entity}"
    if st.session_state.pop("catalog_reset_selection",None) == entity:
        clear_selection(selection)
        st.session_state[menu] = "Consultar"
    if saved := st.session_state.pop(f"_catalog_saved_{entity}",None):
        st.session_state[menu] = "Consultar"
        st.session_state[focus_key(selection)] = saved
        st.session_state[selection] = saved
    page_heading(title,"Consulte registros e mantenha os dados da operação organizados.",section="Cadastros")
    view = task_menu(title,["Consultar","Novo"],key=menu,selection_key=selection)
    if message := st.session_state.pop("catalog_message",None):
        st.success(message)
    if view == "Novo":
        with form_panel("catalog_editor"):
            _editor(service,identity,entity,None,fields)
        return
    focused = st.session_state.get(focus_key(selection))
    if focused is None:
        search = st.text_input("Buscar por nome",key=f"search_{entity}",placeholder="Digite parte do nome para filtrar",persist_state="session")
        result = service.page(identity,search,page=requested_page("catalog_"+entity,(search,)))
        rows = result["rows"]
        page_controls(result,key="catalog_"+entity,selection_key=selection)
        summary([("Registros na consulta",result["total"]),("Ativos na consulta",result["summary"]["active"]),("Inativos na consulta",result["summary"]["inactive"])])
        if not rows:
            st.info("Nenhum cadastro corresponde à busca. Altere o nome ou abra Novo.")
            return
        record_table([{"ID":r["id"],"Nome":r["name"],"Situação":"Ativo" if r["active"] else "Inativo",
                       **({"SKU":r["sku"],"Preço (R$)":r["sale_price"]} if "sku" in service.fields else {})} for r in rows],record_ids=[r["id"] for r in rows],selection_key=selection,context=(search,result["page"],entity),hide_index=True,width="stretch")
        st.caption("Selecione um registro desta página para editar ou excluir. Indicadores incluem todos os resultados dos filtros.")
    else:
        rows = service.page(identity,page=st.session_state.get("catalog_"+entity+"_page",1))["rows"]
        if focused not in {row["id"] for row in rows}:
            rows.append(service.get(identity,focused))
    options = {r["id"]:r for r in rows}
    selected = record_picker(list(options),key=selection,label="Consultar cadastro",format_func=lambda value:f"{value} — {options[value]['name']}")
    if selected is not None:
        with form_panel("catalog_editor"):
            _editor(service,identity,entity,selected,fields)


def _editor(service,identity,entity,selected,fields):
    marker = (entity,selected)
    if st.session_state.get("catalog_marker") != marker:
        st.session_state["catalog_marker"] = marker
        st.session_state["catalog_snapshot"] = dict(service.get(identity,selected)) if selected else None
    current = st.session_state.get("catalog_snapshot") or {}
    revision = str(current.get("updated_at",f"new_{st.session_state.get(f'catalog_new_revision_{entity}',0)}"))
    form_key = f"{entity}_{selected}_{revision}"
    if st.button("Atualizar dados",key=f"refresh_{entity}",icon=":material/refresh:"):
        st.session_state.pop("catalog_marker",None)
        st.rerun()
    st.subheader("Novo cadastro" if selected is None else "Editar cadastro")
    prefix = f"catalog_{form_key}"
    current = {**current,"_ui_key":prefix}
    with st.container(key=f"catalog_form_{form_key}"):
        data = {"name":st.text_input("Nome",value=current.get("name",""),max_chars=200,key=f"{prefix}_name",persist_state="session")}
        extra,can_save,hint = fields(current)
        data.update(extra)
        data["active"] = st.checkbox("Ativo",value=current.get("active",True),key=f"{prefix}_active",persist_state="session")
        submitted = primary_button("Salvar cadastro",skin_key="catalog_save",disabled=not can_save,icon=":material/check:",width="stretch",key=f"catalog_save_{entity}")
    if hint:
        st.info(hint)
    if submitted:
        try:
            saved = service.save(identity,data,record_id=selected,expected_updated_at=current.get("updated_at"))
        except CatalogError as error:
            st.error(str(error))
        else:
            st.session_state[f"_catalog_saved_{entity}"] = saved["id"]
            st.session_state["catalog_message"] = "Cadastro salvo com sucesso."
            st.session_state.pop("catalog_marker",None)
            st.session_state[f"catalog_new_revision_{entity}"] = st.session_state.get(f"catalog_new_revision_{entity}",0)+1
            st.rerun()
    if selected:
        with st.expander("Excluir cadastro"):
            st.caption("Para manter vínculos, desmarque Ativo e salve. Exclusão só é permitida para cadastros sem referências.")
            confirmed = st.checkbox("Confirmo a exclusão deste cadastro",key=f"confirm_{form_key}")
            if st.button("Excluir cadastro",disabled=not confirmed,key=f"delete_{form_key}"):
                try:
                    service.delete(identity,selected,current["updated_at"])
                except CatalogError as error:
                    st.error(str(error))
                else:
                    st.session_state["catalog_message"] = "Cadastro excluído; evento preservado no histórico."
                    st.session_state.pop("catalog_marker",None)
                    st.session_state["catalog_reset_selection"] = entity
                    st.rerun()
