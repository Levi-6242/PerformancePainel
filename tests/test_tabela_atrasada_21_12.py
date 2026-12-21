# -*- coding: utf-8 -*-
"""A TABELA ATRASADA NÃO É A USINA CALADA (21/12/2026). O worker não refez a tabela da API PV das 13:15 às 18:15 e o guarda
da telemetria pôs 64 usinas em "Telemetria parada", todas com leitura fresca na hora em que a tabela foi montada."""
import time
from datetime import datetime

import pytest

import app
import sala_controle


def _u(nome, ult, fonte="API PV", **k):
    return {"usina": nome, "fonte": fonte, "status": "ok", "sev": 5, "ultima_leitura": ult, "strings_faltando": 0,
            "causa": "Normal", **k}


def test_leitura_velha_por_causa_da_tabela_nao_vira_sem_comunicacao(freeze_now):
    freeze_now("2026-12-21 16:15:00")
    banco = _u("Aparecida 3", "2026-12-21 16:10:00", "Thopen")
    lendo = _u("Altair", "2026-12-21 13:11:00", strings_faltando=3)
    calada = _u("Sapopema", "2026-12-21 09:40:00")
    junta = _u("Tanabi", "2026-12-21 13:09:00", partes=[
        {"plant_id": 1, "status": "ok", "ultima_leitura": "2026-12-21 13:09:00", "strings_faltando": 1},
        {"plant_id": 2, "status": "ok", "ultima_leitura": "2026-12-21 08:00:00", "strings_faltando": 1}])
    app._guarda_telemetria_parada([banco, lendo, calada, junta], None, {"API PV": (3.0, "13:15")})
    assert (lendo["status"], lendo["strings_faltando"], lendo["tabela_de"]) == ("ok", 3, "13:15")
    assert calada["status"] == "sem_comm" and "tabela_de" not in calada      # já estava calada quando a tabela saiu
    p1, p2 = junta["partes"]
    assert (p1["status"], p1["tabela_de"], p2["status"]) == ("ok", "13:15", "sem_comm")
    assert "tabela_de" not in banco


def test_sem_atraso_da_tabela_o_guarda_e_o_de_antes(freeze_now):
    freeze_now("2026-12-21 16:15:00")
    for tabelas in (None, {}, {"Athon": (3.0, "13:15")}):
        fresca, velha = _u("A", "2026-12-21 16:10:00"), _u("B", "2026-12-21 13:11:00")
        app._guarda_telemetria_parada([fresca, velha], None, tabelas)
        assert velha["status"] == "sem_comm" and "tabela_de" not in velha


def test_a_idade_de_cada_tabela(monkeypatch):
    agora = time.time()
    monkeypatch.setattr(app, "_cache", {"payload": {"rows": []}, "ts": agora - 5 * 3600})
    monkeypatch.setattr(app, "_sunop_cache", {"payload": {"rows": []}, "ts": agora - 300})
    monkeypatch.setattr(app, "_axis_cache", {"payload": {"rows": []}, "ts": agora - 7200})
    monkeypatch.setattr(app, "_axs_cache", {"payload": {"rows": []}, "ts": agora - 60})
    monkeypatch.setattr(app, "_semp_cache", {"payload": None, "ts": 0.0})
    d = app._macro_atraso_tabelas(agora)
    assert d["API PV"][0] == pytest.approx(5.0) and d["Axis"][0] == pytest.approx(2.0)
    assert d["API PV"][1] == datetime.fromtimestamp(agora - 5 * 3600).strftime("%H:%M")
    assert "Athon" not in d and "SEMP" not in d


def test_a_frase_da_cor_diz_de_quando_e_a_leitura():
    u = _u("Altair", "2026-12-21 13:11:00", tabela_de="13:15")
    assert sala_controle.cor_porque(u).endswith("É a leitura das 13:15: a tabela desta fonte está atrasada na plataforma.")
    u.pop("tabela_de")
    assert "atrasada" not in sala_controle.cor_porque(u)


def test_a_marca_chega_a_sala():
    assert app._entrada_do_cos({"tabela_de": "13:15", "status": "ok"}) == {"tabela_de": "13:15"}
    assert app._entrada_do_cos({"status": "ok"}) == {}


# ── "a estação comunica e os inversores não" com a tabela dos inversores atrasada ────────────────────────────────
def _desl(monkeypatch, cache_ts, leitura, estacao, agora):
    class _Relogio(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.fromisoformat(agora)
    monkeypatch.setattr(app, "datetime", _Relogio)
    monkeypatch.setattr(app, "_usinas_desligadas_marcas", lambda: {})
    monkeypatch.setattr(app, "_religamentos_abertos_usina", lambda: {})
    monkeypatch.setattr(app, "_etm_leitura_por_pid", lambda: {"7": estacao})
    p = {"cache_ts": cache_ts, "rows": [{"plant_id": 7, "usina": "Altair 1", "ultima_leitura": leitura, "strings_ativas": 9}]}
    return app._com_usina_desligada(p)["rows"][0].get("desligada")


def test_tabela_atrasada_nao_desliga_a_usina(monkeypatch):
    """21/12, 19:21: a estação lida às 19:15 e a tabela dos inversores das 13:15, com a leitura das 13:11."""
    assert _desl(monkeypatch, "13:15:55", "2026-12-21 13:11:00", "2026-12-21 19:15:00", "2026-12-21 19:21:45") is None


def test_inversor_calado_com_a_tabela_em_dia_segue_desligada(monkeypatch):
    d = _desl(monkeypatch, "19:20:00", "2026-12-21 13:11:00", "2026-12-21 19:15:00", "2026-12-21 19:21:45")
    assert d["por"] == "etm"
    # já calada havia 3 h quando a tabela saiu: a tabela atrasada não a absolve
    d = _desl(monkeypatch, "13:15:55", "2026-12-21 10:00:00", "2026-12-21 19:15:00", "2026-12-21 19:21:45")
    assert d["por"] == "etm"


@pytest.mark.parametrize("ts,sai", [("23:50:00", "2026-12-20 23:50:00"), ("00:05:00", "2026-12-21 00:05:00"),
                                    (None, "2026-12-21 00:10:00"), ("ontem", "2026-12-21 00:10:00"), ("99:99:99", "2026-12-21 00:10:00")])
def test_a_hora_da_tabela(ts, sai):
    assert app._tabela_lida_em({"cache_ts": ts}, datetime.fromisoformat("2026-12-21 00:10:00")) == datetime.fromisoformat(sai)


@pytest.mark.parametrize("atraso_h,desligada", [(6.1, False), (0.05, True)])
def test_a_sala_julga_a_usina_na_hora_em_que_a_tabela_foi_lida(freeze_now, monkeypatch, atraso_h, desligada):
    """O caminho da Sala (`_portfolio_rollup`), que não passa pelo `_com_usina_desligada`: às 19:21 de 21/12 a estação da
    Altair 1 era das 19:15 e a tabela dos inversores das 13:15, com a leitura das 13:11."""
    from test_cos_retrato_18_12 import _rollup
    freeze_now("2026-12-21 19:21:45")
    monkeypatch.setattr(app, "_macro_sol_baixo", lambda r, agora=None: False)
    monkeypatch.setattr(app, "_calou_com_o_sol", lambda r, agora=None: False)
    r = {"usina": "Altair 1 (73)", "plant_id": 11, "qtd_inversores": 8, "strings_ativas": 100, "str_esp": 100, "diferenca": 0,
         "temp_media": 55.0, "temp_max": 61.0, "ultima_leitura": "2026-12-21 13:11:00", "sem_dados": False,
         "falha_comunicacao": False}
    _rollup(monkeypatch, [dict(r)], {})
    monkeypatch.setattr(app, "_cache", {"payload": {"rows": [dict(r)]}, "ts": time.time() - atraso_h * 3600})
    monkeypatch.setattr(app, "_etm_leitura_por_pid", lambda: {"11": "2026-12-21 19:15:00"})
    u = next(x for x in app._portfolio_rollup() if x["usina"].startswith("Altair 1"))
    assert (u["status"] == "desligada") is desligada


@pytest.mark.parametrize("espera,status", [(True, "ok"), (False, "desligada")])
def test_a_usina_em_espera_e_julgada_pela_hora_da_linha_dela(freeze_now, monkeypatch, espera, status):
    """A 1ª passada publica a tabela com a hora nova, e a usina ainda a tentar fica com a linha da tabela das 13:15."""
    from test_cos_retrato_18_12 import _rollup
    freeze_now("2026-12-21 19:21:45")
    base = datetime(2026, 12, 21, 19, 21, 45).timestamp()
    monkeypatch.setattr(app.time, "time", lambda: base)
    monkeypatch.setattr(app, "_macro_sol_baixo", lambda r, agora=None: False)
    monkeypatch.setattr(app, "_calou_com_o_sol", lambda r, agora=None: False)
    r = {"usina": "Altair 1 (73)", "plant_id": 11, "qtd_inversores": 8, "strings_ativas": 100, "str_esp": 100, "diferenca": 0,
         "temp_media": 55.0, "temp_max": 61.0, "ultima_leitura": "2026-12-21 13:11:00", "sem_dados": False,
         "falha_comunicacao": False}
    viva = dict(r, usina="Inhapi 1 (4)", plant_id=14, ultima_leitura="2026-12-21 19:20:00")
    if espera:
        monkeypatch.setattr(app, "_cache", {"payload": {"rows": [dict(r)]}, "ts": base - 6.1 * 3600})
        r = app._linhas_em_espera([{"usina": "Altair 1 (73)", "plant_id": 11, "sem_dados": True}])[0]
        assert r["em_espera"] == base - 6.1 * 3600
        # tentada de novo na volta seguinte, guarda a hora da leitura de verdade, e não a da publicação
        monkeypatch.setattr(app, "_cache", {"payload": {"rows": [dict(r)]}, "ts": base})
        r = app._linhas_em_espera([{"usina": "Altair 1 (73)", "plant_id": 11, "sem_dados": True}])[0]
        assert r["em_espera"] == base - 6.1 * 3600
    _rollup(monkeypatch, [dict(r), viva], {})
    monkeypatch.setattr(app, "_cache", {"payload": {"rows": [dict(r), viva]}, "ts": base})
    monkeypatch.setattr(app, "_etm_leitura_por_pid", lambda: {"11": "2026-12-21 19:15:00"})
    u = next(x for x in app._portfolio_rollup() if x["usina"].startswith("Altair 1"))
    assert u["status"] == status, u["causa"]
    if espera:                                             # sem a estação, o guarda da telemetria também não a derruba
        monkeypatch.setattr(app, "_etm_leitura_por_pid", lambda: {})
        u = next(x for x in app._portfolio_rollup() if x["usina"].startswith("Altair 1"))
        assert u["status"] == "ok" and u["tabela_de"] == "13:15"
