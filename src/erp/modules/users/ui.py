"""Administração de contas reais e demonstrativas, com confirmação e histórico."""
import streamlit as st

from erp.core.errors import ServiceError
from erp.modules.users.service import PROFILES
from erp.ui.design import page_heading, summary, form_panel
from erp.ui.sections import task_menu
from erp.ui.tables import display_table


def render_users(service, identity):
    page_heading('Usuários e perfis','Gerencie a equipe, os perfis e a situação das contas.',section='Governança')
    if not service.current(identity)['administrator']:
        st.info('Esta área é exclusiva de administradores. Seu perfil permite operar os demais módulos do ERP.')
        return
    if email := st.session_state.pop('_users_saved',None):
        st.session_state['users_view']='Consultar'
        st.session_state['user_selected']=email
        st.session_state['users_search']=''
        st.success('Usuário salvo. Registro e histórico atualizados.')
    view=task_menu('Usuários e perfis',['Consultar','Novo usuário','Permissões'],key='users_view')
    if view=='Permissões':
        display_table([{'Perfil':'Administrador','Módulos operacionais':'Acesso completo','Usuários e perfis':'Gerencia contas e consulta histórico'},
                       {'Perfil':'Operador','Módulos operacionais':'Acesso completo','Usuários e perfis':'Sem permissão de gestão'}],hide_index=True)
        st.info('Google autenticado + e-mail autorizado nos Secrets + usuário interno ativo são obrigatórios. Uma conta fictícia nunca recebe acesso real por esta tela.')
        st.caption('Administradores reais autorizados são protegidos. BI permanece em desenvolvimento.')
        return
    if view=='Novo usuário':
        _editor(service,identity)
        return
    search=st.text_input('Buscar usuário por nome, e-mail ou perfil',key='users_search',placeholder='Ex.: demonstração ou operador')
    rows=service.list(identity,search)
    summary([('Contas na consulta',len(rows)),('Ativas',sum(r['active'] for r in rows)),('Demonstrativas',sum(r['demonstration'] for r in rows))],key='users')
    if not rows:
        st.info('Nenhum usuário encontrado. Ajuste a busca ou cadastre uma conta demonstrativa.')
        return
    display_table([{'Nome':r['name'],'E-mail':r['email'],'Perfil':PROFILES[r['profile']],'Situação':'Ativa' if r['active'] else 'Inativa',
                    'Tipo':'Demonstração — sem login' if r['demonstration'] else 'Conta real',
                    'Login Google':'Autorizado' if r['google_allowed'] and r['active'] else 'Sem acesso'} for r in rows],hide_index=True)
    lookup={r['email']:r for r in rows}
    email=st.selectbox('Consultar usuário',list(lookup),index=None,placeholder='Selecione um usuário…',key='user_selected')
    if email:
        row=lookup[email]
        if row['protected']:
            st.info('Conta protegida: administrador real autorizado ou própria conta. Não pode ser alterada nesta tela.')
        else:
            _editor(service,identity,row)
        if row['id']:
            with st.expander('Histórico de alterações'):
                history=service.history(identity,row['id'])
                display_table([{'Data':r['occurred_at'],'Autor':r['actor'],'Antes':str(r['before_data'] or 'Cadastro inicial'),'Depois':str(r['after_data'])} for r in history],hide_index=True)


def _editor(service,identity,row=None):
    current=row or {'email':'','name':'','profile':'OPERATOR','active':True,'demonstration':True,'revision':0}
    with form_panel('user_editor'):
        with st.form('user_edit_'+str(current['email'] or 'new')):
            name=st.text_input('Nome do usuário',value=current['name'],max_chars=160)
            email=st.text_input('E-mail do usuário',value=current['email'],disabled=row is not None,placeholder='pessoa@example.invalid')
            profile=st.selectbox('Perfil de acesso',list(PROFILES),index=list(PROFILES).index(current['profile']),format_func=PROFILES.get,placeholder='Selecione um perfil…')
            demo=st.checkbox('Conta demonstrativa, sem login Google',value=current['demonstration'])
            active=st.checkbox('Conta ativa',value=current['active'])
            consent=st.checkbox('Confirmo o cadastro ou a alteração desta conta')
            st.caption('Contas reais também precisam estar autorizadas nos Secrets e, quando aplicável, no público do Google OAuth. Este cadastro não envia convites.')
            if st.form_submit_button('Salvar usuário'):
                if not consent:
                    st.error('Confirme a alteração antes de salvar.')
                    return
                try:
                    service.save(identity,email=email,name=name,profile=profile,active=active,demonstration=demo,expected_revision=current['revision'])
                except ServiceError as error:
                    st.error(str(error))
                else:
                    st.session_state['_users_saved']=email.strip().lower()
                    st.rerun()
