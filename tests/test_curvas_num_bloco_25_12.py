# -*- coding: utf-8 -*-
"""As curvas do worker guardadas num bloco só da memória (25/12/2026; `compacto.py`).

Às 18:45 de 25/12 o worker tinha ~1,8 GB já soltos que o Linux não recolhia: os pontos guardados, milhões de objetos
pequenos, ficavam espalhados no meio do que foi solto e prendiam as páginas. A curva por inversor do supervisório
(`_sg_curvas`, 281 MB) e a do dia da combiner (`_pv_comb_cache`, 269 MB) passam a um bloco cada; na 2ª parte, no mesmo dia,
as strings da SunOp, as da 2C pela API PV, as leituras da 2C pelo SCADA e os trackers do PG (~300 MB somadas). O que se
prova aqui: quem lê recebe exatamente os mesmos dados de antes, e no cache não fica ponto solto."""
import datetime as dt
import random
import time

import app
import compacto
import scadagridco as sg

DIA = "2026-10-06"                                           # o mesmo dia da prova de tests/test_scadagridco.py


def _regs(ini, n, equip="3"):
    r = random.Random(ini)
    return [{"communication_fault": 192 if r.random() > .05 else 0, "ts": float(ini + m), "equipamento": equip,
             "data_hora": f"{DIA} {(ini + m) // 60:02d}:{(ini + m) % 60:02d}:07",
             "pontos": {"active_power": None if m % 11 == 0 else r.random() * 250,
                        **{f"string_current_{s:02d}": (None if r.random() < .03 else 0.0 if s == 4 else r.random() * 12)
                           for s in range(1, 21)}}} for m in range(n)]


def test_o_bloco_devolve_o_mesmo_dado():
    dado = {1: [("10:00", 9.5), ("10:01", None)], "a": {"x": 0.1 + 0.2, "y": -0.0}, "vazio": [], "ts": float("inf")}
    volta = compacto.abre(compacto.guarda(dado))
    assert repr(volta) == repr(dado) and volta is not dado
    for x in ({}, None, {"a": 1}):                                 # o que não é bloco volta como está
        assert compacto.abre(x) is x


def test_a_curva_do_supervisorio_e_a_mesma_de_antes(monkeypatch):
    monkeypatch.setattr(sg, "hoje", lambda: DIA)
    pedacos = {None: _regs(400, 300), 699.0: _regs(700, 120), 819.0: []}
    cd, vai = sg.CurvasDoDia(), lambda rota, p: {"registros": pedacos[p.get("apos_ts")], "proximo_apos_ts": None}
    pede = lambda t: cd.curva("greenyellow", "irece_2", "3", DIA, getter=vai, agora=t)      # noqa: E731
    um, dois = sg.curva_mqtt(pedacos[None]), sg.curva_mqtt(pedacos[699.0])
    certa = sg.junta(um, dois)
    assert repr(pede(0)) == repr(um) and repr(pede(100)) == repr(um)         # a 1ª e a guardada
    assert repr(pede(400)) == repr(certa) and repr(pede(800)) == repr(certa)  # o pedaço novo; e a busca sem ponto novo
    assert repr(cd.guardada("greenyellow", "irece_2", "3", DIA)) == repr(certa)
    assert cd.guardada("greenyellow", "irece_2", "9", DIA) is None
    assert [type(e["curva"]) for e in cd._d.values()] == [bytes]             # nenhum ponto solto no cache


def test_mexer_no_que_se_leu_nao_muda_o_guardado(monkeypatch):
    monkeypatch.setattr(sg, "hoje", lambda: DIA)
    cd = sg.CurvasDoDia()
    pede = lambda: cd.curva("greenyellow", "irece_2", "3", DIA, agora=0,           # noqa: E731
                            getter=lambda r, p: {"registros": _regs(400, 5), "proximo_apos_ts": None})
    antes = repr(pede())
    pede()["strings"].clear()
    assert repr(pede()) == antes


def _combiner(monkeypatch, rows):
    devs = [{"device_id": 11, "device_type": "INVERTER", "device_name": "INVERSOR01", "device_esn": "ESN1"},
            {"device_id": 12, "device_type": "INVERTER", "device_name": "INVERSOR02", "device_esn": "ESN1"}]

    class R:
        status_code, headers = 200, {}

        @staticmethod
        def json():
            return rows
    monkeypatch.setattr(app, "_pv_comb_cache", {})
    monkeypatch.setattr(app, "_pv_comb_falhou", {})
    monkeypatch.setattr(app, "_falhas_comb_reg", {})
    monkeypatch.setattr(app, "_pv_token_for", lambda pid: "x")
    monkeypatch.setattr(app, "_pv_plant_devices", lambda pid: devs)
    monkeypatch.setattr(app, "_http", lambda: type("H", (), {"post": staticmethod(lambda *a, **k: R())})())
    registrado = []
    monkeypatch.setattr(app, "_falhas_registra", lambda *a, **k: registrado.append((a, k)))
    app._pv_combiner_usina(555, force=True)
    app._falhas_combiner({"id": 555, "nome": "Usina SB"})
    return app._pv_comb_cache[555], devs, registrado


def test_a_regua_das_strings_recebe_a_mesma_curva_da_combiner(monkeypatch):
    hoje = time.strftime("%Y-%m-%d")
    rows = [{"idcombiner": 1, "conteudojson": {"sn": "CMBESN1", "tsleitura": f"{hoje} {h:02d}:{m:02d}:00",
                                               "Ipv1": 9.0 + m / 100, "Ipv2": 8.5 + h / 100, "Ipv3": 0.0}}
            for h in range(7, 12) for m in range(0, 60, 2)]
    ent, devs, registrado = _combiner(monkeypatch, rows)
    certa = app._pv_comb_curvas(rows, devs, hoje)
    assert certa[11]["Ipv1"] and isinstance(ent["curvas"], bytes)
    assert len(registrado) == 1
    args, k = registrado[0]
    assert args[1] == hoje and args[4] == {"INVERSOR01": certa[11], "INVERSOR02": certa[12]}
    assert k["ids"] == {"INVERSOR01": 11, "INVERSOR02": 12}


def test_combiner_sem_curva_nao_registra_nada(monkeypatch):
    ent, _devs, registrado = _combiner(monkeypatch, [])
    assert ent["curvas"] == {} and registrado == []


# ── a 2ª parte: SunOp, 2C e PG ────────────────────────────────────────────────────────────────────────────────────
def test_strings_da_sunop_a_mesma_fusao_de_antes(monkeypatch, freeze_now):
    freeze_now(f"{DIA} 13:00:00")
    monkeypatch.setattr(app, "_sunop_str_hist", {})
    a, b, c = (f"U.INV_1.I_PV{n}" for n in (1, 2, 3))
    h = lambda hhmm: f"{DIA}T{hhmm}:00"                                             # noqa: E731
    voltas = [{a: [(h("11:00"), 1.25), (h("12:00"), 2.0)], b: [(h("12:10"), 0.0)]},          # a busca cheia; c sem leitura
              {a: [(h("12:00"), 9.9), (h("12:30"), 3.0)], c: [(h("12:40"), 7.7)]}]          # corrige as 12:00 e traz mais
    pedidos = []
    monkeypatch.setattr(app, "_sunop_analog_history", lambda ps, ini, fim, inst="gridco": pedidos.append(ini) or voltas[len(pedidos) - 1])
    um = app._sunop_str_hist_do_dia("U", DIA, [a, b, c])
    assert um == {a: voltas[0][a], b: voltas[0][b], c: []}
    dois = app._sunop_str_hist_do_dia("U", DIA, [a, b, c])
    certa = {a: [(h("11:00"), 1.25), (h("12:00"), 9.9), (h("12:30"), 3.0)], b: [(h("12:10"), 0.0)], c: [(h("12:40"), 7.7)]}
    assert repr(dois) == repr(certa) and pedidos == [h("00:00"), h("11:40")]        # 12:10 menos a sobreposição de 30 min
    ent = app._sunop_str_hist[("U", DIA)]
    assert isinstance(ent["hist"], bytes) and repr(compacto.abre(ent["hist"])) == repr(certa) and ent["ultimo"] == h("12:40")


def _2c(monkeypatch):
    curva = {18771898: {"Inversor 1.10": {"Ipv3": [("10:00", 5.0), ("09:55", 4.0)], "Ipv4": [("10:00", 0.0)]}},
             18771929: {"Inversor 2.4": {"Ipv1": [("10:00", 7.5), ("xx:yy", 1.0)]}}}
    idas = []
    monkeypatch.setattr(app, "_2c_str_dia_cache", {})
    monkeypatch.setattr(app, "_cob_entra", lambda fonte, pid: True)
    monkeypatch.setattr(app, "_pv_token_for", lambda pid: "t")
    monkeypatch.setattr(app, "_pv_curvas_strings", lambda pid, nome, tok: idas.append(pid) or curva.get(pid, {}))
    return idas


def test_strings_da_2c_da_fonte_e_do_cache_sao_iguais(monkeypatch, freeze_now):
    freeze_now(f"{DIA} 12:00:00")
    idas = _2c(monkeypatch)
    da_fonte = app._2c_strings_dia_api(DIA)
    n = len(idas)
    m = lambda hh, mm: dt.datetime(2026, 10, 6, hh, mm)                              # noqa: E731
    assert da_fonte == {"ARA": {"1.10": {"3": [(m(9, 55), 4.0), (m(10, 0), 5.0)], "4": [(m(10, 0), 0.0)]}},
                        "IPX": {"2.4": {"1": [(m(10, 0), 7.5)]}}}
    do_cache = app._2c_strings_dia_api(DIA)
    assert repr(do_cache) == repr(da_fonte)
    assert app._2c_strings_dia_api(DIA, so="ARA") == {"ARA": da_fonte["ARA"]} and app._2c_strings_dia_api(DIA, so="TUP") == {}
    ultimas = {"ARA": {"1.10": {"3": (m(10, 0), 5.0), "4": (m(10, 0), 0.0)}}, "IPX": {"2.4": {"1": (m(10, 0), 7.5)}}}
    assert app._2c_strings_ultimos() == ultimas and len(idas) == n                    # tudo do cache, sem voltar à API
    assert [type(b) for b in app._2c_str_dia_cache[DIA][1].values()] == [bytes, bytes]
    assert app._2c_strings_ultimos(force=True) == ultimas and len(idas) == 2 * n      # o Atualizar volta à API


def test_as_ultimas_da_2c_vencem_no_mesmo_prazo_da_curva(monkeypatch, freeze_now):
    freeze_now(f"{DIA} 12:00:00")
    idas = _2c(monkeypatch)
    app._2c_strings_ultimos()
    n = len(idas)
    ts, blocos, ultimas = app._2c_str_dia_cache[DIA]
    app._2c_str_dia_cache[DIA] = (ts - app._2C_STR_DIA_TTL - 1, blocos, ultimas)
    app._2c_strings_ultimos()
    assert len(idas) == 2 * n, "dado velho passaria por atual"


def test_leituras_da_2c_pelo_scada(monkeypatch):
    voltas = [_regs(400, 6), [], _regs(406, 3)]
    certas = _regs(400, 6) + _regs(406, 3)
    monkeypatch.setattr(app, "_PV_SG_REGS", {})
    monkeypatch.setattr(app, "PV_SG_RELER_S", 0)
    monkeypatch.setattr(app._sg, "_paginas", lambda rota, p, g: voltas.pop(0))
    le = lambda: app._pv_sg_leituras("u", "inverter", "3", DIA)                      # noqa: E731
    assert repr(le()) == repr(certas[:6]) and repr(le()) == repr(certas[:6]) and repr(le()) == repr(certas)
    monkeypatch.setattr(app, "PV_SG_RELER_S", 60)
    assert repr(le()) == repr(certas)                                                # dentro do prazo: a cópia
    ent, = app._PV_SG_REGS.values()
    assert isinstance(ent["regs"], bytes) and ent["ts"] == 408.0


def test_trackers_do_pg(monkeypatch):
    t = lambda m: dt.datetime(2026, 10, 6, 10, m)                                    # noqa: E731
    linhas, buscas = [("TRK 1", t(0), -30.5, -31.0), ("TRK 1", t(5), None, -29.0), ("TRK 2", t(0), 12.0, None)], []

    class Cur:
        execute = staticmethod(lambda *a: buscas.append(a))
        fetchall = staticmethod(lambda: linhas)
    monkeypatch.setattr(app, "_pg_trk_curva_cache", {})
    monkeypatch.setattr(app, "_pg_conn", lambda: type("C", (), {"cursor": lambda s: Cur, "close": lambda s: None})())
    certa = {"TRK 1": {"alvo": [(t(0), -31.0), (t(5), -29.0)], "atual": [(t(0), -30.5)]}, "TRK 2": {"alvo": [], "atual": [(t(0), 12.0)]}}
    assert app._pg_trk_plant_curvas("7", DIA) == certa
    assert repr(app._pg_trk_plant_curvas("7", DIA)) == repr(certa) and len(buscas) == 1
    assert isinstance(app._pg_trk_curva_cache[("7", DIA, DIA)]["dados"], bytes)
    monkeypatch.setattr(app, "_pg_conn", lambda: 1 / 0)                              # o banco fora: vazio, com o motivo
    assert app._pg_trk_plant_curvas("8", DIA) == {} and app._pg_trk_plant_curvas("8", DIA) == {}
    assert "ZeroDivisionError" in app._pg_trk_curvas_erro("8", DIA) and app._pg_trk_curvas_erro("7", DIA) is None
