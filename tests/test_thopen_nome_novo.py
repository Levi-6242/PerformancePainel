# -*- coding: utf-8 -*-
"""A usina que muda de nome no BD_Thopen (09/12/2026: a Areia Branca virou Pacaembu, fonte_api.NOMES_NOVOS).

O nome velho vira o novo em tudo que o dashboard lê, antes e depois da troca no arquivo: a aba, a célula com o nome, a
linha da plataforma, o de-para do Nexus e os livros gravados com o nome velho (o mês fechado de novembro tem 30 linhas
"Areia Branca": sem o de-para, a Pacaembu ficaria sem número no mês fechado)."""
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "thopen"))

import disp_fechamento  # noqa: E402
import fonte_api  # noqa: E402
import operacao_mes  # noqa: E402


def _aba(nome, usina, dias):
    return {"aba": nome, "header_row": 1, "headers": ["Usina", "Data", "Comentário"],
            "linhas": [[i + 2, usina, "2026-11-%02d" % d, "texto com Areia Branca no meio"] for i, d in enumerate(dias)]}


def test_a_aba_e_a_celula_com_o_nome_velho_viram_o_novo():
    wb = fonte_api._workbook_de([_aba("Areia Branca", "Areia Branca", [1, 2]), _aba("Segredo", "Segredo", [1])])
    assert wb.sheetnames == ["Pacaembu", "Segredo"]
    ws = wb["Pacaembu"]
    assert ws["A2"].value == "Pacaembu" and ws["A3"].value == "Pacaembu"
    assert ws["C2"].value == "texto com Areia Branca no meio"      # só a célula que É o nome; o texto fica
    assert wb["Segredo"]["A2"].value == "Segredo"


def test_com_as_duas_abas_no_banco_a_nova_vence():
    # depois da troca no arquivo, a aba velha fica órfã no banco (a API não apaga aba)
    wb = fonte_api._workbook_de([_aba("Areia Branca", "Areia Branca", [1]), _aba("Pacaembu", "Pacaembu", [1, 2, 3])])
    assert wb.sheetnames == ["Pacaembu"]
    assert wb["Pacaembu"].max_row == 4


def test_o_livro_com_o_nome_velho_serve_o_novo():
    linhas = [{"usina": "Areia Branca", "dia": "2026-11-04", "x": 1}, {"usina": "Segredo", "dia": "2026-11-04"}]
    out = fonte_api.com_nome_novo(linhas)
    assert [l["usina"] for l in out] == ["Pacaembu", "Segredo"] and out[0]["x"] == 1
    assert linhas[0]["usina"] == "Areia Branca"                      # não mexe na linha de quem chamou
    assert fonte_api.nome_novo(" Areia Branca ") == "Pacaembu" and fonte_api.nome_novo(None) is None


def test_o_mes_fechado_com_areia_branca_e_o_numero_da_pacaembu(monkeypatch):
    monkeypatch.setattr(disp_fechamento, "ligado", lambda: True)
    linhas = [{"mes": "2026-11", "usina": "Areia Branca", "dia": "2026-11-%02d" % d, "disp_pct": v,
               "fechado_em": "2026-12-08T09:27:23-03:00", "origem": "teste"} for d, v in ((4, 55.0), (5, 100.0))]
    assert disp_fechamento.por_dia("Pacaembu", 2026, 11, linhas) == {dt.date(2026, 11, 4): 55.0,
                                                                     dt.date(2026, 11, 5): 100.0}


def test_a_plataforma_e_o_nexus_com_o_nome_velho_ligam_a_pacaembu():
    assert operacao_mes.chave("Areia Branca") in operacao_mes._nomes("Pacaembu")
    de_para = [{"usina_id": 77, "chave_externa": "Areia Branca"}]
    assert operacao_mes.ids_da_usina(de_para, "Pacaembu") == {77}


def test_a_carteira_e_as_listas_ja_dizem_pacaembu():
    import disp_comentarios
    import pvop_relatorio
    assert "Pacaembu" in disp_comentarios.SEGUEM_O_COS and "Areia Branca" not in disp_comentarios.SEGUEM_O_COS
    assert {v[0] for k, v in pvop_relatorio.MANUAL.items() if "areia branca" in k} == {"Pacaembu"}
    src = open(os.path.join(os.path.dirname(fonte_api.__file__), "dashboard_thopen.py"), encoding="utf-8").read()
    assert '"AP. do Taboado", "Pacaembu", "Aruanã"' in src
