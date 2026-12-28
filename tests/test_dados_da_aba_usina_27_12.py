# -*- coding: utf-8 -*-
"""Os dados da aba "Usina" da ficha, na Sala de controle (27/12/2026).

Levi: "quantas strings esperadas, quantas estão fora, os trackers, ter a curva da usina [...] em comparação com a
irradiância. Também tem sensor de chuva, sensor de temperatura. [...] Tem a opção de medidor, que eu não vejo a nossa
plataforma tendo, sendo que o nosso SCADA, se eu não me engano, algumas usinas têm. [...] mostra a bateria dos trackers."

Nada aqui pede dado novo às fontes: a IPOA do dia, a curva de 5 em 5 min e o clima saem da curva que a análise da estação
já lê; a bateria, do registro do tracker que já chega inteiro; o medidor, da mesma chamada da estação no SCADA da Grid.

O que este arquivo trava:
  1. a IPOA da análise é a da conta do PR do dia de cada fonte, na mesma curva (a curva real da Platina 1 dá os 7,829);
  2. sem `?pid=`, as rotas de análise respondem o de antes, com três campos leves a mais por usina. O "antes" é um retrato
     tirado do código de 973641e (tests/fixtures/etm_analise_antes_27_12.json). Mudou a análise de propósito? Rode este
     arquivo com ETM_GRAVA_RETRATO=1 para regravar;
  3. falta de leitura é nulo, nunca zero.
"""
import hashlib
import inspect
import json
import math
import os
import re
import time
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pytest

import app
import pv_scada
import sala_controle as S
import scadagridco as sg

DIA = "2026-12-27"
AGORA = f"{DIA} 16:04:00"
FIXTURES = Path(__file__).parent / "fixtures"
RETRATO = FIXTURES / "etm_analise_antes_27_12.json"
NOVOS = ("ipoa_dia", "ipoa_ate", "clima")                       # o que a resposta sem `pid` ganhou, por usina
ROTAS_PV = {"/api/etm/analise": None, "/api/semp/etm/analise": "semp", "/api/alveslima/etm/analise": "alveslima",
            "/api/2capi/etm/analise": "2capi"}
ROTAS = list(ROTAS_PV) + ["/api/owen/etm/analise", "/api/pg/etm/analise", "/api/sunop/etm/analise",
                          "/api/axis/etm/analise", "/api/greenyellow/etm/analise", "/api/apolo/etm/analise",
                          "/api/salenergia/etm/analise"]


def _t(minuto):
    return datetime(2026, 12, 27) + timedelta(minutes=minuto)


def _sol(minuto, pico=1000.0):
    """W/m² de um dia de sol com nuvem passando: zero até as 06:00 e depois das 18:30."""
    if not 360 <= minuto <= 1110:
        return 0.0
    nuvem = 0.35 if (minuto // 7) % 11 == 3 else 1.0
    return round(pico * math.sin(math.pi * (minuto - 360) / 750) * nuvem, 3)


# ── a frota de mentira ───────────────────────────────────────────────────────────────────────────────────────────────
def _rec(minuto, **cj):
    """Um registro do `day_meteo` da API PV."""
    return {"tsleitura_new": _t(minuto).strftime("%Y-%m-%d %H:%M:%S"), "conteudojson": json.dumps(cj)}


def _vai(x, m):
    """A medida que se mexe o dia todo e às 16:00 marca `x`: parada num número só, ela é sensor morto (`_clima_mente`)."""
    return round(x - ((960 - m) % 300) / 100, 2)


def _meteo(passo=5, ini=0, fim=964, pico=1000.0, ghi=0.85, **fixos):
    out = []
    for m in range(ini, fim + 1, passo):
        cj = {"IrPOA": _sol(m, pico), "piraGHI1": _sol(m, pico * ghi), "IrPOA_RI": _sol(m, 90.0),
              "tempMod": round(24.0 + _sol(m, 30.0), 1), "tempAmb": round(22.0 + _sol(m, 10.0), 1),
              "velVento": round(1.5 + (m % 40) / 20, 2), "Umid": 61.5, "Chu": 0.2, "chuTotal": 715.0}
        cj.update(fixos)
        out.append(_rec(m, **cj))
    return out


def _usinas_pv(fonte, base):
    """{id: (nome, registros ou exceção)}: a sã, duas plantas do mesmo "(NNN)" (o card fica com uma), a que não respondeu,
    a zerada, a que mandou lixo e a sem estação."""
    lixo = _meteo(pico=700.0)
    for i, m in enumerate(range(0, 965, 5)):
        if m in (600, 605, 700):
            lixo[i] = _rec(m, IrPOA=-666.0 if m == 600 else 6393.0, piraGHI1="-", tempAmb=6553.5, tempMod=0)
    return {base + 1: (f"Sol Nascente {fonte} (10)", _meteo()),
            base + 2: (f"Ceu Aberto 1 {fonte} (20)", _meteo(fim=900, pico=800.0)),
            base + 3: (f"Ceu Aberto 2 {fonte} (20)", _meteo(pico=950.0)),
            base + 4: (f"Muda {fonte} (30)", []),
            base + 5: (f"Zerada {fonte} (40)", _meteo(IrPOA=0.0, tempAmb="-")),
            base + 6: (f"Fora do ar {fonte} (50)", RuntimeError("a API PV não respondeu")),
            base + 7: (f"Com lixo {fonte} (60)", lixo)}


def _monta_pv(mp, frotas):
    """`frotas` = {fonte: {id: (nome, registros)}}. Devolve a lista dos ids perguntados ao `day_meteo`."""
    por_id, pedidos = {}, []
    for fonte, us in frotas.items():
        for pid, (nome, regs) in us.items():
            por_id[pid] = (fonte, nome, regs)

    def _dia(pid, token, timeout):
        pedidos.append(pid)
        regs = por_id[pid][2]
        if isinstance(regs, Exception):
            raise regs
        return list(regs)
    mp.setattr(app, "get_token", lambda: "t")
    mp.setattr(app, "get_plants", lambda tok: [{"id": p, "nome": n} for p, (_f, n, _r) in por_id.items()])
    mp.setattr(app, "_pv_token_for", lambda pid: "t")
    mp.setattr(app, "_pv_plantas_da_fonte", lambda todas, fonte: [p for p in todas if por_id[p["id"]][0] == fonte])
    mp.setattr(app, "_pv_meteo_do_dia", _dia)
    return pedidos


class _PgFalso:
    """A conexão do banco da Thopen: responde com os campos do json na ordem do SELECT de quem perguntou. Como o Postgres, o
    `->>'x'::float` de um texto ("-") derruba a consulta inteira, e o `->'x'` volta no tipo do json."""

    def __init__(self, regs):
        self.regs, self.sqls = regs, []

    def cursor(self):
        return self

    def execute(self, sql, params=None):
        self.sqls.append(sql)

    def close(self):
        pass

    def fetchall(self):
        campos = re.findall(r"json_data\s*->(>?)\s*'(\w+)'(\)::float)?", self.sqls[-1].split("FROM")[0])
        out = []
        for pid, nome, ts, j in self.regs:
            linha = [pid, nome, ts]
            for texto, campo, numero in campos:
                v = j.get(campo)
                linha.append(None if v is None else float(v) if numero else str(v) if texto else v)
            if "w.device_id" in self.sqls[-1].split("FROM")[0]:                      # a última coluna: o equipamento da leitura
                linha.append(j.get("_equipamento", 1))
            out.append(tuple(linha))
        return out


def _regs_pg():
    """17 e 27 no formato real do banco (24/07 e 28/08/2026): o que a estação não tem vem "-", e a 27 manda o vento e o
    acumulado em zero. A 30 perdeu leituras no meio do dia."""
    out = []
    for m in range(0, 965, 5):
        out.append((17, "Usina Dezessete", _t(m), {
            "irradiance_poa": _sol(m) - 1.5, "irradiance_ghi": _sol(m, 870.0), "module_temperature": 22.3 + _sol(m, 30.0),
            "air_temperature": 17.534650802612305 + _sol(m, 10.0), "wind_speed": 0.4779999852180481 + m % 3,
            "rain_signal": "-", "accumulated_rain": 2230.199951171875 + (4.4 if m >= 800 else 0.0)}))
    for m in range(0, 965, 5):
        out.append((27, "Usina Vinte e Sete", _t(m), {
            "irradiance_poa": _sol(m, 900.0), "irradiance_ghi": None, "module_temperature": None, "air_temperature": _vai(19.9, m),
            "wind_speed": 0, "rain_signal": "-", "accumulated_rain": 0}))
    for m in range(0, 965, 5):
        if not 660 <= m < 735:                                  # 75 min sem leitura: fora da conta do PR
            out.append((30, "Usina Trinta", _t(m), {
                "irradiance_poa": None if m == 800 else _sol(m), "irradiance_ghi": _sol(m, 870.0), "module_temperature": 40.0,
                "air_temperature": _vai(28.0, m), "wind_speed": 2.0, "rain_signal": 1 if m > 900 else 0, "accumulated_rain": 12.0}))
    return out


def _iso(m):
    return _t(m).strftime("%Y-%m-%dT%H:%M:%S")


SUNOP_ESTACOES = [("AAA100", "ESTM", {"poa": "AAA100.ESTM.POA", "ghi": "AAA100.ESTM.GHI", "poari": "AAA100.ESTM.POA_R"}),
                  ("AAA100", "AIML_2", {"poa": "AAA100.AIML_2.POA"}),
                  ("BBB100", "ESTM", {"poa": "BBB100.ESTM.POA", "ghi": "BBB100.ESTM.GHI"})]


def _hist_sunop():
    m5 = range(0, 965, 5)
    return {"AAA100.ESTM.POA": [(_iso(m), _sol(m) - 0.7) for m in m5 if m not in (605, 610, 615)],
            "AAA100.ESTM.GHI": [(_iso(m), _sol(m, 870.0)) for m in m5],
            "AAA100.ESTM.POA_R": [(_iso(m), _sol(m, 80.0)) for m in m5],
            "AAA100.AIML_2.POA": [(_iso(m), _sol(m, 990.0)) for m in m5]}


def _monta_sunop(mp):
    pedidos = []

    def _hist(paths, ini, fim, inst="gridco", period=None):
        pedidos.append(list(paths))
        h = _hist_sunop()
        return {p: h[p] for p in paths if p in h}
    mp.setattr(app, "ensure_sunop_meta", lambda inst="gridco": None)
    mp.setattr(app, "_sunop_etm_estacoes", lambda inst="gridco": list(SUNOP_ESTACOES) if inst == "gridco" else [])
    mp.setattr(app, "_sunop_analog_history", _hist)
    return pedidos


def _ponto(m, equip, fault=192, **pontos):
    h = _t(m)
    return {"equipamento": equip, "tipo": "weather", "communication_fault": fault, "ts": h.replace(tzinfo=sg.TZ).timestamp(),
            "data_hora": h.strftime("%Y-%m-%d %H:%M:%S"), "pontos": pontos}


# o que a estação do supervisório manda para o ponto que não existe (a Cedro e a Castelo do Piauí, 13/10/2026): 0 inteiro
# nas medidas e "0" em texto na chuva e na direção
VAZIOS = {"irradiance_poa": 0, "irradiance_ghi": 0, "irradiance_poa_rear": 0, "air_temperature": 0, "module_temperature": 0,
          "wind_speed": 0, "wind_direction": "0", "rain_signal": "0", "accumulated_rain": "0", "hourly_accumulated_rain": "0"}


def _estacoes_scada():
    """{usina do supervisório: {estação: registros}}. A Cedro tem uma estação por sensor."""
    m5 = range(0, 965, 5)
    return {
        "dermeval_lobao": {"1": [_ponto(m, "1", **dict(VAZIOS, irradiance_poa=_sol(m), irradiance_ghi=_sol(m, 850.0),
                                                       irradiance_poa_rear=_sol(m, 40.0), air_temperature=_vai(36.3, m),
                                                       module_temperature=_vai(48.4, m))) for m in m5]},
        "cedro": {
            "estacao-ghi": [_ponto(m, "estacao-ghi", **dict(VAZIOS, irradiance_ghi=_sol(m, 850.0), air_temperature=28.4)) for m in m5],
            "estacao-poa": [_ponto(m, "estacao-poa", **dict(VAZIOS, irradiance_poa=_sol(m))) for m in m5],
            "estacao-temp": [_ponto(m, "estacao-temp", irradiance_poa="-", irradiance_ghi="-", air_temperature=_vai(30.2, m),
                                    module_temperature=_vai(51.7, m), wind_speed=2.0 + (m % 20) / 10, rain_signal=0,
                                    accumulated_rain=800.0 + (m >= 900) * 6.2) for m in m5]},
        "castelo_do_piaui": {"estacao": [_ponto(m, "estacao", irradiance_poa="-", irradiance_ghi="-", air_temperature=_vai(33.7, m),
                                                module_temperature="-", wind_speed="-", rain_signal="-", accumulated_rain="-")
                                         for m in m5]},
        "marialva": {"1": [_ponto(m, "1", irradiance_poa=_sol(m, 1100.0), irradiance_ghi=_sol(m, 900.0), irradiance_poa_rear="-",
                                  wind_speed=_vai(5.22, m), air_temperature="-", module_temperature="-") for m in m5]}}


def _monta_scada(mp):
    pedidos = []

    def _get(rota, params=None, timeout=None):
        pedidos.append((rota, dict(params or {})))
        ests = _estacoes_scada()
        if rota.startswith("/api/mqtt/"):
            u = rota.rsplit("/", 1)[1]
            if u == "irece_2":
                raise RuntimeError("502 Server Error")
            return {"equipamentos": [{"equipamento": "1", "tipo": "inverter"}]
                    + [{"equipamento": e, "tipo": "weather"} for e in ests.get(u, {})]}
        if rota == "/api/telemetria":
            return {"registros": ests[params["usina"]][params["equipamento"]], "proximo_apos_ts": None}
        raise AssertionError(rota)
    mp.setattr(sg, "get", _get)
    mp.setattr(sg, "hoje", lambda: DIA)
    # só as usinas da frota: uma usina nova na lista da fonte não pode mexer no retrato
    for fonte, ids in (("greenyellow", ("dermeval_lobao", "irece_2")), ("axisscada", ("marialva",)), ("apolo", ()), ("salenergia", ())):
        mp.setitem(sg.FONTES[fonte], "usinas", [u for u in sg.FONTES[fonte]["usinas"] if u["id"] in ids])
    mp.setattr(sg, "EXTRAS", {"greenyellow": [{"id": "castelo_do_piaui", "usina": "Castelo do Piaui"},
                                              {"id": "cedro_1", "usina": "Cedro 1", "scada": "cedro"},
                                              {"id": "cedro_2", "usina": "Cedro 2", "scada": "cedro"}]})
    return pedidos


CACHES = ("_etm_analise_cache", "_semp_etm_analise_cache", "_alveslima_etm_analise_cache", "_2capi_etm_analise_cache",
          "_pg_analise_cache", "_sunop_analise_cache", "_axis_analise_cache", "_axs_etm_cache", "_gy_etm_cache",
          "_sal_etm_cache", "_apo_etm_cache")


def _zera(mp):
    for nome in CACHES:
        mp.setitem(getattr(app, nome), "payload", None)
        mp.setitem(getattr(app, nome), "ts", 0.0)


@pytest.fixture
def cli(monkeypatch, freeze_now):
    freeze_now(AGORA)
    monkeypatch.setattr(app, "_MODO_WEB", False)
    _zera(monkeypatch)
    app.app.config["TESTING"] = True
    with app.app.test_client() as c:
        yield c


@pytest.fixture
def frota(cli, monkeypatch):
    """Todas as fontes de mentira de pé; `pedidos` diz o que cada uma foi perguntada."""
    cli.pedidos = {
        "pv": _monta_pv(monkeypatch, {f: _usinas_pv(f or "pv", 900000 + 100 * i) for i, f in enumerate(ROTAS_PV.values())}),
        "sunop": _monta_sunop(monkeypatch), "scada": _monta_scada(monkeypatch)}
    cli.pg = _PgFalso(_regs_pg())
    monkeypatch.setattr(app, "_pg_conn", lambda: cli.pg)
    return cli


def _canon(j) -> str:
    """O texto que o retrato guarda: chaves em ordem e sem a hora da máquina (`dados_ts`, o relógio da retenção da SunOp)."""
    if j.get("dados_ts"):
        j = dict(j, dados_ts="(hora da montagem)")
    return json.dumps(j, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _sem_os_novos(j) -> dict:
    return dict(j, rows=[{k: v for k, v in r.items() if k not in NOVOS + ("falhou",)} for r in j["rows"]])


def _frota_140():
    """140 usinas da API PV com um dia de 2 em 2 min até as 16:04, e mais 20 plantas irmãs (o mesmo "(NNN)")."""
    us = {}
    for i in range(140):
        us[910000 + i] = (f"Usina {i:03d} ({1000 + i})", _meteo(passo=2, pico=700.0 + 2 * i))
        if i < 20:
            us[920000 + i] = (f"Usina {i:03d} 2 ({1000 + i})", _meteo(passo=2, fim=900, pico=650.0 + i))
    return {None: us}


# ── 1. sem `pid`, a resposta de antes ────────────────────────────────────────────────────────────────────────────────
def test_sem_pid_cada_rota_responde_o_de_antes_e_tres_campos_a_mais(frota):
    novas = {rota: frota.get(rota).get_json() for rota in ROTAS}
    if os.environ.get("ETM_GRAVA_RETRATO"):
        guarda = json.loads(RETRATO.read_text(encoding="utf-8")) if RETRATO.exists() else {}
        guarda["rotas"] = {r: json.loads(_canon(_sem_os_novos(j))) for r, j in novas.items()}
        RETRATO.write_text(json.dumps(guarda, ensure_ascii=False, sort_keys=True, indent=0), encoding="utf-8")
        pytest.skip("retrato gravado")
    antes = json.loads(RETRATO.read_text(encoding="utf-8"))["rotas"]
    assert set(antes) == set(ROTAS)
    assert sum(len(j["rows"]) for j in novas.values()) >= 40, "a frota de mentira não montou"
    for rota, j in novas.items():
        for r in j["rows"]:
            assert set(NOVOS) <= set(r), (rota, r["usina"], "sem os campos novos")
            assert "c5" not in r and "irmas" not in r, (rota, r["usina"], "a curva só sai no pedido de uma usina")
            assert bool(r.get("falhou")) == r["usina"].startswith("Fora do ar"), (rota, r["usina"], "só a que não respondeu vem marcada")
        assert json.loads(_canon(_sem_os_novos(j))) == antes[rota], rota


def test_140_usinas_a_resposta_sem_pid_e_a_de_antes_byte_a_byte_e_a_de_uma_usina_e_leve(cli, monkeypatch):
    pedidos = _monta_pv(monkeypatch, _frota_140())
    r = cli.get("/api/etm/analise")
    texto = _canon(_sem_os_novos(r.get_json()))
    medida = {"bytes": len(texto.encode("utf-8")), "sha256": hashlib.sha256(texto.encode("utf-8")).hexdigest(),
              "usinas": len(r.get_json()["rows"])}
    if os.environ.get("ETM_GRAVA_RETRATO"):
        guarda = json.loads(RETRATO.read_text(encoding="utf-8")) if RETRATO.exists() else {}
        guarda["frota_140"] = medida
        RETRATO.write_text(json.dumps(guarda, ensure_ascii=False, sort_keys=True, indent=0), encoding="utf-8")
        pytest.skip("retrato gravado")
    assert medida == json.loads(RETRATO.read_text(encoding="utf-8"))["frota_140"]
    a_mais = len(_canon(r.get_json()).encode("utf-8")) - medida["bytes"]
    assert 0 < a_mais <= 140 * 200, f"{a_mais} bytes a mais: só a IPOA e o clima podem entrar na resposta de todas"
    assert len(pedidos) == 160
    # uma usina: a linha dela com a curva, sem perguntar nada à fonte
    um = cli.get("/api/etm/analise?pid=910077")
    assert [x["plant_id"] for x in um.get_json()["rows"]] == [910077] and len(um.data) < 8000
    assert len(um.get_json()["rows"][0]["c5"]["poa"]) == 168 and len(pedidos) == 160


# ── 2. a IPOA do dia é a do PR de cada fonte ─────────────────────────────────────────────────────────────────────────
def _linha(cli, rota, pid):
    rows = cli.get(f"{rota}?pid={pid}").get_json()["rows"]
    assert len(rows) == 1, (rota, pid, [r["plant_id"] for r in rows])
    return rows[0]


def test_a_curva_real_da_platina_1_da_a_ipoa_do_pr(freeze_now, monkeypatch):
    """Produção, 27/12/2026 às 16:04: o PR do dia da Santo Antônio da Platina 1 trazia IPOA 7,829 kWh/m². A mesma curva (uma
    leitura por minuto, `/api/etm/chart` da mesma hora) na análise da estação tem de dar o mesmo número."""
    freeze_now(AGORA)
    real = json.loads((FIXTURES / "etm_platina1_27_12.json").read_text(encoding="utf-8"))
    regs = [_rec(m, IrPOA=v) for m, v in real["pontos"]]
    assert app._ipoa_from_meteo(regs) == real["ipoa_do_pr"] == 7.829
    monkeypatch.setattr(app, "_pv_meteo_do_dia", lambda pid, token, timeout: list(regs))
    r = app._analisa_etm_plant("t", {"id": 18749703, "nome": "Santo Antônio da Platina 1 (641)"})
    assert (r["ipoa_dia"], r["ipoa_ate"]) == (7.829, "16:04")


def test_api_pv_a_ipoa_da_analise_e_a_do_pr_na_mesma_curva(freeze_now, monkeypatch):
    """A régua do `_ipoa_from_meteo`: o negativo da noite vira zero, a leitura vazia é pulada (o trecho segue, até 30 min) e o
    buraco maior que 30 min fica fora. Fora de ordem e com carimbo repetido, como a API manda."""
    freeze_now(AGORA)
    regs = [_rec(m, IrPOA=(-4.2 if m < 360 else "-" if m % 35 == 0 else _sol(m) + 0.037))
            for m in range(0, 965, 3) if not 600 < m < 640]
    regs += [_rec(300, IrPOA=11.0), _rec(720, IrPOA=13.5)]
    regs = regs[200:] + regs[:200]
    monkeypatch.setattr(app, "_pv_meteo_do_dia", lambda pid, token, timeout: list(regs))
    r = app._analisa_etm_plant("t", {"id": 900001, "nome": "Sol Nascente (10)"})
    assert r["ipoa_dia"] == app._ipoa_from_meteo(regs) and 5 < r["ipoa_dia"] < 7
    # o buraco de 40 min não é pintado de sol
    cheia = [_rec(m, IrPOA=_sol(m)) for m in range(0, 965, 3)]
    assert app._ipoa_from_meteo(cheia) - r["ipoa_dia"] > 0.4


def test_leitura_de_erro_nao_entra_na_ipoa_nem_na_media(freeze_now, monkeypatch):
    """A sentinela negativa (−666) e o espúrio (6393 W/m², a `piraPOA1` de julho) são sensor falando de defeito, não sol."""
    freeze_now(AGORA)
    boa = [_rec(m, IrPOA=500.0, piraGHI1=400.0) for m in range(600, 661)]
    com_erro = [_rec(m, IrPOA=(-666.0 if m == 610 else 6393.0 if m == 631 else 500.0), piraGHI1=(9999.0 if m == 620 else 400.0))
                for m in range(600, 661)]
    linhas = []
    for regs in (boa, com_erro):
        monkeypatch.setattr(app, "_pv_meteo_do_dia", lambda pid, token, timeout, regs=regs: list(regs))
        linhas.append(app._analisa_etm_plant("t", {"id": 900001, "nome": "Sol Nascente (10)"}))
    assert linhas[0]["ipoa_dia"] == linhas[1]["ipoa_dia"] == 0.5             # 1 h a 500 W/m²
    assert linhas[0]["c5"] == linhas[1]["c5"]
    assert {v for v in linhas[1]["c5"]["poa"] if v is not None} == {500} and {v for v in linhas[1]["c5"]["ghi"] if v is not None} == {400}


def test_sem_sol_medido_a_ipoa_e_nula_e_nao_zero(freeze_now):
    freeze_now(AGORA)
    d = app._diagnostico_etm([(_t(m), 0.0, 0.0) for m in range(0, 300, 5)])
    assert d["ipoa_dia"] is None and d["ipoa_ate"] == "04:55" and d["c5"] is None
    d = app._diagnostico_etm([(_t(m), None, 300.0) for m in range(600, 660, 5)])       # a estação sem piranômetro inclinado
    assert d["ipoa_dia"] is None and d["ipoa_ate"] is None and d["c5"]["ghi"][60] == 300 and set(d["c5"]["poa"]) == {None}
    d = app._diagnostico_etm([])
    assert (d["ipoa_dia"], d["ipoa_ate"], d["c5"]) == (None, None, None)


def test_a_virada_do_dia_nao_soma_os_dois_dias(freeze_now):
    """Logo depois da meia-noite o `day_meteo` ainda devolve o dia de ontem (docs/api-pv-operation.md): a IPOA e a curva são do
    dia da última leitura, não a soma."""
    freeze_now(f"{DIA} 12:00:00")
    ontem = [(_t(m) - timedelta(days=1), _sol(m), None) for m in range(0, 1440, 5)]
    hoje = [(_t(m), _sol(m), None) for m in range(0, 721, 5)]
    junto, so_hoje = app._diagnostico_etm(ontem + hoje), app._diagnostico_etm(list(hoje))
    assert junto["ipoa_dia"] == so_hoje["ipoa_dia"] and junto["c5"] == so_hoje["c5"] and so_hoje["ipoa_dia"] > 2


def _ipoa_do_sql(pontos):
    """O `irr` do `_pg_pr_build`, linha a linha: o LAG é da linha anterior, o trecho vale até 60 min, a leitura nula tira os
    dois trechos dela da soma e o negativo entra como veio."""
    s = Decimal(0)
    for (t0, v0), (t1, v1) in zip(pontos, pontos[1:]):
        seg = Decimal(str((t1 - t0).total_seconds()))
        if seg <= app.PG_IRR_GAP_CAP_MIN * 60 and v0 is not None and v1 is not None:
            s += (Decimal(repr(v1)) + Decimal(repr(v0))) / 2 * seg / 3600
    return float((s / 1000).quantize(Decimal("0.001"), ROUND_HALF_UP))


def test_banco_da_thopen_a_ipoa_e_a_do_sql_do_pr(frota):
    src = inspect.getsource(app._pg_pr_build)                   # a conta copiada acima continua sendo a do PR
    for trecho in ("EXTRACT(EPOCH FROM (ts - pts_prev)) <= %(gapcap)s", "(poa + poa_prev)/2.0", "/ 1000.0, 3)",
                   "WINDOW w AS (PARTITION BY power_plant_id ORDER BY timestamp)"):
        assert trecho in src, trecho
    assert app.IPOA_REGUA["pg"][0] == app.PG_IRR_GAP_CAP_MIN
    for pid in (17, 27, 30):
        pontos = [(ts, j["irradiance_poa"]) for p, _n, ts, j in _regs_pg() if p == pid]
        assert _linha(frota, "/api/pg/etm/analise", pid)["ipoa_dia"] == _ipoa_do_sql(pontos), pid
    # o buraco de 75 min da 30 ficou fora: a mesma curva sem o buraco soma mais
    assert _linha(frota, "/api/pg/etm/analise", 30)["ipoa_dia"] < _linha(frota, "/api/pg/etm/analise", 17)["ipoa_dia"] - 1


def test_sunop_a_ipoa_e_a_do_pr_e_nenhuma_tag_a_mais_e_pedida(frota, monkeypatch):
    linhas = frota.get("/api/sunop/etm/analise?pid=AAA100").get_json()["rows"]
    assert [r["etm_est"] for r in linhas] == ["ESTM", "AIML_2"] or [r["etm_est"] for r in linhas] == ["AIML_2", "ESTM"]
    # a SunOp é paga: os pathnames do pedido são os de antes (POA, GHI e POA-RI), num pedido só
    assert frota.pedidos["sunop"] == [["AAA100.ESTM.POA", "AAA100.ESTM.GHI", "AAA100.ESTM.POA_R", "AAA100.AIML_2.POA",
                                       "BBB100.ESTM.POA", "BBB100.ESTM.GHI"]]
    monkeypatch.setitem(app._si("gridco")["meta"], "AAA100", {"plant_paths": {"POA": "AAA100.ESTM.POA"}, "inv_other": {},
                                                              "etm_stations": {}})
    ipoa, _n, _invs = app._sunop_pr_one("AAA100", DIA)
    r = next(x for x in linhas if x["etm_est"] == "ESTM")
    assert r["ipoa_dia"] == ipoa and ipoa > 4 and r["ipoa_ate"] == "16:00"
    assert r["clima"] == dict(app.CLIMA_VAZIO), "a SunOp não manda clima hoje: nulo, sem tag nova"


# ── 3. a curva de 5 em 5 min ─────────────────────────────────────────────────────────────────────────────────────────
def test_c5_media_inteira_por_bloco_das_5_as_19(freeze_now):
    freeze_now(f"{DIA} 19:30:00")
    s = [(_t(299), 900.0, 900.0), (_t(300), 10.0, None), (_t(302), 13.0, None), (_t(304), None, 8.4), (_t(305), 7.6, 8.0),
         (_t(720), 1000.4, 990.0), (_t(721), 1001.0, 6393.0), (_t(1139), 3.0, 2.0), (_t(1140), 700.0, 700.0)]
    c5 = app._diagnostico_etm(s)["c5"]
    assert c5["ini"] == 300 and len(c5["poa"]) == len(c5["ghi"]) == 168                 # 05:00 a 19:00
    assert (c5["poa"][0], c5["ghi"][0]) == (12, 8) and (c5["poa"][1], c5["ghi"][1]) == (8, 8)
    assert (c5["poa"][84], c5["ghi"][84]) == (1001, 990)                                 # 12:00
    assert (c5["poa"][167], c5["ghi"][167]) == (3, 2)                                    # 18:55, sem o das 19:00
    assert [i for i, v in enumerate(c5["poa"]) if v is not None] == [0, 1, 84, 167]      # o resto é sem leitura, não zero
    assert all(v is None or type(v) is int for v in c5["poa"] + c5["ghi"])


# ── 4. o pedido de uma usina ─────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("rota, pid", [
    ("/api/etm/analise", 900001), ("/api/semp/etm/analise", 900101), ("/api/alveslima/etm/analise", 900201),
    ("/api/2capi/etm/analise", 900301), ("/api/pg/etm/analise", 17), ("/api/greenyellow/etm/analise", "dermeval_lobao"),
    ("/api/axis/etm/analise", "marialva")])
def test_com_pid_cada_rota_devolve_so_a_usina_com_a_curva(frota, rota, pid):
    todas = frota.get(rota).get_json()
    lidos = {k: len(v) for k, v in frota.pedidos.items()}, len(frota.pg.sqls)
    j = frota.get(f"{rota}?pid={pid}").get_json()
    assert [str(r["plant_id"]) for r in j["rows"]] == [str(pid)]
    r = j["rows"][0]
    assert len(r["c5"]["poa"]) == 168 and max(v or 0 for v in r["c5"]["poa"]) > 800 and r["ipoa_dia"] > 4
    assert {k: v for k, v in r.items() if k != "c5"} == next(x for x in todas["rows"] if str(x["plant_id"]) == str(pid))
    assert {k: v for k, v in j.items() if k != "rows"} == {k: v for k, v in todas.items() if k != "rows"}   # hora, resumo…
    assert ({k: len(v) for k, v in frota.pedidos.items()}, len(frota.pg.sqls)) == lidos, "leu a fonte outra vez"
    assert frota.get(f"{rota}?pid=nao_existe").get_json()["rows"] == []


def test_a_2c_pela_owen_aceita_o_pid(frota):
    frota.get("/api/2capi/etm/analise")
    j = frota.get("/api/owen/etm/analise?pid=900301").get_json()
    assert [(r["plant_id"], r["sub_fonte"]) for r in j["rows"]] == [(900301, "api")] and j["rows"][0]["c5"]
    assert j["summary"]["total"] == 6                                                    # o resumo segue o da fonte


def test_a_planta_que_o_card_da_ufv_escondeu_sai_pelo_id_dela(frota):
    """A Platina 1 e a 2 são "(641)": a análise mostra UM card por UFV e o outro id sumia da resposta. Na ficha, a planta sai
    com a estação DELA; se a dela não mandou leitura, com a do card, que traz o `plant_id` da irmã."""
    todas = frota.get("/api/etm/analise").get_json()["rows"]
    card = next(r for r in todas if r.get("skids") == 2)
    assert card["plant_id"] == 900002 and 900003 not in [r["plant_id"] for r in todas]
    assert card["ipoa_ate"] == "15:00"                          # o card ficou com a que parou às 15:00; a outra segue mandando
    dela = _linha(frota, "/api/etm/analise", 900003)
    assert dela["plant_id"] == 900003 and dela["ipoa_ate"] == "16:00" and dela["c5"] and dela["ipoa_dia"] > card["ipoa_dia"]
    assert _linha(frota, "/api/etm/analise", 900002)["skids"] == 2
    app._etm_analise_cache["payload"]["rows"] = app._agrupar_skids_etm([
        {"usina": "Barretos 1 (83)", "plant_id": 297410, "sem_dados": False, "ultima_leitura": AGORA[:16], "spark": {"poa": [1.0]}},
        {"usina": "Barretos 2 (83)", "plant_id": 297415, "sem_dados": True, "ultima_leitura": None, "spark": {"poa": []}}])
    r = _linha(frota, "/api/etm/analise", 297415)
    assert r["plant_id"] == 297410 and r["usina"] == "Barretos (83)" and "irmas" not in r


def test_o_pacote_de_antes_do_deploy_sai_com_os_campos_nulos(cli):
    """O web sobe com o `cache_snapshot.json` que o worker antigo gravou: as linhas não têm os campos novos."""
    app._etm_analise_cache.update(payload={"rows": [{"usina": "Sol (1)", "plant_id": 5, "sem_dados": False}],
                                           "cache_ts": "15:59:00"}, ts=time.time())
    r = cli.get("/api/etm/analise").get_json()["rows"][0]
    assert r["ipoa_dia"] is None and r["ipoa_ate"] is None and set(r["clima"].values()) == {None} and "c5" not in r
    r = _linha(cli, "/api/etm/analise", 5)
    assert r["c5"] is None and r["ipoa_dia"] is None


def test_o_web_recebe_do_worker_a_analise_de_toda_fonte_que_o_worker_monta(cli, monkeypatch, tmp_path):
    """No servidor o web não refaz cache vencido, só serve o que o worker publica. A análise da Alves Lima (a Morada Nova) o
    worker montava e não publicava: o web a montava no 1º pedido e a curva da ficha ficava parada nessa hora até o próximo
    deploy."""
    reg = app._persist_registry()
    for chave, cache in (("etm_analise", "_etm_analise_cache"), ("semp_analise", "_semp_etm_analise_cache"),
                         ("alveslima_analise", "_alveslima_etm_analise_cache"), ("2capi_analise", "_2capi_etm_analise_cache"),
                         ("pg_analise", "_pg_analise_cache"), ("sunop_analise", "_sunop_analise_cache"),
                         ("gy_etm", "_gy_etm_cache"), ("apo_etm", "_apo_etm_cache"), ("axs_etm", "_axs_etm_cache")):
        assert reg.get(chave) is getattr(app, cache), chave
    # e o worker monta cada uma: a estação da Axis pelo supervisório (Marialva, PE II) só nascia no 1º pedido do web, que depois
    # não a refaz (desde 16/11/2026). A curva da irradiância da ficha parava na hora em que alguém abriu a aba
    volta = inspect.getsource(app._prewarm_loop)
    for cache in ("_gy_etm_cache", "_apo_etm_cache", "_axs_etm_cache", "_alveslima_etm_analise_cache", "_pg_analise_cache"):
        assert re.search(r'\("[^"]+",\s+' + cache + r",", volta), cache
    # o web com a análise das 9 h na memória e o pacote das 16 h no disco: a ficha recebe a das 16 h, sem ir à fonte
    linha = {"usina": "Morada Nova (90)", "plant_id": 77, "sem_dados": False, "ipoa_dia": 1.2, "ipoa_ate": "09:00"}
    app._alveslima_etm_analise_cache.update(payload={"rows": [linha]}, ts=time.time() - 25000)
    monkeypatch.setattr(app, "_MODO_WEB", True)
    monkeypatch.setattr(app, "_pv_meteo_do_dia", lambda *a: pytest.fail("o web não vai à API PV"))
    pacote = tmp_path / "cache_snapshot.json"
    pacote.write_text(json.dumps({"caches": {"alveslima_analise": {
        "ts": time.time(), "payload": {"rows": [dict(linha, ipoa_dia=6.1, ipoa_ate="16:00")]}}}}), encoding="utf-8")
    monkeypatch.setattr(app, "_PERSIST_PATH", str(pacote))
    assert _linha(cli, "/api/alveslima/etm/analise", 77)["ipoa_ate"] == "09:00"
    app._cache_load()
    assert _linha(cli, "/api/alveslima/etm/analise", 77)["ipoa_ate"] == "16:00"


def test_o_pedido_do_nexus_segue_so_lendo_o_que_esta_pronto(frota, monkeypatch):
    assert app._ln.permitido("GET", "/api/etm/analise", ["pid"]) and app._ln.permitido("GET", "/api/pg/etm/analise", ["pid"])
    assert not app._ln.permitido("GET", "/api/etm/analise", ["pid", "force"])
    monkeypatch.setattr(app._ln, "pedido_do_nexus", lambda: True)
    frio = {"stale": True, "aquecendo": True}
    for rota in ("/api/etm/analise", "/api/pg/etm/analise", "/api/greenyellow/etm/analise"):
        assert frota.get(rota).get_json() == frio and frota.get(rota + "?pid=17").get_json() == frio     # como antes
    assert frota.pedidos["pv"] == [] and frota.pedidos["scada"] == [] and frota.pg.sqls == []


# ── 5. o clima ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_clima_da_api_pv_sai_da_mesma_resposta(frota):
    r = _linha(frota, "/api/etm/analise", 900001)
    # a chuva em mm da API PV não é confiável (`Chu` constante, `chuTotal` com saltos): só diz que a estação tem o sensor
    assert r["clima"] == {"ar": round(22.0 + _sol(960, 10.0), 1), "modulo": round(24.0 + _sol(960, 30.0), 1), "vento": 1.5,
                          "umid": 61.5, "chuva_mm": None, "chove": None, "pluviometro": True, "ts": f"{DIA} 16:00"}
    assert frota.pedidos["pv"].count(900001) == 1
    assert _linha(frota, "/api/semp/etm/analise", 900101)["clima"]["ar"] == r["clima"]["ar"]
    assert _linha(frota, "/api/etm/analise", 900005)["clima"]["ar"] is None                # "-" é sem leitura
    assert _linha(frota, "/api/etm/analise", 900004)["clima"] == dict(app.CLIMA_VAZIO)     # a estação muda


def test_clima_fora_do_plausivel_e_nulo_e_o_ultimo_bom_tem_prazo():
    def _c(*amostras):
        return app._etm_clima([(_t(m), x) for m, x in amostras])
    c = _c((960, {"ar": 6553.5, "modulo": 0.0, "vento": 61.0, "umid": 101.0}))
    assert c == dict(app.CLIMA_VAZIO, pluviometro=False)                                  # nada plausível: nem a hora
    c = _c((950, {"ar": 31.0, "modulo": 48.26, "vento": 0.0, "umid": 40.0}), (960, {"ar": 0.0, "modulo": -11.0, "umid": 39.0}))
    assert (c["ar"], c["modulo"], c["umid"], c["ts"]) == (31.0, 48.3, 39.0, f"{DIA} 16:00")
    assert c["vento"] is None                                                              # zero o dia todo: sem anemômetro
    c = _c((600, {"ar": 25.0, "vento": 3.0}), (960, {"modulo": 45.0, "vento": 0.0}))
    assert c["ar"] is None and c["modulo"] == 45.0 and c["vento"] == 0.0                  # o ar das 10:00 não é o de agora
    assert _c((960, {"ar": -9.5}))["ar"] == -9.5 and _c((960, {"ar": -10.5}))["ar"] is None
    assert app._etm_clima([]) == app._etm_clima() == app.CLIMA_VAZIO                       # sem leitura não se sabe nem do sensor


def test_o_sensor_que_mente_no_dia_nao_vira_o_clima_de_agora():
    """O banco da Thopen em 27/12/2026, às 18:05: a Ibaté 2 "marcava" 7,6 °C de ar, num dia em que o sensor foi de -1,8 a 158 °C;
    a Piracicaba I, vento de -27 a 59 m/s; a Aparecida 3, 23,6 °C do primeiro ao último minuto. O último número cabia na
    faixa, e a tela o mostrava. O código de erro do gateway solto no dia (6553,5) não condena o sensor bom."""
    dia = range(0, 1085, 5)
    c = lambda k, f: app._etm_clima([(_t(m), {k: f(m)}) for m in dia])[k]      # noqa: E731
    assert c("ar", lambda m: 158.0 if m % 100 == 0 else 24.0 + m / 200) is None
    assert c("vento", lambda m: -27.1 if m in (300, 400, 500) else 2.0 + m % 7) is None
    assert c("ar", lambda m: 23.6) is None and c("vento", lambda m: 8.274) is None          # parado num valor
    assert c("modulo", lambda m: 6553.5 if m in (300, 400, 500, 600) else 20.0 + m / 100) == 30.8
    assert c("modulo", lambda m: 6553.5 if m % 40 == 0 else 20.0 + m / 100) is None          # um em cada oito: não dá para confiar
    assert c("umid", lambda m: 100.0) == 100.0                                              # o dia inteiro de chuva existe
    assert app._etm_clima([(_t(m), {"ar": 23.6}) for m in range(0, 300, 5)])["ar"] == 23.6   # 5 h iguais de madrugada também


def test_o_contador_de_chuva_que_sobe_e_desce_e_ruido():
    """Um contador só volta quando zera. A Ibaté 1 alternava 0 e 1,13 mm a cada leitura e a soma dava 60 mm num dia sem chuva; a
    Caxambu, 19,4 mm. O ruído de centésimos (Santo Inácio XII, num dia de chuva de verdade) saía como "sem chuva hoje"."""
    mm = lambda vs: app._chuva_do_dia([(_t(5 * k), v) for k, v in enumerate(vs)])          # noqa: E731
    assert mm([1.13, 0.0] * 50) is None and mm([0.05, 0.19, 0.17, 0.21, 0.15, 0.16, 0.14, 0.66, 0.6]) is None
    assert mm([0.26, 0.28, 0.26, 0.27, 0.29, 0.26, 0.28, 0.26]) is None
    assert mm([2230.2, 2230.2, 2232.0, 2234.6]) == 4.4 and mm([2335.8] * 9) == 0.0
    assert mm([12.4, 12.4, 0.0, 0.0, 1.2, 3.0]) == 3.0                                       # zerou na virada
    assert mm([20.0, 20.0, 0.0, 0.2, 3.0, 8.0, 15.0, 22.0]) == 22.0                          # e passou do total de ontem, chovendo
    assert mm([12.4, 0.0, 1.2, 0.0, 0.4]) is None                                            # zerou duas vezes: não é contador


def test_a_leitura_solta_do_contador_nao_vira_a_chuva_do_dia():
    """A Ipixuna 1 marcou 29,6 mm o dia inteiro (27/12/2026, sem chuva): uma leitura em 0 no meio dava "chuva hoje 29,6 mm"."""
    mm = lambda vs: app._chuva_do_dia([(_t(5 * k), v) for k, v in enumerate(vs)])          # noqa: E731
    assert mm([29.6] * 90 + [0.0] + [29.6] * 90) == 0.0 and mm([12.0, 12.0, 0.0, 12.0]) == 0.0
    assert mm([29.6] * 90 + [0.0]) == 0.0                                                    # a de agora
    assert mm([29.6] * 90 + [0.0, 0.0] + [29.6] * 90) is None                                # voltou de uma vez ao nível de antes: buraco
    assert mm([0.0, 5.0, 0.0, 5.0]) is None
    assert mm([0.0, 0.3, 0.7, 0.1, 17.6, 0.2, 0.5, 0.0, 0.4] * 6) is None                    # a Caxambu


def test_a_estacao_parada_nao_diz_que_nao_choveu():
    """A Aparecida 3 repetia ar 23,606 e contador 612,0 nas 208 leituras do dia: a ficha dizia "sem chuva hoje"."""
    parada = [(_t(m), {"ar": 23.606, "modulo": 630.0, "vento": 0.0, "acum": 612.0, "chove": 0.0, "pluv": 612.0}) for m in range(0, 1085, 5)]
    assert app._etm_clima(parada) == dict(app.CLIMA_VAZIO, pluviometro=False)
    viva = [(h, dict(p, ar=20.0 + k / 50)) for k, (h, p) in enumerate(parada)]                # o contador parado com a estação viva é dia seco
    assert app._etm_clima(viva)["chuva_mm"] == 0.0
    seco = [(_t(m), {"ar": 20.0 + m / 100, "acum": 0.0, "pluv": 0.0}) for m in range(0, 1085, 5)]
    c = app._etm_clima(seco)
    assert c["chuva_mm"] is None and c["pluviometro"] is False                               # só zeros não provam que há pluviômetro


def test_o_banco_separa_as_estacoes_da_mesma_planta(monkeypatch):
    """Duas estações na mesma planta, uma boa e outra com o módulo em 10 °C ao meio-dia e leituras impossíveis: numa lista só,
    uma condenava a outra, ou o número da ruim saía na tela. A Santo Inácio XII manda as duas séries com o MESMO equipamento
    (banco lido em 27/12/2026): sem como separar, o que se contradiz fica sem número."""
    boa = [(6, "Duas", _t(m) + timedelta(minutes=2), {"_equipamento": 2, "irradiance_poa": 500.0, "module_temperature": 30.0 + m / 100, "air_temperature": 25.0, "wind_speed": 1.0 + m % 7})
           for m in range(360, 965, 5)]
    ruim = [(6, "Duas", _t(m), {"_equipamento": 1, "irradiance_poa": 500.0, "module_temperature": -20.0 if m % 50 == 0 else 10.0 + m % 3, "air_temperature": 22.3 + m / 1000, "wind_speed": 60.0 if m % 50 == 0 else 0.01})
            for m in range(360, 965, 5)]
    monkeypatch.setattr(app, "_pg_conn", lambda: _PgFalso(sorted(boa + ruim, key=lambda r: r[2])))
    monkeypatch.setattr(app, "_cob_entra", lambda fonte, pid: True)
    c = app._build_pg_analise_payload()["rows"][0]["clima"]
    assert c["modulo"] == 39.6 and c["vento"] == 2.0 and c["ts"] == f"{DIA} 16:02"
    juntas = [(p, n, h, dict(j, _equipamento=1)) for p, n, h, j in boa + ruim]
    monkeypatch.setattr(app, "_pg_conn", lambda: _PgFalso(sorted(juntas, key=lambda r: r[2])))
    c = app._build_pg_analise_payload()["rows"][0]["clima"]
    assert c["modulo"] is None and c["vento"] is None and c["ar"] is not None


def test_o_piranometro_que_so_manda_negativo_nao_mede():
    """A Ipixuna do Pará manda POA -1 o dia inteiro: virava 0 W/m² ao meio-dia na curva e contava como leitura boa."""
    regs = [(_t(m), -1.0, _sol(m, 800.0)) for m in range(0, 965, 5)]
    c5 = app._etm_c5(regs)
    assert not any(v is not None for v in c5["poa"]) and max(v or 0 for v in c5["ghi"]) == 800
    assert app._etm_ipoa_dia([(h, p) for h, p, _g in regs]) == (None, None)
    # o que lê 0 a manhã inteira segue como 0: é o piranômetro parado, que a tela aponta
    assert max(v or 0 for v in app._etm_c5([(h, 0.0, g) for h, _p, g in regs])["poa"]) == 0 and 0 in app._etm_c5([(h, 0.0, g) for h, _p, g in regs])["poa"]


def test_clima_do_banco_da_thopen_na_mesma_consulta(frota):
    """O que a estação não tem vem como "-" (24/07 e 28/08/2026): pedido com `::float`, derrubava a consulta inteira e a aba da
    Thopen. O acumulado é o contador da vida toda (2.230,2 mm): a chuva do dia é o quanto ele cresceu hoje."""
    a = _linha(frota, "/api/pg/etm/analise", 17)["clima"]
    assert a["ar"] == round(17.534650802612305 + _sol(960, 10.0), 1) and a["modulo"] == round(22.3 + _sol(960, 30.0), 1)
    assert a["vento"] == 0.5 and a["umid"] is None and a["chove"] is None and a["chuva_mm"] == 4.4 and a["ts"] == f"{DIA} 16:00"
    b = _linha(frota, "/api/pg/etm/analise", 27)["clima"]
    assert b["ar"] == 19.9 and b["vento"] is None and b["modulo"] is None
    assert b["chuva_mm"] is None, "contador parado no zero não prova pluviômetro"
    c = _linha(frota, "/api/pg/etm/analise", 30)["clima"]
    assert c["chove"] is True and c["chuva_mm"] == 0.0 and c["pluviometro"] is True
    assert len(frota.pg.sqls) == 1, "uma consulta só, a de antes"


def test_clima_do_scada_junta_as_estacoes_da_usina(frota):
    """A Cedro tem uma estação por sensor (`estacao-poa`, `estacao-ghi`, `estacao-temp`): a do clima não manda irradiância, e a
    leitura dela era jogada fora. O ponto que a estação não tem vem 0 inteiro, ou "0" em texto: não é leitura."""
    r = _linha(frota, "/api/greenyellow/etm/analise", "cedro_1")
    assert r["clima"] == {"ar": 30.2, "modulo": 51.7, "vento": 2.0, "umid": None, "chuva_mm": 6.2, "chove": False,
                          "pluviometro": True, "ts": f"{DIA} 16:00"}
    d = _linha(frota, "/api/greenyellow/etm/analise", "dermeval_lobao")["clima"]
    assert (d["ar"], d["modulo"], d["vento"], d["chuva_mm"], d["chove"], d["pluviometro"]) == (36.3, 48.4, None, None, None, False)
    # a estação que só manda temperatura: sem curva, com o clima
    p = _linha(frota, "/api/greenyellow/etm/analise", "castelo_do_piaui")
    assert p["sem_dados"] is True and p["clima"]["ar"] == 33.7 and p["c5"] is None and p["ipoa_dia"] is None
    assert _linha(frota, "/api/axis/etm/analise", "marialva")["clima"]["vento"] == 5.2


def test_cedro_a_curva_de_cada_sensor_vem_da_estacao_que_o_tem(frota):
    """Com uma estação só, a curva da Cedro saía com a POA (ou o GHI) em zero o dia todo, que é o "não tenho" da estação."""
    r = _linha(frota, "/api/greenyellow/etm/analise", "cedro_2")
    assert max(v or 0 for v in r["c5"]["poa"]) == 1000 and max(v or 0 for v in r["c5"]["ghi"]) == 850
    assert r["ipoa_dia"] == app._diagnostico_etm([(_t(m), _sol(m), None) for m in range(0, 965, 5)])["ipoa_dia"] > 4
    assert r["ipoa_ate"] == "16:00"


def test_chuva_do_dia_pelo_contador():
    mm = lambda *vs: app._chuva_do_dia([(_t(10 * i), v) for i, v in enumerate(vs)])          # noqa: E731
    assert mm(2230.2, 2230.2, 2230.2) == 0.0 and mm(2230.2, 2231.0, 2234.6) == 4.4
    assert mm(12.4, 0.0, 0.0, 3.0) == 3.0                       # a leitura da meia-noite ainda traz o total de ontem
    assert mm(2230.2, 2230.1, 2230.2) == 0.0                    # ruído de um décimo não é chuva
    assert mm(0.0, 715.0, 0.0) is None                          # salto sem sentido (a API PV tem, docs/api-pv-operation.md)
    assert mm(0.0, 0.0) is None and mm(5.0) is None and mm() is None and mm(-1.0, 3.0) is None


def test_a_serie_do_supervisorio_segue_a_mesma_e_ganha_o_clima():
    regs = _estacoes_scada()["cedro"]["estacao-temp"][:3] + _estacoes_scada()["dermeval_lobao"]["1"][:2]
    s = sg.serie_estacao(regs)
    assert len(s["serie"]) == 2 and len(s["temp_ar"]) == 2       # como antes: só o registro com irradiância
    assert len(s["clima"]) == 5 and s["clima"][0][1]["modulo"] in (_vai(51.7, 0), _vai(48.4, 0))
    ruim = [_ponto(600, "1", fault=28, irradiance_poa=1.0, air_temperature=30.0)]
    assert sg.serie_estacao(ruim)["clima"] == []                 # leitura ruim do gateway: lacuna


def test_a_araputanga_pelo_scada_leva_o_vento():
    """A estação dela troca o `day_meteo` pelo supervisório (27/11/2026): sem o ponto, só ela ficaria sem vento."""
    regs = [_ponto(600, "etm-01", irradiance_poa=800.0, air_temperature=33.0, module_temperature=50.0, wind_speed=3.1)]
    cj = json.loads(pv_scada.registros_meteo(regs, 192)[0]["conteudojson"])
    assert cj["velVento"] == 3.1 and cj["TempAmb"] == 33.0


# ── 6. a bateria do tracker ──────────────────────────────────────────────────────────────────────────────────────────
def _reg_trk(bat, tbat=26.6, com=0, pos=10.0):
    r = {"posAg": pos, "posAl": pos, "aComm": com, "sTrkOK": 1, "crgBat": bat, "cBat": 0.2, "tBat": tbat}
    return {k: v for k, v in r.items() if v is not None}


@pytest.fixture
def trackers(cli, monkeypatch, trk_accum):
    """`por(regs)` = a usina com estes registros na última leitura do dia da API PV."""
    monkeypatch.setattr(app, "_pv_trk_plant", {})
    monkeypatch.setattr(app, "_pv_trk_plant_det", {})
    monkeypatch.setattr(app, "get_token", lambda: "t")
    monkeypatch.setattr(app, "get_plants", lambda tok: [{"id": 297378, "nome": "Brodowski - Skid 2"}])
    monkeypatch.setattr(app, "_pv_trk_refina_curva", lambda *a, **k: None)

    def por(regs, rota="/api/pv/trackers/297378"):
        app._pv_trk_plant.clear()
        app._pv_trk_plant_det.clear()
        monkeypatch.setattr(app, "_pv_trk_dia", lambda pid, data, fetch=True, curva=True: {
            "curva": {n: [{"x": f"{DIA} 16:00", "y": 1.0}] for n in regs}, "ultima": regs, "ultima_ts": f"{DIA} 16:00:00"})
        r = cli.get(rota)
        assert r.status_code == 200, r.get_json()
        return r.get_json()
    return por


def test_a_bateria_de_cada_tracker_e_o_resumo_da_usina(trackers):
    """Brodowski Skid 2, 22/09/2026: `crgBat` 64 e 51 no mesmo registro de `tBat` 26,54 V e `cBat` −0,02 A. A tensão e a corrente
    têm campo próprio: `crgBat` é a carga, em %."""
    regs = {"TRK1": _reg_trk(64.0, 26.54), "TRK2": _reg_trk(51.0, 26.63), "TRK10": _reg_trk(19.9), "TRK3": _reg_trk(None),
            "TRK4": _reg_trk(12.0), "TRK5": _reg_trk(0.0, com=1), "TRK6": _reg_trk(20.0)}
    for rota in ("/api/pv/trackers/297378", "/api/2capi/trackers/297378"):
        d = trackers(regs, rota)
        assert {t["id"]: t["bat"] for t in d["trackers"]} == {"TRK1": 64.0, "TRK2": 51.0, "TRK3": None, "TRK4": 12.0, "TRK5": None,
                                                              "TRK6": 20.0, "TRK10": 19.9}
        assert d["bateria"] == {"com": 5, "min": 12.0, "min_id": "TRK4", "baixas": 2, "unidade": "%"}


def test_a_bateria_em_registrador_cru_e_dividida_por_dez(trackers):
    """Tupi Paulista, 12/09/2026: `crgBat` 581 a 596 com `tBat` 26.576 (mV): o registrador sem escala, décimos de %. E o lixo
    65343, que não é carga nenhuma."""
    d = trackers({"TRK1": _reg_trk(581.0, 26576.0), "TRK2": _reg_trk(344.0, 26640.0), "TRK3": _reg_trk(65343.0, 26712.0),
                  "TRK4": _reg_trk(95.0, 26600.0)})
    assert [t["bat"] for t in d["trackers"]] == [58.1, 34.4, None, 9.5]
    assert d["bateria"] == {"com": 3, "min": 9.5, "min_id": "TRK4", "baixas": 1, "unidade": "%"}
    # sem o `tBat` no registro, quem diz a escala é a maioria da usina
    d = trackers({"TRK1": _reg_trk(581.0, None), "TRK2": _reg_trk(344.0, None), "TRK3": _reg_trk(95.0, None)})
    assert [t["bat"] for t in d["trackers"]] == [58.1, 34.4, 9.5]
    d = trackers({"TRK1": _reg_trk(81.0, None), "TRK2": _reg_trk(255.0, None), "TRK3": _reg_trk(74.0, None)})
    assert [t["bat"] for t in d["trackers"]] == [81.0, None, 74.0]                         # um lixo não muda a escala da usina


def test_zero_em_todos_os_trackers_e_nao_informado(trackers):
    vazio = {"com": 0, "min": None, "min_id": None, "baixas": None, "unidade": "%"}
    d = trackers({f"TRK{i}": _reg_trk(0, None) for i in range(1, 6)})
    assert {t["bat"] for t in d["trackers"]} == {None} and d["bateria"] == vazio
    d = trackers({f"TRK{i}": _reg_trk(None, None) for i in range(1, 6)})
    assert d["bateria"] == vazio
    # um zero no meio de quem mede é bateria no fim
    d = trackers({"TRK1": _reg_trk(0.0), "TRK2": _reg_trk(70.0)})
    assert [t["bat"] for t in d["trackers"]] == [0.0, 70.0] and d["bateria"]["baixas"] == 1 and d["bateria"]["min_id"] == "TRK1"


def test_a_fonte_fora_tem_o_resumo_da_bateria_vazio(monkeypatch):
    monkeypatch.setattr(app, "_pv_trk_dia", lambda *a, **k: {"curva": {}, "ultima": {}, "ultima_ts": None, "erro": "HTTP 503"})
    monkeypatch.setattr(app, "_http", lambda: (_ for _ in ()).throw(RuntimeError("sem rede")))
    d = app._pv_trackers_analise(297378, "Brodowski - Skid 2")
    assert d["fonte_ok"] is False and d["bateria"] == {"com": 0, "min": None, "min_id": None, "baixas": None, "unidade": "%"}


# ── 7. as strings de cada planta da usina agrupada ───────────────────────────────────────────────────────────────────
def test_as_partes_levam_as_esperadas_e_as_ativas_de_cada_planta(monkeypatch):
    def _p(pid, nome, ativas, esp, falt):
        return {"plant_id": pid, "usina": "Barretos", "usina_fonte": nome, "status": "atencao" if falt else "ok", "fonte": "API PV",
                "cliente": "Thopen", "qtd_inversores": 10, "strings_faltando": falt, "strings_ativas": ativas, "str_esp": esp,
                "inv_off": 0, "causa": "Normal", "ultima_leitura": AGORA[:16]}
    irmas = [_p(297410, "Barretos 1 (83)", 178, 180, 2), _p(297415, "Barretos 2 (83)", 200, 200, 0)]
    item = dict(irmas[0])
    app._somar_partes_da_usina(item, irmas)
    assert [(p["str_esp"], p["strings_ativas"]) for p in item["partes"]] == [(180, 178), (200, 200)]
    assert (item["str_esp"], item["strings_ativas"]) == (380, 378)                       # a soma da usina, como antes
    partes = app._entrada_partes(dict(item, fonte="API PV", usina="Barretos"), "thopen-pv", {}, set())
    assert [(p["plant_id"], p["str_esp"], p["strings_ativas"], p["strings_faltando"]) for p in partes] == [
        (297410, 180, 178, 2), (297415, 200, 200, 0)]
    # e o "ao vivo", que troca os números da montagem pelos do rollup de agora, troca estes também
    agora = [dict(irmas[0], strings_ativas=170, strings_faltando=10), irmas[1]]
    novo = dict(agora[0])
    app._somar_partes_da_usina(novo, agora)
    monkeypatch.setattr(app, "_portfolio_rollup", lambda: [novo])
    monkeypatch.setattr(app, "_trk_geo_annotate", lambda rows: rows)
    monkeypatch.setattr(app, "_ENTRADA_TR_VIVO", {"ts": 0.0, "epoch": None, "data": None})
    data = {"grupos": [{"cliente": "Thopen", "fonte": "API PV", "fonte_id": "thopen-pv", "usinas": [
        {"usina": "Barretos", "plant_id": 297410, "status": "atencao", "partes": partes}]}]}
    u = app._entrada_tr_strings_ao_vivo(data, 1)["grupos"][0]["usinas"][0]
    assert [(p["str_esp"], p["strings_ativas"], p["strings_faltando"]) for p in u["partes"]] == [(180, 170, 10), (200, 200, 0)]


# ── 8. a energia de hoje por inversor no banco da Thopen ─────────────────────────────────────────────────────────────
def test_a_energia_de_hoje_do_banco_casa_pelo_nome_e_nao_consulta_de_novo(cli, monkeypatch):
    """O snapshot não traz a energia (`eday` nulo); a rota a preenche com a conta do PR do dia que já estiver na memória. Já era
    assim desde 07/09/2026 (`_inv_eday_do_pr`) e sem esperar o banco desde 17/12: aqui fica travado para a aba nova."""
    inv = lambda n: {"id": n, "nome": f"Inversor 1.{n}", "nome_api": f"INV {n}", "eday": None, "produzindo": True,   # noqa: E731
                     "str_esp": 1, "strings": [{"id": "ST1", "corrente": 8.0}]}
    monkeypatch.setattr(app, "_pg_get_snapshot", lambda force=False: ([{"plant_id": 20}], {20: [inv(1), inv(2), inv(3)]}))
    monkeypatch.setitem(app._pg_cache, "ts", time.time())
    monkeypatch.setattr(app, "_pg_pr_cache", {DIA: {"ts": time.time(), "summary": [], "detail": {20: [
        {"id": 901, "nome": "Inversor 1.1", "nome_api": "outro", "geracao_kwh": 410.5},
        {"id": 902, "nome": "outro nome", "nome_api": "INV 2", "geracao_kwh": 0.0}]}}})
    monkeypatch.setattr(app, "_pg_conn", lambda: pytest.fail("a energia do drill não vai ao banco"))
    j = cli.get("/api/pg/plant/20").get_json()
    assert [i["eday"] for i in j["inversores"]] == [410.5, 0.0, None], "sem conta do inversor é nulo; zero medido é zero"


# ── 9. o medidor do SCADA da Grid ────────────────────────────────────────────────────────────────────────────────────
def test_medidor_com_nomes_conhecidos_desconhecidos_e_leitura_ruim():
    eqs = [
        {"tipo": "meter", "equipamento": "medidor-1", "communication_fault": 192, "ts": 1798398240.0, "measurements": {
            "zz_registro_2041": 7, "active_power": -687.24, "power_reactive": 19.32, "power_factor": 0.9951, "frequency": 60.01,
            "line_voltage_ab": 8038.5, "current_phase_a": 29.22, "exported_active_energy": 1234567.0, "serial_number": "X1",
            "overvoltage": "0", "thd": float("nan"), "ligado": True, "corrente_inf": float("inf")}},
        {"tipo": "meter", "equipamento": "medidor-2", "communication_fault": 28, "ts": 1.0, "measurements": {"active_power": 5.0}},
        {"tipo": "meter", "indice": 3, "communication_fault": 192, "stale": True, "measurements": {"active_power": 5.0}},
        {"tipo": "meter", "equipamento": "medidor-4", "communication_fault": 192, "falha_comunicacao": True, "measurements": None},
        {"tipo": "meter", "equipamento": "medidor-5", "communication_fault": 192, "measurements": {f"reg_{i:02d}": i for i in range(60)}},
        {"tipo": "relay", "equipamento": "rele-1", "communication_fault": 192, "measurements": {"active_power": 1.0}}]
    ms = S.medidores_de_agora({"equipamentos": eqs}, 192)
    assert [(m["eq"], m["ok"], len(m["medidas"])) for m in ms] == [("medidor-1", True, 8), ("medidor-2", False, 0), ("3", False, 0),
                                                                  ("medidor-4", False, 0), ("medidor-5", True, 24)]
    por = {x["chave"]: x for x in ms[0]["medidas"]}
    # o sinal é o da fonte: no relé da Rio do Peixe, o negativo é a usina exportando
    assert por["active_power"] == {"nome": "Potência ativa", "valor": -687.24, "unidade": "kW", "chave": "active_power"}
    assert (por["power_reactive"]["unidade"], por["power_factor"]["valor"], por["frequency"]["unidade"]) == ("kvar", 0.995, "Hz")
    assert (por["line_voltage_ab"]["unidade"], por["current_phase_a"]["unidade"], por["exported_active_energy"]["unidade"]) == ("V", "A", "kWh")
    assert por["zz_registro_2041"] == {"nome": "zz_registro_2041", "valor": 7.0, "unidade": None, "chave": "zz_registro_2041"}
    assert [x["chave"] for x in ms[0]["medidas"]][-1] == "zz_registro_2041", "o que não se conhece vai no fim"
    assert not {"serial_number", "overvoltage", "thd", "ligado", "corrente_inf"} & set(por)
    assert ms[0]["ts"] == 1798398240.0
    assert S.medidores_de_agora(None) == [] and S.medidores_de_agora({"equipamentos": [{"tipo": "inverter"}]}) == []
    json.dumps(ms, allow_nan=False)


def test_a_rota_do_scada_le_a_estacao_e_o_medidor_na_mesma_chamada(cli, monkeypatch):
    pedidos = []

    class Sg:
        FONTES, COM_OK = {}, 192

        @staticmethod
        def configurado():
            return True

        @staticmethod
        def get(rota):
            pedidos.append(rota)
            if rota == "/api/usinas":
                return {"cedro": {"inv_total": 20}, "iramaia_ii_apolo": {"inv_total": 4}, "sem_nada": {"inv_total": 1}}
            if rota == "/api/mqtt":
                eq = lambda tipo, n: [{"tipo": tipo, "equipamento": f"{tipo}-{i}"} for i in range(n)]      # noqa: E731
                return {"usinas": [{"usina": "cedro", "nome": "Cedro", "equipamentos": eq("meter", 4) + eq("weather", 5)},
                                   {"usina": "iramaia_ii_apolo", "nome": "Iramaia II", "equipamentos": eq("meter", 2)},
                                   {"usina": "sem_nada", "nome": "Sem Nada", "equipamentos": eq("inverter", 1)}]}
            est = {"tipo": "weather", "equipamento": "e1", "communication_fault": 192, "measurements": {"irradiance_poa": 800.0}}
            med = {"tipo": "meter", "equipamento": "m1", "communication_fault": 192, "measurements": {"active_power": 900.0}}
            return {"equipamentos": [est, med] if rota == "/api/mqtt/cedro" else [med]}
    monkeypatch.setattr(app, "_sg", Sg)
    monkeypatch.setitem(app._sala_scada_mem, "lista", None)
    rx = {x["id"]: x for x in cli.get("/api/sala/scada/raiox").get_json()["usinas"]}
    assert {k: x["medidores"] for k, x in rx.items()} == {"cedro": 4, "iramaia_ii_apolo": 2, "sem_nada": 0}
    del pedidos[:]
    d = cli.get("/api/sala/scada?usina=Cedro&fonte=pg&id=9").get_json()
    assert pedidos == ["/api/mqtt/cedro"], "a mesma resposta serve à estação e ao medidor"
    assert d["estacoes"][0]["medidas"][0]["valor"] == 800.0
    assert d["medidores"] == [{"eq": "m1", "ok": True, "ts": None, "medidas": [
        {"nome": "Potência ativa", "valor": 900.0, "unidade": "kW", "chave": "active_power"}]}]
    del pedidos[:]
    d = cli.get("/api/sala/scada?usina=Iramaia II&fonte=pg&id=9").get_json()                # medidor sem estação
    assert pedidos == ["/api/mqtt/iramaia_ii_apolo"] and d["estacoes"] == [] and len(d["medidores"]) == 1
    d = cli.get("/api/sala/scada?usina=Sem Nada&fonte=pg&id=9").get_json()
    assert d["medidores"] == [] and len(pedidos) == 1
def test_a_estacao_que_nao_respondeu_nao_vira_estacao_sem_leitura(freeze_now, monkeypatch, cli):
    """Produção, 27/12/2026, depois do reinício das 21:25: a API PV não respondeu a 124 das 136 estações, a análise gravou as 124 como
    "sem dados" e a ficha dizia "sem leitura hoje" da Canarana 2, que leu o dia inteiro. Falhar não é não ter: fica a última boa do
    dia; sem ela, a usina que alguém abre é lida na hora, uma vez a cada 5 min."""
    freeze_now(AGORA)
    boas, plantas = [_rec(m, IrPOA=500.0) for m in range(600, 961)], [{"id": 5, "nome": "Sol (1)"}, {"id": 6, "nome": "Lua (2)"}, {"id": 7, "nome": "Sem estação (3)"}]
    pedidos, fora, espera = [], {5, 6}, []

    def le(pid, token, timeout):
        pedidos.append(pid)
        espera.append(timeout)
        if pid in fora:
            raise RuntimeError("429")
        return [] if pid == 7 else list(boas)
    for nome, f in (("_pv_meteo_do_dia", le), ("get_token", lambda: "t"), ("get_plants", lambda *a, **k: plantas), ("_pv_plantas_da_fonte", lambda l, fonte: l), ("_pv_token_for", lambda pid: "t")):
        monkeypatch.setattr(app, nome, f)
    cache = app._etm_analise_cache
    por = lambda p: {r["plant_id"]: r for r in p["rows"]}  # noqa: E731
    # a do dia que já havia fica; a de ontem não serve; quem respondeu vazio é que está sem dados
    cache.update(payload={"rows": [{"usina": "Sol (1)", "plant_id": 5, "sem_dados": False, "severidade": 3, "ultima_leitura": AGORA[:10] + " 15:00", "ipoa_dia": 4.4},
                                   {"usina": "Lua (2)", "plant_id": 6, "sem_dados": False, "severidade": 3, "ultima_leitura": "2026-12-26 15:00", "ipoa_dia": 9.9}]}, ts=time.time())
    r = por(app._build_etm_analise_payload())
    assert r[5]["ipoa_dia"] == 4.4 and not r[5].get("falhou") and r[6]["falhou"] and r[6]["sem_dados"] and not r[7].get("falhou"), r
    monkeypatch.setattr(app, "_pv_meteo_do_dia", lambda *a: {"message": "API rate limit exceeded"})      # o erro da API PV vem como dict
    assert app._analisa_etm_plant("t", plantas[0])["falhou"]
    # a usina aberta: a linha que falhou é lida na hora, uma vez; a que está boa e a que não tem estação saem do pronto
    monkeypatch.setattr(app, "_pv_meteo_do_dia", le)
    cache.update(payload={"rows": list(r.values())}, ts=time.time())
    fora.clear(); pedidos.clear(); espera.clear()
    for _ in range(3):
        lida = _linha(cli, "/api/etm/analise", 6)
        assert lida["ipoa_dia"] and lida["c5"] and not lida["sem_dados"], lida
    assert _linha(cli, "/api/etm/analise", 5)["ipoa_dia"] == 4.4 and _linha(cli, "/api/etm/analise", 7)["sem_dados"]
    assert pedidos == [6] and espera[0] <= 12, "quem abriu a usina está esperando: não os 30 s da análise de fundo"
