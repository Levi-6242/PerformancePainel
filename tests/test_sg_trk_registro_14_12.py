# -*- coding: utf-8 -*-
"""Os trackers das usinas do scadaGridco (GreenYellow e Apolo) no REGISTRO de ocorrências (14/12/2026).

Item 5 da revisão das Ocorrências da Sala (Levi, 12/12/2026): a lateral mostrava trackers parados da GreenYellow e da
Apolo no tempo real e nenhum chegava às Ocorrências. A causa: as duas fontes montavam a aba de trackers e nunca
gravavam no registro (`trk_eventos.json`), que é de onde a régua das falhas tira as paradas. O registro passa a ser
gravado pelo worker com a MESMA curva que a aba já leu (nenhum pedido a mais ao supervisório, que opera as usinas).

Medido em produção com as curvas de 11 a 13/12/2026: os "parados" da lateral eram tracker SEM COMUNICAÇÃO (Castelo do
Piauí 94 a 98 dos 128, Demerval Lobão 25, Gravatá II os 48) — o registro os guarda como tal e eles não viram parada nem
perda (a regra de 01/10/2026). Parada só de quem fala e não gira.
"""
from datetime import datetime

import pytest

import app
import falhas_job
import sol

DIA = "2026-12-10"
CFG = {"id": "macaiba", "usina": "Macaiba 1"}


def _curvas(dia=DIA, preso="tracker-ncu1-011", mudo=None):
    """Dez trackers girando de −50° a +50° das 06h às 18h (passo de 5 min, o do `/historico`), um preso em 0° e, se
    pedido, um que a fonte lista sem leitura nenhuma. O formato é o do `_sg_trk_curvas_dia`."""
    def giro(m):
        return round(-50 + 100 * (m - 360) / 720, 1)
    quando = lambda m: datetime.strptime(f"{dia} {m // 60:02d}:{m % 60:02d}", "%Y-%m-%d %H:%M")   # noqa: E731
    pts = range(6 * 60, 18 * 60 + 1, 5)
    out = {f"tracker-ncu1-{i:03d}": {"atual": [(quando(m), giro(m)) for m in pts], "alvo": []} for i in range(1, 11)}
    out[preso] = {"atual": [(quando(m), 0.0) for m in pts], "alvo": []}
    if mudo:
        out[mudo] = {"atual": [], "alvo": []}
    return out


@pytest.fixture
def registro(monkeypatch):
    reg = {}
    monkeypatch.setattr(app, "_trk_eventos", reg)
    monkeypatch.setattr(app, "_trk_ev_save", lambda *a, **k: None)
    monkeypatch.setattr(app, "_MODO_WEB", False)
    return reg


def test_a_curva_da_aba_vira_registro_com_a_fonte(registro):
    app._sg_trk_registra("greenyellow", CFG, DIA, _curvas(mudo="tracker-ncu1-012"))
    ent = registro[DIA]["macaiba"]
    assert ent["fonte"] == "greenyellow" and ent["nome"] == "Macaiba 1"
    assert ent["cobertura"] >= 0.9 and ent["regua"] == app.REGUA_VER
    assert isinstance(ent["classes"], dict)
    # quem a fonte lista e não tem leitura no dia fica sem comunicação (não some, nem vira parado)
    assert "tracker-ncu1-012" in ent["sem_comunicacao"]
    # o formato é o do motor de eventos das outras fontes: a régua das falhas lê sem saber de onde veio
    assert all({"tracker", "parada"} <= set(e) for e in ent["eventos"])


def test_o_web_nao_grava_o_registro(registro, monkeypatch):
    monkeypatch.setattr(app, "_MODO_WEB", True)            # o registro é do worker; o web lê o que ele publicou
    app._sg_trk_registra("greenyellow", CFG, DIA, _curvas())
    assert registro == {}


def test_usina_sem_curva_nao_registra(registro):
    """Sem curva, a entrada vazia fecharia as paradas abertas da usina como se tivessem voltado (a regra das strings
    do scadaGridco, `_falhas_sg_varre`)."""
    app._sg_trk_registra("apolo", {"id": "gravata_ii_apolo", "usina": "Gravatá II"}, DIA, {})
    app._sg_trk_registra("apolo", {"id": "gravata_ii_apolo", "usina": "Gravatá II"}, DIA,
                         {"1": {"atual": [], "alvo": []}})
    assert registro == {}


def test_a_montagem_da_aba_grava_sem_pedir_de_novo_ao_supervisorio(registro, monkeypatch):
    hoje = app._sg.hoje()
    pedidos = []

    def curvas_dia(fonte, cfg, dia):
        pedidos.append((fonte, cfg["id"], dia))
        return _curvas(dia), {}
    monkeypatch.setattr(app, "_sg_trk_grupos", lambda fonte: [(CFG, "Macaiba 1")])
    monkeypatch.setattr(app, "_sg_trk_curvas_dia", curvas_dia)
    pl = app._build_sg_trk_payload("greenyellow")
    assert [r["plant_id"] for r in pl["rows"]] == ["macaiba"]
    assert pedidos == [("greenyellow", "macaiba", hoje)]              # uma leitura só: a da aba
    assert registro[hoje]["macaiba"]["fonte"] == "greenyellow"


def test_o_dia_que_a_tela_pede_nao_mexe_no_registro(registro, monkeypatch):
    """O dia passado que alguém abre na aba é leitura: o registro só é gravado pela montagem do worker."""
    monkeypatch.setattr(app, "_sg_trk_curvas_dia", lambda fonte, cfg, dia: (_curvas(dia), {}))
    app._sg_trackers_analise("greenyellow", CFG, DIA)
    assert registro == {}


def test_erro_no_registro_nao_derruba_a_aba(registro, monkeypatch):
    monkeypatch.setattr(app, "_sg_trk_grupos", lambda fonte: [(CFG, "Macaiba 1")])
    monkeypatch.setattr(app, "_sg_trk_curvas_dia", lambda fonte, cfg, dia: (_curvas(dia), {}))
    monkeypatch.setattr(app, "_trk_eventos_do_dia", lambda *a, **k: 1 / 0)
    pl = app._build_sg_trk_payload("greenyellow")
    assert [r["plant_id"] for r in pl["rows"]] == ["macaiba"] and registro == {}


# ── a régua das falhas ────────────────────────────────────────────────────────────────────────────────────────────
def _monta(trk, fim="2026-09-02"):
    return falhas_job.montar(app, sol, "2026-09-01", fim, geracao={}, str_store={}, trk_store=trk, book={},
                             hist_2c=lambda d: {}, mortas_curva={}, log=lambda m: None)


def _ent(fonte, classes, eventos, sc=()):
    return {"nome": "Macaiba 1", "cobertura": 1.0, "classes": classes, "eventos": eventos, "sem_comunicacao": list(sc),
            "fonte": fonte}


def test_a_parada_sai_com_a_fonte_que_o_registro_gravou():
    """Sem a fonte na lista da régua, o id em texto caía na regra do formato (`fonte_pelo_id`) e saía "Athon"."""
    ev = [{"tracker": "tracker-ncu1-011", "parada": "08:00", "retorno": None, "desvio": 35.0}]
    for fonte in ("greenyellow", "apolo"):
        p = _monta({"2026-09-01": {"macaiba": _ent(fonte, {"tracker-ncu1-011": {"status": "parado"}}, ev)}})
        rows = p["trackers"]["rows"]
        assert [(r["fonte"], r["plant_id"], r["usina"], r["tracker"]) for r in rows] == \
            [(fonte, "macaiba", "Macaiba 1", "tracker-ncu1-011")]


def test_tracker_mudo_do_supervisorio_nao_vira_parada_nem_frota_parada():
    """A Gravatá II de 11 a 13/12/2026: os 48 trackers com a curva travada e sem comunicação. Não é parada (não se sabe
    onde o tracker está), não tem perda e não faz o dia de frota parada; fica na lista dos sem comunicação."""
    nomes = [str(i) for i in range(1, 49)]
    ent = _ent("apolo", {n: {"status": "parado"} for n in nomes},
               [{"tracker": n, "parada": "07:30", "retorno": None, "desvio": 40.0} for n in nomes], sc=nomes)
    ent["nome"] = "Gravatá II"
    p = _monta({d: {"gravata_ii_apolo": dict(ent)} for d in ("2026-09-01", "2026-09-02")})
    t = p["trackers"]
    assert t["rows"] == [] and t["frota_parada"] == []
    sc = t["sem_comunicacao"]
    assert len(sc) == 48 and {x["fonte"] for x in sc} == {"apolo"} and {x["usina"] for x in sc} == {"Gravatá II"}
