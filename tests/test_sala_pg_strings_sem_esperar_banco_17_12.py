# -*- coding: utf-8 -*-
"""As strings do banco da Thopen não esperam o banco (17/12/2026).

Levi, na Ipixuna 1 (Sala de controle, "Lendo os inversores e as strings desta usina..."): "Queria entender essa demora toda
para ler strings, né? Sendo que essa fonte aqui vem do nosso PG e a resposta é praticamente instantânea."

Medido no servidor: as strings saem do snapshot em memória (0,02 s), mas a rota `/api/pg/plant/<id>` pedia também o PR do
dia (`_pg_pr_get`, cópia de 5 min) para a energia de hoje por inversor. Vencida a cópia, a conta voltava ao banco DENTRO
do pedido e com a trava de todos. A partir das 10:58 o servidor perdeu o caminho até o banco ("No route to host" e
"timeout expired", de 12 a 22 s por tentativa; do notebook a porta abria em 0,1 s): cada usina aberta esperava a própria
tentativa e a dos outros (13 s e 18 s seguidos, e a sonda a cada 2 s passou de 0,02 s para 6,1 s).

Agora o drill usa a última conta que houver na hora, refaz em fundo (uma por vez) e, depois de uma falha, só tenta o banco
de novo depois de `PG_PR_PAUSA_S`. Sem conta nenhuma do dia, espera no máximo `PG_PR_ESPERA_S`.
"""
import threading
import time

import pytest

import app


def _inv(n):
    return {"id": n, "nome": f"Inversor {n}", "nome_api": f"INV{n}", "produzindo": True, "str_esp": 2,
            "strings": [{"id": "ST1", "corrente": 8.0}, {"id": "ST2", "corrente": 8.1}]}


@pytest.fixture
def cli(monkeypatch):
    monkeypatch.setattr(app, "DASH_PASSWORD", "")
    monkeypatch.setattr(app, "NEXUS_SSO_CHAVE", "")
    monkeypatch.setattr(app, "_MODO_WEB", True)
    monkeypatch.setattr(app, "_pg_get_snapshot", lambda force=False: ([{"plant_id": 20}], {20: [_inv(1), _inv(2)]}))
    monkeypatch.setitem(app._pg_cache, "ts", time.time())
    monkeypatch.setattr(app, "_pg_pr_cache", {})
    monkeypatch.setattr(app, "_pg_pr_fundo", {"thread": None, "falhou_em": 0.0, "erro": ""})
    monkeypatch.setattr(app, "PG_PR_ESPERA_S", 0.3)
    yield app.app.test_client()
    t = app._pg_pr_fundo.get("thread")
    if t is not None:
        t.join(5)


def _hoje():
    from datetime import datetime
    return datetime.now().date().isoformat()


def _banco_fora(chamadas, espera=3.0):
    def _build(dia):
        chamadas.append(time.time())
        time.sleep(espera)
        raise RuntimeError('connection to server at "44.214.183.214", port 5432 failed: No route to host')
    return _build


def test_banco_fora_sem_conta_do_dia_nao_segura_as_strings(cli, monkeypatch):
    chamadas = []
    monkeypatch.setattr(app, "_pg_pr_build", _banco_fora(chamadas))
    a = time.time()
    r = cli.get("/api/pg/plant/20")
    dt = time.time() - a
    assert r.status_code == 200
    j = r.get_json()
    assert dt < 1.5, f"as strings esperaram o banco: {dt:.1f} s"
    assert [i["id"] for i in j["inversores"]] == [1, 2], "as strings vêm do snapshot, sem o banco"
    assert j["eday_ok"] is False and j["eday_erro"], j
    assert all(i.get("eday") is None for i in j["inversores"]), "sem conta, a energia de hoje não se inventa"


def test_varias_usinas_abertas_juntas_nao_fazem_fila_nem_varias_contas(cli, monkeypatch):
    chamadas = []
    monkeypatch.setattr(app, "_pg_pr_build", _banco_fora(chamadas, espera=2.0))
    # a conta velha (de 12 min) existe: serve na hora e refaz em fundo
    app._pg_pr_cache[_hoje()] = {"ts": time.time() - 720, "summary": [],
                                 "detail": {20: [{"id": 1, "geracao_kwh": 410.5}, {"id": 2, "geracao_kwh": 398.0}]}}
    tempos, res = [], []

    def _abre():
        a = time.time()
        res.append(app.app.test_client().get("/api/pg/plant/20").get_json())
        tempos.append(time.time() - a)
    ts = [threading.Thread(target=_abre) for _ in range(5)]
    [t.start() for t in ts]
    [t.join(10) for t in ts]
    assert max(tempos) < 1.0, f"alguma abertura esperou o banco: {max(tempos):.1f} s"
    assert len(chamadas) == 1, f"uma conta por vez no banco, não uma por usina aberta: {len(chamadas)}"
    for j in res:
        assert [i["eday"] for i in j["inversores"]] == [410.5, 398.0], "a última conta serve enquanto o banco não volta"
        assert "eday_ok" not in j and j["eday_em"], j


def test_depois_da_falha_o_banco_espera_a_pausa_e_a_tela_sabe(cli, monkeypatch):
    chamadas = []
    monkeypatch.setattr(app, "_pg_pr_build", _banco_fora(chamadas, espera=0.0))
    app._pg_pr_cache[_hoje()] = {"ts": time.time() - 720, "summary": [], "detail": {20: [{"id": 1, "geracao_kwh": 5.0}]}}
    cli.get("/api/pg/plant/20")
    app._pg_pr_fundo["thread"].join(5)
    j = cli.get("/api/pg/plant/20").get_json()
    assert len(chamadas) == 1, "na pausa depois da falha, nenhuma tentativa nova no banco"
    assert "No route to host" in j["eday_aviso"], j
    assert j["inversores"][0]["eday"] == 5.0


def test_conta_fresca_nao_vai_ao_banco(cli, monkeypatch):
    chamadas = []
    monkeypatch.setattr(app, "_pg_pr_build", _banco_fora(chamadas))
    app._pg_pr_cache[_hoje()] = {"ts": time.time() - 30, "summary": [], "detail": {20: [{"id": 2, "geracao_kwh": 0.0}]}}
    j = cli.get("/api/pg/plant/20").get_json()
    assert chamadas == [] and "eday_aviso" not in j and "eday_ok" not in j
    assert [i.get("eday") for i in j["inversores"]] == [None, 0.0], "zero de verdade fica zero; sem geração fica None"


def test_a_conta_que_volta_rapido_ainda_entra_no_mesmo_pedido(cli, monkeypatch):
    """A 1ª abertura do dia (ou logo depois de um reinício): a conta normal leva de 1 a 2 s e entra se couber na espera."""
    monkeypatch.setattr(app, "_pg_pr_build", lambda dia: ([], {20: [{"id": 1, "geracao_kwh": 12.0}]}))
    j = cli.get("/api/pg/plant/20").get_json()
    assert "eday_ok" not in j and j["inversores"][0]["eday"] == 12.0, j


def test_a_sala_diz_quando_a_leitura_do_banco_e_velha():
    html = open(app.os.path.join(app._AQUI, "templates", "sala_controle.html"), encoding="utf-8").read()
    assert "pl.snapshot_velho" in html and "dr.banco" in html, "a Sala lê a idade do snapshot do banco"
    assert "leitura do banco das " in html
