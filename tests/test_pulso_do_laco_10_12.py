# -*- coding: utf-8 -*-
"""O pulso do laço do worker (10/12/2026).

Em 09/12/2026 a tabela da API PV parou às 13:49 no servidor e só voltou às 23:08, depois do reinício das 22:07 (a
válvula de memória do worker); essa 1ª volta levou 3.593 s. À 00:07 do dia 10 a mesma montagem, pedida no web, saiu em
92 s. Sem o registro do servidor, o diário (`/api/sala/largada`) só via as 3 primeiras voltas e não dizia se a tabela
estava lenta ou presa, nem em quê. O que este arquivo prova:

- cada volta do laço deixa um pulso: etapas, o que segue rodando e há quanto tempo, e (no Linux) a memória do worker;
- o que roda há mais de PULSO_PILHA_APOS_S leva ONDE a thread está (arquivo:linha função), com os quadros da plataforma;
- a volta da tabela diz o tempo de cada passada e quanto dele foi rede da API PV, e as usinas mais lentas;
- o tempo de rede só é contado na thread que mede: o resto do app não muda.
"""
import threading
import time

import pytest
import requests

import app


@pytest.fixture(autouse=True)
def isolado(monkeypatch):
    monkeypatch.setattr(app, "_largada_cache", {"ts": 0.0, "payload": None})
    monkeypatch.setattr(app, "_persist_mark", lambda: None)
    monkeypatch.setattr(app, "_PREWARM_EM_VOO", set())
    monkeypatch.setattr(app, "_PREWARM_EM_VOO_DESDE", {})
    monkeypatch.setattr(app, "_data_refreshing", {"on": False})
    monkeypatch.setattr(app, "_pv_disj", {"falhas": 0, "ate": 0.0, "desde": 0.0})
    yield


def _espera_presa_na_plataforma(solta):
    """Uma função DA PLATAFORMA (este teste não é) não serve: a pilha precisa de um quadro de app.py. A `solta.wait`
    roda dentro do `_prewarm_um_cache` de verdade, que é de app.py."""
    cache = {"payload": None, "ts": 0.0}
    return app._prewarm_um_cache(cache, lambda: solta.wait(10))


def test_o_pulso_diz_o_que_segue_rodando_e_onde_a_thread_esta(monkeypatch):
    monkeypatch.setattr(app, "PULSO_PILHA_APOS_S", 0)
    solta = threading.Event()
    try:
        app._prewarm_paralelo([("ETM", lambda: _espera_presa_na_plataforma(solta)), ("SunOp", lambda: True)],
                              workers=2, espera_max=0.3)
        assert "ETM" in app._PREWARM_EM_VOO_DESDE and "SunOp" not in app._PREWARM_EM_VOO_DESDE
        app._largada_pulso({"ciclo": 7, "etapa3_s": 0})
        pulso = app._largada_cache["payload"]["pulsos"][-1]
        assert pulso["ciclo"] == 7 and len(pulso["fim"]) == 8
        assert set(pulso["tarefas"]) == {"ETM"} and pulso["tarefas"]["ETM"] >= 0
        assert pulso["tabela_s"] is None
        pilha = pulso["pilhas"]["ETM"]
        assert any(q.startswith("app.py:") and "_prewarm_um_cache" in q for q in pilha), pilha
        assert any("wait" in q for q in pilha), "o quadro mais fundo diz onde ela espera"
    finally:
        solta.set()
    for _ in range(50):
        if not app._PREWARM_EM_VOO_DESDE:
            break
        time.sleep(0.05)
    assert app._PREWARM_EM_VOO_DESDE == {}, "terminada, a tarefa sai do pulso"


def test_sem_passar_do_limite_nao_sai_pilha(monkeypatch):
    monkeypatch.setattr(app, "PULSO_PILHA_APOS_S", 3600)
    solta = threading.Event()
    try:
        app._prewarm_paralelo([("SEMP strings", lambda: _espera_presa_na_plataforma(solta))], workers=1, espera_max=0.2)
        app._largada_pulso({"ciclo": 1})
        pulso = app._largada_cache["payload"]["pulsos"][-1]
        assert set(pulso["tarefas"]) == {"SEMP strings"} and pulso["pilhas"] == {}
    finally:
        solta.set()


def test_ficam_os_ultimos_pulsos_e_o_web_serve():
    for k in range(app._LARGADA_PULSOS + 5):
        app._largada_pulso({"ciclo": k})
    p = app._largada_cache["payload"]["pulsos"]
    assert len(p) == app._LARGADA_PULSOS and p[-1]["ciclo"] == app._LARGADA_PULSOS + 4


def test_no_web_nao_escreve(monkeypatch):
    monkeypatch.setattr(app, "_MODO_WEB", True)
    app._largada_pulso({"ciclo": 1})
    assert app._largada_cache["payload"] is None


def test_a_tabela_rodando_ha_muito_mostra_as_threads_da_montagem(monkeypatch):
    monkeypatch.setattr(app, "PULSO_PILHA_APOS_S", 0)
    solta, entrou = threading.Event(), threading.Event()

    def _processa(token, p, timeout=45):
        entrou.set()
        solta.wait(10)
        return {"usina": p["nome"], "plant_id": p["id"], "sem_dados": False, "strings_ativas": 1, "temp_media": None}
    monkeypatch.setattr(app, "process_plant", _processa)
    monkeypatch.setattr(app, "get_token", lambda force=False: "t")
    monkeypatch.setattr(app, "get_plants", lambda token, force=False: [{"id": 5, "nome": "Usina Presa"}])
    monkeypatch.setattr(app, "_pv_plantas_da_fonte", lambda todas, fonte: todas)
    monkeypatch.setattr(app, "_cache", {"payload": None, "ts": 0.0})
    th = threading.Thread(target=app._refresh_data_cache, daemon=True)
    th.start()
    try:
        assert entrou.wait(5)
        r = app._pulso_rodando()
        assert r["tabela_s"] is not None and r["tabela_s"] >= 0
        nomes = [n for n in r["pilhas"] if n.startswith(app._TABELA_PV_THREADS)]
        assert nomes, r["pilhas"]
        assert any("_pp" in q or "fetch_all" in q for q in r["pilhas"][nomes[0]])
    finally:
        solta.set()
        th.join(5)
    assert app._data_refreshing["on"] is False


def test_a_volta_da_tabela_mede_as_passadas_a_rede_e_as_usinas_lentas(monkeypatch):
    plantas = [{"id": i, "nome": f"Usina {i}"} for i in (1, 2, 3)]
    tentativas = {}

    def _processa(token, p, timeout=45):
        tentativas[p["id"]] = tentativas.get(p["id"], 0) + 1
        app._pv_rede_local.s += 0.5 if p["id"] == 2 else 0.1        # o adaptador soma a rede nesta thread
        if p["id"] == 3 and tentativas[3] < 3:
            return {"usina": p["nome"], "plant_id": 3, "sem_dados": True}    # só sai na 3ª passada
        return {"usina": p["nome"], "plant_id": p["id"], "sem_dados": False, "strings_ativas": 1, "temp_media": None}
    monkeypatch.setattr(app, "process_plant", _processa)
    monkeypatch.setattr(app, "get_token", lambda force=False: "t")
    monkeypatch.setattr(app, "get_plants", lambda token, force=False: plantas)
    monkeypatch.setattr(app, "_pv_plantas_da_fonte", lambda todas, fonte: todas)
    monkeypatch.setattr(app, "_last_known", {})
    monkeypatch.setattr(app, "_cache", {"payload": None, "ts": 0.0})
    monkeypatch.setattr(app, "_pv_volta_medida", {})
    app._refresh_data_cache()
    v = app._largada_cache["payload"]["voltas"][-1]
    m = v["medida"]
    assert [x["n"] for x in m["passadas"]] == [3, 1, 1]
    assert m["rede_s"] == pytest.approx(0.1 + 0.5 + 0.3, abs=0.01)
    assert m["lentas"][0]["usina"] and {x["usina"] for x in m["lentas"]} == {"Usina 1", "Usina 2", "Usina 3"}
    assert next(x for x in m["lentas"] if x["usina"] == "Usina 2")["rede_s"] == pytest.approx(0.5, abs=0.01)
    assert getattr(app._pv_rede_local, "s", None) is None, "a thread que mediu volta ao normal"


def test_as_outras_fontes_nao_mexem_na_medida_da_tabela_principal(monkeypatch):
    monkeypatch.setattr(app, "process_plant", lambda token, p, timeout=45: {"usina": "x", "plant_id": p["id"], "sem_dados": False})
    monkeypatch.setattr(app, "get_token", lambda force=False: "t")
    monkeypatch.setattr(app, "get_plants", lambda token, force=False: [{"id": 9, "nome": "x"}])
    monkeypatch.setattr(app, "_pv_plantas_da_fonte", lambda todas, fonte: todas)
    monkeypatch.setattr(app, "_pv_volta_medida", {"passadas": "da principal"})
    app.fetch_all("semp")
    assert app._pv_volta_medida == {"passadas": "da principal"}


@pytest.fixture
def rede(monkeypatch):
    def _send(self, request, **kw):
        time.sleep(0.05)
        r = requests.Response()
        r.status_code, r._content, r.request = 200, b"[]", request
        return r
    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", _send)


def test_o_adaptador_da_api_pv_soma_a_rede_so_em_quem_mede(rede):
    app._pv_rede_local.s = 0.0
    try:
        app._http().post(f"{app.BASE_URL}/day_inverter", json={"id": 1}, timeout=90)
        assert app._pv_rede_local.s >= 0.04
        antes = app._pv_rede_local.s
        app._http().get("https://api.fracttal.com/x", timeout=5)     # fora da API PV: não conta
        assert app._pv_rede_local.s == antes
    finally:
        app._pv_rede_local.s = None
    app._http().post(f"{app.BASE_URL}/day_inverter", json={"id": 1}, timeout=90)   # sem medir: nada muda
    assert app._pv_rede_local.s is None


def test_o_tempo_da_falha_de_rede_tambem_conta(monkeypatch):
    def _send(self, request, **kw):
        time.sleep(0.05)
        raise requests.exceptions.ReadTimeout("Read timed out.", request=request)
    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", _send)
    app._pv_rede_local.s = 0.0
    try:
        with pytest.raises(requests.exceptions.ReadTimeout):
            app._http().post(f"{app.BASE_URL}/day_inverter", json={"id": 1}, timeout=90)
        assert app._pv_rede_local.s >= 0.04
    finally:
        app._pv_rede_local.s = None


def test_o_diario_leva_o_ultimo_relatorio_de_memoria(monkeypatch):
    monkeypatch.setattr(app, "_RELATORIO_MEMORIA", [])
    app._largada_pulso({"ciclo": 1})
    assert "memoria" not in app._largada_cache["payload"], "fora do Linux não há relatório"
    rel = {"quando": "2026-12-10T00:10:00", "rss_mb": 6400, "swap_mb": 900, "caches": {"app._pv_trk_dia_cache": 812.5}}
    monkeypatch.setattr(app, "_RELATORIO_MEMORIA", [{"quando": "antes"}, rel])
    app._largada_pulso({"ciclo": 2})
    assert app._largada_cache["payload"]["memoria"] == rel


def test_a_memoria_sai_do_status_do_linux(monkeypatch):
    monkeypatch.setattr(app, "_ler_status_proprio", lambda: "Name:\tpython\nVmRSS:\t 6656000 kB\nVmSwap:\t 1048576 kB\n")
    assert app._pulso_memoria() == {"rss_mb": 6500, "swap_mb": 1024}
    monkeypatch.setattr(app, "_ler_status_proprio", lambda: "")
    assert app._pulso_memoria() == {}


def test_o_corpo_da_resposta_entra_na_medida(monkeypatch):
    """21/12/2026: Belo Jardim levou 690 s com 13 s de "rede": o tempo do corpo não era de ninguém."""
    class _R(requests.Response):
        @property
        def content(self):
            time.sleep(0.05)
            return b"x" * 2_000_000

    def _send(self, request, **kw):
        r = _R()
        r.status_code, r.request = 200, request
        return r
    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", _send)
    app._pv_rede_local.s = app._pv_rede_local.corpo = app._pv_rede_local.mb = 0.0
    try:
        app._PvDisjuntor().send(requests.Request("POST", f"{app.BASE_URL}/day_inverter").prepare(), stream=False)
        assert app._pv_rede_local.corpo >= 0.04 and app._pv_rede_local.mb == pytest.approx(2.0)
        assert app._pv_rede_local.s < 0.04
        app._PvDisjuntor().send(requests.Request("POST", f"{app.BASE_URL}/day_inverter").prepare(), stream=True)
        assert app._pv_rede_local.mb == pytest.approx(2.0), "quem lê em pedaços lê por conta própria"
    finally:
        app._pv_rede_local.s = None
