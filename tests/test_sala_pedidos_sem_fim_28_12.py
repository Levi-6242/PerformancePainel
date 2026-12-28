# -*- coding: utf-8 -*-
"""Pedidos sem fim na lista Ocorrências da Sala (28/12/2026). Com a fonte fora, a linha aberta de uma usina pedia a leitura
dela 61 vezes por minuto: a falha redesenhava a lista e o desenho pedia outra vez. Fechado esse laço, ainda sobravam o mouse,
que pedia a mesma usina em cada linha dela em que parava (60 por minuto), e as leituras que o desenho pede e cuja falha
redesenha (as paradas desconsideradas, os vínculos das OS e o gráfico guardado), de minuto em minuto com o servidor sem
responder.

A regra que se cobra: a leitura que falhou só é pedida de novo na volta da tela (5 min) ou no "Tentar de novo",
  e a linha diz que
não conseguiu ler. Os casos rodam a PÁGINA inteira no node,
  no navegador e no relógio de mentira da estação que acompanha a volta
(a Sala abre às 10:00 de 26/12/2026), e contam os pedidos de cada minuto."""
import pytest

from test_sala_estacao_acompanha_a_volta_27_12 import NODE, _pagina as _abre_a_pagina

pytestmark = pytest.mark.skipif(not NODE, reason="node ausente")

# Uma usina com 20 strings paradas, uma por dia (cada uma é uma linha; a de cima é a de hoje), e um tracker. `poe(fonte)`
# escolhe a fonte dela; PL, CS e CT são o que a fonte responde à leitura da usina, à curva por string e à curva dos trackers;
# GUARDA, ao que é do servidor.
TELA = r"""
const demora = (s, f) => () => new Promise((r, x) => setTimeout(() => { try { r(f()); } catch (e) { x(e); } }, s * 1000));
const EP = (n, k) => { const d = "2026-12-" + String(26 - k).padStart(2, "0");
  return {chave: "s" + k, fonte: "pv", plant_id: "101", cliente: "", usina: "Usina A", inversor: n, string: "PV2",
  inicio: d + " 08:00", fim: "", d0: d, d1: "2026-12-26", dias: 1 + k, h_sol: 5, perda_kwh: 10, flags: [], estado: "em_aberto"};
    };
const PARADO = {chave: "t1", fonte: "pv", plant_id: "101", cliente: "", usina: "Usina A", tracker: "TRK1",
  inicio: "2026-12-26 07:00", fim: "", h_sol: 10, desvio_pico: 31, perda_kwh: 12,
  cronico: false, visto_ate: "2026-12-26", sem_com_desde: null, estado: "em_aberto", flags: [], dias: [["2026-12-26", "07:00",
    "18:00", 10, 12, "sim"]]};
const INVS = Array.from({length: 20}, (_, k) => "Inversor 1." + (k + 1));
const PAC = {mes: "2026-12", meses: ["2026-12"], gerado_em: "2026-12-26 09:50", regua_ocorr: "nova", periodo: ["2026-12-01",
  "2026-12-26"], strings: {episodios: INVS.map(EP), rows: []},
  trackers: {rows: [PARADO], sem_comunicacao: [], frota_parada: []}, strings_os: [], trackers_os: []};
const PLANTA = () => ({inversores: INVS.map((nome, k) => ({id: k + 1, nome, active_power: 10, eday: 100, str_esp: 2,
  strings_ativas: 1, diferenca: -1,
  strings: [{id: "PV1", corrente: 8, status: "ativa"}, {id: "PV2", corrente: 0, status: "sem_corrente"}]}))});
const CURVA = () => ({inversores: INVS.map((nome, k) => ({id: k + 1, nome, curva: {"String 1": {x: ["07:00", "08:00"], y: [5,
  8]}, "String 2": {x: ["07:00", "08:00"], y: [5, 0]}}, strings: []}))});
const ANGULO = () => ({trackers: [{id: "TRK1", status: "parado", x: ["2026-12-26 07:00", "2026-12-26 08:00"], y: [12, 12]}],
  alvo: {x: ["2026-12-26 07:00", "2026-12-26 08:00"], y: [40, 35]}});
let PL = falha, CS = CURVA, CT = ANGULO, GUARDA = () => ({ok: true});
// as rotas da usina: a leitura, a curva dos trackers e a curva por string
let FONTE = "pg", USINA_A = "", ANG = "", LE = "";
async function poe(sk) { const g = Object.keys(SKEY).find(x => SKEY[x] === sk); FONTE = sk; USINA_A = PLANT[sk] + "101";
  ANG = EPT[sk] + "/101/chart"; LE = "/api/" + sk + "/curva/101";
  ROTAS["/api/entrada/tempo-real"] = () => ({ttl_s: 300, cache_ts: "10:00:00", grupos: [{fonte_id: g, usinas: us}]});
  ROTAS["/api/painel/falhas?mes=2026-12"] = () => PAC; ROTAS["/api/sala/chamados-trk/todas"] = () => ({ok: true,
    chamados_ok: true, por_usina: {}, chamados: {}});
  ["/api/painel/falhas/desconsideradas", "/api/painel/falhas/vinculos",
    "/api/sala/provas"].forEach(r => { ROTAS[r] = () => GUARDA(); });
  ROTAS[USINA_A] = () => PL(); ROTAS[ANG] = () => CT(); ROTAS[LE] = () => CS();
    ROTAS[EPT[sk] + "/101"] = () => ({tem_trackers: false, trackers: []});
  await ligar(false); SEL = {g: null, u: null}; VG = "oc"; desenhar(); await passa(0); }
const linhas_ = () => feedTodas(D).filter(i => i.o.ss.length),
  aTrk = () => feedTodas(D).find(i => i.o.ts.length && !i.o.ss.length);
const clique = async (sel,
  dados) => { M_.OUVE.click.forEach(f => f({target: {closest: x => x === sel ? {dataset: dados} : null}, preventDefault() {}}));
  await passa(0); };
const abreLinha = it => clique(".fd[data-fd]", {fd: it.fk});
// o mouse para na linha
const mouse = async (it,
  min) => { M_.OUVE.mouseover.forEach(f => f({target: {closest: x => x.includes("data-fd") ? {dataset: {fd: it.fk}} : null}}));
  await passa(min); };
const aberta = () => { const m = /<div class="ocx">([\s\S]*?)<\/div><\/div>/.exec($("corpo").innerHTML);
  return m ? m[1].replace(/<svg[\s\S]*?<\/svg>/g, "[gráfico]").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim() : ""; };
const denovo = async () => { const m = /data-ocnovo="([^"]*)"/.exec($("corpo").innerHTML);
  if (!m) throw new Error("a linha não tem o Tentar de novo"); await clique("[data-ocnovo]", {ocnovo: m[1]}); };
const minutos = async (k, ...rotas) => { const o = rotas.map(() => []); for (let i = 0; i < k;
  i++) { const a = rotas.map(pedidos); await passa(1); rotas.forEach((r, j) => o[j].push(pedidos(r) - a[j])); } return o; };
"""
# de que jeito a fonte deixa de responder: erro na hora, erro 35 s depois, e nada (a tela desiste sozinha, em 90 s)
RUIM = {"falha": "falha", "demora_e_falha": "demora(35, falha)", "nao_responde": "nunca"}
NAO_LEU = "Não consegui ler a usina agora: "


def _pagina(caso):
    return _abre_a_pagina(TELA + caso)


# ── a linha aberta ──────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("ruim", list(RUIM))
def test_a_linha_aberta_da_usina_que_nao_responde_pede_uma_vez_por_volta(ruim):
    """Cada tentativa são dois pedidos (o segundo 1,5 s depois do primeiro falhar). Em 21 minutos há quatro voltas da tela: a
    tentativa de quando a linha abriu e uma por volta. Antes de 28/12 a linha não tentava nunca mais; até 27/12, eram 61 por
    minuto."""
    abriu, texto, resto = _pagina("""
await poe("pg"); PL = %s; const n = pedidos(USINA_A); await abreLinha(linhas_()[0]); await passa(4);
  R.push(pedidos(USINA_A) - n); R.push(aberta());
R.push((await minutos(17, USINA_A))[0]);""" % RUIM[ruim])
    assert abriu == 2 and texto.startswith(NAO_LEU) and texto.endswith("Tentar de novo")
    assert max(resto) <= 2 and 7 <= sum(resto) <= 8, resto            # às 10:20 a segunda da última volta pode estar por sair


def test_a_usina_que_responde_vazia_nao_e_pedida_de_novo():
    minutos, texto = _pagina("""
await poe("pg"); PL = () => ({inversores: []}); await abreLinha(linhas_()[0]); await passa(0);
  R.push(PEDIDOS.filter(x => x === USINA_A).length); R.push(aberta());
const n = PEDIDOS.filter(x => x === USINA_A).length; await passa(21); R[0] = [R[0],
  PEDIDOS.filter(x => x === USINA_A).length - n]; R[1] = aberta();""")
    assert minutos == [1, 0] and "este inversor não está na leitura de agora da usina" in texto


@pytest.mark.parametrize("ruim", list(RUIM) + ["vazia"])
@pytest.mark.parametrize("curva", ["das_strings", "dos_trackers"])
def test_a_curva_que_nao_vem_e_pedida_uma_vez_e_a_linha_diz(curva, ruim):
    """A curva do dia não é pedida de novo nem na volta (o dia passado gasta a cota da fonte): quem pede outra vez é o botão,
    que só aparece quando a leitura falhou, e a resposta vazia já é a resposta. O pedido que passa dos 90 s vai uma segunda vez,
    e só uma (`pedirCurva`, 30/11/2026)."""
    strings = curva == "das_strings"
    pedidos, texto = _pagina("""
await poe("pg"); PL = PLANTA; %s = %s; const it = %s; await abreLinha(it); await passa(21); R.push(pedidos(%s));
  R.push(aberta());"""
                             % (("CS", RUIM.get(ruim, "() => ({})"), "linhas_()[0]", "LE") if strings
                                else ("CT", RUIM.get(ruim, "() => ({})"), "aTrk()", "ANG")))
    assert pedidos == (2 if strings and ruim == "nao_responde" else 1)
    assert ("Tentar de novo" in texto) is (ruim != "vazia"), texto
    diz = "Inversor 1." if strings else "Sem a curva dos trackers em 26/12"
    assert ("a fonte não trouxe curva por string neste dia" if strings and ruim == "vazia" else diz) in texto


# ── o mouse ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("fonte", ["pg", "pv", "sunop"])
def test_o_mouse_que_passa_pelas_linhas_nao_pede_de_novo_a_usina_que_falhou(fonte):
    """20 linhas da mesma usina num minuto, com a fonte fora: eram 40 pedidos da usina (20 na API PV, que não tenta duas vezes)
    e 20 dos trackers dela, em toda fonte, a SunOp entre elas."""
    n, total = _pagina("""
await poe("%s"); const L = linhas_(); for (let k = 0; k < 20; k++) await mouse(L[k], .05); R.push(L.length);
  R.push([pedidos(USINA_A), PEDIDOS.filter(x => x === EPT[FONTE] + "/101").length]);""" % fonte)
    assert n == 20 and total == [1 if fonte == "pv" else 2, 1]


def test_o_mouse_volta_a_pedir_uma_vez_depois_da_volta_e_prepara_a_curva_da_que_foi_lida():
    antes, depois, curva = _pagina("""
await poe("pg"); const L = linhas_(); await mouse(L[0], .1); await mouse(L[1], .1); R.push(pedidos(USINA_A)); await passa(5);
for (let k = 2; k < 8; k++) await mouse(L[k], .1); R.push(pedidos(USINA_A)); await passa(5); PL = PLANTA; await mouse(L[8], .1);
  R.push([pedidos(USINA_A), pedidos(LE)]);""")
    assert antes == 2 and depois == 4 and curva == [5, 1]


# ── a volta e o "Tentar de novo" ────────────────────────────────────────────────────────────────────────────────────────
def test_a_fonte_com_cota_so_tenta_de_novo_no_botao():
    """A regra que a usina aberta já segue (`releAberta`): na SunOp e na SolarEdge a volta não gasta a cota sozinha."""
    voltas, texto, botao = _pagina("""
await poe("sunop"); await abreLinha(linhas_()[0]); await passa(.1);
R.push((await minutos(21, USINA_A))[0]); R.push(aberta());
const a = pedidos(USINA_A); await denovo(); await passa(4); R.push(pedidos(USINA_A) - a);""")
    assert sum(voltas) == 0 and texto.startswith(NAO_LEU) and botao == 2


def test_o_tentar_de_novo_le_a_usina_e_a_linha_mostra_o_grafico():
    caiu, lendo, abriu, mais = _pagina("""
await poe("pg"); await abreLinha(linhas_()[0]); await passa(1); R.push(aberta()); PL = demora(3, PLANTA);
  const a = pedidos(USINA_A);
await denovo(); R.push(aberta()); await passa(.2); R.push(aberta()); await passa(21); R.push(pedidos(USINA_A) - a);""")
    assert caiu == NAO_LEU + "rede Tentar de novo" and lendo == "Lendo a usina…"
    assert "curva das strings em 26/12" in abriu and "[gráfico]" in abriu and mais == 1


@pytest.mark.parametrize("curva", ["das_strings", "dos_trackers"])
def test_o_tentar_de_novo_da_curva_pede_so_ela(curva):
    strings = curva == "das_strings"
    caiu, abriu, conta = _pagina("""
await poe("pg"); PL = PLANTA; const boa = %s; %s = falha; await abreLinha(%s); await passa(1); R.push(aberta()); %s = boa;
  const rota = %s, a = [pedidos(rota), PEDIDOS.filter(x => x === USINA_A).length];
await denovo(); await passa(.1); R.push(aberta()); R.push([pedidos(rota) - a[0],
  PEDIDOS.filter(x => x === USINA_A).length - a[1]]);"""
                                 % (("CS", "CS", "linhas_()[0]", "CS", "LE") if strings
                                    else ("CT", "CT", "aTrk()", "CT", "ANG")))
    assert "Tentar de novo" in caiu and "[gráfico]" in abriu and "Tentar de novo" not in abriu and conta == [1, 0]


def test_com_a_fonte_pausada_a_linha_diz_a_pausa_e_nao_oferece_o_botao():
    """Repetir devolveria a mesma cópia: é o texto da aba Strings da usina na pausa."""
    texto, voltas = _pagina("""
us.forEach(u => Object.assign(u, {status: "sem_comm", causa: "SunOp pausada (domingo)",
  fonte_pausada: "SunOp pausada (domingo)"}));
await poe("sunop"); await abreLinha(linhas_()[0]);
await passa(.1); R.push(aberta()); R.push((await minutos(21, USINA_A))[0]);""")
    assert texto == "Sem leitura nova da fonte · SunOp pausada (domingo)." and sum(voltas) == 0


# ── o que é do servidor e o desenho pede ────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("ruim", list(RUIM))
def test_desconsideradas_vinculos_e_grafico_guardado_uma_vez_por_volta(ruim):
    """Cada uma esperava 1 minuto depois da falha, e a falha de uma redesenhava e pedia as outras: com o servidor sem responder
    eram de 11 a 17 pedidos de cada em 21 minutos, justo quando ele menos aguenta."""
    n = _pagina("""
GUARDA = %s; await poe("pg"); R.push((await minutos(21, "/api/painel/falhas/desconsideradas", "/api/painel/falhas/vinculos",
  "/api/sala/provas")).map(l => l.reduce((a, b) => a + b, 0)));""" % RUIM[ruim])[0]
    assert all(3 <= x <= 5 for x in n), n                             # as quatro voltas, e a abertura quando cai na conta


def test_a_leitura_que_chega_nao_para_a_lista():
    """O outro lado: com tudo respondendo, a linha aberta lê a usina uma vez, a curva uma vez, e a volta não refaz nada
    disso."""
    texto, n = _pagina("""
PL = PLANTA; await poe("pg"); await abreLinha(linhas_()[0]); await passa(21); R.push(aberta());
  R.push([pedidos(USINA_A), pedidos(LE)]);""")
    assert "[gráfico]" in texto and n == [1, 1]
