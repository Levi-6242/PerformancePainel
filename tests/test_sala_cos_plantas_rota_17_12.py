# -*- coding: utf-8 -*-
"""A rota `/api/sala/cos/plantas` (17/12/2026): as plantas de cada código do cadastro do Nexus, para a Sala ligar o logger
do COS à usina pelo código quando o nome não casa (ver `test_sala_cos_pelo_codigo_17_12.py`). Os dois livros do cadastro
(o Registro mestre e o de-para) são dublados; a rota só os lê."""
import pytest

import app


class _Livro:
    def __init__(self, linhas):
        self._l = linhas

    def linhas(self):
        return self._l, False, "2026-12-17T08:00:00"


@pytest.fixture
def cli():
    app.app.config["TESTING"] = True
    with app.app.test_client() as c:
        yield c


def test_a_rota_manda_as_plantas_de_cada_codigo(cli, monkeypatch):
    reg = [[212, "THPN-ACB100", "Assis Chateaubriand", "OPERAÇÃO", 1, None, None, "não"],
           [5, "THPN-VELHA", "Velha", "OPERAÇÃO", 1, None, None, "sim"]]
    dp = [[212, "Plataforma · plant_id", "18747433", "manual"], [212, "Plataforma · plant_id", "18747548", "manual"],
          [212, "BD_Thopen · aba", "Assis", "manual"], [5, "Plataforma · plant_id", "999", "manual"]]
    monkeypatch.setattr(app, "_dpf_livro", lambda nome: _Livro({"usinas": reg, "de_para": dp}[nome]))
    j = cli.get("/api/sala/cos/plantas").get_json()
    assert j["ok"] is True and j["por_codigo"] == {"THPN-ACB100": ["18747433", "18747548"]}


def test_sem_o_cadastro_ainda_a_sala_fica_com_o_nome(cli, monkeypatch):
    monkeypatch.setattr(app, "_dpf_livro", lambda nome: _Livro(None))
    j = cli.get("/api/sala/cos/plantas").get_json()
    assert j["ok"] is False and j["carregando"] is True and j["por_codigo"] == {}

    def _quebra(nome):
        raise RuntimeError("banco fora")
    monkeypatch.setattr(app, "_dpf_livro", _quebra)
    j = cli.get("/api/sala/cos/plantas").get_json()
    assert j["ok"] is False and j["por_codigo"] == {}
