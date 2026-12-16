# -*- coding: utf-8 -*-
"""O resumo da Performance para o Início do Nexus (12/12/2026): as contas de `inicio_performance.py` e a rota
`/api/inicio/performance`, com o Gerencial, a régua do COS, o pacote do mês, os chamados, o tempo real e o diagnóstico da
usina dublados (nenhuma fonte de verdade é chamada)."""
import json
import time

import pytest

import app
import inicio_performance as ip
import leitura_nexus as ln


def _u(nome, cli, pr, meta, at, prod, p50, prod_pr=None, oculta=None):
    return {"u": nome, "c": cli, "pr": pr, "meta": meta, "at": at, "prod": prod, "p50": p50,
            "prod_pr": prod if prod_pr is None else prod_pr, "oculta": oculta}


LINHAS = [_u("Usina A", "Cliente X", 70.0, 80.0, 60.0, 100.0, 166.0),
          _u("Usina B", "Cliente X", 79.0, 80.0, 98.0, 98.0, 100.0),
          _u("Usina C", "Cliente Y", 95.0, 80.0, 120.0, 120.0, 100.0),
          _u("Usina D", "Cliente Y", None, None, 100.0, 50.0, 50.0),
          _u("Usina Oculta", "Cliente Y", 10.0, 80.0, 10.0, 1.0, 10.0, oculta={"quem": "Ana"})]


# ── o mês ──────────────────────────────────────────────────────────────────────────────
def test_o_pr_com_expurgos_e_a_conta_da_analise_e_sem_queda_e_o_proprio_pr():
    us = ip.usinas_do_mes(LINHAS, {"usinaa": {"mwh": 10.0, "quedas": 2, "of": None}})
    por = {u["u"]: u for u in us}
    assert "Usina Oculta" not in por                                     # a que a equipe ocultou não entra
    assert por["Usina A"]["prx"] == pytest.approx(70.0 * 110 / 100) and por["Usina A"]["quedas"] == 2
    assert por["Usina B"]["prx"] == 79.0 and por["Usina B"]["exp"] == 0   # sem queda no COS: o PR com expurgos é o PR
    assert por["Usina D"]["prx"] is None and por["Usina D"]["sx"] == "neutro"
    assert por["Usina A"]["falta"] == pytest.approx(66.0)


def test_a_usina_com_o_expurgo_em_calculo_fica_pendente_e_fora_da_conta():
    us = ip.usinas_do_mes(LINHAS, {"usinaa": None})
    a = next(u for u in us if u["u"] == "Usina A")
    assert a["pend"] and a["prx"] is None
    r = ip.resultado(us)
    assert r["pend"] == 1 and r["com_pr"] == 2 and r["abaixo"] == 1       # só B e C contam; B está abaixo da meta
    cx = next(c for c in r["clientes"] if c["cliente"] == "Cliente X")
    assert cx["pend"] == 1 and cx["com_pr"] == 1


def test_o_expurgo_tira_a_usina_de_abaixo_da_meta_e_o_cliente_e_ponderado():
    us = ip.usinas_do_mes(LINHAS, {"usinab": {"mwh": 2.0, "quedas": 1, "of": None}})
    r = ip.resultado(us)
    assert r["abaixo_sem_expurgo"] == 2 and r["abaixo"] == 1 and r["com_expurgo"] == 1 and r["n"] == 4 and r["com_pr"] == 3
    assert r["at"] == pytest.approx((100 + 98 + 120 + 50) / (166 + 100 + 100 + 50) * 100, abs=.5)
    cx, cy = r["clientes"]                                               # do pior para o melhor contra a meta
    assert cx["cliente"] == "Cliente X" and cy["cliente"] == "Cliente Y"
    # o peso é o esperado a 100% de PR (geração do PR ÷ PR): A 100/0,70 e B 98/0,79
    da, db = 100 / 70.0, 98 / 79.0
    assert cx["prx"] == pytest.approx((70.0 * da + 79.0 * 100 / 98 * db) / (da + db), abs=.06)
    assert [q["u"] for q in cx["usinas"]] == ["Usina A", "Usina B"]       # o crítico primeiro
    assert cx["impacto"][0]["u"] == "Usina A" and cx["impacto"][0]["falta"] == 66.0


def test_o_maior_ofensor_e_o_de_mais_energia():
    of = [{"t": "Tracker parado", "kwh": 900, "cob": {"txt": "sem chamado"}}, {"t": "String sem corrente", "kwh": 3600,
                                                                               "cob": {"txt": "x" * 200}}]
    m = ip.maior_ofensor(of)
    assert m["t"] == "String sem corrente" and m["mwh"] == 3.6 and len(m["txt"]) == 70
    assert ip.maior_ofensor([]) is None and ip.maior_ofensor(None) is None


# ── dado suspeito ────────────────────────────────────────────────────────────────────────
def test_a_regua_do_dado_suspeito_e_a_ordem():
    """Levi, 12/12/2026: "Esse PR é calculado com geração e IPOA real. Se tiver alguma divergência pode ser falha nos
    dados": a "meta acima de 110% / abaixo de 65%" é o PR sobre a META DE PR (no esboço tinha saído sobre o P50)."""
    linhas = LINHAS + [_u("Usina E", "Cliente X", 50.0, 80.0, 100.0, 100.0, 100.0)]
    us = ip.usinas_do_mes(linhas, {"usinae": {"mwh": 1.0, "quedas": 1, "of": None}})
    s = ip.suspeitos(us)
    # C: PR 95 (acima de 90) e 119% da meta de PR, nada no COS; E: PR a 62,5% da meta e tem queda no COS.
    # A (60% do P50, mas PR a 87,5% da meta) NÃO é mais suspeita: a régua deixou de olhar a geração sobre o P50
    assert s["n"] == 2 and s["pr_alto"] == 1 and s["rel_alto"] == 1 and s["rel_baixo"] == 1 and s["sem_cos"] == 1
    assert [x["u"] for x in s["linhas"]] == ["Usina C", "Usina E"]        # primeiro a que o COS não explica
    assert s["linhas"][0]["motivos"] == ["PR acima de 90%", "PR acima de 110% da meta"] and s["linhas"][0]["rel"] == 119
    assert s["linhas"][1]["motivos"] == ["PR abaixo de 65% da meta"] and s["linhas"][1]["rel"] == 62
    assert s["barras"] == [["PR acima de 90%", 1], ["PR acima de 110% da meta", 1], ["PR abaixo de 65% da meta", 1],
                           ["PR anômalo (POA ou potência)", 0]]          # o PR que não vale, desde 15/12/2026
    assert s["regua"] == {"pr": 90.0, "rel_alto": 110.0, "rel_baixo": 65.0} and "meta de PR" in s["regua_txt"]
    # na régua exata não é suspeito; sem PR ou sem meta de PR a usina não é julgada (a geração sobre o P50 não conta)
    assert ip.motivos({"pr": 88.0, "meta": 80.0}) == [] and ip.motivos({"pr": 52.0, "meta": 80.0}) == []
    assert ip.motivos({"pr": None, "meta": 80.0, "at": 10.0}) == [] and ip.motivos({"pr": 70.0, "meta": None, "at": 200.0}) == []
    assert ip.motivos({"pr": 90.0, "meta": 100.0}) == [] and ip.motivos({"pr": 90.1, "meta": 100.0}) == ["PR acima de 90%"]

def test_a_lista_do_dado_suspeito_leva_todas_as_que_o_cos_nao_explica():
    """Levi, 14/12/2026: "pode fazer a gaveta listar todas". O painel dizia "11 sem explicação no COS" e a gaveta
    entregava 10 linhas: a Ouro Branco V (a 11ª, a 110,9% da meta) contava e não aparecia. As sem explicação vão
    TODAS; as que o COS explica só completam a lista até as 10 de sempre."""
    sem = [_u(f"Sem {i:02d}", "Cliente X", 95.0 + i, 80.0, 100.0, 100.0, 100.0) for i in range(12)]
    com = [_u(f"Com {i:02d}", "Cliente Y", 40.0, 80.0, 100.0, 100.0, 100.0) for i in range(5)]
    exp = {ip.nrm(u["u"]): {"mwh": 1.0, "quedas": 1, "of": None} for u in com}
    s = ip.suspeitos(ip.usinas_do_mes(sem + com, exp))
    assert s["n"] == 17 and s["sem_cos"] == 12
    assert len(s["linhas"]) == 12 and all(not x["quedas"] for x in s["linhas"])   # as 12, e nenhuma explicada no lugar
    # com menos de 10 sem explicação a lista segue com 10: as que o COS explica completam
    s = ip.suspeitos(ip.usinas_do_mes(sem[:3] + com + [_u(f"Mais {i}", "Cliente Y", 40.0, 80.0, 100.0, 100.0, 100.0)
                                                          for i in range(6)],
                                      dict(exp, **{ip.nrm(f"Mais {i}"): {"mwh": 1.0, "quedas": 2, "of": None} for i in range(6)})))
    assert s["n"] == 14 and s["sem_cos"] == 3 and len(s["linhas"]) == ip.LINHAS_SUSPEITOS
    assert [bool(x["quedas"]) for x in s["linhas"]] == [False] * 3 + [True] * 7


# ── parou e não voltou ───────────────────────────────────────────────────────────────────────
def _trk(usina, cli, tracker, inicio, fim=None, fonte="pv", pid="1", cronico=False):
    return {"fonte": fonte, "plant_id": pid, "usina": usina, "cliente": cli, "tracker": tracker, "inicio": inicio, "fim": fim,
            "cronico": cronico}


FALHAS = {"periodo": ["2026-12-01", "2026-12-03"], "gerado_em": "2026-12-03 13:46",
          "trackers": {"rows": [
              _trk("Sol 1", "Cliente X", "T1", "2026-12-01 09:00"),
              _trk("Sol 1", "Cliente X", "T1", "2026-12-02 09:00"),               # o mesmo tracker parou de novo: conta 1
              _trk("Sol 1", "Cliente X", "T1", "2026-12-02 10:00", pid="2"),      # a 2ª planta da usina: outro tracker
              _trk("Sol 1", "Cliente X", "T2", "2026-12-01 09:00", fim="2026-12-01 10:00"),
              _trk("Lua", "Cliente Y", "T9", "2026-12-03 08:00", cronico=True),
              _trk("Mar", "Cliente Y", "T5", "2026-12-03 08:00", pid="7"),
              _trk("Sem cadastro", "", "T1", "2026-12-01 08:00", pid="99")]},
          "strings": {"episodios": [
              {"fonte": "pv", "plant_id": "1", "usina": "Sol 1", "cliente": "Cliente X", "inversor": "Inv 1", "string": "1.1",
               "inicio": "2026-12-01 09:00", "fim": None, "dias": 3},
              {"fonte": "pv", "plant_id": "1", "usina": "Sol 1", "cliente": "Cliente X", "inversor": "Inv 1", "string": "1.2",
               "inicio": "2026-12-03 09:00", "fim": None, "dias": 1},
              {"fonte": "pv", "plant_id": "1", "usina": "Sol 1", "cliente": "Cliente X", "inversor": "Inv 1", "string": "1.3",
               "inicio": "2026-12-01 09:00", "fim": "2026-12-02 06:00", "dias": 1},
              {"fonte": "pv", "plant_id": "99", "usina": "Sem cadastro", "cliente": "", "inversor": "Inv 1", "string": "1.1",
               "inicio": "2026-12-01 06:10", "fim": None, "dias": 3}]}}
CHAMADOS = {"ok": True, "chamados_ok": True, "lido_em": "2026-12-03T12:00:00Z", "por_usina": {"pv|7": {"T5": ["101"]}},
            "chamados": {"101": {"situacao": "aberto", "dias": 45}, "102": {"situacao": "aberto", "dias": 3},
                         "103": {"situacao": "fechado", "dias": 400}}}
TEMPO_REAL = {"cache_ts": "10:00:00", "grupos": [
    {"cliente": "Cliente X", "n_usinas": 2, "usinas": [
        {"usina": "Sol 1", "status": "ok", "trk_com_os": 0, "ultima_leitura": "2026-12-03 09:55:00", "partes": []},
        {"usina": "Sol 2", "status": "sem_comm", "trk_com_os": 0, "ultima_leitura": None, "partes": []}]},
    {"cliente": "Cliente Y", "n_usinas": 2, "usinas": [
        {"usina": "Lua", "status": "sem_comm", "trk_com_os": 1, "ultima_leitura": "2026-12-02 05:46:00", "partes": []},
        {"usina": "Mar", "status": "ok", "trk_com_os": 0, "ultima_leitura": "2026-12-03 09:55:00", "partes": []}]}]}


def test_trackers_parados_sem_chamado_nem_os_de_acompanhamento():
    t = ip.trackers(FALHAS, CHAMADOS, TEMPO_REAL)
    assert t["ok"] and t["total"] == 4 and t["usinas"] == 3              # Sol 1: T1 das duas plantas; Lua T9; Mar T5
    # a Lua tem OS de acompanhamento no tempo real e a Mar tem chamado ligado ao T5: só a Sol 1 está descoberta
    assert t["sem"] == 2 and t["usinas_sem"] == 1 and t["com_chamado"] == 1
    assert t["linhas"] == [{"usina": "Sol 1", "cliente": "Cliente X", "n": 2, "dias": 3, "cronicos": 0}]
    assert t["serie"] == [["2026-12-01", 2, 1], ["2026-12-02", 2, 2], ["2026-12-03", 2, 2]]
    assert t["mes_paradas"] == 6 and t["mes_abertas"] == 5
    assert t["fora"] == {"plantas": 1, "n": 1, "usinas": ["Sem cadastro"]}  # a planta sem cliente não entra na conta


def test_sem_a_leitura_dos_chamados_e_do_tempo_real_a_usina_nao_some():
    t = ip.trackers(FALHAS, None, None)
    assert t["ok"] and t["sem"] == 4 and t["usinas_sem"] == 3 and not t["chamados_lidos"] and not t["tempo_real_lido"]


def test_strings_sem_corrente_e_as_de_tres_dias_ou_mais():
    s = ip.strings(FALHAS)
    assert s["ok"] and s["total"] == 2 and s["usinas"] == 1 and s["d3"] == 1 and s["mes_paradas"] == 3
    assert s["linhas"] == [{"usina": "Sol 1", "cliente": "Cliente X", "n": 2, "d3": 1, "dias": 3}]
    assert s["fora"]["n"] == 1 and s["serie"][0] == ["2026-12-01", 2, 1]


def test_sem_comunicacao_e_chamados_em_aberto():
    c = ip.comunicacao(TEMPO_REAL)
    assert c["ok"] and c["n"] == 2 and c["total"] == 4
    assert c["por_cliente"] == [{"cliente": "Cliente X", "n": 1}, {"cliente": "Cliente Y", "n": 1}]
    assert c["linhas"][0] == {"usina": "Sol 2", "cliente": "Cliente X", "ultima": ""}
    ch = ip.chamados_de_tracker(CHAMADOS)
    assert ch == {"ok": True, "abertos": 2, "velhos": 1, "dias_regua": 30, "mais_antigo": 45}


def test_a_parte_que_nao_veio_diz_o_motivo_e_as_outras_seguem():
    r = ip.resumo(None, None, None, {"chamados_ok": False, "motivo": "lendo o Acompanhamento de chamados no banco"},
                  {"aquecendo": True, "grupos": []})
    assert not r["resultado"]["ok"] and "Análise" in r["resultado"]["motivo"] and not r["suspeitos"]["ok"]
    assert not r["trackers"]["ok"] and not r["strings"]["ok"] and "Ocorrências" in r["strings"]["motivo"]
    assert not r["comunicacao"]["ok"] and r["chamados_trk"]["motivo"] == "lendo o Acompanhamento de chamados no banco"
    cheio = ip.resumo(LINHAS, {}, FALHAS, CHAMADOS, TEMPO_REAL)
    assert all(cheio[k]["ok"] for k in ("resultado", "suspeitos", "trackers", "strings", "comunicacao", "chamados_trk"))


# ── a rota ───────────────────────────────────────────────────────────────────────────────
GER = {"cache_ts": "16:47:32", "usinas": [
    {"usina": "Usina A", "cliente": "Cliente X", "atingimento": 60.0, "pr": 70.0, "pr_meta": 80.0, "prod": 100.0,
     "prod_pr": 100.0, "p50": 166.0},
    {"usina": "Usina B", "cliente": "Cliente X", "atingimento": 98.0, "pr": 79.0, "pr_meta": 80.0, "prod": 98.0,
     "prod_pr": 98.0, "p50": 100.0},
    {"usina": "Usina C", "cliente": "Cliente Y", "atingimento": 120.0, "pr": 95.0, "pr_meta": 80.0, "prod": 120.0,
     "prod_pr": 120.0, "p50": 100.0}]}
# a Usina B tem uma queda da rede no COS (a OS 7, escopo a usina inteira) e a C só uma ocorrência de inversor
DISP = {"periodo": ["2026-12-01", "2026-12-02"], "usinas": [{"usina": "Usina B"}, {"usina": "Usina C"}],
        "diario": {"Usina B": {"2026-12-01": {"disp": 90.0, "os": [{"folio": "7", "h": 2}]}},
                   "Usina C": {"2026-12-01": {"disp": 95.0, "os": [{"folio": "8", "h": 1}]}}},
        "oss": [{"folio": "7", "usinas": ["Usina B"], "escopo": [{"usina": "Usina B", "rotulo": "Usina inteira"}]},
                {"folio": "8", "usinas": ["Usina C"], "escopo": [{"usina": "Usina C", "rotulo": "Inversor 2"}]}]}


@pytest.fixture
def cli(tmp_path, monkeypatch):
    estado = tmp_path / "estado.json"
    estado.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(app, "STATE_PATH", str(estado))
    monkeypatch.setattr(app, "_gerencial_payload", lambda **k: GER)
    monkeypatch.setattr(app, "_falhas_disp_mes", lambda mes: DISP)
    monkeypatch.setattr(app, "_au_falhas", lambda mes: FALHAS)
    monkeypatch.setattr(app, "_au_view", lambda fn, rota, **q: CHAMADOS)
    monkeypatch.setattr(app, "_entrada_tr_payload", lambda: TEMPO_REAL)
    pedidos = []

    def diag(usina, mes):
        pedidos.append(usina)
        if usina == "Usina A":
            raise RuntimeError("o BD não respondeu")
        return {"ger": {"pr_exp": {"pr": 80.61, "delta": 1.61, "mwh": 2.0, "quedas": 1}},
                "ofensores": [{"t": "Queda da rede", "kwh": 2000, "cob": {"txt": "OS 7"}}]}
    monkeypatch.setattr(app, "_au_diagnostico", diag)
    monkeypatch.setattr(app, "_INI_PERF_ARQ", str(tmp_path / "expurgos.json"))
    monkeypatch.setattr(app, "_INI_PERF_PAUSA_S", 0)
    monkeypatch.setattr(app, "_AU_DIAG", {})
    app._INI_PERF.update(mes=None, t=0.0, exp={}, montando=False, feitas=0, de=0, erros=0, disco=False)
    app._INI_PERF_RESP.update(t=0.0, out=None, volta=-1)
    app.app.config["TESTING"] = True
    with app.app.test_client() as c:
        c.pedidos = pedidos
        yield c
    _esperar()


def _esperar(teto=5.0):
    fim = time.time() + teto
    while app._INI_PERF["montando"] and time.time() < fim:
        time.sleep(0.02)
    assert not app._INI_PERF["montando"]


def test_a_rota_calcula_o_expurgo_por_tras_so_nas_usinas_que_precisam(cli, tmp_path):
    j = cli.get("/api/inicio/performance").get_json()
    assert j["ok"] and j["frescor"]["analise"] == "16:47:32" and j["frescor"]["falhas"] == "2026-12-03 13:46"
    _esperar()
    # o diagnóstico só da B (queda da rede no COS) e da A (a que mais puxa o Cliente X para baixo); a C, sem queda e
    # acima do P50, não pede diagnóstico: o PR com expurgos dela é o próprio PR
    assert sorted(cli.pedidos) == ["Usina A", "Usina B"]
    j = cli.get("/api/inicio/performance").get_json()                    # a conta derruba a cópia de 60 s ao terminar
    por = {q["u"]: q for c in j["resultado"]["clientes"] for q in c["usinas"]}
    assert por["Usina B"]["prx"] == pytest.approx(79.0 * 100 / 98, abs=.06) and por["Usina B"]["quedas"] == 1
    assert por["Usina C"]["prx"] == 95.0 and not por["Usina C"]["pend"]
    # a que falhou segue sem expurgo lido, e a rota diz quantas
    assert por["Usina A"]["pend"] and j["expurgo"] == {"montando": False, "feitas": 2, "de": 2, "erros": 1, "pendentes": 1,
                                                        "calculado_em": j["expurgo"]["calculado_em"]}
    assert j["resultado"]["abaixo"] == 0 and j["resultado"]["abaixo_sem_expurgo"] == 1 and j["resultado"]["pend"] == 1
    guardado = json.loads((tmp_path / "expurgos.json").read_text(encoding="utf-8"))
    assert guardado["exp"]["usinab"]["mwh"] == 2.0 and guardado["exp"]["usinab"]["of"]["t"] == "Queda da rede"
    # a que falhou não é tentada de novo a cada leitura
    app._INI_PERF_RESP.update(t=0.0)
    cli.get("/api/inicio/performance")
    _esperar()
    assert sorted(cli.pedidos) == ["Usina A", "Usina B"]


def test_depois_de_um_reinicio_o_expurgo_guardado_vale_sem_refazer(cli, tmp_path):
    (tmp_path / "expurgos.json").write_text(json.dumps({
        "mes": time.strftime("%Y-%m"), "t": time.time(),
        "exp": {"usinaa": {"mwh": 0.0, "quedas": 0, "of": None}, "usinab": {"mwh": 4.9, "quedas": 3, "of": None}}}), encoding="utf-8")
    j = cli.get("/api/inicio/performance").get_json()
    _esperar()
    assert cli.pedidos == [] and j["expurgo"]["pendentes"] == 0
    por = {q["u"]: q for c in j["resultado"]["clientes"] for q in c["usinas"]}
    assert por["Usina B"]["quedas"] == 3 and por["Usina B"]["prx"] == pytest.approx(79.0 * 102.9 / 98, abs=.06)


def test_o_gerencial_fora_nao_derruba_o_resto(cli, monkeypatch):
    monkeypatch.setattr(app, "_gerencial_payload", lambda **k: {"erro": "PG fora", "usinas": []})
    r = cli.get("/api/inicio/performance")
    j = r.get_json()
    assert r.status_code == 200 and not j["resultado"]["ok"] and not j["suspeitos"]["ok"]
    assert j["trackers"]["ok"] and j["strings"]["ok"] and j["comunicacao"]["ok"] and cli.pedidos == []


def test_a_chave_de_leitura_do_nexus_alcanca_so_a_rota_exata():
    assert ln.permitido("GET", "/api/inicio/performance")
    assert not ln.permitido("POST", "/api/inicio/performance")
    assert not ln.permitido("GET", "/api/inicio/performance/outra")
    assert not ln.permitido("GET", "/api/inicio/performance", ("force",))
    assert not ln.permitido("GET", "/api/inicio")
