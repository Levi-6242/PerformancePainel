# -*- coding: utf-8 -*-
"""O BD_Thopen em memória sem planilha (09/12/2026, fonte_api.Livro e fonte_api._marca).

Caso: o Raio-X de 09/12 mostrou o web e o worker com 60% da RAM do servidor, e o BD_Thopen inteiro montado em
openpyxl.Workbook em cada processo (187 MB medidos para 106 abas; as mesmas linhas em tuplas, 35 MB), baixado de novo a
cada 10 min para descobrir que era igual. Levi: "BD Thopen inteiro montado em planilha, em openpyxl. Qual o sentido disso?
Se a gente já tem todos esses dados no PG (...) pode tirar". O livro leve tem de dar as MESMAS respostas que o openpyxl
dava aos leitores do dashboard (conferido com o BD de verdade: 1,08 milhão de células, 0 diferença). Sem rede."""
import datetime as dt
import os
import sys
import time

import openpyxl
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "thopen"))

import fonte_api  # noqa: E402

PACOTE = [
    # cabeçalho na linha 2 (título em cima), começa na coluna B, linha 4 ausente, rabo vazio, 0 e "" no meio
    {"aba": "Historico", "header_row": 2, "headers": [None, "Usina", "Data", "Energia Produzida (kWh)", "Obs"],
     "linhas": [[3, None, "Segredo", "2026-11-01", 100.5, ""], [5, None, "Segredo", "2026-11-03T10:30", 0, None],
                [6, "", "", None, None, None]]},
    # cabeçalho que já veio como linha de dado: não é escrito de novo
    {"aba": "Clientes", "header_row": 1, "headers": ["Usina", "Cliente"],
     "linhas": [[1, "Usina", "Cliente"], [2, "Segredo", "X", "sobra"]]},
    {"aba": "Vazia", "header_row": 1, "headers": None, "linhas": []},
]


def _openpyxl_de(pacote):
    """O livro como era montado até 09/12/2026 (a régua do teste)."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for s in pacote:
        ws = wb.create_sheet(s["aba"][:31])
        for linha in s["linhas"]:
            for c, v in enumerate(linha[1:], start=1):
                if v is not None and v != "":
                    ws.cell(row=linha[0], column=c, value=fonte_api._valor(v))
        hdr, hr = s.get("headers"), s.get("header_row") or 1
        if hdr and not any(ws.cell(row=hr, column=c).value for c in range(1, len(hdr) + 1)):
            for c, h in enumerate(hdr, start=1):
                if h not in (None, ""):
                    ws.cell(row=hr, column=c, value=h)
    return wb


def test_o_livro_leve_responde_igual_ao_openpyxl():
    leve, velho = fonte_api._workbook_de(PACOTE), _openpyxl_de(PACOTE)
    assert leve.sheetnames == velho.sheetnames and [a.title for a in leve.worksheets] == velho.sheetnames
    for nome in velho.sheetnames:
        a, b = velho[nome], leve[nome]
        assert (b.max_row, b.max_column) == (a.max_row, a.max_column), nome
        linhas, colunas = a.max_row, a.max_column
        # sem intervalo ANTES de qualquer outra leitura: no openpyxl, ler uma célula que não existe a CRIA
        assert list(b.iter_rows(values_only=True)) == list(a.iter_rows(values_only=True)), nome
        for r in range(1, linhas + 1):
            assert [c.value for c in b[r]] == [c.value for c in a[r]][:colunas], (nome, r)
        # o intervalo maior que a aba por último (a aba do openpyxl cresce com a leitura)
        for kw in (dict(min_row=2, max_row=3, min_col=2, max_col=3), dict(min_row=1, max_row=8, min_col=1, max_col=7)):
            assert list(b.iter_rows(values_only=True, **kw)) == list(a.iter_rows(values_only=True, **kw)), (nome, kw)
    h = leve["Historico"]
    assert h["B3"].value == "Segredo" and h["C3"].value == dt.date(2026, 11, 1)          # a data volta a ser data
    assert h["C5"].value == dt.datetime(2026, 11, 3, 10, 30) and h["D5"].value == 0      # o zero é valor
    assert h["E3"].value is None and h.cell(4, 3).value is None and h["Z99"].value is None
    assert h.tables == {} and "Historico" in leve and "Outra" not in leve


def test_o_dashboard_acha_as_mesmas_tabelas(monkeypatch):
    monkeypatch.setenv("THOPEN_PREAQUECE", "0")
    import dashboard_thopen as dth
    leve, velho = fonte_api._workbook_de(PACOTE), _openpyxl_de(PACOTE)
    assert dth._indexa(leve) == dth._indexa(velho)
    ref = dth._ref_da_aba(leve["Historico"])
    assert ref == "B2:E5" and dth._header(leve["Historico"], ref)[:2] == ["Usina", "Data"]
    assert dth._range_rows(leve["Historico"], ref) == dth._range_rows(velho["Historico"], ref)


@pytest.fixture
def api(monkeypatch):
    """A API de mentira: o livro com `updated_at` e uma aba; conta as páginas de linhas pedidas."""
    est = {"updated_at": "2026-12-08T00:38:52-03:00", "linhas": 1, "valor": 10.0, "paginas": 0}

    def get(caminho, tok, tentativas=3):
        if caminho == "/api/workbooks":
            return [{"key": fonte_api.WORKBOOK, "updated_at": est["updated_at"]}]
        if caminho == "/api/sheets":
            return [{"id": 7, "workbook_key": fonte_api.WORKBOOK, "sheet_name": "Segredo", "row_count": est["linhas"],
                     "column_count": 3, "header_row": 1}]
        est["paginas"] += 1
        return {"rows": [{"row_number": 2, "headers": ["Usina", "Data", "Energia Produzida (kWh)"],
                          "values": ["Segredo", "2026-11-01", est["valor"]]}]}
    monkeypatch.setattr(fonte_api, "_get", get)
    monkeypatch.setattr(fonte_api, "_cache", {"ts": 0.0, "wb": None, "erro": None, "origem": None, "proxima": 0.0,
                                              "recarregando": False, "assinatura": None})
    monkeypatch.setattr(fonte_api, "_grava_cache", lambda pacote, ts: None)
    monkeypatch.setattr(fonte_api, "_token", lambda: "tok")
    return est


def test_a_recarga_nao_baixa_quando_o_banco_nao_subiu_de_novo(api):
    wb = fonte_api.workbook()
    assert api["paginas"] == 1 and wb["Segredo"]["C2"].value == 10.0
    fonte_api._cache["ts"] = 1.0                                   # venceu o TTL
    fonte_api._recarrega_em_fundo()
    assert api["paginas"] == 1 and fonte_api._cache["wb"] is wb    # perguntou, era o mesmo: nenhuma página de linhas
    assert time.time() - fonte_api._cache["ts"] < 5 and fonte_api._cache["recarregando"] is False


def test_a_subida_nova_e_a_aba_que_cresceu_baixam(api):
    wb = fonte_api.workbook()
    api.update(updated_at="2026-12-09T23:40:00-03:00", valor=20.0)
    fonte_api._recarrega_em_fundo()
    assert api["paginas"] == 2 and fonte_api._cache["wb"] is not wb and fonte_api._cache["wb"]["Segredo"]["C2"].value == 20.0
    api["linhas"] = 2                                              # a contagem da aba mudou sem o livro mudar de hora
    fonte_api._recarrega_em_fundo()
    assert api["paginas"] == 3


def test_de_tempos_em_tempos_baixa_tudo_e_o_atualizar_baixa_na_hora(api):
    """A marca não enxerga a linha editada por PUT (a API não mexe na hora do livro): a rede de segurança."""
    wb = fonte_api.workbook()
    api["valor"] = 30.0                                            # mudou por PUT: a marca segue igual
    fonte_api._recarrega_em_fundo()
    assert api["paginas"] == 1 and fonte_api._cache["wb"] is wb
    fonte_api._cache["inteiro"] -= fonte_api.INTEIRO_S + 1         # passou o prazo da baixa inteira
    fonte_api._recarrega_em_fundo()
    assert api["paginas"] == 2 and fonte_api._cache["wb"]["Segredo"]["C2"].value == 30.0
    api["valor"] = 40.0
    assert fonte_api.workbook(forcar=True)["Segredo"]["C2"].value == 40.0 and api["paginas"] == 3


def test_sem_a_hora_do_livro_ou_com_a_pergunta_falhando_baixa_como_antes(api, monkeypatch):
    fonte_api.workbook()
    api["updated_at"] = None
    fonte_api._recarrega_em_fundo()
    assert api["paginas"] == 2                                     # a API não disse a hora: não afirma que é o mesmo
    real = fonte_api._marca
    api["updated_at"] = "2026-12-08T00:38:52-03:00"
    fonte_api._recarrega_em_fundo()                                # guarda uma marca boa
    monkeypatch.setattr(fonte_api, "_marca", lambda tok, sheets=None: (_ for _ in ()).throw(OSError("sem rede"))
                        if sheets is None else real(tok, sheets))
    n = api["paginas"]
    fonte_api._recarrega_em_fundo()
    assert api["paginas"] == n + 1
