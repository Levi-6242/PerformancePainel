# -*- coding: utf-8 -*-
"""As duas maiores curvas do worker guardadas num bloco só da memória (25/12/2026; `compacto.py`).

Às 18:45 de 25/12 o worker tinha ~1,8 GB já soltos que o Linux não recolhia: os pontos guardados, milhões de objetos
pequenos, ficavam espalhados no meio do que foi solto e prendiam as páginas. A curva por inversor do supervisório
(`_sg_curvas`, 281 MB) e a do dia da combiner (`_pv_comb_cache`, 269 MB) passam a um bloco cada. O que se prova aqui: quem
lê recebe exatamente os mesmos dados de antes, e no cache não fica ponto solto."""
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
