# -*- coding: utf-8 -*-
"""A Visão gerencial no celular (Levi, 25/12/2026: "deixar mais responsivo"): a tabela "Por cliente", sem a caixa que rola,
empurrava a página para o lado (413 px num telefone de 375), e das tabelas de usinas só se via a primeira coluna."""
import pathlib
import re

HTML = (pathlib.Path(__file__).resolve().parents[1] / "plataforma" / "templates" / "gerencial.html").read_text(
    encoding="utf-8")


def test_toda_tabela_da_tela_rola_na_propria_caixa():
    tabelas = re.findall(r"<table id=\"(\w+)\"", HTML)
    assert tabelas == ["segTable", "allTable", "qTable"]
    for t in tabelas:
        assert re.search(r'<div class="tblwrap"[^>]*>\s*<table id="%s"' % t, HTML), t


def test_no_celular_cada_numero_da_usina_diz_o_que_e():
    """O cabeçalho some até 820 px: sem o `data-rot`, o número ficaria sem nome."""
    assert ".tusi thead{display:none}" in HTML
    for rot in ("Gerada (MWh)", "Meta P50 (MWh)", "PR", "PR Grid", "PR Meta", "Diff PR", "IPOA", "Previsto", "Diff IPOA"):
        assert HTML.count('data-rot="%s"' % rot) == 1, rot
    assert HTML.count('data-rot="Disponibilidade"') == 2          # com número e sem correspondência


def test_o_estilo_dos_filtros_fica_na_folha_e_nao_no_elemento():
    """No `style=""` ele venceria o @media do celular."""
    filtros = HTML[HTML.index('<div class="filtros">'):HTML.index('id="scorecard"')]
    assert "style=" not in filtros
