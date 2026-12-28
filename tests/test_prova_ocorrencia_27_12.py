# -*- coding: utf-8 -*-
"""O gráfico pronto de cada ocorrência (27/12/2026, `prova_ocorrencia.py`).

Levi: "poderia ser que quando a ocorrência fosse registrada, tivesse um motor ali processando esses dados, para que quando
a pessoa fosse averiguar, já carregasse como é que ficou o gráfico". Aqui: o que se guarda de cada ocorrência (o que caiu e
a referência) e o arquivo por usina e mês. Os ganchos no `app.py` e a rota estão em `test_prova_ganchos_27_12.py`."""
import gzip
import json
import os
import random
import sys
from datetime import datetime, timedelta

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "plataforma"))
import falhas                                                        # noqa: E402
import prova_ocorrencia as P                                         # noqa: E402

DIA, ONTEM = "2026-12-27", "2026-12-26"


def hhmm(m):
    return f"{m // 60:02d}:{m % 60:02d}"


def sino(m, pico):
    """A curva de um dia limpo, das 06:00 às 18:00."""
    return 0.0 if not 360 < m < 1080 else pico * (1 - ((m - 720) / 360) ** 2)


def string(pico=10.0, cai=None, volta=None, passo=5):
    return [(hhmm(m), 0.0 if cai is not None and m >= cai and (volta is None or m < volta) else sino(m, pico)) for m in range(300, 1140, passo)]


def bl(h, m=0):
    return (h * 60 + m - 300) // 5


# ── os blocos ──
def test_o_bloco_e_a_media_dos_5_minutos_e_fora_da_janela_nao_entra():
    s = P.blocos([("05:00", 2), ("05:04", 4), ("05:05", 9), ("04:59", 50), ("19:00", 50), ("18:59", 7)])
    assert len(s) == P.N == 168 and s[0] == 3 and s[1] == 9 and s[167] == 7
    assert [k for k, v in enumerate(s) if v is not None] == [0, 1, 167]


def test_a_hora_chega_em_todo_formato_das_fontes():
    for t in ("10:00", "2026-12-27T10:00:00", "2026-12-27 10:00", "2026-12-27T10:00:00Z", datetime(2026, 12, 27, 10, 0), 600):
        assert P.blocos([(t, 5)])[bl(10)] == 5, t


def test_o_que_nao_e_leitura_vira_buraco_e_nunca_zero():
    s = P.blocos([("08:00", None), ("08:05", float("nan")), ("08:10", "x"), ("08:15", True), ("08:20", float("inf")), ("", 3), (None, 3)])
    assert s == [None] * 168


def test_buraco_de_ate_15_minutos_segue_reto_e_maior_fica_buraco():
    s = P.blocos([("08:00", 10), ("08:20", 18), ("09:00", 20)])
    assert s[bl(8):bl(8, 25)] == [10, 12, 14, 16, 18]
    assert all(v is None for v in s[bl(8, 25):bl(9)])
    assert s[bl(9)] == 20


# ── as strings ──
def curvas(n=8, inv=("Inversor 1.1", "Inversor 1.2"), **cai):
    """`cai` = {"1.1/3": (cai, volta)}."""
    c = {i: {f"ST {k:02d}": string(10 + k / 10) for k in range(1, n + 1)} for i in inv}
    for k, (a, b) in cai.items():
        i, s = k.split("/")
        c["Inversor " + i][f"ST {int(s):02d}"] = string(10 + int(s) / 10, a, b)
    return c


def regua(c):
    return falhas.avaliar_dia(c, zero=0.1, piso_inv=1.0)["mortas"]


def test_a_string_que_caiu_sai_com_a_mediana_das_outras_do_inversor():
    c = curvas(**{"1.1/3": (600, None)})
    m = regua(c)
    assert [(x["inversor"], x["string"], x["saiu"]) for x in m] == [("Inversor 1.1", "ST 03", "10:00")]
    x = P.strings(c, m)
    assert list(x["inv"]) == ["Inversor 1.1"]                                # só o inversor da que caiu
    i = x["inv"]["Inversor 1.1"]
    assert list(i["st"]) == ["ST 03"] and i["n"] == 7 and not i.get("o")
    assert i["st"]["ST 03"][bl(9, 55)] > 5 and i["st"]["ST 03"][bl(10)] == 0
    viva = P.blocos(c["Inversor 1.1"]["ST 05"])[bl(12)]                      # a do meio das sete vivas (1, 2, 4, 5, 6, 7, 8)
    assert abs(i["r"][bl(12)] - viva) < 0.06
    assert x["fim"] == [["Inversor 1.1", "ST 03"]] and x["un"] == "A"


def test_a_referencia_nao_leva_a_morta_nem_a_fraca():
    c = curvas(n=12, **{"1.1/1": (600, None), "1.1/2": (610, None)})
    c["Inversor 1.1"]["ST 12"] = string(2.0)                                 # meia sombra: viva, e não serve de régua
    i = P.strings(c, regua(c))["inv"]["Inversor 1.1"]
    assert i["n"] == 9 and set(i["st"]) == {"ST 01", "ST 02"}


def test_inversor_com_poucas_vivas_se_compara_com_os_outros_inversores():
    # Paranaíba, 1.4: 20 das 24 strings caíram juntas às 12:00; as 4 que sobraram não dizem o que o inversor deveria fazer
    c = curvas(n=24, **{f"1.1/{k}": (720, None) for k in range(1, 21)})
    i = P.strings(c, regua(c))["inv"]["Inversor 1.1"]
    assert i["o"] == 1 and len(i["st"]) == 20 and i["n"] >= 20
    assert i["r"][bl(14)] > 6


def test_sem_nenhuma_viva_nao_inventa_referencia():
    c = curvas(n=4, inv=("Inversor 1.1",), **{"1.1/1": (600, None), "1.1/2": (600, None)})
    m = regua(c)
    for s in ("ST 03", "ST 04"):
        c["Inversor 1.1"][s] = [(h, 0.0) for h, _v in string()]
    i = P.strings(c, m)["inv"]["Inversor 1.1"]
    assert i["r"] is None and i["n"] == 0


def test_a_que_segue_morta_de_ontem_nao_se_guarda_de_novo():
    # a mesma emenda do mês (`falhas_job.continua_morta`): terminou ontem morta e amanheceu morta
    c = curvas(**{"1.1/3": (0, None), "1.2/5": (600, None)})
    m = regua(c)
    x = P.strings(c, m, ontem=[["Inversor 1.1", "ST 03"]])
    assert list(x["inv"]) == ["Inversor 1.2"]
    assert sorted(x["fim"]) == [["Inversor 1.1", "ST 03"], ["Inversor 1.2", "ST 05"]]
    assert set(P.strings(c, m)["inv"]) == {"Inversor 1.1", "Inversor 1.2"}   # sem notícia de ontem, guarda
    # a que voltou e caiu de novo é outra queda, mesmo tendo terminado ontem morta
    c = curvas(**{"1.1/3": (600, None)})
    assert "Inversor 1.1" in P.strings(c, regua(c), ontem=[["Inversor 1.1", "ST 03"]])["inv"]


def test_a_que_amanheceu_morta_voltou_e_caiu_de_novo_no_mesmo_dia_se_guarda():
    """Rodrigues 1, dezembro/2026: a parada que vem da véspera volta às 10:00 e cai às 13:00. A das 13:00 é outra ocorrência, e abria com o
    gráfico e a hora da véspera."""
    c = curvas(**{"1.2/3": (0, 600)})
    c["Inversor 1.2"]["ST 03"] = [(t, 0.0 if t >= "13:00" else v) for t, v in c["Inversor 1.2"]["ST 03"]]
    m, = regua(c)
    assert len(m["trechos"]) == 2 and m["saiu"] <= "07:30"
    x = P.strings(c, [m], ontem=[["Inversor 1.2", "ST 03"]])
    s = x["inv"]["Inversor 1.2"]["st"]["ST 03"]
    assert s[bl(11)] > 5 and s[bl(14)] == 0


def test_a_que_voltou_antes_do_fim_nao_segue_para_amanha():
    c = curvas(**{"1.1/3": (600, 840)})
    x = P.strings(c, regua(c))
    assert x["fim"] == [] and x["inv"]["Inversor 1.1"]["st"]["ST 03"][bl(14, 30)] > 5


def test_dia_sem_string_morta_nao_tem_o_que_guardar():
    assert P.strings(curvas(), []) is None
    assert P.strings({}, []) is None


def test_a_mortas_de_inversor_que_nao_esta_na_curva_nao_derruba():
    c = curvas(**{"1.1/3": (600, None)})
    m = regua(c) + [{"inversor": "Inversor 9", "string": "ST 01", "saiu": "08:00", "voltou": None}]
    assert list(P.strings(c, m)["inv"]) == ["Inversor 1.1"]


def test_a_curva_de_15_em_15_minutos_em_watts():
    c = {i: {f"{k}.1": string(400 + k, passo=15) for k in range(1, 9)} for i in ("Inversor 1.1", "Inversor 1.2")}
    c["Inversor 1.1"]["3.1"] = string(403, 600, None, passo=15)
    m = falhas.avaliar_dia(c, zero=5, piso_inv=30, passo=15)["mortas"]
    i = P.strings(c, m, un="W")
    assert i["un"] == "W"
    s = i["inv"]["Inversor 1.1"]["st"]["3.1"]
    assert all(v is not None for v in s[bl(7):bl(17)]) and all(v is None or v == int(v) for v in s)


# ── os trackers ──
def tracker(trava=None, volta=None, passo=5):
    a = lambda m: max(-55.0, min(55.0, (m - 720) / 300 * 55))                # noqa: E731
    return [{"x": f"2026-12-27T{hhmm(m)}:00", "y": a(trava) if trava is not None and m >= trava and (volta is None or m < volta) else a(m)}
            for m in range(360, 1080, passo)]


def test_o_tracker_parado_se_compara_com_os_que_giraram():
    c = {f"TRK{k}": tracker() for k in range(1, 11)}
    c["TRK3"] = tracker(600)
    x = P.trackers(c, {"TRK3": ["10:00"]})
    assert set(x["tr"]) == {"TRK3"} and x["n"] == 9 and not x.get("alvo")
    assert x["tr"]["TRK3"][bl(16)] == -22 and x["r"][bl(16)] == 44           # inteiro: grau não precisa de casa
    assert x["fim"] == ["TRK3"]


def test_com_o_alvo_da_fonte_a_referencia_e_ele():
    c = {f"TRK{k}": tracker(600) for k in range(1, 5)}                       # a frota inteira parou
    alvo = [(f"2026-12-27T{hhmm(m)}:00", (m - 720) / 300 * 55) for m in range(480, 960, 5)]
    x = P.trackers(c, {k: ["10:00"] for k in c}, alvos=[alvo, [], None])
    assert x["alvo"] == 1 and x["r"][bl(15)] == 33 and len(x["tr"]) == 4
    assert P.trackers(c, {k: ["10:00"] for k in c})["r"] is None             # sem alvo e sem ninguém girando
    assert P.trackers(c, {k: ["10:00"] for k in c}, alvos=[alvo[:10]])["r"] is None      # meia dúzia de pontos não é alvo
    assert P.trackers(c, {k: ["10:00"] for k in c}, alvos=[[(t, 0) for t, _v in alvo]])["r"] is None      # nem o zero o dia todo


def test_leitura_podre_de_angulo_nao_entra():
    c = {f"TRK{k}": tracker() for k in range(1, 6)}
    c["TRK1"] = tracker(600)
    c["TRK1"][60] = {"x": c["TRK1"][60]["x"], "y": 8e11}
    x = P.trackers(c, {"TRK1": ["10:00"]})
    assert max(abs(v) for v in x["tr"]["TRK1"] if v is not None) <= 90


def test_meia_duzia_girando_nao_e_referencia():
    """Tanabi 1, 27/12/2026: 44 dos 65 trackers parados e, dos outros, só 5 passavam dos 30°: um salto de 0° a 31° às 07:15. Os dez gráficos
    da usina se comparavam com essa reta."""
    c = {f"TRK{k}": tracker(0 if k <= 16 else None) for k in range(1, 21)}
    x = P.trackers(c, {f"TRK{k}": [] for k in range(1, 17)})
    assert x["r"] is None and x["n"] == 0 and len(x["tr"]) == 16
    c["TRK16"] = tracker()
    assert P.trackers(c, {f"TRK{k}": [] for k in range(1, 16)})["n"] == 5    # um quarto da frota


def test_o_tracker_que_segue_parado_de_ontem_nao_se_guarda_de_novo():
    c = {f"TRK{k}": tracker() for k in range(1, 8)}
    c["TRK1"], c["TRK2"] = tracker(0), tracker(660)
    x = P.trackers(c, {"TRK1": ["06:40"], "TRK2": ["11:00"]}, ontem=["TRK1", "TRK2"])
    assert set(x["tr"]) == {"TRK2"} and x["fim"] == ["TRK1", "TRK2"]          # depois das 09:00 é parada nova
    assert P.trackers(c, {"TRK1": []}, ontem=["TRK1"]) == {"fim": ["TRK1"]}   # o parado sem hora vem de ontem
    assert set(P.trackers(c, {"TRK1": []})["tr"]) == {"TRK1"}
    assert P.trackers(c, {}) is None


# ── as quedas: o dia da usina que teve inversor em zero ──
def dia_usina(n=6, zera=None, usina=None, pico=100.0, ate=168):
    """{id: {nome, kw}} no formato do `curva_dia`; `zera` = {k: (de, até)} em minutos; `usina` = (de, até)."""
    inv = {}
    for k in range(1, n + 1):
        kw = [round(sino(300 + 5 * b, pico), 1) for b in range(ate)] + [None] * (168 - ate)
        for a, z in [(zera or {}).get(k, (0, 0)), usina or (0, 0)]:
            for b in range(max(0, (a - 300) // 5), max(0, min(ate, (z - 300) // 5))):
                kw[b] = 0.0
        inv[str(k)] = {"nome": f"Inversor 1.{k}", "kw": kw}
    return {"dia": DIA, "fonte": "pv", "pid": "7", "ini": 300, "passo": 5, "n": 168, "lido": "19:00", "inv": inv}


SOL = {"ini": 300, "poa": [round(sino(300 + 5 * b, 1000)) for b in range(168)], "ghi": [None] * 168}


def test_dia_normal_nao_se_guarda():
    assert P.quedas(dia_usina(), SOL) is None
    assert P.quedas(dia_usina(ate=60), SOL) is None                           # no meio do dia
    assert P.quedas({"inv": {}}, SOL) is None and P.quedas(None, SOL) is None


def test_inversor_que_zerou_com_os_outros_gerando_guarda_o_dia_da_usina():
    x = P.quedas(dia_usina(zera={2: (600, 660)}), SOL)
    assert [i["nome"] for i in x["inv"]] == [f"Inversor 1.{k}" for k in range(1, 7)]
    assert x["inv"][1]["kw"][bl(10)] == 0 and x["inv"][0]["kw"][bl(12)] == 100
    assert x["c5"] == SOL
    assert P.quedas(dia_usina(zera={2: (600, 610)}), SOL) is None             # 10 min não é parada (a régua da ficha: 15)
    assert P.quedas(dia_usina(zera={2: (600, 660)}), None)["c5"] is None


def test_a_usina_inteira_em_zero_vale_de_5_minutos():
    assert P.quedas(dia_usina(usina=(600, 605)), SOL)
    assert P.quedas(dia_usina(usina=(600, 605)), None)                        # sem estação, de dia


def test_a_queda_de_mais_da_metade_dos_inversores_tambem_se_guarda():
    """Uma cabine fora: com 3 ou 4 dos 6 em zero a mediana dos outros também é zero, e 4 de 6 não chega aos 80% da usina inteira. A linha
    que a tela mostrou de dia sumia à meia-noite."""
    for quem in (1, 2, 3), (1, 2, 3, 4):
        z = {k: (600, 720) for k in quem}
        assert P.quedas(dia_usina(zera=z), SOL) and P.quedas(dia_usina(zera=z), None), quem
    assert P.quedas(dia_usina(zera={k: (600, 610) for k in (1, 2, 3, 4)}), SOL) is None              # 10 min não é parada
    assert P.quedas(dia_usina(zera={k: (300, 420) for k in (1, 2, 3, 4)}), SOL) is None              # quem só acordou às 07:00


def test_a_parada_do_fim_da_tarde_se_guarda_se_a_estacao_le_sol():
    """No verão há sol até quase as 19:00, e o corte às 17:00 deixava duas horas de fora."""
    assert P.quedas(dia_usina(usina=(1030, 1060)), SOL)                       # 17:10, com 258 W/m²
    assert P.quedas(dia_usina(usina=(1030, 1060)), None) is None              # sem estação ninguém sabe se era sol (a régua da tela)
    assert P.quedas(dia_usina(), dict(SOL, poa=[None if b % 6 else v for b, v in enumerate(SOL["poa"])])) is None      # estação de 30 em 30 min


def test_quem_ficou_o_dia_todo_em_zero_tambem_se_guarda():
    """Castelo do Piauí e Aparecida do Taboado 2, 27/12/2026: paradas há dias e sem queda aberta no COS. Sem esses dias a parada longa saía em
    duas linhas (a do dia em que caiu e a de hoje), e a linha de quem amanheceu parado sumia à meia-noite."""
    x = P.quedas(dia_usina(zera={2: (300, 1140)}), SOL)
    assert set(x["inv"][1]["kw"]) == {0} and x["inv"][0]["kw"][bl(12)] == 100
    zero = dia_usina(usina=(300, 1140))
    assert P.quedas(zero, SOL)["c5"] == SOL and P.quedas(zero, None)          # a usina inteira, com a estação e sem ela
    assert P.quedas(zero, dict(SOL, poa=[0] * 168))                           # a estação que não leu nada não prova que estava escuro


def test_a_usina_que_o_cos_disse_que_caiu_se_guarda_sempre():
    assert P.quedas(dia_usina(), SOL, sempre=True)
    assert P.quedas({"inv": {"1": {"nome": "a", "kw": [None] * 168}}}, SOL, sempre=True) is None      # sem leitura não há o que mostrar


def test_o_que_se_guarda_e_a_leitura_crua():
    """Aparecida 3, 27/12/2026: uma nuvem levou o inversor 1 a 1,3, 0,9 e 2,1 kW e o arquivo guardava 1, 1 e 2: no dia seguinte a tela via uma
    queda que não houve. E o buraco da fonte de 15 em 15 min, já preenchido, adiantava a volta em 5 a 10 min."""
    d = dia_usina(pico=250, zera={2: (600, 660)})
    d["inv"]["1"]["kw"][bl(14, 55):bl(15, 10)] = [1.3, .9, 2.1]
    kw = P.quedas(d, SOL)["inv"][0]["kw"]
    assert kw[bl(14, 55):bl(15, 10)] == [1.3, .9, 2.1] and kw[bl(13)] == 243 and isinstance(kw[bl(13)], int)
    for i in d["inv"].values():
        i["kw"] = [None if b % 3 else v for b, v in enumerate(i["kw"])]
    kw = P.quedas(d, SOL)["inv"][1]["kw"]
    assert kw[bl(10, 45):bl(11, 15)] == [0, None, None, 243, None, None]


def test_as_horas_do_registrador_em_outro_fuso_vao_junto():
    d = dia_usina(zera={2: (600, 660)})
    d["relogio_h"] = 1
    assert P.quedas(d, SOL)["relogio_h"] == 1
    assert "relogio_h" not in P.quedas(dia_usina(zera={2: (600, 660)}), SOL)


# ── o arquivo da usina no mês ──
def le(pasta, pid="7", mes="2026-12", **k):
    return [json.loads(x) for x in P.linhas(str(pasta), pid, mes, **k)]


def test_guarda_uma_linha_por_dia_parte_e_fonte_e_troca_so_a_dela(tmp_path):
    p = str(tmp_path)
    assert P.guarda(p, "7", DIA, "s", "pv", {"fim": [["a", "1"]]})
    assert P.guarda(p, "7", DIA, "s", "pvsb", {"fim": [["b", "1"]]})          # a mesma usina pela String Box
    assert P.guarda(p, "7", DIA, "t", "pv", {"fim": ["TRK1"]})
    assert P.guarda(p, "7", ONTEM, "s", "pv", {"fim": []})
    assert P.guarda(p, "7", DIA, "s", "pv", {"fim": [["a", "2"]]})
    ls = le(tmp_path)
    assert [(x["d"], x["p"], x["f"]) for x in ls] == [(ONTEM, "s", "pv"), (DIA, "s", "pv"), (DIA, "s", "pvsb"), (DIA, "t", "pv")]
    assert ls[1]["x"] == {"fim": [["a", "2"]]}
    assert P.guarda(p, "7", DIA, "s", "pv", {"fim": [["a", "2"]]}) is False   # nada mudou: não regrava
    assert [x["d"] for x in le(tmp_path, dias={ONTEM})] == [ONTEM]
    assert [x["p"] for x in le(tmp_path, partes="t")] == ["t"]


def test_sem_nada_a_guardar_tira_a_linha_que_havia(tmp_path):
    p = str(tmp_path)
    assert P.guarda(p, "7", DIA, "s", "pv", None) is False
    assert not os.path.exists(P.arquivo(p, "7", "2026-12"))                    # não cria arquivo à toa
    P.guarda(p, "7", DIA, "s", "pv", {"fim": []})
    P.guarda(p, "7", DIA, "t", "pv", {"fim": []})
    assert P.guarda(p, "7", DIA, "s", "pv", None)
    assert [x["p"] for x in le(tmp_path)] == ["t"]


def test_o_dia_de_ontem_diz_quem_terminou_parado(tmp_path):
    p = str(tmp_path)
    P.guarda(p, "7", "2026-12-31", "s", "pv", {"fim": [["Inversor 1.1", "ST 03"]]})
    assert P.fim_de_ontem(p, "7", "2027-01-01", "s", "pv") == [["Inversor 1.1", "ST 03"]]      # virou o mês e o ano
    assert P.fim_de_ontem(p, "7", "2027-01-02", "s", "pv") is None             # ninguém leu ontem: não se sabe
    assert P.fim_de_ontem(p, "7", "2027-01-01", "t", "pv") is None


def test_a_usina_de_qualquer_nome_cabe_num_arquivo_so_dela(tmp_path):
    nomes = ["MAB100", "a b", "a/b", "../../x", "18745224", "Santo Antônio", "", "x" * 300]
    arqs = {P.arquivo(str(tmp_path), n, "2026-12") for n in nomes}
    assert len(arqs) == len(nomes)
    assert all(os.path.dirname(a) == os.path.join(str(tmp_path), "2026-12") for a in arqs)
    with pytest.raises(ValueError):
        P.arquivo(str(tmp_path), "7", "../2026")


def test_arquivo_estragado_ou_ausente_nao_derruba(tmp_path):
    assert le(tmp_path) == []
    a = P.arquivo(str(tmp_path), "7", "2026-12")
    os.makedirs(os.path.dirname(a))
    for lixo in (b"", b"nada disso", gzip.compress(b"{\"d\":\"2026")[:-6]):
        with open(a, "wb") as f:
            f.write(lixo)
        assert le(tmp_path) == []
        assert P.fim_de_ontem(str(tmp_path), "7", DIA, "s", "pv") is None
        assert P.guarda(str(tmp_path), "7", DIA, "s", "pv", {"fim": []})        # recomeça
        assert len(le(tmp_path)) == 1


def test_o_disco_que_nao_abriu_nao_apaga_o_mes(tmp_path, monkeypatch):
    """O antivírus segura o arquivo por um instante: tomado por vazio, a gravação trocaria o mês inteiro por um dia."""
    p = str(tmp_path)
    P.guarda(p, "7", ONTEM, "s", "pv", {"fim": []})
    antes = open(P.arquivo(p, "7", "2026-12"), "rb").read()
    abre = gzip.open

    def nega(arq, modo="rb", *a, **k):
        if "r" in modo:
            raise PermissionError("preso")
        return abre(arq, modo, *a, **k)
    monkeypatch.setattr(P.gzip, "open", nega)
    with pytest.raises(OSError):
        P.guarda(p, "7", DIA, "s", "pv", {"fim": []})
    monkeypatch.undo()
    assert open(P.arquivo(p, "7", "2026-12"), "rb").read() == antes


def test_a_troca_e_atomica_e_nao_deixa_sobra(tmp_path):
    p = str(tmp_path)
    P.guarda(p, "7", ONTEM, "s", "pv", {"fim": []})

    def cai(_de, _para):
        raise OSError("disco cheio")
    with pytest.raises(OSError):
        P.guarda(p, "7", DIA, "s", "pv", {"fim": []}, troca=cai)
    assert [x["d"] for x in le(tmp_path)] == [ONTEM]
    assert os.listdir(os.path.join(p, "2026-12")) == [os.path.basename(P.arquivo(p, "7", "2026-12"))]


def test_varias_threads_na_mesma_usina_nao_perdem_linha(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    p = str(tmp_path)
    dias = [(datetime(2026, 12, 1) + timedelta(days=k)).strftime("%Y-%m-%d") for k in range(20)]
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(lambda t: P.guarda(p, "7", t[0], t[1], "pv", {"fim": []}), [(d, x) for d in dias for x in "st"]))
    assert len(le(tmp_path)) == 40


def test_guarda_treze_meses(tmp_path):
    p = str(tmp_path)
    for mes in ("2025-10", "2025-11", "2025-12", "2026-12"):
        P.guarda(p, "7", mes + "-05", "s", "pv", {"fim": []})
    os.makedirs(os.path.join(p, "outra-coisa"))
    assert P.poda(p, "2026-12") == ["2025-10"]
    assert sorted(os.listdir(p)) == ["2025-11", "2025-12", "2026-12", "outra-coisa"]
    assert P.poda(str(tmp_path / "nao-existe"), "2026-12") == []


def test_o_tamanho_de_uma_comparacao(tmp_path):
    """~1 KB por inversor-dia e bem menos por tracker: com 769 inversores-dia e 4.905 trackers em dezembro/2026, ~1 a 2 MB por mês."""
    rnd = random.Random(7)
    ruido = lambda s: [(t, round(v * rnd.uniform(.97, 1.03), 2)) for t, v in s]      # noqa: E731
    c = {i: {f"ST {k:02d}": ruido(string(10 + k / 10)) for k in range(1, 21)} for i in ("Inversor 1.1", "Inversor 1.2")}
    c["Inversor 1.1"]["ST 03"] = ruido(string(10, 600))
    P.guarda(str(tmp_path), "7", DIA, "s", "pv", P.strings(c, regua(c)))
    assert os.path.getsize(P.arquivo(str(tmp_path), "7", "2026-12")) < 1600
