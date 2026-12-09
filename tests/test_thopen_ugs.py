# -*- coding: utf-8 -*-
"""A disponibilidade de cada UG debaixo do número da usina (09/12/2026, a Segredo: operacao_mes.UGS).

Levi: "abaixo do número da disponibilidade separe direitinho as [cabines] (...) ao expandir, ver o dia a dia por cabine,
pela conta da Grid e da Thopen, caso tenha"; "troca por UG 1, UG 2". A Grid sai das linhas da disponibilidade_os_dia (a
mesma régua da usina: a média das UGs pela potência é o número dela); a Thopen, das partes "Segredo 1.1" a "1.5" do
relatório diário da PV Operation. Sem rede: os dados são de mentira."""
import datetime as dt
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "thopen"))

import operacao_mes  # noqa: E402

POT = 6697.1
D = dt.date


def _os(dia, escopo, kwp, h):
    return {"mes": "2026-11", "dia": "2026-11-%02d" % dia, "usina": "Segredo", "escopo": escopo, "kwp": kwp,
            "h_perdidas": h, "usina_ids": [128], "fonte": "cos"}


def _dados():
    oss = [_os(1, "Usina inteira", POT, 5.0),                 # a usina parada 5 h: todas as UGs perdem 5 h
           _os(2, "Cabine 5", POT / 5, 2.0),                  # a cabine 5 parada o dia todo (10 h x 1/5 da usina)
           _os(3, "Inversor 3.2", POT / 40, 0.25),            # 1 dos 8 inversores da UG 3 parado o dia todo
           _os(3, "Trafo auxiliar", POT / 10, 0.5)]           # o escopo que não diz a UG: a perda vai a todas
    h_dia = {1: 5.0, 2: 2.0, 3: 0.75, 4: 0.0}
    disp = [{"mes": "2026-11", "dia": "2026-11-%02d" % d, "usina": "Segredo", "pot_kwp": POT,
             "disp": 100 * (1 - h / 10), "h_perdidas": h, "usina_ids": [128]} for d, h in h_dia.items()]
    return {"atualizacao": [{"mes": "2026-11", "disponibilidade_os_dia": len(oss)}], "disponibilidade_dia": disp,
            "disponibilidade_os_dia": oss, "de_para": []}


@pytest.mark.parametrize("escopo,ug", [
    ("Usina inteira", 0), ("Cabine 5", {5: 1.0}), ("SKID 2", {2: 1.0}), ("UG 3", {3: 1.0}), ("Inversor 4.7", {4: 1.0}),
    ("cabine 9", None), ("Trafo", None), ("", None), ("Usina", None),
    # 09/12/2026, a Segredo em 22/11 e 24/11: a lista, o plural e a faixa (a 1ª versão lia só o 1º número)
    ("Cabine 1 e Cabine 2", {1: 0.5, 2: 0.5}), ("Cabines 1 e 2", {1: 0.5, 2: 0.5}),
    ("Cabines 1 a 4", dict.fromkeys(range(1, 5), 0.25)), ("SKID 1, 2 e 4", dict.fromkeys((1, 2, 4), 1 / 3)),
    ("Inversores 1.1 a 4.8 (cabines 1 a 4)", dict.fromkeys(range(1, 5), 0.25)),
    ("Inversores 1.7 a 2.2", {1: 0.5, 2: 0.5}), ("Inversores 1.3 e 1.4", {1: 1.0}),
    ("Cabine 1 desligada de 14/11 as 09:21 a 14/11 as 11:13", {1: 1.0}), ("Cabine 4 - 14/11", {4: 1.0})])
def test_a_ug_pelo_escopo(escopo, ug):
    r = operacao_mes.ug_do_escopo(escopo, 5, 8)
    assert r == (pytest.approx(ug) if isinstance(ug, dict) else ug)


def test_duas_cabines_na_mesma_linha_tiram_das_duas():
    """A Segredo em 22/11/2026: "Cabine 1 e Cabine 2" desligadas 7 h 35 min com a cabine 5 parada o dia todo; a usina
    49,70, as UGs 1 e 2 a 24,17 cada e a média das UGs o número da usina (a 1ª versão dava 0 na UG 1, 100 na UG 2 e
    média 60,00)."""
    oss = [_os(22, "Cabine 1 e Cabine 2", 2 * POT / 5, 7.5833 * 2 / 5), _os(22, "Cabine 5", POT / 5, 2.0)]
    h = 7.5833 * 2 / 5 + 2.0
    dados = {"atualizacao": [{"mes": "2026-11", "disponibilidade_os_dia": 2}], "de_para": [],
             "disponibilidade_os_dia": oss,
             "disponibilidade_dia": [{"mes": "2026-11", "dia": "2026-11-22", "usina": "Segredo", "pot_kwp": POT,
                                      "disp": 100 * (1 - h / 10), "h_perdidas": h, "usina_ids": [128]}]}
    u = operacao_mes.disp_por_ug(dados, "Segredo", 2026, 11, 5)
    d = D(2026, 11, 22)
    assert [round(u[k][d], 2) for k in range(1, 6)] == [24.17, 24.17, 100.0, 100.0, 0.0]
    assert sum(u[k][d] for k in u) / 5 == pytest.approx(100 * (1 - h / 10))


def test_a_conta_de_cada_ug():
    u = operacao_mes.disp_por_ug(_dados(), "Segredo", 2026, 11, 5)
    assert [round(u[k][D(2026, 11, 1)], 2) for k in range(1, 6)] == [50.0] * 5
    assert [round(u[k][D(2026, 11, 2)], 2) for k in range(1, 6)] == [100.0, 100.0, 100.0, 100.0, 0.0]
    # o dia 3: o inversor tira 1,25 h da UG 3 (0,25 x 5) e o trafo 0,5 h de todas
    assert [round(u[k][D(2026, 11, 3)], 2) for k in range(1, 6)] == [95.0, 95.0, 82.5, 95.0, 95.0]
    assert all(u[k][D(2026, 11, 4)] == 100.0 for k in range(1, 6))      # o dia sem parada é 100


def test_a_media_das_ugs_e_o_numero_da_usina():
    dados = _dados()
    u = operacao_mes.disp_por_ug(dados, "Segredo", 2026, 11, 5)
    usina = operacao_mes.disp_por_dia(dados, "Segredo", 2026, 11)
    for d, v in usina.items():
        assert sum(u[k][d] for k in range(1, 6)) / 5 == pytest.approx(v)


def test_sem_a_aba_das_os_no_mes_nao_ha_conta():
    dados = _dados()
    dados["atualizacao"] = []
    assert operacao_mes.disp_por_ug(dados, "Segredo", 2026, 11, 5) is None


def _pvop(dia, parte, v):
    return {"dia": "2026-11-%02d" % dia, "nome": "Segredo %s" % parte, "usina": "Segredo", "disp_geracao": v}


def test_a_resposta_com_a_grid_e_a_thopen(monkeypatch):
    monkeypatch.setenv("THOPEN_LOGIN", "0")
    import dashboard_thopen as d
    monkeypatch.setattr(d, "_ugs_grid", lambda u, a, m, n, dados: operacao_mes.disp_por_ug(dados, u, a, m, n))
    pvop = [_pvop(2, "1.5 (892) ", 0), _pvop(2, "1.1 (643)", 96.99), _pvop(3, "1.3 (890)", 100),
            {"dia": "2026-11-02", "nome": "Pacaembu - Sítio Areia Branca 1.1 (169)", "usina": "Pacaembu",
             "disp_geracao": 50}]
    r = d._ugs("Segredo", 2026, 11, dados=_dados(), pvop=pvop)
    assert [x["ug"] for x in r["ugs"]] == [1, 2, 3, 4, 5]
    ug5 = r["ugs"][4]
    assert ug5["thopen"] == 0 and ug5["dias_thopen"] == 1
    assert ug5["grid"] == pytest.approx((50 + 0 + 95 + 100) / 4)
    assert r["ugs"][1]["thopen"] is None and r["ugs"][1]["dias_thopen"] == 0     # sem relatório: "—"
    assert r["dias"][2][5] == {"grid": 0.0, "thopen": 0.0} and r["dias"][2][1]["thopen"] == 96.99
    assert r["dias"][1][1]["thopen"] is None


def test_so_a_usina_com_ugs_e_de_novembro_em_diante(monkeypatch):
    monkeypatch.setenv("THOPEN_LOGIN", "0")
    import dashboard_thopen as d
    assert d._ugs("Cambé", 2026, 11, dados=_dados(), pvop=[]) is None
    assert d._ugs("Segredo", 2026, 10, dados=_dados(), pvop=[]) is None


def _bd(dia, texto):
    return {"data": D(2026, 11, dia), "com": texto}


def test_pelo_bd_cada_ug_e_a_media_e_a_usina():
    import disp_comentarios as c
    regs = [_bd(2, "SKID 5 desligado de 02/11 as 07:30 a 02/11 as 17:30"),
            _bd(3, "Inversor 1.3 e 1.4 desligados de 03/11 as 07:30 a 03/11 as 12:30"),
            _bd(4, "Usina desligada de 04/11 as 07:30 a 04/11 as 09:30"),
            _bd(5, "Cabine desligada de 05/11 as 07:30 a 05/11 as 17:30"),       # sem o número: 1/5 de todas
            _bd(6, "Inversores 1.1 a 2.8 desligados de 06/11 as 07:30 a 06/11 as 12:30")]  # a faixa: UGs 1 e 2 inteiras
    u = c.por_dia_ug(regs, 2026, 11, D(2026, 11, 6), 5, 40)
    assert [u[k][D(2026, 11, 6)] for k in range(1, 6)] == [50, 50, 100, 100, 100]
    assert c.ugs_citadas("Cabines 1 a 4 desligadas de 14/11 as 09:21 a 14/11 as 11:13", 5) == dict.fromkeys(range(1, 5))
    assert [u[k][D(2026, 11, 2)] for k in range(1, 6)] == [100, 100, 100, 100, 0]
    assert u[1][D(2026, 11, 3)] == pytest.approx(100 * (1 - 2 / 8 * 5 / 10)) and u[2][D(2026, 11, 3)] == 100
    assert all(u[k][D(2026, 11, 4)] == 80 for k in u) and all(u[k][D(2026, 11, 5)] == 80 for k in u)
    usina, _com = c.por_dia(regs, 2026, 11, D(2026, 11, 6), 5, 40)
    for d, v in usina.items():
        if d == D(2026, 11, 6):
            # a conta da USINA pelo BD conta "1.1 a 2.8" como 2 inversores (`inversores_citados`, de antes das UGs); a UG
            # conta os 16. Os comentários da Segredo de 1 a 20/11 não têm faixa: lá a média das UGs bate com a usina
            assert v == pytest.approx(97.5) and sum(u[k][d] for k in u) / 5 == pytest.approx(80.0)
            continue
        assert sum(u[k][d] for k in u) / 5 == pytest.approx(v, abs=0.01)


def test_no_mes_do_corte_a_ug_segue_a_regua_da_usina_dia_a_dia(monkeypatch):
    """A Segredo em novembro/2026: de 1 a 20 os comentários do BD, de 21 em diante as OS do COS, e antes do corte o dia
    em que o COS fica abaixo do BD vem do COS (a mesma escolha da usina)."""
    monkeypatch.setenv("THOPEN_LOGIN", "0")
    import dashboard_thopen as d
    dados = _dados()
    dados["disponibilidade_os_dia"].append(_os(22, "Cabine 2", POT / 5, 1.0))
    dados["disponibilidade_dia"].append({"mes": "2026-11", "dia": "2026-11-22", "usina": "Segredo", "pot_kwp": POT,
                                         "disp": 90.0, "h_perdidas": 1.0, "usina_ids": [128]})
    regs = [_bd(1, "Usina desligada de 01/11 as 07:30 a 01/11 as 08:30"),      # o BD diz 90; o COS, 50: vale o COS
            _bd(2, "SKID 5 desligado de 02/11 as 07:30 a 02/11 as 12:30")]     # o BD diz a metade da UG 5
    monkeypatch.setattr(d, "_modelo_do_mes", lambda u, a, m: (21, None))
    monkeypatch.setattr(d, "_pelo_bd", lambda u, a, m, novo=None: not novo)
    monkeypatch.setattr(d, "_bd_do_mes", lambda u, a, m: (regs, D(2026, 11, 30)))
    monkeypatch.setattr(d, "_estrutura_bd", lambda u: (5, 40))
    monkeypatch.setattr(d, "_da_parte", lambda u: {})
    monkeypatch.setattr(d, "_disp_dias_modelo", lambda u, a, m, novo=None: (
        {D(2026, 11, 1): 50.0, D(2026, 11, 2): 95.0} if novo else {D(2026, 11, 1): 90.0, D(2026, 11, 2): 90.0}))
    g = d._ugs_grid("Segredo", 2026, 11, 5, dados)
    assert [g[k][D(2026, 11, 1)] for k in g] == [50.0] * 5                       # o COS abaixo do BD: o COS
    assert [g[k][D(2026, 11, 2)] for k in g] == [100, 100, 100, 100, 50]         # o BD (não o 0 do COS na UG 5)
    assert g[5][D(2026, 11, 3)] == 100                                             # o BD sem linha (o COS tem a UG 3)
    assert [g[k][D(2026, 11, 22)] for k in g] == [100, 50, 100, 100, 100]        # do corte em diante, o COS
    assert D(2026, 11, 21) not in g[1]          # sem o número da usina no dia, a UG também não tem


def test_a_tela_tem_a_linha_das_ugs():
    src = open(os.path.join(os.path.dirname(operacao_mes.__file__), "templates", "dashboard_thopen.html"),
               encoding="utf-8").read()
    assert 'id="dispUgs"' in src and "UG ${x.ug}" in src
    # tudo junto (Levi, 09/12/2026: "Deixa tudo junto"): a linha abre a tabela da disponibilidade, com uma coluna por UG
    assert "function abrirUgs" not in src and "$('dispUgs').addEventListener('click', abrirDisponibilidade)" in src
    assert "com-ug" in src and 'class="ug-h">UG ${k}' in src
    # e a cabine nos Registros
    assert "rg-ugsel" in src and "Usina inteira" in src


SEGREDO = [{"data": D(2026, 11, d), "ger": 30000.0, "ipoa": 6.0, "disp": None, "com": None} for d in (1, 2)]


@pytest.fixture
def cli_reg(monkeypatch):
    """A aba Registros com a Segredo de novembro (a cabine, 09/12/2026). Nada de rede: os dias, a disponibilidade da
    usina, a linha das UGs e a geração dos SKIDs falsos."""
    monkeypatch.delenv("THOPEN_LOGIN", raising=False)
    monkeypatch.delenv("THOPEN_OPERACAO", raising=False)
    import dashboard_thopen as d
    import fonte_operacao
    monkeypatch.setattr(d, "_daily_records", lambda u: SEGREDO if u == "Segredo" else [])
    monkeypatch.setattr(fonte_operacao, "dados", lambda *a, **k: {"disponibilidade_dia": [1]})
    monkeypatch.setattr(d, "_disp_dias", lambda u, a, m: {D(2026, 11, 1): 96.0, D(2026, 11, 2): 100.0})
    monkeypatch.setattr(d, "_wb", lambda: None)
    monkeypatch.setattr(d, "_state", dict(d._state, daily={"Segredo": ("x", "A1")}, df={}))
    monkeypatch.setattr(d, "_polaris_records", lambda: {})
    monkeypatch.setattr(d, "_sheet_records", lambda: {})
    monkeypatch.setattr(d, "CARTEIRAS", dict(d.CARTEIRAS, Copel=["Segredo"]))
    ugs = {"ugs": [{"ug": k, "grid": 96.0 if k == 5 else 100.0, "thopen": 99.0, "dias_thopen": 1} for k in range(1, 6)],
           "dias": {1: {k: {"grid": 80.0 if k == 5 else 100.0, "thopen": 99.0} for k in range(1, 6)},
                    2: {k: {"grid": 100.0, "thopen": None} for k in range(1, 6)}}}
    monkeypatch.setattr(d, "_ugs", lambda u, a, m, dados=None, pvop=None: ugs if u == "Segredo" else None)
    monkeypatch.setattr(d, "_ger_por_ug", lambda u: {D(2026, 11, 1): {k: 6000.0 for k in range(1, 6)},
                                                    D(2026, 11, 2): {k: 6000.0 + k for k in range(1, 6)}})
    return d.app.test_client()


def test_os_registros_da_usina_com_ugs_trazem_cada_ug(cli_reg):
    r = cli_reg.get("/api/t/registros?carteira=Copel&ano=2026&mes=11").get_json()
    seg = r["usinas"][0]
    assert seg["usina"] == "Segredo" and [g["ug"] for g in seg["ugs"]] == [1, 2, 3, 4, 5]
    ug5 = seg["ugs"][4]
    assert ug5["disp"] == pytest.approx(0.96) and ug5["thopen"] == pytest.approx(0.99) and ug5["ger"] == 12005.0
    assert ug5["dias"][0] == {"data": "2026-11-01", "ger": 6000.0, "ipoa": 6.0, "disp": pytest.approx(0.8),
                              "thopen": pytest.approx(0.99)}
    assert ug5["dias"][1]["thopen"] is None                         # sem o relatório da PV Operation: vazio, não zero
    assert [x["disp"] for x in seg["dias"]] == pytest.approx([0.96, 1.0])     # a usina segue a mesma


def test_o_excel_dos_registros_tem_a_aba_por_ug(cli_reg):
    from openpyxl import load_workbook
    import io as _io
    r = cli_reg.get("/api/t/registros.xlsx?carteira=Copel&ano=2026&mes=11")
    wb = load_workbook(_io.BytesIO(r.data))
    assert wb.sheetnames == ["Registros", "Por UG"]
    linhas = list(wb["Por UG"].iter_rows(values_only=True))
    assert linhas[0][:3] == ("Usina", "UG", "Data") and len(linhas) == 1 + 5 * 2
    assert linhas[9][:2] == ("Segredo", "UG 5") and linhas[9][5] == pytest.approx(0.8)


def test_a_geracao_de_cada_skid_pelo_bd(monkeypatch):
    import dashboard_thopen as d
    hdr = ["Data", "Energia Produzida (kWh)", "SKID 1 (kWh)", "SKID 2 (kWh)", "Inversor 1.1"]
    linhas = [hdr, [dt.datetime(2026, 11, 1), 100.0, 60.0, 40.0, 5.0], ["Total", 1, 2, 3, 4]]
    monkeypatch.setattr(d, "_wb", lambda: {"Segredo": None})
    monkeypatch.setattr(d, "_range_rows", lambda ws, ref: linhas)
    monkeypatch.setattr(d, "_state", dict(d._state, daily={"Segredo": ("Segredo", "A1")}, df={}))
    assert d._ger_por_ug("Segredo") == {D(2026, 11, 1): {1: 60.0, 2: 40.0}}


def test_a_linha_das_ugs_fica_guardada_ate_o_dado_mudar(monkeypatch):
    """09/12/2026: a linha refazia as contas dos dois modelos a cada abertura (~0,45 s a mais na Segredo de novembro).
    Guardada, a 2ª abertura não conta de novo; a operação recarregada, a PV Operation relida ou o BD_Thopen recarregado
    contam de novo."""
    monkeypatch.setenv("THOPEN_LOGIN", "0")
    import dashboard_thopen as d
    contas = []
    monkeypatch.setattr(d, "_ugs_grid", lambda u, a, m, n, dados: contas.append(1) or {k: {D(2026, 11, 1): 90.0}
                                                                                        for k in range(1, n + 1)})
    monkeypatch.setattr(d, "_pvop_disp_sem_esperar", lambda: [])
    op = {"carregado_em": 100.0}
    monkeypatch.setattr(d.fonte_operacao, "estado", lambda: dict(op))
    monkeypatch.setitem(d._pvop, "ts", 5.0)
    monkeypatch.setitem(d._state, "df", {})
    r1 = d._ugs("Segredo", 2026, 11, dados={})
    r2 = d._ugs("Segredo", 2026, 11, dados={})
    assert r1 == r2 and r1["ugs"][0]["grid"] == 90.0 and len(contas) == 1
    op["carregado_em"] = 700.0                        # a operação recarregou
    d._ugs("Segredo", 2026, 11, dados={})
    monkeypatch.setitem(d._pvop, "ts", 9.0)           # a PV Operation foi relida
    d._ugs("Segredo", 2026, 11, dados={})
    d._state["df"] = {}                               # o BD_Thopen recarregou
    d._ugs("Segredo", 2026, 11, dados={})
    assert len(contas) == 4
