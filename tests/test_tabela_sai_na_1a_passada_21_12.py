"""A tabela da API PV sai na 1ª passada e as novas tentativas têm prazo (21/12/2026).

O caso: a tabela só era publicada depois das três passadas, e a 3ª vai de usina em usina. Em 24/09 levou ~2 h, em 15/12
6.745 s (a 1ª, 534 s) e em 21/12 as usinas que responderam esperavam as que não respondiam."""
import threading
import time

import app
import pytest


def _linha(pid, **k):
    return dict({"usina": f"Usina {pid}", "plant_id": pid, "sem_dados": False, "strings_ativas": 10, "temp_media": None,
                 "falha_comunicacao": False, "ultima_leitura": "2026-12-21 13:00:00"}, **k)


@pytest.fixture
def mesa(monkeypatch):
    monkeypatch.setattr(app, "get_token", lambda force=False: "t")
    monkeypatch.setattr(app, "_pv_plantas_da_fonte", lambda todas, fonte: todas)
    monkeypatch.setattr(app, "_pv_fora_da_lista", lambda fonte: [])
    monkeypatch.setattr(app, "_persist_mark", lambda: None)
    monkeypatch.setattr(app, "_last_known", {})
    monkeypatch.setattr(app, "_pv_volta_medida", {})
    monkeypatch.setattr(app, "_largada_cache", {"ts": 0.0, "payload": None})
    monkeypatch.setattr(app, "_data_refreshing", {"on": False})
    monkeypatch.setattr(app, "_pv_ficaram_sem_vez", set())
    monkeypatch.setattr(app, "_cache", {"payload": None, "ts": 0.0})

    def monta(ids, processa):
        monkeypatch.setattr(app, "get_plants", lambda token, force=False: [{"id": i, "nome": f"Usina {i}"} for i in ids])
        monkeypatch.setattr(app, "process_plant", processa)
    return monta


def _por_id(p):
    return {r["plant_id"]: r for r in p["rows"]}


def test_quem_respondeu_aparece_enquanto_a_outra_e_tentada_de_novo(mesa):
    solta, na_2a, tent = threading.Event(), threading.Event(), {}

    def processa(token, p, timeout=45):
        tent[p["id"]] = tent.get(p["id"], 0) + 1
        if p["id"] == 2:
            if tent[2] == 1:
                return {"usina": "Usina 2", "plant_id": 2, "sem_dados": True, "falha_comunicacao": False, "fonte_sem_resposta": True}
            na_2a.set()
            solta.wait(10)
        return _linha(p["id"], ultima_leitura="2026-12-21 18:00:00")
    mesa((1, 2), processa)
    app._cache["payload"] = {"rows": [_linha(1), _linha(2, usina="Nome velho")]}
    app._last_known[2] = _linha(2, strings_ativas=9)
    th = threading.Thread(target=app._refresh_data_cache, daemon=True)
    th.start()
    try:
        assert na_2a.wait(5)
        r = _por_id(app._cache["payload"])
        assert r[1]["ultima_leitura"] == "2026-12-21 18:00:00" and app._cache["ts"] > 0
        # a que espera segue com a linha do ar, sem virar "sem comunicação", com o nome de agora e o erro desta volta
        assert r[2]["ultima_leitura"] == "2026-12-21 13:00:00" and r[2]["falha_comunicacao"] is False
        assert "dado_historico" not in r[2] and r[2]["usina"] == "Usina 2" and r[2]["fonte_sem_resposta"] is True
        assert app._last_known[2]["strings_ativas"] == 9, "a linha em espera não é leitura nova"
        assert app._data_refreshing["on"] is True
    finally:
        solta.set()
        th.join(5)
    r = _por_id(app._cache["payload"])
    assert r[2]["ultima_leitura"] == "2026-12-21 18:00:00" and "em_espera" not in r[2] and "fonte_sem_resposta" not in r[2]
    v = app._largada_cache["payload"]["voltas"][-1]
    assert v["parcial_s"] <= v["dur_s"]


def test_sem_usina_pendente_a_tabela_sai_uma_vez_so(mesa, monkeypatch):
    mesa((1, 2), lambda token, p, timeout=45: _linha(p["id"]))
    marcas = []
    monkeypatch.setattr(app, "_persist_mark", lambda: marcas.append(1))
    app._refresh_data_cache()
    assert len(marcas) == 1 and "parcial_s" not in app._largada_cache["payload"]["voltas"][-1]


def test_a_publicacao_parcial_que_falha_nao_derruba_a_volta(mesa):
    tent = {}

    def processa(token, p, timeout=45):
        tent[p["id"]] = tent.get(p["id"], 0) + 1
        return _linha(p["id"]) if p["id"] == 1 or tent[2] == 2 else {"usina": "Usina 2", "plant_id": 2, "sem_dados": True}
    mesa((1, 2), processa)

    def quebra(linhas):
        raise RuntimeError("x")
    assert [r["sem_dados"] for r in app.fetch_all(parcial=quebra)] == [False, False]


def test_as_novas_tentativas_param_no_prazo_e_quem_ficou_vai_na_frente(mesa, monkeypatch):
    """Cinco usinas mudas, cada tentativa com 0,25 s e prazo de 0,3 s: a volta não espera as cinco, e a volta seguinte
    começa a 3ª passada pelas que ficaram sem a vez."""
    monkeypatch.setattr(app, "CACHE_TTL", 0.3)
    ordem, passada = [], {"n": 0}

    def processa(token, p, timeout=45):
        if timeout == app.PV_TIMEOUT_1A_PASSADA:
            return {"usina": "x", "plant_id": p["id"], "sem_dados": True}
        if timeout == 60:
            ordem.append(p["id"])
            time.sleep(0.25)
        return {"usina": "x", "plant_id": p["id"], "sem_dados": True}
    mesa((1, 2, 3, 4, 5), processa)
    t0 = time.monotonic()
    linhas = app.fetch_all()
    assert time.monotonic() - t0 < 1.0 and len(linhas) == 5
    primeira = list(ordem)
    ficaram = set(app._pv_ficaram_sem_vez)
    assert primeira and ficaram == {1, 2, 3, 4, 5} - set(primeira)
    assert app._pv_volta_medida["passadas"][-1]["sem_vez"] == len(ficaram)
    ordem.clear()
    app.fetch_all()
    assert set(ordem) <= ficaram


def _muda(pid):
    return {"usina": f"Usina {pid}", "plant_id": pid, "sem_dados": True, "falha_comunicacao": False, "fonte_sem_resposta": True}


@pytest.mark.parametrize("idade_h,espera", [(0.3, True), (1.5, False)])
def test_quem_ficou_sem_a_vez_nao_vira_sem_comunicacao(mesa, monkeypatch, idade_h, espera):
    """21/12/2026, 20:35, a 1ª volta com o prazo: 75 usinas sem a 3ª tentativa saíram "sem comunicação". Sem a vez não é sem
    resposta: a linha do ar fica até a volta seguinte, se a leitura dela é de até 1 h."""
    monkeypatch.setattr(app, "CACHE_TTL", 0.0)
    lida = time.time() - idade_h * 3600
    mesa((1, 2, 3), lambda token, p, timeout=45: _linha(1) if p["id"] == 1 else _muda(p["id"]))
    monkeypatch.setattr(app, "_cache", {"payload": {"rows": [_linha(1), _linha(2), _linha(3)]}, "ts": lida})
    app._last_known.update({2: _linha(2), 3: _linha(3)})
    monkeypatch.setattr(app, "_pv_disj_espera", lambda prazo: False)         # nenhuma nova tentativa teve vez
    app._refresh_data_cache()
    r = _por_id(app._cache["payload"])
    assert app._pv_ficaram_sem_vez == {2, 3} and app._cache["payload"]["rows"]
    for pid in (2, 3):
        assert r[pid]["falha_comunicacao"] is (not espera) and ("dado_historico" in r[pid]) is (not espera)
        assert "sem_vez" not in r[pid] and r[pid]["fonte_sem_resposta"] is True
        assert r[pid].get("em_espera") == (pytest.approx(lida) if espera else None)


def test_quem_foi_tentada_e_nao_respondeu_segue_sem_comunicacao(mesa):
    mesa((1, 2), lambda token, p, timeout=45: _linha(1) if p["id"] == 1 else _muda(2))
    app._cache.update(payload={"rows": [_linha(1), _linha(2)]}, ts=time.time())
    app._last_known[2] = _linha(2)
    app._refresh_data_cache()
    r = _por_id(app._cache["payload"])[2]
    assert r["falha_comunicacao"] is True and r["dado_historico"] is True and "em_espera" not in r


def test_a_nova_tentativa_espera_o_disjuntor_fechar(mesa, monkeypatch):
    """Com o disjuntor aberto a tentativa falha na hora: às 20:27 de 21/12 a 2ª passada gastou 90 usinas e recuperou 1."""
    monkeypatch.setattr(app, "_pv_disj", {"falhas": 0, "ate": 0.0, "desde": 0.0})
    feitas = []

    def processa(token, p, timeout=45):
        if timeout == app.PV_TIMEOUT_1A_PASSADA:
            app._pv_disj["ate"] = time.time() + 0.4                          # abriu no fim da 1ª passada
            return _muda(p["id"])
        feitas.append(app._pv_disj_aberto())
        return _linha(p["id"])
    mesa((1, 2, 3), processa)
    assert not any(r.get("sem_dados") for r in app.fetch_all())
    assert feitas == [False] * 3


def test_com_a_api_pv_fora_a_espera_acaba_no_prazo(monkeypatch):
    monkeypatch.setattr(app, "_pv_disj", {"falhas": 9, "ate": time.time() + 60, "desde": 1.0})
    t0 = time.monotonic()
    assert app._pv_disj_espera(t0 + 0.3) is False and time.monotonic() - t0 < 1.0
    app._pv_disj["ate"] = 0.0
    assert app._pv_disj_espera(time.monotonic() + 5) is True and app._pv_disj_espera(time.monotonic() - 1) is False


def test_o_prazo_e_o_tempo_da_1a_passada_quando_ela_passa_da_validade(mesa, monkeypatch):
    """A API PV lenta alonga a 1ª passada; as novas tentativas ganham o mesmo tempo, e não os 5 min fixos."""
    monkeypatch.setattr(app, "CACHE_TTL", 0.0)
    feitas = []

    def processa(token, p, timeout=45):
        if timeout == app.PV_TIMEOUT_1A_PASSADA:
            time.sleep(0.4)
        else:
            feitas.append(p["id"])
        return {"usina": "x", "plant_id": p["id"], "sem_dados": True}
    mesa((1,), processa)
    app.fetch_all()
    assert feitas == [1, 1]
