# -*- coding: utf-8 -*-
"""A usina parada falsa do domingo (27/12/2026). Com a SunOp pausada, seis usinas da Athon passaram a tarde na Sala como
"Usina sem produção", em vermelho: a pausa segura a última leitura boa, que era das 23h38 da véspera (potência zero, porque
era noite), e a régua da usina parada juntava o zero de ontem com o sol de agora. Leitura que não é do sol de hoje não
prova usina parada. A usina parada de verdade, com leitura do dia, segue vermelha."""
import json
import re
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path

import pytest

import app
import inicio_performance as ip
import sala_controle as S
from test_cos_retrato_18_12 import AL_PAROU, _info, _lg, _rollup
from test_sunop_teto_domingo import pausa_ligada  # noqa: F401 — a fixture que liga a pausa

TPL = (Path(__file__).resolve().parent.parent / "plataforma" / "templates" / "sala_controle.html").read_text(encoding="utf-8")
NODE = shutil.which("node")
DOMINGO = "2026-12-27 14:58:00"
NOITE_DE_DOMINGO = "2026-12-27 20:05:00"
SEGUNDA = "2026-12-28 14:58:00"
PAUSA = "SunOp pausada (domingo)"
CAUSA = PAUSA + " · última leitura 26/12 23:38"


def _segurada(**kw):
    """A linha da Athon que a pausa segurou, como estava no servidor em 27/12/2026 às 14:51."""
    r = {"usina": "MAB100", "plant_id": "MAB100", "fonte_strings": "SunOp", "retido": True, "pausa": "domingo",
         "sem_dados": False, "falha_comunicacao": False, "pot_med": 0.0, "pot_inv_med": 0, "inv_off": 0,
         "qtd_inversores": 50, "inv_esp": 50, "strings_ativas": 0, "str_esp": 599, "diferenca": -599, "temp_media": None,
         "ultima_leitura": "2026-12-26T23:38:55"}
    r.update(kw)
    return r


def _viva(**kw):
    """A usina que o supervisório leu agora: é ela que diz ao guarda que a frota está lendo fresco."""
    return _segurada(**dict({"usina": "CPP100", "plant_id": "CPP100", "fonte_strings": "scadaGridco", "retido": False,
                             "pausa": None, "pot_med": 2895.9, "strings_ativas": 248, "str_esp": 248, "diferenca": 0,
                             "ultima_leitura": "2026-12-27T14:55:00"}, **kw))


def _sala(monkeypatch, *linhas):
    """As usinas da Athon como o rollup as entrega à Sala (com a soma das fatias e o guarda de telemetria)."""
    _rollup(monkeypatch, [], {})
    monkeypatch.setattr(app, "_sunop_cache", {"payload": {"rows": list(linhas)}})
    return {u["plant_id"]: u for u in app._portfolio_rollup()}


# ── a leitura segurada diz por que está velha ────────────────────────────────────────────────────────────────────
def test_a_linha_segurada_leva_a_pausa_so_quando_e_a_sunop_que_le_a_usina(pausa_ligada, freeze_now):  # noqa: F811
    boa = _segurada(retido=False, pausa=None)
    scada = _viva(plant_id="JCD100", ultima_leitura="2026-12-27T13:55:00")
    cache = {"payload": {"rows": [boa, scada, _viva()]}}
    vazias = [{"plant_id": "MAB100", "sem_dados": True}, {"plant_id": "JCD100", "sem_dados": True}, _viva()]
    freeze_now(DOMINGO)
    por = {r["plant_id"]: r for r in app._athon_retem_linhas(vazias, cache)}
    assert (por["MAB100"]["retido"], por["MAB100"]["pausa"]) == (True, "domingo")
    # a que o supervisório lê também fica segurada, mas quem calou foi ele: não é a pausa da SunOp
    assert (por["JCD100"]["retido"], por["JCD100"]["pausa"]) == (True, None)
    assert boa["pausa"] is None and boa["retido"] is False                # a linha guardada não é alterada
    # na segunda a pausa acabou: a marca do domingo não fica grudada na linha que ainda segura por 30 min
    freeze_now("2026-12-28 00:02:00")
    ontem = {"payload": {"rows": [_segurada(ultima_leitura="2026-12-27T23:40:00"), _viva()]}}
    seg = {r["plant_id"]: r for r in app._athon_retem_linhas([vazias[0], _viva()], ontem)}["MAB100"]
    assert seg["retido"] is True and seg["pausa"] is None


def test_a_tabela_inteira_segurada_marca_cada_linha(pausa_ligada, freeze_now):  # noqa: F811
    freeze_now(DOMINGO)
    cache = {"payload": {"rows": [_segurada(retido=False, pausa=None), {"plant_id": "MTS100", "sem_dados": True}], "dados_ts": 0}}
    d = app._sunop_guarda_vazio(cache, [{"plant_id": "MAB100", "sem_dados": True}], "gridco", "teste")
    assert d["pausa"] == "domingo" and d["rows"][0]["pausa"] == "domingo" and d["rows"][0]["retido"] is True
    assert d["rows"][1] == {"plant_id": "MTS100", "sem_dados": True}      # a que nunca leu segue sem dado


@pytest.mark.parametrize("pausa,agora,leitura,marca", [
    ("domingo", "2026-12-27 00:02:00", "2026-12-24T09:12:00", None),      # muda desde quinta: a pausa não tem culpa
    ("domingo", DOMINGO, "2026-12-24T09:12:00", None),                    # e segue assim o domingo inteiro
    ("domingo", DOMINGO, "2026-12-26T10:00:00", None),                    # calou no sábado de manhã: idem
    ("domingo", "2026-12-27 00:02:00", "2026-12-26T18:05:00", "domingo"),  # o logger que dorme com o sol toda noite
    ("domingo", DOMINGO, "2026-12-26T18:05:00", "domingo"),               # também na volta que começa à tarde (reinício)
    ("teto", "2026-12-28 14:02:00", "2026-12-28T11:05:00", None),         # calou de dia, antes do teto
    ("teto", "2026-12-28 14:02:00", "2026-12-27T18:05:00", None),         # não acordou, e a SunOp leu a manhã toda
    ("teto", "2026-12-28 21:00:00", "2026-12-28T18:05:00", "teto"),       # teto à noite, o logger já dormia
])
def test_a_que_ja_estava_muda_antes_da_pausa_segue_sem_comunicacao(freeze_now, monkeypatch, pausa, agora, leitura, marca):
    """A pausa carimbava toda linha segurada: a usina calada havia três dias virava "SunOp pausada" e saía de "Crítico agora"
    e da conta do Início justamente no domingo."""
    monkeypatch.setattr(app, "_estado_da_usina", lambda nome: "PA")
    freeze_now(agora)
    muda = _segurada(retido=False, pausa=None, falha_comunicacao=True, ultima_leitura=leitura)
    seg = app._sunop_linha_retida(muda, pausa)
    assert (seg["retido"], seg["pausa"]) == (True, marca)
    assert app._sunop_linha_retida(seg, pausa)["pausa"] == marca          # a volta seguinte diz o mesmo
    it = app._macro_item("Athon", seg)
    if marca is None:
        assert (it["status"], it["causa"], "fonte_pausada" in it) == ("sem_comm", "Sem comunicação", False)
        assert ip.comunicacao({"grupos": [{"cliente": "Athon", "n_usinas": 1, "usinas": [it]}]})["n"] == 1
    elif agora == DOMINGO:
        assert it["causa"] == PAUSA + " · última leitura 26/12 18:05"


def test_a_os_de_religamento_nao_desliga_quem_so_a_pausa_deixou_sem_leitura(freeze_now):
    """Com uma OS de religamento aberta, a usina lida gerando às 14:48 virava "Usina desligada" às 16:55, só porque o teto do
    dia parou a leitura. A marca do analista e a usina que calou por conta própria seguem como antes."""
    agora = freeze_now("2026-12-28 16:55:00")
    rel = {app._nrm(app._macro_usina_nome("MAB100") or ""): {"folio": "15000", "ini": "2026-12-20"}}
    r = _segurada(pausa="teto", pot_med=2100.0, strings_ativas=599, diferenca=0, ultima_leitura="2026-12-28T14:48:00")
    assert app._usina_desligada_de(r, {}, rel, {}, agora) is None
    assert app._usina_desligada_de(dict(r, pausa=None, falha_comunicacao=True), {}, rel, {}, agora)["por"] == "os"
    assert app._usina_desligada_de(r, {"MAB100": {"texto": "manutenção"}}, rel, {}, agora)["por"] == "manual"


# ── o que a Sala diz da usina ────────────────────────────────────────────────────────────────────────────────────
def test_domingo_com_sol_a_leitura_da_vespera_nao_e_usina_parada(freeze_now, monkeypatch):
    freeze_now(DOMINGO)
    u = _sala(monkeypatch, _segurada(), _viva())["MAB100"]
    assert (u["status"], u["causa"], u["sev"]) == ("sem_comm", CAUSA, 3)
    assert u["strings_faltando"] == 0 and u["fonte_pausada"] == PAUSA
    assert u["ultima_leitura"] == "2026-12-26T23:38:55"                   # a hora de verdade, não a de agora


def test_na_pausa_a_leitura_de_sabado_com_sol_tambem_nao_vale(freeze_now, monkeypatch):
    """O teto do dia no sábado às 16h40 e o domingo em seguida: hoje ninguém leu a usina, parada ou gerando."""
    freeze_now(DOMINGO)
    boa = _segurada(plant_id="MTS100", usina="MTS100", pot_med=900.0, strings_ativas=520, str_esp=520, diferenca=0)
    us = _sala(monkeypatch, *[dict(r, ultima_leitura="2026-12-26T16:40:00") for r in (_segurada(), boa)], _viva())
    assert {(us[p]["status"], us[p]["causa"]) for p in ("MAB100", "MTS100")} == {("sem_comm", PAUSA + " · última leitura 26/12 16:40")}


def test_a_usina_parada_de_verdade_segue_vermelha(freeze_now, monkeypatch):
    freeze_now(SEGUNDA)
    u = _sala(monkeypatch, _segurada(retido=False, pausa=None, inv_off=50, ultima_leitura="2026-12-28T14:52:00"), _viva())["MAB100"]
    assert (u["status"], u["sev"]) == ("sem_producao", 0) and "50/50 inversores parados" in u["causa"]
    assert "fonte_pausada" not in u


def test_no_teto_do_dia_a_parada_lida_com_sol_segue_vermelha_e_diz_a_hora(freeze_now, monkeypatch):
    freeze_now(SEGUNDA)
    parada = _segurada(pausa="teto", ultima_leitura="2026-12-28T11:10:00")
    boa = _segurada(plant_id="MTS100", usina="MTS100", pausa="teto", pot_med=900.0, strings_ativas=520, str_esp=520, diferenca=0,
                    ultima_leitura="2026-12-28T14:00:00")
    us = _sala(monkeypatch, parada, boa, _viva(ultima_leitura="2026-12-28T14:55:00"))
    assert us["MAB100"]["status"] == "sem_producao"
    assert S.cor_porque(us["MAB100"]).endswith("É a leitura de 28/12 às 11:10: SunOp pausada (teto do dia).")
    assert us["MTS100"]["status"] == "ok"
    # passou de 2 h sem leitura nova: a que gerava deixa de ser verde, e a causa é a pausa, não a telemetria da usina
    freeze_now("2026-12-28 16:30:00")
    us = _sala(monkeypatch, parada, boa, _viva(ultima_leitura="2026-12-28T16:28:00"))
    assert (us["MTS100"]["status"], us["MTS100"]["sev"]) == ("sem_comm", 3)
    assert us["MTS100"]["causa"] == "SunOp pausada (teto do dia) · última leitura 14:00"
    assert us["MAB100"]["status"] == "sem_producao"


def test_a_noite_do_domingo_nada_se_julga(freeze_now, monkeypatch):
    """Era lilás, "Telemetria parada (última leitura 2026-12-26T23:38:55)", com a frota inteira sem sol."""
    freeze_now(NOITE_DE_DOMINGO)
    dorme = _viva(pot_med=0.0, strings_ativas=0, diferenca=-248, ultima_leitura="2026-12-27T20:01:00")
    # a segunda é o logger que dorme com o sol: chega mudo, e seguia lilás com as outras pausadas já em "Sem sol"
    us = _sala(monkeypatch, _segurada(), _segurada(usina="MTS200", plant_id="MTS200", falha_comunicacao=True,
                                                       ultima_leitura="2026-12-26T18:05:00"),
               _segurada(usina="TIM100", plant_id="TIM100", pausa=None, falha_comunicacao=True, ultima_leitura="2026-12-24T09:12:00"), dorme)
    for p in ("MAB100", "MTS200"):
        assert us[p]["status"] == "ok" and us[p]["causa"].startswith("Sem sol") and us[p]["strings_faltando"] == 0
    assert (us["TIM100"]["status"], us["TIM100"]["causa"]) == ("sem_comm", "Sem comunicação")       # muda desde quinta


def test_a_usina_do_supervisorio_que_calou_no_domingo_e_telemetria_parada(freeze_now, monkeypatch):
    freeze_now(DOMINGO)
    muda = _viva(plant_id="JCD100", usina="JCD100", retido=True, ultima_leitura="2026-12-27T11:20:00")
    u = _sala(monkeypatch, muda, _viva())["JCD100"]
    assert u["status"] == "sem_comm" and u["causa"].startswith("Telemetria parada")


# ── a mesma regra em qualquer fonte: a leitura feita sem sol não prova parada ────────────────────────────────────
@pytest.mark.parametrize("agora,leitura,status", [
    ("2026-12-28 09:00:00", "2026-12-27 19:10:00", "ok"),                 # tabela que parou na véspera: o guarda decide
    ("2026-12-28 07:50:00", "2026-12-28 04:50:00", "ok"),                 # o sol subiu e a leitura ainda é a da madrugada
    ("2026-12-28 09:00:00", "2026-12-28 08:52:00", "sem_producao"),       # lida com sol: parada
    ("2026-12-28 09:00:00", "2026-12-27 15:00:00", "sem_producao"),       # parada de ontem que segue sem mandar: idem
    ("2026-12-28 09:00:00", None, "sem_producao"),                        # sem a hora, a régua de sempre
    ("2026-12-28 09:00:00", "2026-12-28 09:20:00", "sem_producao"),       # relógio da fonte adiantado: idem
])
def test_a_hora_da_leitura_decide(freeze_now, agora, leitura, status):
    freeze_now(agora)
    it = app._macro_item("API PV", _segurada(pausa=None, retido=False, ultima_leitura=leitura))
    assert it["status"] == status
    if status == "ok":
        assert it["strings_faltando"] == 0 and it["sev"] == 5
        assert it["causa"].startswith("Sem sol na última leitura") and app._comm_status_ufv(it)["chave"] == "sem_sol"
        assert S.cor_porque(it).startswith("Verde: a última leitura, de ") and "sem sol" in S.cor_porque(it)


@pytest.mark.parametrize("uf,leitura,status", [
    ("PI", "2026-12-28 06:55:00", "sem_producao"),                        # o sol a 16 graus: a leitura vale, e a usina está parada
    ("PI", "2026-12-28 05:20:00", "ok"),                                  # o sol nascendo: não diz nada
    (None, "2026-12-28 06:55:00", "ok"),                                  # sem o estado, a janela fixa das 7h às 18h
])
def test_antes_das_7h_quem_decide_e_a_altura_do_sol(freeze_now, monkeypatch, uf, leitura, status):
    monkeypatch.setattr(app, "_estado_da_usina", lambda nome: uf)
    freeze_now("2026-12-28 07:10:00")
    it = app._macro_item("API PV", _segurada(pausa=None, retido=False, inv_off=12, qtd_inversores=12, ultima_leitura=leitura))
    assert it["status"] == status


def test_a_frase_diz_a_hora_de_brasilia_na_fonte_que_manda_utc(freeze_now):
    """A RenoGrid manda "…T07:40:00Z": a causa dizia 04:40 e a frase, 07:40, uma hora que ainda não tinha chegado."""
    assert S._quando("2026-12-28T07:40:00Z") == "28/12 às 04:40" and S._quando("2026-12-28T01:30:00Z") == "27/12 às 22:30"
    assert S._quando("2026-12-26T23:38:55") == "26/12 às 23:38" and S._quando("") == S._quando(None) == S._quando("ontemZ") == ""
    freeze_now("2026-12-28 07:05:00")
    it = app._macro_item("RenoGrid", _segurada(pausa=None, retido=False, ultima_leitura="2026-12-28T07:40:00Z"))
    assert "(04:40)" in it["causa"] and "28/12 às 04:40" in S.cor_porque(it)


def _barretos(freeze_now, agora, leitura, **kw):
    """Uma usina de duas plantas, a segunda com 2 inversores parados na leitura."""
    freeze_now(agora)
    ps = [app._macro_item("API PV", _segurada(**dict(dict(usina=u, plant_id=p, pausa=None, retido=False, pot_med=25.0,
                                                          pot_inv_med=25.0, inv_off=n, qtd_inversores=20, strings_ativas=200,
                                                          str_esp=200, diferenca=0, ultima_leitura=leitura), **kw)))
          for u, p, n in (("Barretos 1", 83, 0), ("Barretos 2", 84, 2))]
    v = min(ps, key=lambda x: x["sev"])
    app._somar_partes_da_usina(v, ps)
    return v


def test_a_soma_das_plantas_nao_poe_inversor_parado_na_usina_verde(freeze_now):
    v = _barretos(freeze_now, "2026-12-28 07:50:00", "2026-12-28 04:50:00")
    assert v["status"] == "ok" and v["causa"].startswith("Sem sol na última leitura") and v["inv_off"] == 2
    assert app._comm_status_ufv(v)["chave"] == "sem_sol" and "parado" not in S.cor_porque(v)
    v = _barretos(freeze_now, "2026-12-28 10:00:00", "2026-12-28 09:52:00")        # lida com sol: os parados valem
    assert (v["status"], v["causa"]) == ("critico", "2 inversor(es) parado(s)")
    v = _barretos(freeze_now, DOMINGO, "2026-12-26T23:38:55", pausa="domingo", retido=True)
    assert (v["status"], v["causa"]) == ("sem_comm", CAUSA)


def test_com_alerta_do_padrao_a_leitura_sem_sol_tambem_nao_conta_inversor_parado(freeze_now):
    alerta = {"status": "atencao", "dia": "2026-12-27", "cronicos": [],
              "alertas": [{"inv": "Inversor 1.6", "razao": 84.0, "base": 102.0, "delta": -18.0}]}
    freeze_now("2026-12-28 07:50:00")
    it = app._macro_item("API PV", _segurada(pausa=None, retido=False, inv_off=10, inv_padrao=alerta, ultima_leitura="2026-12-28 04:50:00"))
    assert it["status"] == "atencao" and "Inversor 1.6" in it["causa"] and "parado" not in it["causa"]
    v = _barretos(freeze_now, "2026-12-28 07:50:00", "2026-12-28 04:50:00", inv_padrao=alerta)
    assert v["status"] == "atencao" and "Inversor 1.6" in v["causa"] and "parado" not in v["causa"]


# ── quem lê esse status ──────────────────────────────────────────────────────────────────────────────────────────
def _pausada(freeze_now):
    freeze_now(DOMINGO)
    return app._macro_item("Athon", _segurada())


def test_a_frase_da_cor_diz_a_pausa_e_a_hora(freeze_now):
    assert S.cor_porque(_pausada(freeze_now)) == (
        "Lilás (sem leitura nova): SunOp pausada (domingo). A última leitura chegou em 26/12 às 23:38 e não diz se a usina "
        "está gerando agora.")


def test_a_marca_chega_a_entrada_e_sai_quando_a_sunop_volta(freeze_now, monkeypatch):
    it = _pausada(freeze_now)
    assert app._entrada_do_cos(it) == {"fonte_pausada": PAUSA}
    monkeypatch.setattr(app, "_ENTRADA_TR_VIVO", {"ts": 0.0, "epoch": None, "data": None})
    monkeypatch.setattr(app, "_trk_geo_annotate", lambda rows: [r.update(cliente="Athon") for r in rows])
    data = {"grupos": [{"cliente": "Athon", "fonte": "Athon", "fonte_id": "athon", "usinas": [
        {"usina": "MAB100", "plant_id": "MAB100", "status": "ok"}]}]}
    monkeypatch.setattr(app, "_portfolio_rollup", lambda: [dict(it)])
    d = app._entrada_tr_strings_ao_vivo(data, 1)
    u = d["grupos"][0]["usinas"][0]
    assert (u["status"], u["causa"], u["fonte_pausada"]) == ("sem_comm", CAUSA, PAUSA)
    freeze_now(SEGUNDA)
    viva = app._macro_item("Athon", _segurada(retido=False, pausa=None, pot_med=900.0, strings_ativas=599, diferenca=0,
                                              ultima_leitura="2026-12-28T14:55:00"))
    monkeypatch.setattr(app, "_portfolio_rollup", lambda: [viva])
    app._ENTRADA_TR_VIVO["ts"] = 0.0
    u = app._entrada_tr_strings_ao_vivo(d, 2)["grupos"][0]["usinas"][0]
    assert u["status"] == "ok" and "fonte_pausada" not in u


def test_a_fatia_da_usina_agrupada_leva_a_marca(freeze_now):
    it = _pausada(freeze_now)
    outra = app._macro_item("Athon", _segurada(plant_id="MAB200", usina="MAB200"))
    app._somar_partes_da_usina(it, [it, outra])
    assert [p["fonte_pausada"] for p in it["partes"]] == [PAUSA] * 2


def test_o_livro_de_comunicacao_diz_a_pausa(freeze_now):
    it = _pausada(freeze_now)
    s = app._comm_status_ufv(it)
    assert (s["chave"], s["detalhe"]) == ("sem_comm", CAUSA)
    assert CAUSA in json.dumps(app._comm_strings(it), ensure_ascii=False)


def test_o_inicio_da_performance_nao_conta_a_pausa_como_usina_sem_comunicacao():
    us = [{"usina": "MAB100", "status": "sem_comm", "fonte_pausada": PAUSA}, {"usina": "Sol 2", "status": "sem_comm"}]
    c = ip.comunicacao({"grupos": [{"cliente": "Athon", "n_usinas": 2, "usinas": us}]})
    assert c["n"] == 1 and [x["usina"] for x in c["linhas"]] == ["Sol 2"] and c["total"] == 2


def test_o_logger_do_cos_segue_valendo_e_a_frase_diz_a_pausa(freeze_now):
    """Com o logger do COS lendo a usina ao vivo há prova de agora: a cor é a dele, e a causa diz que a SunOp está pausada."""
    freeze_now("2026-12-18 14:08:00")                                     # o relógio do molde dos loggers
    it = app._macro_item("Athon", _segurada(ultima_leitura="2026-12-17T23:38:55"),
                         cos=_info(_lg("scada-mab", "MAB100", on=50, tot=50), pid="MAB100"))
    assert it["status"] == "ok" and it["causa"].startswith(PAUSA + ", última leitura 17/12 23:38 · ") and "COS" in it["causa"]
    f = S.cor_porque(it)
    assert f.startswith("Verde: SunOp pausada (domingo), com a última leitura em 17/12 às 23:38, mas o logger do COS lê")
    assert "É a leitura de" not in f                                      # já está dito


def test_na_usina_dividida_a_cor_do_logger_do_cos_nao_perde_os_parados(freeze_now):
    """Altair, 18/12 às 14:07: a API PV sem leitura desde 05:50 e o logger lendo 8 de 10 inversores. A hora da fonte trocava
    "2 inversor(es) parado(s)" por "Sem sol na última leitura", com a usina vermelha."""
    freeze_now("2026-12-18 14:08:00")
    for on, sit, status, frase in ((8, "GERANDO", "critico", "2 inversor(es) parado(s)"),
                                   (0, "PAROU", "sem_producao", "Sem produção · 10/20 inversores parados")):
        ps = [app._macro_item("API PV", _segurada(usina=f"Altair {n}", plant_id=n, pausa=None, retido=False, falha_comunicacao=True,
                                                  qtd_inversores=10, ultima_leitura="2026-12-18T05:50:00"),
                              cos=_info(_lg(f"alt{n}", f"Altair {n}", sit=s, on=o, tot=10,
                                            alarme=dict(AL_PAROU, inversores_fora=10 - o) if o < 10 else None),
                                        pid=str(n)))
              for n, o, s in ((1, on, sit), (2, 10, "GERANDO"))]
        v = min(ps, key=lambda x: x["sev"])
        app._somar_partes_da_usina(v, ps)
        assert (v["status"], v["inv_off"]) == (status, 10 - on), v
        assert v["causa"] == frase + " · a fonte sem leitura nova; a cor é a do logger do COS (14:05)"


# ── a tela ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _node(js):
    r = subprocess.run([NODE, "-"], input=js, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-600:]
    return json.loads(r.stdout)


@pytest.mark.skipif(not NODE, reason="node ausente")
def test_a_pausada_nao_entra_em_critico_agora():
    pega = lambda rx: re.search(rx, TPL).group(0)                         # noqa: E731
    casos = [{"st": "sem_comm", "pausa": PAUSA}, {"st": "sem_comm", "pausa": ""}, {"st": "sem_producao", "pausa": PAUSA},
             {"st": "critico"}, {"st": "ok", "pausa": PAUSA}]
    r = _node(pega(r"const pausada = .*;\n") + pega(r"const eCritica = .*;\n")
              + "console.log(JSON.stringify(%s.map(u => [pausada(u), eCritica(u)])));" % json.dumps(casos))
    assert r == [[True, False], [False, True], [False, True], [False, True], [False, False]]
    assert "crit = us.filter(eCritica).sort(" in TPL and '<td>${esc(pausada(u) ? u.pausa : SIT[u.st] || "—")}</td>' in TPL


@pytest.mark.skipif(not NODE, reason="node ausente")
def test_abrir_a_usina_com_a_leitura_segurada_nao_poe_strings_fora_na_lista():
    i = TPL.index("\nconst naConta = i =>") + 1
    js = """const D = {grupos: [{id: 'athon', usinas: ['MAB100', 'MTS100', 'CPP100'].map(u => ({u, sf: 0, sa: 0, pausa: u === 'MTS100' ? 'SunOp pausada (domingo)' : ''}))}],
  drill: {MAB100: {retido: true}, MTS100: {retido: false}, CPP100: {retido: false}}};
""" + TPL[i:TPL.index("\n// O DETALHE SEGURADO", i)] + """
['MAB100', 'MTS100', 'CPP100'].forEach(n => recontaStrings(n, 'athon', [{esp: 12, at: 9, dif: -3}]));
console.log(JSON.stringify(D.grupos[0].usinas.map(x => [x.sf, !!x.rec])));"""
    assert _node(js) == [[0, False], [0, False], [3, True]]


@pytest.mark.skipif(not NODE, reason="node ausente")
def test_a_copia_velha_do_detalhe_vale_como_segurada_e_diz_a_hora():
    """A primeira abertura traz a cópia guardada, às vezes de outro dia, e só então o servidor busca outra."""
    linha = re.search(r"dr\.inv = inv; delete dr\.cos;.*?\n.*?\n.*?\n", TPL).group(0)
    casos = [{"idade_s": 73974, "retido": True}, {"idade_s": 129600}, {"idade_s": 200}, {}, {"da_tabela": True, "idade_s": 2400, "lido_em": "09:10"}]
    r = _node("""const u = {u: 'MAB100', g: 'athon', pausa: ''}; let marcadas = 0;
const esperaNova = () => { marcadas++; };
const sai = (pl, calada) => { const dr = {}, inv = []; marcadas = 0; """ + linha + """
  return [dr.retido, Math.round((Date.now() - dr.em) / 1000), marcadas]; };
console.log(JSON.stringify([...""" + json.dumps(casos) + """.map(p => sai(p, false)), sai({idade_s: 129600}, true)]));""")
    assert [x[0] for x in r] == [True, True, False, False, False, True]
    assert [x[1] for x in r] == [73974, 129600, 200, 0, 2400, 129600]
    assert [x[2] for x in r] == [1, 1, 0, 0, 0, 0]                         # só a abertura espera a nova; a releitura não arma outra espera
    assert "(dr.retido && !dr.cos) || deOutroDia(dr) ? `<span" in TPL and ">leitura de ${new Date(dr.leu || dr.em).toLocaleString(" in TPL


def _segunda(js, hora=8):
    """O bloco da Sala que solta o detalhe segurado, na segunda 28/12/2026 às `hora`, com o relógio e a leitura de mentira."""
    i = TPL.index("const deOutroDia = dr =>")
    return _node("""const RD = Date, lidas = []; let relogio = [], hora = %d;
globalThis.Date = class extends RD { constructor(...a) { if (a.length) super(...a); else super(2026, 11, 28, hora, 0, 0); } };
const setTimeout = (f, ms) => relogio.push([f, ms]), passa = () => { const r = relogio; relogio = []; r.forEach(x => x[0]()); };
const lerUsina = (u, c) => lidas.push([u.u, c]), HOJE = '2026-12-28', FALHOU = {};
let SEL = {u: 'MAB100'};
const us = [], todas = () => us, D = {drill: {}};
const poe = (u, pausa, dr) => { us.push({u, g: 'athon', pausa}); if (dr) D.drill[u] = Object.assign({g: 'athon', em: +new RD(2026, 11, 28, 7, 55)}, dr); };
""" % hora + re.search(r"const isoDe = .*;\n", TPL).group(0) + TPL[i:TPL.index("\n// O QUE A PAUSA SEGURA NAS OUTRAS ABAS", i)] + "\n" + js)


@pytest.mark.skipif(not NODE, reason="node ausente")
def test_quando_a_pausa_acaba_o_detalhe_segurado_sai():
    r = _segunda("""
poe('MAB100', '', {retido: true}); poe('MTS100', '', {retido: true}); poe('SMT100', 'SunOp pausada (domingo)', {retido: true}); poe('CPP100', '', {});
soltaSeguradas(); const ficou = Object.keys(D.drill), primeira = lidas.slice();
passa(); const depois = lidas.length;                                       // ainda segurada em 6 s: relê
D.drill.MAB100.retido = false; passa(); passa();
console.log(JSON.stringify([ficou, primeira, depois, lidas.length, relogio.length]));""")
    # a aberta é relida, a outra sem pausa sai, a pausada fica como está e a de agora não se mexe
    assert r == [["MAB100", "SMT100", "CPP100"], [["MAB100", True]], 2, 2, 0]
    assert "recontaStrings(nome, dr.g, dr.inv); });\n    soltaSeguradas();\n" in TPL.replace("\r\n", "\n")


@pytest.mark.skipif(not NODE, reason="node ausente")
def test_a_espera_da_copia_nova_tem_fim_e_sai_com_a_usina_fechada():
    """Uma tentativa só, aos 6 s, se perdia quando os trackers da usina ainda não tinham respondido ou o servidor demorava mais
    para renovar: a cópia do sábado ficava até a volta de 5 min. E perguntar sem fim custaria a quem deixa a Sala aberta."""
    r = _segunda("""
poe('MAB100', '', {retido: true}); esperaNova(us[0]); const ms = relogio[0][1];
for (let k = 0; k < 12; k++) passa();
const teto = lidas.length; lidas.length = 0;
esperaNova(us[0]); passa(); SEL = {u: 'CPP100'}; passa();                   // foi a outra usina: a cópia velha sai
console.log(JSON.stringify([ms, teto, lidas.length, Object.keys(D.drill), relogio.length]));""")
    assert r == [6000, 5, 1, [], 0]


@pytest.mark.parametrize("hora,ficam,relidas", [(8, ["CPP100", "MAB100"], [["MAB100", True]]), (3, ["CPP100", "JCD100", "MAB100"], [])])
@pytest.mark.skipif(not NODE, reason="node ausente")
def test_o_detalhe_lido_ao_vivo_no_sabado_nao_passa_por_leitura_da_segunda(hora, ficam, relidas):
    """A Sala fica aberta de um dia para o outro. O que foi lido ao vivo no sábado não vem marcado como segurado: na segunda diz
    a hora e, com sol, é relido. O da leitura do logger do COS tem o caminho dele."""
    r = _segunda("""
const sabado = +new RD(2026, 11, 26, 10, 0);
poe('MAB100', '', {em: sabado}); poe('JCD100', '', {em: sabado}); poe('CPP100', '', {});
const velhos = us.map(u => deOutroDia(D.drill[u.u])).concat(deOutroDia({em: sabado, cos: {}}), deOutroDia({}));
soltaSeguradas(); console.log(JSON.stringify([velhos, Object.keys(D.drill).sort(), lidas]));""", hora)
    assert r == [[True, True, False, False, False], ficam, relidas]


@pytest.mark.skipif(not NODE, reason="node ausente")
def test_a_falha_da_pausa_nao_fica_no_lugar_da_leitura():
    r = _segunda("""
poe('MAB100', ''); poe('MRO100', 'SunOp pausada (domingo)'); poe('TIM100', '');
FALHOU.MAB100 = FALHOU.MRO100 = '2 lote(s) do last_values sem resposta: SunOp pausada (domingo)'; FALHOU.TIM100 = 'a fonte respondeu 500';
soltaSeguradas(); console.log(JSON.stringify(Object.keys(FALHOU)));""")
    assert r == ["MRO100", "TIM100"]
    assert "if (!dr && !FALHOU[u.u]) lerUsina(u);" in TPL                 # sem a falha, a aba lê sozinha


def _outras_abas(js):
    i = TPL.index("const trkIds = ")
    return _node("const HOJE = '2026-12-27', esc = s => String(s), dm = d => d.slice(8) + '/' + d.slice(5, 7);\n"
                 + TPL[i:TPL.index("\nconst AOVIVO", i)] + "\n" + js)


@pytest.mark.skipif(not NODE, reason="node ausente")
def test_sem_leitura_no_dia_a_aba_trackers_nao_diz_que_todos_seguem_o_alvo():
    """Jacundá 1 no domingo, 119 trackers que só a SunOp lê: a rota responde a curva vazia, e a aba dizia "0 parados" e
    "Todos os trackers seguindo o alvo"."""
    monta = re.search(r"if \(tk && tk\.tem_trackers !== false.*?\]\)\};", TPL, re.S).group(0)
    t = {"id": "Tracker 1", "status": "normal", "atual": None}
    casos = [{"total": 119, "parados": 0, "parados_com": 0, "parados_sem": 0, "severos": 0, "sem_comunicacao": True, "ultima_leitura": None, "trackers": [t]},
             {"total": 40, "parados": 2, "parados_com": 1, "parados_sem": 1, "severos": 3, "sem_comunicacao": False, "ultima_leitura": "2026-12-27 14:50", "trackers": [dict(t, atual=12.5)]},
             # o supervisório sem o histórico do dia diz "sem comunicação" na usina, mas mandou o ângulo de agora
             {"total": 8, "parados": 0, "parados_com": 0, "parados_sem": 0, "severos": 0, "sem_comunicacao": True, "ultima_leitura": "2026-12-27 14:50", "trackers": [dict(t, atual=3.0)]}]
    r = _outras_abas("const le = tk => { let t = {fora: true, l: []}; " + monta + " return t; };\nconsole.log(JSON.stringify("
                     + json.dumps(casos) + ".map((tk, k) => trkAgora(le(tk), {pausa: k ? '' : 'SunOp pausada (domingo)'}))));")
    assert r == ["nenhuma leitura hoje · SunOp pausada (domingo) · 119 trackers",
                 "2 parados (1 com ticket, 1 sem) · 3 com desvio severo · de 40 trackers · lido às 14:50",
                 "0 parados (0 com ticket, 0 sem) · 0 com desvio severo · de 8 trackers · lido às 14:50"]
    assert 'rec("agora", "Agora", trkAgora(tk, u),' in TPL
    assert re.search(r'\$\{tk\.mudo \? "A fonte não trouxe leitura de nenhum tracker desta usina hoje\."\s+: tk\.aguarda \? "Ninguém parado: '
                     r'[^"]+"\s+: "Todos os trackers seguindo o alvo\."\}', TPL)
    # e os cartões abaixo do gráfico saíam verdes, com "sem leitura no dia (sem comunicação)" no passar do mouse
    assert 'cor = COR_T[vazio && x.st === "normal" ? "sem_comunicacao" : x.st] || COR_T.normal;' in TPL


@pytest.mark.skipif(not NODE, reason="node ausente")
def test_a_estacao_do_sabado_nao_e_o_pico_de_hoje():
    lida = {"flags": [{"sensor": "GHI", "t": "zerado", "tipo": "crit"}], "sensores": {"poa": {"status": "ok", "pico": 987}},
            "spark": {"labels": ["12:00"], "poa": [987], "ghi": [900]}}
    r = _outras_abas("const l = " + json.dumps(lida) + """, de = (p, q) => etmDe({sunop_pausa: p}, Object.assign({ultima_leitura: q}, l));
console.log(JSON.stringify([de('domingo', '2026-12-26 23:55'), de('domingo', null), de('domingo', '2026-12-27 14:50'), de(null, '2026-12-24 09:00')]));""")
    # nem a irradiação, nem a curva, nem o clima de sábado (a aba Usina, 27/12/2026)
    vazia = {"pausa": True, "flags": [], "sens": {}, "x": [], "ghi": [], "poa": [], "tm": None, "c5": None, "ipoa": None, "ipoaAte": "", "clima": None}
    assert r[0] == dict(vazia, velha="26/12 às 23:55") and r[1] == dict(vazia, velha="sem data")
    # a que o supervisório leu hoje segue como sempre; a muda há dias num dia comum também não tem pico de hoje, só não é a pausa
    assert "velha" not in r[2] and r[2]["sens"]["poa"]["pico"] == 987 and len(r[2]["flags"]) == 1 and r[2]["lido"] == "14:50"
    assert r[3] == dict(vazia, velha="24/12 às 09:00", pausa=False)
    assert "else if (e.velha) h += `<div class=\"painel\"><h3>Estação solarimétrica · sem leitura hoje</h3>" in TPL


@pytest.mark.skipif(not NODE, reason="node ausente")
def test_na_lista_a_pausada_fica_abaixo_de_quem_tem_problema_de_verdade():
    pega = lambda rx: re.search(rx, TPL).group(0)                         # noqa: E731
    casos = [{"rot": "A", "st": "sem_comm", "pausa": PAUSA}, {"rot": "Z", "st": "sem_producao"}, {"rot": "Y", "st": "sem_comm"},
             {"rot": "B", "st": "ok"}, {"rot": "X", "st": "atencao"}, {"rot": "W", "st": "critico"}]
    r = _node(pega(r"const CRIT = .*;\n") + pega(r"const pausada = .*;\n") + pega(r"const pesoSit = .*;").split("//")[0]
              + "\nconsole.log(JSON.stringify(%s.sort((a, b) => pesoSit(a) - pesoSit(b)).map(u => u.rot)));" % json.dumps(casos))
    assert r[0] == "Y" and set(r[1:3]) == {"Z", "W"} and r[3:] == ["X", "A", "B"]
    assert "|| pesoSit(a) - pesoSit(b) ||" in TPL


# ── a rota do detalhe ───────────────────────────────────────────────────────
@pytest.mark.parametrize("motivo,fonte,retido", [("domingo", "SunOp", True), ("sem credencial", "SunOp", True),
                                                 (None, "SunOp", False), ("domingo", "scadaGridco", False)])
def test_a_primeira_resposta_do_detalhe_ja_diz_a_idade_e_a_pausa(monkeypatch, motivo, fonte, retido):
    """A resposta sai antes de a releitura em fundo registrar a falha: a 1ª abertura do domingo vinha sem marca nenhuma, e as
    strings da véspera entravam na lista como fora agora."""
    lido = time.time() - 73974
    bom = [{"id": "INV_1", "nome": "Inversor 1", "strings": []}]
    monkeypatch.setattr(app, "_so_plant_cache", {("gridco", "MAB100"): {"ts": lido, "inversores": bom, "lido": lido}})
    monkeypatch.setattr(app, "_so_plant_falha", {})
    monkeypatch.setattr(app, "_sunop_plant_get", lambda *a, **k: bom)     # serve a cópia; a releitura ainda não voltou
    monkeypatch.setattr(app, "_sunop_sem_rede", lambda inst="gridco": motivo)
    monkeypatch.setattr(app, "_athon_fonte", lambda *a, **k: fonte)
    with app.app.test_request_context("/api/sunop/plant/MAB100"):
        j = app.api_sunop_plant("MAB100").get_json()
    assert 73974 <= j["idade_s"] <= 73990 and j.get("retido", False) is retido
    assert (PAUSA in j["erro_releitura"]) if motivo == "domingo" and retido else (retido or "erro_releitura" not in j)


@pytest.mark.skipif(not NODE, reason="node ausente")
def test_a_ficha_da_usina_pausada_avisa_em_vez_de_dar_erro():
    """No ar, às 18:20 do domingo e logo depois de um reinício, a MAB100 dizia "Não consegui ler esta usina. 2 lote(s) do
    last_values sem resposta": sem sol a pausada é "ok", e o aviso só conhecia a de dia."""
    assert 'pausa: x.fonte_pausada || ""' in TPL
    assert 'u.pausa || u.fora ? `<div class="aviso"><b>Sem leitura nova da fonte</b>${semNova(u)}.' in TPL
    r = _node("const esc = s => s;\n" + "".join(re.search(rx, TPL).group(0) for rx in (r"const pausada = .*;\n", r"const semNova = .*;\n")) + """
const p = "SunOp pausada (domingo)", sem = "Sem sol na usina (fora da janela solar)";
console.log(JSON.stringify([semNova({st: "sem_comm", pausa: p, causa: p + " · última leitura 26/12 23:38"}), semNova({st: "ok", pausa: p, causa: sem}),
  semNova({st: "sem_comm", pausa: "", causa: "A fonte deixou de listar a usina"}), semNova({st: "sem_comm", pausa: "", causa: ""})]));""")
    assert r == [f" · {PAUSA} · última leitura 26/12 23:38", f" · {PAUSA}", " · A fonte deixou de listar a usina", ""]


def test_o_texto_da_pausa_nao_promete_a_ronda():
    """A ronda do WhatsApp acabou em 02/12/2026: "só a ronda busca" mandava esperar o que não vem mais."""
    assert app._sunop_pausa_rotulo("domingo") == PAUSA and app._sunop_pausa_rotulo("teto") == "SunOp pausada (teto do dia)"
    assert app._sunop_pausa_rotulo(None) == ""
    assert datetime(2026, 12, 27).weekday() == 6                          # o domingo dos casos é domingo
