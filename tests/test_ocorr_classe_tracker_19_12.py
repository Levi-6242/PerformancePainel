# -*- coding: utf-8 -*-
"""Tracker: PARADO e ATRASO SEVERO são dois KPIs que não se misturam (auditoria das Ocorrências, 19/12/2026).

Levi, 18/12/2026: "tracker parado e atraso severo [...] um não entra no outro". O que a auditoria achou em dezembro e
estes testes prendem:
- 720 tracker-dias nas duas colunas dos cards (a linha da parada ia até o dia em que a régua dizia "severo", e o desvio
  desse mesmo dia entrava no atraso severo);
- 2.466 linhas partidas por "voltou em DD e parou de novo às HH:MM", sem prova de que o tracker andou;
- o pulo de ângulo partia a linha no worker e só os cards juntavam (Tupi Paulista, Tracker 3.40, 18/12: 4 / 2 / 1);
- 51 trackers com a parada E o sem comunicação em aberto ao mesmo tempo (Tanabi 1);
- "sem dado da usina desde ontem" em usinas que estavam lendo (Salto Pirapora 3, Ipixuna 1, Araçoiaba), porque o
  último dia classificado era um só para as quatro fontes.
"""
from datetime import datetime

import app
import falhas_job
import sol

PID = "18748739"          # Inhapi na API PV


def reg(**por_dia):
    """reg(d01=("parado", [("08:00", None, 35.0)])) → o trk_eventos.json: a classe do dia e os eventos do TRK1."""
    out = {}
    for k, v in por_dia.items():
        st, evs = v[0], v[1]
        ent = {"nome": "Inhapi", "cobertura": 1.0, "classes": {"TRK1": {"status": st}},
               "eventos": [{"tracker": "TRK1", "parada": a, "retorno": b, "desvio": dv} for a, b, dv in evs]}
        ent.update(v[2] if len(v) > 2 else {})
        out[f"2026-09-{k[1:]}"] = {PID: ent}
    return out


def monta(trk_store, fim="2026-09-03", agora=None, regua=None):
    return falhas_job.montar(app, sol, "2026-09-01", fim, geracao={}, str_store={}, trk_store=trk_store, book={},
                             hist_2c=lambda d: {}, agora=agora or datetime(2026, 9, 4, 12, 0), mortas_curva={},
                             log=lambda m: None, regua_ocorr=regua)["trackers"]


def classes(t):
    return {(r[3], r[4]) for r in t["dia_classe"]["rows"]}


def test_parada_lida_depois_das_9h_no_dia_seguinte_e_a_mesma_parada():
    st = reg(d01=("parado", [("08:00", None, 35.0)]), d02=("parado", [("10:30", None, 35.0)]))
    t = monta(st, fim="2026-09-02", agora=datetime(2026, 9, 2, 17, 0))
    (r,) = t["rows"]
    assert r["inicio"] == "2026-09-01 08:00" and r["fim"] is None and r["estado"] == "em_aberto"
    assert [d[0] for d in r["dias"]] == ["2026-09-01", "2026-09-02"] and "volta não comprovada" in r["flags"]
    # a régua de antes partia em duas ("voltou em 02/09 e parou de novo às 10:30")
    antiga = monta(st, fim="2026-09-02", agora=datetime(2026, 9, 2, 17, 0), regua=falhas_job.REGUA_OCORR_ANTIGA)
    assert len(antiga["rows"]) == 2


def test_dia_em_que_a_classe_muda_com_a_parada_desde_cedo_fecha_na_hora_lida_e_e_parado():
    t = monta(reg(d01=("parado", [("08:00", None, 35.0)]), d02=("severo", [("07:00", "10:00", 35.0)])))
    (r,) = t["rows"]
    assert r["fim"] == "2026-09-02 10:00" and r["estado"] == "voltou" and len(r["dias"]) == 2
    # o dia 02 é PARADO e só parado: nenhum desvio dele vai para o atraso severo
    assert classes(t) == {("2026-09-01", "parado"), ("2026-09-02", "parado")}
    assert t["desvios"] == [] and t["classes_dia"]["2026-09-02"] == {"parado": 1}


def test_dia_de_outra_classe_com_o_trecho_depois_das_9h_fecha_sem_hora_e_e_severo():
    t = monta(reg(d01=("parado", [("08:00", None, 35.0)]), d02=("severo", [("11:00", "13:00", 35.0)])))
    (r,) = t["rows"]
    assert r["fim"] == "2026-09-02" and "saiu: severo" in r["flags"] and [d[0] for d in r["dias"]] == ["2026-09-01"]
    assert classes(t) == {("2026-09-01", "parado"), ("2026-09-02", "severo")}
    (dv,) = t["desvios"]
    cols = falhas_job.DESVIOS_COLS
    assert dv[cols.index("grau")] == "severo" and dv[cols.index("classe")] == "severo"


def test_segue_parado_no_dia_de_outra_classe_quando_o_trecho_desde_cedo_nao_tem_retorno():
    t = monta(reg(d01=("parado", [("08:00", None, 35.0)]), d02=("severo", [("07:00", None, 35.0)])),
              fim="2026-09-02", agora=datetime(2026, 9, 2, 17, 30))
    (r,) = t["rows"]
    assert r["fim"] is None and len(r["dias"]) == 2 and t["desvios"] == []
    assert classes(t) == {("2026-09-01", "parado"), ("2026-09-02", "parado")}


def test_pulo_de_angulo_no_dia_parado_nao_parte_a_linha():
    # Tupi Paulista, Tracker 3.40, 18/12/2026: 08:10-10:10 com pulo às 09:30, e de novo das 12:50 em diante
    evs = [("08:10", "09:30", 35.0), ("09:40", "10:10", 35.0), ("12:50", None, 35.0)]
    t = monta(reg(d01=("parado", evs)), fim="2026-09-01", agora=datetime(2026, 9, 1, 17, 30))
    assert [(r["inicio"][11:], r["fim"] and r["fim"][11:]) for r in t["rows"]] == [("08:10", "10:10"), ("12:50", None)]
    assert classes(t) == {("2026-09-01", "parado")}


def test_parada_que_ficou_muda_nao_e_parado_em_aberto():
    # Tanabi 1: parada em 08/12, sem comunicação desde 09/12; eram as duas abertas
    st = reg(d01=("parado", [("08:00", None, 35.0)]),
             d02=("parado", [("08:00", None, 35.0)], {"sem_comunicacao": ["TRK1"]}))
    t = monta(st, fim="2026-09-02", agora=datetime(2026, 9, 2, 17, 0))
    (r,) = t["rows"]
    assert r["estado"] == "sem_comunicacao" and r["sem_com_desde"] == "2026-09-02" and r["fim"] is None
    assert classes(t) == {("2026-09-01", "parado"), ("2026-09-02", "sem_comunicacao")}
    assert t["estados"] == {"sem_comunicacao": 1}


def test_sem_dado_da_usina_se_mede_pela_leitura_da_propria_planta():
    st = reg(d01=("parado", [("08:00", None, 35.0)]))
    # dia 02: esta planta leu e ainda não foi classificada; outra planta, de outra fonte, já foi
    st["2026-09-02"] = {PID: {"nome": "Inhapi", "cobertura": 0.3, "classes": None, "eventos": []},
                        "7": {"nome": "Outra", "cobertura": 1.0, "classes": {"T9": {"status": "parado"}},
                              "eventos": [{"tracker": "T9", "parada": "08:00", "retorno": None, "desvio": 30.0}]}}
    hoje = [r for r in monta(st, fim="2026-09-02", agora=datetime(2026, 9, 2, 11, 12))["rows"] if r["tracker"] == "TRK1"]
    assert hoje[0]["estado"] == "em_aberto" and not any("desde" in f for f in hoje[0]["flags"])
    # no dia seguinte, o dia 02 fechou sem classe: aí sim a leitura ficou incompleta e a parada é sem notícia
    dep = [r for r in monta(st, fim="2026-09-03", agora=datetime(2026, 9, 3, 11, 12))["rows"] if r["tracker"] == "TRK1"]
    assert dep[0]["estado"] == "sem_noticia" and "leitura incompleta da usina desde 01/09" in dep[0]["flags"]
