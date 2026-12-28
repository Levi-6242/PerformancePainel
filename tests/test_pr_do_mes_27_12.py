# -*- coding: utf-8 -*-
"""O PR do mês por inversor na ficha da usina: certo para a PARTE e na hora (27/12/2026).

Levi, 27/12/2026: "Esse PR está demorando muito para calcular. Ele está calculando em tempo real, é isso? Poderia ter uma
tabela que reiniciasse todo dia, já calculando esse PR, os dados que chegam. [...] Eu tentei no caso de Santo Antônio da
Platina e não carregou PR, é porque não tem ETM. Se não tiver, aí já avisa logo. Não deixa a pessoa esperando."

O que se mediu em produção naquele dia: de 3 a 30 s por usina (212 s depois de um reinício), porque a rota montava o PR de
HOJE da frota inteira só para saber o nome e o kWp de cada inversor e reabria o Excel do BD a cada pedido. E a Platina TEM
estação: a tela pergunta pela PARTE ("Santo Antônio da Platina 2") e a base é da usina FÍSICA ("Santo Antonio do Platina");
pela parte vinham 10 dias, sem PR e sem meta, pela física 26 dias e PR 69,2%. As ~30 usinas separadas em partes estavam assim.

Os BDs daqui são de mentira, mas lidos pelos leitores de verdade: um xlsx em memória no lugar do BD_Performance e um livro
da `fonte_api` no lugar do BD_Thopen. O mês é novembro de 2026, já fechado."""
import collections
import datetime as dt
import gzip
import io
import json
import os
import re
import threading

import openpyxl
import pytest

import app
import dashboard_thopen as D

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_CADASTRO_DE_VERDADE = app._pr_mes_cadastro
ANO, MES = 2026, 11


# ── os BDs de mentira ───────────────────────────────────────────────────────────────────────────────────────────────
def _aba_thopen(usina, cols, dias, mes=MES):
    """Uma aba diária do BD_Thopen como a API a devolve: {dia: (ipoa, [kWh de cada inversor])}."""
    cab = ["Usina", "Data", "IPOA (kWh/m²)", "Energia Produzida (kWh)", "Validação"] + cols
    linhas = [[n, usina, f"{ANO}-{mes:02d}-{d:02d}", ipoa, sum(v or 0 for v in inv), 1] + list(inv)
              for n, (d, (ipoa, inv)) in enumerate(sorted(dias.items()), start=2)]
    return {"aba": usina, "header_row": 1, "headers": cab, "linhas": linhas}


def _livro_performance(abas):
    """Os bytes de um BD_Performance: {aba: (cabeçalho depois de Usina e Data, {data: valores})}."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for nome, (cab, dias) in abas.items():
        ws = wb.create_sheet(nome)
        ws.append(["Usina", "Data"] + cab)
        for d, vals in sorted(dias.items()):
            ws.append([nome, d] + list(vals))
    if not abas:
        wb.create_sheet("Aux")
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def _d(dia, mes=MES):
    return dt.datetime(ANO, mes, dia)


class _Bds:
    """O que o teste tem na mão: as abas dos dois BDs, as versões e quantas vezes o Excel foi aberto."""

    def __init__(self, monkeypatch):
        self.mp, self.aberturas, self.perf_bytes = monkeypatch, [], b""
        self.versoes = {"perf": "2026-12-20T01:00:00-03:00|g2", "thopen": "2026-12-20T02:00:00-03:00"}

    def thopen(self, *abas):
        livro = D.fonte_api._workbook_de(list(abas))
        self.mp.setattr(D.fonte_api, "workbook", lambda forcar=False: livro)
        self.mp.setattr(D, "_state", {"mtime": None, "path": None, "wb": None, "tbl": {}, "daily": {}, "df": {}})

    def performance(self, abas):
        self.perf_bytes = _livro_performance(abas)
        # versão nova a cada livro: as abas e os meses guardados são por versão
        self.versoes["perf"] = f"2026-12-20T01:00:{len(self.aberturas) % 60:02d}-03:00|g{os.urandom(3).hex()}"


@pytest.fixture
def bds(monkeypatch):
    b = _Bds(monkeypatch)
    real = openpyxl.load_workbook

    def abre(*a, **k):
        b.aberturas.append(1)
        return real(*a, **k)
    monkeypatch.setattr(openpyxl, "load_workbook", abre)
    monkeypatch.setattr(app, "_bd_readable", lambda chave="bd_performance", fallback=None: io.BytesIO(b.perf_bytes))
    monkeypatch.setattr(app, "_bd_perf_path", lambda: os.path.join(RAIZ, "nao existe", "BD_Performance.xlsx"))
    monkeypatch.setattr(app, "_bdperf_versao", lambda: b.versoes["perf"], raising=False)
    monkeypatch.setattr(app, "_g_reg_cache", {})
    monkeypatch.setattr(app, "_g_cache", {})
    monkeypatch.setattr(D, "_registro", lambda: {})
    for nome in ("INFO_GERAL", "PR_PREVISTO", "THOPEN_META", "USINA_GRUPO", "USINA_DISPLAY", "EQUIP_NAMES", "POWER_INV",
                 "POWER_UFV", "POWER_INV_DISP"):
        monkeypatch.setattr(app, nome, {})
    monkeypatch.setattr(app, "_plants_cache", {"ts": 0.0, "data": None})
    monkeypatch.setattr(app, "_pg_cache", {"ts": 0.0, "summary": [], "detail": {}})
    monkeypatch.setattr(app, "_se_cache", {"payload": {"rows": []}, "ts": 0.0})
    monkeypatch.setattr(app, "_sunop_cache", {"payload": {"rows": []}, "ts": 0.0})
    b.thopen()
    b.performance({})
    b.aberturas.clear()
    return b


@pytest.fixture
def sem_fonte(monkeypatch):
    """Qualquer PR de hoje da frota quebra o teste: abrir o histórico não pede nada a fonte nenhuma."""
    def nunca(*a, **k):
        raise AssertionError("pediu o PR de hoje da frota só para saber nome e kWp")
    for f in ("_pg_pr_get", "_se_pr_get", "_sunop_pr_get", "_pv_pr_get"):
        monkeypatch.setattr(app, f, nunca, raising=False)


def _cadastro(monkeypatch, grupos, kwp=260.0, info=None):
    """{física: {chave da parte: [inversores]}} → os mapas do cadastro, como o load_equipamentos os monta. `kwp`: o de cada
    inversor, igual para todos ou {chave ou inversor: kWp}."""
    de = (lambda c, n: kwp.get(n, kwp.get(c, 260.0))) if isinstance(kwp, dict) else (lambda c, n: kwp)
    ug, eq, pw = {}, {}, {}
    for fis, partes in grupos.items():
        for chave, invs in partes.items():
            ug[chave] = fis
            eq[chave] = {f"INV{n:02d}": nome for n, nome in enumerate(invs, start=1)}
            pw[chave] = {a: de(chave, v) for k, v in eq[chave].items() for a in (app._nrm(k), app._nrm(v))}
    monkeypatch.setattr(app, "USINA_GRUPO", ug)
    monkeypatch.setattr(app, "EQUIP_NAMES", eq)
    monkeypatch.setattr(app, "POWER_INV", pw)
    monkeypatch.setattr(app, "USINA_DISPLAY", {c: f for f, ps in grupos.items() if len(ps) == 1 for c in ps})
    monkeypatch.setattr(app, "INFO_GERAL", {app._nrm(u): {"usina": u, "cliente": c, "potencia_mwp": p}
                                            for u, (c, p) in (info or {}).items()})


INV4 = ["Inversor 1.1", "Inversor 1.2", "Inversor 2.1", "Inversor 2.2"]


def _hist(usina, pid=701, fonte="pv", mes=MES, **k):
    return app._inv_historico(fonte, pid, usina, ANO, mes, **k)


# ── 1. Nome e kWp do cadastro, sem pedir nada a fonte ───────────────────────────────────────────────────────────────
def test_nome_e_kwp_do_cadastro_sem_o_pr_da_frota(bds, sem_fonte, monkeypatch):
    """Na Athon o PR da frota é pela SunOp, que é PAGA; na Thopen, uma consulta ao banco da frota inteira. O nome e o kWp
    estão no cadastro em memória."""
    _cadastro(monkeypatch, {"Serra Um": {"(306) Serra Um": ["Inversor 1.1", "Inversor 1.10"]},
                            "ATH100": {"ATH100": ["Inversor 1.1"]}, "Lago Um": {"UFV Lago Um": ["Inversor 1.1"]}})
    app.EQUIP_NAMES["(306) Serra Um"] = {"Inversor 1": "Inversor 1.1", "inversor 10": "Inversor 1.10"}
    app.POWER_INV["(306) Serra Um"] = {"inversor1": 250.0, "inversor10": 240.0}
    app._pg_cache["summary"] = [{"plant_id": 27, "usina": "Serra Um"}]
    app._se_cache["payload"]["rows"] = [{"plant_id": 44, "usina": "Lago Um"}]
    assert {x["nome"]: x["pot_kwp"] for x in app._inv_hist_pr_detail("pg", 27)} == {"Inversor 1.1": 250.0, "Inversor 1.10": 240.0}
    assert [x["nome"] for x in app._inv_hist_pr_detail("sunop", "ATH100")] == ["Inversor 1.1"]
    assert app._inv_hist_pr_detail("solaredge", "44")[0]["pot_kwp"] == 260.0
    nome_de = app._inv_nome_de("pg", 27)
    assert nome_de("inversor 10") == "Inversor 1.10" and nome_de("Inversor 9.9") == "Inversor 9.9"
    # o web que acabou de subir ainda não tem a lista de usinas do banco: vale o nome que a tela mandou
    app._pg_cache["summary"] = []
    assert app._inv_nome_de("pg", 27, "Serra Um")("inversor 10") == "Inversor 1.10"
    bds.thopen(_aba_thopen("Serra Um", ["Inversor 1", "inversor 10"], {1: (5.0, [1000.0, 960.0])}))
    d = _hist("Serra Um", 27, "pg")
    assert d["inversores"]["Inversor 1.10"]["pot_kwp"] == 240.0 and d["inversores"]["Inversor 1.10"]["pr"] == 0.8
    assert d["rateio"] == "potencia"


# ── 2. A parte de uma usina física ──────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def platina(bds, sem_fonte, monkeypatch):
    """A usina física com duas partes, como a Platina: os dias 1 a 3 no BD_Thopen, 4 e 5 só no BD_Performance."""
    _cadastro(monkeypatch, {"Fazenda Sol": {"Fazenda Sol 1 (11)": INV4[:2], "Fazenda Sol 2 (12)": INV4[2:]}},
              info={"Fazenda Sol": ("Thopen", 1.0)})
    monkeypatch.setattr(app, "THOPEN_META", {"fazendasol": {MES: {"meta_mwh": 120.0, "ipoa_meta": 150.0, "pr_meta": 0.8}}})
    bds.thopen(_aba_thopen("Fazenda Sol", INV4, {1: (5.0, [1000.0, 900.0, 800.0, 700.0]), 2: (4.0, [810.0, 790.0, 760.0, 740.0]),
                                                 3: (None, [100.0, 110.0, 120.0, 130.0])}))
    bds.performance({"Fazenda Sol": (["IPOA_DEF (kWh/m²)", "Validação"] + INV4,
                                     {_d(3): [9.9, 1, 1, 1, 1, 1], _d(4): [5.5, 1, 1111.1, 1100.0, 1088.0, 1077.7],
                                      _d(5): [None, None, 555.5, None, 444.4, 433.3], _d(6): [None] * 6})})
    bds.aberturas.clear()
    return bds


def test_a_parte_leva_os_numeros_da_fisica_so_dos_inversores_dela(platina):
    fis, p1, p2 = _hist("Fazenda Sol"), _hist("Fazenda Sol 1"), _hist("Fazenda Sol 2", 702)
    assert fis["n_dias"] == 5 and fis["origens"] == ["bd_performance", "bd_thopen"] and fis["da_usina"]["pr"] is not None
    for p, nomes in ((p1, INV4[:2]), (p2, INV4[2:])):
        assert list(p["inversores"]) == nomes
        assert p["inversores"] == {n: fis["inversores"][n] for n in nomes}               # kWh, kWp, PR e metas, número a número
        assert [x["data"] for x in p["dias"]] == [x["data"] for x in fis["dias"]]
        for x, f in zip(p["dias"], fis["dias"]):
            assert (x["ipoa"], x["origem"]) == (f["ipoa"], f["origem"])
            assert x["inv"] == {n: v for n, v in f["inv"].items() if n in nomes}
        assert p["parte"] is True and p["usina_base"] == "Fazenda Sol" and p["tem_base"] is True
        assert p["pr_meta"] == 0.8 and p["ipoa_meta_dia"] == 5.0 and p["da_usina"]["pr"] is not None
    # as metas e a potência da parte são a fração dela na física, e a soma das partes fecha com ela
    assert (p1["pot_kwp"], p1["meta_dia_kwh"]) == (500.0, 2000.0) and (fis["pot_kwp"], fis["meta_dia_kwh"]) == (1000.0, 4000.0)
    for campo in ("ger", "meta"):
        assert round(p1["da_usina"][campo] + p2["da_usina"][campo], 1) == fis["da_usina"][campo]
    assert p1["dias"][0]["inv"]["Inversor 1.1"] == {"ger": 1000.0, "pr": 0.8, "meta": 1000.0, "meta_ipoa": 1000.0}


def _sol(monkeypatch, bds, dias, kwp=250.0, cols=INV4, cad=None):
    _cadastro(monkeypatch, {"Fazenda Sol": cad or {"Fazenda Sol 1 (11)": INV4[:2], "Fazenda Sol 2 (12)": INV4[2:]}}, kwp=kwp, info={"Fazenda Sol": ("Thopen", 1.0)})
    monkeypatch.setattr(app, "THOPEN_META", {"fazendasol": {MES: {"meta_mwh": 120.0, "ipoa_meta": 150.0, "pr_meta": 0.8}}})
    bds.thopen(_aba_thopen("Fazenda Sol", cols, dias))


def test_a_potencia_de_cada_inversor_e_a_do_cadastro_e_a_soma_e_a_da_usina(bds, sem_fonte, monkeypatch):
    """A Guatambu 1, 27/12/2026: o inversor 1.3 tem metade da potência dos outros dois e gerou metade. Com a usina dividida em
    partes iguais ele saía 49% abaixo dos irmãos, em vermelho; a Embu Guaçu 3 dava PR 80% e tem 96%."""
    _sol(monkeypatch, bds, {1: (5.0, [600.0, 1200.0, 800.0, 1400.0])}, {"Inversor 1.1": 156.0, "Inversor 1.2": 312.0, "Inversor 2.1": 208.0, "Inversor 2.2": 364.0})
    p1, p2, fis = _hist("Fazenda Sol 1"), _hist("Fazenda Sol 2", 702), _hist("Fazenda Sol")
    assert {n: (x["pot_kwp"], x["pr"], x["pct_meta"]) for d in (p1, p2) for n, x in d["inversores"].items()} == {
        "Inversor 1.1": (150.0, 0.8, 100.0), "Inversor 1.2": (300.0, 0.8, 100.0), "Inversor 2.1": (200.0, 0.8, 100.0), "Inversor 2.2": (350.0, 0.8, 100.0)}
    assert (p1["pot_kwp"], p1["meta_dia_kwh"], p1["da_usina"]["pr"], p1["rateio"]) == (450.0, 1800.0, 0.8, "potencia")
    assert (p2["pot_kwp"], p2["meta_dia_kwh"], p2["da_usina"]["pr"]) == (550.0, 2200.0, 0.8)
    assert fis["inversores"] == {**p1["inversores"], **p2["inversores"]} and (fis["pot_kwp"], fis["meta_dia_kwh"], fis["da_usina"]["pr"]) == (1000.0, 4000.0, 0.8)


def test_a_irma_sem_leitura_nao_da_a_parte_dela_para_as_outras(bds, sem_fonte, monkeypatch):
    """Segredo 1.1 e 1.2, desde 21/12/2026: as abas não trazem mais os inversores das outras três. A fatia era só entre os que
    vieram, e em janeiro cada uma sairia com 3.348 kWp em vez de 1.332 e PR 28% em vez de 73%."""
    _sol(monkeypatch, bds, {d: (5.0, [1000.0, 1000.0, None, None]) for d in (1, 2)})
    for usina, invs in (("Fazenda Sol 1", 2), ("Fazenda Sol", 4)):
        d = _hist(usina)
        assert (d["pot_kwp"], d["meta_dia_kwh"], d["da_usina"]["pr"], d["da_usina"]["pct_meta"]) == (250.0 * invs, 1000.0 * invs, 0.8, 100.0), usina
        assert d["inversores"]["Inversor 1.1"]["pot_kwp"] == 250.0 and len(d["pot_inversores"]) == invs
    # e o inversor mudo da própria parte não encolhe a potência dela
    _sol(monkeypatch, bds, {1: (5.0, [1000.0, None, 1000.0, 1000.0])})
    d = _hist("Fazenda Sol 1")
    assert list(d["inversores"]) == ["Inversor 1.1"] and d["pot_kwp"] == 500.0 and d["pot_inversores"] == {n: 250.0 for n in INV4[:2]}


def test_o_inversor_que_o_cadastro_chama_por_outro_nome_fica_com_o_que_sobra(bds, sem_fonte, monkeypatch):
    """Areia Branca: a aba tem 1.1 a 1.6 e o cadastro, 1.1, 1.2 (266 kWp) e 2.1 a 2.4 (333 kWp). A 1.1 dava PR 68,6% e tem 80,2%."""
    kw = {"Fazenda Sol 1 (11)": 200.0, "Fazenda Sol 2 (12)": 300.0}
    _sol(monkeypatch, bds, {1: (5.0, [800.0, 800.0, 1200.0, 1200.0])}, kw, cols=["Inversor 1.1", "Inversor 1.2", "Inversor 1.3", "Inversor 1.4"])
    fis, p1, p2 = _hist("Fazenda Sol"), _hist("Fazenda Sol 1"), _hist("Fazenda Sol 2", 702)
    assert {n: x["pr"] for n, x in fis["inversores"].items()} == {f"Inversor 1.{k}": 0.8 for k in (1, 2, 3, 4)}
    assert (p1["pot_kwp"], p1["da_usina"]["pr"]) == (400.0, 0.8)
    # a 2 segue sem geração no mês, e a potência dela é a do cadastro: é com ela que sai o PR de hoje
    assert p2["dias"] == [] and "Inversor 2.1" in p2["motivo"] and p2["pot_inversores"] == {n: 300.0 for n in INV4[2:]}
    # quando não são tantos quantos faltam, não se sabe quem é quem: partes iguais, entre todos os do cadastro
    _sol(monkeypatch, bds, {1: (5.0, [800.0, 800.0, 1200.0])}, kw, cols=["Inversor 1.1", "Inversor 1.2", "Inversor 1.3"])
    d = _hist("Fazenda Sol 1")
    assert d["rateio"] == "igual" and {x["pot_kwp"] for x in d["inversores"].values()} == {250.0} and d["pot_kwp"] == 500.0


def test_quem_pede_pelo_nome_fisico_recebe_a_usina_inteira(platina):
    """O id da física é o de uma das partes (a pior do momento): quem manda é o nome."""
    d = _hist("Fazenda Sol", 702)
    assert list(d["inversores"]) == INV4 and d["parte"] is False and d["usina_base"] is None and d["pot_kwp"] == 1000.0


def test_o_cadastro_vence_o_bloco_do_nome(bds, sem_fonte, monkeypatch):
    """Ceilandia 1.2: o bloco pelo nome dava os "2.x", e a parte tem também os "3.x". O cadastro da planta sabe."""
    _cadastro(monkeypatch, {"Serra Azul 1": {"Serra Azul 1.1 (21)": ["Inversor 1.1"], "Serra Azul 1.2 (22)": ["Inversor 2.1", "Inversor 3.1"]}},
              info={"Serra Azul 1": ("Thopen", 0.6)})
    bds.thopen(_aba_thopen("Serra Azul 1", ["Inversor 1.1", "Inversor 2.1", "Inversor 3.1"], {1: (5.0, [700.0, 600.0, 500.0])}))
    assert list(_hist("Serra Azul 1.2")["inversores"]) == ["Inversor 2.1", "Inversor 3.1"]
    # a mesma regra para quem lê a energia do mês pela parte: as duas rotas não podem discordar
    (_o, dias), _reserva = app._inv_dias_por_base("pv", "Serra Azul 1.2", ANO, MES)
    assert list(dias["2026-11-01"]["inv"]) == ["Inversor 2.1", "Inversor 3.1"]


def test_sem_o_cadastro_da_parte_vale_o_bloco_e_nunca_a_usina_inteira(bds, sem_fonte, monkeypatch):
    _cadastro(monkeypatch, {"Barra": {"Barra 1 (31)": ["Inversor 1.1"], "Barra 2 (32)": [], "Barra 7 (37)": []}},
              info={"Barra": ("Thopen", 0.5)})
    bds.thopen(_aba_thopen("Barra", ["Inversor 1.1", "Inversor 2.1"], {1: (5.0, [700.0, 600.0])}))
    assert list(_hist("Barra 2")["inversores"]) == ["Inversor 2.1"]
    d = _hist("Barra 7")                                    # nenhuma coluna é dela: vazio, com o motivo, e não a usina inteira
    assert d["dias"] == [] and d["inversores"] == {} and "Barra 7" in d["motivo"] and "Barra" in d["motivo"]
    assert d["parte"] is True and d["usina_base"] == "Barra"


def test_os_inversores_da_aba_que_nao_sao_os_da_parte(bds, sem_fonte, cliente, monkeypatch):
    """Pacaembu 1.2, 27/12/2026: o cadastro da parte diz 2.1 a 2.4 e a aba da física traz 1.1 a 1.6. Não se adivinha quem é
    quem: a resposta diz o que a aba tem e o que o cadastro espera."""
    _cadastro(monkeypatch, {"Barra": {"Barra 1 (31)": ["Inversor 1.1"], "Barra 2 (32)": ["Inversor 2.1", "Inversor 2.2"]}},
              info={"Barra": ("Thopen", 0.5)})
    bds.thopen(_aba_thopen("Barra", ["Inversor 1.1", "Inversor 1.2", "Inversor 1.3"], {1: (5.0, [700.0, 600.0, 500.0])}))
    d = _hist("Barra 2")
    assert d["dias"] == [] and "Inversor 2.1" in d["motivo"] and "Inversor 1.3" in d["motivo"] and "—" not in d["motivo"]
    # nem a energia do mês (e a Análise, que lê pela mesma função) pode dar os inversores das outras como dela
    assert [len(dias) for _o, dias in app._inv_dias_por_base("pv", "Barra 2", ANO, MES)] == [0, 0]
    e = cliente.get("/api/pv/inversores/energia-mes/32", query_string={"usina": "Barra 2", "mes": f"{ANO}-{MES}"}).get_json()
    assert e["inversores"] == {} and e["dias"] == 0 and "Barra 2" in e["motivo"]


def test_a_parte_com_aba_propria_usa_a_dela(bds, sem_fonte, monkeypatch):
    """Ouro Branco 1 a 5: a aba de cada parte ("Ouro Branco II") numera os inversores de 1.1 em diante e o cadastro, de 2.1:
    é a mesma ordem. A base (potência e metas) é a da aba da parte, não a da física."""
    _cadastro(monkeypatch, {"Monte Verde": {"Monte Verde 1 (41)": ["Inversor 1.1"], "Monte Verde 2 (42)": ["Inversor 2.1", "Inversor 2.2"]}},
              kwp=100.0, info={"Monte Verde": ("Thopen", 9.9)})
    monkeypatch.setattr(D, "_registro", lambda: {"Monte Verde II": {"pot_mwp": 0.2}})
    monkeypatch.setattr(app, "THOPEN_META", {"monteverdeii": {MES: {"meta_mwh": 30.0, "ipoa_meta": 150.0, "pr_meta": 0.75}}})
    bds.thopen(_aba_thopen("Monte Verde I", ["Inversor 1.1"], {1: (5.0, [400.0])}),
               _aba_thopen("Monte Verde II", ["Inversor 1.1", "Inversor 1.2"], {1: (5.0, [400.0, 375.0])}))
    d = _hist("Monte Verde 2")
    assert {n: x["pr"] for n, x in d["inversores"].items()} == {"Inversor 2.1": 0.8, "Inversor 2.2": 0.75}
    assert (d["pot_kwp"], d["pr_meta"], d["meta_dia_kwh"], d["ipoa_meta_dia"]) == (200.0, 0.75, 1000.0, 5.0)
    assert d["parte"] is True and d["usina_base"] is None and d["rateio"] == "potencia"


def test_a_usina_que_divide_a_aba_com_a_irma_leva_a_fatia_das_metas(bds, sem_fonte, monkeypatch):
    """Nova Londrina 1 e 2 e Primavera 1 e 2: no cadastro são duas usinas, no BD_Thopen a aba e as metas são de uma só. O PR
    já saía; a meta, não. A fatia é o kWp dela no da usina inteira: com a meta toda, cada uma pareceria ir a metade."""
    _cadastro(monkeypatch, {"Nova Serra 1": {"Nova Serra 1 (51)": ["Inversor 1.1", "Inversor 1.2"]}, "Nova Serra 2": {"Nova Serra 2 (52)": ["Inversor 2.1"]}},
              kwp=100.0, info={"Nova Serra 1": ("Thopen", 0.2), "Nova Serra 2": ("Thopen", 0.3)})
    app.POWER_INV["Nova Serra 2 (52)"] = {"inversor2.1": 300.0}
    monkeypatch.setattr(D, "_registro", lambda: {"Nova Serra": {"pot_mwp": 0.5}})
    monkeypatch.setattr(app, "THOPEN_META", {"novaserra": {MES: {"meta_mwh": 60.0, "ipoa_meta": 150.0, "pr_meta": 0.8}}})
    bds.thopen(_aba_thopen("Nova Serra", ["Inversor 1.1", "Inversor 1.2", "Inversor 2.1"], {1: (5.0, [400.0, 390.0, 1100.0])}))
    a, b = _hist("Nova Serra 1"), _hist("Nova Serra 2", 702)
    assert list(a["inversores"]) == ["Inversor 1.1", "Inversor 1.2"] and a["inversores"]["Inversor 1.1"]["pr"] == 0.8
    assert (a["pot_kwp"], a["meta_dia_kwh"], b["pot_kwp"], b["meta_dia_kwh"]) == (200.0, 800.0, 300.0, 1200.0)
    assert a["dias"][0]["inv"]["Inversor 1.1"]["meta"] == 400.0 and a["ipoa_meta_dia"] == 5.0 and a["pr_meta"] == 0.8
    assert a["parte"] is True and a["usina_base"] == "Nova Serra" and a["tem_base"] is True
    # com a irmã sem leitura no mês, a aba só traz os dela: a meta continua sendo a fatia
    bds.thopen(_aba_thopen("Nova Serra", ["Inversor 1.1", "Inversor 1.2", "Inversor 2.1"], {1: (5.0, [400.0, 400.0, None])}))
    a = _hist("Nova Serra 1")
    assert (a["meta_dia_kwh"], a["da_usina"]["pct_meta"], a["parte"], a["usina_base"]) == (800.0, 100.0, True, "Nova Serra")


def test_a_parte_pelo_id_quando_o_nome_nao_a_distingue(platina):
    """A Sala põe " · <id>" na parte sem nome próprio (sala_controle.plantas_da_usina): aí quem diz qual é a planta é a lista
    de usinas que o processo já tem em memória, sem pedir nada."""
    app._plants_cache["data"] = [{"id": 702, "nome": "Fazenda Sol 2 (12)"}]
    assert list(_hist("Fazenda Sol · 702", 702)["inversores"]) == INV4[2:]
    app._plants_cache["data"] = None
    d = _hist("Fazenda Sol · 702", 702)                     # não dá para saber: vazio, com o motivo
    assert d["dias"] == [] and "cadastro" in d["motivo"]


# ── 3. A base e as abas, achadas mesmo com outra grafia, e o Excel que não se abre à toa ────────────────────────────
def test_a_aba_com_outra_grafia_e_achada(bds, sem_fonte, monkeypatch):
    """Demerval Lobao (cadastro) × "Demerval Lobão" (a aba); Areia Branca, que virou Pacaembu no BD_Thopen em 09/12/2026; e
    Corrego do Sapucaia × "Córrego do Sapucaia", que tinha os dias e perdia as metas."""
    _cadastro(monkeypatch, {"Demerval Lobao": {"DML": ["Inversor 1.1"]}},
              info={"Demerval Lobao": ("GreenX", 0.25), "Areia Branca": ("Thopen", 0.25), "Corrego do Vale": ("Thopen", 0.25)})
    monkeypatch.setattr(app, "THOPEN_META", {"pacaembu": {MES: {"meta_mwh": 30.0}}, "córregodovale": {MES: {"meta_mwh": 60.0}}})
    bds.performance({"Demerval Lobão": (["IPOA_DEF", "Validação", "Inversor 1.1"], {_d(1): [5.0, 1, 1000.0]})})
    bds.thopen(_aba_thopen("Pacaembu", ["Inversor 1.1"], {1: (5.0, [1000.0])}),
               _aba_thopen("Córrego do Vale", ["Inversor 1.1"], {1: (5.0, [900.0])}))
    assert _hist("Demerval Lobao", 1, "greenyellow")["inversores"]["Inversor 1.1"]["ger"] == 1000.0
    ab = _hist("Areia Branca")
    assert ab["inversores"]["Inversor 1.1"]["pr"] == 0.8 and ab["meta_dia_kwh"] == 1000.0 and ab["tem_base"] is True
    cv = _hist("Corrego do Vale")
    assert cv["inversores"]["Inversor 1.1"]["ger"] == 900.0 and cv["meta_dia_kwh"] == 2000.0 and cv["pot_kwp"] == 250.0


def test_usina_thopen_sem_linha_na_info_geral_usa_a_base_da_thopen(bds, sem_fonte, monkeypatch):
    """Diamantino e Paranaíba, 27/12/2026: sem a linha na Info Geral o cliente vinha vazio e a base era a do BD_Performance,
    onde a usina não está; as metas no BD_Thopen existiam e não eram lidas."""
    _cadastro(monkeypatch, {"Vale Um": {"Vale Um (61)": ["Inversor 1.1"]}})
    monkeypatch.setattr(app, "_carteira_de", lambda u: "Thopen" if u == "Vale Um" else None)
    monkeypatch.setattr(app, "THOPEN_META", {"valeum": {MES: {"meta_mwh": 30.0, "pr_meta": 0.8}}})
    bds.thopen(_aba_thopen("Vale Um", ["Inversor 1.1"], {1: (5.0, [1000.0])}))
    d = _hist("Vale Um")
    assert d["meta_dia_kwh"] == 1000.0 and d["tem_base"] is True and d["inversores"]["Inversor 1.1"]["pr"] == round(1000 / (5 * 260), 3)


def test_o_excel_so_abre_para_a_usina_que_tem_aba(bds, sem_fonte, monkeypatch):
    """~89 usinas da Thopen não têm aba no BD_Performance, e cada pedido abria o arquivo inteiro para descobrir isso."""
    _cadastro(monkeypatch, {f"Usina {x}": {f"Usina {x} (7{n})": ["Inversor 1.1"]} for n, x in enumerate("ABC")},
              info={f"Usina {x}": ("Thopen", 0.25) for x in "ABC"})
    bds.thopen(*[_aba_thopen(f"Usina {x}", ["Inversor 1.1"], {1: (5.0, [1000.0])}) for x in "ABC"])
    bds.performance({"Outra": (["IPOA_DEF", "Inversor 1.1"], {_d(1): [5.0, 1.0]})})
    bds.aberturas.clear()
    for x in "ABCABC":
        assert _hist(f"Usina {x}")["n_dias"] == 1
    assert len(bds.aberturas) == 1, "uma abertura para saber os nomes das abas, por versão do BD"


def test_o_livro_que_troca_no_meio_da_leitura_nao_leva_a_versao_nova(bds, sem_fonte, monkeypatch):
    """Entre abrir o livro e perguntar a versão dele, outra thread pode ter carregado o BD novo. Levar a versão nova com o livro
    velho faria a tabela valer até a próxima mudança do BD; levar a velha só a refaz mais uma vez."""
    bds.performance({"Usina A": (["IPOA_DEF", "Inversor 1.1"], {_d(1): [5.0, 1000.0]})})
    velha = bds.versoes["perf"]
    le = app._bd_readable

    def troca_no_meio(*a, **k):
        rd = le(*a, **k)
        bds.versoes["perf"] = "2026-12-21T01:00:00-03:00|g2"
        return rd
    monkeypatch.setattr(app, "_bd_readable", troca_no_meio)
    try:
        assert app._bdperf_le_livro([(ANO, MES)], lambda: ["Usina A"])["versao"] == velha
    finally:
        app._BDPERF_TL.livro = None


ABAS_CLIENTE_X = {
    "Com DEF": (["IPOA_DEF (kWh/m²)", "IPOA_ETM1", "Validação", "Inversor 1.1", "Inversor 1.2"],
                {_d(1): [5.0, 4.8, 1, 700.0, 710.0], _d(2): [0.3, 5.2, 1, 720.0, None], _d(3): [None, 5.1, None, 690.0, 680.0],
                 _d(4): [None] * 5, _d(28, 10): [6.0, 6.0, 1, 1.0, 1.0]}),
    "So ETM": (["IPOA_ETM1", "IPOA_ETM2", "Validação", "Inversor 1.1"], {_d(1): [4.0, 4.4, 1, 500.0], _d(2): [None, 5.5, 1, 510.0]}),
    "So IPOA": (["IPOA (kWh/m²)", "Validação", "Inversor 1.1"], {_d(1): [4.25, 1, 500.0]}),
    "Sem inversor": (["IPOA_DEF", "Validação"], {_d(1): [4.0, 1]})}


def test_a_base_do_mes_e_a_mesma_da_cascata_sem_ler_o_cliente_inteiro(bds, sem_fonte, monkeypatch):
    """O /api/g/diario lê com o pandas TODAS as abas do cliente (na RenoGrid, a maior parte dos 27 s) para responder por uma.
    O histórico passa a ler só a aba da usina, e os números têm de ser os mesmos: a régua é a da cascata."""
    _cadastro(monkeypatch, {u: {u: ["Inversor 1.1"]} for u in ABAS_CLIENTE_X}, info={u: ("Cliente X", 1.0 + n) for n, u in enumerate(ABAS_CLIENTE_X)})
    monkeypatch.setattr(app, "PR_PREVISTO", {app._nrm(u): {(ANO, MES): {"pr_previsto": 0.8, "p50_mwh": 90.0, "ipoa_previsto": 150.0}}
                                             for u in list(ABAS_CLIENTE_X)[:2]})
    bds.performance(ABAS_CLIENTE_X)
    for u in ABAS_CLIENTE_X:
        with app.app.test_request_context("/api/g/diario", query_string={"cliente": "Cliente X", "usina": u, "ano": ANO, "mes": MES}):
            cascata = app.api_g_diario().get_json()
        with monkeypatch.context() as m:
            m.setattr(app, "_g_get", lambda cli: pytest.fail("leu o cliente inteiro para responder por uma usina"))
            leve = app._inv_base_do_mes("solaredge", u, ANO, MES)
        for campo in ("pot", "meta", "meta_ger", "meta_poa"):
            assert leve[campo] == cascata[campo], (u, campo)
        assert [(p["dia"], p["poa"]) for p in leve["pontos"]] == [(p["dia"], p["poa"]) for p in cascata["pontos"]], u
    assert len(leve["pontos"]) == 0 and app._bdperf_inv_dias("So ETM", ANO, MES)["2026-11-01"] == {"ipoa": 4.4, "inv": {"Inversor 1.1": 500.0}}


# ── 5. Dizer logo quando não há PR ──────────────────────────────────────────────────────────────────────────────────
def test_os_campos_novos_dizem_o_que_falta(platina, monkeypatch):
    d = _hist("Fazenda Sol", agora=app.datetime(2026, 12, 20, 9, 7))
    assert (d["sem_ipoa"], d["fechado_ate"], d["montado_em"]) == (False, "2026-11-05", "20/12 09:07")
    assert set(d["tempos"]) >= {"base", "abas", "total"} and all(isinstance(v, (int, float)) for v in d["tempos"].values())
    # sem um dia com IPOA acima de 0,5 no mês: a geração vem, o PR não, e a resposta diz logo por quê
    platina.thopen(_aba_thopen("Fazenda Sol", INV4, {1: (0.4, [1000.0, 900.0, 800.0, 700.0]), 2: (None, [810.0, 790.0, 760.0, 740.0])}))
    platina.performance({})
    s = _hist("Fazenda Sol 1")
    assert s["sem_ipoa"] is True and s["n_dias"] == 2 and s["da_usina"]["pr"] is None and s["fechado_ate"] == "2026-11-02"
    json.dumps(s, allow_nan=False)


def test_a_parte_parada_o_mes_todo_com_sol_tem_pr_zero(platina):
    """A Segredo 1.3, a 1.4 e a 1.5 ficaram em 0 kWh nos 20 dias de dezembro com IPOA medido (27/12/2026). Cada inversor saía com
    PR 0 e a usina sem PR nenhum, com `sem_ipoa` falso e sem motivo: a tela não tinha como dizer por que ele faltava. É zero
    medido, e é ele que puxa o PR da física. Sem IPOA, segue sem PR."""
    platina.performance({})
    platina.thopen(_aba_thopen("Fazenda Sol", INV4, {1: (5.0, [1000.0, 900.0, 0, 0]), 2: (4.0, [810.0, 790.0, 0, 0])}))
    d = _hist("Fazenda Sol 2", 702)
    assert [i["pr"] for i in d["inversores"].values()] == [0, 0] and d["da_usina"]["pr"] == 0
    assert d["sem_ipoa"] is False and d["motivo"] is None and d["fechado_ate"] == "2026-11-02"
    um, fis = _hist("Fazenda Sol 1")["da_usina"]["pr"], _hist("Fazenda Sol")["da_usina"]["pr"]
    assert fis == pytest.approx((um + 0) / 2, abs=0.001)                               # as partes fecham com a física
    platina.thopen(_aba_thopen("Fazenda Sol", INV4, {1: (None, [1000.0, 900.0, 0, 0])}))
    s = _hist("Fazenda Sol 2", 702)
    assert s["da_usina"]["pr"] is None and s["sem_ipoa"] is True


def test_o_motivo_do_vazio_e_o_de_verdade(platina, monkeypatch):
    """As 5 da Sal Energia, 27/12/2026: a aba existe, com o mês criado e os inversores vazios, e a tela dizia "não tem aba com
    colunas de inversor"."""
    platina.thopen(_aba_thopen("Fazenda Sol", INV4, {}))
    platina.performance({"Fazenda Sol": (["IPOA_DEF"] + INV4, {_d(1): [None] * 5}), "Outra": (["IPOA_DEF"], {_d(1): [5.0]})})
    v = _hist("Fazenda Sol", agora=app.datetime(2026, 12, 20, 9, 0))
    assert v["dias"] == [] and v["fechado_ate"] is None
    assert v["motivo"] == "a aba 'Fazenda Sol' do BD_Thopen não tem geração por inversor em 11/2026"
    # no mês corrente ela ainda pode vir
    assert "BD_Thopen ainda não tem geração" in _hist("Fazenda Sol", mes=12, agora=app.datetime(2026, 12, 20, 9, 0))["motivo"]
    # no dia 1 nenhum dia do mês fechou: não é falta de estação nem de aba
    um = app._inv_historico("pv", 701, "Fazenda Sol", 2026, 12, agora=app.datetime(2026, 12, 1, 8, 0))
    assert um["dias"] == [] and um["sem_ipoa"] is False and "começou hoje" in um["motivo"]
    # o BD não respondeu: é isso que se diz, e não que a usina não tem aba
    def cai(*a, **k):
        raise OSError("sem rede")
    monkeypatch.setattr(app, "_bd_readable", cai)
    monkeypatch.setattr(D.fonte_api, "workbook", lambda forcar=False: None)
    monkeypatch.setattr(app, "_bdperf_versao", lambda: "outra")
    f = _hist("Fazenda Sol")
    assert f["dias"] == [] and "não deu para ler" in f["motivo"]


def test_sem_dia_fechado_a_potencia_de_cada_inversor_vem_assim_mesmo(platina):
    """No dia 1 de cada mês nenhum dia fechou, e a resposta vinha sem inversor nenhum: a ficha ficava sem a potência instalada, e
    com ela sem o PR de hoje, em toda usina, dizendo que ela não estava no cadastro. Valem os nomes do mês anterior; sem ele,
    os do cadastro."""
    um = app.datetime(2026, 12, 1, 8, 0)
    nov = _hist("Fazenda Sol")                    # 260 kWp cada um no cadastro, e a usina tem 1.000: a soma é a da usina
    assert nov["pot_inversores"] == {n: x["pot_kwp"] for n, x in nov["inversores"].items()} == {n: 250.0 for n in INV4}
    for nome, pid, invs in (("Fazenda Sol", 701, INV4), ("Fazenda Sol 2", 702, INV4[2:])):
        d = app._inv_historico("pv", pid, nome, 2026, 12, agora=um)
        assert d["pot_inversores"] == {n: 250.0 for n in invs} and d["pot_kwp"] == 250.0 * len(invs)
        assert d["dias"] == [] and d["inversores"] == {} and "começou hoje" in d["motivo"] and d["sem_ipoa"] is False
    platina.thopen()
    platina.performance({})
    assert app._inv_historico("pv", 702, "Fazenda Sol 2", 2026, 12, agora=um)["pot_inversores"] == {n: 250.0 for n in INV4[2:]}
    assert app._inv_historico("pv", 701, "Fazenda Sol", 2026, 12, agora=um)["pot_inversores"] == {n: 250.0 for n in INV4}


def test_no_dia_1_a_usina_sem_potencia_no_cadastro_usa_os_inversores_do_mes_anterior(bds, sem_fonte, monkeypatch):
    """Sem o kWp de cada inversor no cadastro, a potência é a da usina dividida entre os que a aba traz: no dia 1 só o mês
    anterior sabe quais são. E o inversor que ainda não teve dia fechado no mês vem pelo cadastro."""
    um = app.datetime(2026, 12, 1, 8, 0)
    _cadastro(monkeypatch, {}, info={"Serra Dois": ("Thopen", 0.5)})
    bds.thopen(_aba_thopen("Serra Dois", INV4[:2], {1: (5.0, [1000.0, 900.0])}))
    assert app._inv_historico("pv", 9, "Serra Dois", 2026, 12, agora=um)["pot_inversores"] == {n: 250.0 for n in INV4[:2]}
    _cadastro(monkeypatch, {"Serra Um": {"Serra Um (9)": INV4[:2]}}, info={"Serra Um": ("Thopen", 0.52)})
    bds.thopen(_aba_thopen("Serra Um", INV4[:2], {1: (5.0, [1000.0, None])}))
    assert _hist("Serra Um", 9)["pot_inversores"] == {n: 260.0 for n in INV4[:2]}


# ── 3. A rota: memória, disco, conta ────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def cliente(monkeypatch):
    monkeypatch.setattr(app, "DASH_PASSWORD", "")
    return app.app.test_client()


class _Conta:
    """A conta dublada: conta as chamadas e devolve o que a "versão" do momento daria."""

    def __init__(self):
        self.chamadas, self.pr, self.falha, self.vazia = [], 0.8, False, False
        self.versoes = {"perf": "2026-12-20T01:00:00-03:00|g2", "thopen": "2026-12-20T02:00:00-03:00"}
        self.cadastro = {"em": 100.0, "ass": "a"}
        self.agora = app.datetime(2026, 12, 20, 9, 0)
        self.fios = []

    def __call__(self, fonte, pid, usina, ano, mes):
        self.chamadas.append((fonte, str(pid), usina, f"{ano}-{mes:02d}"))
        if self.falha:
            app._inv_leitura_falhou("BD_Thopen", OSError("sem rede"))
        ate = min(self.agora.date() - dt.timedelta(days=1), dt.date(ano, mes, 28)).isoformat()
        dias = [] if self.vazia or self.falha else [{"data": ate, "ipoa": 5.0, "origem": "bd_thopen", "inv": {}}]
        return {"fonte": fonte, "plant_id": pid, "usina": usina, "mes": f"{ano}-{mes:02d}", "dias": dias, "inversores": {},
                "n_dias": len(dias), "da_usina": {"pr": self.pr}, "fechado_ate": ate if dias else None,
                "motivo": None if dias else "vazia", "montado_em": self.agora.strftime("%d/%m %H:%M"), "tempos": {"total": 1.5}}


@pytest.fixture
def conta(cliente, monkeypatch):
    c = _Conta()
    c.cli = cliente
    monkeypatch.setattr(app, "_inv_historico", c)
    monkeypatch.setattr(app, "_inv_hist_cache", {})
    monkeypatch.setattr(app, "_pr_mes_lidas", lambda: (c.versoes["perf"], c.versoes["thopen"]))
    monkeypatch.setattr(app, "_pr_mes_carrega_bds", lambda *a, **k: (c.versoes["perf"], c.versoes["thopen"]))
    monkeypatch.setattr(app, "_PR_MES_BANCO", {"ts": float("inf"), "perf": None, "thopen": None})
    monkeypatch.setattr(app, "_pr_mes_cadastro", lambda: dict(c.cadastro))
    monkeypatch.setattr(app, "_pr_mes_agora", lambda: c.agora)
    monkeypatch.setattr(app, "_pr_mes_fio", lambda: c.fios.append(1))          # a fila roda quando o teste mandar
    monkeypatch.setattr(app, "_PR_MES_FILA", collections.OrderedDict())
    monkeypatch.setattr(app, "_PR_MES_TENTADA", {})
    monkeypatch.setattr(app, "_inv_usina_thopen", lambda fonte, usina: True)
    return c


def _pede(c, usina="Fazenda Sol 1", pid=701, mes="2026-12", fonte="pv", **q):
    r = c.cli.get(f"/api/{fonte}/inversores/historico/{pid}", query_string={"usina": usina, "mes": mes, **q})
    assert r.status_code == 200, r.get_data(as_text=True)
    return r.get_json()


def _reinicia():
    app._inv_hist_cache.clear()                     # o processo novo não tem nada em memória


def test_a_rota_le_a_memoria_depois_o_disco_e_so_entao_calcula(conta):
    a = _pede(conta)
    assert len(conta.chamadas) == 1 and a["tempos"] == {"total": 1.5} and a["refazendo"] is False
    b = _pede(conta)
    assert len(conta.chamadas) == 1 and b["da_usina"] == a["da_usina"] and b["montado_em"] == "20/12 09:00"
    assert b["tempos"] is None                      # os segundos são de quem calculou, não de quem leu pronta
    _reinicia()
    c = _pede(conta)
    assert len(conta.chamadas) == 1 and c["dias"] == a["dias"] and c["montado_em"] == "20/12 09:00"
    assert conta.fios == []
    # force=1 recalcula sempre, e o que calculou passa a valer para os outros
    conta.pr, conta.agora = 0.9, app.datetime(2026, 12, 20, 9, 30)
    assert _pede(conta, force="1")["da_usina"]["pr"] == 0.9 and len(conta.chamadas) == 2
    _reinicia()
    assert _pede(conta)["montado_em"] == "20/12 09:30" and len(conta.chamadas) == 2


def test_dois_nomes_no_mesmo_id_nao_dividem_a_resposta(conta):
    """A física e uma parte têm o mesmo plant_id; a chave sem o nome entregava a resposta de uma para a outra."""
    assert _pede(conta, "Fazenda Sol")["usina"] == "Fazenda Sol"
    assert _pede(conta, "Fazenda Sol 1")["usina"] == "Fazenda Sol 1" and len(conta.chamadas) == 2
    _reinicia()
    assert _pede(conta, "Fazenda Sol")["usina"] == "Fazenda Sol" and _pede(conta, "Fazenda Sol 1")["usina"] == "Fazenda Sol 1"
    assert len(conta.chamadas) == 2
    # a mesma usina pela rota de apelido (athon = sunop) é a mesma tabela
    _pede(conta, "CPP100", "CPP100", fonte="athon")
    _pede(conta, "CPP100", "CPP100", fonte="sunop")
    assert len(conta.chamadas) == 3


@pytest.mark.parametrize("muda", ["versao do BD_Thopen", "versao do BD_Performance", "dia"])
def test_a_tabela_de_antes_responde_na_hora_e_se_refaz_por_tras_uma_vez(conta, muda):
    _pede(conta)
    conta.pr = 0.7
    if muda == "dia":
        conta.agora = app.datetime(2026, 12, 21, 7, 0)
    else:
        conta.versoes["thopen" if "Thopen" in muda else "perf"] = "2026-12-20T08:00:00-03:00"
    _reinicia()
    for _ in range(5):
        d = _pede(conta)
        assert d["da_usina"]["pr"] == 0.8 and d["montado_em"] == "20/12 09:00" and d["refazendo"] is True
    assert len(conta.chamadas) == 1 and conta.fios == [1] and len(app._PR_MES_FILA) == 1        # na hora, e um pedido só na fila
    app._pr_mes_fila_roda()
    assert len(conta.chamadas) == 2
    d = _pede(conta)
    assert d["da_usina"]["pr"] == 0.7 and d["refazendo"] is False and len(conta.chamadas) == 2


def test_o_mes_fechado_so_se_refaz_com_bd_novo(conta):
    conta.agora = app.datetime(2026, 11, 30, 23, 0)
    _pede(conta, mes="2026-11")                     # montada ANTES de o mês acabar: falta o último dia
    conta.agora = app.datetime(2026, 12, 1, 7, 0)
    _reinicia()
    assert _pede(conta, mes="2026-11")["refazendo"] is True
    app._pr_mes_fila_roda()
    assert len(conta.chamadas) == 2
    conta.agora = app.datetime(2026, 12, 20, 9, 0)
    _reinicia()
    assert _pede(conta, mes="2026-11")["refazendo"] is False and len(conta.chamadas) == 2
    conta.versoes["thopen"] = "2026-12-20T08:00:00-03:00"
    assert _pede(conta, mes="2026-11")["refazendo"] is True


def test_versao_que_nao_se_sabe_nao_envelhece_a_tabela_e_a_velha_nao_cobre_a_nova(conta):
    """O web que acabou de subir não carregou o BD (e não espera por ele: eram os 212 s); a tabela do worker vale."""
    conta.pr = 0.7
    _pede(conta)
    conta.versoes.update(perf=None, thopen=None)
    _reinicia()
    assert _pede(conta)["refazendo"] is False and len(conta.chamadas) == 1
    # e quem calcula com um BD mais velho que o da tabela não grava por cima dela
    conta.versoes.update(perf="2026-12-19T01:00:00-03:00|g2", thopen="2026-12-19T02:00:00-03:00")
    conta.pr = 0.1
    assert _pede(conta, force="1")["da_usina"]["pr"] == 0.1
    _reinicia()
    assert _pede(conta)["da_usina"]["pr"] == 0.7


def test_o_bd_que_mudou_se_descobre_sem_carregar_o_bd(conta, monkeypatch):
    """O web só relê o BD de 30 em 30 min, e só quando alguém o lê: com a resposta vindo do disco, ninguém lê. Quem conta que
    ele mudou é um pedido pequeno ao banco, por trás."""
    import bd_api
    _pede(conta)
    conta.versoes.update(perf=None, thopen=None)               # o web que subiu agora: nenhum BD em memória
    _reinicia()
    livros = [{"key": "bd_performance", "updated_at": "2026-12-20T01:00:00-03:00"}, {"key": "outro", "updated_at": "x"},
              {"key": "bd_thopen", "updated_at": "2026-12-20T02:00:00-03:00"}]
    monkeypatch.setattr(bd_api, "workbooks", lambda: livros)
    monkeypatch.setattr(bd_api, "_GERADOR_VER", "2")
    app._pr_mes_pergunta_versoes()
    assert _pede(conta)["refazendo"] is False                  # os mesmos BDs de quando a tabela foi feita
    livros[2]["updated_at"] = "2026-12-20T09:05:00-03:00"
    app._pr_mes_pergunta_versoes()
    d = _pede(conta)
    assert d["refazendo"] is True and d["n_dias"] == 1 and len(conta.chamadas) == 1

    def cai():
        raise OSError("sem rede")
    monkeypatch.setattr(bd_api, "workbooks", cai)              # o banco que não responde não derruba nada
    app._pr_mes_pergunta_versoes()
    assert app._PR_MES_BANCO["thopen"] == "2026-12-20T09:05:00-03:00"


def test_a_pergunta_ao_banco_e_de_dez_em_dez_minutos(monkeypatch):
    perguntou, feito = [], threading.Event()
    monkeypatch.setattr(app, "_PR_MES_BANCO", {"ts": 0.0, "perf": None, "thopen": None})
    monkeypatch.setattr(app, "_pr_mes_pergunta_versoes", lambda: (perguntou.append(1), feito.set()))
    for _ in range(5):
        app._pr_mes_confere_versoes()
    assert feito.wait(10) and perguntou == [1]
    feito.clear()
    app._PR_MES_BANCO["ts"] -= 601
    app._pr_mes_confere_versoes()
    assert feito.wait(10) and perguntou == [1, 1]


def test_o_cadastro_e_a_regra_da_conta_tambem_envelhecem_a_tabela(conta, monkeypatch):
    """O kWp, as metas, os nomes e as partes entram na conta tanto quanto os BDs."""
    _pede(conta)
    conta.cadastro = {"em": 90.0, "ass": "b"}                  # um cadastro mais velho que o da tabela não a envelhece
    assert _pede(conta)["refazendo"] is False
    conta.cadastro = {"em": 200.0, "ass": "a"}                 # relido, e igual
    assert _pede(conta)["refazendo"] is False
    conta.cadastro = {"em": 200.0, "ass": "b"}                 # relido, com outro kWp
    assert _pede(conta)["refazendo"] is True
    app._pr_mes_fila_roda()
    assert _pede(conta)["refazendo"] is False and len(conta.chamadas) == 2
    monkeypatch.setattr(app, "_PR_MES_REGRA", app._PR_MES_REGRA + 1)
    app._PR_MES_TENTADA.clear()
    assert _pede(conta)["refazendo"] is True


@pytest.fixture
def cadastro(monkeypatch):
    """Um cadastro pequeno e completo no lugar do que a máquina carregou (ou não) na subida."""
    monkeypatch.setattr(app, "_PR_MES_CADASTRO", {"de": None, "ass": "", "em": 0.0})
    for nome, v in {"EQUIP_NAMES": {"X": {"inv 1": "Inversor 1.1"}}, "INFO_GERAL": {"x": {"usina": "X"}}, "POWER_UFV": {}, "USINA_GRUPO": {},
                    "PR_PREVISTO": {"x": {(2026, 12): {"p50_mwh": 9.0}}}, "THOPEN_META": {"x": {12: {"meta_mwh": 9.0}}}, "USINA_DISPLAY": {},
                    "POWER_INV": {"X": {"inversor1.1": 260.0}}}.items():
        monkeypatch.setattr(app, nome, v)


def test_a_hora_do_cadastro_e_a_da_mudanca_neste_processo(cadastro, monkeypatch):
    """O Nexus muda a estrutura das usinas sem mexer no espelho do BD_Performance: pela data do arquivo a mudança não contava."""
    relogio = [1000.0]
    monkeypatch.setattr(app.time, "time", lambda: relogio[0])
    monkeypatch.setattr(app, "POWER_INV", {"X": {"inversor1.1": 260.0}})
    um = app._pr_mes_cadastro()
    relogio[0] = 2000.0
    assert app._pr_mes_cadastro() == um and um["em"] == 1000.0
    monkeypatch.setattr(app, "POWER_INV", {"X": {"inversor1.1": 260.0}})             # relido, e igual
    assert app._pr_mes_cadastro() == um
    monkeypatch.setattr(app, "POWER_INV", {"X": {"inversor1.1": 275.0}})
    dois = app._pr_mes_cadastro()
    assert dois["ass"] != um["ass"] and dois["em"] == 2000.0


def test_sem_as_metas_a_tabela_nao_cobre_a_de_quem_as_tem(conta, cadastro, monkeypatch):
    """As metas do BD_Thopen só se leem na subida: em 02/09/2026 o processo subiu sem elas e ficou assim até reiniciar. A conta
    dele vale para o dado novo; com os mesmos BDs, fica a tabela que tem as metas."""
    monkeypatch.setattr(app, "THOPEN_META", {})
    sem = _CADASTRO_DE_VERDADE()
    assert sem["ass"] and sem["em"] == 0.0
    _pede(conta)
    completo, conta.cadastro, conta.pr = conta.cadastro, sem, 0.1
    _reinicia()
    d = _pede(conta)
    assert d["da_usina"]["pr"] == 0.8 and d["refazendo"] is False
    _pede(conta, force="1")
    _reinicia()
    assert _pede(conta)["da_usina"]["pr"] == 0.8 and len(conta.chamadas) == 2
    conta.versoes["thopen"] = "2026-12-20T08:00:00-03:00"                              # o BD andou: o dado novo entra
    assert _pede(conta)["refazendo"] is True
    app._pr_mes_fila_roda()
    _reinicia()
    assert _pede(conta)["da_usina"]["pr"] == 0.1
    conta.cadastro, conta.pr = completo, 0.8                                           # e quem tem as metas a refaz
    assert _pede(conta)["refazendo"] is True
    app._pr_mes_fila_roda()
    _reinicia()
    assert _pede(conta)["da_usina"]["pr"] == 0.8


def test_o_cadastro_que_nao_carregou_nao_guarda_nem_envelhece_nada(conta, cadastro, monkeypatch):
    """Em 25 e 26/08/2026 a plataforma rodou um dia com o cadastro vazio. Sem ele não há parte, kWp nem meta: a conta sai, e não
    pode ir por cima da tabela boa."""
    monkeypatch.setattr(app, "EQUIP_NAMES", {})
    vazio = _CADASTRO_DE_VERDADE()
    assert vazio["ass"] == ""
    _pede(conta)
    conta.cadastro, conta.pr = dict(vazio, em=9e9), None
    _reinicia()
    d = _pede(conta)
    assert d["da_usina"]["pr"] == 0.8 and d["refazendo"] is False
    assert _pede(conta, force="1")["da_usina"]["pr"] == 0.8 and len(conta.chamadas) == 2      # calculou, e serviu a última boa
    _reinicia()
    assert _pede(conta)["da_usina"]["pr"] == 0.8


def test_o_cadastro_mais_velho_nao_segura_o_dado_novo(conta):
    """Um processo com a meta de antes (a do BD_Thopen só se lê na subida) grava o dia que chegou; a tabela com o cadastro
    novo só fica quando os BDs e o dia são os mesmos."""
    conta.cadastro = {"em": 200.0, "ass": "novo"}
    _pede(conta)
    conta.cadastro, conta.pr = {"em": 100.0, "ass": "velho"}, 0.1
    _pede(conta, force="1")
    _reinicia()
    assert _pede(conta)["da_usina"]["pr"] == 0.8                                      # os mesmos BDs: fica a do cadastro novo
    conta.versoes["thopen"] = "2026-12-20T08:00:00-03:00"
    conta.pr = 0.7
    assert _pede(conta)["refazendo"] is True
    app._pr_mes_fila_roda()
    _reinicia()
    assert _pede(conta)["da_usina"]["pr"] == 0.7


def test_a_tabela_que_nao_se_consegue_refazer_nao_fica_girando(conta, monkeypatch):
    """O BD novo existe no banco e não carrega: a tela recebe a de antes, e não a promessa de uma nova a cada pergunta."""
    _pede(conta)
    monkeypatch.setitem(app._PR_MES_BANCO, "thopen", "2026-12-20T09:05:00-03:00")
    assert _pede(conta)["refazendo"] is True
    app._pr_mes_fila_roda()                                    # refez com o BD que tem: continua para trás
    d = _pede(conta)
    assert d["refazendo"] is False and d["n_dias"] == 1 and len(app._PR_MES_FILA) == 0
    for k in app._PR_MES_TENTADA:
        app._PR_MES_TENTADA[k] -= 601
    assert _pede(conta)["refazendo"] is True


def test_o_bd_fora_do_ar_nao_e_tentado_a_cada_pedido(conta, monkeypatch):
    conta.falha = True
    conta.versoes.update(perf=None, thopen=None)
    monkeypatch.setitem(app._PR_MES_BANCO, "thopen", "2026-12-20T09:05:00-03:00")
    for _ in range(3):
        assert _pede(conta)["dias"] == []
    assert len(conta.chamadas) == 1                            # um minuto com a mesma resposta
    for ent in app._inv_hist_cache.values():
        ent["ts"] -= 61
    conta.falha = False
    assert _pede(conta)["n_dias"] == 1 and len(conta.chamadas) == 2


def test_a_leitura_que_falhou_nao_vira_tabela(conta):
    conta.falha = True
    assert _pede(conta)["dias"] == []
    assert not [f for _r, _d2, fs in os.walk(app._PR_MES_DIR) for f in fs]
    conta.falha = False
    _reinicia()
    assert _pede(conta)["n_dias"] == 1
    # com uma tabela boa no disco, o pedido que falha leva a última boa, e não o vazio
    conta.falha = True
    d = _pede(conta, force="1")
    assert d["n_dias"] == 1 and d["montado_em"] == "20/12 09:00"
    conta.agora = app.datetime(2026, 12, 21, 7, 0)
    _reinicia()
    assert _pede(conta)["n_dias"] == 1
    app._pr_mes_fila_roda()
    assert _pede(conta)["n_dias"] == 1


def test_a_vazia_de_ontem_nao_e_servida(conta):
    """No dia 1 a tabela nasce vazia; no dia 2 a pessoa espera a conta de um segundo, e não lê "o mês começou hoje"."""
    conta.vazia = True
    assert _pede(conta)["motivo"] == "vazia"
    _reinicia()
    _pede(conta)
    assert len(conta.chamadas) == 1                 # a de hoje serve: não há o que esperar
    conta.vazia, conta.agora = False, app.datetime(2026, 12, 21, 7, 0)
    _reinicia()
    assert _pede(conta)["n_dias"] == 1 and len(conta.chamadas) == 2


def test_nada_da_url_vira_caminho(conta):
    for usina, pid in (("../../fora", "701"), ("C:\\Windows\\x", "..%2F..%2Fx"), ("Céu Azul I / II", "9"), ("x" * 400, "1")):
        r = conta.cli.get(f"/api/pv/inversores/historico/{pid}", query_string={"usina": usina, "mes": "2026-12"})
        assert r.status_code in (200, 404)
    arqs = [os.path.join(r, f) for r, _d2, fs in os.walk(app._PR_MES_DIR) for f in fs]
    assert arqs and all(re.fullmatch(r"[a-z0-9]+_[a-z0-9-]+_[a-z0-9-]+\.json\.gz", os.path.basename(a)) for a in arqs)
    assert {os.path.basename(os.path.dirname(a)) for a in arqs} == {"2026-12"}
    # sem o nome da usina não há o que guardar (nem o que calcular): a resposta diz isso, como antes
    antes = len(arqs)
    _pede(conta, "")
    assert len([1 for _r, _d2, fs in os.walk(app._PR_MES_DIR) for f in fs]) == antes


def test_dois_pedidos_da_mesma_usina_fazem_uma_conta_so(conta, monkeypatch):
    solta, entrou = threading.Event(), threading.Event()
    chama = conta.__call__

    def devagar(*a):
        entrou.set()
        assert solta.wait(20)
        return chama(*a)
    monkeypatch.setattr(app, "_inv_historico", devagar)
    saidas = []
    ts = [threading.Thread(target=lambda: saidas.append(app._pr_mes_resposta("pv", "701", "Fazenda Sol 1", "2026-12"))) for _ in range(4)]
    ts[0].start()
    assert entrou.wait(20)
    for t in ts[1:]:
        t.start()
    solta.set()
    for t in ts:
        t.join(30)
    assert len(saidas) == 4 and len(conta.chamadas) == 1 and {s["da_usina"]["pr"] for s in saidas} == {0.8}


def test_saber_a_versao_dos_bds_nao_espera_a_carga_deles(monkeypatch):
    """A trava do `bd_api` fica com quem está rebaixando o BD (5 a 30 s), e a rota só quer comparar duas versões."""
    import bd_api
    monkeypatch.setattr(app, "_BD_MEM", True)
    monkeypatch.setattr(bd_api, "_mem", {"bd_performance": {"versao": "2026-12-20T01:00:00-03:00|g2"}})
    livro = {"wb": object(), "marca": ("2026-12-20T02:00:00-03:00", 0), "origem": "api", "recarregando": False, "ts": 0.0}
    monkeypatch.setattr(D.fonte_api, "_cache", livro)
    saiu = []
    with bd_api._mem_lock:
        t = threading.Thread(target=lambda: saiu.append(app._pr_mes_lidas()))
        t.start()
        t.join(10)
    assert saiu == [("2026-12-20T01:00:00-03:00|g2", "2026-12-20T02:00:00-03:00")]
    # o BD_Thopen que subiu do cache em disco, ou que está recarregando: está em memória e não se sabe a versão
    for muda in ({"origem": "disco"}, {"recarregando": True}, {"marca": None}):
        monkeypatch.setattr(D.fonte_api, "_cache", {**livro, **muda})
        assert app._pr_mes_lidas()[1] == "", muda
    monkeypatch.setattr(D.fonte_api, "_cache", {**livro, "wb": None})
    monkeypatch.setattr(bd_api, "_mem", {})
    assert app._pr_mes_lidas() == (None, None)


def test_a_passada_espera_o_bd_thopen_acabar_de_recarregar(monkeypatch):
    """O `fonte_api` entrega o livro de antes e recarrega por trás de quem o lê: sem esperar, a tabela da noite sairia do BD
    de ontem."""
    livro = {"wb": object(), "marca": ("2026-12-20T02:00:00-03:00", 0), "origem": "api", "recarregando": False, "ts": 0.0}
    monkeypatch.setattr(D.fonte_api, "_cache", livro)
    monkeypatch.setattr(app, "_BD_MEM", False)
    monkeypatch.setitem(app._PR_MES_BANCO, "thopen", "2026-12-20T09:05:00-03:00")
    invalidou, leu, dormiu = [], [], []
    monkeypatch.setattr(D.fonte_api, "invalidar", lambda: invalidou.append(1))

    def wb():
        leu.append(1)
        if len(leu) == 1:
            livro["recarregando"] = True

    def dorme(s):
        dormiu.append(s)
        if len(dormiu) == 3:
            livro.update(recarregando=False, marca=("2026-12-20T09:05:00-03:00", 0))
    monkeypatch.setattr(D, "_wb", wb)
    monkeypatch.setattr(app.time, "sleep", dorme)
    assert app._pr_mes_carrega_bds()[1] == "2026-12-20T09:05:00-03:00"
    assert invalidou == [1] and len(dormiu) == 3 and len(leu) == 2
    # com a versão do banco já em memória, não se recarrega à toa
    assert app._pr_mes_carrega_bds()[1] == "2026-12-20T09:05:00-03:00" and invalidou == [1]


def test_a_tabela_fica_num_arquivo_por_usina_e_mes_com_a_versao_e_o_dia(conta):
    _pede(conta)
    arq = os.path.join(app._PR_MES_DIR, "2026-12", "pv_701_fazenda-sol-1.json.gz")
    with gzip.open(arq, "rt", encoding="utf-8") as fh:
        meta, resp = json.loads(fh.readline()), json.loads(fh.readline())
    assert (meta["perf"], meta["thopen"], meta["dia"]) == (*[conta.versoes[k] for k in ("perf", "thopen")], "2026-12-20")
    assert meta["fechado_ate"] == "2026-12-19" and resp["usina"] == "Fazenda Sol 1" and resp["tempos"] is None
    assert not [f for _r, _d2, fs in os.walk(app._PR_MES_DIR) for f in fs if f.endswith(".tmp")]


# ── 4. O worker prepara a tabela de noite ───────────────────────────────────────────────────────────────────────────
@pytest.fixture
def noite(platina, monkeypatch):
    """A Sala com a usina física e as duas partes e uma do BD_Performance; as versões, as do BD de mentira."""
    app.USINA_GRUPO["REN1"] = "Lago Um"
    app.EQUIP_NAMES["REN1"] = {"I1": "Inversor 1.1"}
    app.POWER_INV["REN1"] = {"i1": 200.0, "inversor1.1": 200.0}
    app.USINA_DISPLAY["REN1"] = "Lago Um"
    app.INFO_GERAL["lagoum"] = {"usina": "Lago Um", "cliente": "Renogrid", "potencia_mwp": 0.2}
    # novembro acabou na Lago Um; na Fazenda Sol, só até o dia 4
    abas = {"Fazenda Sol": (["IPOA_DEF"] + INV4, {_d(4): [5.5, 1111.1, 1100.0, 1088.0, 1077.7]}),
            "Lago Um": (["IPOA_DEF", "Inversor 1.1"], {_d(4): [5.0, 800.0], _d(30): [5.0, 790.0], _d(4, 12): [5.0, 800.0],
                                                       _d(5, 12): [5.0, 810.0]}),
            "Equipamentos": (["Strings"], {}), "BD_Trackers": (["Tracker"], {})}
    platina.performance(abas)
    platina.versoes.update(perf="2026-12-05T23:50:00-03:00|g2", thopen="2026-12-05T23:55:00-03:00")
    platina.aberturas.clear()
    monkeypatch.setattr(app, "_macro_cache", {"ts": 1.0, "data": {"usinas": [
        {"usina": "Fazenda Sol", "plant_id": 701, "fonte": "API PV", "partes": [{"plant_id": 701, "usina": "Fazenda Sol 1"},
                                                                                {"plant_id": 702, "usina": "Fazenda Sol 2"}]},
        {"usina": "Lago Um", "plant_id": 44, "fonte": "RenoGrid"},
        {"usina": "Fora da Sala", "plant_id": 9, "fonte": "Fonte Sem Card"}]}})
    monkeypatch.setattr(app, "_trk_geo_annotate", lambda rows: [r.update(cliente="Renogrid" if r["fonte"] == "RenoGrid" else "Thopen") for r in rows])
    monkeypatch.setattr(app, "_pr_mes_carrega_bds", lambda *a, **k: (platina.versoes["perf"], platina.versoes["thopen"]))
    monkeypatch.setattr(app, "_pr_mes_lidas", lambda: (platina.versoes["perf"], platina.versoes["thopen"]))
    monkeypatch.setattr(app, "_PR_MES_BANCO", {"ts": float("inf"), "perf": None, "thopen": None})
    monkeypatch.setattr(app, "_PR_MES_ERROS", {})
    monkeypatch.setattr(app, "_inv_hist_cache", {})
    platina.log = []
    monkeypatch.setattr(app, "_log_arquivo", lambda nome, msg: platina.log.append((nome, msg)))
    platina.agora = app.datetime(2026, 12, 6, 0, 20)
    monkeypatch.setattr(app, "_pr_mes_agora", lambda: platina.agora)
    platina.roda = lambda **k: app._pr_mes_passada(platina.agora, pausa_s=0, **k)
    return platina


def _tabelas():
    return sorted(os.path.relpath(os.path.join(r, f), app._PR_MES_DIR).replace(os.sep, "/")
                  for r, _d2, fs in os.walk(app._PR_MES_DIR) for f in fs if f.endswith(".json.gz"))


def test_a_passada_prepara_todas_as_usinas_da_sala_com_uma_leitura_de_cada_bd(noite):
    r = noite.roda()
    assert r["feitas"] == 8 and r["faltam"] == 0
    # as 4 (a física, as duas partes e a do BD_Performance) no mês corrente e no anterior, que faltava
    nomes = ["pv_701_fazenda-sol", "pv_701_fazenda-sol-1", "pv_702_fazenda-sol-2", "solaredge_44_lago-um"]
    assert _tabelas() == sorted(f"{m}/{n}.json.gz" for m in ("2026-11", "2026-12") for n in nomes)
    # o BD_Performance foi aberto uma vez para ler os meses de todas as abas (a outra abertura é a lista de abas do
    # `_g_registry`, uma por versão): não cresce com o número de usinas
    assert len(noite.aberturas) <= 2
    d = app._pr_mes_resposta("solaredge", "44", "Lago Um", "2026-12")
    assert d["n_dias"] == 2 and d["da_usina"]["pr"] == 0.805 and d["montado_em"] == "06/12 00:20" and d["tempos"] is None
    assert noite.log and noite.log[-1][0] == "pr_do_mes.log" and "8 tabelas" in noite.log[-1][1]


def test_so_de_noite_e_uma_vez_por_versao_e_dia(noite):
    assert noite.roda()["feitas"] == 8
    noite.aberturas.clear()
    assert noite.roda()["feitas"] == 0 and noite.aberturas == []                       # a mesma versão no mesmo dia: nada a fazer
    noite.agora = app.datetime(2026, 12, 6, 14, 0)
    noite.versoes["perf"] = "2026-12-06T10:00:00-03:00|g2"
    assert noite.roda()["feitas"] == 0 and noite.aberturas == []                       # BD novo de dia: a tela refaz o que abrir
    noite.agora = app.datetime(2026, 12, 6, 19, 0)
    assert noite.roda()["feitas"] == 7                                               # o novembro da Lago Um está completo: fica
    noite.agora = app.datetime(2026, 12, 7, 0, 5)
    assert noite.roda()["feitas"] == 4                                               # outro dia fechou, com o mesmo BD


def test_o_estado_da_passada_sobrevive_ao_reinicio_do_worker(noite):
    """O worker reinicia às 06:30, às 20:00 e quando a memória passa do crítico."""
    noite.roda()
    app._PR_MES_ERROS.clear()
    _reinicia()
    noite.aberturas.clear()
    assert noite.roda()["feitas"] == 0 and noite.aberturas == []


def test_o_teto_de_tempo_para_e_a_volta_seguinte_continua(noite):
    r = noite.roda(teto_s=0)
    assert r["faltam"] > 0 and 0 < r["feitas"] < 8                                   # pelo menos um grupo por volta: sempre anda
    feitas = r["feitas"]
    for _ in range(8):
        r = noite.roda(teto_s=0)
        feitas += r["feitas"]
        if not r["faltam"]:
            break
    assert feitas == 8 and len(_tabelas()) == 8 and noite.roda()["feitas"] == 0


def test_de_manha_so_se_o_dia_anterior_ainda_nao_entrou(noite):
    """O fechamento das 23:30 leva até 6 h: às 06h a tabela pode ter ficado com o BD de antes dele."""
    noite.agora = app.datetime(2026, 12, 7, 5, 50)                                    # D-1 = 06/12, que o BD ainda não tem
    assert noite.roda()["feitas"] == 8
    noite.agora = app.datetime(2026, 12, 7, 6, 5)
    assert noite.roda()["feitas"] == 0                                               # o mesmo BD: não há o que esperar dele
    noite.versoes["perf"] = "2026-12-07T06:02:00-03:00|g2"                            # BD novo, ainda sem o dia 06: não refaz à toa
    noite.aberturas.clear()
    assert noite.roda()["feitas"] == 0 and len(noite.aberturas) <= 1
    noite.agora = app.datetime(2026, 12, 7, 6, 20)
    noite.aberturas.clear()
    assert noite.roda()["feitas"] == 0 and noite.aberturas == []                       # essa versão já foi vista de dia
    # agora o BD tem o dia 06
    noite.performance({"Lago Um": (["IPOA_DEF", "Inversor 1.1"], {_d(5, 12): [5.0, 810.0], _d(6, 12): [5.0, 820.0]})})
    noite.versoes["perf"] = "2026-12-07T06:30:00-03:00|g2"
    noite.agora = app.datetime(2026, 12, 7, 6, 35)
    r = noite.roda()
    assert r["feitas"] >= 1 and app._pr_mes_resposta("solaredge", "44", "Lago Um", "2026-12")["fechado_ate"] == "2026-12-06"
    noite.agora = app.datetime(2026, 12, 7, 10, 0)
    noite.versoes["perf"] = "2026-12-07T09:30:00-03:00|g2"
    assert noite.roda()["feitas"] == 0                                               # o dia anterior já entrou: o resto fica para a noite


def test_de_manha_vale_para_o_bd_que_atrasou_mesmo_com_o_outro_em_dia(noite):
    """195 das 240 tabelas saem do BD_Thopen. Com ele em dia, a metade já tinha o dia anterior, e as da RenoGrid, da Athon e as
    outras 43 que só leem o BD_Performance ficavam um dia atrás até a noite."""
    noite.thopen(_aba_thopen("Fazenda Sol", INV4, {d: (5.0, [1000.0, 900.0, 800.0, 700.0]) for d in (5, 6)}, mes=12))
    noite.versoes["thopen"] = "2026-12-07T01:58:00-03:00"
    noite.agora = app.datetime(2026, 12, 7, 5, 50)
    assert noite.roda()["feitas"] == 8
    noite.performance({"Lago Um": (["IPOA_DEF", "Inversor 1.1"], {_d(d, 12): [5.0, 800.0 + d] for d in (4, 5, 6)})})
    noite.versoes["perf"] = "2026-12-07T06:30:00-03:00|g2"
    noite.agora = app.datetime(2026, 12, 7, 6, 35)
    assert noite.roda()["feitas"] == 1                      # só a que estava atrás: as da Thopen já têm o dia
    assert app._pmes.ler_ficha(app._pr_mes_alvo("solaredge", "44", "Lago Um", "2026-12")[1])["fechado_ate"] == "2026-12-06"


def test_a_subida_de_dia_com_a_pasta_vazia_faz_so_o_mes_corrente_e_uma_vez(noite):
    """A primeira subida com a tabela, se for de dia: nenhum dia anterior está nela, e o BD já o tem. É a mesma exceção das 06 h;
    sem ela, o dia inteiro cada usina seria calculada na primeira abertura. O mês anterior espera a noite."""
    noite.agora = app.datetime(2026, 12, 6, 10, 0)                                    # D-1 = 05/12, que só a Lago Um tem
    assert noite.roda()["feitas"] == 1 and _tabelas() == ["2026-12/solaredge_44_lago-um.json.gz"]
    noite.aberturas.clear()
    assert noite.roda()["feitas"] == 0 and noite.aberturas == []                       # uma vez por versão
    noite.agora = app.datetime(2026, 12, 6, 18, 5)
    assert noite.roda()["feitas"] == 7 and len(_tabelas()) == 8                       # de noite, o resto


def test_a_passada_solta_o_que_leu(noite):
    noite.roda()
    assert getattr(app._BDPERF_TL, "livro", None) is None
    assert not [k for k in D._state["df"] if k[0] == "recs_inv"]                       # a história inteira de cada usina, por inversor
    # e quando quebra no meio também
    def quebra(*a, **k):
        raise RuntimeError("quebrou")
    noite.mp.setattr(app, "_pr_mes_monta", quebra)
    noite.versoes["thopen"] = "2026-12-06T00:50:00-03:00"
    noite.agora = app.datetime(2026, 12, 6, 1, 0)
    noite.roda()
    assert getattr(app._BDPERF_TL, "livro", None) is None


def test_sem_saber_a_versao_dos_bds_a_passada_fica_para_a_volta_seguinte(noite):
    for bd in ("perf", "thopen"):
        certa = noite.versoes[bd]
        for v in (None, ""):
            noite.versoes[bd] = v
            assert noite.roda() == {"feitas": 0, "falhas": 0, "faltam": 0} and _tabelas() == []
        noite.versoes[bd] = certa
    assert noite.roda()["feitas"] == 8


def test_a_usina_que_falha_nao_prende_a_passada(noite):
    conta_de_verdade = app._inv_historico

    def conta(fonte, pid, usina, *a, **k):
        if usina == "Lago Um":
            raise RuntimeError("quebrou")
        return conta_de_verdade(fonte, pid, usina, *a, **k)
    noite.mp.setattr(app, "_inv_historico", conta)
    voltas = [noite.roda() for _ in range(5)]
    assert voltas[0]["feitas"] == 6 and [v["falhas"] for v in voltas] == [2, 2, 2, 0, 0]      # 3 tentativas por versão e dia
    assert any("Lago Um" in m and "quebrou" in m for _n, m in noite.log)
    noite.versoes["perf"] = "2026-12-06T00:50:00-03:00|g2"                                   # BD novo: tenta outra vez
    noite.mp.setattr(app, "_inv_historico", conta_de_verdade)
    assert noite.roda()["falhas"] == 0 and len(_tabelas()) == 8


def test_o_mes_anterior_incompleto_se_refaz_quando_o_bd_muda(noite):
    """Na virada do mês o fechamento do último dia chega de madrugada: a tabela do mês anterior feita à 00:10 está sem ele."""
    noite.roda()
    v = noite.versoes["thopen"] = "2026-12-06T02:00:00-03:00"
    noite.agora = app.datetime(2026, 12, 6, 2, 10)
    r = noite.roda()
    assert r["feitas"] == 6, "o novembro da Fazenda Sol não chegou ao dia 30: com o BD_Thopen novo, vale tentar de novo"
    meta = app._pmes.ler_ficha(os.path.join(app._PR_MES_DIR, "2026-11", "pv_701_fazenda-sol.json.gz"))
    assert meta["thopen"] == v and meta["fechado_ate"] == "2026-11-04"
    assert noite.roda()["feitas"] == 0


def test_as_usinas_sao_as_da_sala_com_as_partes_dela(noite):
    grupos = app._pr_mes_alvos()
    assert [(f, str(p), n) for g in grupos for f, p, n in g] == [
        ("pv", "701", "Fazenda Sol"), ("pv", "701", "Fazenda Sol 1"), ("pv", "702", "Fazenda Sol 2"), ("solaredge", "44", "Lago Um")]
    # a rota de cada card é a que a tela usa (SKEY): a tabela feita de noite tem de ser a que ela pede
    html = open(os.path.join(RAIZ, "plataforma", "templates", "sala_controle.html"), encoding="utf-8").read()
    skey = json.loads(re.search(r"^const SKEY = (\{.*?\});", html, re.M).group(1))
    assert app._PR_MES_FONTE == skey
    assert {fid for _c, _f, fid in app._ENTRADA_GRUPOS} <= set(app._PR_MES_FONTE)


def test_a_passada_roda_no_laco_do_worker_e_a_falha_dela_nao_cala_a_outra(monkeypatch):
    rodou = []

    class Fim(BaseException):
        pass
    sonos = iter([None, Fim()])

    def dorme(_s):
        x = next(sonos)
        if x is not None:
            raise x
    monkeypatch.setattr(app.time, "sleep", dorme)

    def analise(_h):
        rodou.append("analise")
        raise RuntimeError("a Análise falhou")

    def tabela(agora):
        rodou.append(("tabela", agora.utcoffset()))
        raise RuntimeError("a tabela falhou")
    monkeypatch.setattr(app, "_ai_prepara_passada", analise)
    monkeypatch.setattr(app, "_pr_mes_passada", tabela)
    with pytest.raises(Fim):
        app._ai_prepara_loop(1)
    assert rodou == ["analise", ("tabela", None)]                                     # hora de Brasília, sem fuso no objeto


def test_a_pasta_da_tabela_fica_fora_do_git_e_do_snapshot():
    ign = open(os.path.join(RAIZ, ".gitignore"), encoding="utf-8").read().splitlines()
    assert "cache_pr_dia/" in ign
    fonte = open(app.__file__, encoding="utf-8").read()
    # no PC a pasta da plataforma está no OneDrive, que subiria as 240 tabelas a cada noite: lá vai para o TEMP
    assert re.search(r'^_PR_MES_DIR = _p_cache_do_dia\("cache_pr_dia"\)', fonte, re.M)
    assert "cache_pr_dia" not in json.dumps(sorted(app._persist_registry()))


def test_as_pastas_de_meses_muito_antigos_saem(tmp_path):
    for m in ("2025-01", "2025-12", "2026-11", "2026-12", "outra coisa"):
        (tmp_path / m).mkdir()
        (tmp_path / m / "x.json.gz").write_bytes(b"x")
    assert app._pmes.poda(str(tmp_path), "2026-12", meses=12) == ["2025-01"]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["2025-12", "2026-11", "2026-12", "outra coisa"]
def test_o_mes_que_nao_existe_e_recusado(conta):
    """O campo de data da ficha, com o ano pela metade, pedia os meses desde 0002-12. A tela não pede mais; e a rota não monta
    tabela de mês que a plataforma nunca teve."""
    for m in ("0002-12", "1903-01", "2019-12", "2099-01"):
        assert conta.cli.get("/api/pv/inversores/historico/701", query_string={"usina": "Fazenda Sol 1", "mes": m}).status_code == 400, m
    assert conta.chamadas == []
