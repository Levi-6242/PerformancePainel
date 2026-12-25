# -*- coding: utf-8 -*-
"""O Mural da Sala de controle (Levi, 22/12/2026: "quero um mural de ocorrências na parte de Sala de controle para eu poder
analisar todas as perdas"; "pega os desligamentos das ocorrências mesmo"; "quero poder filtrar os tipos de perda").

O que estes testes seguram: o desligamento sai em energia (kWp x rendimento x sol coberto), nunca em potência x horas; a
usina não perde mais que o dia dela; o tracker e a string não contam de novo o que já estava desligado; o rendimento é o da
própria usina com 5 dias sem parada, senão o da frota; toda usina vale pelas ocorrências do COS e a OS sem ocorrência fica
listada à parte; a Disponibilidade segue igual; o Mural se refaz quando uma fonte muda e não antes de 10 min. Dados
fictícios."""
import json
import os
from datetime import datetime

import pytest

import app
import disponibilidade as dm
import mural_perdas as mp

DIAS = [f"2026-12-{i:02d}" for i in range(1, 11)]


def cos(diario=None, oss=None, usinas=None, fora=()):
    return {"periodo": {"ini": "2026-12-01T00:00:00", "fim": "2026-12-11T00:00:00"}, "fora": list(fora),
            "usinas": usinas or {"Alfa": ["Thopen", 1000.0, [6, 18]], "Beta": ["2C", 500.0, [6, 18]]},
            "diario": diario or {}, "oss": oss or []}


def os_cos(folio=7, tipos=("desligamento de usina",), rotulo="Usina inteira", **k):
    return dict({"folio": folio, "tipos": list(tipos), "ini": "2026-12-03T06:00:00", "fim": "2026-12-03T18:00:00",
                 "aberta": False, "cos": ["R-1"], "escopo": [["Alfa", rotulo]]}, **k)


def parada(trechos="06:00-18:00", h=12.0, folio=7):
    return {"folio": folio, "h": h, "trechos": trechos}


def pacote(trackers=(), strings=(), **k):
    return dict({"mes": "2026-12", "trackers": {"rows": list(trackers)}, "strings": {"rows": list(strings)}}, **k)


def tracker(dias, usina="Alfa", nome="TRK1", pid="10", **k):
    return dict({"fonte": "pv", "plant_id": pid, "cliente": "Thopen", "usina": usina, "tracker": nome, "flags": [],
                 "inicio": "2026-12-03 08:00", "fim": "", "estado": "em_aberto", "dias": dias}, **k)


def string(dia, kwh=10.0, usina="Alfa", inv="inversor 4.2", **k):
    return dict({"fonte": "pv", "plant_id": "10", "cliente": "Thopen", "usina": usina, "inversor": inv, "dia": dia,
                 "strings": "ST 01, ST 02", "qtd": 2, "perda_kwh": kwh, "janela": "06:00-18:00", "flags": []}, **k)


def rend(y=5.0, usinas=("Alfa",), dias=DIAS):
    return {u: {d: y for d in dias} for u in usinas}


def soma(m, cat=None):
    return sum(f[2] for f in m["f"] if cat is None or m["occ"][f[0]][0] == cat)


# ── a energia do desligamento ──
def test_usina_parada_o_dia_todo_perde_kwp_vezes_rendimento_e_nao_kwp_vezes_12_horas():
    m = mp.montar(pacote(), None, cos({"Alfa": {"2026-12-03": {"h_eq": 12, "os": [parada()]}}}, [os_cos()]), rend())
    assert soma(m) == 5000.0                              # 1.000 kWp x 5 kWh/kWp; a Disponibilidade diria 12.000
    (o,) = m["occ"]
    assert (m["sub"][o[11]], o[2], o[6], o[12]) == ([0, "Desligamento de usina"], "Usina inteira", 7, ["R-1"])


def test_o_sol_do_meio_dia_pesa_mais_que_o_da_manha():
    assert mp.sol(6, 18) == pytest.approx(1.0) and mp.sol(6, 12) == pytest.approx(0.5)
    assert mp.sol(11, 13) > 3 * mp.sol(6, 8)
    assert mp.sol(20, 23) == 0.0 and mp.sol(None, 12) == 0.0


def test_parte_da_usina_parada_perde_so_a_parte_dela():
    m = mp.montar(pacote(), None, cos({"Alfa": {"2026-12-03": {"h_eq": 3, "os": [parada(h=3.0)]}}},
                                      [os_cos(tipos=["desligamento de inversor"], rotulo="Inversor 1.1")]), rend())
    assert soma(m) == 1250.0 and m["occ"][0][2] == "Inversor 1.1"        # 3 h equivalentes em 12 h = 25% da usina


def test_a_janela_da_thopen_e_o_dia_inteiro():
    """07:30 às 17:30: parada nessa janela inteira é 100% do dia, não os 97% que o cosseno das 06 às 18 h daria."""
    c = cos({"Alfa": {"2026-12-03": {"h_eq": 10, "os": [parada("07:30-17:30", 10.0)]}}}, [os_cos()],
            {"Alfa": ["Thopen", 1000.0, ["07:30", "17:30"]]})
    assert soma(mp.montar(pacote(), None, c, rend())) == pytest.approx(5000.0)


def test_duas_ocorrencias_no_mesmo_dia_nao_passam_do_que_a_usina_geraria():
    c = cos({"Alfa": {"2026-12-03": {"h_eq": 12, "os": [parada(folio=7), parada(folio=8)]}}}, [os_cos(7), os_cos(8)])
    m = mp.montar(pacote(), None, c, rend())
    assert soma(m) == 5000.0 and sorted(f[2] for f in m["f"]) == [2500.0, 2500.0]


# ── nada conta duas vezes ──
def test_tracker_string_e_desvio_nao_contam_com_a_usina_desligada():
    d = {"cols": ["dia", "usina", "fonte", "plant_id", "tracker", "classe", "kwh", "ini", "fim"],
         "rows": [["2026-12-03", "Alfa", "pv", "10", "TRK2", "severo", 40.0, "08:00", "09:00"],
                  ["2026-12-04", "Alfa", "pv", "10", "TRK2", "severo", 40.0, "08:00", "09:00"],
                  ["2026-12-04", "Alfa", "pv", "10", "TRK2", "leve", 99.0, "08:00", "09:00"]]}
    p = pacote([tracker([["2026-12-03", "06:00", "18:00", 12, 100.0], ["2026-12-04", "06:00", "18:00", 12, 100.0]])],
               [string("2026-12-03"), string("2026-12-04")])
    c = cos({"Alfa": {"2026-12-03": {"h_eq": 12, "os": [parada()]}}}, [os_cos()])
    m = mp.montar(p, d, c, rend())
    assert (soma(m, mp.TRACKER), soma(m, mp.STRING), soma(m, mp.DESVIO)) == (100.0, 10.0, 40.0)   # só o dia 4
    assert m["tirado"] == {"1": 100, "3": 10, "2": 40}


def test_usina_meio_desligada_desconta_metade_do_tracker():
    p = pacote([tracker([["2026-12-03", "06:00", "18:00", 12, 100.0]])])
    c = cos({"Alfa": {"2026-12-03": {"h_eq": 6, "os": [parada(h=6.0)]}}}, [os_cos()])
    assert soma(mp.montar(p, None, c, rend()), mp.TRACKER) == 50.0


# ── o rendimento ──
def test_rendimento_da_propria_usina_nos_dias_sem_parada():
    r = rend(6.0)
    r["Alfa"]["2026-12-03"] = 0.9                         # o dia da parada rende menos por causa dela: não entra
    r.update(rend(3.0, ("X1", "X2", "X3")))
    m = mp.montar(pacote(), None, cos({"Alfa": {"2026-12-03": {"h_eq": 12, "os": [parada()]}}}, [os_cos()]), r)
    assert soma(m) == 6000.0 and m["us"][0][3] == 6.0 and m["occ"][0][9] == 0


def test_sem_cinco_dias_proprios_vale_a_mediana_da_frota_e_a_tela_avisa():
    r = {**rend(3.0, ("X1", "X2", "X3")), **rend(6.0, dias=DIAS[4:8])}
    m = mp.montar(pacote(), None, cos({"Alfa": {"2026-12-03": {"h_eq": 12, "os": [parada()]}}}, [os_cos()]), r)
    assert soma(m) == 3000.0 and m["occ"][0][9] == 1                     # estimada: "≈" na tela


def test_rendimentos_da_geracao_descartam_medicao_quebrada():
    g = {"Alfa": {"kwp": 1000, "dias": {"a": 5000, "b": 0, "c": 20000, "d": None}}, "Beta": {"kwp": 0, "dias": {"a": 1}}}
    assert mp.rendimentos(g) == {"Alfa": {"a": 5.0}} and mp.rendimentos(None) == {}


# ── o que fica de fora e o que não se inventa ──
def test_sem_uma_das_fontes_nao_ha_mural():
    assert mp.montar(None, None, cos(), {}) is None and mp.montar(pacote(), None, None, {}) is None
    assert mp.montar(pacote(), None, cos(), {})["f"] == []


def test_hoje_nao_entra_e_cadastro_incompleto_nao_e_perda():
    p = pacote(strings=[string("2026-12-11"), string("2026-12-04", flags=["sem kWp"]),
                        string("2026-12-05", flags=["strings esperadas ausentes: 3"]), string("2026-12-06")])
    m = mp.montar(p, None, cos(), rend())
    assert m["dias"][-1] == "2026-12-10" and soma(m) == 10.0


def test_sal_energia_fica_fora_como_na_sala():
    p = pacote([tracker([["2026-12-03", "", "", 1, 9.0]], usina="Mar", cliente="Sal Energia")])
    assert mp.montar(p, None, cos(), rend())["occ"] == []


def test_strings_juntam_os_dias_seguidos_num_caso_por_inversor():
    p = pacote(strings=[string("2026-12-02"), string("2026-12-03"), string("2026-12-07")])
    m = mp.montar(p, None, cos(), rend())
    assert [(o[2], o[3], o[4]) for o in m["occ"]] == [("Inversor 4.2", "2026-12-02 06:00", "2026-12-03"),
                                                    ("Inversor 4.2", "2026-12-07 06:00", "2026-12-07")]
    assert m["occ"][0][12] == ["pv", "10"]                              # a tela acha a planta pela fonte e pelo id


def test_o_tracker_leva_a_planta_para_a_tela_separar_os_nomes_repetidos():
    dia = [["2026-12-03", "06:00", "18:00", 12, 5.0]]
    m = mp.montar(pacote([tracker(dia, pid="10"), tracker(dia, pid="11")]), None, cos(), rend())
    assert [o[12] for o in m["occ"]] == [["pv", "10"], ["pv", "11"]]


def test_os_sem_ocorrencia_e_usina_fora_do_cadastro_ficam_listadas():
    calc = {"periodo": {"ini": "2026-12-01", "fim": "2026-12-11"}, "usinas": [], "diario": {},
            "oss": [{"folio": -5, "excl": "COS sem de-para: X", "g1": "THPN-X100", "ini": "2026-12-01T08:00:00", "fim": None}]}
    d = mp.dias_do_cos(calc, [{"folio": 21493, "usinas": ["Araputanga"], "ini": "2026-12-05T16:29:00", "fim": None}])
    assert [(x["motivo"], x["os"], x["usina"]) for x in d["fora"]] == [
        ("OS sem ocorrência no COS", 21493, "Araputanga"), ("ocorrência de usina fora do cadastro", 0, "THPN-X100")]
    assert d["oss"] == []


# ── a conta da Disponibilidade com todas as usinas pelo COS ──
EQUIP = [{"cliente": c, "usina": u, "usina_fracttal": f"{c} - {u} - SP", "equipamento": "UFV", "pot_kwp": 1000.0, "n_inv": 2,
          "full_om": "Sim"} for c, u in (("Thopen", "Alfa"), ("OutraCo", "Gama"), ("Apolo", "Gravatá II"))]


def norm(**k):
    return dict({"registro": "A1", "os": "", "cliente": "OUTRACO", "usina_codigo": "OUT-GAM100", "usina_id": "22",
                 "equipamentos_codigos": "", "tipo_falha": "DESLIGAMENTO_USINA", "normalizada": "1", "hora_real": "1",
                 "inicio": "2026-12-10T09:00:00-03:00", "normalizado_em": "2026-12-10T15:00:00-03:00", "geracao_parou": "",
                 "protecoes": ""}, **k)


def conta(linhas, **k):
    return dm.calcular({}, EQUIP, datetime(2026, 12, 1), datetime(2026, 12, 21), agora=datetime(2026, 12, 21, 9),
                       normalizacoes=linhas, usinas_por_id={11: ["Alfa"], 22: ["Gama"]}, **k)


def test_cos_todos_conta_a_usina_de_qualquer_cliente_e_a_disponibilidade_segue_so_com_a_thopen():
    assert conta([norm()])["diario"].get("Gama", {}).get("2026-12-10", {}).get("h_eq", 0) == 0
    assert conta([norm()], cos_todos=True)["diario"]["Gama"]["2026-12-10"]["h_eq"] == pytest.approx(6.0)


def test_ocorrencia_sem_ligacao_entra_pelo_codigo_do_cadastro():
    n = norm(usina_id="", usina_codigo="APOL-GVT200", cliente="APOLO")
    r = conta([n], cos_todos=True)
    assert [o["excl"][:15] for o in r["oss"]] == ["COS sem de-para"]
    r = conta([n], cos_todos=True, usinas_por_codigo={"GVT200": ["Gravatá II"]})
    assert r["diario"]["Gravatá II"]["2026-12-10"]["h_eq"] == pytest.approx(6.0)


# ── o worker e a rota ──
@pytest.fixture
def pasta(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "_p_cache", lambda n: str(tmp_path / n))
    monkeypatch.setattr(app, "_falhas_meses", lambda *a, **k: ["2026-12"])
    monkeypatch.setattr(app, "_mural_marca", {})
    monkeypatch.setattr(app, "_mural_mem", {})
    return tmp_path


def _toca(arq, s):
    os.utime(arq, (s, s))


def test_o_mural_se_refaz_quando_uma_fonte_muda_e_nao_antes_de_10_min(pasta, monkeypatch):
    agora = [1_800_000_000.0]
    monkeypatch.setattr(app.time, "time", lambda: agora[0])
    assert app._mural_em_dia() == [] and app._mural_bytes("2026-12") is None          # sem as fontes, nada
    app._falhas_gravar(app._falhas_arquivo("2026-12"), pacote(gerado_em="t1"))
    app._falhas_gravar(app._mural_cos_arquivo("2026-12"), cos())
    assert app._mural_em_dia() == ["2026-12"]
    j = json.loads(app._mural_bytes("2026-12"))
    assert j["pronto"] is True and j["gerado_em"] == "t1" and j["meses"] == ["2026-12"]
    assert app._mural_em_dia() == []                                                  # nada mudou
    _toca(app._falhas_arquivo("2026-12"), 1_800_000_050)
    assert app._mural_em_dia() == []                                                  # mudou, mas há menos de 10 min
    agora[0] += app.MURAL_MIN_S + 1
    assert app._mural_em_dia() == ["2026-12"]


def test_desligamentos_do_mes_gravados_com_a_os_sem_ocorrencia(pasta):
    meses = [("2026-12", datetime(2026, 12, 1), datetime(2026, 12, 21))]
    dados = {"meses": {"2026-12": {"oss": [
        {"folio": 1, "cos": [], "excl": "", "usinas": ["Gama"], "ini": "2026-12-05T10:00:00", "fim": None},
        {"folio": 2, "cos": [], "excl": "fora", "usinas": ["Gama"]}, {"folio": 3, "cos": [{"registro": "A1"}]},
        {"folio": 4}]}}}                                   # sem a chave = a ligação não rodou: não diz que falta
    app._mural_cos_gravar(dados, meses, EQUIP, {}, [norm()], {22: ["Gama"]})
    c = app._falhas_ler(app._mural_cos_arquivo("2026-12"))
    assert [x["os"] for x in c["fora"]] == [1] and c["diario"]["Gama"]["2026-12-10"]["os"]


def test_rota_do_mural(pasta, monkeypatch):
    f = app.app.view_functions["api_painel_falhas_mural"]
    with app.app.test_request_context("/api/painel/falhas/mural?mes=2026-12"):
        assert f().get_json() == {"pronto": False, "mes": "2026-12", "meses": []}
    with app.app.test_request_context("/api/painel/falhas/mural?mes=../x"):
        assert f()[1] == 400
    app._falhas_gravar(app._mural_arquivo("2026-12"), {"pronto": True, "mes": "2026-12"})
    with app.app.test_request_context("/api/painel/falhas/mural?mes=2026-12"):
        assert f().get_json()["pronto"] is True


def test_a_aba_entra_na_sala_com_o_filtro_de_tipo_digitavel():
    with app.app.test_request_context("/painel/sala-de-controle"):
        h = app.render_template("sala_controle.html")
    assert h.count('data-vg="mu"') == 1 and h.count("const MURAL = ") == 1 and h.rstrip().endswith("</html>")
    assert "Tipo de perda (digite)" in h and "<datalist" not in h[h.index("const MURAL"):h.index("const DIAR = ")]
    assert "{%" not in h[h.index("O MURAL DA SALA"):]
