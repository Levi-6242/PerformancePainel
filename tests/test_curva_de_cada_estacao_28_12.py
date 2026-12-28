# -*- coding: utf-8 -*-
"""A curva de cada estação da usina (28/12/2026).

A MAB100 e a TIM100 têm duas estações na SunOp, a ESTM_1 e a ESTM_2, e a única da JCD100 se chama ESTM_1. A aba ETM pedia o
dia sem dizer qual queria e a rota lia a "ESTM", que nelas não existe: "Sem leitura da estação neste dia" em todo dia passado,
com o dado na fonte. E hoje a aba mostrava uma das duas, sem dizer qual.

A SunOp é de mentira e responde no formato dela (o metadado, a curva plana); o caminho é o real, do metadado à resposta da
rota, e a resposta da rota entra na PÁGINA inteira, no node: o que se cobra é o que a pessoa vê."""
import json
import re

import pytest

import app
from test_sala_estacao_acompanha_a_volta_27_12 import NODE, _pagina

HOJE, ONTEM = "2026-12-26", "2026-12-25"                       # o relógio da página de mentira: sábado, 10:00
_IRR = {"POA.IRAD": 0, "GHI.IRAD": -50, "POA_R.IRAD": -400}
VALE = {"ESTM": 700, "ESTM_1": 500, "ESTM_2": 900}             # cada estação mede um número só dela, para a troca aparecer
VEZES = [(h, m) for h in range(6, 10) for m in (0, 30)]
HORAS = [f"{h:02d}:{m:02d}" for h, m in VEZES]


def _tags(usina, *ests, ri=False):
    return [f"{usina}.AIML.POA"] + [f"{usina}.{e}.{m}" for e in ests for m in _IRR if ri or m != "POA_R.IRAD"]


# as estações de cada usina são as do metadado de verdade (a cópia local de 03/12/2026)
TAGS = {"MAB100": _tags("MAB100", "ESTM_1", "ESTM_2"), "TIM100": _tags("TIM100", "ESTM_1", "ESTM_2"),
        "JCD100": _tags("JCD100", "ESTM_1", ri=True), "CPP100": _tags("CPP100", "ESTM", ri=True)}


def _vale(p, h):
    _usina, est, medida = p.split(".", 2)
    return VALE.get(est, 333) + _IRR.get(medida, 0) + h


def _serie(est, medida="POA.IRAD"):
    return [_vale(f"X.{est}.{medida}", h) for h, _m in VEZES]


class _Resp:
    status_code = 200

    def __init__(self, corpo):
        self._corpo = corpo

    def json(self):
        return self._corpo


class _SunOp:
    """O serviço de dados: `GET /v2/metadata` e `POST /v2/analog_values`. `muda` = a estação que não mandou leitura."""

    def __init__(self):
        self.pedidos, self.muda = [], None

    def __call__(self, metodo, url, inst="gridco", **kw):
        if url.endswith("/v2/metadata"):
            return _Resp({"data": [{"pathname": p} for p in TAGS[kw["params"]["plant"]]]})
        assert metodo == "POST" and url.endswith("/v2/analog_values")
        self.pedidos.append(kw["json"]["pathnames"])
        ha = [p for p in kw["json"]["pathnames"] if any(p in t for t in TAGS.values()) and p.split(".")[1] != self.muda]
        dia = kw["params"]["start_time"][:10]
        return _Resp([{"pathname": p, "timestamp": f"{dia}T{h:02d}:{m:02d}:00", "value": _vale(p, h)}
                      for p in ha for h, m in VEZES])


class _Acervo:
    """O gêmeo como ele guarda (gemeo/ingest/sunop.py, `ESTM[^.]*`): uma estação só por usina. Das numeradas fica a última
    gravada, e a que se pede volta com o número dela. Aqui, só a MAB100 e a CPP100 estão no acervo."""

    def __init__(self):
        self.pedidos = []

    def __call__(self, pathnames, ini, fim):
        self.pedidos.append(list(pathnames))
        serve = {}
        for p in pathnames:
            usina, est, medida = p.split(".", 2)
            if usina in ("MAB100", "CPP100") and est.startswith("ESTM") and medida != "POA_R.IRAD":
                serve[(usina, medida)] = p
        fica = {"MAB100": "ESTM_2", "CPP100": "ESTM"}
        return {"series": {p: [[f"{ini[:10]}T{h + 3:02d}:{m:02d}:00+00:00", _vale(f"{u}.{fica[u]}.{med}", h)] for h, m in VEZES]
                           for (u, med), p in serve.items()}, "nao_atendidos": []}


@pytest.fixture
def cli(monkeypatch, freeze_now):
    """As quatro usinas com o metadado montado pelo `_load_sunop_plant_meta`; `pausa` = o motivo da nossa pausa da SunOp."""
    freeze_now(f"{HOJE} 10:00:00")
    c = app.app.test_client()
    c.sunop, c.acervo, c.pausa = _SunOp(), _Acervo(), None
    monkeypatch.setattr(app, "_MODO_WEB", False)
    monkeypatch.setattr(app, "GEMEO_CURVA_ATIVO", True)
    monkeypatch.setattr(app, "_gemeo_curva", c.acervo)
    monkeypatch.setattr(app, "_estado_da_usina", lambda nome: "Pará")
    monkeypatch.setattr(app, "_log_arquivo", lambda nome, msg: None)
    monkeypatch.setattr(app, "_sunop_req", lambda *a, **k: None if c.pausa else c.sunop(*a, **k))
    monkeypatch.setattr(app, "_sunop_data_headers", lambda inst="gridco": {})
    monkeypatch.setattr(app, "_sunop_pausa", lambda *a, **k: c.pausa)
    monkeypatch.setattr(app, "_sunop_sem_rede", lambda inst="gridco": c.pausa)
    monkeypatch.setattr(app, "_sunop_edge_aberto", lambda: False)
    monkeypatch.setattr(app, "ensure_sunop_meta", lambda inst="gridco": None)
    monkeypatch.setattr(app, "_cob_governada", lambda f: False)
    monkeypatch.setattr(app, "_sunop_analise_cache", {"payload": None, "ts": 0.0, "_ttl": app.SUNOP_TTL})
    monkeypatch.setattr(app, "_sunop_meta", {u: app._load_sunop_plant_meta(u) for u in TAGS})
    app.app.config["TESTING"] = True
    return c


def _curva(c, usina, mais=""):
    return c.get(f"/api/sunop/etm/chart?plant={usina}&date={ONTEM}{mais}")


# ── a rota ───────────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("usina", ["MAB100", "TIM100"])
def test_a_usina_de_duas_estacoes_traz_as_duas_cada_uma_com_o_nome_dela(cli, usina):
    j = _curva(cli, usina).get_json()
    assert [e["estacao"] for e in j.get("por_estacao") or []] == ["ESTM_1", "ESTM_2"]
    for e in j["por_estacao"]:
        assert e["labels"] == HORAS and e["poa"] == _serie(e["estacao"]) and e["ghi"] == _serie(e["estacao"], "GHI.IRAD")
    # as duas num pedido só, e nenhuma tag que não existe; quem lê o topo não recebe uma delas sem saber qual
    assert [sorted(p) for p in cli.sunop.pedidos] == [sorted(TAGS[usina][1:])]
    assert j["labels"] == j["poa"] == j["ghi"] == []


def test_a_estacao_unica_que_se_chama_estm_1_tambem_abre(cli):
    j = _curva(cli, "JCD100").get_json()
    assert j["labels"] == HORAS and j["poa"] == _serie("ESTM_1") and "por_estacao" not in j


def test_a_usina_de_uma_estacao_sai_como_antes(cli):
    """A resposta e o pedido de quem já abria: a POA e a GHI do acervo do gêmeo, só o que falta da SunOp, e nada da previsão."""
    assert _curva(cli, "CPP100").get_json() == {"labels": HORAS, "poa": _serie("ESTM"), "ghi": _serie("ESTM", "GHI.IRAD"),
                                                  "poari": _serie("ESTM", "POA_R.IRAD")}
    assert cli.acervo.pedidos == [TAGS["CPP100"][1:]] and cli.sunop.pedidos == [["CPP100.ESTM.POA_R.IRAD"]]


@pytest.mark.parametrize("est", ["ESTM_1", "ESTM_2"])
def test_a_estacao_pedida_pelo_nome_vem_com_o_numero_dela(cli, est):
    """O acervo do gêmeo guarda as duas no mesmo lugar: pela ESTM_1 ele devolvia o número da ESTM_2."""
    j = _curva(cli, "MAB100", f"&estacao={est}").get_json()
    assert j["poa"] == _serie(est) and "por_estacao" not in j


def test_a_nossa_pausa_nao_vira_estacao_sem_leitura(cli):
    cli.pausa = "domingo"
    r = _curva(cli, "TIM100")
    assert r.status_code == 503 and r.get_json()["error"] == "SunOp pausada (domingo)"
    assert _curva(cli, "CPP100").status_code == 200, "o que o acervo tem segue saindo"


# ── a tela ───────────────────────────────────────────────────────────────────────────────────────────────────────────
ABRE = """
const RESP = %s, F0 = fetch, foi = () => PEDIDOS.filter(x => x.includes("etm/chart"));
fetch = async (u, o) => { const r = await F0(u, o);
  return u.includes("etm/chart") && RESP.st !== 200 ? {...r, ok: false, status: RESP.st} : r; };
const doGrupo = [{fonte_id: "athon", usinas: [{usina: "%s", plant_id: "%s", status: "ok"}]}];
ROTAS["/api/entrada/tempo-real"] = () => ({ttl_s: 300, cache_ts: "10:00:00", grupos: doGrupo});
ROTAS["/api/sunop/etm/analise"] = () => RESP.analise;
ROTAS["/api/sunop/etm/chart"] = () => RESP.chart;
await passa(5); abrirUsina("athon", "%s"); ABA = "etm"; desenhar(); await passa(0);
const graf = () => CH.map(c => c.series.map(s => [s.nome, s.y]));
const vai = async (a, b) => { ETMH.ini = a; ETMH.fim = b; desenhar(); await passa(0); };
"""


def _tela(c, usina, caso):
    """A página com o que as duas rotas responderam de verdade para a usina, a de hoje e a de ontem."""
    r = _curva(c, usina)
    resp = {"analise": c.get(f"/api/sunop/etm/analise?pid={usina}").get_json(), "chart": r.get_json(), "st": r.status_code}
    return _pagina(ABRE % (json.dumps(resp), usina, usina, usina) + caso)


tela = pytest.mark.skipif(not NODE, reason="node ausente")
AS_DUAS = r"ESTM 1 \[svg\] POA GHI ESTM 2 \[svg\] POA GHI"


@tela
def test_a_tela_mostra_o_dia_passado_das_duas_com_o_nome(cli):
    texto, graf, foi = _tela(cli, "MAB100", f"""await vai("{ONTEM}", "{ONTEM}"); R.push(estacao(), graf(), foi());""")
    assert "Sem leitura da estação" not in texto and re.search(AS_DUAS, texto), texto
    assert graf == [[["POA", _serie(e)], ["GHI", _serie(e, "GHI.IRAD")]] for e in ("ESTM_1", "ESTM_2")]
    assert foi == [f"/api/sunop/etm/chart?plant=MAB100&date={ONTEM}"]                  # um pedido por dia, com as duas


@tela
def test_hoje_a_tela_diz_de_qual_estacao_e_cada_pico(cli):
    """Ia uma só para a tela, a de leitura pior, sem nome (a TIM100 de 29/09: a ESTM 2 com o POA mudo, e a boa sumida)."""
    texto, graf, foi = _tela(cli, "TIM100", "R.push(estacao(), graf(), foi());")
    assert re.search(r"ESTM 1 · lido às 09:30 GHI 459 W/m² pico de hoje POA 509 W/m² pico de hoje", texto), texto
    assert re.search(r"ESTM 2 · lido às 09:30 GHI 859 W/m² pico de hoje POA 909 W/m² pico de hoje", texto), texto
    assert "Irradiação da usina · a de hoje é a da ESTM 1" in texto                    # a do PR de hoje: a regra não muda
    assert re.search(AS_DUAS, texto) and foi == []                                     # hoje sai da leitura que a aba já tem
    assert graf == [[["POA", _serie(e)], ["GHI", _serie(e, "GHI.IRAD")]] for e in ("ESTM_1", "ESTM_2")]


@tela
def test_no_periodo_cada_estacao_continua_na_dela(cli):
    graf, foi = _tela(cli, "MAB100", f"""await vai("{ONTEM}", "{HOJE}"); R.push(graf(), foi());""")
    assert [g[0] for g in graf] == [["POA", _serie(e) * 2] for e in ("ESTM_1", "ESTM_2")]
    assert foi == [f"/api/sunop/etm/chart?plant=MAB100&date={ONTEM}"]


@tela
def test_a_estacao_muda_aparece_pelo_nome_e_a_outra_segue_na_tela(cli):
    cli.sunop.muda = "ESTM_2"
    hoje, ontem = _tela(cli, "TIM100", f"""R.push(estacao()); await vai("{ONTEM}", "{ONTEM}"); R.push(estacao());""")
    assert "ESTM 1 · lido às 09:30" in hoje and "ESTM 2 · sem leitura hoje" in hoje
    for t in (hoje, ontem):
        assert re.search(r"ESTM 1 \[svg\] POA GHI ESTM 2 Sem leitura da estação neste dia\.", t), t


@tela
def test_a_usina_de_uma_estacao_segue_sem_nome_na_tela(cli):
    hoje, graf, ontem = _tela(cli, "JCD100", f"""
R.push(estacao(), graf()); await vai("{ONTEM}", "{ONTEM}"); R.push(estacao());""")
    assert "Estação solarimétrica · com aviso · lido às 09:30" in hoje and "ESTM" not in hoje and len(graf) == 1
    assert "[svg]" in ontem and "ESTM" not in ontem and "Sem leitura" not in ontem


@tela
def test_na_nossa_pausa_a_tela_nao_diz_que_a_estacao_calou(cli):
    """No domingo o acervo do gêmeo segue com uma das duas; a outra fomos nós que não lemos."""
    cli.pausa = "domingo"
    hoje, ontem = _tela(cli, "MAB100", f"""R.push(estacao()); await vai("{ONTEM}", "{ONTEM}"); R.push(estacao());""")
    assert "ESTM 1 · SunOp pausada" in hoje and "ESTM 2 · lido às 09:30" in hoje and "sem leitura hoje" not in hoje
    assert "Não consegui ler 25/12: SunOp pausada (domingo) Tentar de novo" in ontem and "Sem leitura da estação" not in ontem
