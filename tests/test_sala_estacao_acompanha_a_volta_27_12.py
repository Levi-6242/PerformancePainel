# -*- coding: utf-8 -*-
"""A estação acompanha a volta da Sala (27/12/2026). A lista das estações era lida uma vez por página: com a Sala aberta o dia
inteiro, a aba ETM seguia com a análise da hora em que a página abriu e, no dia seguinte, com o pico da véspera como "pico de
hoje". Os casos rodam a PÁGINA inteira no node, com o relógio e as fontes de mentira: o que se cobra é o que a pessoa vê."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from jinja2 import Environment, FileSystemLoader

PASTA = Path(__file__).resolve().parent.parent / "plataforma" / "templates"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(not NODE, reason="node ausente")

# O navegador de mentira: o relógio só anda com `passa(minutos)`, e cada rota responde o que o caso puser em ROTAS.
MUNDO = r"""
const M_ = (() => {
const REAL = {setImmediate, Date}, FILA = [], ELS = {}, OUVE = {}, PEDIDOS = [], CORPOS = [], ROTAS = {};
let T = REAL.Date.parse("2026-12-26T10:00:00"), NT = 0;
globalThis.Date = class extends REAL.Date { constructor(...a) { if (a.length) super(...a); else super(T); } static now() { return T; } };
globalThis.setTimeout = (f, ms = 0) => { FILA.push({id: ++NT, em: T + ms, f}); return NT; };
globalThis.setInterval = (f, ms) => { FILA.push({id: ++NT, em: T + ms, f, cada: ms}); return NT; };
globalThis.clearTimeout = globalThis.clearInterval = id => { const k = FILA.findIndex(x => x.id === id); if (k >= 0) FILA.splice(k, 1); };
const assenta = async () => { for (let k = 0; k < 6; k++) await new Promise(r => REAL.setImmediate(r)); };
async function passa(min) { const ate = T + min * 60000; await assenta();
  for (;;) { const p = FILA.filter(x => x.em <= ate).sort((a, b) => a.em - b.em || a.id - b.id)[0]; if (!p) break;
    T = Math.max(T, p.em); if (p.cada) p.em += p.cada; else FILA.splice(FILA.indexOf(p), 1); p.f(); await assenta(); }
  T = ate; await assenta(); }
const nada = () => {}, el = id => ({id, innerHTML: "", textContent: "", hidden: false, value: "", dataset: {}, style: {setProperty: nada}, children: [],
  classList: {add: nada, remove: nada, toggle: nada, contains: () => false}, addEventListener: nada, querySelector: () => null, querySelectorAll: () => [], closest: () => null,
  insertAdjacentHTML(p, h) { this.innerHTML = p === "afterbegin" ? h + this.innerHTML : this.innerHTML + h; }, getAttribute: () => null, setAttribute: nada, appendChild: nada, append: nada, after: nada,
  remove: nada, focus: nada, click: nada, getBoundingClientRect: () => ({left: 0, top: 0, width: 0, height: 0})});
const ouve = (t, f) => { (OUVE[t] = OUVE[t] || []).push(f); };
const guarda = {getItem: () => null, setItem: nada, removeItem: nada};
Object.entries({window: globalThis, parent: globalThis, addEventListener: ouve, scrollTo: nada, innerWidth: 1400, innerHeight: 900, localStorage: guarda, sessionStorage: guarda,
  location: {href: "http://x/painel/sala-de-controle", origin: "http://x", pathname: "/painel/sala-de-controle", search: "", hash: ""}, history: {replaceState: nada, pushState: nada},
  document: {hidden: false, activeElement: null, cookie: "", body: el("body"), documentElement: el("html"), getElementById: id => ELS[id] = ELS[id] || el(id), querySelector: () => null,
    querySelectorAll: () => [], createElement: () => el(), addEventListener: ouve},
  fetch: async (url, o) => { url = String(url); PEDIDOS.push(url); if (o && o.body) CORPOS.push([url, JSON.parse(o.body)]);
    const k = Object.keys(ROTAS).filter(r => url.startsWith(r)).sort((a, b) => b.length - a.length)[0], corta = new Promise((_, x) => o && o.signal && o.signal.addEventListener("abort", () => x(new Error("tempo esgotado")))), v = k ? await Promise.race([ROTAS[k](url), corta]) : undefined, cab = {get: () => "application/json"};
    return {ok: v !== undefined, status: v === undefined ? 404 : 200, redirected: false, url, headers: cab, json: async () => JSON.parse(JSON.stringify(v ?? {}))}; },
}).forEach(([k, v]) => Object.defineProperty(globalThis, k, {value: v, configurable: true, writable: true}));
return {passa, OUVE, PEDIDOS, CORPOS, ROTAS};
})();
const {passa, PEDIDOS, CORPOS, ROTAS} = M_;
const linha = (quando, pico, mais) => Object.assign({usina: "Usina A", plant_id: "101", sem_dados: false, flags: [], severidade: 3, sensores: {poa: {pico, status: "ok"}},
  spark: {labels: ["09:00", quando.slice(11)], poa: [100, pico], ghi: [90, pico - 50]}, ultima_leitura: quando}, mais);
const vazia = {usina: "Usina A", plant_id: "101", sem_dados: true, flags: [], spark: {labels: [], poa: [], ghi: []}, ultima_leitura: null};
const LISTA = "/api/pg/etm/analise", us = [{usina: "Usina A", plant_id: "101", status: "ok"}, {usina: "Usina B", plant_id: "102", status: "ok"}];
let ETM = () => ({rows: [linha("2026-12-26 10:00", 700)]});
ROTAS["/api/entrada/tempo-real"] = () => ({ttl_s: 300, cache_ts: "10:00:00", grupos: [{fonte_id: "thopen-db", usinas: us}]});
ROTAS[LISTA] = () => ETM();
ROTAS["/api/pg/plant/"] = () => ({inversores: []});
ROTAS["/api/pg/trackers/"] = () => ({tem_trackers: false});
const nunca = () => new Promise(() => {}), falha = () => { throw new Error("rede"); };
const pedidos = p => PEDIDOS.filter(x => x.startsWith(p || LISTA)).length;
const texto = () => $("corpo").innerHTML.replace(/<svg.*?<\/svg>/gs, "[svg]").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
const estacao = () => texto().replace(/^.*?De-para/, "").trim();
const abre = async nome => { abrirUsina("thopen-db", nome || "Usina A"); ABA = "etm"; desenhar(); await passa(0); };
const R = [];
"""


def _pagina(caso):
    """Abre a Sala às 10:00 de 26/12/2026 (sábado, sem nada na rede) e roda o caso dentro dela; o que ele puser em R volta."""
    html = Environment(loader=FileSystemLoader(str(PASTA)), autoescape=True).get_template("sala_controle.html").render()
    scripts = re.findall(r"<script>(.*?)</script>", html, re.S)[1:]                    # o 1º é o do tema, antes da página
    js = MUNDO + "\n".join(scripts) + "\n;(async () => { await passa(0);\n" + caso + "\nconsole.log(JSON.stringify(R)); })().catch(e => { console.error(e); process.exit(1); });"
    r = subprocess.run([NODE, "-"], input=js, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout)


def test_a_aba_etm_acompanha_a_volta_e_um_clique_nao_pede_de_novo():
    antes, cliques, depois, outra = _pagina("""
await abre(); R.push([pedidos(), estacao()]);
for (const a of ["str", "etm", "trk", "etm"]) { ABA = a; desenhar(); await passa(0); }
await abre("Usina B"); await abre(); R.push(pedidos());
ETM = () => ({rows: [linha("2026-12-26 10:05", 987)]}); await passa(5); R.push([pedidos(), estacao()]);
ABA = "str"; desenhar(); ETM = () => ({rows: [linha("2026-12-26 10:10", 812, {flags: [{t: "GHI zerado", tipo: "crit", sensor: "GHI"}]})]}); await passa(5);
desenhar(); R.push([pedidos(), texto()]);""")
    assert antes[0] == 1 and "700 W/m² pico de hoje" in antes[1] and "lido às 10:00" in antes[1]
    assert cliques == 2                                                                          # um por usina aberta: trocar de aba e voltar não pede
    assert depois[0] == 3 and "987 W/m² pico de hoje" in depois[1] and "lido às 10:05" in depois[1] and "700" not in depois[1]
    assert outra[0] == 4 and "ETM 1" in outra[1]                                                 # a contagem da aba acompanha mesmo com outra aberta


def test_a_releitura_nao_pisca_a_aba_aberta():
    indo, veio = _pagina("""
await abre(); let solta; ETM = () => new Promise(r => { solta = r; });
await passa(5); R.push([pedidos(), estacao()]);
solta({rows: [linha("2026-12-26 10:05", 987)]}); await passa(0); R.push(estacao());""")
    assert indo[0] == 2 and "700 W/m² pico de hoje" in indo[1] and "Lendo" not in indo[1]
    assert "987 W/m² pico de hoje" in veio


@pytest.mark.parametrize("ruim", ["falha", "() => ({rows: []})", "() => ({rows: [vazia]})"], ids=["nao_respondeu", "lista_vazia", "sem_dados"])
def test_a_leitura_que_falha_nao_apaga_a_boa_e_espera_a_volta_seguinte(ruim):
    """A regra da casa: erro nosso não apaga dado bom. E a rota que falha não é pedida de novo dentro do desenho (16/11/2026:
    sem isto a aba da visão geral pedia sem parar e travava o navegador)."""
    caiu, voltou = _pagina("""
await abre(); ETM = %s; await passa(5); for (let k = 0; k < 20; k++) { desenhar(); await passa(0); }
R.push([pedidos(), estacao()]); ETM = () => ({rows: [linha("2026-12-26 10:10", 987)]}); await passa(5); R.push([pedidos(), estacao()]);""" % ruim)
    assert caiu[0] == 2 and "700 W/m² pico de hoje" in caiu[1] and "lido às 10:00" in caiu[1]
    assert voltou[0] == 3 and "987 W/m² pico de hoje" in voltou[1]


def test_das_duas_estacoes_a_que_falha_numa_volta_fica_com_a_leitura_que_tinha():
    """A MAB100 e a TIM100 têm duas (28/12/2026): com uma delas lida, a falha da outra apagava a leitura boa dela, e a aba dizia
    "sem leitura hoje" até a volta em que ela respondesse."""
    antes, falhou, voltou = _pagina("""
const de = (k, mais) => Object.assign(mais, {usina: "Usina A · ESTM_" + k, etm_est: "ESTM_" + k});
const lida = (k, hora, pico) => de(k, linha("2026-12-26 " + hora, pico)), leu = async (...rows) => { ETM = () => ({rows}); };
await leu(lida(1, "10:00", 500), lida(2, "10:00", 900)); await abre(); R.push(estacao());
await leu(lida(1, "10:05", 510), de(2, Object.assign({}, vazia))); await passa(5); R.push(estacao());
await leu(lida(1, "10:10", 520), lida(2, "10:10", 920)); await passa(5); R.push(estacao());""")
    def leitura(k, hora, pico):
        return rf"ESTM {k} · lido às {hora} .*?POA {pico} W/m² pico de hoje"
    assert re.search(leitura(1, "10:00", 500) + ".*?" + leitura(2, "10:00", 900), antes), antes
    assert re.search(leitura(1, "10:05", 510) + ".*?" + leitura(2, "10:00", 900), falhou), falhou
    assert "sem leitura hoje" not in falhou
    assert re.search(leitura(1, "10:10", 520) + ".*?" + leitura(2, "10:10", 920), voltou), voltou


def test_a_primeira_leitura_que_falha_nao_fica_piscando_a_cada_volta():
    lendo, caiu, relendo = _pagina("""
let solta; ETM = () => new Promise((r, x) => { solta = x; }); await abre(); R.push(estacao());
solta(new Error("rede")); await passa(0); R.push(estacao());
ETM = nunca; await passa(5); R.push([pedidos(), estacao()]);""")
    assert "Lendo a estação desta usina" in lendo
    assert "Não consegui ler a estação desta usina. rede Tentar de novo" in caiu
    assert relendo[0] == 2 and "Não consegui ler a estação desta usina." in relendo[1] and "Lendo a estação desta usina" not in relendo[1]


@pytest.mark.parametrize("fonte", ["nunca", "falha"], ids=["demora", "nao_responde"])
def test_de_um_dia_para_o_outro_o_pico_da_vespera_nao_e_o_de_hoje(fonte):
    """O relógio passa da meia-noite com a página aberta: a leitura de ontem deixa de ser a de hoje na hora, com a fonte
    respondendo ou não, e a curva da aba segue o dia novo."""
    noite, virou, manha = _pagina("""
await abre(); ETM = () => ({rows: [linha("2026-12-26 18:05", 987, {flags: [{t: "GHI > POA", tipo: "warn", sensor: "POA", info: "80%% do tempo"}]})]});
await passa(13 * 60); R.push(estacao()); ETM = %s; await passa(65); R.push([HOJE, estacao(), $("corpo").innerHTML]);
R[1].push(pedidos("/api/pg/etm/chart")); ETM = () => ({rows: [linha("2026-12-27 09:00", 300)]}); await passa(9 * 60); R.push([estacao(), $("corpo").innerHTML]);""" % fonte)
    assert "987 W/m² pico de hoje" in noite and "GHI > POA" in noite.replace("&gt;", ">")
    assert virou[0] == "2026-12-27" and "pico de hoje" not in virou[1] and "987" not in virou[1] and "GHI" not in virou[1]
    assert "Sem leitura da estação neste dia." in virou[1] and virou[3] == 0                      # nem pede a curva: já se sabe que hoje não leu
    assert "sem leitura hoje" in virou[1] and "A última leitura da estação na fonte é de 26/12 às 18:05." in virou[1] and "pausada" not in virou[1]
    assert 'data-etmh="ini" value="2026-12-27"' in virou[2]
    assert "300 W/m² pico de hoje" in manha[0] and "lido às 09:00" in manha[0] and 'data-etmh="fim" value="2026-12-27"' in manha[1] and "Irradiância do dia" in manha[1]


def test_a_tela_que_dormiu_escondida_nao_acorda_com_o_pico_da_vespera():
    dormindo, acordou, leu = _pagina("""
await abre(); document.hidden = true; await passa(22 * 60); R.push(pedidos());
ETM = nunca; document.hidden = false; (M_.OUVE.visibilitychange || []).forEach(f => f({})); await passa(0); R.push([HOJE, estacao(), pedidos()]);
(M_.OUVE.visibilitychange || []).forEach(f => f({})); await passa(0); R.push(PEDIDOS.filter(x => x === "/api/entrada/tempo-real").length);""")
    assert dormindo == 1                                                                         # escondida, a tela não pergunta nada
    assert acordou[0] == "2026-12-27" and "pico de hoje" not in acordou[1] and "sem leitura hoje" in acordou[1] and acordou[2] == 2
    assert leu == 2                                                                              # acabou de voltar: não repete a volta


def test_a_visao_geral_das_estacoes_acompanha_a_volta():
    abriu, volta, virou, caiu = _pagina("""
VG = "etm"; ETM = () => ({rows: [linha("2026-12-26 10:00", 700), linha("2026-12-26 10:00", 640, {usina: "Usina B", plant_id: "102"})]});
desenhar(); R.push([texto()]); await passa(0); R[0].push(texto());
ETM = () => ({rows: [linha("2026-12-26 10:05", 987)]}); await passa(5); R.push([pedidos(), texto()]);
ETM = falha; await passa(14 * 60 + 5); R.push([HOJE, texto()]);
const n = pedidos(); for (let k = 0; k < 20; k++) { desenhar(); await passa(0); } R.push(pedidos() - n);""")
    assert "Lendo as estações" in abriu[0] and "700 W/m²" in abriu[1] and "640 W/m²" in abriu[1]
    assert volta[0] == 2 and "987 W/m²" in volta[1] and "700 W/m²" not in volta[1] and "640 W/m²" in volta[1]     # a que não veio fica
    assert virou[0] == "2026-12-27" and "987" not in virou[1] and "640" not in virou[1]
    assert caiu == 0                                                                             # a que falhou espera a volta seguinte


def test_o_historico_de_varios_dias_usa_hoje_da_analise():
    """O pedaço de hoje saía de um pedido próprio, guardado para sempre: ficava na hora em que o período foi escolhido."""
    cinco, dez = _pagina("""
ROTAS["/api/pg/etm/chart"] = u => ({labels: ["09:00", "10:00"], poa: [111, 222], ghi: [101, 212]});
await abre(); ETMH.ini = "2026-12-25"; ETMH.fim = "2026-12-26"; desenhar(); await passa(0);
const y = () => CH[CH.length - 1].series.find(s => s.nome === "POA").y; R.push([y(), PEDIDOS.filter(x => x.includes("etm/chart"))]);
ETM = () => ({rows: [linha("2026-12-26 10:05", 987)]}); await passa(5); R.push(y());""")
    assert cinco[0] == [111, 222, 100, 700] and [p[-10:] for p in cinco[1]] == ["2026-12-25"]
    assert dez == [111, 222, 100, 987]


def test_a_calada_ha_dias_segue_com_o_sem_comunicacao_e_so_ele():
    com, sem, pausa = _pagina("""
const fl = [{t: "Sem comunicação", tipo: "crit", sensor: "COM", info: "última há 65 min"}, {t: "GHI zerado", tipo: "crit", sensor: "GHI", info: "pico 0 W/m²"}];
ETM = () => ({rows: [linha("2026-12-24 09:00", 555, {flags: fl})]}); await abre(); R.push(texto());
ETM = () => ({rows: [vazia]}); us[1].plant_id = "101"; await abre("Usina B"); await passa(0);
R.push([etmDe({}, vazia).velha, etmDe({}, vazia).flags]); R.push(etmDe({sunop_pausa: "domingo"}, linha("2026-12-24 09:00", 555, {flags: fl})));""")
    assert "ETM 1" in com and "COM · Sem comunicação" in com and "última há" not in com and "GHI zerado" not in com and "555" not in com
    assert "A última leitura da estação na fonte é de 24/12 às 09:00." in com
    assert sem == ["sem data", []]
    assert pausa["pausa"] is True and pausa["flags"] == [] and pausa["velha"] == "24/12 às 09:00"    # a pausa é nossa: sem alarme


def test_a_estacao_que_nunca_leu_nao_sai_sem_alarme():
    aba, = _pagina("ETM = () => ({rows: [vazia]}); await abre(); R.push(estacao());")
    assert "sem leitura hoje" in aba and "A fonte não trouxe leitura desta estação hoje." in aba
    assert "sem alarme" not in aba and "Nenhum sinal" not in aba and "sem data" not in aba


def test_a_os_e_o_excel_nao_levam_a_leitura_de_outro_dia():
    hoje, ontem, excel = _pagina("""
ROTAS["/os/_nexus/sessao"] = () => ({}); ROTAS["/api/sala/exportar"] = () => ({}); const obs = async () => { osDaEstacao(); await passa(0); return OS_ULTIMA.p.get("obs"); };
us[0].etm_alarmes = ["GHI zerado no mês"];
await abre(); ETM = () => ({rows: [linha("2026-12-26 10:05", 987, {flags: [{t: "POA zerado", tipo: "crit", sensor: "POA", info: "pico 0 W/m²"}]})]}); await passa(5); R.push(await obs());
const lido = {inv: {"Inversor 1": [[540, 10]]}};
D.potd = {usina: usinas()[0].u, dias: {"2026-12-26": lido, "2026-12-25": lido}, irr: {}, sem: ""};
POT.fim = "2026-12-26"; await exportar("pot"); POT.fim = "2026-12-25"; await exportar("pot");
ETM = falha; await passa(14 * 60); R.push(await obs()); R.push(CORPOS.filter(c => c[0] === "/api/sala/exportar").map(c => c[1].abas.map(a => a.nome)));""")
    assert hoje == "Estação meteorológica com anomalia (POA: POA zerado (pico 0 W/m²)), verificar"
    assert ontem == "Estação meteorológica com anomalia (GHI zerado no mês), verificar"          # sem leitura hoje: os sinais do mês
    assert excel == [["Potência (kW)", "Irradiação (W por m²)"], ["Potência (kW)"]]              # a irradiância de hoje não sai no arquivo de ontem
