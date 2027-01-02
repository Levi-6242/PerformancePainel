# -*- coding: utf-8 -*-
"""A linha do limite de potência DESENHADA (01/01/2027): na usina aberta na Sala (abas Usina e Potência) e na Análise das usinas
(a curva do dia, a do gêmeo e o Comparar inversores). A equipe de Performance pediu no Nexus: "Adicionar uma linha tracejada
por exemplo com a potência de clipping"; Levi: "faça essa parte tanto na parte de usinas quanto análise das usinas". O valor vem
pronto do servidor (`limite_potencia.py`, test_limite_potencia_01_01.py); aqui as telas rodam de verdade, no node."""
import json
import re
import subprocess
from pathlib import Path

import pytest

from test_sala_estacao_acompanha_a_volta_27_12 import NODE, _pagina as _abre
from test_sala_trackers_sem_as_strings_27_12 import TELA

pytestmark = pytest.mark.skipif(not NODE, reason="node ausente")

INV, USI = {"kw": 250, "rotulo": "limite do inversor", "dica": "do cadastro"}, {"kw": 500, "rotulo": "limite da usina", "dica": "a soma"}
CERTO = {"inv": [INV], "usina": USI, "motivo": None, "motivo_usina": None}
SEM = {"inv": [], "usina": None, "motivo": "Sem a linha do limite: falta a potência.", "motivo_usina": "Sem a linha do limite: falta a potência."}
TARDE = {"kw": 150, "rotulo": "limite do inversor, a 60% desde 10:30", "dica": "registrada no Nexus", "de": 630}
DA_TARDE = dict(CERTO, inv=[INV, TARDE], usina_mais=[{"kw": 300, "rotulo": "limite da usina desde 10:30", "dica": "registrada no Nexus", "de": 630}])
DE_ALGUNS = dict(CERTO, inv=[INV, dict(INV, kw=150, rotulo="limitado a 60%: Inversor 1.3, 1.10 e mais 2"), dict(INV, kw=145, rotulo="limitado a 58%: Inversor 2.1")])


def _trechos(html):
    """[(nome, começo, fim)] das linhas de limite desenhadas. O nome da 1ª vai atrás das curvas e a linha, na frente: são à parte."""
    nomes = re.findall(r'<text class="limn"[^>]*>([^<]*)<', html)
    linhas = re.findall(r'<line class="lim" x1="([\d.]+)" x2="([\d.]+)" y1="([\d.]+)"[^>]*stroke-dasharray=', html)
    assert len(nomes) == len(linhas), (nomes, linhas)
    return [(n, float(a), float(b), float(y)) for n, (a, b, y) in zip(nomes, linhas)]


def _limites(html):
    """[(nome, altura)] das linhas de limite desenhadas."""
    return [(n, y) for n, _a, _b, y in _trechos(html)]


def _nomes(html):
    """[(altura, atributos)] do nome de cada linha."""
    return [(float(re.search(r' y="([\d.]+)"', a).group(1)), a) for a in re.findall(r'<text class="limn"([^>]*)>', html)]


def _topo(html, nome):
    """A altura do ponto mais alto da curva `nome` (no SVG, quanto menor o y, mais alto)."""
    d = re.search(r'data-sn="%s" d="([^"]+)"' % re.escape(nome), html).group(1)
    return min(float(y) for y in re.findall(r"[ML][\d.]+ ([\d.]+)", d))


# ── a Sala ──────────────────────────────────────────────────────────────
POTENCIA = """
const pot = lim => u => ({grandeza: "Potência ativa", dias: [Object.assign({dia: /ini=([\\d-]+)/.exec(u)[1], situacao: "ok", inversores: [
  {nome: "Inversor 1.1", pontos: [[540, 80], [600, 262], [660, 240]]}, {nome: "Inversor 1.2", pontos: [[540, 82], [600, 240], [660, 250]]}]}, lim === undefined ? {} : {limite: lim})]});
let LIM = %s; ROTAS["/api/relatorio/potencia-ativa"] = u => pot(typeof LIM === "function" ? LIM(u) : LIM)(u);
const ver = async pv => { PV = pv; ABA = "pot"; desenhar(); await passa(0); return $("corpo").innerHTML; };
await abre(); await passa(0);
"""


def _potencia(lim, caso):
    return _abre(TELA + POTENCIA % ("undefined" if lim is None else json.dumps(lim)) + caso)


def test_por_inversor_a_linha_mostra_quem_passou_do_limite():
    inv, = _potencia(CERTO, 'R.push(await ver("inv"));')
    (rot, y), = _limites(inv)
    assert rot == "limite: 250 kW"                                                            # o gráfico já diz de quem é a curva
    assert _topo(inv, "Inversor 1.1") < y and abs(_topo(inv, "Inversor 1.2") - y) < 0.2      # 262 kW passa; 250 encosta
    assert 22 < y < 228                                                                       # dentro do gráfico
    assert ">Limite de potência</span>" in inv and "Sem a linha" not in inv


def test_por_usina_a_linha_e_a_da_usina_e_o_mapa_e_as_strings_ficam_sem():
    usina, mapa, strings = _potencia(CERTO, 'for (const p of ["usina", "mapa", "str"]) R.push(await ver(p));')
    assert [r for r, _y in _limites(usina)] == ["limite: 500 kW"]
    assert _topo(usina, "Potência da usina") < _limites(usina)[0][1]                          # 262 + 240 kW
    assert not _limites(mapa) and not _limites(strings) and "Limite de potência" not in mapa + strings


def test_no_dia_de_pouco_sol_a_linha_continua_na_tela():
    """A curva de 80 kW sob o limite de 2.500: a escala abre até o limite, senão a linha some justo quando se compara."""
    usina, = _potencia(dict(CERTO, usina=dict(USI, kw=2500)), 'R.push(await ver("usina"));')
    (rot, y), = _limites(usina)
    assert rot == "limite: 2.500 kW" and 22 < y < 40 and _topo(usina, "Potência da usina") > 150


def test_cada_dia_com_o_limite_dele():
    html, = _potencia(CERTO, """
LIM = u => /ini=2026-12-25/.test(u) ? %s : %s; await ver("inv"); POT.ini = "2026-12-25"; desenhar(); await passa(0); R.push($("corpo").innerHTML);"""
                      % (json.dumps(dict(CERTO, inv=[dict(INV, kw=227.5, rotulo="limite do inversor, a 91%")])), json.dumps(CERTO)))
    assert [r for r, _y in _limites(html)] == ["limite a 91%: 227,5 kW", "limite: 250 kW"]


def test_duas_linhas_perto_uma_da_outra_nao_se_escrevem_por_cima():
    html, = _potencia(dict(CERTO, inv=[INV, dict(INV, kw=240, rotulo="limitado a 96%: Inversor 1.2")]), 'R.push(await ver("inv"));')
    (_a, y1), (_b, y2) = _limites(html)
    t1, t2 = [t for t, _a in _nomes(html)]
    assert y2 - y1 < 13 and t1 < y1 and t2 > y2                                               # uma em cima da linha, a outra embaixo


def test_duas_limitacoes_quase_iguais_nao_se_escrevem_uma_por_cima_da_outra():
    """Uma limitação de 60% em quatro inversores e outra de 58% em mais um: o contorno do segundo nome apagava o primeiro."""
    sala, = _potencia(DE_ALGUNS, 'R.push(await ver("inv"));')
    dia, comparar = _analise('CURVAS["2026-12-09"] = curva(262, 180, %s); R.push(curvaInversores({d: 9})); R.push(compararInversores());' % json.dumps(DE_ALGUNS))
    for h in (sala, dia, comparar):
        a, b, c = [y for y, _a in _nomes(h)]
        assert a < b and c - b >= 11, (a, b, c)


def test_o_nome_da_linha_nao_tapa_quem_passou_do_limite():
    """Santa Bárbara I, 01/01/2027, no Comparar de 3 dias: o nome, em cima da linha e com o contorno da cor do cartão, cobria os picos
    das 08:40 às 10:05, e a curva parecia ter parado nos 200 kW. O da 1ª linha vai atrás das curvas, sem contorno; a linha segue na
    frente."""
    sala, = _potencia(CERTO, 'R.push(await ver("inv"));')
    dia, comparar, gemeo = _analise("""
CURVAS["2026-12-09"] = curva(262, 180, %s); R.push(curvaInversores({d: 9})); R.push(compararInversores());
GEMEO["2026-12-09"] = {curva: [["10:00", 300, 280], ["12:00", 480, 520]], paradas: [], limite: %s}; R.push(curvaGemeo({d: 9}));""" % ((json.dumps(CERTO),) * 2))
    for h, curva in ((sala, "<path data-sn="), (dia, "<path "), (comparar, "<path "), (gemeo, "<polygon ")):
        (_y, nome), = _nomes(h)
        assert "stroke" not in nome and h.index('<text class="limn"') < h.index(curva) and h.rindex(curva) < h.index('<line class="lim"')


MOUSE = """
const n = CH.length - 1, cur = {setAttribute() {}}, sv = {dataset: {ch: String(n)}, getBoundingClientRect: () => ({left: 0, top: 0, width: CH[n].W, height: 250}), querySelector: () => cur};
const em = m => { const c = CH[n], x = c.L + (c.W - c.L - c.R) * (m - c.x0) / (c.x1 - c.x0); M_.OUVE.mousemove.forEach(f => f({target: {closest: s => s === "svg[data-ch]" ? sv : null}, clientX: x, clientY: 100}));
  return $("dica").innerHTML.replace(/<[^>]+>/g, "|").replace(/\\|+/g, "|"); };
"""


def test_a_limitacao_de_uma_parte_do_dia_so_desce_nas_horas_dela():
    """Limitada a 60% às 10:30: a linha da potência fica o dia todo, e a da limitação começa às 10:30. O mouse só a lista nas horas dela."""
    inv, usina, x, antes, depois = _potencia(DA_TARDE, """
R.push(await ver("inv")); R.push(await ver("usina")); R.push([CH.at(-1).x0, CH.at(-1).x1]); await ver("inv");""" + MOUSE + "R.push(em(600)); R.push(em(660));")
    for h, nomes in ((inv, ["limite: 250 kW", "limite a 60% desde 10:30: 150 kW"]), (usina, ["limite: 500 kW", "limite desde 10:30: 300 kW"])):
        (n1, a1, b1, _y1), (n2, a2, b2, _y2) = _trechos(h)
        assert [n1, n2] == nomes and b2 == b1 and abs(a2 - (a1 + (b1 - a1) * (630 - x[0]) / (x[1] - x[0]))) < 0.2
    assert "|limite|250 kW|" in antes and "150 kW" not in antes
    assert "|limite|250 kW|" in depois and "|limite a 60%|150 kW|" in depois                  # a hora já está no alto da dica


def test_a_limitacao_fora_das_horas_do_grafico_nao_se_desenha_e_a_do_fim_do_dia_cabe():
    noite, tarde = _potencia(dict(CERTO, inv=[INV, dict(TARDE, de=1110)]), """
SOLAR = true; R.push(await ver("inv")); LIM = %s; D.potd = {usina: null}; await ver("inv"); await passa(0); R.push($("corpo").innerHTML);"""
                             % json.dumps(dict(CERTO, inv=[INV, dict(TARDE, de=960)])))
    assert [n for n, _y in _limites(noite)] == ["limite: 250 kW"]
    (_a, _n), (_b, nome) = _nomes(tarde)
    assert 'text-anchor="end"' in nome and float(re.search(r' x="([\d.]+)"', nome).group(1)) < _trechos(tarde)[1][2]


def test_sem_a_potencia_no_cadastro_a_tela_diz_o_que_falta_uma_vez_so():
    inv, usina, mapa = _potencia(SEM, 'POT.ini = "2026-12-25"; POT.fim = HOJE; await ver("inv"); for (const p of ["inv", "usina", "mapa"]) R.push(await ver(p));')
    for h in (inv, usina):
        assert not _limites(h) and h.count("Sem a linha do limite: falta a potência.") == 1 and "Limite de potência" not in h
    assert "Sem a linha" not in mapa


def test_no_dia_sem_curva_nao_se_fala_do_limite():
    html, = _potencia(SEM, """ROTAS["/api/relatorio/potencia-ativa"] = () => ({grandeza: "Potência ativa", dias: [{dia: HOJE, situacao: "sem_leitura", inversores: [], limite: LIM}]});
D.potd = {usina: null}; R.push(await ver("inv"));""")
    assert "não trouxe potência" in html and "imite" not in html


def test_sem_resposta_do_cadastro_o_grafico_e_o_de_antes():
    """O servidor que não leu o cadastro manda nulo, e o de antes da publicação não manda nada: o desenho é o mesmo."""
    nulo, antigo = _potencia(None, 'R.push(await ver("inv")); LIM = null; D.potd = {usina: null}; R.push(await ver("inv"));')
    assert nulo == antigo and "lim" not in re.sub(r"clima|limp", "", re.search(r"<svg data-ch.*?</svg>", nulo, re.S).group(0))


def test_o_mouse_lista_o_limite_entre_quem_passou_e_quem_nao_passou():
    dica, fora, alguns = _potencia(CERTO, 'await ver("inv");' + MOUSE + """
R.push(em(600)); R.push(em(900)); CH[n].lim = %s; R.push(em(600));""" % json.dumps(DE_ALGUNS["inv"]))
    assert re.search(r"\|10:00\|Inversor 1\.1\|262 kW\|limite\|250 kW\|Inversor 1\.2\|240 kW\|", dica), dica
    assert "sem leitura" in fora and "limite" not in fora                                     # sem curva na hora, nada a comparar
    assert "|limitado a 60%|150 kW|" in alguns                                                # quais são, o gráfico diz: aqui cobria o vizinho


CURVA = """
const kw = (a, b) => [...Array(168)].map((_, k) => k < 36 || k > 60 ? null : k === 48 ? a : b);
ROTAS["/api/pg/plant/"] = () => ({inversores: [1, 2].map(k => ({nome: "Inversor 1." + k, id: k, strings: [{id: "String 1", corrente: 5, status: "ativa"}]}))});
ROTAS["/api/sala/curva-dia"] = () => ({ok: true, dia: "2026-12-26", ini: 300, passo: 5, n: 168, lido: "10:00", grandeza: "Potência ativa",
  inv: [{id: 1, nome: "Inversor 1.1", kw: kw(262, 250)}, {id: 2, nome: "Inversor 1.2", kw: kw(262, 240)}], limite: %s});
abrirUsina("thopen-db", "Usina A"); ABA = "us"; desenhar(); await passa(1); desenhar(); R.push($("corpo").innerHTML);
"""


def _aba_usina(lim, antes=""):
    html, = _abre(antes + CURVA % json.dumps(lim))
    i = html.index('aria-label="Potência da usina hoje contra a irradiância"')
    return html[html.rindex("<svg", 0, i):html.index("</svg>", i)], html[i:]


def test_na_aba_usina_a_linha_e_a_da_usina():
    svg, resto = _aba_usina(CERTO)
    (rot, y), = _limites(svg)
    assert rot == "limite: 500 kW" and _topo(svg, "Potência da usina") < y and 22 < y < 240
    assert "Limite de potência" in resto
    svg, resto = _aba_usina(SEM)
    assert not _limites(svg) and resto.count("Sem a linha do limite: falta a potência.") == 1
    svg, resto = _aba_usina(None)
    assert not _limites(svg) and "imite de potência" not in resto


def test_na_aba_usina_a_limitacao_de_uma_parte_do_dia_tambem_aparece():
    svg, resto = _aba_usina(DA_TARDE)
    (n1, a1, b1, _y1), (n2, a2, b2, _y2) = _trechos(svg)
    assert (n1, n2) == ("limite: 500 kW", "limite desde 10:30: 300 kW") and a1 < a2 < b2 == b1
    assert resto.count("Limite de potência") == 1                                             # uma vez só na legenda


def test_o_recado_do_limite_nao_apaga_o_da_estacao():
    """30 das 187 curvas de 01/01/2027 não têm a linha da usina, por falha do cadastro: nelas, com a estação fora do ar, sumiria o porquê e o "Tentar de novo"."""
    _svg, resto = _aba_usina(SEM, "ETM = falha; ")
    assert "Não consegui ler a estação agora" in resto and 'data-denovo2="etm"' in resto
    assert resto.count("Sem a linha do limite: falta a potência.") == 1


# ── a Análise das usinas ────────────────────────────────────────────────────────
TPL = (Path(__file__).resolve().parents[1] / "plataforma" / "templates" / "analise_usinas.html").read_text(encoding="utf-8")


def _func(cab):
    """A função do template que começa com `cab` (no começo da linha), até a chave que a fecha sozinha na linha."""
    i = TPL.index("\n" + cab) + 1
    return TPL[i:TPL.index("\n}\n", i) + 3]


def _linha(prefixo):
    i = TPL.index("\n" + prefixo) + 1
    return TPL[i:TPL.index("\n", i) + 1]


ANALISE = ("".join(_linha(p) for p in ("const esc = ", "const n1 = ", "const MN = ", "const dd2 = ", "const ano = ", "const diaIso = ", "const SEM = ",
                                        "const nomeDia = "))
           + """
let U = {usina: "Usina A", mes: "2026-12", ocorr: [], dias: [{d: 9, ger: 5}, {d: 10, ger: 6}], invs: [{n: "Inversor 1"}, {n: "Inversor 2"}]};
const MES = "2026-12", pc = v => v, ehQueda = () => false, nrm = s => s, menuSel = () => "", CORES_INV = ["#1", "#2", "#3", "#4"];
const CURVAS = {}, GEMEO = {}; let CMP = ["Inversor 1", "Inversor 2"], CMP_D = [9], CMP_G = "pot", CMP_GEO = null;
const pot = (a, b) => ({"Inversor 1": [[600, 100], [720, a], [840, 100]], "Inversor 2": [[600, 90], [720, b], [840, 90]]});
const curva = (a, b, lim) => ({pot: pot(a, b), poa: [[600, 500], [720, 900]], str: {"Inversor 1": {x: [600, 720], s: {"String 1": [5, 6]}, info: {}}}, sem_curva: false, limite: lim});
const SVG = {getBoundingClientRect: () => ({left: 0, top: 0, width: 1300, height: 320})}, $ = s => s === "#svg-cmp" ? SVG : null;
""")


def _analise(caso):
    funcs = ("linhasLimite", "curvaGemeo", "curvaInversores", "compararInversores", "tipComparar")
    js = ANALISE + _linha("const limKw = ") + _linha("const limNome = ") + "".join(_func(f"function {f}(") for f in funcs)
    r = subprocess.run([NODE, "-"], input=js + "\nconst R = [];\n" + caso + "\nconsole.log(JSON.stringify(R));", capture_output=True, text=True,
                       encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout)


def _tracos(html):
    """As alturas dos pontos mais altos de cada curva cheia do SVG da Análise, pelo título dela."""
    return {t: min(float(y) for y in re.findall(r"[ML][\d.]+ ([\d.]+)", d)) for d, t in re.findall(r'<path d="([^"]+)"[^>]*><title>([^<]*)</title>', html)}


def test_na_curva_do_dia_uma_linha_so_vale_para_os_inversores_e_para_a_usina():
    """Os inversores e a usina têm escalas próprias; casadas no limite, a mesma linha diz quem passou dos dois. Aqui o inversor 1
    passou (262 de 250) e a usina não (442 de 500)."""
    h, = _analise('CURVAS["2026-12-09"] = curva(262, 180, %s); R.push(curvaInversores({d: 9}));' % json.dumps(CERTO))
    (rot, y), = _limites(h)
    assert rot == "limite do inversor: 250 kW · limite da usina: 500 kW"
    alt = {k.split(":")[0]: v for k, v in _tracos(h).items()}
    assert alt["Inversor 1"] < y < alt["Inversor 2"] and alt["usina (soma dos inversores)"] > y
    assert "limite de potência" in h


def test_na_curva_do_dia_so_com_o_limite_do_inversor_a_usina_segue_na_escala_dela():
    lim = dict(CERTO, usina=None, motivo_usina="Sem a linha do limite da usina: potências diferentes.")
    so, sem = _analise("""
CURVAS["2026-12-09"] = curva(240, 180, %s); R.push(curvaInversores({d: 9})); CURVAS["2026-12-09"] = curva(240, 180, null); R.push(curvaInversores({d: 9}));"""
                       % json.dumps(lim))
    (rot, y), = _limites(so)
    assert rot == "limite do inversor: 250 kW" and "Sem a linha do limite da usina: potências diferentes." in so
    a, b = ({k.split(":")[0]: v for k, v in _tracos(h).items()} for h in (so, sem))
    assert a["Inversor 1"] > y and a["usina (soma dos inversores)"] == b["usina (soma dos inversores)"]
    assert not _limites(sem) and "limite" not in sem


def test_no_comparar_cada_dia_tem_a_linha_dele_e_nas_strings_nao_ha():
    dois, strings, sem = _analise("""
CMP_D = [9, 10]; CURVAS["2026-12-09"] = curva(262, 180, %s); CURVAS["2026-12-10"] = curva(200, 180, %s); R.push(compararInversores());
CMP_G = "str"; R.push(compararInversores()); CMP_G = "pot"; CMP_D = [9]; CURVAS["2026-12-09"] = curva(100, 90, %s); R.push(compararInversores());"""
                                  % (json.dumps(CERTO), json.dumps(dict(CERTO, inv=[dict(INV, kw=225, rotulo="limite do inversor, a 90%")])), json.dumps(SEM)))
    (r1, y1), (r2, y2) = _limites(dois)
    assert (r1, r2) == ("limite: 250 kW", "limite a 90%: 225 kW") and y1 < y2
    (a1, b1), (a2, b2) = [(a, b) for _n, a, b, _y in _trechos(dois)]
    assert 50 <= a1 < b1 <= a2 < b2 <= 1242                                                   # cada uma só no pedaço do dia dela
    assert not _limites(strings) and "limite" not in strings
    assert not _limites(sem) and sem.count("Sem a linha do limite: falta a potência.") == 1


def test_no_comparar_a_escala_abre_ate_o_limite_e_o_mouse_diz_o_valor():
    h, dica, strings = _analise("""
CURVAS["2026-12-09"] = curva(100, 90, %s); R.push(compararInversores()); const x = 50 + (1300 - 50 - 58) * (720 - 330) / 780;
R.push(tipComparar({clientX: x, clientY: 50})); CMP_G = "str"; compararInversores(); R.push(tipComparar({clientX: x, clientY: 50}));""" % json.dumps(CERTO))
    (_r, y), = _limites(h)
    assert 30 <= y < 60
    assert "100,0 kW" in dica and re.search(r"limite do inversor</span><[^>]*>250 kW", dica)
    assert "limite" not in strings


def test_na_curva_do_gemeo_a_linha_e_a_da_usina_em_mw():
    lim = dict(CERTO, usina=dict(USI, kw=2400))
    com, sem, falta = _analise("""
const g = l => ({curva: [["10:00", 1500, 1400], ["12:00", 2300, 2450], ["14:00", 1500, 1400]], paradas: [], limite: l});
for (const l of [%s, null, %s]) { GEMEO["2026-12-09"] = g(l); R.push(curvaGemeo({d: 9})); }""" % (json.dumps(lim), json.dumps(SEM)))
    (rot, y), = _limites(com)
    topo = min(float(p.split(",")[1]) for p in re.search(r'<polygon points="([^"]+)"', com).group(1).split())
    assert rot == "limite: 2,4 MW" and topo < y                                      # 2,45 MW medidos passam dos 2,4
    assert not _limites(sem) and "limite" not in sem
    assert not _limites(falta) and "Sem a linha do limite: falta a potência." in falta


def test_o_nome_da_segunda_linha_se_le_por_cima_da_curva():
    """A linha da limitação de alguns cai no meio das curvas da manhã (Matão 2, os 150 kW de uma de 60%): o nome dela diz quais são,
    leva o contorno da cor do cartão e vem depois das curvas."""
    dois = dict(CERTO, inv=[INV, dict(INV, kw=150, rotulo="limitado a 60%: Inversor 1")])
    sala, = _potencia(dois, 'R.push(await ver("inv"));')
    analise, = _analise('CURVAS["2026-12-09"] = curva(262, 180, %s); R.push(curvaInversores({d: 9}));' % json.dumps(dois))
    for h in (sala, analise):
        (_a, _n), (_b, nome) = _nomes(h)
        assert re.search(r'paint-order[=:]"?stroke', nome) and "var(--sup)" in nome and h.rindex("<path") < h.rindex('<text class="limn"')
        assert "limitado a 60%: Inversor 1: 150 kW" in h


def test_na_analise_a_limitacao_de_uma_parte_do_dia_so_vai_nas_horas_dela():
    dia, comparar, antes, depois, gemeo = _analise("""
CMP_D = [9, 10]; CURVAS["2026-12-09"] = curva(262, 180, %s); CURVAS["2026-12-10"] = curva(200, 180, %s); R.push(curvaInversores({d: 9})); R.push(compararInversores());
const x = m => 50 + (1300 - 50 - 58) / 2 * (m - 330) / 780; R.push(tipComparar({clientX: x(600), clientY: 50})); R.push(tipComparar({clientX: x(720), clientY: 50}));
GEMEO["2026-12-09"] = {curva: [["10:00", 300, 280], ["12:00", 480, 400]], paradas: [], limite: %s}; R.push(curvaGemeo({d: 9}));"""
                                                   % (json.dumps(DA_TARDE), json.dumps(CERTO), json.dumps(DA_TARDE)))
    (n1, a1, b1, _y), (n2, a2, b2, _z) = _trechos(dia)
    assert n1 == "limite do inversor: 250 kW · limite da usina: 500 kW" and n2 == "limite do inversor, a 60% desde 10:30: 150 kW"
    assert b2 == b1 == 1126 and abs(a2 - (50 + 1076 * 300 / 780)) < 0.2
    assert sorted(n for n, _y in _limites(comparar)) == ["limite a 60% desde 10:30: 150 kW", "limite: 250 kW", "limite: 250 kW"]
    assert "150 kW" not in antes and "150 kW" in depois
    (n1, a1, b1, _y), (n2, a2, b2, _z) = _trechos(gemeo)
    assert (n1, n2) == ("limite: 0,5 MW", "limite desde 10:30: 0,3 MW") and b2 == b1 and abs(a2 - (34 + 602 * 5 / 13)) < 0.2


def test_a_faixa_do_inversor_parado_nao_fica_em_cima_da_linha():
    """Araçoiaba 1, 28/12/2026: a faixa "1 de 8 inversores parado" ocupa o alto do gráfico, na mesma altura dos 2,4 MW."""
    lim = dict(CERTO, usina=dict(USI, kw=2400))
    com, sem = _analise("""
const g = l => ({curva: [["10:00", 1500, 1400], ["12:00", 2300, 2100], ["14:00", 1500, 1400]], limite: l,
                 paradas: [{ini: "06:00", fim: "18:15", n: 1, de: 8, eq: ["Inversor 1.4"]}]});
for (const l of [%s, null]) { GEMEO["2026-12-09"] = g(l); R.push(curvaGemeo({d: 9})); }""" % json.dumps(lim))
    faixa = re.search(r'<rect [^>]*y="(\d+)"[^>]*height="16"', com)
    fim = int(faixa.group(1)) + 16
    (_rot, y), = _limites(com)
    (nome, _a), = _nomes(com)
    assert nome - 8 > fim and y > nome                                                        # o nome inteiro cabe entre a faixa e a linha
    alto = lambda h: re.search(r'<polygon points="([^"]+)"', h).group(1)
    assert alto(sem) != alto(com) and not _limites(sem)
