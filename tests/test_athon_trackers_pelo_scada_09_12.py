# -*- coding: utf-8 -*-
"""Os trackers da Athon que o scadaGridco serve saem do scadaGridco, e a SunOp fica de reserva (09/12/2026).

Caso: a curva de tracker é o maior gasto da cota da SunOp, e o supervisório da Grid já lê os trackers da CPP100 e da
SMP100 (Levi, 09/12/2026: "a maioria agora está sendo pelo SCADA da Grid (...) muita coisa dessa a gente pode tirar", e
"faz"). O tracker N de lá é o TRK_N da SunOp, conferido nos travados das duas usinas no dia. A curva entra no MESMO cache
(`trk_hist`), nos pathnames da SunOp: a régua, os tickets e o "parado desde" não mudam de chave. Sem rede."""
import time
from datetime import datetime, timedelta

import pytest

import app
import scadagridco as sg

AGORA = datetime(2026, 12, 9, 15, 7, 0)
DIA = "2026-12-09"
U = "AAA100"
N = 10
TRK = {f"TRK_{i}": {"atual": f"{U}.TRK_{i}.POSAT", "alvo": f"{U}.TRK_{i}.POSAL"} for i in range(1, N + 1)}


def _angulo(t):
    # de -50,4° às 06h a +49,6° às 18h: fora do 0,0 exato ao meio-dia, que o supervisório usa para o buraco de leitura
    return round(-50.4 + (t.hour * 60 + t.minute - 360) * 100 / 720, 2)


def _curvas(travado=3, sem=()):
    """O dia pelo supervisório: 5 em 5 min desde 00:05, mais o ponto do agora (15:07). O `travado` fica em 12°. À noite
    o tracker lê 0,3° e não 0,0: o 0,0 exato é buraco de leitura (10/12/2026), e o recolhido de verdade tem decimal."""
    tempos = [datetime(2026, 12, 9, 0, 5) + timedelta(minutes=5 * k) for k in range(181)] + [AGORA]
    tempos = [t for t in tempos if t <= AGORA]
    alvo = [(t, _angulo(t) if 6 <= t.hour < 18 else 0.3) for t in tempos]
    return {str(i): {"atual": [(t, 12.0 if i == travado else v) for t, v in alvo], "alvo": list(alvo)}
            for i in range(1, N + 1) if i not in sem}


def _agora(idade_s=20):
    """O agora de cada tracker, como o `_sg_trk_curvas_dia` o devolve: {equipamento: leitura}, lida há `idade_s`."""
    return {str(i): {"equip": str(i), "ts": time.time() - idade_s, "sem_comunicacao": False} for i in range(1, N + 1)}


@pytest.fixture
def athon(monkeypatch):
    e = {"sunop": [], "scada": [], "curvas": _curvas(), "erro": None, "cfg": {"id": "aaa_100", "usina": U, "trackers": "ordem"},
         "agora": _agora()}

    def sunop(paths, ini, fim, inst="gridco", period=None):
        e["sunop"].append(sorted({p.split(".")[0] for p in paths}))
        return {p: [(f"{DIA}T{h:02d}:00:00", 1.0) for h in range(6, 15)] for p in paths}

    def scada(fonte, cfg, dia):
        e["scada"].append((fonte, cfg["id"], dia))
        if e["erro"]:
            raise e["erro"]
        return e["curvas"], e["agora"]

    class _Parado(datetime):
        @classmethod
        def now(cls, tz=None):
            return AGORA

    meta = {U: {"trackers": TRK}, "BBB100": {"trackers": {"TRK_1": {"atual": "BBB100.TRK_1.POSAT", "alvo": "BBB100.TRK_1.POSAL"}}}}
    monkeypatch.setattr(app, "datetime", _Parado)
    monkeypatch.setattr(sg, "hoje", lambda: DIA)
    monkeypatch.setattr(app, "_sunop_meta", meta)
    monkeypatch.setattr(app, "_sunop_trk_hist", {})
    monkeypatch.setattr(app, "_athon_sg_estado", {})
    monkeypatch.setattr(app, "_sg_trk_sem_hist", {})
    monkeypatch.setattr(app, "_athon_sg_cfg", lambda p, inst="gridco": e["cfg"] if (p == U and inst == "gridco") else None)
    monkeypatch.setattr(app, "_sg_trk_curvas_dia", scada)
    monkeypatch.setattr(app, "_sunop_analog_history", sunop)
    monkeypatch.delenv("ATHON_SCADA_TRK", raising=False)
    return e


def test_a_curva_vem_do_scadagridco_no_formato_e_na_grade_da_sunop(athon):
    cur = app._sunop_trk_curvas(U, DIA)
    assert athon["sunop"] == [] and athon["scada"] == [("athonscada", "aaa_100", DIA)]
    assert set(cur["posat"]) == set(TRK) and cur["cheio_h"] == 15
    s = cur["posat"]["TRK_1"]
    assert s[0][0] == f"{DIA}T00:15:00" and s[-1] == (f"{DIA}T15:07:00", _angulo(AGORA))      # a grade de 15 min e o agora
    assert all(ts[14:16] in ("00", "15", "30", "45") for ts, _ in s[:-1]) and len(s) == 61
    assert [ts for ts, _ in cur["posal"]["TRK_1"]] == [ts for ts, _ in s]                      # o alvo casa pelo instante
    assert {v for _, v in cur["posat"]["TRK_3"]} == {12.0}
    assert app._athon_sg_estado[(U, "trackers")]["fonte"] == "scadaGridco" and U not in app._athon_sg_estado
    app._sunop_trk_curvas(U, DIA)
    assert len(athon["scada"]) == 1                                                            # dentro do prazo, o cache


def test_a_regua_de_sempre_acha_o_travado_pelo_numero_da_sunop(athon, monkeypatch):
    monkeypatch.setattr(app, "_trk_cruza_tickets", lambda usina, lst: {})
    monkeypatch.setattr(app, "_trk_parados_antes", lambda *a, **k: None)
    a = app._sunop_trackers_plant_curva(U, "gridco", DIA)
    assert a["total"] == N and a["ultima_leitura"] == f"{DIA}T15:07:00" and athon["sunop"] == []
    assert [t["id"] for t in a["trackers"] if t["status"] == "parado"] == ["Tracker 3"]


@pytest.mark.parametrize("caso", ["caiu", "poucos", "historico_fora", "sem_a_marca", "desligado", "dia_velho",
                                  "leitura_velha", "dia_com_buraco", "ontem_pela_metade"])
def test_a_sunop_segura_quando_o_scadagridco_nao_serve(athon, monkeypatch, caso):
    dia = DIA
    if caso == "caiu":
        athon["erro"] = TimeoutError("o supervisório não respondeu")
    elif caso == "poucos":
        athon["curvas"] = _curvas(sem=(1, 2))                    # 8 de 10: abaixo dos 90%
    elif caso == "historico_fora":
        app._sg_trk_sem_hist[("athonscada", "aaa_100")] = {"motivo": "502", "ts": 0.0}
    elif caso == "sem_a_marca":
        athon["cfg"] = {"id": "aaa_100", "usina": U}             # a TIM200 e a JCD100: strings de lá, trackers da SunOp
    elif caso == "desligado":
        monkeypatch.setenv("ATHON_SCADA_TRK", "0")
    elif caso == "leitura_velha":
        # TIM200, 09/12/2026: parou de mandar tracker ao supervisório às 17:50 (as outras liam) e só voltou às 08:20 de
        # 10/12. Os 111 seguiam na lista, com a curva parada: sem a reserva a usina fica muda em vez de ir pela SunOp
        athon["agora"] = _agora(idade_s=31 * 60)
    elif caso == "dia_com_buraco":
        # TIM200, 10/12/2026 às 10:05: a curva do dia começa às 08:20 (8 dos 40 quartos de hora). A SunOp tem o dia inteiro
        athon["curvas"] = {k: {"atual": [x for x in v["atual"] if x[0].hour >= 12], "alvo": [x for x in v["alvo"] if x[0].hour >= 12]}
                           for k, v in _curvas().items()}
    elif caso == "ontem_pela_metade":
        dia = "2026-12-08"                                       # dia fechado com a curva até as 15:07 (61 de 95)
    else:
        dia = "2026-10-01"                                       # antes dos 45 dias que o supervisório guarda
    cur = app._sunop_trk_curvas(U, dia)
    assert athon["sunop"] == [[U]] and cur["posat"]["TRK_1"][0][1] == 1.0
    if caso in ("caiu", "poucos", "historico_fora", "leitura_velha", "dia_com_buraco", "ontem_pela_metade"):
        assert app._athon_sg_estado[(U, "trackers")]["fonte"] == "SunOp"
    else:
        assert athon["scada"] == []


def test_a_baixa_unica_da_sunop_deixa_de_fora_a_usina_do_scadagridco(athon):
    app._sunop_trk_curvas_varias([U, "BBB100"], DIA)
    assert athon["sunop"] == [["BBB100"]] and (U, DIA) not in app._sunop_trk_hist
    athon["cfg"] = {"id": "aaa_100", "usina": U}
    app._sunop_trk_hist.clear()
    app._sunop_trk_curvas_varias([U, "BBB100"], DIA)
    assert athon["sunop"][-1] == [U, "BBB100"]


def test_a_curva_que_encolhe_nao_substitui_a_boa(athon):
    boa = app._sunop_trk_curvas(U, DIA)
    app._sunop_trk_hist[(U, DIA)]["ts"] = 0.0                    # venceu
    athon["curvas"] = {k: {"atual": v["atual"][:30], "alvo": v["alvo"][:30]} for k, v in _curvas().items()}
    assert app._sunop_trk_curvas(U, DIA) is boa                  # a guarda de sempre (`_sunop_trk_funde`)


def test_o_de_para_dos_trackers_na_lista_fixa():
    """CPP100 e SMP100 pela ordem; a TIM200 RODADA (10/12/2026): o supervisório começa pelo tracker 46 da SunOp, o
    equipamento 1 é o TRK_46, o 66 o TRK_111, o 67 o TRK_1 e o 111 o TRK_45. MAB200 e JCD100 seguem na SunOp."""
    marca = {c["usina"]: c.get("trackers") for c in sg.FONTES["athonscada"]["usinas"]}
    assert (marca["CPP100"], marca["SMP100"], marca["MAB200"], marca["JCD100"]) == ("ordem", "ordem", None, None)
    tim = marca["TIM200"]
    assert (tim["1"], tim["66"], tim["67"], tim["111"]) == (46, 111, 1, 45)
    assert len(tim) == 111 and sorted(tim.values()) == list(range(1, 112))


def test_o_de_para_rodado_leva_o_equipamento_ao_trk_da_sunop(athon, monkeypatch):
    """Com 10 trackers e a mesma rotação da TIM200: o equipamento 1 é o TRK_6 e o 6 o TRK_1. O travado é o equipamento
    3 do supervisório, e a régua de sempre o acha como o Tracker 8, o número da SunOp (o dos tickets e do "parado desde")."""
    athon["cfg"] = {"id": "aaa_100", "usina": U, "trackers": {str(q): (q + 5 if q <= 5 else q - 5) for q in range(1, N + 1)}}
    monkeypatch.setattr(app, "_trk_cruza_tickets", lambda usina, lst: {})
    monkeypatch.setattr(app, "_trk_parados_antes", lambda *a, **k: None)
    a = app._sunop_trackers_plant_curva(U, "gridco", DIA)
    assert athon["sunop"] == [] and a["total"] == N
    assert [t["id"] for t in a["trackers"] if t["status"] == "parado"] == ["Tracker 8"]


def test_o_zero_exato_do_supervisorio_e_buraco_de_leitura(athon, monkeypatch):
    """SMP100, 09 e 10/12/2026: o tracker 5 lê 0,0 exato o dia inteiro (288 de 288 pontos em 09/12) e saía "parado" em
    produção. CPP100, 10/12 às 08h: um 0,0 isolado em 55 dos 63 trackers e no alvo. Ângulo lido tem decimal (0,31°)."""
    oito = datetime(2026, 12, 9, 8, 0)
    cur = _curvas(travado=None)
    for eq, c in cur.items():
        c["atual"] = [(t, 0.0 if (eq == "5" or t == oito) else v) for t, v in c["atual"]]
        c["alvo"] = [(t, 0.0 if t == oito else v) for t, v in c["alvo"]]
    athon["curvas"] = cur
    monkeypatch.setattr(app, "_trk_cruza_tickets", lambda usina, lst: {})
    monkeypatch.setattr(app, "_trk_parados_antes", lambda *a, **k: None)
    a = app._sunop_trackers_plant_curva(U, "gridco", DIA)
    assert athon["sunop"] == [] and [t["id"] for t in a["trackers"] if t["status"] == "parado"] == []
    c = app._sunop_trk_curvas(U, DIA)
    assert not c["posat"].get("TRK_5")                           # sem ângulo lido, sem curva (nulo não é zero)
    assert f"{DIA}T08:00:00" not in dict(c["posat"]["TRK_1"]) and f"{DIA}T08:00:00" not in dict(c["posal"]["TRK_1"])
    assert f"{DIA}T08:15:00" in dict(c["posat"]["TRK_1"]) and f"{DIA}T08:15:00" in dict(c["posal"]["TRK_1"])
