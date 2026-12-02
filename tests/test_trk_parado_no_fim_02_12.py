# -*- coding: utf-8 -*-
"""Hoje, o tracker congelado longe da frota na última hora é PARADO no gráfico e nos cartões (Levi, 02/12/2026).

Araputanga às 11:32: TRK42-59 seguiram o alvo desde as 06h e deitaram (~0,8° com o alvo em -16°) entre 10:30 e 11:00.
A aba dizia 23 parados; o gráfico, que julga o DIA, dizia 6 parados e 31 severos, e TRK52/54/56/57 "normal" deitados
havia mais de 1 h (Levi: "a gente só tem 5 parados e vários severos, mas eu acho que ele está contando esses severos
como parados"). Não contava: o gráfico é que escondia a parada de agora atrás da manhã boa.
"""
from datetime import datetime, timedelta

import app

HOJE = datetime.now().strftime("%Y-%m-%d")


def _alvo(m):
    """A frota: -55° às 07h até +55° às 18h (10°/h), de 3 em 3 min (como a API PV manda)."""
    return round(max(-55.0, min(55.0, -55 + 110 * (m - 7 * 60) / (11 * 60))), 2)


def _frota(n=20, ate=10 * 60 + 30, dia=HOJE, deita=(), deita_em=9 * 60, flat=0.8):
    g = {}
    for i in range(1, n + 1):
        nome = f"TRK{i}"
        g[nome] = [{"x": f"{dia} {m // 60:02d}:{m % 60:02d}", "y": flat if (nome in deita and m >= deita_em) else _alvo(m) + (i % 3) * 0.1}
                   for m in range(6 * 60, ate + 1, 3)]
    return g


def _lst(g):
    return [{"id": n, "atual": pts[-1]["y"], "alvo": None, "status": "normal"} for n, pts in g.items()]


def test_deitou_ha_mais_de_1_h_hoje_e_parado():
    g = _frota(deita=("TRK18", "TRK19", "TRK20"))
    lst = _lst(g)
    assert app._trk_parado_no_fim(lst, g) == 3
    assert {t["id"] for t in lst if t["status"] == "parado"} == {"TRK18", "TRK19", "TRK20"}


def test_deitou_ha_menos_de_1_h_ainda_nao():
    g = _frota(deita=("TRK20",), deita_em=9 * 60 + 50)
    lst = _lst(g)
    assert app._trk_parado_no_fim(lst, g) == 0


def test_dia_fechado_segue_a_regua_do_dia():
    ontem = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    g = _frota(dia=ontem, deita=("TRK20",))
    assert app._trk_parado_no_fim(_lst(g), g) == 0


def test_frota_parada_nao_julga():
    g = _frota(deita=tuple(f"TRK{i}" for i in range(1, 21)))      # a usina inteira deitada: é outra régua (frota parada)
    assert app._trk_parado_no_fim(_lst(g), g) == 0


def test_deitado_em_cima_da_frota_nao_e_promovido():
    """Ao meio-dia a frota passa pelo 0°: o deitado está no lugar certo NESTA hora e a régua não afirma nada."""
    g = _frota(ate=13 * 60 + 30, deita=("TRK20",), deita_em=12 * 60 + 10, flat=_alvo(13 * 60))
    assert app._trk_parado_no_fim(_lst(g), g) == 0


def test_fim_de_tarde_julga_ate_17_30():
    """Depois das 17:30 a frota vai para o stow e quem estaciona primeiro não está parado: a janela para às 17:30."""
    g = _frota(ate=18 * 60 + 30, deita=("TRK20",), deita_em=17 * 60 + 40, flat=0.0)
    assert app._trk_parado_no_fim(_lst(g), g) == 0
    g = _frota(ate=18 * 60 + 30, deita=("TRK20",), deita_em=16 * 60, flat=0.0)
    lst = _lst(g)
    assert app._trk_parado_no_fim(lst, g) == 1


def test_grafico_e_cartoes_dizem_parado_juntos():
    """A régua é UMA (08/09/2026): o gráfico e a cadeia dos cartões das outras fontes dão o mesmo status."""
    g = _frota(deita=("TRK18", "TRK19", "TRK20"))
    trackers = [{"id": n, "x": [p["x"] for p in pts], "y": [p["y"] for p in pts]} for n, pts in g.items()]
    payload = {}
    app._trk_chart_aplica_status(trackers, g, payload)
    graf = {t["id"]: t["status"] for t in trackers}
    lst = _lst(g)
    app._trk_status_from_curva(lst, g)
    app._trk_alvo_mediana({"trackers": lst, "parados": 0, "sem_comunicacao": False})
    cards = {t["id"]: t["status"] for t in lst}
    assert graf == cards
    assert {n for n, s in graf.items() if s == "parado"} == {"TRK18", "TRK19", "TRK20"}
    assert payload["parados"] == 3


def test_perto_do_meio_dia_o_deitado_segue_parado_ate_o_fim_da_cadeia():
    """Araputanga às 12:01: a frota passa pelo 0° e o deitado (0,8°) fica a 10° dela; e ele se mexeu nos últimos 90 min
    (foi PARA a posição deitada às 10:45-11:00), o que a exoneração "em cima do alvo" lia como "voltou ao alvo". Parado
    há mais de 1 h com a frota girando é parado — no gráfico e nos cartões, até depois do _trk_alvo_mediana."""
    g = _frota(ate=12 * 60 + 10, deita=("TRK18", "TRK19", "TRK20"), deita_em=11 * 60, flat=0.8)
    assert abs(0.8 - _alvo(12 * 60 + 10)) <= app.TRK_ONALVO_MAX, "o cenário é o do meio-dia: perto da frota agora"
    trackers = [{"id": n, "x": [p["x"] for p in pts], "y": [p["y"] for p in pts]} for n, pts in g.items()]
    payload = {}
    app._trk_chart_aplica_status(trackers, g, payload)
    assert {t["id"] for t in trackers if t["status"] == "parado"} == {"TRK18", "TRK19", "TRK20"}
    assert not any("_parado_fim" in t for t in trackers)
    lst = _lst(g)
    app._trk_status_from_curva(lst, g)
    app._trk_alvo_mediana({"trackers": lst, "parados": 0, "sem_comunicacao": False})
    assert {t["id"] for t in lst if t["status"] == "parado"} == {"TRK18", "TRK19", "TRK20"}
    assert not any("_parado_fim" in t for t in lst), "a marca interna não vai para a tela"
