# -*- coding: utf-8 -*-
"""A usina que saiu da operação do cliente (16/12/2026: as da SPE 39 saíram da Thopen em 12/2026; Levi: "só mantém o
histórico"): some do mês da saída em diante e segue até o mês anterior. Dados falsos, nada de rede."""
import datetime as dt
import os
import sys

import pytest

AQUI = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(AQUI, "..", "thopen"))
import dashboard_thopen as dth  # noqa: E402
import fonte_operacao  # noqa: E402
import operacao_mes  # noqa: E402
import pvop_relatorio  # noqa: E402

DIAS = [{"data": dt.date(2026, m, d), "ger": 1000.0, "ipoa": 5.0, "disp": 1.0, "com": None}
        for m in (11, 12) for d in range(1, 11)]
META = {11: {"meta": 9000.0, "metairr": 50.0}, 12: {"meta": 9000.0, "metairr": 50.0}}


def test_a_regra_vale_do_mes_da_saida_em_diante():
    assert dth._na_operacao("Segredo", 2026, 11) and not dth._na_operacao("Segredo", 2026, 12)
    assert not dth._na_operacao("Segredo", 2027, 1)
    assert not dth._na_operacao("Santo Antonio do Platina", 2026, 12)     # o nome do BD pelo canônico
    assert dth._na_operacao("Altair", 2026, 12)


@pytest.fixture
def cli(monkeypatch):
    monkeypatch.delenv("THOPEN_LOGIN", raising=False)
    monkeypatch.setenv("THOPEN_OPERACAO", "0")
    monkeypatch.setattr(dth, "_daily_records", lambda u: DIAS)
    monkeypatch.setattr(dth, "_ghi_por_dia", lambda u: {})
    monkeypatch.setattr(dth, "_chuva_por_dia", lambda u: {})
    monkeypatch.setattr(dth, "_meta2026", lambda u: META)
    monkeypatch.setattr(dth, "_registro", lambda: {u: {"pot_mwp": 1.0} for u in ("Altair", "Segredo", "Cipó Guaçu")})
    monkeypatch.setattr(fonte_operacao, "dados", lambda *a, **k: {"disponibilidade_dia": [1]})
    monkeypatch.setattr(operacao_mes, "disp_por_dia", lambda *a, **k: {})
    monkeypatch.setattr(dth, "_wb", lambda: None)
    monkeypatch.setattr(dth, "_state", dict(dth._state, daily={u: ("x", "A1") for u in ("Altair", "Segredo", "Cipó Guaçu")}))
    monkeypatch.setattr(dth, "_polaris_records", lambda: {})
    monkeypatch.setattr(dth, "_sheet_records", lambda: {})
    monkeypatch.setattr(dth, "CARTEIRAS", dict(dth.CARTEIRAS, Thopen=["Altair", "Cipó Guaçu"], Copel=["Segredo"]))
    return dth.app.test_client()


def test_a_visao_geral_tira_a_usina_do_mes_da_saida(cli):
    nov = cli.get("/api/t/geral?carteira=Portfólio&ano=2026&mes=11").get_json()
    dez = cli.get("/api/t/geral?carteira=Portfólio&ano=2026&mes=12").get_json()
    assert sorted(l["usina"] for l in nov["linhas"]) == ["Altair", "Cipó Guaçu", "Segredo"]
    assert [l["usina"] for l in dez["linhas"]] == ["Altair"]


def test_os_registros_tiram_a_usina_do_mes_da_saida(cli):
    nov = cli.get("/api/t/registros?carteira=Portfólio&ano=2026&mes=11").get_json()
    dez = cli.get("/api/t/registros?carteira=Portfólio&ano=2026&mes=12").get_json()
    assert [u["usina"] for u in nov["usinas"]] == ["Altair", "Cipó Guaçu", "Segredo"]
    assert [u["usina"] for u in dez["usinas"]] == ["Altair"]


def test_o_seletor_leva_o_mes_da_saida_e_o_historico_fica(cli):
    r = cli.get("/api/t/usinas").get_json()
    assert {"Altair", "Cipó Guaçu", "Segredo"} <= set(r["usinas"])          # o histórico segue no seletor
    assert r["saida"] == {"Cipó Guaçu": [2026, 12], "Segredo": [2026, 12]}


def test_o_fechamento_do_mes_so_com_as_usinas_dele():
    assert "Segredo" in dth._usinas_do_5080(2026, 11) and "Segredo" not in dth._usinas_do_5080(2026, 12)
    assert "Segredo" in dth._usinas_do_5080()                               # a contestação aceita o histórico


def test_a_conferencia_da_pv_operation_tira_a_usina(monkeypatch):
    def por_usina(disp, ano, mes):
        d = dt.date(ano, mes, 5)
        return {u: {d: {"sem_dado": False, "pvop": 100.0, "partes": []}} for u in ("Altair", "Segredo")}
    disp = [{"dia": "2026-%02d-05" % m, "nome": "x", "usina": "Altair"} for m in (11, 12)]
    monkeypatch.setattr(dth, "_pvop_livros", lambda: (disp, [], []))
    monkeypatch.setattr(pvop_relatorio, "por_usina", por_usina)
    monkeypatch.setattr(dth, "_op_dados", lambda: None)
    monkeypatch.setattr(dth, "_disp_grid", lambda u, a, m: {})
    monkeypatch.setattr(dth, "_cos_do_mes", lambda u, a, m, d: ({}, {}))
    monkeypatch.setattr(dth, "CARTEIRAS", dict(dth.CARTEIRAS, Thopen=["Altair", "Cipó Guaçu"]))
    nov, dez = dth.conferencia_pvop(2026, 11), dth.conferencia_pvop(2026, 12)
    assert sorted({l["usina"] for l in nov["linhas"]}) == ["Altair", "Segredo"]
    assert {l["usina"] for l in dez["linhas"]} == {"Altair"}
    # "fora da PV Operation" é a usina da carteira que a PV Operation não mandou: a que saiu não conta mais
    assert nov["fora_da_pvop"] == ["Cipó Guaçu"] and dez["fora_da_pvop"] == []


def test_a_segunda_da_semana():
    assert dth._segunda_da_semana("2026-W49") == dt.date(2026, 11, 30)
    assert dth._segunda_da_semana("") is None and dth._segunda_da_semana("lixo") is None


def test_a_tela_filtra_o_seletor_e_as_carteiras_pelo_mes():
    html = open(os.path.join(AQUI, "..", "thopen", "templates", "dashboard_thopen.html"), encoding="utf-8").read()
    assert "SAIDA=u.saida||{}" in html and "function usinasDoMes()" in html and "function marcaCarteiras()" in html
    assert "const US=usinasDoMes();" in html                                # o seletor
