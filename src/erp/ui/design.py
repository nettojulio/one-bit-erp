"""Identidade Tecnológica compartilhada; apenas apresentação, sem acesso ao banco."""

from html import escape
from pathlib import Path
from base64 import b64encode

import streamlit as st

ASSETS = Path(__file__).with_name("assets")


@st.cache_data
def asset_url(name):
    return "data:image/png;base64," + b64encode((ASSETS / name).read_bytes()).decode("ascii")


def apply_design():
    st.html((Path(__file__).with_name("theme.css")).read_text(encoding="utf-8"))
    st.html('<style>.st-key-erp_google_login button::before {content:"";width:20px;height:20px;'
            'flex:0 0 20px;background:url("'+asset_url("google-g.png")+'") center/contain no-repeat;}</style>')


def brand():
    st.html('<div class="erp-brand"><img class="erp-brand-icon" alt="Símbolo One Bit" src="'+asset_url("one-bit-icon.png")+'">'
            '<div><strong>One Bit <span>/ ERP</span></strong><small>Atacado e Varejo de Produtos de Informática</small></div></div>')


def login_page():
    with st.container(key="erp_login"):
        brand()
        st.html('<div class="erp-login-hero"><span class="erp-eyebrow">Tecnologia que conecta negócios</span>'
                '<h1 class="erp-login-title">Cada peça importa.<br><span>Cada venda também.</span></h1>'
                '<p class="erp-login-copy">A One Bit reúne componentes, periféricos e montagem de computadores '
                'sob encomenda, no atacado e no varejo. Nosso ERP conecta as etapas da operação para '
                'vender com mais organização, agilidade e controle.</p></div>')
        with st.container(key="erp_login_access"):
            st.html('<h2>Acesse seu espaço de trabalho</h2><p>Use uma conta Google autorizada pela One Bit.</p>')
            with st.container(key="erp_google_login"):
                if st.button("Entrar com Google",width="stretch",key="google_login"):
                    st.login()
            st.caption("Acesso restrito à equipe e às contas autorizadas para avaliação. Projeto acadêmico demonstrativo.")
        st.html('<div class="erp-login-benefits">'
                '<article><span>01 / VENDER</span><h2>Do orçamento à entrega</h2><p>Pedidos e clientes no mesmo fluxo, '
                'com estoque disponível para apoiar cada negociação.</p></article>'
                '<article><span>02 / OPERAR</span><h2>Peças no lugar certo</h2><p>Compras, reservas e montagens '
                'conectadas para acompanhar o que entra, sai e está em execução.</p></article>'
                '<article><span>03 / CRESCER</span><h2>Clareza para decidir</h2><p>Contas a pagar, recebimentos '
                'e caixa integrados para enxergar os resultados da operação.</p></article></div>')


def welcome_user(name, email):
    name = name.strip() if isinstance(name,str) and name.strip() else email
    st.html(f'<div class="erp-user"><span>Boas-vindas, <strong>{escape(name)}!</strong></span>'
            f'<small>{escape(email)}</small></div>')


def page_heading(title, description, *, section="Operação"):
    st.html(f'<div class="erp-page-heading"><div class="erp-eyebrow">{escape(section)}</div>'
            f'<h1>{escape(title)}</h1><p>{escape(description)}</p></div>')


def status_badge(label, tone="neutral"):
    tone = tone if tone in {"neutral", "success", "warning"} else "neutral"
    st.html(f'<span class="erp-status erp-status-{tone}">{escape(label)}</span>')


def summary(items, *, key="summary"):
    """Indicadores operacionais da consulta atual; valores já calculados pelo chamador."""
    with st.container(key=f"erp_summary_{key}"):
        for index,(column,(label,value)) in enumerate(zip(st.columns(len(items)),items)):
            with column.container(key=f"erp_metric_{key}_{index}"):
                st.metric(label,value)


def form_panel(key):
    return st.container(border=True,key=f"erp_panel_{key}")


def primary_button(label, *, skin_key, **kwargs):
    """Botão nativo com contraste escuro sobre o destaque verde-água."""
    with st.container(key=f"erp_primary_{skin_key}"):
        return st.button(label,type="primary",**kwargs)


def primary_submit(label, *, skin_key, **kwargs):
    with st.container(key=f"erp_primary_{skin_key}"):
        return st.form_submit_button(label,type="primary",**kwargs)
