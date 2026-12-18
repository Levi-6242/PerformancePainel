# -*- coding: utf-8 -*-
"""Análise das usinas (25/11/2026): a tela e as rotas da entrega 1 (a visão inicial), com o Gerencial e a régua do COS
dublados. O estado (as ocultas) vai para um arquivo de teste."""
import json

import pytest

import app

GER = {"cache_ts": "16:47:32", "mes": "11/2026",
       "usinas": [{"usina": "Usina A", "cliente": "Cliente X", "atingimento": 96.6, "pr": 69.8, "pr_meta": 83.3, "prod": 349.4,
                   "prod_pr": 349.4, "ipoa": 153.7, "p50": 361.7, "pot_mwp": 3.256, "dias_cob": 20},
                  {"usina": "Usina B", "cliente": "Cliente Y", "atingimento": 101.0, "pr": 80.0, "pr_meta": 80.0, "prod": 50,
                   "prod_pr": 50, "ipoa": 150, "p50": 49.5, "pot_mwp": 0.4, "dias_cob": 20}]}
DISP = {"periodo": ["2026-11-01", "2026-11-02"], "usinas": [{"usina": "Usina A"}],
        "diario": {"Usina A": {"2026-11-01": {"disp": 89.7, "h_eq": 1.029}}}, "oss": [{"folio": "1", "usinas": ["Usina A"]}]}


@pytest.fixture
def cli(tmp_path, monkeypatch):
    estado = tmp_path / "estado.json"
    estado.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(app, "STATE_PATH", str(estado))
    monkeypatch.setattr(app, "_AU_LOG", str(tmp_path / "analise.log"))
    pedidos = []
    monkeypatch.setattr(app, "_gerencial_payload", lambda **k: pedidos.append(k) or GER)
    monkeypatch.setattr(app, "_falhas_disp_mes", lambda mes: DISP if mes == "2026-11" else None)
    monkeypatch.setattr(app, "INFO_GERAL", {"usina a": {"usina": "Usina A", "mobilizacao": "2025-10-20"}})
    monkeypatch.setattr(app, "_au_uids", lambda nomes: {})          # o Registro mestre do Nexus fica fora do teste
    app.app.config["TESTING"] = True
    with app.app.test_client() as c:
        c.pedidos = pedidos
        yield c


def test_a_tela_abre_debaixo_do_painel_sem_o_raw_do_jinja_e_sem_lista_do_navegador(cli):
    r = cli.get("/painel/analise-das-usinas")
    h = r.get_data(as_text=True)
    assert r.status_code == 200 and "{% raw %}" not in h and "Análise das usinas" in h
    # todo seletor no estilo do Nexus (Levi, 25/11/2026): nada de <select> nem <datalist> do navegador
    assert "<select" not in h and "<datalist" not in h and "/api/analise/usinas" in h


def test_a_visao_do_mes_junta_o_gerencial_e_a_regua_do_cos(cli):
    j = cli.get("/api/analise/usinas?mes=2026-11").get_json()
    a, b = j["usinas"]
    assert a["u"] == "Usina A" and a["disp"] == pytest.approx((89.7 + 100) / 2, abs=.05) and a["nos"] == 1 and a["mob"] == "2025-10-20"
    assert b["disp"] is None and b["nos"] is None and b["sinal"] == "ok"
    assert j["mes_pedido"] == "2026-11"
    # o mês corrente vai ao Gerencial sem ano e mês (o snapshot de agora); o passado, com eles
    cli.get("/api/analise/usinas?mes=2025-03")
    assert cli.pedidos[-1] == {"ano": 2025, "mes": 3}
    cli.get("/api/analise/usinas")
    assert cli.pedidos[-1] == {"ano": None, "mes": None}


def test_mes_fora_do_formato_e_recusado_e_o_gerencial_fora_e_503(cli, monkeypatch):
    assert cli.get("/api/analise/usinas?mes=11-2026").status_code == 400
    monkeypatch.setattr(app, "_gerencial_payload", lambda **k: {"erro": "PG fora", "usinas": []})
    r = cli.get("/api/analise/usinas?mes=2026-11")
    assert r.status_code == 503 and "PG fora" in r.get_json()["erro"]


def test_ocultar_vale_para_a_equipe_com_quem_e_quando_e_mostrar_tira(cli):
    r = cli.post("/api/analise/ocultas", json={"usina": "Usina B", "oculta": True, "nick": "Ana"}).get_json()
    assert r["ok"] and r["ocultas"]["Usina B"]["quem"] == "Ana"
    j = cli.get("/api/analise/usinas?mes=2026-11").get_json()
    assert j["usinas"][1]["oculta"]["quem"] == "Ana" and j["usinas"][0]["oculta"] is None
    r = cli.post("/api/analise/ocultas", json={"usina": "usina b", "oculta": False}).get_json()   # o nome sem caixa casa
    assert r["ocultas"] == {}
    assert cli.post("/api/analise/ocultas", json={"oculta": True}).status_code == 400


def test_a_data_de_mobilizacao_da_info_geral_vira_iso():
    assert app._data_iso("2025-10-20 00:00:00") == "2025-10-20"
    assert app._data_iso("20/10/2025") == "2025-10-20"
    assert app._data_iso(None) is None and app._data_iso("sem data") is None


# ── entregas 2 e 3 (26/11/2026): o diagnóstico da usina, com as fontes dubladas ──────────────────────────────────────
DIARIO = {"meta": 0.833, "pot": 3.256, "meta_ger": 18.0, "meta_poa": 7.4,
          "pontos": [{"dia": 1, "realizado": 0.70, "geracao": 18.0, "poa": 7.9}, {"dia": 2, "realizado": 0.50, "geracao": 12.0, "poa": 7.4}]}
DISP2 = {"periodo": ["2026-11-01", "2026-11-02"], "usinas": [{"usina": "Usina A"}],
         "diario": {"Usina A": {"2026-11-02": {"disp": 90.0, "h_eq": 1.0, "os": [{"folio": 7, "h": 1.0, "trechos": "07:30-17:30"}]}}},
         "oss": [{"folio": 7, "tipos": ["desligamento de inversor"], "origem": "equipamento", "aberta": True, "ini": "2026-11-02T07:30:00",
                  "escopo": [{"usina": "Usina A", "rotulo": "Inversor 1.2"}], "protecoes": []}]}
VIEWS = {"/api/g/diario": DIARIO, "/api/g/mensal": {"pontos": []}, "/api/g/tickets-trackers": {"trackers": []},
         "/api/g/inversores": {"alvo": 0.833, "inversores": [{"inversor": "Inversor 1.1", "pr": 0.72, "alvo": 0.833, "ger_mwh": 9},
                                                             {"inversor": "Inversor 1.2", "pr": 0.40, "alvo": 0.833, "ger_mwh": 5}]}}


_CURVA_FONTE = app._au_curva_fonte          # a de verdade (a fixture `diag` a troca por "sem curva")


@pytest.fixture
def diag(cli, monkeypatch):
    monkeypatch.setattr(app, "_au_view", lambda fn, rota, **q: VIEWS[rota])
    monkeypatch.setattr(app, "_falhas_disp_mes", lambda mes: DISP2)
    monkeypatch.setattr(app, "_frac_disp_dados", lambda: {"meses": {}})
    monkeypatch.setattr(app, "_au_inv_dias", lambda u, a, m: {"2026-11-01": {"Inversor 1.1": 9000, "Inversor 1.2": 9000, "Inversor 1.3": 9000},
                                                            "2026-11-02": {"Inversor 1.1": 6000, "Inversor 1.2": 0.0, "Inversor 1.3": 6200}})
    monkeypatch.setattr(app, "_au_curva_fonte", lambda u: None)          # só fonte paga: sem curva, nada na rede
    monkeypatch.setattr(app, "_au_gemeo_id", lambda u, completo=False: None)
    monkeypatch.setattr(app, "_au_falhas", lambda mes: {"strings": {"episodios": []}, "trackers": {"rows": []}, "strings_os": []})
    monkeypatch.setattr(app, "_au_zeladoria", lambda: [])
    monkeypatch.setattr(app, "_au_uid", lambda u: None)
    app._AU_DIAG.clear()
    return cli


def test_o_diagnostico_junta_o_gerencial_o_bd_a_regua_do_cos_e_a_perda_de_cada_ocorrencia(diag):
    j = diag.get("/api/analise/usina?usina=usina a&mes=2026-11").get_json()
    assert j["usina"] == "Usina A" and j["ger"]["at"] == 96.6 and j["ger"]["meta"] == 83.3 and j["mob"] == "2025-10-20"
    assert [d["d"] for d in j["dias"]] == [1, 2] and j["dias"][0]["disp"] == 100.0 and j["dias"][1]["disp"] == 90.0
    oc, = j["ocorr"]
    assert oc["os"] == "7" and oc["escopo"] == "Inversor 1.2" and oc["perda"] == 6100 and oc["metodo"] == "inversor"
    # o limite é 85% de 83,3% = 70,8%. Dia 1: PR 70%, sem ocorrência nenhuma = sem explicação. Dia 2: PR 50% + 6,1 MWh ÷
    # (7,4 × 3,256) = 75,3%: o inversor parado explica
    assert j["sem_expl"] == [1] and j["dias"][0]["sem_expl"] and not j["dias"][1]["sem_expl"]
    # o PR expurgado: a ocorrência é de inversor, não de queda da rede: igual ao PR do Gerencial
    assert j["ger"]["pr_exp"] == {"pr": 69.8, "delta": 0.0, "mwh": 0.0, "quedas": 0}
    assert j["ofensores"][0]["t"] == "Inversor parado" and j["curva"] is None
    assert [o["t"] for o in j["observacoes"]] == ["Dias sem explicação"]
    assert [i["n"] for i in j["invs"]] == ["Inversor 1.1", "Inversor 1.2", "Inversor 1.3"] and j["invs"][1]["os"] == ["7"]


def test_o_diagnostico_recusa_o_pedido_torto_e_diz_a_usina_que_nao_esta_no_gerencial(diag):
    assert diag.get("/api/analise/usina?mes=2026-11").status_code == 400
    assert diag.get("/api/analise/usina?usina=Usina A&mes=11-2026").status_code == 400
    r = diag.get("/api/analise/usina?usina=Nenhuma&mes=2026-11")
    assert r.status_code == 404 and "Nenhuma" in r.get_json()["erro"]
    assert diag.get("/api/analise/curvas?usina=Usina A&dia=2026-11-02").get_json()["sem_curva"] is True
    assert diag.get("/api/analise/gemeo?usina=Usina A&dia=2026-11-02").get_json()["sem_gemeo"] is True


def test_a_observacao_do_inversor_grava_para_a_equipe_e_texto_vazio_apaga(diag):
    r = diag.post("/api/analise/observacao", json={"usina": "Usina A", "inversor": "Inversor 1.2", "texto": "Aguardando peça"})
    assert r.get_json()["obs"]["Inversor 1.2"]["txt"] == "Aguardando peça"
    j = diag.get("/api/analise/usina?usina=Usina A&mes=2026-11").get_json()
    assert j["invs"][1]["obs"]["txt"] == "Aguardando peça"
    diag.post("/api/analise/observacao", json={"usina": "usina a", "inversor": "Inversor 1.2", "texto": ""})
    assert json.load(open(app.STATE_PATH, encoding="utf-8"))["analise_obs"]["Usina A"] == {}
    assert diag.post("/api/analise/observacao", json={"usina": "Usina A"}).status_code == 400


def test_a_athon_no_scada_da_grid_le_as_curvas_de_la_e_a_da_sunop_diz_a_cota(diag, monkeypatch):
    # Levi, 26/11/2026: "fui nas da Athon e está dizendo que é uma fonte paga, sendo que é a própria [SCADA] da Grid"
    monkeypatch.setattr(app, "_au_curva_fonte", _CURVA_FONTE)
    monkeypatch.setattr(app, "INFO_GERAL", {"cpp100": {"usina": "CPP100", "cliente": "Athon"}, "jcd100": {"usina": "JCD100", "cliente": "Athon"},
                                            "tucano 2": {"usina": "Tucano 2", "cliente": "SEMP"}})
    monkeypatch.setattr(app, "_athon_sg_cfg", lambda u, inst="gridco": {"id": "cpp_100", "usina": "CPP100"} if u == "CPP100" else None)
    pedidos = []
    monkeypatch.setattr(app, "_pa_dia", lambda fam, fonte, pid, dia, agora=None: pedidos.append((fam, fonte, pid, dia.isoformat()))
                        or {"inversores": [{"nome": "Inversor 1.1", "pontos": [[600, 50.0], [610, 52.0]]}]})
    monkeypatch.setattr(app._sg, "usina_cfg", lambda fonte, pid: {"id": pid, "usina": "CPP100"})
    monkeypatch.setattr(app, "_sg_equips", lambda fonte, cfg: ["1"])
    monkeypatch.setattr(app, "_sg_curva_inversor", lambda fonte, cfg, eq, dia: {
        "nome": "Inversor 1.1", "curva": {"7": {"x": ["10:00", "10:10"], "y": [8.1, 8.3]}}, "strings": [{"nome": "7", "ativa": True}]})
    j = diag.get("/api/analise/curvas?usina=CPP100&dia=2026-11-06").get_json()
    assert pedidos == [("scadagridco", "athonscada", "cpp_100", "2026-11-06")] and j["fonte"] == "athonscada" and not j["sem_curva"]
    assert j["pot"]["Inversor 1.1"] == [[600, 50.0], [610, 52.0]] and j["poa"] == []
    assert j["str"]["Inversor 1.1"]["s"] == {"ST 07": [8.1, 8.3]} and j["str"]["Inversor 1.1"]["info"] == {"ST 07": [None, True]}
    assert j["motivo"] is None
    monkeypatch.setattr(app, "_pa_dia", lambda fam, fonte, pid, dia, agora=None: {"inversores": []})   # antes de a Athon entrar no SCADA
    v = diag.get("/api/analise/curvas?usina=CPP100&dia=2026-11-06").get_json()
    assert v["sem_curva"] and "a Athon entrou no SCADA" in v["motivo"]
    m = diag.get("/api/analise/curvas?usina=JCD100&dia=2026-11-06").get_json()
    assert m["sem_curva"] and "SCADA da Grid" in m["motivo"] and "SunOp" in m["motivo"]
    # a usina que só aparece no Tempo real da API PV: a tela diz onde a curva está, sem chamar a API PV de "paga"
    # (Levi, 17/12/2026: "De onde que você tirou que a API-PV era uma fonte paga")
    monkeypatch.setattr(app, "_pa_usinas", lambda f: [{"id": "31", "nome": "Tucano 2"}] if f == "pv" else [])
    t = diag.get("/api/analise/curvas?usina=Tucano 2&dia=2026-11-06").get_json()
    assert t["curva_so"] == "API PV" and t["motivo"] == "a curva desta usina só existe na API PV" and "paga" not in t["motivo"]


def test_a_poa_zerada_e_falta_de_dado_e_o_dia_vazio_do_fim_sai(diag, monkeypatch):
    d = dict(DIARIO, pontos=DIARIO["pontos"] + [{"dia": 3, "realizado": None, "geracao": 25.0, "poa": 0},
                                                 {"dia": 4, "realizado": 11.7, "geracao": 15.0, "poa": 0.38},
                                                 {"dia": 5, "realizado": None, "geracao": 0, "poa": 0}])
    monkeypatch.setitem(VIEWS, "/api/g/diario", d)
    j = diag.get("/api/analise/usina?usina=Usina A&mes=2026-11").get_json()
    assert [(x["d"], x["poa"], x["pr"]) for x in j["dias"][2:]] == [(3, None, None), (4, 0.38, None)]   # 5 saiu; PR de 1.170% não é dado


# ── velocidade e nome do BD (26/11/2026, Levi: "está demorando muito para calcular os expurgos") ───────────────────────
def test_o_nome_do_gerencial_vira_o_da_aba_do_bd_thopen_so_quando_difere(monkeypatch):
    import dashboard_thopen as dth
    monkeypatch.setattr(dth, "_CARTEIRA_DE", {"Piracicaba 1": "Thopen", "Marajoara 1": "Thopen", "Santarém 2": "Thopen"})
    # o Gerencial escreve 'Piracicaba I' (o PG); a aba do BD_Thopen é 'Piracicaba 1' e por aquele nome vinha 0 dia
    assert app._au_nome_bd("Thopen", "Piracicaba I") == "Piracicaba 1"
    assert app._au_nome_bd("Thopen", "Marajoara I") == "Marajoara 1"
    assert app._au_nome_bd("Thopen", "Santarém 2") == "Santarém 2"
    assert app._au_nome_bd("Athon", "Piracicaba I") == "Piracicaba I"     # fora do BD_Thopen, o nome fica


def _cascata_dublada(monkeypatch, chamadas, pontos=None):
    class _R:
        def get_json(self):
            return {"pot": 6.94, "meta": 0.698, "meta_ger": 32.19, "meta_poa": 6.6,
                    "pontos": pontos or [{"dia": 1, "geracao": 30.0, "poa": 6.0}, {"dia": 2, "geracao": 28.0, "poa": 5.5}]}
    monkeypatch.setattr(app, "api_g_diario", lambda: _R())
    monkeypatch.setattr(app, "_fonte_da_usina", lambda u: "sunop")
    monkeypatch.setattr(app, "_paradas_book_get", lambda f, force=False: {"rows": []})
    monkeypatch.setattr(app, "_trk_frota_total", lambda f, u, sel=(): 0)
    monkeypatch.setattr(app, "_frac_usina_ent", lambda u: None)
    monkeypatch.setattr(app, "_frac_depara_falha", lambda u: None)
    monkeypatch.setattr(app, "_strings_problema_rows", lambda f, force=False: chamadas.append(f) or [])


def test_a_cascata_da_analise_nao_monta_a_lista_de_strings_abertas(monkeypatch):
    # a lista pode baixar a curva de string do dia da SunOp (cota) ou da API PV (paga) dentro da página: a MRO100 levou
    # 95,7 s fria; a Análise não a usa. O Gerencial (/api/cascata) segue com ela
    chamadas = []
    _cascata_dublada(monkeypatch, chamadas)
    c = app._cascata_usina("Athon", "MRO100", 2026, 11, com_abertos=False)
    assert c["ok"] and chamadas == [] and set(c["tempos"]) == {"serie", "trackers", "fracttal", "abertos"}
    assert c["geracao"] == 58.0 and c["possivel"] == pytest.approx(11.5 * 6.94 * 0.698, abs=.1)
    app._cascata_usina("Athon", "MRO100", 2026, 11)
    assert chamadas == ["sunop"]
    pedidos = []
    monkeypatch.setattr(app, "_cascata_usina", lambda cli, u, a, m, com_abertos=True: pedidos.append(com_abertos) or {"ok": True})
    app._au_cascata("Athon", "MRO100", 2026, 11)
    assert pedidos == [False]


def test_a_cascata_nao_conta_os_dias_que_o_bd_ainda_nao_fechou(monkeypatch):
    # 17/12/2026, a Iramaia II: o BD_Performance traz o mês inteiro, com 0 nos dias por vir; a cascata contava 31 dias com
    # 15 fechados (P50 de 558 MWh = 18 × 31 contra a geração de 15 dias). Sai o fim do mês sem geração e sem POA; o dia do
    # meio com a usina parada e a POA medida fica (é perda, não dia por vir)
    pts = [{"dia": 1, "geracao": 30.0, "poa": 6.0}, {"dia": 2, "geracao": 0.0, "poa": 5.5}, {"dia": 3, "geracao": 28.0, "poa": 5.5},
           {"dia": 4, "geracao": 0.0, "poa": 0.0}, {"dia": 5, "geracao": 0.0, "poa": None}]
    _cascata_dublada(monkeypatch, [], pontos=pts)
    c = app._cascata_usina("Athon", "MRO100", 2026, 12, com_abertos=False)
    assert c["ok"] and c["dias"] == 3 and c["p50"] == pytest.approx(32.19 * 3, abs=.1) and c["geracao"] == 58.0
    assert c["poa_prev"] == pytest.approx(6.6 * 3, abs=.1)


def test_a_cascata_da_analise_diz_o_pr_anomalo_para_a_tela_partir_do_p50(monkeypatch):
    # Levi, 17/12/2026: "essa cascata aqui, é interessante que ela seja por PR, tá? Não por P50 [...] quando o PR estiver
    # anômalo, aí vai ser P50". A régua é a do PR anômalo do topo (`analise_usinas.pr_anomalia`, em %)
    base = {"ok": True, "p50": 231.0, "possivel": 133.4, "geracao": 163.4, "poa": 120.0, "poa_prev": 129.0, "pot": 1.556,
            "pr_real": 0.8755, "pr_meta": 0.715, "dias": 14, "nao_explicado": -80.9}
    casc = lambda **k: monkeypatch.setattr(app, "_cascata_usina", lambda cli, u, a, m, com_abertos=True: dict(base, **k))
    casc()
    assert app._au_cascata("Thopen", "Alto Paraná 1", 2026, 12)["pr_anom"] is None
    casc(poa=40.0, pr_real=2.62)                                  # PR de 262% com a POA em 31% da prevista
    assert app._au_cascata("Thopen", "Alto Paraná 1", 2026, 12)["pr_anom"]["causa"] == "poa_baixa"
    casc(poa=400.0, pr_real=0.40)                                 # a POA 3,1× a prevista: o PR sai baixo demais
    assert app._au_cascata("Thopen", "Alto Paraná 1", 2026, 12)["pr_anom"]["causa"] == "poa_alta"
    casc(pr_real=None)                                            # sem a POA do mês: a tela vai pelo P50 pelo possível zero
    assert "pr_anom" not in app._au_cascata("Thopen", "Alto Paraná 1", 2026, 12)


def test_a_energia_diz_o_fracttal_fora_e_nao_guarda_o_mes_sem_leitura(cli, monkeypatch):
    # 18/12/2026, logo depois do reinício: a Iramaia II veio com o equipamento 0 em vez de 17,9 e ficou guardada 10 min.
    # A cascata marca fracttal_ok=False (o degrau sai 0, sem leitura), mas a Análise jogava o aviso fora e guardava o 0
    import dashboard_thopen as dth
    monkeypatch.setattr(dth, "_CARTEIRA_DE", {"Iramaia II": "Apolo"})
    monkeypatch.setattr(app, "_gerencial_payload", lambda **k: {"usinas": [{"usina": "Iramaia II", "cliente": "Apolo"}]})
    pedidos, fora = [], {"fr": True, "trk": False}
    def casc(c, u, a, m, com_abertos=True):
        pedidos.append(m)
        return {"ok": True, "geracao": 318.2, "perda_equip": 0.0 if fora["fr"] else 17.9,
                "fracttal_ok": not fora["fr"], "fracttal_erro": "o Fracttal não respondeu (HTTP 429)" if fora["fr"] else None,
                "trk_ok": not fora["trk"], "trk_erro": "o livro de paradas não respondeu" if fora["trk"] else None}
    monkeypatch.setattr(app, "_cascata_usina", casc)
    app._AU_ENERGIA.clear()
    url = "/api/analise/usina/energia?usina=Iramaia II&mes=2026-12"
    j = cli.get(url).get_json()
    assert j["cascata"]["fracttal_ok"] is False and "429" in j["cascata"]["fracttal_erro"] and j["cascata"]["trk_ok"] is True
    fora["fr"] = False                                            # o Fracttal voltou: a próxima abertura relê, não o 0 guardado
    j = cli.get(url).get_json()
    assert pedidos == [12, 12] and j["cascata"]["perda_equip"] == 17.9 and j["cascata"]["fracttal_ok"] is True
    cli.get(url)
    assert pedidos == [12, 12]                                    # com tudo lido, a conta fica guardada como antes
    fora["trk"] = True                                            # o mesmo para o livro dos trackers
    app._AU_ENERGIA.clear()
    assert cli.get(url).get_json()["cascata"]["trk_ok"] is False and (cli.get(url), pedidos)[1] == [12, 12, 12, 12]


def test_a_energia_pega_o_cliente_do_gerencial_e_o_nome_da_aba_do_bd(cli, monkeypatch):
    import dashboard_thopen as dth
    monkeypatch.setattr(dth, "_CARTEIRA_DE", {"Piracicaba 1": "Thopen"})
    ger = {"usinas": [{"usina": "Piracicaba I", "cliente": "Thopen"}]}
    monkeypatch.setattr(app, "_gerencial_payload", lambda **k: ger)
    pedidos = []
    monkeypatch.setattr(app, "_cascata_usina", lambda c, u, a, m, com_abertos=True: pedidos.append((c, u, m, com_abertos)) or {"ok": True, "geracao": 1})
    app._AU_ENERGIA.clear()
    j = cli.get("/api/analise/usina/energia?usina=Piracicaba I&mes=2026-11").get_json()
    # antes o cliente vinha do Info Geral pelo nome ('Piracicaba I' não casa) e o nome ia cru: "sem série diária"
    assert pedidos == [("Thopen", "Piracicaba 1", 11, False)] and j["usina"] == "Piracicaba I" and j["cascata"]["ok"]


def test_o_diagnostico_diz_o_tempo_de_cada_etapa(diag):
    j = diag.get("/api/analise/usina?usina=usina a&mes=2026-11").get_json()
    assert set(j["tempos"]) == {"gerencial", "bd", "cos", "inversores_dia", "fonte_curva", "perdas", "disp_inversor", "falhas",
                                "ronda", "gemeo"} and j["nome_bd"] is None


def test_o_pr_expurgado_conta_so_a_queda_dos_dias_que_o_pr_conta(diag, monkeypatch):
    # a Colider 1 (26/11/2026): POA em 4 dias e 9 OS de religamento abertas o mês todo; a queda do mês inteiro sobre a
    # geração de 4 dias deu PR expurgado de 105%. Só a queda do dia com POA entra
    d = dict(DIARIO, pontos=DIARIO["pontos"] + [{"dia": 3, "realizado": None, "geracao": 10.0, "poa": 0}])
    monkeypatch.setitem(VIEWS, "/api/g/diario", d)
    base = {"tipo": "religamento", "origem": "rede", "escopo": "Usina inteira", "h": 1.0, "prot": None, "aberta": False,
            "ini": None, "fim": None, "dias_aberta": None}
    oc = [dict(base, os="8", dia="2026-11-01", trechos="10:00-11:00"), dict(base, os="9", dia="2026-11-03", trechos="10:00-12:00")]
    monkeypatch.setattr(app._au, "ocorrencias_usina", lambda disp, nome, hoje: [dict(o) for o in oc])

    def perdas(ocorr, *a):
        for o in ocorr:
            o.update(perda=2000.0 if o["os"] == "8" else 9000.0, metodo="curva", geraria=None, gerou=None)
        return ocorr
    monkeypatch.setattr(app, "_au_perdas", perdas)
    j = diag.get("/api/analise/usina?usina=Usina A&mes=2026-11").get_json()
    px = j["ger"]["pr_exp"]
    # o PR do Gerencial é 69,8% sobre 349,4 MWh; o dia 3 não tem POA e a queda dele (9 MWh) fica fora
    assert px["mwh"] == 2.0 and px["quedas"] == 1 and px["pr"] == round(69.8 * 351.4 / 349.4, 2)


# ── o dia com geração e sem irradiação (15/12/2026, Levi: "Se está conseguindo calcular PR, disponibilidade, com certeza
# vai ter a geração"): a Aparecida 3, com a POA negativa no BD_Thopen desde 17/11, abria sem dia a dia, sem as
# ocorrências no dia, sem PR por inversor e com a cascata dizendo "sem série diária" ─────────────────────────────────────
from datetime import date as _date

_REGS = [{"data": _date(2026, 11, 1), "ger": 18000.0, "ipoa": 7.9}, {"data": _date(2026, 11, 2), "ger": 12000.0, "ipoa": 7.4},
         {"data": _date(2026, 11, 3), "ger": 6306.0, "ipoa": -0.035}, {"data": _date(2026, 11, 4), "ger": 5100.0, "ipoa": None},
         {"data": _date(2026, 11, 5), "ger": 0.0, "ipoa": None}, {"data": _date(2026, 10, 31), "ger": 9000.0, "ipoa": None}]


def test_o_dia_da_thopen_sem_poa_volta_com_a_geracao_e_sem_pr(diag, monkeypatch):
    monkeypatch.setattr(app, "_g_th_carteiras", lambda: ["Cliente X"])
    monkeypatch.setattr(app, "_au_th_registros", lambda u: _REGS)
    monkeypatch.setitem(VIEWS, "/api/g/inversores", {"alvo": None, "inversores": []})      # sem POA o BD não dá PR por inversor
    j = diag.get("/api/analise/usina?usina=Usina A&mes=2026-11").get_json()
    # o 1 e o 2 vêm do leitor de sempre; o 3 (POA negativa) e o 4 (POA vazia) voltam com a geração; o 5 sem geração e o
    # 31/10 (outro mês) não entram
    assert [(d["d"], d["ger"], d["poa"], d["pr"]) for d in j["dias"]] == [(1, 18.0, 7.9, 0.70), (2, 12.0, 7.4, 0.50),
                                                                          (3, 6.31, None, None), (4, 5.1, None, None)]
    assert j["sem_poa"] == [3, 4] and j["frescor"]["bd_ult"] == 4 and j["ger"]["ipoa"] == 153.7
    # sem o PR do BD, a geração de cada inversor no mês sai da matriz do dia a dia (kWh → MWh)
    assert {i["n"]: (i["pr"], i["ger"]) for i in j["invs"]} == {"Inversor 1.1": (None, 15.0), "Inversor 1.2": (None, 9.0),
                                                                 "Inversor 1.3": (None, 15.2)}


def test_fora_da_thopen_o_dia_a_dia_nao_le_o_bd_thopen(diag, monkeypatch):
    monkeypatch.setattr(app, "_g_th_carteiras", lambda: ["Thopen"])
    monkeypatch.setattr(app, "_au_th_registros", lambda u: pytest.fail("leu o BD_Thopen de usina de outro cliente"))
    j = diag.get("/api/analise/usina?usina=Usina A&mes=2026-11").get_json()
    assert [d["d"] for d in j["dias"]] == [1, 2] and j["sem_poa"] == []


def test_a_cascata_sem_poa_diz_que_falta_a_irradiacao_e_nao_a_serie(monkeypatch):
    monkeypatch.setattr(app, "_g_th_carteiras", lambda: ["Thopen"])
    monkeypatch.setattr(app, "_au_th_registros", lambda u: _REGS)
    monkeypatch.setattr(app, "_cascata_usina", lambda c, u, a, m, com_abertos=True: {"ok": False, "motivo": "sem série diária no período"})
    assert "irradiação" in app._au_cascata("Thopen", "Aparecida 3", 2026, 11)["motivo"]
    # o mês sem geração no BD (dezembro aqui) e a usina de outro cliente seguem com o motivo de sempre
    assert app._au_cascata("Thopen", "Aparecida 3", 2026, 12)["motivo"] == "sem série diária no período"
    assert app._au_cascata("Outro", "Usina A", 2026, 11)["motivo"] == "sem série diária no período"


def test_o_pr_que_nao_vale_sai_com_o_traco_o_numero_e_a_causa_e_sem_o_pr_expurgado(diag, monkeypatch):
    # Levi, 15/12/2026: "Pode marcar esse traço e avisar por que o PR está anômalo [...] Mas não é aceitável não aparecer
    # geração, esconder valores". A Usina A com a POA da Aparecida 3 de dezembro
    ruim = dict(GER, usinas=[dict(GER["usinas"][0], pr=-5677.2, ipoa=-0.5, ipoa_prev=107.8, pr_motivo="PR anômalo (POA subestimada)")])
    monkeypatch.setattr(app, "_gerencial_payload", lambda **k: ruim)
    j = diag.get("/api/analise/usina?usina=Usina A&mes=2026-11").get_json()
    g = j["ger"]
    assert g["pr"] is None and g["pr_calc"] == -5677.2 and g["pr_anom"]["causa"] == "poa_negativa" and g["pr_exp"] is None
    assert g["prod"] == 349.4 and g["at"] == 96.6 and g["ipoa_prev"] == 107.8        # a geração e o resto ficam
    v = {u["u"]: u for u in diag.get("/api/analise/usinas?mes=2026-11").get_json()["usinas"]}
    assert v["Usina A"]["pr"] is None and v["Usina A"]["pr_anom"]["rotulo"] == "POA negativa"   # a visão inicial igual


def test_o_dia_sem_poa_e_o_pr_anomalo_tem_o_recado_na_tela():
    html = open(app.os.path.join(app._AQUI, "templates", "analise_usinas.html"), encoding="utf-8").read()
    assert "function notaPoa()" in html and "function notaPrInv()" in html and "function prAnom(g)" in html
    assert html.count("prAnom(g)") >= 4                    # a função, o parecer, o KPI e o PR do bloco dos inversores
