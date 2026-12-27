# -*- coding: utf-8 -*-
"""O ângulo que não é ângulo (27/12/2026). O supervisório mandou −1,9e43 graus para alguns trackers da Castelo do Piauí:
o gráfico da Sala abria com a escala inteira num número só e as 128 curvas viravam uma linha reta. Medido no dia: 169
leituras fora de ±90° (de 23.000), em trackers sem comunicação. Leitura fora de ±90° é leitura que não veio, nunca zero
nem o limite; o eixo é o da faixa do tracker. Entre 60° e 90° há leitura de verdade (tracker travado em 81,3°)."""
import json
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

import pytest

import app
import sala_controle as S
import scadagridco as sg

PASTA = Path(__file__).resolve().parent.parent / "plataforma" / "templates"
SALA = (PASTA / "sala_controle.html").read_text(encoding="utf-8")
ST = (PASTA / "strings_trackers.html").read_text(encoding="utf-8")
NODE = shutil.which("node")
LIXO = -1.9e43


@pytest.mark.parametrize("v,sai", [(0, 0.0), (-59.9, -59.9), (81.3, 81.3), (90, 90.0), (-90, -90.0), (90.1, None), (-90.1, None),
                                   (655.35, None), (LIXO, None), (float("nan"), None), (float("inf"), None), (None, None),
                                   (True, None), ("12", None)])
def test_angulo_e_so_o_que_cabe_num_tracker(v, sai):
    assert sg.angulo(v) == sai


def test_o_supervisorio_entrega_a_leitura_ruim_como_a_que_nao_veio():
    pac = {"trackers": [{"equipamento": "t1", "posicao_atual": LIXO, "posicao_alvo": 12.0, "ts": 1.0},
                        {"equipamento": "t2", "posicao_atual": -31.5, "posicao_alvo": LIXO, "ts": 1.0}]}
    ag = sg.trackers_agora("greenyellow", "castelo_do_piaui", getter=lambda r, p=None: pac)
    assert [(t["atual"], t["alvo"]) for t in ag] == [(None, 12.0), (-31.5, None)]
    t0 = datetime(2026, 12, 27, 9, 0, tzinfo=sg.TZ).timestamp()
    c = sg.curvas_historico({"passo_min": 5, "instantes": [t0, t0 + 300, t0 + 600], "alvo": [-20.0, LIXO, -18.0],
                             "trackers": [{"equipamento": "t1", "posicao": [-20.1, LIXO, -18.2]}]})["t1"]
    assert [(t.strftime("%H:%M"), v) for t, v in c["atual"]] == [("09:05", -20.1), ("09:15", -18.2)]       # sem ponto inventado
    assert [v for _t, v in c["alvo"]] == [-20.0, -18.0]


def test_a_curva_propria_de_hoje_perde_o_lixo_ja_guardado(monkeypatch):
    dia = "2026-12-27"
    monkeypatch.setattr(app, "_sg_trk_acum_cache", {"ts": 1.0, "payload": {"dia": dia, "usinas": {"greenyellow|castelo": {
        "falhou": 1, "alvo": [["09:00", 0.0], ["09:05", LIXO]], "t": {"t1": [["09:00", -20.0], ["09:05", LIXO], ["09:10", -19.0]]}}}}})
    c = app._sg_trk_acum_curvas(("greenyellow", "castelo"), dia)["t1"]
    assert [v for _t, v in c["atual"]] == [-20.0, -19.0] and [v for _t, v in c["alvo"]] == [0.0]


def test_o_tracker_que_so_manda_lixo_continua_na_contagem_como_sem_comunicacao(monkeypatch):
    """A Castelo tem 128 trackers. Sem a leitura ruim, o que só mandava ela ficava sem ponto e sumia do gráfico ("96 de
    96"); agora entra sem curva, sem comunicação, como o mudo da SunOp. A usina inteira muda segue sem curva."""
    dia = datetime(2026, 12, 23)
    monkeypatch.setattr(sg, "hoje", lambda: "2026-12-27")        # o gráfico só vai até 45 dias atrás: sem isto o teste vence em fevereiro
    horas = [dia.replace(hour=h, minute=m) for h in range(7, 17) for m in range(0, 60, 15)]
    giro = [round(-50 + 100 * i / (len(horas) - 1), 1) for i in range(len(horas))]
    curva = lambda ys: {"atual": list(zip(horas, ys)), "alvo": list(zip(horas, giro))}                       # noqa: E731
    curvas = {f"t{k}": curva(giro) for k in range(1, 7)}
    curvas["t7"] = {"atual": [], "alvo": list(zip(horas, giro))}
    monkeypatch.setattr(app, "_sg_trk_curvas_dia", lambda f, c, d: (curvas, {}))
    monkeypatch.setitem(sg.EXTRAS, "greenyellow", [{"id": "castelo_prova", "usina": "Castelo de prova", "inversores": {}}])
    with app.app.test_request_context("/api/greenyellow/trackers/castelo_prova/chart?ini=2026-12-23&fim=2026-12-23"):
        j = app.api_sg_trackers_chart("greenyellow", "castelo_prova").get_json()
    por = {t["id"]: t for t in j["trackers"]}
    assert len(por) == 7 and (por["t7"]["x"], por["t7"]["y"], por["t7"]["sem_comunicacao"]) == ([], [], True)
    assert j["sem_comunicacao_n"] == 1 and not any(por[f"t{k}"]["sem_comunicacao"] for k in range(1, 7))
    curvas.clear()
    curvas["t7"] = {"atual": [], "alvo": []}
    with app.app.test_request_context("/api/greenyellow/trackers/castelo_prova/chart?ini=2026-12-23&fim=2026-12-23"):
        assert app.api_sg_trackers_chart("greenyellow", "castelo_prova").get_json()["trackers"] == []


def test_a_rota_do_grafico_apaga_a_leitura_ruim_de_qualquer_fonte():
    """As cinco rotas de gráfico passam por aqui. O valor sai nulo: o ponto some e a hora fica."""
    x = [f"2026-12-23T{h:02d}:{m:02d}:00" for h in range(7, 17) for m in (0, 15, 30, 45)]
    giro = [round(-50 + 100 * i / (len(x) - 1), 1) for i in range(len(x))]
    ys = {f"T{k}": list(giro) for k in range(1, 7)}
    ys["T1"][5], ys["T1"][20] = LIXO, 655.35
    guardado = {n: [{"x": a, "y": b} for a, b in zip(x, y)] for n, y in ys.items()}
    antes = json.dumps(guardado)
    trk = [{"id": n, "x": list(x), "y": list(y)} for n, y in ys.items()]
    pl = {"trackers": trk, "alvo": {"x": x[:2], "y": [-49.0, LIXO]}, "fim": "2026-12-23"}
    app._trk_chart_aplica_status(trk, guardado, pl)
    assert (trk[0]["y"][5], trk[0]["y"][20], trk[0]["y"][6]) == (None, None, giro[6]) and len(trk[0]["y"]) == len(x)
    assert pl["alvo"]["y"] == [-49.0, None] and trk[1]["y"] == giro
    assert trk[0]["status"] == trk[1]["status"] == "normal"                                     # girou como os outros
    assert json.dumps(guardado) == antes                                                        # o dia guardado não muda


def test_o_corte_e_so_do_desenho_e_o_grafico_diz_o_mesmo_que_os_cartoes(monkeypatch):
    """A Barretos 2 (API PV) tem trackers travados que saltam para 172°, e é o salto que prova o travamento na régua
    ("travado_glitch"). O gráfico não desenha o 172°, mas julga com ele, como os cartões da mesma aba. Curva real de
    52 trackers, com 21 trocadas pelo salto."""
    monkeypatch.setattr(app, "TRK_REGUA_V2", True)                                       # a régua do servidor
    g = json.loads((Path(__file__).parent / "fixtures/trackers/apipv__cidade-gaucha__2026-07-09.raw.json").read_text(encoding="utf-8"))["grafico"]
    salto = lambda h: -55.0 if h < "09:10" else 172.0 if h < "14:00" else 20.0                                  # noqa: E731
    for n in sorted(g)[:21]:
        g[n] = [{"x": p["x"], "y": salto(p["x"])} for p in g[n]]
    cartoes = [{"id": n, "atual": p[-1]["y"], "alvo": None, "status": "normal"} for n, p in g.items()]
    parados = app._trk_status_from_curva(cartoes, app._trk_g_ultimo_dia(g))[0]
    trk = [{"id": n, "x": [q["x"] for q in p], "y": [q["y"] for q in p]} for n, p in g.items()]
    pl = app._trk_chart_aplica_status(trk, g, {"trackers": trk, "fim": "2026-07-09"})
    assert parados >= 21 and pl["parados"] == parados
    assert {t["id"]: t["status"] for t in trk} == {c["id"]: c["status"] for c in cartoes}
    assert not any(y is not None and abs(y) > 90 for t in trk for y in t["y"])


def test_a_lista_trackers_no_scada_da_grid_nao_mostra_o_lixo():
    """A lista que a Sala abre quando a rota de trackers da fonte não responde lê o supervisório direto."""
    t = lambda n, a, v, d, **k: {"equipamento": f"tracker-{n:03d}", "posicao_atual": a, "posicao_alvo": v, "desvio": d,   # noqa: E731
                                 "fora_do_alvo": abs(d) > 5, "sem_comunicacao": False, "stale": False, "alarmes": [], **k}
    d = S.trackers_de_agora({"trackers": [t(1, LIXO, 12, LIXO), t(2, 10, 12, 2), t(3, -20, 12, 32), t(4, 11, LIXO, -LIXO),
                                          t(5, LIXO, LIXO, 0, sem_comunicacao=True)]})
    assert [(x["atual"], x["alvo"], x["desvio"], x["fora"], x["sem_com"]) for x in d["lista"]] == [
        (None, 12.0, None, False, True), (10.0, 12.0, 2.0, False, False), (-20.0, 12.0, 32.0, True, False),
        (11.0, None, None, False, False), (None, None, None, False, True)]
    assert (d["total"], d["fora_do_alvo"], d["sem_comunicacao"]) == (5, 1, 2)


def _linhas(tpl, chamada, extra=""):
    js = extra + re.search(r"\nfunction linhas\(.*?\n\}\n", tpl, re.S).group(0) + f"\nconsole.log({chamada});"
    r = subprocess.run([NODE, "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr[-600:]
    return r.stdout


def _marcas(svg):
    """Os números do eixo vertical (os textos alinhados à direita)."""
    return [float(t.replace(".", "").replace(",", ".").replace("−", "-")) for t in re.findall(r'text-anchor="end"[^>]*>([^<]+)<', svg)]


SALA_JS = ("const esc = s => String(s ?? ''), LARG_FINA = 1, CH = []; const nf = (v, c) => Number(v).toLocaleString('pt-BR', {maximumFractionDigits: c || 0});\n")
ST_JS = "const esc = s => String(s ?? ''), n1 = v => Number(v).toLocaleString('pt-BR', {maximumFractionDigits: 1});\n"


@pytest.mark.skipif(not NODE, reason="node ausente")
@pytest.mark.parametrize("ys,eixo", [([-20, 5, 31], [-60, -30, 0, 30, 60]), ([-20, 5, 81.3], [-90, -45, 0, 45, 90]),
                                     ([-20, LIXO, 31], [-60, -30, 0, 30, 60])])
def test_o_eixo_do_grafico_da_sala_e_o_da_faixa_do_tracker(ys, eixo):
    s = json.dumps([{"nome": "T1", "x": [540, 545, 550], "y": ys, "cor": "red"}])
    svg = _linhas(SALA, f"linhas({s}, 'rot', 'Ângulo (°)', {{x0: 360, x1: 1080}})", SALA_JS)
    assert _marcas(svg) == eixo
    d = re.search(r' d="([^"]+)"', svg).group(1)
    assert all(-1 < float(p) < 300 for p in re.findall(r"[ML][\d.]+ (-?[\d.]+)", d)) and "e+" not in svg
    assert len(re.findall(r"[ML]", d)) == sum(abs(v) <= 90 for v in ys)                         # o ruim some, nada entra no lugar


@pytest.mark.skipif(not NODE, reason="node ausente")
def test_o_grafico_de_corrente_segue_com_a_escala_dele():
    s = json.dumps([{"nome": "S1", "x": [540, 545], "y": [0, 137], "cor": "red"}])
    assert _marcas(_linhas(SALA, f"linhas({s}, 'rot', 'Corrente (A)', {{x0: 360, x1: 1080}})", SALA_JS))[-1] == 137
    p = json.dumps([{"p": [[540, 0], [545, 137]], "cor": "red"}])
    assert _marcas(_linhas(ST, f"linhas({p}, {{un: 'A'}})", ST_JS))[-1] > 137


@pytest.mark.skipif(not NODE, reason="node ausente")
@pytest.mark.parametrize("ys,eixo", [([-20, LIXO, 31], [-60, -30, 0, 30, 60]), ([-20, 5, 81.3], [-90, -45, 0, 45, 90])])
def test_strings_e_trackers_usa_a_mesma_faixa(ys, eixo):
    p = json.dumps([{"p": [[540 + 5 * i, v] for i, v in enumerate(ys)], "cor": "red"}])
    svg = _linhas(ST, f"linhas({p}, {{un: 'graus'}})", ST_JS)
    assert _marcas(svg) == eixo and "e+" not in svg
