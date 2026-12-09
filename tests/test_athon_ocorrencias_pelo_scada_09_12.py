# -*- coding: utf-8 -*-
"""As ocorrências de string da Athon que o scadaGridco serve saem do scadaGridco, e a SunOp fica de reserva (09/12/2026).

Caso: a curva da tela dessas usinas já vinha do supervisório da Grid desde 25/11, mas as ocorrências (e o backfill da
Falhas) seguiam baixando da SunOp a corrente de todas as strings delas, a cada volta, só para a régua. Levi, 09/12/2026:
"as strings das usinas da SunOp, a maioria agora está sendo pelo SCADA da Grid (...) muita coisa dessa a gente pode tirar",
e "SIM" a passar as ocorrências dessas usinas para lá. No mesmo dia, os três caches da SunOp que só cresciam entraram no
zelador. Sem rede: a SunOp e o scadaGridco são de mentira."""
import json
import math
import time
from datetime import date

import pytest

import app

DIA = "2026-09-03"
P1, P2 = "AAA100", "BBB100"                       # a BBB100 é a que o scadaGridco serve
STRS = {p: {"INV_1": [f"{p}.INV_1.MEDIDAS.STR.I_PV{i}" for i in (1, 2, 3)]} for p in (P1, P2)}


def _serie(dia, morta, passo):
    """05:30–18:30 na hora da usina: sino de 9 A de pico; a morta lê 0."""
    return [(f"{dia}T{m // 60:02d}:{m % 60:02d}:00",
             0.0 if morta else round(max(0.0, 9 * math.sin(math.pi * (m - 360) / 720)), 2))
            for m in range(5 * 60 + 30, 18 * 60 + 31, passo)]


def _hist(p, dia, passo):
    return {x: _serie(dia, x.endswith("I_PV3") and p == P2, passo) for x in STRS[p]["INV_1"]}


class _Resp:
    status_code = 200

    def __init__(self, recs):
        self._recs = recs

    def json(self):
        return self._recs


@pytest.fixture
def athon(monkeypatch, tmp_path):
    e = {"sunop": [], "scada": [], "scada_no_ar": True, "reserva": []}

    def req(metodo, url, inst, headers=None, params=None, json=None, timeout=None):
        dia = params["start_time"][:10]
        e["sunop"].append(tuple(json["pathnames"]))
        return _Resp([{"pathname": x, "timestamp": t, "value": v}
                      for x in json["pathnames"] for t, v in _serie(dia, False, 5)])

    def sg_hist(plant, meta, dia):
        if plant != P2:
            return None
        e["scada"].append((plant, dia))
        return _hist(P2, dia, 1) if e["scada_no_ar"] else None      # a amostra do supervisório é de 1 min

    def do_dia(plant, dia, allp, inst="gridco"):
        e["reserva"].append(plant)
        return _hist(plant, dia, 5)

    meta = {p: {"inv_strings": STRS[p], "trackers": {}} for p in (P1, P2)}
    monkeypatch.setattr(app, "_sunop_meta", meta)
    monkeypatch.setattr(app, "_sunop_meta_monitorada", lambda inst="gridco": meta)
    monkeypatch.setattr(app, "ensure_sunop_meta", lambda inst="gridco": None)
    monkeypatch.setattr(app, "_sunop_data_headers", lambda inst="gridco": {})
    monkeypatch.setattr(app, "_sunop_req", req)
    monkeypatch.setattr(app, "_athon_sg_cfg", lambda p, inst="gridco": {"id": "bbb_100"} if (p == P2 and inst == "gridco") else None)
    monkeypatch.setattr(app, "_athon_sg_hist", sg_hist)
    monkeypatch.setattr(app, "_sunop_str_hist_do_dia", do_dia)
    monkeypatch.setattr(app, "_sunop_str_med_cache", {})
    monkeypatch.setattr(app, "_sunop_str_ev_cache", {})
    monkeypatch.setattr(app, "_trancadas", set())
    monkeypatch.setattr(app, "_FALHAS_STR_PATH", str(tmp_path / "falhas_strings.json"))
    monkeypatch.setattr(app, "FALHAS_BF_ESTADO", str(tmp_path / "falhas_backfill_sunop.json"))
    monkeypatch.setattr(app, "_FALHAS_MORTAS", {})
    monkeypatch.setattr(app, "FALHAS_BF_PAUSA_LOTE_S", 0)
    monkeypatch.setattr(app, "FALHAS_BF_PAUSA_DIA_S", 0)
    e["reg"] = tmp_path / "falhas_strings.json"
    return e


def test_o_backfill_da_falhas_nao_pede_a_sunop_a_usina_do_scadagridco(athon):
    n = app._falhas_backfill_sunop("gridco", hoje=date(2026, 9, 4))
    reg = json.loads(athon["reg"].read_text(encoding="utf-8"))
    assert n == 6 and athon["sunop"] and all(x.startswith(P1) for lote in athon["sunop"] for x in lote)
    ent = reg[DIA]["sunop"][P2]                                    # a mesma chave e a mesma régua, com a curva de 1 min
    (m,) = ent["mortas"]
    assert ent["origem"] == "backfill" and ent["vivas"] == {"Inversor 1": 2}
    assert m["string"] == "ST 03" and m["saiu"] < "07:00" and m["voltou"] is None
    assert not reg[DIA]["sunop"][P1]["mortas"] and not athon["reserva"]
    assert not [k for k in app._sunop_str_med_cache if k[1] == DIA]   # dia passado não fica em memória, nas duas chaves


def test_com_o_scadagridco_fora_a_sunop_segura_o_backfill(athon):
    athon["scada_no_ar"] = False
    app._falhas_backfill_sunop("gridco", hoje=date(2026, 9, 4))
    reg = json.loads(athon["reg"].read_text(encoding="utf-8"))
    assert set(athon["reserva"]) == {P2} and reg[DIA]["sunop"][P2]["mortas"]   # a reserva, só da usina que caiu


def test_as_ocorrencias_do_dia_baixam_da_sunop_so_a_usina_que_nao_esta_no_scadagridco(athon, monkeypatch):
    pedidas = []
    monkeypatch.setattr(app, "_sunop_str_hist_varias",
                        lambda plants, dia, inst="gridco": pedidas.append(list(plants)) or {p: _hist(p, dia, 5) for p in plants})
    rows = app._sunop_strings_eventos(DIA, "gridco")
    assert pedidas == [[P1]] and (P2, DIA) in athon["scada"] and not athon["reserva"]
    assert [(r["plant_id"], r["string"]) for r in rows] == [(P2, "ST 03")]      # a string morta da usina do scadaGridco
    assert app._sunop_str_ev_cache[("gridco", DIA)]["n_ok"] == 2


def test_com_o_scadagridco_fora_as_ocorrencias_vem_da_sunop_usina_por_usina(athon, monkeypatch):
    athon["scada_no_ar"] = False
    monkeypatch.setattr(app, "_sunop_str_hist_varias", lambda plants, dia, inst="gridco": {p: _hist(p, dia, 5) for p in plants})
    rows = app._sunop_strings_eventos(DIA, "gridco")
    assert athon["reserva"] == [P2] and [(r["plant_id"], r["string"]) for r in rows] == [(P2, "ST 03")]


def test_a_axis_da_sunop_e_o_scadagridco_desligado_seguem_pela_baixa_unica(athon, monkeypatch):
    pedidas = []
    monkeypatch.setattr(app, "_athon_sg_cfg", lambda p, inst="gridco": None)     # ATHON_SCADA=0 ou sem credencial
    monkeypatch.setattr(app, "_sunop_str_hist_varias",
                        lambda plants, dia, inst="gridco": pedidas.append(list(plants)) or {p: _hist(p, dia, 5) for p in plants})
    app._sunop_strings_eventos(DIA, "gridco")
    assert pedidas == [[P1, P2]] and not athon["scada"]


def test_os_caches_da_sunop_sem_prazo_entram_no_zelador(monkeypatch):
    velho, novo = time.time() - 49 * 3600, time.time() - 3600
    assert app._sunop_ev_gridco is app._sunop_ev_cache["gridco"]     # o mesmo dict: o backfill e o cálculo usam o de sempre
    monkeypatch.setattr(app, "_sunop_ev_gridco", {})
    monkeypatch.setattr(app, "_sunop_str_ev_cache", {})
    monkeypatch.setattr(app, "_sunop_str_med_cache", {})
    for nome, chaves in (("_sunop_ev_gridco", ("2026-12-06", "2026-12-09")),
                         ("_sunop_str_ev_cache", (("gridco", "2026-12-06"), ("gridco", "2026-12-09"))),
                         ("_sunop_str_med_cache", ((P1, "2026-12-06"), (P1, "2026-12-09", "scadaGridco")))):
        d = getattr(app, nome)
        d[chaves[0]], d[chaves[1]] = {"ts": velho, "rows": []}, {"ts": novo, "rows": []}
        regras = [r for r in app._JANITOR_REG if r[1] == nome]
        assert len(regras) == 1 and regras == [r for r in app._JANITOR_REG_WEB if r[1] == nome]   # no worker e no web
        app._poda_por_prazo_e_teto(regras)
        assert list(d) == [chaves[1]], nome
