# -*- coding: utf-8 -*-
"""Análise das usinas, 03/12/2026 (Levi): "o filtro não tá filtrando de fato"; a lista com todas as colunas e cabeçalhos
ao centro; "não aceito scroll despadronizado".

O filtro: escolher o mês no painel relia o servidor na hora, mas a visão geral não dizia que estava lendo. O título já
mostrava o mês novo com os números do anterior até a resposta chegar (o outubro frio levou 91,7 s no servidor), e quem
trocava de novo no meio via a resposta atrasada pintar por cima: título "dezembro", números de novembro. Provado numa
cópia local da tela com o dado de produção e um atraso na leitura (antes: os dois defeitos; depois: nenhum).
"""
import re

import app


def _tela():
    with app.app.test_client() as c:
        c.application.config["TESTING"] = True
        with c.session_transaction() as s:
            s["auth"] = True
        r = c.get("/painel/analise-das-usinas")
    assert r.status_code == 200
    return r.get_data(as_text=True)


def test_so_a_resposta_do_ultimo_pedido_pinta_e_o_mes_muda_junto_com_os_numeros():
    h = _tela()
    corpo = h[h.index("async function ler("):h.index("async function gravaOculta(")]
    assert "const vez = ++LER_VEZ;" in corpo
    assert corpo.count("if (vez !== LER_VEZ) return;") == 2, "a resposta e o erro atrasados não pintam por cima"
    assert "V = j; MES = mes;" in corpo, "o mês da tela só muda quando os números dele chegam"


def test_o_mes_do_painel_vale_no_aplicar_e_voltar_ao_mes_da_tela_cancela_a_leitura():
    h = _tela()
    assert 'if (id === "fmes") { ABERTO_DD = null; if (FLD) FLD.mes = v; }' in h
    assert "MES = v; ler()" not in h, "escolher o mês não relê antes do Aplicar"
    apl = h[h.index("function aplicarFiltros()"):h.index("function painelFiltros()")]
    assert "if (m === MES) { LER_VEZ++; LENDO_MES = null;" in apl
    assert h.count("aplicarFiltros();") == 2, "o botão Aplicar e o Enter nos campos passam pelo mesmo caminho"


def test_enquanto_le_a_visao_geral_diz_o_mes_e_nao_mostra_os_numeros_do_anterior():
    h = _tela()
    g = h[h.index("function geral()"):h.index("function cardsPorCliente(")]
    assert "Lendo ${esc(nomeMes(LENDO_MES))}…" in g
    assert re.search(r"LENDO_MES && LENDO_MES !== MES \? `<div class=\"toast\">Lendo", g), "no lugar dos cards e da lista"
    assert "segue ${esc(nomeMes(MES))}" in g, "a falha aparece no topo e diz qual mês segue na tela"


def test_a_lista_tem_todas_as_colunas_e_cabecalhos_ao_centro():
    h = _tela()
    css = h[:h.index("</style>")]
    regras = re.findall(r"\.us (?:th|td|th\.esq,\.us td\.esq)\{[^}]*\}", css)
    assert regras and all("text-align:center" in r for r in regras)
    assert not re.search(r"\.us [^{]*\{[^}]*text-align:(left|right)", css)


def test_toda_rolagem_da_tela_e_a_do_nexus_nos_dois_temas():
    h = _tela()
    css = h[:h.index("</style>")]
    assert "*{scrollbar-width:thin;scrollbar-color:var(--rolagem) transparent}" in css
    assert "--rolagem:#243154;--rolagem-hover:#34426b" in css, "o tom do nexus.css no escuro"
    assert "--rolagem:#c3c9d3;--rolagem-hover:#a3abb8" in css, "e no claro"
    assert "::-webkit-scrollbar-button{display:none}" in css
