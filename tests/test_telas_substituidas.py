# -*- coding: utf-8 -*-
"""As telas substituídas em 02/12/2026 (decisão do Levi): o Tempo real (a Entrada e o Monitoramento, com as abas Strings
e Trackers), o Painel NOC, o Diagnóstico e a Disponibilidade deram lugar à Sala de controle e à Análise das usinas. O
endereço antigo leva (302, não 404) à tela nova, com o prefixo, sem login (a tela nova é que pede o login) e sem levar a
consulta (a tela nova não a entende). As APIs ficam: a Análise e o Gerencial leem a da Disponibilidade."""
import pytest

import app
import porta_nexus as pn

SALA, ANALISE = "/painel/sala-de-controle", "/painel/analise-das-usinas"
CASOS = {"/": SALA, "/tempo-real": SALA, "/tempo-real/athon": SALA, "/monitor?fonte=pv&embed=1": SALA,
         "/monitor": SALA, "/monitoramento": SALA, "/v2": SALA, "/teste": SALA, "/teste/tempo-real": SALA,
         "/painel": ANALISE, "/painel/usina/297410?fonte=pv&nome=X": ANALISE, "/gerencial/disponibilidade": ANALISE}


@pytest.fixture
def cli(monkeypatch):
    monkeypatch.setattr(app, "DASH_PASSWORD", "senha-de-teste")
    monkeypatch.setattr(app, "NEXUS_PORTA_PRINCIPAL", "")
    monkeypatch.setattr(app, "_MODO_WEB", True)
    return app.app.test_client()


@pytest.mark.parametrize("antigo,nova", CASOS.items())
def test_o_endereco_antigo_leva_a_tela_nova_sem_login(cli, antigo, nova):
    r = cli.get(antigo)
    assert r.status_code == 302 and r.headers["Location"] == nova, (antigo, r.headers.get("Location"))


def test_com_o_prefixo_o_redirecionamento_fica_debaixo_dele(cli, monkeypatch):
    monkeypatch.setattr(app, "_prefixo", lambda: "/performance")
    assert cli.get("/painel/usina/12").headers["Location"] == "/performance" + ANALISE
    assert cli.get("/tempo-real").headers["Location"] == "/performance" + SALA


def test_o_que_fica_nao_redireciona(cli):
    """A Sala embute o /painel/falhas, o /ronda/monitor é o mural da ronda do App de Campo e o proxy do gêmeo e a API da
    Disponibilidade seguem servindo: nenhum deles é endereço antigo."""
    for c in ("/painel/falhas", "/ronda/monitor", "/gemeo/", "/api/gerencial/disponibilidade", SALA, ANALISE):
        assert pn.endereco_antigo(c) is None, c
    assert cli.get(SALA).headers["Location"].endswith("/login?next=" + SALA)          # a tela nova pede o login
    assert cli.get("/api/gerencial/disponibilidade").status_code == 401


def test_toda_regra_antiga_existe_no_app():
    regras = {r.rule for r in app.app.url_map.iter_rules()}
    assert set(pn.ENDERECOS_ANTIGOS) <= regras
