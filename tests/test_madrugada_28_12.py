# -*- coding: utf-8 -*-
"""De madrugada a frota estacionada não é "parada" (28/12/2026).

À 01:17 a Sala contava 1.736 trackers parados, e a aba de uma usina dizia "150 de 150" (no dia anterior inteiro foram 4). A
régua só lia a curva das 06 às 18 h: antes das 06:00 não achava o dia dela, concluía que não era de hoje, e a regra de
27/11/2026 ("só se julga depois que a frota começa a rastrear") não valia. Às 06:00 a primeira leitura caía na janela e o
número voltava ao normal. As curvas daqui são de uma frota boa, estacionada a −5° de noite; quem julga é o código de verdade."""
from datetime import datetime, timedelta

import pytest

import app
from test_sala_estacao_acompanha_a_volta_27_12 import NODE, _pagina

HOJE, N = "2026-12-28", 30
TRAVADOS = (3, 4)        # em 1,5° a noite e o dia inteiros, perto da frota estacionada; o 3 já estava parado ontem


def _angulo(mn):
    """Estacionada até 05:50, vai ao batente (−55°) até 06:30, espera até 07:30, segue o sol até 16:30 e volta às 18:40."""
    if mn < 350 or mn > 1120:
        return -5.0
    if mn <= 390:
        return -5.0 - 50.0 * (mn - 350) / 40
    if mn <= 450:
        return -55.0
    return min(55.0, -55.0 + 110.0 * (mn - 450) / 540) if mn <= 1080 else 55.0 - 60.0 * (mn - 1080) / 40


def _frota(hm, ate=None):
    """{nº: [(hora, ângulo)]} de HOJE até `hm` (ou até `ate`), de 10 em 10 min."""
    h, m = (ate or hm).split(":")
    dia = datetime.fromisoformat(HOJE)
    return {k: [(dia + timedelta(minutes=mn), 1.5 if k in TRAVADOS else round(_angulo(mn) + k % 7 / 10, 2))
                for mn in range(k % 10, int(h) * 60 + int(m) + 1, 10)] for k in range(1, N + 1)}


def _iso(f, nome):
    return {nome(k): [(t.strftime("%Y-%m-%dT%H:%M:%S"), v) for t, v in p] for k, p in f.items()}


def _xy(f, nome):
    return {n: [{"x": t, "y": v} for t, v in p] for n, p in _iso(f, nome).items()}


def _sunop(mp, f):
    s = _iso(f, lambda k: f"TRK_{k}")
    mp.setattr(app, "_si", lambda inst: {"meta": {"UFV1": {"trackers": dict.fromkeys(s, 1)}}})
    mp.setattr(app, "_sunop_trk_curvas", lambda usina, dia, inst: {"posat": s, "posal": s})
    return app._sunop_trackers_plant_curva("UFV1")


def _supervisorio(mp, f):
    """A 2C e as usinas do scadaGridco passam pela mesma análise."""
    trks = {f"1.{k}": {"atual": p, "alvo": p} for k, p in f.items()}
    return app._trk_analise_curvas({"usina": "U", "plant_id": "U"}, trks, "U", None)


def _banco(mp, f):
    mp.setattr(app, "_pg_trk_plant_curvas", lambda *a: {f"TRK-{k}": {"atual": p, "alvo": p} for k, p in f.items()})
    mp.setattr(app, "_pg_trk_nome", lambda pid: "U")
    return app._pg_trackers_analise("33", HOJE)


def _api_pv(mp, f):
    g = _xy(f, lambda k: f"TRK{k}")
    dia = {"curva": g, "ultima": {n: {"posAg": p[-1]["y"], "posAl": p[-1]["y"], "aComm": 0, "sTrkOK": 1} for n, p in g.items()},
           "ultima_ts": max(p[-1]["x"] for p in g.values()).replace("T", " ")}
    mp.setattr(app, "_pv_trk_dia", lambda pid, data, fetch=True, curva=True: dia)
    return app._pv_trackers_analise(297378, "U", curva=True)


def _grafico(mp, f):
    g = _xy(f, lambda k: f"Tracker {k}")
    linhas = [{"id": n, "x": [q["x"] for q in p], "y": [q["y"] for q in p]} for n, p in g.items()]
    return app._trk_chart_aplica_status(linhas, g, {"fim": HOJE, "date": HOJE}, pid="U")


# o tracker 3 como cada fonte o chama
ID = {_sunop: "Tracker 3", _supervisorio: "Tracker 1.3", _banco: "TRK-3", _api_pv: "TRK3", _grafico: "Tracker 3"}


@pytest.fixture
def regua(monkeypatch, freeze_now, trk_accum):
    """`regua(fonte, "01:17")` = a resposta da fonte àquela hora, com a régua que roda no servidor e o último dia julgado em
    `ontem`."""
    monkeypatch.setattr(app, "TRK_REGUA_V2", True)
    monkeypatch.setattr(app, "_trk_cruza_tickets", lambda usina, lst: {})

    def julga(fonte, hm, ontem=(), ate=None):
        monkeypatch.setattr(app, "_trk_parados_antes", lambda pid, dia=None: set(ontem))
        freeze_now(f"{HOJE} {hm}:00")
        return fonte(monkeypatch, _frota(hm, ate))
    return julga


@pytest.mark.parametrize("fonte", ID)
@pytest.mark.parametrize("hm", ["00:12", "01:17", "05:55", "06:20", "07:05"])
def test_antes_de_a_frota_rastrear_ninguem_e_parado(regua, fonte, hm):
    r = regua(fonte, hm)
    assert (r["parados"], r["severos"], r["medios"], r["leves"]) == (0, 0, 0, 0)
    assert r["aguarda_rastreio"] == []                                         # a aba diz por que o dia não foi julgado
    assert fonte is _grafico or str(r["ultima_leitura"]).startswith(HOJE)      # e de quando é a leitura


@pytest.mark.parametrize("fonte", ID)
@pytest.mark.parametrize("hm,parados", [("01:17", 1), ("07:05", 1), ("08:25", 2)])
def test_quem_ja_estava_parado_ontem_segue_e_a_resposta_diz_que_e_de_ontem(regua, fonte, hm, parados):
    """A regra do dia anterior, de que a ronda das 08:25 depende. De noite ele está perto da frota estacionada: isso não é
    "voltou ao alvo". Às 08:25 o 4 entra pela régua de 02/12/2026 (1 h imóvel com a frota girando): esse é de hoje."""
    r = regua(fonte, hm, ontem={ID[fonte]})
    assert (r["parados"], r["aguarda_rastreio"]) == (parados, [ID[fonte]])


@pytest.mark.parametrize("fonte", ID)
@pytest.mark.parametrize("hm", ["10:30", "22:00"])
def test_com_a_frota_rastreando_os_travados_aparecem(regua, fonte, hm):
    r = regua(fonte, hm)
    assert r["parados"] == 2 and "aguarda_rastreio" not in r


@pytest.mark.parametrize("fonte", [_sunop, _supervisorio, _banco])
def test_a_usina_que_emudeceu_de_madrugada_continua_a_gritar_de_manha(regua, fonte):
    r = regua(fonte, "08:25", ate="01:34")
    assert r["parados"] == N and "aguarda_rastreio" not in r


@pytest.mark.parametrize("hm", ["06:20", "06:45", "07:30"])
def test_o_registro_do_dia_nao_da_a_usina_por_classificada_antes_do_rastreio(regua, monkeypatch, hm):
    """O `{}` ("classificada, nada anormal") das 06:20 fechava os episódios de ontem; o None atravessa."""
    r = regua(lambda mp, f: app._trk_eventos_do_dia("U", "U", "28/12/2026", curve=_xy(f, str)), hm)
    assert r["classes"] is None and r["eventos"] == []


def test_o_fechamento_de_madrugada_julga_o_dia_de_ontem(freeze_now):
    """Ele roda às 01:30, e a curva do dia pode trazer a leitura da meia-noite seguinte: ela não faz de ontem o dia de hoje."""
    g = _xy(_frota("23:59"), str)
    for p in g.values():
        p.append({"x": "2026-12-29T00:00:00", "y": -5.0})
    freeze_now("2026-12-29 01:30:00")
    assert app._trk_inicio_rastreio(g)[0] == "rastreia"


def test_o_banco_abre_no_dia_da_ultima_leitura(monkeypatch):
    """De 0h às 6h ele analisava o dia anterior inteiro, e os parados de ontem saíam como os de agora."""
    class _Con:
        def cursor(self):
            return self

        def execute(self, sql):
            pass

        def fetchone(self):
            return (datetime(2026, 12, 28, 1, 10),)

        def close(self):
            pass
    monkeypatch.setattr(app, "_pg_conn", _Con)
    assert app._pg_trk_default_date() == HOJE


def test_a_lista_da_sala_conta_so_quem_ja_estava_parado(regua, monkeypatch):
    """De onde saíram os 1.736 das 01:17. É a mesma regra das 06:20: até a frota rastrear, quem estava parado no último dia
    julgado segue na conta, e a frota estacionada não entra."""
    monkeypatch.setattr(app, "ensure_sunop_meta", lambda inst: None)
    monkeypatch.setattr(app, "_sunop_meta_monitorada", lambda inst: {"UFV1": {"trackers": {"TRK_1": 1}}})
    monkeypatch.setattr(app, "_sunop_trk_curvas_varias", lambda *a: None)
    monkeypatch.setattr(app, "_trk_parado_desde_hist", lambda *a, **k: None)
    monkeypatch.setattr(app, "_trk_geo_annotate", lambda rows: rows)

    def lista(mp, f):
        s = _iso(f, lambda k: f"TRK_{k}")
        mp.setattr(app, "_si", lambda inst: {"meta": {"UFV1": {"trackers": dict.fromkeys(s, 1)}}})
        mp.setattr(app, "_sunop_trk_curvas", lambda usina, dia, inst: {"posat": s, "posal": s})
        return [r["tracker"] for r in app._sunop_parados_rows("gridco", com_sem_com=True)]
    assert regua(lista, "01:17", ontem={"Tracker 3"}) == ["Tracker 3"]
    assert regua(lista, "10:30", ontem={"Tracker 3"}) == ["Tracker 3", "Tracker 4"]


# ── a página, com o relógio de mentira: abre às 10:00 de 26/12, e o `dorme` a leva à hora do caso ──────────────────────────
ABRE = """
const F = "%s", G = Object.keys(SKEY).find(g => SKEY[g] === F), LINHA = {};
const string = (k, at, kw) => ({id: "String " + k, corrente: k <= at ? 8 : 0,
  status: k <= at ? "ativa" : kw ? "sem_corrente" : "inativa"});
const inv = (n, at, kw) => ({id: n, nome: "Inversor 1." + n, active_power: kw, strings_ativas: at, str_esp: 21,
  diferenca: at - 21, strings: [...Array(21).keys()].map(k => string(k + 1, at, kw))});
let INV = [inv(1, 20, 60), inv(2, 21, 60), inv(3, 21, 60)];
ROTAS["/api/entrada/tempo-real"] = () => ({ttl_s: 300, grupos: [{fonte_id: G,
  usinas: [{usina: "Usina A", plant_id: "101", status: "ok", ...LINHA}]}]});
ROTAS[PLANT[F] + "101"] = () => ({inversores: INV});
const dorme = async m => { document.hidden = true; await passa(m); document.hidden = false; };    // em segundo plano: sem volta
const aba = async a => { ABA = a; desenhar(); await passa(0); desenhar(); return texto(); };
const naLista = () => [...$("arvore").innerHTML.matchAll(/title="(\\d+) sem corrente agora/g)].map(x => +x[1]);
const abreA = async () => { abrirUsina(G, "Usina A"); await passa(0); };
const asTres = async () => { await abreA(); const s = await aba("str"), l = naLista(), u = await aba("us");
  return [l, s, u.split("Inversor por inversor")[1].match(/\\d+ de \\d+/g) || []]; };
await passa(5);
"""


@pytest.mark.skipif(not NODE, reason="node ausente")
@pytest.mark.parametrize("fonte,min_,hora", [("sunop", 705, "22:00"), ("sunop", 902, "01:17"), ("pg", 902, "01:17"),
                                             ("pv", 705, "22:00")])
def test_aberta_de_noite_a_usina_nao_deve_string_em_nenhuma_aba(fonte, min_, hora):
    """Medido em 28/12: abrir uma usina de noite levava a lista de 0 a 425 strings fora. O 5b9f311 (`sem_luz`) já segurava a
    lista e a aba Strings; a aba "Usina", a que abre primeiro, seguia com "21 de 21" em cada inversor. Com o sol, a string que
    falta aparece nas três."""
    noite, relogio = _pagina(ABRE % fonte + f"await dorme({min_});" + """
Object.assign(LINHA, {sem_luz: true}); INV = [1, 2, 3].map(n => inv(n, 0, 0));
await passa(10); R.push(await asTres(), new Date().toTimeString().slice(0, 5));""")
    assert relogio == hora
    assert noite[0] == [] and "Strings sem contagem agora" in noite[1] and "strings fora" not in noite[1]
    assert noite[2] == []


@pytest.mark.skipif(not NODE, reason="node ausente")
def test_com_sol_a_string_que_falta_aparece_na_lista_e_nas_duas_abas():
    lista, strings, usina = _pagina(ABRE % "pv" + "R.push(...await asTres());")
    assert lista == [1, 1, 1] and "1 string fora" in strings and usina == ["1 de 21", "0 de 21", "0 de 21", "1 de 63"]


@pytest.mark.skipif(not NODE, reason="node ausente")
def test_a_aba_trackers_diz_por_que_o_dia_nao_foi_julgado_e_se_rele_de_manha():
    """A aba lida à 01:17 ficava o dia inteiro com o número da madrugada: a leitura já era de hoje, e não se relia."""
    noite, antes7, cedo, julgou, depois, sem = _pagina(ABRE % "pg" + """
const trk = (k, n) => ({id: "TRK" + k, atual: -5, alvo: -5, disparidade: 0, status: k <= n ? "parado" : "normal",
  ticket_status: k === 2 ? "Aberto" : null, x: ["2026-12-27 00:30", "2026-12-27 01:10"], y: [-5, -5]});
const leitura = (n, lida, ontem) => ({tem_trackers: true, total: 6, parados: n, parados_com: n ? 1 : 0, severos: 0,
  parados_sem: n ? n - 1 : 0, ultima_leitura: lida, trackers: [1, 2, 3, 4, 5, 6].map(k => trk(k, n)),
  ...(ontem ? {aguarda_rastreio: ontem} : {})});
let T = leitura(2, "2026-12-27 01:10", ["TRK1", "TRK2"]); ROTAS[EPT[F] + "/101"] = () => T;
const pedidosT = () => PEDIDOS.filter(x => x.startsWith(EPT[F] + "/101") && !x.includes("chart")).length;
Object.assign(LINHA, {sem_luz: true}); await dorme(15 * 60 + 2); await passa(10);
await abreA(); R.push([await aba("trk"), $("corpo").innerHTML, await aba("us")]); await aba("trk");
await dorme(5 * 60 + 13); await passa(25); R.push([new Date().toTimeString().slice(0, 5), pedidosT()]);
delete LINHA.sem_luz; await dorme(60); T = leitura(3, "2026-12-27 08:05", ["TRK1", "TRK2"]);
await passa(15); R.push([await aba("trk"), $("corpo").innerHTML]);
T = leitura(0, "2026-12-27 08:45"); await dorme(30); await passa(15); R.push([pedidosT(), await aba("trk")]);
await passa(20); R.push(pedidosT());
T = leitura(0, "2026-12-27 09:05", []); await lerTrks(usinas()[0], true); R.push(await aba("trk"));""")
    porque = "a frota ainda não rastreou por 1 h hoje, e antes disso o dia não é julgado"
    dois = " · 2 parados (1 com ticket, 1 sem), 2 do último dia classificado · de 6 trackers · lido às 01:10"
    assert porque + dois in noite[0] and "2 parado (2 do último dia classificado)" in noite[0]              # a aba e o gráfico
    assert noite[1].count('<span class="tag n">Parado no último dia classificado') == 2 and '"tag c">Parado' not in noite[1]
    assert "Trackers parados — o dia ainda não foi julgado 6 trackers" in noite[2]
    assert antes7 == ["06:55", 1]                                          # de madrugada a fonte não é perguntada de novo
    assert "3 parados (1 com ticket, 2 sem), 2 do último dia classificado · de 6 trackers · lido às 08:05" in cedo[0]
    assert cedo[1].count('"tag c">Parado<') == 1                           # o que a régua de hoje já provou, só ele em vermelho
    assert "0 parados (0 com ticket, 0 sem)" in julgou[1] and "lido às 08:45" in julgou[1] and porque not in julgou[1]
    assert depois == julgou[0]                                             # julgada, a aba para de reler
    assert porque + " · de 6 trackers" in sem and "Ninguém parado: " + porque in sem and "0 parados" not in sem
