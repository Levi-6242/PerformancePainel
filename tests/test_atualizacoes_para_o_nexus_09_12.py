# -*- coding: utf-8 -*-
"""O histórico desta plataforma para a aba Atualizações do Nexus (09/12/2026).

Levi, no Início › Atualizações do Nexus: "está mostrando mesmo todos os commits de ontem, que só está aparecendo 6,
sendo que eu fiz várias coisas de performance". A aba lia só o git do Nexus; o trabalho da Performance mora aqui.
`/api/atualizacoes` entrega o git log daqui ao Nexus pela chave de leitura, só leitura e só pelo caminho exato."""
import pytest

import app
import leitura_nexus as ln

CHAVE = "chave-de-teste-nexus"


@pytest.fixture
def cli(monkeypatch):
    monkeypatch.setattr(app, "DASH_PASSWORD", "senha-qualquer")
    monkeypatch.setattr(app, "NEXUS_LEITURA_TOKEN", CHAVE)
    app._ATUALIZACOES_CACHE.update(ts=0.0, itens=None)
    return app.app.test_client()


def test_a_chave_le_o_historico_so_pelo_caminho_exato():
    assert ln.permitido("GET", "/api/atualizacoes")
    assert not ln.permitido("GET", "/api/atualizacoes/x")
    assert not ln.permitido("POST", "/api/atualizacoes")
    assert not ln.permitido("GET", "/api/atualizacoes", ["force"])


def test_o_historico_vem_do_git_daqui_com_a_lista_fechada_de_campos(cli):
    r = cli.get("/api/atualizacoes", headers={"X-Nexus-Leitura": CHAVE})
    assert r.status_code == 200
    assert r.headers.get("X-Nexus-Leitura-Ok") == "1"
    j = r.get_json()
    assert j["sistema"] == "plataforma" and j["erro"] == ""
    assert j["commits"], "o repositório tem commits nos últimos 400 dias"
    for c in j["commits"][:50]:
        assert set(c) == {"sha", "em", "assunto", "corpo", "autor", "pais"}
        assert len(c["sha"]) == 40 and c["em"][:2] == "20"
    # do mais novo: o primeiro é o HEAD desta pasta
    assert j["commits"][0]["sha"] == app._git("rev-parse", "HEAD")


def test_sem_a_chave_e_sem_sessao_nao_le(cli):
    r = cli.get("/api/atualizacoes")
    assert r.status_code in (302, 401)


def test_sem_git_a_rota_diz_que_nao_veio(cli, monkeypatch):
    class Falhou:
        returncode, stdout = 128, ""
    monkeypatch.setattr(app.subprocess, "run", lambda *a, **k: Falhou())
    j = cli.get("/api/atualizacoes", headers={"X-Nexus-Leitura": CHAVE}).get_json()
    assert j["commits"] == [] and j["erro"] == "sem git nesta pasta"
