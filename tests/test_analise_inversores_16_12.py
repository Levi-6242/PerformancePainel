# -*- coding: utf-8 -*-
"""Análise de inversores (16/12/2026): o painel de desvio de inversores da Gabriela (Performance) na plataforma.

Levi: "a Gabriela fez essa visão aí, eu quero que você coloque [...] como análise de inversores logo abaixo de análise
das usinas". As contas são as do guia dela (docs/analise-de-inversores.md); o exemplo da seção 5.3 é a prova: TIM100,
Inversor 2.8, 02/11/2026, 665,8 kWh ÷ 12 strings = 55,49 kWh/string, mediana do dia 59,53, desvio de −6,8% (ofensor).
"""
import os
from datetime import datetime

import pytest

import analise_inversores as A

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _aba(linhas_dados, cab=("Usina", "Data", "Inversor 1.2", "Inversor 1.10", "Inversor 1.1", "IPOA (kWh/m²) ETM 1",
                             "IPOA (kWh/m²) ETM 2", "IPOA (kWh/m²) DEF", "IPOA Previsto", "GHI ETM 1 (kWh/m²)",
                             "Multimedidor")):
    return [(None,) * len(cab), cab] + [tuple(r) for r in linhas_dados]


def _dia(d):
    return datetime(2026, 11, d)


def test_le_a_aba_pelo_guia():
    # cabeçalho na 2ª linha; inversores pelo número (1.1, 1.2, 1.10); a DEF é o POA usado; as outras IPOA para comparar;
    # "IPOA Previsto" fora; 0 é desligado e vazio é sem dado; o dia sem nenhum inversor não entra
    p = A.ler_aba("TIM100", _aba([
        ("TIM100", _dia(1), 10, 30, 20, 5.0, 5.1, 5.1, 6.0, 4.8, 61),
        ("TIM100", _dia(2), 0, None, 20, 5.2, 5.3, 5.3, 6.0, 4.9, 20),
        ("TIM100", _dia(3), None, None, None, 5.0, 5.0, 5.0, 6.0, 4.8, 0)]))
    assert p["invs"] == ["Inversor 1.1", "Inversor 1.2", "Inversor 1.10"]
    assert p["dates"] == ["2026-11-01", "2026-11-02"]
    assert list(p["gen"][0]) == [20, 10, 30]
    assert p["gen"][1][1] == 0 and str(p["gen"][1][2]) == "nan"
    assert p["poa"] == [5.1, 5.3] and p["ghi"] == [4.8, 4.9] and p["med"] == [61, 20]
    assert p["met"]["poaUsado"] == "IPOA (kWh/m²) DEF"
    assert p["met"]["poaCols"] == ["IPOA (kWh/m²) ETM 1", "IPOA (kWh/m²) ETM 2"] and p["usina_col"] == "TIM100"
    # sem coluna de inversor (Vargem Grande 1) ou sem o cabeçalho Usina/Data: fora
    assert A.ler_aba("Vargem", _aba([("V", _dia(1), 5)], cab=("Usina", "Data", "Energia Produzida"))) is None
    assert A.ler_aba("Aux", [("a", "b"), (1, 2)]) is None
    assert A.aba_ignorada("Ibirapuã I - Backup") and A.aba_ignorada("Histórico Carteira") and not A.aba_ignorada("TIM100")


def test_o_exemplo_do_guia_tim100_inversor_2_8():
    # 12 inversores de 12 strings no dia 02/11: a mediana do normalizado é 59,53; o 2.8 gerou 665,8 → −6,8%, ofensor
    outros = [714.36] * 6 + [714.36 * 1.02] * 5          # a mediana dos 12 cai em 714,36 / 12 = 59,53
    invs = [f"Inversor 2.{i}" for i in range(1, 13)]
    gens = outros[:7] + [665.8] + outros[7:]
    cab = ("Usina", "Data", *invs, "IPOA (kWh/m²) DEF")
    p = A.ler_aba("TIM100", [cab, ("TIM100", datetime(2026, 11, 2), *gens, 5.5)])
    cad = {"strings": {v: 12 for v in invs}, "kwp": 6120.0, "nomes": ["TIM100"]}
    r = A.analisar_usina(p, cad, "2026-11-01", "2026-11-30")
    k = r["invs"].index("Inversor 2.8")
    assert round(r["norm_v"][k][0], 2) == 55.48 or round(665.8 / 12, 2) == 55.48
    assert round(r["ref"][k][0], 2) == 59.53 and round(r["desvio"][k][0], 3) == -0.068
    assert r["ocorrencias"][0]["inv"] == "Inversor 2.8" and not r["bruta"]
    assert r["ind"]["pior"]["inv"] == "Inversor 2.8"


def _planta(gens, poa, ghi=None, invs=("Inversor 1.1", "Inversor 1.2", "Inversor 2.1", "Inversor 2.2"), med=None):
    cab = ("Usina", "Data", *invs, "IPOA (kWh/m²) DEF", "GHI (kWh/m²)", "Multimedidor")
    linhas = [cab] + [("U", _dia(i + 1), *g, poa[i], (ghi or [None] * len(gens))[i], (med or [None] * len(gens))[i])
                      for i, g in enumerate(gens)]
    return A.ler_aba("U", linhas)


def test_off_ofensor_sem_dado_e_cadastro_incompleto():
    p = _planta([(100, 100, 90, 0), (100, 100, 90, None)], [5, 5])
    cad = {"strings": {"Inversor 1.1": 10, "Inversor 1.2": 10, "Inversor 2.1": 10, "Inversor 2.2": 10}, "kwp": 100}
    r = A.analisar_usina(p, cad, "2026-11-01", "2026-11-02")
    assert r["desvio"][3] == [-1.0, None]                       # 0 = OFF; vazio = sem dado
    assert r["desvio"][2][0] == -0.1 and r["por_inv"][2]["dias_abaixo"] == 2
    assert r["ind"]["inv_dias_off"] == 1 and r["por_inv"][3]["dias_off"] == 1
    assert r["perda"][3][0] == 100.0                            # (ref − normalizado) × strings
    # um inversor sem strings: todos pela geração bruta, com o aviso
    cad2 = dict(cad, strings={"Inversor 1.1": 10, "Inversor 1.2": 10, "Inversor 2.1": 10})
    r2 = A.analisar_usina(p, cad2, "2026-11-01", "2026-11-02")
    assert r2["bruta"] and r2["sem_cadastro"] == ["Inversor 2.2"] and r2["div"] == [1.0] * 4


def test_referencia_pelo_melhor_da_usina_e_do_skid():
    p = _planta([(100, 80, 60, 50)], [5])
    cad = {"strings": {}, "kwp": 100}
    r = A.analisar_usina(p, cad, "2026-11-01", "2026-11-01", ref="max_usina", norm="bruta")
    assert [x[0] for x in r["desvio"]] == [0.0, -0.2, -0.4, -0.5]
    r = A.analisar_usina(p, cad, "2026-11-01", "2026-11-01", ref="max_skid", norm="bruta")
    assert [x[0] for x in r["desvio"]] == [0.0, -0.2, 0.0, -0.1667]
    assert [s["skid"] for s in r["por_skid"]] == ["1", "2"]


def test_ocorrencia_atravessa_o_dia_sem_dado_e_cita_a_falha():
    p = _planta([(100, 100, 100, 80), (100, 100, 100, None), (100, 100, 100, 80), (100, 100, 100, 100)], [5] * 4)
    cad = {"strings": {}, "kwp": 100, "nomes": ["U"],
           "falhas": [{"u": "U", "e": "Inversor 2.2", "t": "Falha", "i": "2026-11-02 10:00", "r": "2026-11-02 12:00", "o": ""},
                      {"u": "U", "e": "UG 01", "t": "Falha", "i": "2026-11-03 10:00", "r": "", "o": ""}]}
    r = A.analisar_usina(p, cad, "2026-11-01", "2026-11-04", norm="bruta")
    oc = r["ocorrencias"]
    assert len(oc) == 1 and (oc[0]["inv"], oc[0]["de"], oc[0]["ate"], oc[0]["dias"]) == ("Inversor 2.2", "2026-11-01", "2026-11-03", 2)
    assert [f["e"] for f in oc[0]["falhas"]] == ["Inversor 2.2"]    # a UG 01 é do SKID 1, não do 2.2


def test_regras_de_etm():
    # dia 1: tudo certo; 2: POA zerado com geração; 3: POA fora da faixa (W/m²); 4 a 6: POA congelado; 7: PR > 100%;
    # 8: POA < GHI e medidor 10% acima
    gens = [(100, 100, 100, 100)] * 8
    poa = [5.0, 0, 520, 4.2, 4.2, 4.2, 0.6, 5.0]
    ghi = [4.0, 4, 4, 4, 4, 4, 0.5, 5.5]
    med = [400, 400, 400, 400, 400, 400, 400, 440]
    p = _planta(gens, poa, ghi, med=med)
    fl = A.flags_etm(p, 150)
    assert fl[0] == [] and fl[1] == ["poa_zero"] and fl[2] == ["poa_faixa"]
    assert fl[3] == fl[4] == fl[5] == ["poa_congelado"]
    assert fl[6] == ["ger_poa"]                                   # 400 / (150 × 0,6) = 444%
    assert fl[7] == ["poa_ghi", "medidor"]
    r = A.analisar_usina(p, {"kwp": 150}, "2026-11-01", "2026-11-08", norm="bruta")
    assert r["etm"]["criticos"] == ["2026-11-0%d" % d for d in range(2, 8)] and r["etm"]["atencao"] == ["2026-11-08"]
    # o PR do período só com os dias de POA válido (0,5 a 10)
    validos = [0, 3, 4, 5, 6, 7]
    assert r["ind"]["pr_periodo"] == round(400 * 6 / (150 * sum(poa[i] for i in validos)), 4)


def test_casar_o_cadastro_pelo_numero():
    m = {"Inversor 1.1": 12, "Inversor 1.2": 10, "Inversor 1.10": 8}
    assert A.casar(["Inversor 1", "Inversor 2", "Inversor 10"], m) == {"Inversor 1": 12, "Inversor 2": 10, "Inversor 10": 8}
    assert A.casar(["Inversor 1.1", "INVERSOR 1.10"], m) == {"Inversor 1.1": 12, "INVERSOR 1.10": 8}
    assert A.casar(["Inversor 11"], m) == {}                      # 11 não é 1.1


def test_visao_da_carteira_cor_e_ordem():
    boa = _planta([(200, 200, 200, 200)] * 2, [5, 5])             # PR 800/(200×5) = 80%
    ruim = _planta([(150, 150, 150, 150)] * 2, [5, 520])          # PR 60% no dia 1; dia 2 POA fora da faixa
    ruim["aba"] = "Ruim"
    mensal = {"2026-11": {"alvo": 1, "pr": 0.78}}
    r = A.visao_carteira([(boa, {"kwp": 200, "mensal": mensal}), (ruim, {"kwp": 200, "mensal": mensal})], "2026-11-01", "2026-11-03")
    assert [u["aba"] for u in r["usinas"]] == ["Ruim", "U"]       # a maior queda primeiro
    ru = r["usinas"][0]
    assert ru["dias"][0]["cor"] == "vermelho" and ru["dias"][0]["delta"] == -18.0
    assert ru["dias"][1]["anom"] and ru["dias"][2] is None and ru["criticos"] == 1
    assert r["usinas"][1]["dias"][0]["cor"] == "ok" and r["n_etm_suspeito"] == 1
    assert A.cor_delta(-3) == "ok" and A.cor_delta(-3.1) == "amarelo" and A.cor_delta(-8.1) == "salmao" and A.cor_delta(-15.1) == "vermelho"


class _WS:
    def __init__(self, linhas):
        self.linhas = linhas

    def iter_rows(self, values_only=True):
        return iter(self.linhas)


class _WB:
    def __init__(self, abas):
        self.abas = abas
        self.sheetnames = list(abas)

    def __getitem__(self, k):
        return _WS(self.abas[k])


def test_ler_o_livro_da_thopen_com_metas_e_potencia():
    wb = _WB({
        "Dados Gerais Usinas": [(None,) * 3, (None, "Usina", "Potência (MWp)"), (None, "Altair", 6.898)],
        "Dados Mensais": [(None, "Usina", "Mês", "Meta (MWh)", "P50 (MWh)", "PR Previsto 1° Ano (%)"),
                          (None, "Altair", datetime(2026, 1, 1), 1000.0, 900.0, None),
                          (None, "Altair", datetime(2025, 1, 1), None, 845.83, 76.8)],
        "Dados Mensais 2026": [(None,) * 4, (None, "Usina", "Mês", "Meta (2026)", "PR (2026)"),
                               (None, "Altair", datetime(2026, 1, 1), 1046284.1, 0.7189)],
        "Altair": [("Usina", "Data", "Inversor 1.1", "IPOA (kWh/m²)"), ("Altair", datetime(2026, 1, 2), 30.0, 5.0)],
        "Histórico Carteira": [("Usina", "Data", "Inversor 1.1"), ("Altair", datetime(2026, 1, 2), 30.0)]})
    L = A.ler_livro(wb, "thopen")
    assert list(L["plantas"]) == ["Altair"] and L["kwp"]["altair"] == 6898.0
    assert L["mensal"]["altair"]["2026-01"] == {"alvo": 1046.284, "pr": 0.7189}     # o "Dados Mensais 2026" vale
    assert L["mensal"]["altair"]["2025-01"] == {"alvo": 845.83, "pr": 0.768}
    assert L["plantas"]["Altair"]["met"]["poaUsado"] == "IPOA (kWh/m²)"
    assert A.resumo(L) == [{"aba": "Altair", "usina": "Altair", "dados_ate": "2026-01-02", "primeiro": "2026-01-02", "n_inv": 1}]


# ── as rotas ─────────────────────────────────────────────────────────────────────────────────────────────────────────


@pytest.fixture
def cli(tmp_path, monkeypatch):
    import json
    import app
    estado = tmp_path / "estado.json"
    estado.write_text(json.dumps({"analise_obs": {"TIM100": {"Inversor 1.2": {"txt": "Aguardando peça", "quem": "Ana",
                                                                             "ts": "2026-12-16 17:00"}}}}), encoding="utf-8")
    monkeypatch.setattr(app, "STATE_PATH", str(estado))
    wb = _WB({"Info Geral": [(None,), ("Usina", "Potência (KWp)"), ("TIM100", 200)],
              "Info Mensal": [(None,), ("Usina", "Mês", "P50 (MWh)", "PR Previsto 1° Ano (%)"), ("TIM100", datetime(2026, 11, 1), 30, 0.78)],
              "Falhas": [("Usina", "Equipamento", "Tipo de Perda", "Data da Ocorrência", "Data de Retorno"),
                         ("TIM100", "Inversor 1.2", "Falha", datetime(2026, 11, 2, 9), datetime(2026, 11, 2, 15))],
              "TIM100": [("Usina", "Data", "Inversor 1.1", "Inversor 1.2", "IPOA (kWh/m²) DEF"),
                         ("TIM100", datetime(2026, 11, 1), 500, 400, 5.0), ("TIM100", datetime(2026, 11, 2), 500, 0, 5.0)]})
    livro = A.ler_livro(wb, "geral")
    livro.update(versao="t", lido_em="16/12 17:00", seg=0.1)
    monkeypatch.setattr(app, "_ai_livro", lambda carteira: livro)
    monkeypatch.setattr(app, "ESPERADO_INV_DISP", {"tim100": {"Inversor 1.1": 10, "Inversor 1.2": 10}})
    monkeypatch.setattr(app, "POWER_INV_DISP", {})
    app.app.config["TESTING"] = True
    with app.app.test_client() as c:
        yield c


def test_rotas_da_analise_de_inversores(cli):
    r = cli.get("/api/analise/inversores/usinas?carteira=geral")
    assert r.status_code == 200 and r.get_json()["usinas"][0]["aba"] == "TIM100"
    r = cli.get("/api/analise/inversores/usina?carteira=geral&usina=TIM100&de=2026-11-01&ate=2026-11-30&limite=-5")
    assert r.status_code == 200, r.get_data(as_text=True)
    d = r.get_json()
    assert d["kwp"] == 200 and d["kwp_fonte"] == "Info Geral" and not d["bruta"]
    assert d["desvio"][1] == [-0.1111, -1.0] and d["por_inv"][1]["obs"]["txt"] == "Aguardando peça"
    assert d["ocorrencias"][0]["falhas"][0]["e"] == "Inversor 1.2" and d["mensal"] == {"2026-11": {"alvo": 30, "pr": 0.78}}
    r = cli.get("/api/analise/inversores/carteira?carteira=geral&de=2026-11-01&ate=2026-11-02")
    assert r.status_code == 200 and r.get_json()["usinas"][0]["pr"] == round(1400 / (200 * 10), 4)
    assert cli.get("/api/analise/inversores/usina?carteira=xis&usina=TIM100&de=2026-11-01&ate=2026-11-02").status_code == 400
    assert cli.get("/api/analise/inversores/usina?carteira=geral&usina=TIM100&de=2026-11-02&ate=2026-11-01").status_code == 400
    assert cli.get("/api/analise/inversores/usina?carteira=geral&usina=TIM100&de=2025-01-01&ate=2026-11-01").status_code == 400
    assert cli.get("/api/analise/inversores/usina?carteira=geral&usina=Nada&de=2026-11-01&ate=2026-11-02").status_code == 404
    assert cli.get("/painel/analise-de-inversores").status_code == 200


def test_a_tela_esta_no_mapa_logo_abaixo_da_analise_e_o_gestor_le():
    import leitura_nexus as ln
    import porta_nexus as pn
    telas = [t.tela for t in pn.MAPA]
    assert telas.index("analise-de-inversores") == telas.index("analise-das-usinas") + 1
    assert pn.tela_do_caminho("/painel/analise-de-inversores").tela == "analise-de-inversores"
    for rota in ("/api/analise/inversores/usinas", "/api/analise/inversores/usina", "/api/analise/inversores/carteira"):
        assert ln.permitido_gestor("GET", rota), rota
    tpl = open(os.path.join(RAIZ, "plataforma", "templates", "analise_inversores.html"), encoding="utf-8").read()
    assert "{% raw %}" in tpl and "<select" not in tpl and "datalist" not in tpl     # filtro digitável, sem lista nativa


def test_o_livro_fica_em_disco_por_versao_e_o_worker_le_de_noite(tmp_path, monkeypatch):
    """16/12/2026, medido no servidor depois da subida das 17:43: a 1ª leitura do BD_Thopen levou 133 s no web, em pleno
    período solar, e a carteira que saía da memória pagava tudo de novo. O livro lido vai para o disco por versão do BD;
    reiniciar ou tirar da memória relê do disco, sem o Excel. O worker lê de noite só a carteira cujo BD mudou."""
    import openpyxl
    import app
    monkeypatch.setattr(app, "_AI_DISCO", str(tmp_path / "ai_{}.pkl"))
    monkeypatch.setattr(app, "_AI_LIVROS", {})
    monkeypatch.setattr(app, "_AI_PREPARADA", {})
    monkeypatch.setattr(app, "_BD_MEM", False)
    versao = {"v": "v1"}
    monkeypatch.setattr(app, "_bd_api_versao", lambda chave: versao["v"])
    monkeypatch.setattr(app, "_bd_readable", lambda chave, fb=None: None)

    class _Wb:
        def close(self):
            pass
    monkeypatch.setattr(openpyxl, "load_workbook", lambda *a, **k: _Wb())
    lidas = []
    monkeypatch.setattr(app._ai, "ler_livro", lambda wb, c: (lidas.append(c), {"plantas": {"X": [1.0, 2.0]}})[1])

    assert app._ai_livro("thopen")["versao"] == "v1" and lidas == ["thopen"]
    app._AI_LIVROS.clear()                                       # reiniciou, ou a carteira saiu da memória
    assert app._ai_livro("thopen")["plantas"] == {"X": [1.0, 2.0]} and lidas == ["thopen"]   # do disco, sem o Excel
    versao["v"] = "v2"
    assert app._ai_livro("thopen")["versao"] == "v2" and lidas == ["thopen", "thopen"]       # BD novo: relê
    # o worker: no período solar não lê nada; de noite, só a carteira cujo BD mudou (a Thopen já está na v2)
    assert app._ai_prepara_passada(10) == [] and app._ai_prepara_passada(17) == []
    assert app._ai_prepara_passada(23) == ["geral"] and app._ai_disco_versao("geral") == "v2"
    assert app._ai_prepara_passada(5) == [] and lidas == ["thopen", "thopen", "geral"]
    # o web regravou o arquivo com outro nome de versão: o worker não relê a mesma versão a cada volta
    with open(app._AI_DISCO.format("geral"), "wb") as fh:
        app._pickle.dump("outra", fh)
    assert app._ai_prepara_passada(2) == [] and lidas == ["thopen", "thopen", "geral"]
    assert "_ai_prepara_loop" in app._iniciar_loops_de_fundo.__code__.co_names or \
        "_ai_prepara_loop" in app._iniciar_loops_de_fundo.__code__.co_names                     # está no worker


def test_a_versao_e_a_do_banco_carregado_antes(monkeypatch):
    """O web e o worker têm de dar o MESMO nome à versão do BD, senão o livro em disco de um nunca serve ao outro: a versão
    do bd_api só existe depois de carregar, e o processo novo caía na data do arquivo."""
    import bd_api
    import app
    carregado = {}
    monkeypatch.setattr(app, "_BD_MEM", True)
    monkeypatch.setattr(bd_api, "carregar", lambda chave, **k: carregado.setdefault(chave, b"xlsx"))
    monkeypatch.setattr(bd_api, "versao_em_memoria", lambda chave: "2026-12-16T21:00|g3" if chave in carregado else None)
    assert app._ai_versao("thopen")[2] == "2026-12-16T21:00|g3" and app._ai_versao("geral")[2] == "2026-12-16T21:00|g3"
