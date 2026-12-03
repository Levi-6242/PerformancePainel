# -*- coding: utf-8 -*-
"""Diagnóstico de usina com a fonte fora do ar: leitura que não veio não vira zero (10/10/2026).

O caso: na prova da porta única com o Nexus, o Diagnóstico de uma usina da API PV (/painel/usina/<id>?fonte=pv) com a
fonte respondendo 504 mostrava "Inversores 0 · 0 sem produção · 0 sem com.", "Strings 0 / 0 ativas", "Hoje 0 kWh · PR
mediana 0%" e "A fonte não devolveu inversores para esta usina." — a tela de uma usina parada, sem nada dela estar
parado. O defeito é anterior à porta única (a tela lia `fetch(...).then(r => r.json())` e desenhava o corpo do erro como
dado) e é do mesmo tipo do conserto do Painel NOC no mesmo dia (sessão vencida, PG fora): só resposta 2xx com dado vira
número.

Duas metades, como pede a regra:
1. o BACKEND diz que falhou, em vez de engolir a falha e responder 200 com vazio: o trackers da API PV (e da 2C pela API
   PV), o do PG, o motor de diagnóstico da API PV, as OS do Fracttal, os inversores e a curva das strings da API PV
   quando ela responde um dict de erro. Cada um com o caso de zero DE VERDADE ao lado (a fonte respondeu, e é zero);
2. a TELA (o script inteiro da página rodando no node, com a rede dublada): cada cartão e cada aba falha por conta própria
   — "—" e o selo "Fonte X não respondeu (HTTP 504) às HH:MM: sem leitura", e o que respondeu segue com o número dele,
   inclusive o zero. A página do Diagnóstico saiu em 02/12/2026 (a Análise das usinas a substituiu) e os testes da TELA
   saíram com ela; a metade do BACKEND fica, porque as rotas seguem servindo a Sala e a Análise.

Nenhum teste fala com fonte de verdade: a sessão HTTP é dublada (e a trava do conftest.py recusaria a SunOp e a PV).
"""
import json

import pytest
import requests

import app

PID = 4242


# ── dublês da rede ──────────────────────────────────────────────────────────────────────────────────────────────────
class _Resp:
    def __init__(self, status=200, corpo=None):
        self.status_code, self._corpo, self.headers = status, corpo, {}

    def json(self):
        return self._corpo

    @property
    def text(self):
        return json.dumps(self._corpo)


class _Sessao:
    """requests.Session de mentira: cada pedido casa com o primeiro trecho de URL da lista; o que não casa é rede fora."""

    def __init__(self, rotas):
        self.rotas, self.chamadas = list(rotas), []

    def _pede(self, metodo, url, **kw):
        self.chamadas.append((metodo, url))
        for trecho, resp in self.rotas:
            if trecho in url:
                if isinstance(resp, BaseException):
                    raise resp
                return resp
        raise requests.exceptions.ConnectionError("rota não dublada no teste: " + url)

    def post(self, url, **kw):
        return self._pede("POST", url, **kw)

    def get(self, url, **kw):
        return self._pede("GET", url, **kw)


@pytest.fixture
def cli(monkeypatch):
    monkeypatch.setattr(app, "DASH_PASSWORD", "")
    monkeypatch.setattr(app, "NEXUS_SSO_CHAVE", "")
    monkeypatch.setattr(app, "_MODO_WEB", True)
    monkeypatch.setitem(app.app.config, "PROPAGATE_EXCEPTIONS", False)
    monkeypatch.setattr(app, "_pv_token_for", lambda pid: "token-de-teste")
    monkeypatch.setattr(app, "get_token", lambda force=False: "token-de-teste")
    monkeypatch.setattr(app, "get_plants", lambda token, force=False: [{"id": PID, "nome": "Usina Teste"}])
    return app.app.test_client()


def _rede(monkeypatch, rotas):
    s = _Sessao(rotas)
    monkeypatch.setattr(app, "_http", lambda: s)
    return s


# ── 1. backend ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _plant_limpo(monkeypatch):
    monkeypatch.setattr(app, "_PV_PLANT_MEMO", {})
    monkeypatch.setattr(app, "_pv_plant_falha", {})
    monkeypatch.setattr(app, "_pv_plant_devices", lambda pid: [{"device_id": 1, "device_name": "Inversor 1"},
                                                                {"device_id": 2, "device_name": "Inversor 2"}])


def test_plant_com_dict_de_erro_da_api_pv_e_504_e_nao_inversores_desligados(cli, monkeypatch):
    """A API PV responde erro com um DICT ({"error": ...}, 429 da cota, conta sem permissão). O drill tratava como "sem
    leitura" e montava a usina pelo cadastro de dispositivos com TODOS os inversores desligados e sem comunicação: a tela
    de uma usina parada."""
    _plant_limpo(monkeypatch)
    _rede(monkeypatch, [("/day_inverter", _Resp(429, {"error": "Too many requests"}))])
    r = cli.get(f"/api/plant/{PID}")
    assert r.status_code == 504, (r.status_code, r.get_json())
    j = r.get_json()
    assert "429" in j["detalhe"] and "Too many requests" in j["detalhe"]
    assert "inversores" not in j or not j["inversores"]


def test_plant_sem_leitura_de_verdade_segue_200(cli, monkeypatch):
    """Zero de verdade: a API respondeu lista vazia (a usina não leu nada hoje). Os inversores vêm do cadastro."""
    _plant_limpo(monkeypatch)
    _rede(monkeypatch, [("/day_inverter", _Resp(200, []))])
    r = cli.get(f"/api/plant/{PID}")
    assert r.status_code == 200
    assert [i["nome"] for i in r.get_json()["inversores"]] == ["Inversor 1", "Inversor 2"]


def _trk_limpo(monkeypatch):
    for nome in ("_pv_trk_plant_det", "_pv_trk_plant", "_pv_trk_dia_cache"):
        monkeypatch.setattr(app, nome, {})


def test_trackers_da_api_pv_fora_do_ar_e_502_e_nao_usina_sem_trackers(cli, monkeypatch):
    _trk_limpo(monkeypatch)
    _rede(monkeypatch, [("/trackers", requests.exceptions.ReadTimeout("simulado: a API PV não respondeu em 180 s"))])
    r = cli.get(f"/api/pv/trackers/{PID}")
    assert r.status_code == 502, (r.status_code, r.get_json())
    j = r.get_json()
    assert j["fonte"] == "API PV" and j["fonte_ok"] is False
    assert "ReadTimeout" in j["erro"] or "não respondeu" in j["erro"]
    assert j["trackers"] == [], "o corpo segue no formato de sempre (a tela antiga lê o JSON sem olhar o status)"
    assert not app._pv_trk_plant_det and not app._pv_trk_plant, "a falha não pode ficar no cache como 'sem trackers'"
    # a 2C pela API PV usa a mesma rota
    monkeypatch.setitem(app.PV_FONTES, "2capi", set(app.PV_FONTES.get("2capi") or ()) | {PID})
    assert cli.get(f"/api/owen/trackers/{PID}").status_code == 502


def test_trackers_da_api_pv_com_resposta_vazia_e_usina_sem_tracker(cli, monkeypatch):
    """Zero de verdade: a API PV respondeu 200 sem tracker nenhum (e a reserva, com o token vencido, 401)."""
    _trk_limpo(monkeypatch)
    _rede(monkeypatch, [("/v2/usinas/trackers", _Resp(401, {"message": "token"})), ("/trackers", _Resp(200, []))])
    r = cli.get(f"/api/pv/trackers/{PID}")
    assert r.status_code == 200
    j = r.get_json()
    assert j["total"] == 0 and j["trackers"] == [] and j.get("fonte_ok") is not False


def _pg_fora(*a, **k):
    raise RuntimeError("PG fora do ar (simulado)")


class _CursorVazio:
    def execute(self, *a, **k):
        pass

    def fetchall(self):
        return []


class _ConnVazia:
    def cursor(self):
        return _CursorVazio()

    def close(self):
        pass


def test_trackers_do_pg_fora_do_ar_e_503(cli, monkeypatch):
    monkeypatch.setattr(app, "_pg_trk_curva_cache", {})
    monkeypatch.setattr(app, "_pg_conn", _pg_fora)
    r = cli.get("/api/pg/trackers/321?date=2026-10-10")
    assert r.status_code == 503, (r.status_code, r.get_json())
    j = r.get_json()
    assert "PG fora do ar" in j["erro"] and j["fonte"] == "PG" and j["trackers"] == []
    # o PG voltou e a usina não tem tracker: zero de verdade, 200 (a falha não ficou presa no cache)
    monkeypatch.setattr(app, "_pg_conn", lambda: _ConnVazia())
    monkeypatch.setattr(app, "_PG_TRK_FALHA_S", 0)
    r = cli.get("/api/pg/trackers/321?date=2026-10-10")
    assert r.status_code == 200 and r.get_json()["total"] == 0


def test_motor_de_diagnostico_da_api_pv_fora_do_ar_e_504_e_nao_usina_sem_anomalia(cli, monkeypatch):
    def _plant_fora(pid, force=False):
        raise RuntimeError("API PV: ReadTimeout (simulado)")
    monkeypatch.setattr(app, "_pv_plant_inversores", _plant_fora)
    r = cli.get(f"/api/diagnostico/pv/{PID}")
    assert r.status_code == 504, (r.status_code, r.get_json())
    j = r.get_json()
    assert "ReadTimeout" in j["erro"] and j["fonte"] == "API PV" and j["diagnosticos"] == []
    # zero de verdade: a fonte respondeu e a usina não tem inversor
    monkeypatch.setattr(app, "_pv_plant_inversores", lambda pid, force=False: [])
    r = cli.get(f"/api/diagnostico/pv/{PID}")
    assert r.status_code == 200 and r.get_json()["diagnosticos"] == []


def _frac_limpo(monkeypatch):
    monkeypatch.setattr(app, "FRACTTAL_ON", True)
    monkeypatch.setattr(app, "_frac_wos_cache", {})
    monkeypatch.setattr(app, "_frac_code_cache", {})
    monkeypatch.setattr(app, "_frac_usina_ent", lambda u: {"cb": "TST100", "site": 900})
    monkeypatch.setattr(app, "_frac_inv_code", lambda u, n: "TST100-INVR1.1")


def _frac_get_dublado(estado):
    def _get(ep, *, _motivo=None, **params):
        mot = _motivo if _motivo is not None else {}
        estado["pedidos"].append(ep)
        if estado["fora"]:
            mot.update(status=429, erro="cota da empresa", reset="20")
            return None
        if ep.startswith("items/"):
            return {"data": [{"id": 77, "description": "Inversor 1.1  Huawei"}]} if estado["ativo"] else {"data": []}
        if ep.startswith("work_orders/"):
            return {"data": estado["os"]}
        return None
    return _get


_OS_ABERTA = {"wo_folio": 15001, "tasks_log_task_type_main": "Corretiva", "id_status_work_order": 1,
              "creation_date": "2026-10-09T12:00:00+00:00", "event_date": "2026-10-09T11:00:00+00:00",
              "description": "[Inversor 1.1] - Parado", "items_log_description": "Inversor 1.1 Huawei { TST100-INVR1.1 }"}


def test_os_do_fracttal_fora_do_ar_e_502_e_nao_usina_sem_os(cli, monkeypatch):
    """O Fracttal vive com a cota esgotada (429). O _frac_get devolvia None, o _frac_wos_raw guardava [] por 10 min e o
    _frac_ativo_exato guardava "ativo não existe" por 12 h: "Fracttal · OS abertas 0" por horas depois de um soluço."""
    _frac_limpo(monkeypatch)
    est = {"fora": True, "ativo": True, "os": [_OS_ABERTA], "pedidos": []}
    monkeypatch.setattr(app, "_frac_get", _frac_get_dublado(est))
    corpo = {"usina": "Usina Teste", "mes": "2026-10", "inversores": ["Inversor 1.1"]}
    r = cli.post("/api/fracttal/os", json=corpo)
    assert r.status_code == 502, (r.status_code, r.get_json())
    j = r.get_json()
    assert j["fonte"] == "Fracttal" and j["fonte_ok"] is False and "429" in j["erro"]
    assert not app._frac_wos_cache, "a falha virou 'sem OS' no cache"
    assert "TST100-INVR1.1" not in app._frac_code_cache, "a falha virou 'ativo não existe' por 12 h no cache"
    # o Fracttal voltou: a OS aparece na hora, sem esperar cache nenhum vencer
    est["fora"] = False
    r = cli.post("/api/fracttal/os", json=corpo)
    assert r.status_code == 200
    j = r.get_json()
    assert j["total"] == 2 and j["por_inversor"]["Inversor 1.1"]["os"][0]["aberta"] is True


def test_os_do_fracttal_sem_os_de_verdade_e_200_zero(cli, monkeypatch):
    _frac_limpo(monkeypatch)
    est = {"fora": False, "ativo": True, "os": [], "pedidos": []}
    monkeypatch.setattr(app, "_frac_get", _frac_get_dublado(est))
    r = cli.post("/api/fracttal/os", json={"usina": "Usina Teste", "mes": "2026-10", "inversores": ["Inversor 1.1"]})
    assert r.status_code == 200 and r.get_json()["total"] == 0
    # ativo que não existe no Fracttal (respondeu, sem item): esse sim fica no cache, e não é falha
    est["ativo"] = False
    monkeypatch.setattr(app, "_frac_code_cache", {})
    r = cli.post("/api/fracttal/os", json={"usina": "Usina Teste", "mes": "2026-10", "inversores": ["Inversor 1.1"]})
    assert r.status_code == 200 and r.get_json()["total"] == 0
    assert app._frac_code_cache["TST100-INVR1.1"]["ativo"] is None


def test_curva_das_strings_com_dict_de_erro_e_502_e_nao_sem_dados(cli, monkeypatch):
    monkeypatch.setattr(app, "_spv_cache", {})
    _rede(monkeypatch, [("/day_inverter", _Resp(401, {"error": "Invalid id, incident will be reported 2"}))])
    r = cli.get(f"/api/spv/usina/{PID}?full=1")
    assert r.status_code == 502, (r.status_code, r.get_json())
    j = r.get_json()
    assert "Invalid id" in j["erro"] and j["fonte"] == "API PV" and j["inversores"] == []
    assert "Sem dados de inversores" not in (j.get("msg") or "")
    # zero de verdade: a API respondeu lista vazia
    _rede(monkeypatch, [("/day_inverter", _Resp(200, []))])
    r = cli.get(f"/api/spv/usina/{PID}?full=1")
    assert r.status_code == 200 and "Sem dados de inversores" in r.get_json()["msg"]


def _graf_limpo(monkeypatch):
    for nome in ("_pv_trk_chart_cache", "_pv_trk_graf_cache", "_pv_trk_dia_cache"):
        monkeypatch.setattr(app, nome, {})


def test_grafico_de_trackers_da_api_pv_fora_e_502_e_nao_tracker_sem_curva(cli, monkeypatch):
    """A curva ângulo × alvo (aba Curvas, drill do tracker): a API PV em timeout e a reserva com o token vencido davam
    200 com a lista vazia, guardada 5 min — "a fonte não retornou este tracker no dia"."""
    _graf_limpo(monkeypatch)
    # "/trackerschart" antes de "/trackers": o trecho do segundo está dentro do primeiro
    _rede(monkeypatch, [("/trackerschart", _Resp(401, {"message": "token"})),
                        ("/trackers", requests.exceptions.ReadTimeout("simulado: a API PV não respondeu em 180 s"))])
    r = cli.get(f"/api/pv/trackers/{PID}/chart")
    assert r.status_code == 502, (r.status_code, r.get_json())
    j = r.get_json()
    assert j["fonte"] == "API PV" and j["fonte_ok"] is False and "ReadTimeout" in j["erro"] and "401" in j["erro"]
    assert j["trackers"] == [] and not app._pv_trk_chart_cache, "a falha não pode ficar 5 min no cache como 'sem curva'"
    # zero de verdade: a API PV respondeu o dia sem tracker e a reserva também não tem curva
    _rede(monkeypatch, [("/trackerschart", _Resp(200, {"grafico": {}})), ("/trackers", _Resp(200, []))])
    r = cli.get(f"/api/pv/trackers/{PID}/chart")
    assert r.status_code == 200 and r.get_json()["trackers"] == [] and "erro" not in r.get_json()
    # a reserva supre a API PV fora: é curva de verdade, 200
    _graf_limpo(monkeypatch)
    pts = [{"x": f"2026-10-10T{h:02d}:00:00", "y": float(h - 12) * 4} for h in range(7, 18)]
    _rede(monkeypatch, [("/trackerschart", _Resp(200, {"grafico": {"Tracker 1": pts}})),
                        ("/trackers", _Resp(504, {"error": "gateway"}))])
    r = cli.get(f"/api/pv/trackers/{PID}/chart")
    assert r.status_code == 200 and [t["id"] for t in r.get_json()["trackers"]] == ["Tracker 1"]


def test_grafico_de_trackers_do_pg_fora_e_503(cli, monkeypatch):
    monkeypatch.setattr(app, "_pg_trk_curva_cache", {})
    monkeypatch.setattr(app, "_pg_conn", _pg_fora)
    r = cli.get("/api/pg/trackers/321/chart?date=2026-10-10")
    assert r.status_code == 503, (r.status_code, r.get_json())
    j = r.get_json()
    assert j["fonte"] == "PG" and "PG fora do ar" in j["erro"] and j["trackers"] == []
    monkeypatch.setattr(app, "_pg_conn", lambda: _ConnVazia())
    monkeypatch.setattr(app, "_PG_TRK_FALHA_S", 0)
    r = cli.get("/api/pg/trackers/321/chart?date=2026-10-10")
    assert r.status_code == 200 and r.get_json()["trackers"] == []


def test_plant_da_solaredge_fora_e_502_e_nao_usina_sem_inversor(cli, monkeypatch):
    """RenoGrid: a lista de dispositivos que não veio virava 200 com inversores [] ("Inversores 0", "Hoje 0 kWh")."""
    monkeypatch.setattr(app, "se_sites", lambda: [])
    monkeypatch.setattr(app, "_se_headers", lambda: {})
    _rede(monkeypatch, [("/devices", _Resp(503, {"message": "indisponível"}))])
    r = cli.get("/api/solaredge/plant/777")
    assert r.status_code == 502, (r.status_code, r.get_json())
    j = r.get_json()
    assert j["fonte"] == "SolarEdge" and "503" in j["erro"] and j["inversores"] == []
    _rede(monkeypatch, [("/devices", requests.exceptions.ConnectionError("simulado: sem rota"))])
    assert cli.get("/api/solaredge/plant/777").status_code == 502
    # zero de verdade: a SolarEdge respondeu o site sem dispositivo
    _rede(monkeypatch, [("/devices", _Resp(200, []))])
    r = cli.get("/api/solaredge/plant/777")
    assert r.status_code == 200 and r.get_json()["inversores"] == []


def test_plant_do_pg_com_o_snapshot_frio_e_503(cli, monkeypatch):
    """O pedido do Nexus só lê o snapshot que já existe; frio, recebia {} e o drill dizia que a usina não tem inversor."""
    monkeypatch.setattr(app, "_pg_get_snapshot", lambda force=False: ([], {}))
    r = cli.get("/api/pg/plant/20")
    assert r.status_code == 503, (r.status_code, r.get_json())
    assert r.get_json()["fonte"] == "PG" and r.get_json()["inversores"] == []
    # snapshot montado e a usina fora dele: o drill responde 200 sem inversor (a fonte leu, e não tem)
    monkeypatch.setattr(app, "_pg_get_snapshot", lambda force=False: ([{"plant_id": 21}], {21: []}))
    monkeypatch.setattr(app, "_pg_pr_get", lambda dia, force=False: ([], {}))
    r = cli.get("/api/pg/plant/20")
    assert r.status_code == 200 and r.get_json()["inversores"] == []


def _osperf_limpo(monkeypatch, tmp_path):
    monkeypatch.setattr(app, "FRACTTAL_ON", True)
    monkeypatch.setattr(app, "_frac_fractall_map", lambda: {"usina teste": "UFV Teste Fractall"})
    monkeypatch.setattr(app, "_os_atribuidas_de", lambda u: [])
    monkeypatch.setattr(app, "_frac_osperf_idx", {})
    monkeypatch.setattr(app, "_frac_openwo_idx", {})
    monkeypatch.setattr(app, "_frac_osperf_ts", 0.0)
    monkeypatch.setattr(app, "_frac_osperf_falha", None)
    monkeypatch.setattr(app, "_FRAC_OSPERF_FILE", str(tmp_path / "frac_osperf_index.json"))


def _wo_perf(folio):
    return {"wo_folio": folio, "groups_1_description": "UFV Teste Fractall", "id_status_work_order": 1,
            "labels": [{"id": app.FRAC_OS_PERF_LABEL}], "description": "[Inversor 1.1] - Abaixo",
            "items_log_description": "Inversor 1.1 { TST100-INVR1.1 }", "creation_date": "2026-10-09T12:00:00+00:00"}


def test_os_de_performance_com_o_fracttal_fora_e_sem_indice_e_502(cli, monkeypatch, tmp_path):
    """Boot frio com a cota do Fracttal esgotada: a varredura lia o None como "acabaram as OS", gravava o índice VAZIO
    por 30 min e a rota respondia 200 com os: [] — o cartão "Fracttal · OS abertas" somava 0."""
    _osperf_limpo(monkeypatch, tmp_path)
    est = {"fora": True, "ativo": True, "os": [], "pedidos": []}
    monkeypatch.setattr(app, "_frac_get", _frac_get_dublado(est))
    r = cli.get("/api/os-performance?usina=Usina Teste")
    assert r.status_code == 502, (r.status_code, r.get_json())
    j = r.get_json()
    assert j["fonte"] == "Fracttal" and "429" in j["erro"] and j["os"] == []
    assert not (tmp_path / "frac_osperf_index.json").exists(), "a falha gravou o índice vazio no disco"
    n = len(est["pedidos"])
    assert cli.get("/api/os-performance?usina=Usina Teste").status_code == 502
    assert len(est["pedidos"]) == n, "logo depois da falha a rota não varre de novo (a cota é da empresa inteira)"
    # o Fracttal voltou e a usina não tem OS de Performance aberta: zero de verdade, 200
    est["fora"] = False
    monkeypatch.setattr(app, "FRAC_OSPERF_FALHA_S", 0)
    r = cli.get("/api/os-performance?usina=Usina Teste")
    assert r.status_code == 200 and r.get_json()["os"] == [] and app._frac_osperf_falha is None


def test_os_de_performance_falha_no_meio_da_varredura_mantem_o_indice_anterior(cli, monkeypatch, tmp_path):
    """A 2a página que não veio encerrava a varredura como fim de lista e gravava só a 1a: as OS das outras páginas
    sumiam por 30 min. Agora o índice anterior fica, e a rota segue servindo a última leitura boa."""
    _osperf_limpo(monkeypatch, tmp_path)
    anterior = {"ufv teste fractall": [{"os": 999, "categoria": "Performance", "status": "Em andamento", "nota": "x",
                                        "sub": "Inversor 1.1", "data": "2026-10-01", "aberta": True}]}
    monkeypatch.setattr(app, "_frac_osperf_idx", anterior)
    pedidos = []

    def _get(ep, *, _motivo=None, **p):
        pedidos.append(p.get("start"))
        if p.get("start", 0) == 0:
            return {"data": [_wo_perf(15001)] * 200, "total": 400}
        _motivo.update(status=429, erro="cota", reset="9")
        return None
    monkeypatch.setattr(app, "_frac_get", _get)
    r = cli.get("/api/os-performance?usina=Usina Teste")
    assert r.status_code == 200 and [o["os"] for o in r.get_json()["os"]] == [999], r.get_json()
    assert pedidos == [0, 200] and app._frac_osperf_idx is anterior and app._frac_osperf_falha


def _cascata_dublada(monkeypatch, livro_fora=False):
    class _J:
        def __init__(self, d):
            self.d = d

        def get_json(self):
            return self.d

    def _livro_fora(f, force=False):
        raise RuntimeError("livro de paradas fora (simulado)")
    serie = {"usina": "Usina Teste", "pot": 5.0, "meta": 0.8, "meta_ger": 20.0, "meta_poa": 5.5,
             "pontos": [{"geracao": 19.0, "poa": 5.2}, {"geracao": 18.0, "poa": 5.0}]}
    monkeypatch.setattr(app, "api_g_diario", lambda: _J(serie))
    monkeypatch.setattr(app, "_fonte_da_usina", lambda u: "pg")
    monkeypatch.setattr(app, "_paradas_book_get", _livro_fora if livro_fora else (lambda f, force=False: {"rows": []}))
    monkeypatch.setattr(app, "_trk_frota_total", lambda *a, **k: 60)
    _frac_limpo(monkeypatch)


def test_cascata_com_o_fracttal_fora_marca_os_degraus_de_os_sem_leitura(cli, monkeypatch):
    """A queda de energia e o equipamento vêm das OS do Fracttal. Com ele em 429 os dois degraus saíam 0 e o "não
    explicado" ficava com tudo, sem nada dizer que era falta de leitura. O mesmo com o livro de paradas (tracker)."""
    _cascata_dublada(monkeypatch)
    est = {"fora": True, "ativo": True, "os": [], "pedidos": []}
    monkeypatch.setattr(app, "_frac_get", _frac_get_dublado(est))
    j = cli.get("/api/cascata?usina=Usina Teste&ano=2026&mes=10").get_json()
    assert j["ok"] is True and j["fracttal_ok"] is False and "429" in j["fracttal_erro"], j
    assert j["trk_ok"] is True
    est["fora"] = False                 # o Fracttal respondeu, sem OS no mês: zero de verdade
    j = cli.get("/api/cascata?usina=Usina Teste&ano=2026&mes=10").get_json()
    assert j["fracttal_ok"] is True and j["fracttal_erro"] is None and j["perda_deslig"] == 0
    _cascata_dublada(monkeypatch, livro_fora=True)
    monkeypatch.setattr(app, "_frac_get", _frac_get_dublado(est))
    j = cli.get("/api/cascata?usina=Usina Teste&ano=2026&mes=10").get_json()
    assert j["trk_ok"] is False and "livro de paradas" in j["trk_erro"] and j["fracttal_ok"] is True


# ── 3. o aviso de sessão ganhou o fim do texto para a tela que lê uma vez ───────────────────────────────────────────
def test_falhou_com_fim_proprio_nao_promete_tentar_de_novo(tmp_path):
    from test_sessao_vencida_sem_numero_falso import _aviso
    r = _aviso({}, """
      const S = window.gcSessaoDaPlataforma;
      S.falhou("Fonte API PV: HTTP 504 às 14:32", "", "sem leitura nos cartões com —, não é usina parada.");
      const f1 = faixa(); S.falhou("HTTP 502", "de 14:32"); out({ f1, f2: faixa() });""", tmp_path)
    assert "Não atualizou</b> (Fonte API PV: HTTP 504 às 14:32): sem leitura nos cartões com —" in r["f1"]["html"]
    assert "Tento de novo" not in r["f1"]["html"]
    assert "os números na tela são de 14:32. Tento de novo sozinho." in r["f2"]["html"], "o texto de sempre não muda"
