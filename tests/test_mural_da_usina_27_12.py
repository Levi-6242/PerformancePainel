# -*- coding: utf-8 -*-
"""As quedas de inversor, cabine e usina no mural da ficha da usina (27/12/2026).

Levi: "em vez de alarmes a gente pode colocar as ocorrências. Pela última ocorrência. E aí ser tipo o mural da usina". As
strings e os trackers a Sala já tem; o desligamento só existe no pacote do Mural (1,9 MB no mês, 864 quedas em 118 usinas),
e a ficha precisa das linhas de UMA usina."""
import json

import pytest

import mural_perdas as mp

PACOTE = {"mes": "2026-12", "pronto": True, "dias": ["2026-12-24", "2026-12-25", "2026-12-26"], "meses": ["2026-12"],
          "us": [["Canarana 2", "Thopen", 3000.0, 4.5], ["Santo Antonio do Platina", "Thopen", 6800.0, 4.9]],
          "sub": [[0, "Desligamento de usina"], [0, "Desligamento de inversor"], [3, "String sem corrente"]],
          "occ": [[0, 0, "Usina inteira", "2026-12-24 08:20", "2026-12-24 09:23", 0, 21745, "", 1, 0, "", 0, ["x"], 0],
                  [3, 0, "Inversor 1.1", "2026-12-25 07:30", "", 1, 0, "3, 4", 2, 0, "em_aberto", 2, [], 0],
                  [0, 1, "Inversor 2.3", "2026-12-26 10:00", "", 1, 0, "", 1, 0, "", 1, ["y"], 0],
                  [0, 0, "Inversor 1.2", "2026-12-25 12:10", "2026-12-26 08:00", 0, 22497, "", 1, 0, "", 1, ["z"], 0]],
          "f": [[0, 0, 155.6, "08:20", "09:23"], [1, 1, 40.0, "07:30", ""], [3, 1, 300.0, "12:10", "17:30"], [3, 2, 20.5, "07:30", "08:00"],
                [2, 2, 80.0, "10:00", "17:30"]]}


def test_so_os_desligamentos_da_usina_do_mais_novo_ao_mais_antigo():
    r = mp.quedas_da_usina(mp.quedas(PACOTE), ["Canarana 2"])
    assert r["pronto"] and r["ate"] == "2026-12-26" and r["usina"] == "Canarana 2" and r["mes"] == "2026-12"
    assert r["desligamentos"] == [
        {"eq": "Inversor 1.2", "oque": "Desligamento de inversor", "ini": "2026-12-25 12:10", "fim": "2026-12-26 08:00", "aberta": False, "os": 22497, "kwh": 320.5},
        {"eq": "Usina inteira", "oque": "Desligamento de usina", "ini": "2026-12-24 08:20", "fim": "2026-12-24 09:23", "aberta": False, "os": 21745, "kwh": 155.6}]


def test_a_parte_responde_com_a_usina_fisica_e_o_nome_dela():
    """A Santo Antônio da Platina 1 não tem linha própria no pacote: as quedas estão no nome da usina física."""
    r = mp.quedas_da_usina(mp.quedas(PACOTE), ["Santo Antônio da Platina 1", "Santo Antônio do  Platina"])
    assert r["usina"] == "Santo Antonio do Platina"
    assert [(x["eq"], x["aberta"], x["os"], x["kwh"]) for x in r["desligamentos"]] == [("Inversor 2.3", True, None, 80.0)]


def test_usina_sem_queda_no_mes_responde_vazio_e_diz_ate_que_dia_a_conta_vai():
    r = mp.quedas_da_usina(mp.quedas(PACOTE), ["Lyon"])
    assert r["pronto"] and r["desligamentos"] == [] and r["usina"] == "" and r["ate"] == "2026-12-26"


@pytest.fixture
def cliente(monkeypatch):
    import app
    b = json.dumps(PACOTE).encode()
    monkeypatch.setattr(app, "_mural_mem", {"2026-12": {"mtime": 1.0, "bytes": b}})
    monkeypatch.setattr(app, "_mural_bytes", lambda mes: b if mes == "2026-12" else None)
    monkeypatch.setattr(app, "DASH_PASSWORD", "")
    return app.app.test_client()


def test_a_rota_com_usina_devolve_so_ela_e_sem_usina_os_bytes_de_sempre(cliente):
    todo = cliente.get("/api/painel/falhas/mural?mes=2026-12")
    assert todo.status_code == 200 and todo.get_json() == PACOTE
    r = cliente.get("/api/painel/falhas/mural?mes=2026-12&usina=Santo+Ant%C3%B4nio+da+Platina+1&usina=Santo+Antonio+do+Platina").get_json()
    assert r["usina"] == "Santo Antonio do Platina" and len(r["desligamentos"]) == 1
    r = cliente.get("/api/painel/falhas/mural?mes=2026-11&usina=Canarana+2").get_json()
    assert r["pronto"] is False                                          # o mês sem pacote não vira "sem quedas"
