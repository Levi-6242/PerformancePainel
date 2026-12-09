# -*- coding: utf-8 -*-
"""O tracker parado da Athon/Axis chega ao App de Campo com o NÚMERO dele, não como "Tracker 999" (08/12/2026).

Levi, 08/12/2026: "Pq [...] a parte de trackers na parte de rondas quando tem tracker parado mostra o tracker 999, o que
tá faltando?". Faltava o próprio tracker: desde 29/09 a Entrada conta os parados da Athon/Axis pelo RESUMO que o worker
publica (`_entrada_trk_do_resumo`), e o resumo só trazia QUANTOS (o `_build_sunop_trk_payload` tirava a lista). Desde 05/11
essa mesma linha vai ao App pelo /api/campo/parados: sem o `tracker`, o `_pv_trk_num(None)` dava 999 e o App juntava
todos os parados da usina num item só, "Tracker 999 · N registros com este número na plataforma, sem o inversor".
Agora o resumo leva a lista compacta dos parados (id, ângulo, alvo, ticket) e a Entrada monta uma linha por tracker."""
import app


def _trk(i, status, **kw):
    return dict({"id": "Tracker %d" % i, "status": status, "atual": 10.0 + i, "alvo": 30.0, "disparidade": 20.0 - i,
                 "na_planilha": False, "ticket_status": None, "ticket_usina": False}, **kw)


ANALISE = {
    "MRO100": {"usina": "Marituba", "plant_id": "MRO100", "parados": 2, "parados_com": 1, "parados_sem": 1,
               "severos": 0, "medios": 0, "leves": 0, "desvios": 0, "atrasos": 0, "total": 4,
               "trackers": [_trk(3, "parado", na_planilha=True, ticket_status="Parado"), _trk(7, "parado"),
                            _trk(1, "normal"), _trk(2, "desvio")]},
    "CPP100": {"usina": "Capitão Poço", "plant_id": "CPP100", "parados": 0, "parados_com": 0, "parados_sem": 0,
               "severos": 0, "medios": 0, "leves": 0, "desvios": 0, "atrasos": 0, "total": 1,
               "trackers": [_trk(1, "normal")]},
}


def _payload(monkeypatch):
    monkeypatch.setattr(app, "ensure_sunop_meta", lambda inst="gridco": None)
    monkeypatch.setattr(app, "_sunop_meta_monitorada", lambda inst: {p: {"trackers": {"x": 1}} for p in ANALISE})
    monkeypatch.setattr(app, "_sunop_trk_curvas_varias", lambda *a, **k: None)
    monkeypatch.setattr(app, "_sunop_trackers_plant_curva",
                        lambda p, inst="gridco", data=None: {k: (list(v) if k == "trackers" else v)
                                                             for k, v in ANALISE[p].items()})
    monkeypatch.setattr(app, "_sunop_disp_hoje", lambda inst: {})
    return app._build_sunop_trk_payload("gridco")


def _resumo(monkeypatch, payload):
    monkeypatch.setattr(app, "_si", lambda inst: {"trk_cache": {"payload": payload, "ts": app.time.time()}})
    monkeypatch.setattr(app, "_trk_parado_desde_hist", lambda pid, trk, parado_agora=False: "2026-12-08T07:10")
    return app._entrada_trk_do_resumo("gridco")


def test_o_resumo_leva_so_os_parados_compactos(monkeypatch):
    rows = {r["plant_id"]: r for r in _payload(monkeypatch)["rows"]}
    assert "trackers" not in rows["MRO100"]                       # o overview continua sem a lista completa
    assert [t["id"] for t in rows["MRO100"]["parados_lista"]] == ["Tracker 3", "Tracker 7"]
    assert rows["CPP100"]["parados_lista"] == []


def test_a_entrada_monta_uma_linha_por_tracker_com_o_numero(monkeypatch):
    linhas = _resumo(monkeypatch, _payload(monkeypatch))
    assert [l["tracker"] for l in linhas] == ["Tracker 3", "Tracker 7"]
    assert all(l["usina"] == "Marituba" and l["plant_id"] == "MRO100" for l in linhas)
    l7 = next(l for l in linhas if l["tracker"] == "Tracker 7")
    assert (l7["atual"], l7["alvo"], l7["parado_desde"]) == (17.0, 30.0, "2026-12-08T07:10")


def test_a_contagem_e_o_com_os_seguem_iguais_ao_resumo(monkeypatch):
    pl = _payload(monkeypatch)
    linhas = _resumo(monkeypatch, pl)
    mro = next(r for r in pl["rows"] if r["plant_id"] == "MRO100")
    assert len(linhas) == mro["parados"]                           # o card da Entrada conta o mesmo
    assert sum(1 for l in linhas if l["ticket_status"]) == mro["parados_com"]


def test_o_app_recebe_o_numero_e_nao_999(monkeypatch):
    monkeypatch.setattr(app, "_campo_fracttal", lambda nome: "")
    linhas = _resumo(monkeypatch, _payload(monkeypatch))
    nums = sorted(app._campo_trk_linha(l)["tracker"] for l in linhas)
    assert nums == [3, 7]
    assert 999 not in nums


def test_resumo_antigo_sem_lista_ainda_conta(monkeypatch):
    """O snapshot de antes do deploy (sem `parados_lista`) segue contando, até o worker publicar o resumo novo (2 min)."""
    velho = {"rows": [{"usina": "Marituba", "plant_id": "MRO100", "parados": 2, "parados_com": 1}]}
    linhas = _resumo(monkeypatch, velho)
    assert len(linhas) == 2 and sum(1 for l in linhas if l["ticket_status"]) == 1


# ── 08/12/2026, Levi: "sem comunicação pode aparecer também [...] não precisa ser só status 100% parado" e "o que tiver
#    dado de tracker na fonte dos dados, a gente precisa trazer". O motor de trackers (o mesmo das fontes todas) já marca
#    o `sem_comunicacao` de cada tracker; a lista só pegava o status "parado" e o mudo (status "normal") ficava de fora:
#    48 trackers da Gravatá II (Apolo) às 17:50 de 08/12. Agora a lista da Entrada, que vai ao App, leva os dois; a
#    contagem de PARADOS do card não muda. ──────────────────────────────────────────────────────────────────────────────
from test_campo_parados import entrada, _usina   # noqa: E402,F401  (o mesmo mundo de mentira da Entrada)


def test_a_regra_de_quem_vai_a_lista():
    assert app._trk_vai_a_lista({"status": "parado"}) == (True, False)
    assert app._trk_vai_a_lista({"status": "parado", "sem_comunicacao": True}, True) == (True, False)
    assert app._trk_vai_a_lista({"status": "normal", "sem_comunicacao": True}, True) == (True, True)
    assert app._trk_vai_a_lista({"status": "severo", "sem_comunicacao": True}, True) == (True, True)
    assert app._trk_vai_a_lista({"status": "normal", "sem_comunicacao": True})[0] is False   # sem pedir, como antes
    assert app._trk_vai_a_lista({"status": "severo"}, True)[0] is False                      # desvio não é parada


def test_o_resumo_da_athon_leva_o_sem_comunicacao_sem_parado_desde(monkeypatch):
    lst = [_trk(1, "parado"), _trk(2, "normal", sem_comunicacao=True), _trk(3, "normal")]
    comp = app._sunop_parados_compactos(lst)
    assert [(t["id"], bool(t.get("so_sem_com"))) for t in comp] == [("Tracker 1", False), ("Tracker 2", True)]
    pl = {"rows": [{"usina": "Marituba", "plant_id": "MRO100", "parados": 1, "parados_com": 0, "parados_lista": comp}]}
    linhas = _resumo(monkeypatch, pl)
    l2 = next(l for l in linhas if l["tracker"] == "Tracker 2")
    assert l2["so_sem_com"] is True and l2["sem_comunicacao"] is True and l2["parado_desde"] is None


def test_scada_traz_o_mudo_so_quando_pedido(monkeypatch):
    pl = {"dia": app._sg.hoje(), "por_pid": {"7": {"usina": "Gravatá II", "trackers": [
        {"id": "12", "status": "normal", "sem_comunicacao": True}, {"id": "13", "status": "parado"},
        {"id": "14", "status": "normal"}]}}}
    monkeypatch.setitem(app._SG_TRK_CACHE["apolo"], "payload", pl)
    monkeypatch.setattr(app, "_trk_geo_annotate", lambda rows: rows)
    assert [r["tracker"] for r in app._sg_parados_rows("apolo")] == ["13"]          # a aba e as telas: como antes
    com = app._sg_parados_rows("apolo", com_sem_com=True)
    assert [(r["tracker"], bool(r.get("so_sem_com"))) for r in com] == [("12", True), ("13", False)]


def test_a_thopen_usa_a_analise_que_a_volta_ja_fez(monkeypatch):
    det = {"date": "2026-12-08", "plantas": {"33": {"plant_id": "33", "usina": "Ipixuna 2", "trackers": [
        {"id": "TRK-12", "status": "parado"}, {"id": "TRK-2", "status": "normal", "sem_comunicacao": True}]}}}
    monkeypatch.setattr(app, "_pg_trk_default_date", lambda: "2026-12-08")
    monkeypatch.setattr(app, "_swr", lambda cache, fn, force=False: {"rows": [{"plant_id": "33"}]})
    monkeypatch.setattr(app, "_pg_trk_det_cache", {"payload": det, "ts": app.time.time()})
    monkeypatch.setattr(app, "_trk_parado_desde_hist", lambda *a, **k: None)
    monkeypatch.setattr(app, "_trk_geo_annotate", lambda rows: rows)

    def _nao(*a, **k):
        raise AssertionError("refez a análise no banco")
    monkeypatch.setattr(app, "_pg_trackers_analise", _nao)
    assert [r["tracker"] for r in app._pg_parados_rows()] == ["TRK-12"]
    assert [r["tracker"] for r in app._pg_parados_rows(com_sem_com=True)] == ["TRK-2", "TRK-12"]
    # a cópia velha (mais de 15 min) não vale: aí calcula na hora, como antes
    monkeypatch.setattr(app, "_pg_trk_det_cache", {"payload": det, "ts": app.time.time() - app.PG_TRK_DET_VALE_S - 5})
    vivas = []
    monkeypatch.setattr(app, "_pg_trackers_analise", lambda pid, d: vivas.append(pid) or det["plantas"]["33"])
    app._pg_parados_rows()
    assert vivas == ["33"]


def test_o_sem_comunicacao_vai_ao_app_mas_nao_conta_como_parado(entrada):
    entrada.setattr(app, "_pg_parados_rows", lambda *a, **k: [
        {"plant_id": 33, "usina": "Ipixuna 2", "tracker": "TRK-12", "sem_comunicacao": False},
        {"plant_id": 33, "usina": "Ipixuna 2", "tracker": "TRK-2", "sem_comunicacao": True, "so_sem_com": True}])
    saida = app._entrada_tempo_real_build()
    ipx = _usina(app._CAMPO_PARADOS["data"], "Ipixuna 2")
    assert [(t["tracker"], t["status"]) for t in ipx["parados"]] == [(2, "sem_comunicacao"), (12, "parado")]
    card = next(g for g in saida["grupos"] if g["fonte"] == "Thopen")
    assert card["trk_parados"] == 1                                         # o card conta só o parado


def test_a_fonte_que_estoura_o_prazo_usa_a_lista_que_terminou_depois(entrada):
    import threading
    solta = threading.Event()
    rodadas = []

    def _lenta(*a, **k):
        rodadas.append(1)
        if len(rodadas) == 1:
            solta.wait(5)                                                   # a 1ª passa do prazo (1 s) e termina depois
        return [{"plant_id": 33, "usina": "Ipixuna 2", "tracker": "TRK-%d" % (10 + len(rodadas)),
                 "sem_comunicacao": False}]
    entrada.setattr(app, "_pg_parados_rows", _lenta)
    s1 = app._entrada_tempo_real_build()
    assert "Thopen" in s1["fontes_pendentes"]                               # 1ª montagem: não veio no prazo
    solta.set()
    for _ in range(50):
        if "Thopen" in app._ENTRADA_TRK_TARDIO:
            break
        app.time.sleep(0.05)
    assert app._ENTRADA_TRK_TARDIO["Thopen"]["rows"][0]["tracker"] == "TRK-11"

    def _trava(*a, **k):
        solta2.wait(5)
        return []
    solta2 = threading.Event()
    entrada.setattr(app, "_pg_parados_rows", _trava)
    s2 = app._entrada_tempo_real_build()                                    # 2ª: estoura de novo, usa a que terminou
    solta2.set()
    ipx = _usina(app._CAMPO_PARADOS["data"], "Ipixuna 2")
    assert ipx["falhou"] is False and ipx["atrasado"] is True
    assert [t["tracker"] for t in ipx["parados"]] == [11]
    assert "Thopen" not in s2["fontes_pendentes"]
    card = next(g for g in s2["grupos"] if g["fonte"] == "Thopen")
    assert card["trk_atrasado"] is True and card["trk_parados"] == 1


def _com_semp(entrada):
    mc = app._macro_cache["data"]["usinas"] + [
        {"usina": n, "plant_id": pid, "status": "ok", "strings_faltando": 0, "cliente": "SEMP", "fonte": "SEMP",
         "ultima_leitura": "2026-12-08T23:05"} for n, pid in (("Tucano 1", 18758732), ("Tucano 2", 18768694))]
    entrada.setattr(app, "_macro_cache", {"ts": 0.0, "data": {"usinas": mc}, "warming": False})


def test_a_semp_vem_pela_api_pv_e_chega_ao_app(entrada):
    """A SEMP (Tucano 1 e 2, 40 trackers cada) é lida na varredura da API PV, mas o card dela é "SEMP": a lista do App
    só aceitava card de fonte de trackers e pulava a SEMP, com parado ou sem (09/12/2026)."""
    _com_semp(entrada)
    entrada.setattr(app, "_pv_parados_rows", lambda *a, **k: [
        {"plant_id": 18758732, "usina": "Tucano 1", "tracker": "TRK 7", "sem_comunicacao": False,
         "parado_desde": "2026-12-08T10:00:00"}])
    saida = app._entrada_tempo_real_build()
    d = app._CAMPO_PARADOS["data"]
    t1, t2 = _usina(d, "Tucano 1"), _usina(d, "Tucano 2")
    assert t1["fonte"] == "SEMP" and t1["falhou"] is False
    assert [t["tracker"] for t in t1["parados"]] == [7]
    assert t2["falhou"] is False and t2["n_parados"] == 0                   # lida e sem parado: zero de verdade
    assert ("SEMP", "SEMP", "Tucano 1") in app._CAMPO_PARADOS["por_fonte"]["API PV"]["listas"]
    card = next(g for g in saida["grupos"] if g["fonte"] == "SEMP")
    assert card["trk_parados"] == 1                                         # o card já contava; não muda


def test_a_semp_sem_a_api_pv_sai_como_falhou(entrada):
    _com_semp(entrada)

    def _caiu(*a, errout=None, **k):
        if errout is not None:
            errout["erro"] = "API PV fora"
        return []
    entrada.setattr(app, "_pv_parados_rows", _caiu)
    app._entrada_tempo_real_build()
    t1 = _usina(app._CAMPO_PARADOS["data"], "Tucano 1")
    assert t1["falhou"] is True and "parados" not in t1                    # nunca zero no lugar de "não li"
