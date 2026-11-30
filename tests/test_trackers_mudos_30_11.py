# -*- coding: utf-8 -*-
"""O tracker MUDO do dia = sem comunicação, e não some (30/11/2026).

Jacundá 1 (JCD100, SunOp), desde 28/11/2026: 60 dos 119 trackers (1 a 36 e 61 a 84) pararam de mandar a posição. O
catálogo da SunOp seguia com os 119, a curva vinha com 59, a lista dizia "normal" para os 60 e o gráfico da Sala
mostrava "59 de 59" (Levi: "a usina tem 119 trackers porém só está mostrando 59"). A usina inteira muda (MTS100) segue
sendo a usina sem comunicação, sem marca tracker a tracker.
"""
import app


def _curva(passo=10):
    return [f"2026-11-28T{m // 60:02d}:{m % 60:02d}:00" for m in range(6 * 60, 18 * 60 + 1, passo)]


def _frota(ids):
    xs = _curva()
    return {i: [{"x": x, "y": round(-50 + 100 * k / (len(xs) - 1), 2)} for k, x in enumerate(xs)] for i in ids}


def test_mudos_sao_os_sem_ponto_com_a_frota_lendo():
    g = _frota(["Tracker 37", "Tracker 38"])
    g["Tracker 2"] = []                                   # a fonte devolve a chave vazia (2C, Banco)
    assert app._trk_mudos(g, ["Tracker 1", "Tracker 2", "Tracker 37", "Tracker 38"]) == {"Tracker 1", "Tracker 2"}


def test_usina_inteira_muda_nao_marca_tracker_a_tracker():
    assert app._trk_mudos({}, ["Tracker 1", "Tracker 2"]) == set()
    assert app._trk_mudos({"Tracker 1": [], "Tracker 2": []}, ["Tracker 1", "Tracker 2"]) == set()


def test_regua_unica_marca_o_mudo_sem_comunicacao_e_nao_parado():
    g = _frota([f"Tracker {i}" for i in range(37, 47)])
    lst = [{"id": f"Tracker {i}", "atual": None, "alvo": None, "status": "normal"} for i in (1, 2)] + \
          [{"id": n, "atual": pts[-1]["y"], "alvo": None, "status": "normal"} for n, pts in g.items()]
    par, *_ = app._trk_status_from_curva(lst, g)
    por = {t["id"]: t for t in lst}
    assert por["Tracker 1"]["sem_comunicacao"] and por["Tracker 2"]["sem_comunicacao"]
    assert por["Tracker 1"]["status"] != "parado" and par == 0      # sem comunicação não é parado (Levi, 01/10)
    assert not any(por[f"Tracker {i}"]["sem_comunicacao"] for i in range(37, 47))


def test_grafico_lista_o_mudo_e_conta_sem_comunicacao():
    g = _frota([f"Tracker {i}" for i in range(37, 47)])
    trackers = [{"id": "Tracker 1", "x": [], "y": []}] + \
               [{"id": n, "x": [p["x"] for p in pts], "y": [p["y"] for p in pts]} for n, pts in g.items()]
    payload = {}
    app._trk_chart_aplica_status(trackers, g, payload)
    assert len(trackers) == 11
    assert trackers[0]["sem_comunicacao"] and trackers[0]["status"] == "normal"
    assert payload["sem_comunicacao_n"] == 1 and payload["parados"] == 0


def test_registro_do_dia_guarda_o_mudo_pelo_catalogo():
    g = _frota([f"Tracker {i}" for i in range(37, 47)])
    res = app._trk_eventos_do_dia("JCD100", "JCD100", "28/11/2026", curve=g,
                                  todos=["Tracker 1", "Tracker 2"] + list(g))
    assert {"Tracker 1", "Tracker 2"} <= set(res["sem_comunicacao"])
    assert not set(res["sem_comunicacao"]) & set(g)


def test_rota_do_grafico_da_sunop_nao_some_com_o_mudo(monkeypatch):
    g = _frota([f"Tracker {i}" for i in range(37, 47)])
    trk = {f"TRK_{i}": {"atual": f"JCD100.TRK_{i}.MEDIDAS.POSAT", "alvo": f"JCD100.TRK_{i}.MEDIDAS.POSAL"}
           for i in [1, 2] + list(range(37, 47))}
    posat = {f"TRK_{i}": [(p["x"], p["y"]) for p in g[f"Tracker {i}"]] for i in range(37, 47)}
    monkeypatch.setattr(app, "DASH_PASSWORD", "")
    monkeypatch.setattr(app, "ensure_sunop_meta", lambda inst="gridco": None)
    monkeypatch.setitem(app._si("gridco")["meta"], "JCD100", {"trackers": trk})
    monkeypatch.setattr(app, "_sunop_trk_curvas", lambda p, d, inst="gridco": {"posat": posat, "posal": {}})
    monkeypatch.setattr(app, "_trk_parados_antes", lambda *a, **k: None)
    j = app.app.test_client().get("/api/sunop/trackers/JCD100/chart?ini=2026-11-28&fim=2026-11-28").get_json()
    ids = [t["id"] for t in j["trackers"]]
    assert len(ids) == 12 and ids[:2] == ["Tracker 1", "Tracker 2"]
    assert j["sem_comunicacao_n"] == 2 and j["trackers"][0]["x"] == []


def test_sala_mostra_quantos_estao_sem_leitura():
    html = open(app.os.path.join(app._AQUI, "templates", "sala_controle.html"), encoding="utf-8").read()
    assert "sem leitura no dia" in html
    assert "if (!v || !v.p.length) return null;" in html          # série vazia não vai ao gráfico
