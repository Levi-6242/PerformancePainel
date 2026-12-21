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
