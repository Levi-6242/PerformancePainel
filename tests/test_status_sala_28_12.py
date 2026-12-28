# -*- coding: utf-8 -*-
"""Quatro erros de status da Sala de Controle, achados ao conferir 27/12/2026 com a curva e a irradiância.

1. Aparecida do Taboado 2: os 14 inversores em 0 kW desde 19/12 e a usina VERDE, "Baixa irradiância". O POA dela lê 1/10
   do sol (120 W/m² ao meio-dia, com a GHI a 1.096) e, de manhã e de tarde, abaixo de 100 "provava" pouca luz.
2. Piracicaba I: "11 inversores desligados" no temporal das 15:50, com 12 de 12 online no logger do COS. Todos a ~1,7 kW,
   só um a 2,05: o piso de 2 kW chamava os outros de desligados.
3. A lista foi a 1.492 strings fora por uma volta: abrir a usina depois do pôr do sol recontava a noite como falha.
4. "Lyon" duas vezes: a planta que representa a usina agrupada mudou ao anoitecer e a linha antiga ficou.

As leituras são as do banco e das fontes naquele dia. Cada teste diz o que a tela mostrava.
"""
import json
from datetime import datetime, timedelta

import pytest

import app
from test_sala_estacao_acompanha_a_volta_27_12 import NODE, _pagina

CACHES_STRINGS = ("_cache", "_sunop_cache", "_axis_cache", "_axs_cache", "_se_cache", "_semp_cache", "_2capi_cache",
                  "_alveslima_cache", "_gy_cache", "_sal_cache", "_apo_cache")
CACHES_ETM = ("_etm_cache", "_semp_etm_cache", "_alveslima_etm_cache", "_2capi_etm_cache", "_pg_etm_cache",
              "_sunop_etm_cache", "_axis_etm_cache", "_etm_analise_cache", "_semp_etm_analise_cache",
              "_alveslima_etm_analise_cache", "_2capi_etm_analise_cache", "_pg_analise_cache", "_sunop_analise_cache",
              "_axis_analise_cache", "_gy_etm_cache", "_apo_etm_cache")


class Sala:
    """A Sala com as tabelas das fontes vazias; o teste põe a usina e a estação como a fonte as mandou."""

    def __init__(self, monkeypatch):
        self.mp = monkeypatch
        for nome in CACHES_STRINGS + CACHES_ETM:
            monkeypatch.setattr(app, nome, {"payload": {"rows": []}, "ts": 0.0})
        monkeypatch.setattr(app, "_pg_get_snapshot", lambda force=False: ([], {}))
        monkeypatch.setattr(app, "_usinas_desligadas_marcas", lambda: {})
        monkeypatch.setattr(app, "_religamentos_abertos_usina", lambda: {})
        monkeypatch.setattr(app, "INV_PADRAO_PLANTAS", set())
        monkeypatch.setattr(app, "USINA_GRUPO", {})

    def estado(self, usina, estado):
        self.mp.setitem(app.INFO_GERAL, app._nrm(usina), {"estado": estado, "regiao": "x"})

    def linhas(self, cache, *rows):
        getattr(app, cache)["payload"]["rows"].extend(rows)

    def banco(self, pid, usina, inversores, quando, esperadas, horas=None):
        """A usina do banco da Thopen como ele respondeu, {inversor: (kW, [A de cada string])}: quem monta a linha é o
        `_pg_build_snapshot` de verdade. `horas` = {inversor: hora} de quem leu em outra hora."""
        ts = {n: datetime.fromisoformat((horas or {}).get(n, quando)) for n in inversores}
        recs = [(pid, usina, d, nome, s, a, ts[nome]) for d, (nome, (_kw, amps)) in enumerate(inversores.items(), 1)
                for s, a in enumerate(amps, 1)]
        pot = {pid: [{"device_id": d, "active_power": kw} for d, (kw, _a) in enumerate(inversores.values(), 1)]}

        class _Cur:
            def execute(self, sql):
                pass

            def fetchall(self):
                return recs

        class _Conn:
            def cursor(self):
                return _Cur()

            def close(self):
                pass
        self.mp.setattr(app, "_pg_conn", lambda: _Conn())
        self.mp.setattr(app, "_pg_analogic_snapshot", lambda force=False: pot)
        self.mp.setitem(app.ESPERADO_INV, usina, dict(zip(inversores, esperadas)))
        self.mp.setitem(app.EQUIP_NAMES, usina, {n: n for n in inversores})
        linhas, detalhe = app._pg_build_snapshot()
        self.mp.setattr(app, "_pg_get_snapshot", lambda force=False: (linhas, detalhe))
        return linhas[0]

    def api_pv(self, pid, usina, inversores, quando, esperadas, horas=None):
        """A usina da API PV, {inversor: (kW, [A de cada string])}: a linha é a do `build_summary` de verdade."""
        ids = {n: k for k, n in enumerate(inversores, 1)}
        self.mp.setitem(app.ESPERADO, usina, {"inv_esp": len(ids), "str_esp": sum(esperadas)})
        self.mp.setitem(app.ESPERADO_INV, usina, dict(zip(ids, esperadas)))
        self.mp.setitem(app.EQUIP_NAMES, usina, {n: n for n in ids})
        self.mp.setattr(app, "_pv_dev_names", lambda p, t: {k: n for n, k in ids.items()})
        self.mp.setattr(app, "_pv_plant_devices", lambda p: [{"device_id": k, "device_name": n} for n, k in ids.items()])
        self.mp.setattr(app, "_pv_token_for", lambda p: "")
        self.mp.setattr(app, "_os_atribuidas_map", lambda: {})
        self.mp.setattr(app, "_os_fracttal_inv_abertas", lambda: {})
        self.mp.setattr(app, "_combiner_strings", lambda p, i: None)
        self.recs = [{"idefinversor": ids[n], "tsleitura_new": f"{(horas or {}).get(n, quando)}:00",
                      "conteudojson": json.dumps(dict({"Pac": kw, "Eday": 100.0, "Temp": 30.0},
                                                      **{f"Ipv{s}": a for s, a in enumerate(amps, 1)}))}
                     for n, (kw, amps) in inversores.items()]
        linha = app.build_summary({"id": pid, "nome": usina}, self.recs)
        self.linhas("_cache", linha)
        return linha

    def agora(self):
        return {u["usina"]: u for u in app._portfolio_rollup()}


@pytest.fixture
def sala(monkeypatch):
    return Sala(monkeypatch)


def _estacao(pid, quando, poa, ghi, **kw):
    """A linha da tabela de ETM: a última leitura, com o estado de cada sensor pela régua da plataforma."""
    return dict({"usina": "Estação", "plant_id": pid, "poa": poa, "ghi": ghi, "poari": None,
                 "poa_status": app._sensor_status(poa), "ghi_status": app._sensor_status(ghi), "poari_status": "sem",
                 "sem_dados": False, "ultima_leitura": quando}, **kw)


def _analise(pid, ate, poa, ghi, **kw):
    """A análise do dia da estação, pelo `_diagnostico_etm` de verdade: uma leitura a cada 10 min desde as 6h, com o POA e a
    GHI dados pela hora (0,0 a noite inteira, no sensor morto)."""
    ate = datetime.fromisoformat(ate)
    t = ate.replace(hour=6, minute=0, second=0)
    serie = []
    while t <= ate:
        serie.append((t, poa(t.hour), ghi(t.hour)))
        t += timedelta(minutes=10)
    return dict({"usina": "Estação", "plant_id": pid, "sem_dados": False}, **app._diagnostico_etm(serie), **kw)


# ── 1. a estação só prova pouca luz com sensor que vale ─────────────────────────────────────────────────────────────
ADT2 = "Aparecida do Taboado 2"
PARADOS = {f"Inversor 2.{i}": (0.0, [0.0] * 28) for i in range(1, 15)}     # o banco às 15:30: potência e 28 entradas a zero
ESP_ADT2 = [10] * 12 + [9] * 2                                             # 138 strings no cadastro


@pytest.mark.parametrize("hora,poa,ghi", [("08:00", 87.0, 489.0), ("15:30", 98.0, 772.0), ("16:00", 93.0, 655.0),
                                          ("17:00", 73.0, 437.0)])
def test_a_usina_parada_com_sol_na_ghi_nao_e_baixa_irradiancia(sala, freeze_now, hora, poa, ghi):
    """A tela dizia "Baixa irradiância", verde, com a GHI da própria estação mostrando sol forte."""
    freeze_now(f"2026-12-27 {hora}:00")
    sala.estado(ADT2, "Mato Grosso do Sul")
    sala.banco(31, ADT2, PARADOS, f"2026-12-27 {hora}", ESP_ADT2)
    sala.linhas("_pg_etm_cache", _estacao(31, f"2026-12-27 {hora}", poa, ghi))
    u = sala.agora()[ADT2]
    assert (u["status"], u["causa"]) == ("sem_producao", "Sem produção · 14/14 inversores parados")


def test_com_os_dois_sensores_no_escuro_continua_baixa_irradiancia(sala, freeze_now):
    """O temporal: POA 11 e GHI 14 W/m² (a estação da Piracicaba I às 15:50). Com essa luz nada se julga."""
    freeze_now("2026-12-27 15:50:00")
    sala.estado(ADT2, "Mato Grosso do Sul")
    sala.banco(31, ADT2, {n: (1.5, [0.2] * 28) for n in PARADOS}, "2026-12-27 15:50", ESP_ADT2)
    sala.linhas("_pg_etm_cache", _estacao(31, "2026-12-27 15:50", 11.34, 14.34))
    u = sala.agora()[ADT2]
    assert (u["status"], u["causa"]) == ("ok", "Baixa irradiância")


def _parada(usina, pid, quando, n):
    """A linha da API PV da usina com os `n` inversores em 0 kW."""
    return {"usina": usina, "plant_id": pid, "qtd_inversores": n, "inv_esp": n, "strings_ativas": 0, "str_esp": 18 * n,
            "diferenca": -18 * n, "pot_med": 0.0, "inv_off": n, "inv_desligados": 0, "sem_dados": False,
            "falha_comunicacao": False, "ultima_leitura": quando}


def test_o_valor_de_erro_do_sensor_nao_prova_pouca_luz(sala, freeze_now):
    """O POA das Guatambu manda −131.075 o dia todo, que é "menor que 100": qualquer parada delas sairia verde."""
    freeze_now("2026-12-27 12:00:00")
    sala.estado("Guatambu 1", "Santa Catarina")
    sala.linhas("_cache", _parada("Guatambu 1", 60114, "2026-12-27 11:57:00", 8))
    sala.linhas("_etm_cache", _estacao(60114, "2026-12-27 11:55:00", -131075.0, 100.0))
    assert sala.agora()["Guatambu 1"]["status"] == "sem_producao"


def test_a_estacao_morta_no_zero_nao_prova_pouca_luz(sala, freeze_now):
    """Alto Paraná 1, 14:20: os 10 inversores caíram de 250 kW a 0 e a usina ficou verde. O POA e a GHI dela leem 0,0 o dia
    inteiro: a análise da estação já os dá como zerados."""
    freeze_now("2026-12-27 14:30:00")
    sala.estado("Alto Paraná 1", "Paraná")
    sala.linhas("_cache", _parada("Alto Paraná 1", 18749270, "2026-12-27 14:27:00", 10))
    sala.linhas("_etm_cache", _estacao(18749270, "2026-12-27 14:25:00", 0.0, 0.0))
    sala.linhas("_etm_analise_cache", _analise(18749270, "2026-12-27 14:25:00", lambda h: 0.0, lambda h: 0.0))
    u = sala.agora()["Alto Paraná 1"]
    assert (u["status"], u["causa"]) == ("sem_producao", "Sem produção · 10/10 inversores parados")


def test_de_manha_cedo_o_zero_da_estacao_ainda_e_falta_de_luz(sala, freeze_now):
    """07:10 de um dia de temporal: a estação em 0,0 é o amanhecer, e a análise só chama de zerado depois das 10h. O
    veredito que sobrou da análise de ONTEM não condena a leitura de hoje."""
    freeze_now("2026-12-26 18:30:00")
    ontem = _analise(18749270, "2026-12-26 18:20:00", lambda h: 0.0, lambda h: 0.0)
    assert ontem["sensores"]["poa"]["status"] == "zerado"
    freeze_now("2026-12-27 07:10:00")
    sala.estado("Alto Paraná 1", "Paraná")
    sala.linhas("_cache", _parada("Alto Paraná 1", 18749270, "2026-12-27 07:07:00", 10))
    sala.linhas("_etm_cache", _estacao(18749270, "2026-12-27 07:05:00", 0.0, 0.0))
    sala.linhas("_etm_analise_cache", ontem)
    assert sala.agora()["Alto Paraná 1"]["status"] == "ok"


@pytest.mark.parametrize("poa,ghi,vale", [
    (0.0, 900.0, 900.0),       # Diamantino 1: o POA morto no zero e a GHI com sol
    (60.0, 0.0, 60.0),         # Céu Azul I: a GHI morta não derruba o POA que mede a chuva
    (-666.0, 850.0, 850.0),    # MAB100, estação 1: valor de erro no POA
    (300.0, 1700.0, 300.0),    # acima de 1.600 W/m² é leitura espúria, não é sol
    (None, 45.0, 45.0),        # estação sem POA
    (98.0, 772.0, 772.0),      # os dois valem: manda o que mais vê sol
])
def test_a_luz_da_usina_e_a_do_sensor_valido_que_mais_ve_sol(sala, freeze_now, poa, ghi, vale):
    freeze_now("2026-12-27 14:30:00")
    sala.linhas("_etm_cache", _estacao(7, "2026-12-27 14:25:00", poa, ghi))
    sala.linhas("_etm_analise_cache", _analise(7, "2026-12-27 14:25:00", lambda h: poa, lambda h: ghi))
    assert app._poa_atual_por_pid() == {"7": (vale, "2026-12-27 14:25:00")}


def test_sem_sensor_valido_a_estacao_nao_diz_nada(sala, freeze_now):
    freeze_now("2026-12-27 14:30:00")
    sala.linhas("_etm_cache", _estacao(7, "2026-12-27 14:25:00", -666.0, None))
    assert app._poa_atual_por_pid() == {}


@pytest.mark.parametrize("viva,vale", [((850.0, 900.0), 900.0), ((40.0, 45.0), 45.0)])
def test_a_estacao_morta_nao_fala_pela_outra_da_mesma_usina(sala, freeze_now, viva, vale):
    """A MAB100 tem duas estações. A 1 morta no zero, com a leitura mais nova, não prova pouca luz contra a 2 que vê sol; e o
    "zerado" dela não invalida a 2 no temporal."""
    freeze_now("2026-12-27 14:30:00")
    sala.linhas("_sunop_etm_cache", _estacao("MAB100", "2026-12-27T14:28:34", 0.0, 0.0, etm="ESTM 1"),
                _estacao("MAB100", "2026-12-27T14:28:09", *viva, etm="ESTM 2"))
    sala.linhas("_sunop_analise_cache",
                _analise("MAB100", "2026-12-27 14:28:00", lambda h: 0.0, lambda h: 0.0, etm_est="ESTM_1"),
                _analise("MAB100", "2026-12-27 14:28:00", lambda h: viva[0], lambda h: viva[1], etm_est="ESTM_2"))
    assert app._poa_atual_por_pid() == {"MAB100": (vale, "2026-12-27T14:28:09")}


# ── 2. no temporal, quem gera como os vizinhos não está desligado ───────────────────────────────────────────────────
# Piracicaba I no banco, 27/12 às 15:50, POA 11 W/m²: o 1.5 parado desde 24/12, os outros gerando ~1,7 kW
PIRACICABA = {"Inversor 1.1": 1.84, "Inversor 1.2": 1.79, "Inversor 1.3": 1.48, "Inversor 1.4": 1.90, "Inversor 1.5": 0.0,
              "Inversor 1.6": 2.05, "Inversor 1.7": 1.68, "Inversor 1.8": 1.73, "Inversor 1.9": 1.71,
              "Inversor 1.10": 1.66, "Inversor 1.11": 1.53, "Inversor 1.12": 1.46}
NO_TEMPORAL = {n: (kw, [0.2 if kw else 0.0] * 17) for n, kw in PIRACICABA.items()}
ESP_PIRACICABA = [16] * 8 + [17] * 4                                        # 196 strings no cadastro


@pytest.mark.parametrize("com_estacao", [True, False])
def test_no_temporal_so_o_inversor_parado_e_desligado(sala, freeze_now, com_estacao):
    """A tela dizia "11 inversor(es) desligado(s)". Sem a leitura da estação, a potência dos vizinhos prova o mesmo."""
    freeze_now("2026-12-27 15:50:00")
    sala.estado("Piracicaba I", "São Paulo")
    linha = sala.banco(15, "Piracicaba I", NO_TEMPORAL, "2026-12-27 15:50", ESP_PIRACICABA)
    if com_estacao:
        sala.linhas("_pg_etm_cache", _estacao(15, "2026-12-27 15:50", 11.34, 14.34))
    assert linha["inv_desligados_nomes"] == ["Inversor 1.5"]
    u = sala.agora()["Piracicaba I"]
    assert (u["status"], u["causa"]) == ("critico", "Baixa irradiância · 1 inversor(es) desligado(s)")


@pytest.mark.parametrize("kw,desligados", [
    # Guatambu 4 às 16:25: eram 11 de 13 "desligados"; parados mesmo, o 0,0 e o que dá 0,29 com os outros a ~1,6
    ([0.29, 1.26, 0.96, 1.48, 1.44, 0.0, 2.02, 1.57, 2.02, 1.93, 1.33, 1.91, 1.76], [0, 5]),
    # o ruído de 0,3 kW do inversor desligado segue desligado com um só vizinho gerando
    ([2.05, 0.3, 0.3], [1, 2]),
    # ninguém chegou ao piso: não há com quem comparar, e nenhum sai da conta
    ([1.63, 1.85, 0.79], []),
])
def test_o_piso_segue_quem_esta_gerando(kw, desligados):
    r = app._inv_desligados_por_potencia(kw, com_sol=True)
    assert [i for i, fora in enumerate(r) if fora] == desligados


def test_o_temporal_sem_estacao_que_valha_nao_e_usina_sem_producao(sala, freeze_now):
    """Guatambu 1 às 16:20, POA em erro e GHI travada em 100: com o sensor fora, sobra a potência. Dois inversores gerando
    ~2 kW e o terceiro 0,9 é o céu fechado, não a usina parada."""
    freeze_now("2026-12-27 16:20:00")
    sala.estado("Guatambu 1", "Santa Catarina")
    sala.api_pv(18747508, "Guatambu 1", {"Inversor 1.1": (1.77, [0.2] * 12), "Inversor 1.2": (2.04, [0.2] * 12),
                                         "Inversor 1.3": (0.9, [0.1] * 12)}, "2026-12-27 16:17", [12, 12, 12])
    sala.linhas("_etm_cache", _estacao(18747508, "2026-12-27 16:15:00", -131075.0, 100.0))
    u = sala.agora()["Guatambu 1"]
    assert (u["status"], u["causa"]) == ("ok", "Baixa irradiância")


def _sunop(sala, kw):
    """A linha da Athon pelo `process_plant_sunop`, com a SunOp dublada."""
    U, agora = "TST700", app.datetime.now().isoformat(timespec="seconds")
    meta = {"inv_strings": {f"INV_{i}": [f"{U}.INV_{i}.MEDIDAS.STR.I_PV{s}" for s in range(1, 5)] for i in range(1, len(kw) + 1)},
            "inv_other": {f"INV_{i}": {"P": f"{U}.INV_{i}.MEDIDAS.P"} for i in range(1, len(kw) + 1)}, "plant_paths": {}}
    valores = [{"pathname": c, "value": 0.2, "timestamp": agora} for cs in meta["inv_strings"].values() for c in cs]
    valores += [{"pathname": f"{U}.INV_{i}.MEDIDAS.P", "value": p, "timestamp": agora} for i, p in enumerate(kw, 1)]
    sala.mp.setitem(app._si("gridco")["meta"], U, meta)
    sala.mp.setitem(app.ESPERADO_INV, U, {inv: 4 for inv in meta["inv_strings"]})
    sala.mp.setattr(app, "_sunop_req", lambda *a, **k: type("R", (), {"status_code": 200, "json": lambda self: valores})())
    sala.mp.setattr(app, "ensure_sunop_meta", lambda *a, **k: None)
    return app.process_plant_sunop(U, "gridco")


def _scadagridco(sala, kw):
    """A linha da usina que o SCADA da Grid lê, pelo `_sg_avalia`."""
    agora = app.datetime.now().timestamp()
    leit = [{"equip": str(i), "ts": agora, "ok": True, "pot_kw": p, "eday": 9.0, "temp": 30.0, "serial": None,
             "strings": {s: 0.2 for s in range(1, 5)}} for i, p in enumerate(kw, 1)]
    cfg = {"id": "tst_700", "usina": "Usina 700", "inversores": {str(i): f"Inversor 1.{i}" for i in range(1, len(kw) + 1)}}
    return app._sg_avalia("greenyellow", cfg, leit)[0]


@pytest.mark.parametrize("fonte", [_sunop, _scadagridco])
@pytest.mark.parametrize("kw,prova", [([1.77, 2.04, 0.9], "potencia"),      # Guatambu 1 às 16:20: há quem gere, e a usina gera
                                      ([1.63, 1.85, 0.79], None),           # às 16:10: ninguém no piso, nada prova
                                      ([0.3, 2.04, 0.3], None)])            # um gerando e o resto no ruído do desligado
def test_as_outras_fontes_provam_o_temporal_pela_mesma_regua(sala, freeze_now, fonte, kw, prova):
    freeze_now("2026-12-27 16:20:00")
    sala.mp.setattr(app, "_macro_eh_dia", lambda r: True)
    assert (app._pouca_luz_de(fonte(sala, kw), {}) or {}).get("por") == prova


def test_a_usina_aberta_no_temporal_nao_deve_as_strings(sala, freeze_now):
    """Aberta, a Guatambu 1 das 16:20 mostrava 36 strings faltando; com os inversores gerando é o céu fechado, como na
    linha dela: sem contagem e sem diferença."""
    freeze_now("2026-12-27 16:20:00")
    sala.estado("Guatambu 1", "Santa Catarina")
    sala.api_pv(18747508, "Guatambu 1", {"Inversor 1.1": (1.77, [0.2] * 12), "Inversor 1.2": (2.04, [0.2] * 12),
                                         "Inversor 1.3": (0.9, [0.2] * 12)}, "2026-12-27 16:17", [12, 12, 12])
    resposta = type("R", (), {"status_code": 200, "json": lambda self: self.corpo})
    pedido = type("H", (), {"post": lambda self, url, **k: self.r(sala.recs),
                            "get": lambda self, url, **k: self.r([{"device_id": i, "device_name": f"Inversor 1.{i}"} for i in (1, 2, 3)]),
                            "r": lambda self, corpo: type("R1", (resposta,), {"corpo": corpo})()})
    sala.mp.setattr(app, "_http", lambda: pedido())
    sala.mp.setattr(app, "get_plants", lambda token, force=False: [{"id": 18747508, "nome": "Guatambu 1"}])
    invs = app._pv_plant_inversores(18747508, force=True)
    assert [(i["nome"], i["desligado"], i["strings_ativas"], i["diferenca"]) for i in invs] == [
        ("Inversor 1.1", False, None, None), ("Inversor 1.2", False, None, None), ("Inversor 1.3", False, None, None)]


# ── 3. sem luz ninguém deve string ─────────────────────────────────────────────────────────────────────────
DMT1, DMT2 = "Diamantino 1", "Diamantino 2"
ESP_DMT = [21, 21, 21, 20, 20, 21, 20, 20, 20, 20]                         # as 204 strings da Diamantino 1 no cadastro


def _diamantino(sala, quando, kw, amps, usina=DMT1, pid=18751455):
    sala.estado(usina, "Mato Grosso")
    sala.api_pv(pid, usina, {f"Inversor 1.{i}": (kw, [amps] * e) for i, e in enumerate(ESP_DMT, 1)}, quando, ESP_DMT)


@pytest.mark.parametrize("hora,kw,amps,sem_luz", [("19:01", 0.0, 0.0, True), ("15:50", 2.6, 0.2, True), ("12:00", 60.0, 8.0, None)],
                         ids=["noite", "temporal", "sol"])
def test_a_linha_diz_quando_nao_ha_luz_para_contar_string(sala, freeze_now, hora, kw, amps, sem_luz):
    freeze_now(f"2026-12-27 {hora}:00")
    _diamantino(sala, f"2026-12-27 {hora}", kw, amps)
    u = sala.agora()[DMT1]
    assert (u["status"], u["strings_faltando"], u.get("sem_luz")) == ("ok", 0, sem_luz)


def _ao_vivo(sala, montagem):
    """A lista como a Sala a recebe: a montagem de até 30 min, com a leitura de agora por cima."""
    sala.mp.setattr(app, "_ENTRADA_TR_VIVO", {"ts": 0.0, "epoch": None, "data": None})
    sala.mp.setattr(app, "_trk_geo_annotate", lambda rows: [r.update(cliente="Thopen") for r in rows])
    sala.mp.setattr(app, "_load_state", lambda: {})
    return app._entrada_tr_strings_ao_vivo(montagem, 1.0)


def _montagem(*usinas):
    return {"grupos": [{"cliente": "Thopen", "fonte": "API PV", "fonte_id": "thopen-pv", "usinas": list(usinas)}]}


def test_a_falta_de_luz_chega_a_lista_e_sai_com_o_sol(sala, freeze_now):
    """A usina sozinha e as duas plantas de uma usina agrupada (a Sala mostra cada planta numa linha)."""
    plantas = [{"plant_id": 18751455, "nome": DMT1}, {"plant_id": 18751454, "nome": DMT2}]
    d = _montagem({"usina": "Diamantino", "plant_id": 18751455, "partes": plantas}, {"usina": "Poconé 1", "plant_id": 7})
    sala.mp.setattr(app, "USINA_GRUPO", {DMT1: "Diamantino", DMT2: "Diamantino"})
    visto = []
    for quando, kw, amps in (("2026-12-27 19:01", 0.0, 0.0), ("2026-12-28 09:00", 60.0, 8.0)):
        freeze_now(quando + ":00")
        app._cache["payload"]["rows"].clear()
        for usina, pid in ((DMT1, 18751455), (DMT2, 18751454), ("Poconé 1", 7)):
            _diamantino(sala, quando, kw, amps, usina, pid)
        d = _ao_vivo(sala, d)
        linhas = [x for u in d["grupos"][0]["usinas"] for x in (u.get("partes") or [u])]
        visto.append([x.get("sem_luz") for x in linhas])
    assert visto == [[True] * 3, [None] * 3]


DIAMANTINO = """
const inv = (n, e, at, kw) => ({id: n, nome: "Inversor 1." + n, active_power: kw, strings_ativas: at, str_esp: e, diferenca: at - e,
  strings: [...Array(e).keys()].map(k => ({id: "String " + (k + 1), corrente: k < at ? 8 : 0, status: k < at ? "ativa" : kw ? "sem_corrente" : "inativa"}))});
const esp = [21, 21, 21, 20, 20, 21, 20, 20, 20];
let LINHA = {sem_luz: true, causa: "Sem sol na usina (fora da janela solar) — nada a julgar ao vivo"}, DRILL = esp.map((e, k) => inv(k + 1, e, 0, 0));
ROTAS["/api/entrada/tempo-real"] = () => ({ttl_s: 300, grupos: [{fonte_id: "thopen-pv", usinas: [{usina: "Diamantino 1", plant_id: "18751455", status: "ok", strings_faltando: 0, ...LINHA}]}]});
ROTAS["/api/plant/18751455"] = () => ({inversores: DRILL});
const lista = () => [...$("arvore").innerHTML.matchAll(/title="(\\d+) sem corrente agora/g)].map(x => x[1]);
await passa(9 * 60 + 1); abrirUsina("thopen-pv", "Diamantino 1"); ABA = "str"; desenhar(); await passa(0);
"""


@pytest.mark.skipif(not NODE, reason="node ausente")
def test_abrir_a_usina_depois_do_por_do_sol_nao_poe_a_noite_na_conta():
    """27/12, 19:01: a Diamantino 1 aberta dizia 184 das 204 strings fora, e a lista somava as das usinas abertas (1.492 às
    20:50). Com o sol de volta, a usina aberta reconta a linha dela como sempre."""
    noite, volta, dia = _pagina(DIAMANTINO + """
R.push([lista(), estacao()]); await passa(5); R.push(lista());
LINHA = {}; DRILL = esp.map((e, k) => inv(k + 1, e, k ? e : e - 1, 60)); await passa(13 * 60); R.push([lista(), estacao()]);""")
    assert noite[0] == [] and volta == []
    assert "fora" not in noite[1].split("Cabine 1")[1].replace("nenhuma string fora", "") and "Strings sem contagem agora" in noite[1]
    assert dia[0] == ["1"] * 3 and "1 string fora" in dia[1] and "sem contagem" not in dia[1]


# ── 4. a usina agrupada é uma só, seja qual for a planta que a representa ──────────────────────────────────
def _agrupada(sala, fisica, estado, plantas, quando):
    """Uma usina de várias plantas na API PV, {planta: (id, última leitura, {inversor: (kW, [A])})}, 18 strings cada um."""
    sala.mp.setattr(app, "USINA_GRUPO", {nome: fisica for nome in plantas})
    sala.estado(fisica, estado)
    for nome, (pid, lida, inversores) in plantas.items():
        sala.api_pv(pid, nome, inversores, lida or quando, [18] * len(inversores))


def _invs(n, kw, amps=8.0, falta=0):
    """n inversores iguais, os `falta` primeiros com uma string a zero."""
    return {f"Inversor 1.{i}": (kw, [0.0 if i <= falta else amps] + [amps] * 17) for i in range(1, n + 1)}


def _lista(d):
    return [(u["usina"], u["plant_id"], u["status"], u["strings_faltando"],
             [(p["nome"], p["status"], p["strings_faltando"]) for p in u.get("partes") or []])
            for g in d["grupos"] for u in g["usinas"]]


def test_a_lyon_aparece_uma_vez_quando_outra_planta_passa_a_representar(sala, freeze_now):
    """De dia quem representa a Lyon é a GD V, muda desde 24/12; à noite, com as outras "desligadas", é a GD I. A tela
    mostrava as cinco plantas e mais uma "Lyon" de 31 inversores, "desligada"."""
    freeze_now("2026-12-27 23:40:00")
    noite = {"Sol Maior GD V": (18745224, "2026-12-24 10:50", _invs(5, 60.0)),
             "Sol Maior GD I": (18745219, "2026-12-27 18:50", _invs(7, 0.0, 0.0)),
             "Sol Maior GD II": (18745221, "2026-12-27 18:50", _invs(6, 0.0, 0.0)),
             "Sol Maior GD III": (18745222, "2026-12-27 19:55", _invs(7, 0.0, 0.0)),
             "Sol Maior GD IV": (18745223, "2026-12-27 19:55", _invs(6, 0.0, 0.0))}
    _agrupada(sala, "Lyon", "Tocantins", noite, "2026-12-27 23:40")
    sala.linhas("_etm_analise_cache", *({"usina": n, "plant_id": pid, "ultima_leitura": "2026-12-27 23:30"}
                                        for n, (pid, _l, _i) in noite.items() if n != "Sol Maior GD V"))
    de_dia = {"usina": "Lyon", "plant_id": 18745224, "status": "sem_comm", "causa": "Sem comunicação", "strings_faltando": 0,
              "partes": [{"plant_id": pid, "nome": n, "status": "ok" if n != "Sol Maior GD V" else "sem_comm",
                          "strings_faltando": 0}
                         for n, (pid, _l, _i) in noite.items()]}
    assert _lista(_ao_vivo(sala, _montagem(de_dia))) == [
        ("Lyon", 18745224, "desligada", 0, [("Sol Maior GD V", "sem_comm", 0), ("Sol Maior GD I", "desligada", 0),
                                            ("Sol Maior GD II", "desligada", 0), ("Sol Maior GD III", "desligada", 0),
                                            ("Sol Maior GD IV", "desligada", 0)])]


FL = {"usina": "Fazenda Limão", "plant_id": 18746249, "status": "ok", "causa": "Normal", "strings_faltando": 0}
FL_PARTES = [{"plant_id": 18746249, "nome": "Fazenda Limão 1", "status": "ok", "strings_faltando": 0},
             {"plant_id": 18746250, "nome": "Fazenda Limão 2", "status": "ok", "strings_faltando": 0}]


def test_a_string_que_falha_na_outra_planta_aparece_na_linha_da_usina(sala, freeze_now):
    """27/12, 15:46, com sol: a linha montada às 15:42 ficou "ok" e a Fazenda Limão entrou de novo, com a string que caiu na
    outra planta. A linha que já está na lista é que tem de dizer a falha, e as strings contam uma vez."""
    freeze_now("2026-12-27 15:46:00")
    _agrupada(sala, "Fazenda Limão", "Mato Grosso", {"Fazenda Limão 1": (18746249, None, _invs(9, 60.0)),
                                                     "Fazenda Limão 2": (18746250, None, _invs(10, 60.0, falta=1))},
              "2026-12-27 15:40")
    d = _ao_vivo(sala, _montagem(dict(FL, partes=FL_PARTES)))
    assert _lista(d) == [("Fazenda Limão", 18746249, "atencao", 1, [("Fazenda Limão 1", "ok", 0), ("Fazenda Limão 2", "atencao", 1)])]
    assert d["grupos"][0]["strings_faltando"] == 1


def _de_agora(rep, *plantas, **kw):
    """A linha do rollup de uma usina agrupada: representada por `rep`, com as plantas dela."""
    return dict({"usina": "Fazenda Limão", "plant_id": rep, "fonte": "API PV", "cliente": "Thopen", "status": "atencao",
                 "causa": "1 string(s) abaixo do esperado", "strings_faltando": 1, "ultima_leitura": "2026-12-27 15:40:00",
                 "partes": [{"plant_id": p, "status": "ok", "strings_faltando": 0} for p in plantas]}, **kw)


def _sobre(sala, rollup, *grupos):
    sala.mp.setattr(app, "_ENTRADA_TR_VIVO", {"ts": 0.0, "epoch": None, "data": None})
    sala.mp.setattr(app, "_trk_geo_annotate", lambda rows: rows)
    sala.mp.setattr(app, "_load_state", lambda: {})
    sala.mp.setattr(app, "_portfolio_rollup", lambda: [dict(r) for r in rollup])
    data = {"grupos": [{"cliente": c, "fonte": f, "fonte_id": i, "usinas": us} for c, f, i, us in grupos]}
    sala.mp.setattr(app, "_ENTRADA_TR_CACHE", {"ts": 1.0, "data": data, "building": False})
    return app._entrada_tr_strings_ao_vivo(data, 1.0)


def test_a_usina_agrupada_da_2c_tambem_aparece_uma_vez(sala):
    """Fora da API PV a montagem não traz as plantas da usina (a Ipixuna do Pará tem três)."""
    agora = _de_agora(18771929, 18771915, 18771929, 18771930, usina="Ipixuna do Pará", fonte="2C")
    d = _sobre(sala, [agora], ("Thopen", "2C", "2c", [{"usina": "Ipixuna do Pará", "plant_id": 18771915, "status": "ok",
                                                     "strings_faltando": 0}]))
    assert _lista(d) == [("Ipixuna do Pará", 18771915, "atencao", 1, [])]


def test_a_representante_que_saiu_da_fonte_nao_repete_a_usina(sala):
    d = _sobre(sala, [_de_agora(18746250, partes=[])], ("Thopen", "API PV", "thopen-pv", [dict(FL, partes=FL_PARTES)]))
    assert [x[:4] for x in _lista(d)] == [("Fazenda Limão", 18746249, "atencao", 1)]


def test_a_usina_que_trocou_de_cliente_e_de_representante_fica_num_card_so(sala):
    """As 9 da CGC em 22/12, com a troca de representante junto: um card só, e a montagem refeita já."""
    d = _sobre(sala, [_de_agora(18746250, 18746249, 18746250, cliente="CGC")],
               ("CGC", "API PV", "cgc", []), ("Thopen", "API PV", "thopen-pv", [dict(FL, partes=FL_PARTES)]))
    assert [(g["fonte_id"], g["n_usinas"], g["strings_faltando"]) for g in d["grupos"]] == [("cgc", 0, 0), ("thopen-pv", 1, 1)]
    assert app._ENTRADA_TR_CACHE.get("refazer") is True


def test_a_planta_que_deixou_o_grupo_entra_como_usina(sala):
    """O cadastro separou as duas depois da montagem: a que saiu não pode sumir da lista até a montagem seguinte."""
    d = _sobre(sala, [_de_agora(18746249, partes=[], status="ok", strings_faltando=0),
                      _de_agora(18746250, partes=[], usina="Limoeiro", status="sem_producao")],
               ("Thopen", "API PV", "thopen-pv", [dict(FL, partes=FL_PARTES)]))
    assert [x[:3] for x in _lista(d)] == [("Fazenda Limão", 18746249, "ok"), ("Limoeiro", 18746250, "sem_producao")]


def test_a_comunicacao_le_a_linha_de_agora_da_usina_agrupada(sala, freeze_now):
    """O quadro de Comunicação lê a mesma linha que deu o status da lista: a de agora diz que não há visão por string."""
    freeze_now("2026-12-27 15:46:00")
    _sobre(sala, [_de_agora(18746250, 18746249, 18746250, sem_visao=True, status="ok")],
           ("Thopen", "API PV", "thopen-pv", [dict(FL, partes=FL_PARTES)]))
    linhas = [u for g in app._entrada_comunicacao()["grupos"] for u in g["usinas"]]
    assert [(u["usina"], u["checks"]["strings"]["v"]) for u in linhas] == [("Fazenda Limão", "nao")]
