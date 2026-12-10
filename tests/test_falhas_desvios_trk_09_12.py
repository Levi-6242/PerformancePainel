# -*- coding: utf-8 -*-
"""Os desvios do gráfico de trackers no pacote de falhas (Levi, 09/12/2026, as Ocorrências por dia em cards).

"Tem ocorrência que aparece diversas vezes como parado [...] muitas vezes é só um desvio"; "você tem que ver como é que o
gráfico de trackers identifica os severos"; e "aquele tracker que sai e volta, provavelmente ele está parado, aí ele
inverte o ângulo e continua parado. E aí você diz que ele voltou e depois que ele parou de novo".

- o dia que o gráfico NÃO deu como parado, com ocorrência da régua (congelou e retomou), vai para `trackers.desvios`, com
  a hora, as horas na janela solar, o desvio de pico e a perda pela mesma conta das paradas (kWp × geração do dia ×
  horas ÷ horas de sol × (1 − cos desvio));
- a "volta" seguida de nova parada em até 20 min é PULO DE ÂNGULO: a mesma ocorrência (na curva do banco próprio, de 01 a
  08/12/2026, 283 de 291 eram o tracker parado em outro ângulo);
- congelou 90 min ou mais, pulou de ângulo e não voltou até as 18:00 = parado (a régua do gráfico só o deu como severo
  porque o pulo parecia curso);
- o dia "parado" não entra (ele é das paradas, `trackers.rows`).
"""
import app
import falhas_job
import sol

PID = "18748739"          # Inhapi na API PV (cadastro local: kWp e estado do sol reais)


def monta(trk_store, fim="2026-09-03"):
    return falhas_job.montar(app, sol, "2026-09-01", fim, geracao={}, str_store={}, trk_store=trk_store,
                             book={}, hist_2c=lambda dia: {}, log=lambda m: None)


def dia(status, *evs, tracker="TRK1"):
    """Um dia da usina no trk_eventos.json com um tracker numa classe e os eventos (parada, retorno, desvio)."""
    return {PID: {"nome": "Inhapi", "cobertura": 1.0, "classes": {tracker: {"status": status}},
                  "eventos": [{"tracker": tracker, "parada": a, "retorno": b, "desvio": d} for a, b, d in evs]}}


def test_severo_do_grafico_vai_para_os_desvios_com_hora_e_perda(monkeypatch):
    # a frota da usina no cadastro (BD_Trackers): é ela que dá o kWp do tracker, como nas paradas
    monkeypatch.setitem(app.BD_TRK_INV, app._nome_base("Inhapi"), {i: "Inversor 3.3" for i in range(1, 21)})
    p = monta({"2026-09-01": dia("severo", ("09:00", "11:00", 40.0))})
    (d,) = p["trackers"]["desvios"]
    c = dict(zip(falhas_job.DESVIOS_COLS, d))
    assert (c["fonte"], c["plant_id"], c["tracker"], c["dia"]) == ("pv", PID, "TRK1", "2026-09-01")
    assert (c["ini"], c["fim"], c["grau"], c["pulos"]) == ("09:00", "11:00", "severo", [])
    assert c["horas"] == 2.0 and c["desvio"] == 40.0
    assert c["kwh"] and c["kwh"] > 0
    assert p["trackers"]["rows"] == []                  # não é parada


def test_volta_seguida_de_nova_parada_em_ate_20_min_e_pulo_de_angulo():
    p = monta({"2026-09-01": dia("severo", ("09:00", "10:00", 30.0), ("10:10", "12:00", 45.0))})
    (d,) = p["trackers"]["desvios"]
    c = dict(zip(falhas_job.DESVIOS_COLS, d))
    assert (c["ini"], c["fim"], c["pulos"], c["desvio"], c["grau"]) == ("09:00", "12:00", ["10:00"], 45.0, "severo")


def test_volta_de_mais_de_20_min_sao_duas_ocorrencias():
    p = monta({"2026-09-01": dia("severo", ("09:00", "10:00", 30.0), ("10:40", "12:00", 45.0))})
    assert [dict(zip(falhas_job.DESVIOS_COLS, d))["ini"] for d in p["trackers"]["desvios"]] == ["09:00", "10:40"]


def test_pulo_de_angulo_sem_volta_ate_as_18h_e_parado():
    p = monta({"2026-09-01": dia("severo", ("08:00", "09:00", 50.0), ("09:10", None, 50.0))})
    (d,) = p["trackers"]["desvios"]
    c = dict(zip(falhas_job.DESVIOS_COLS, d))
    assert (c["ini"], c["fim"], c["grau"], c["pulos"]) == ("08:00", "", "parado", ["09:00"])


def test_congelou_4_h_ou_mais_e_nao_voltou_ate_as_18h_e_parado():
    """Levi, 10/12/2026, sobre o desvio longo: "Se ele continuou como parado muda para parado". Congelou às 13:30 e não
    retomou até as 18:00 (4 h 30), sem pulo de ângulo: o gráfico o dava como severo e os cards, em desvio."""
    p = monta({"2026-09-01": dia("severo", ("13:30", None, 40.0))})
    (d,) = p["trackers"]["desvios"]
    c = dict(zip(falhas_job.DESVIOS_COLS, d))
    assert (c["ini"], c["fim"], c["grau"], c["pulos"]) == ("13:30", "", "parado", [])


def test_congelou_menos_de_4_h_ate_as_18h_segue_desvio():
    p = monta({"2026-09-01": dia("severo", ("14:10", None, 40.0))})          # 3 h 50 até as 18:00
    (d,) = p["trackers"]["desvios"]
    assert dict(zip(falhas_job.DESVIOS_COLS, d))["grau"] == "severo"


def test_congelou_4_h_ou_mais_e_retomou_no_dia_segue_desvio():
    p = monta({"2026-09-01": dia("severo", ("08:00", "13:00", 40.0))})       # 5 h, mas retomou o curso
    (d,) = p["trackers"]["desvios"]
    assert dict(zip(falhas_job.DESVIOS_COLS, d))["grau"] == "severo"


def test_medio_pela_regua_do_grafico_abaixo_de_15_graus_nas_transicoes():
    p = monta({"2026-09-01": dia("medio", ("08:00", "09:30", 14.0))})
    (d,) = p["trackers"]["desvios"]
    assert dict(zip(falhas_job.DESVIOS_COLS, d))["grau"] == "medio"


def test_dia_parado_nao_entra_nos_desvios():
    p = monta({"2026-09-01": dia("parado", ("08:00", None, 35.0))})
    assert p["trackers"]["desvios"] == []
    assert len(p["trackers"]["rows"]) == 1
