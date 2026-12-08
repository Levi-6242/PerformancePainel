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
