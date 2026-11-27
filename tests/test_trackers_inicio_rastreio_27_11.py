# -*- coding: utf-8 -*-
"""O tracker só é julgado a partir de quando a FROTA começa a rastrear (27/11/2026). Levi, com a Sete Lagoas (2C) dizendo
"43 trackers novos ... parou em 27/11": "provavelmente era início do dia, que estava tudo parado, e aí vocês contaram como
ocorrência. Tem que contar desde do período solar [...] quando começou a se movimentar até o final". A curva é a da 2C:
a frota sai de −26° às 06:00, chega ao batente de −55,7° às 06:35, espera até 07:40 e rastreia em degraus."""
from datetime import datetime

import pytest

import app
import falhas_job  # noqa: F401  (o falhas_job da montagem)
import trk_regua_v2 as V
from test_falhas_job import PID, monta


def _curva_2c(dia="2026-11-20", ate=14 * 60, presos=None):
    """59 trackers de 5 em 5 min das 06:00 a `ate`: −26° → −55,7° (06:00–06:35), o batente até 07:40, e o rastreio em
    degraus de 1° (o ângulo repete 2 leituras), até +32° às 14:00. `presos` = {tracker: ângulo fixo o dia todo}."""
    presos = presos or {}
    g = {}
    for n in range(1, 60):
        nome, pts = f"Tracker 1.{n}", []
        for mn in range(6 * 60, ate + 1, 5):
            if nome in presos:
                y = presos[nome]
            elif mn <= 6 * 60 + 35:
                y = -26.0 - (29.7 * (mn - 360) / 35)
            elif mn <= 7 * 60 + 40:
                y = -55.7
            else:
                y = -55.7 + round((mn - 460) / 10) * (87.7 / ((14 * 60 - 460) / 10))
            pts.append({"x": f"{dia}T{mn // 60:02d}:{mn % 60:02d}:00Z", "y": round(min(y, 55.7), 2)})
        g[nome] = pts
    return g


@pytest.fixture
def agora(monkeypatch):
    """Faz de 27/11/2026 `hh:mm` o "agora" da plataforma (os dois `datetime.now` que a régua usa)."""
    def fixa(hh, mm=0):
        class _DT(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime(2026, 11, 27, hh, mm)
        monkeypatch.setattr(app, "datetime", _DT)
    return fixa


def test_o_inicio_do_rastreio_e_o_fim_do_plato_da_manha():
    assert app._trk_inicio_rastreio(_curva_2c()) == ("rastreia", 7 * 60 + 40)   # a última leitura no batente
    # sem platô de manhã (a frota já rastreava às 06:00): não restringe
    g = {k: [p for p in v if p["x"][11:16] >= "07:45"] for k, v in _curva_2c().items()}
    assert app._trk_inicio_rastreio(g)[0] == "sem_plato" and app._trk_jini_rastreio(g) == 6 * 60
    # a frota no batente o dia todo é parada coletiva: julga do começo
    parada = _curva_2c(presos={f"Tracker 1.{n}": -55.7 for n in range(1, 60)})
    assert app._trk_inicio_rastreio(parada) == ("parada", None) and app._trk_jini_rastreio(parada) == 6 * 60


def test_hoje_nao_se_julga_antes_de_uma_hora_de_rastreio(agora):
    agora(8, 0)                                         # a frota mal saiu do batente (menos de 5°): ainda aguarda
    assert app._trk_inicio_rastreio(_curva_2c(dia="2026-11-27", ate=8 * 60)) == ("aguarda", None)
    g = _curva_2c(dia="2026-11-27", ate=8 * 60 + 30)
    agora(8, 30)                                        # saiu às 07:40, mas faz menos de 60 min
    assert app._trk_inicio_rastreio(g) == ("aguarda", 7 * 60 + 40)
    assert app._trk_classifica_curso_perdas(g) is None                     # não classificada: as falhas atravessam
    assert set(app._trk_classifica_curso(g).values()) == {"normal"}
    agora(9, 0)
    assert app._trk_inicio_rastreio(_curva_2c(dia="2026-11-27", ate=9 * 60)) == ("rastreia", 7 * 60 + 40)
    agora(7, 30)
    assert app._trk_inicio_rastreio(_curva_2c(dia="2026-11-27", ate=7 * 60 + 30)) == ("aguarda", None)


def test_a_sete_lagoas_so_acusa_os_trackers_presos_depois_que_a_frota_gira():
    g = _curva_2c(presos={"Tracker 1.38": -55.7, "Tracker 1.49": 10.0})
    cls = {t: c["status"] for t, c in app._trk_classifica_curso_perdas(g).items() if c["status"] != "normal"}
    assert cls == {"Tracker 1.38": "parado", "Tracker 1.49": "parado"}
    r = app._trk_eventos_do_dia("STL", "Sete Lagoas", "20/11/2026", curve=g)
    assert r["inicio_rastreio"] == "07:40"
    assert all(e["parada"] >= "07:40" for e in r["eventos"])                # nenhum evento no batente da manhã
    assert set(r["classes"]) == {"Tracker 1.38", "Tracker 1.49"}


def test_o_fora_de_faixa_do_glitch_e_acima_do_batente_da_usina():
    g = _curva_2c()
    serie = {t: V._serie_dia(p) for t, p in g.items()}
    assert V._lim_fora_de_faixa(serie) == pytest.approx(56.7)
    # o salto para 90° (o glitch de verdade) segue parado
    s = [(m, 90.0 if (m // 5) % 3 == 0 else 10.0) for m in range(360, 1080)]
    assert V._trivial(s, V._lim_fora_de_faixa(serie)) is not None


def test_o_episodio_sem_evento_comeca_no_inicio_do_rastreio():
    t = {"2026-09-01": {PID: {"nome": "Inhapi", "cobertura": 1.0, "classes": {"TRK1": {"status": "parado"}},
                              "eventos": [], "inicio_rastreio": "07:40"}}}
    (r,) = monta({}, t, fim="2026-09-01")["trackers"]["rows"]
    assert r["inicio"] == "2026-09-01 07:40"
    del t["2026-09-01"][PID]["inicio_rastreio"]                             # registro de antes: 06:00 (com o sol)
    (r,) = monta({}, t, fim="2026-09-01")["trackers"]["rows"]
    assert r["inicio"] < "2026-09-01 07:00"
