# -*- coding: utf-8 -*-
"""A curva da caixa de junção na tela da Sala (28/12/2026). A usina de String Box responde a curva da usina INTEIRA, e o
inversor cuja caixa não mandou leitura vem à parte, com o motivo. Na tela sobravam três pontas:
- com uma caixa só respondendo, a curva dela aparecia em todos os outros inversores, como se fosse a deles;
- a caixa que falhou de passagem só tinha o "Tentar de novo" na aba Strings: na linha aberta das Ocorrências e na Corrente das
  strings, o inversor ficava sem curva até recarregar a página;
- a curva de HOJE que veio vazia de manhã (caixa ainda sem corrente) não podia ser pedida de novo à tarde.
E a curva que parou às 09:28, porque a consulta de agora falhou, não dizia que parou ali.
Os casos rodam a PÁGINA inteira no node, no navegador de mentira de 27/12: a Sala abre às 10:00 de 26/12/2026."""
import json
import os
import subprocess

import pytest

from test_sala_estacao_acompanha_a_volta_27_12 import NODE, _pagina as _abre_a_pagina

pytestmark = pytest.mark.skipif(not NODE, reason="node ausente")

# Uma usina com três inversores e uma string parada no 2.2 (a linha das Ocorrências). `poe(fonte)` escolhe a fonte dela; CS é o
# que a fonte responde à curva por string.
TELA = r"""
const NOMES = [1, 2, 3].map(k => "Inversor 2." + k), ONTEM = "2026-12-25";
const curva = k => ({id: k, nome: "Inversor 2." + k, strings: [], curva: {"ST 01": {x: ["07:00", "08:00"], y: [k, k + 5]}}});
const semCaixa = (k, caixa) => ({id: k, nome: "Inversor 2." + k, caixa, caixa_desde: "06:10"});
const todas = () => ({unidade: "corrente", inversores: [1, 2, 3].map(curva)});
const nenhuma = caixa => () => ({unidade: "corrente", inversores: [], faltando: [1, 2, 3].map(k => semCaixa(k, caixa))});
const EP = {chave: "s1", fonte: "pv", plant_id: "201", cliente: "", usina: "Usina A", inversor: "Inversor 2.2", string: "ST 01",
  inicio: "2026-12-26 08:00", fim: "", d0: "2026-12-26", d1: "2026-12-26", dias: 1, h_sol: 5, perda_kwh: 10, flags: [],
  estado: "em_aberto"};
const PAC = {mes: "2026-12", meses: ["2026-12"], gerado_em: "2026-12-26 09:50", regua_ocorr: "nova",
  periodo: ["2026-12-01", "2026-12-26"], strings: {episodios: [EP], rows: []}, strings_os: [], trackers_os: [],
  trackers: {rows: [], sem_comunicacao: [], frota_parada: []}};
let CS = todas, CURVA_ = "";
async function poe(g, nomes) { const sk = SKEY[g]; CURVA_ = sk === "pv" ? "/api/spv/usina/201" : "/api/" + sk + "/curva/201";
  ROTAS["/api/entrada/tempo-real"] = () => ({ttl_s: 300, cache_ts: "10:00:00",
    grupos: [{fonte_id: g, usinas: [{usina: "Usina A", plant_id: "201", status: "ok"}]}]});
  ROTAS["/api/painel/falhas?mes=2026-12"] = () => PAC;
  ["/api/painel/falhas/desconsideradas", "/api/painel/falhas/vinculos", "/api/sala/provas"].forEach(r => {
    ROTAS[r] = () => ({ok: true}); });
  ROTAS[PLANT[sk] + "201"] = () => ({inversores: (nomes || NOMES).map((nome, k) => ({id: k + 1, nome, active_power: 100,
    eday: 100, str_esp: 1, strings_ativas: 1, diferenca: 0,
    strings: [{id: "PV1", corrente: 6, status: "ativa"}]}))});
  ROTAS[CURVA_] = () => CS();
  await ligar(false); }
const clique = async (sel, dados) => { const alvo = {closest: x => x === sel ? {dataset: dados} : null};
  M_.OUVE.click.forEach(f => f({target: alvo, preventDefault() {}})); await passa(1); };
const abreCurvas = async (dia, g) => { abrirUsina(g || "thopen-pv", "Usina A"); ABA = "str"; DIA = dia || null;
  NOMES.forEach(n => GRAF.add("Usina A|" + n)); desenhar(); await passa(1); };
// o que se lê de cada inversor no lugar da curva, os gráficos desenhados (as strings e os valores) e quem tem o botão
const vistos = () => [...$("corpo").innerHTML.matchAll(/<div class="gi"><p>([\s\S]*?)<\/p>/g)].map(m => m[1]
  .replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim());
const graficos = () => CH.map(c => c.series.map(s => [s.nome, s.y]));
const botoes = a => [...$("corpo").innerHTML.matchAll(new RegExp("data-" + a + '="([^"]*)"', "g"))].map(m => m[1]);
"""
POR_QUE_NAO = {"sem_leitura": "não mandou leitura válida à API PV neste dia", "congelada": "repete a mesma leitura desde 06:10",
               "sem_corrente": "nenhuma string deste inversor passou de 1 A",
               "fora": "a API PV não respondeu com a leitura das caixas de junção", "cota": "na reserva até a meia-noite"}
CURVA_DO = {k: [["ST 01", [k, k + 5]]] for k in (1, 2, 3)}                    # o gráfico de cada inversor, com o valor só dele


def _pagina(caso):
    return _abre_a_pagina(TELA + caso)


# ── a curva de um inversor é só dele ───────────────────────────────────────────────────────────────────────────────────
def test_a_curva_da_unica_caixa_que_respondeu_nao_aparece_nos_outros_inversores():
    graficos, vistos, pedidos = _pagina("""
await poe("thopen-pv"); CS = () => ({unidade: "corrente", inversores: [curva(1)],
  faltando: [semCaixa(2, "sem_leitura"), semCaixa(3, "sem_corrente")]});
await abreCurvas(ONTEM); R.push(graficos(), vistos(), pedidos(CURVA_));""")
    assert graficos == [CURVA_DO[1]], "a curva do 2.1 foi para o inversor sem leitura"
    assert len(vistos) == 2 and POR_QUE_NAO["sem_leitura"] in vistos[0] and POR_QUE_NAO["sem_corrente"] in vistos[1]
    assert pedidos == 1                                                              # a resposta da usina inteira serve às três


@pytest.mark.parametrize("fonte, nomes", [("greenyellow", None), ("thopen-pv", '["Inversor 2.1"]')],
                         ids=["um_inversor_por_pedido", "usina_de_um_inversor"])
def test_quando_so_podia_vir_um_a_curva_dele_vale_mesmo_com_outro_nome(fonte, nomes):
    """A fonte que responde um inversor por vez, ou a usina de um só, às vezes o chama por outro nome."""
    curva = _pagina(f"""
await poe("{fonte}", {nomes or "null"});
CS = () => ({{unidade: "corrente", inversores: [{{...curva(1), id: 99, nome: "INV A"}}]}});
abrirUsina("{fonte}", "Usina A"); ABA = "str"; DIA = ONTEM; GRAF.add("Usina A|Inversor 2.1"); desenhar(); await passa(1);
R.push(graficos());""")[0]
    assert curva == [CURVA_DO[1]]


@pytest.mark.parametrize("codigo, unidade", [("corrente", "A"), ("potencia", "W")])
def test_o_grafico_diz_a_unidade_e_nao_o_codigo_da_fonte(codigo, unidade):
    """O eixo e a dica do mouse saíam "8,0 corrente"; a reserva em potência (PV Plataforma), em W, "310,0 potencia"."""
    escritas = _pagina(f"""
await poe("thopen-pv"); CS = () => ({{...todas(), unidade: "{codigo}"}});
await abreCurvas(ONTEM); R.push(CH.map(c => c.un));""")[0]
    assert escritas == [unidade] * 3


def test_a_tela_das_falhas_tambem_escreve_a_unidade():
    """A tela de Strings e trackers, que a Sala embute, lê a mesma resposta."""
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plataforma", "templates")
    tela = open(os.path.join(pasta, "strings_trackers.html"), encoding="utf-8").read()
    i = tela.index("async function lerCurva(o, dia) {")
    js = tela[i:tela.index("\nasync function lerTrk(", i)] + """
const CURVAS = {}, INVS = {}, US = {k: {g: "x", pid: "1"}}, SKEY = {x: "pv"}, PLANT = {}, R = [];
const ehApiPv = () => true, norm = s => s, minuto = h => h, corpo = () => {};
let U; const curva = {"ST 01": {x: ["08:00"], y: [5]}};
const pega = async () => ({unidade: U, inversores: [{id: 1, nome: "Inversor 1", curva}]});
(async () => { for (U of ["corrente", "potencia"]) { await lerCurva({k: "k", inv: "Inversor 1"}, U); }
  console.log(JSON.stringify(Object.values(CURVAS).map(c => c.un))); })();"""
    r = subprocess.run([NODE, "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == ["A", "W"]


# ── a que falhou de passagem se pede de novo ali mesmo ─────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("caixa", ["fora", "cota"])
def test_a_linha_aberta_das_ocorrencias_tem_o_tentar_de_novo_da_caixa(caixa):
    antes, botao, depois, pedidos = _pagina(f"""
await poe("thopen-pv"); CS = nenhuma("{caixa}"); SEL = {{g: null, u: null}}; VG = "oc"; desenhar(); await passa(0);
await clique(".fd[data-fd]", {{fd: feedTodas(D)[0].fk}}); R.push(vistos()[0], botoes("ocnovo"));
CS = todas; const n = pedidos(CURVA_); await clique("[data-ocnovo]", {{ocnovo: botoes("ocnovo")[0]}});
R.push(graficos(), pedidos(CURVA_) - n);""")
    assert "a fonte não trouxe curva por string neste dia" in antes and botao == ["Usina A|Inversor 2.2|2026-12-26"]
    assert depois == [CURVA_DO[2]] and pedidos == 1


@pytest.mark.parametrize("ruim", ['nenhuma("fora")', "falha"], ids=["a_caixa", "a_leitura"])
def test_a_corrente_das_strings_tem_o_tentar_de_novo(ruim):
    antes, botao, depois = _pagina(f"""
await poe("thopen-pv"); CS = {ruim}; abrirUsina("thopen-pv", "Usina A"); ABA = "pot"; PV = "str"; desenhar(); await passa(1);
R.push(graficos(), botoes("curvanovo"));
CS = todas; await clique("[data-curvanovo]", {{curvanovo: botoes("curvanovo")[0]}}); R.push(graficos());""")
    assert antes == [] and botao == [f"Usina A|Inversor 2.{k}|2026-12-26" for k in (1, 2, 3)]
    assert depois == [CURVA_DO[k] for k in (1, 2, 3)]                      # a resposta da usina inteira serve às três


VELHA = "CS = () => ({...todas(), inversores: [1, 2, 3].map(k => ({...curva(k), caixa_velha: '%s'}))});"
PAROU = {"fora": "A curva vai só até as 08:00: a API PV não respondeu de novo agora.",
         "cota": "A curva vai só até as 08:00: a cota de consultas da API PV está na reserva até a meia-noite."}


@pytest.mark.parametrize("motivo", list(PAROU))
@pytest.mark.parametrize("abre, botao", [
    ("await abreCurvas();", "curvanovo"),
    ('abrirUsina("thopen-pv", "Usina A"); ABA = "pot"; PV = "str"; desenhar(); await passa(1);', "curvanovo"),
    ('SEL = {g: null, u: null}; VG = "oc"; desenhar(); await passa(0); await clique(".fd[data-fd]", {fd: feedTodas(D)[0].fk});',
     "ocnovo")], ids=["strings", "corrente_das_strings", "ocorrencias"])
def test_a_curva_que_parou_na_leitura_de_mais_cedo_diz_que_parou_ali(abre, botao, motivo):
    """A consulta de agora falhou e a curva é a da cópia: sem dizer, parecia que as strings pararam àquela hora."""
    antes, texto, botoes, depois, texto2 = _pagina(f"""
await poe("thopen-pv"); {VELHA % motivo} {abre} R.push(graficos(), texto(), botoes("{botao}"));
CS = todas; await clique("[data-{botao}]", {{{botao}: botoes("{botao}")[0]}}); R.push(graficos(), texto());""")
    assert CURVA_DO[2] in antes and texto.count(PAROU[motivo]) == len(antes) == len(botoes)
    assert depois == antes and "A curva vai só até" not in texto2


@pytest.mark.parametrize("motivo, tem", [("erro_rede", True), ("cota_api", True), ("http_503", True), ("http_400", False),
                                         ("sem_dados_api", False)])
def test_o_dia_passado_que_a_fonte_nao_respondeu_tem_o_tentar_de_novo(motivo, tem):
    """Com a usina inteira sem curva, o servidor manda o motivo da API PV, e não o de cada caixa."""
    vistos, botoes = _pagina(f"""
await poe("thopen-pv"); CS = () => ({{unidade: "corrente", inversores: [], motivo_api: "{motivo}", motivo: "sem_token",
  faltando: [1, 2, 3].map(k => ({{id: k, nome: "Inversor 2." + k, motivo: "sem_token"}}))}});
await abreCurvas(ONTEM); R.push(vistos(), botoes("curvanovo"));""")
    assert len(vistos) == 3 and "API PV" in vistos[0] and len(botoes) == (3 if tem else 0)


def test_a_reserva_que_respondeu_sem_curva_nao_passa_pela_api_pv_que_falhou():
    visto = _pagina("""
await poe("thopen-pv"); CS = () => ({unidade: "corrente", inversores: [curva(1), curva(2)], motivo_api: "http_503",
  faltando: [{...semCaixa(3, "sem_leitura"), motivo: "sem_curva_na_fonte"}]});
await abreCurvas(ONTEM); R.push(vistos(), botoes("curvanovo"));""")
    assert "API PV: respondeu HTTP 503; a reserva em potência (PV Plataforma) respondeu sem curva deste inversor" in visto[0][0]
    assert visto[1] == ["Usina A|Inversor 2.3|2026-12-25"]


# ── a de hoje muda ao longo do dia; a de ontem, não ────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("caixa", list(POR_QUE_NAO))
def test_a_curva_de_hoje_que_veio_vazia_pode_ser_pedida_de_novo(caixa):
    cedo, botao, tarde, ontem, botao_ontem = _pagina(f"""
await poe("thopen-pv"); CS = nenhuma("{caixa}"); await abreCurvas(); R.push(vistos()[1], botoes("curvanovo")[1]);
CS = todas; await clique("[data-curvanovo]", {{curvanovo: botoes("curvanovo")[1]}}); R.push(graficos());
CS = nenhuma("{caixa}"); await abreCurvas(ONTEM); R.push(vistos()[1], botoes("curvanovo"));""")
    assert POR_QUE_NAO[caixa] in cedo and botao == "Usina A|Inversor 2.2|2026-12-26"
    assert CURVA_DO[2] in tarde
    assert POR_QUE_NAO[caixa] in ontem
    assert len(botao_ontem) == (3 if caixa in ("fora", "cota") else 0), "o dia fechado que foi lido responde sempre o mesmo"
