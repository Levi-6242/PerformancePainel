# -*- coding: utf-8 -*-
"""As strings que falham não escondem mais a Potência nem o Abaixo dos demais (28/12/2026). Os dois têm leitura própria (a rota
da potência e o Nexus), mas a tela tinha a lista das abas que NÃO esperavam as strings, e quem não estava nela nascia presa:
com a fonte das strings fora, as duas diziam "Não consegui ler esta usina". Só a Strings e a Conferir fontes esperam agora. Os
casos rodam a PÁGINA inteira no node, no navegador de mentira de 27/12: a Sala abre às 10:00 de sábado, 26/12/2026."""
import pytest

from test_sala_estacao_acompanha_a_volta_27_12 import NODE, _pagina as _abre_a_pagina
from test_sala_trackers_sem_as_strings_27_12 import ERRO, LOGGER, PAUSA, TELA

pytestmark = pytest.mark.skipif(not NODE, reason="node ausente")

# o que as outras abas leem: a potência do dia, o Abaixo dos demais (do Nexus) e o pacote de falhas do mês, com uma parada
LEITURAS = r"""
const POT_OK = u => ({grandeza: "Potência ativa", dias: [{dia: /ini=([\d-]+)/.exec(u)[1], situacao: "ok", inversores: [
  {nome: "Inversor 1.1", pontos: [[540, 80], [600, 95]]}, {nome: "Inversor 1.2", pontos: [[540, 82], [600, 97]]}]}]});
let POTENCIA = POT_OK; ROTAS["/api/relatorio/potencia-ativa"] = u => POTENCIA(u);
const baixo = usina => ({fim: "2026-12-25", linhas: [{usina, inversor: "Inversor 1.2", n: 4, n_sem: 3, pior: .52, media: .6,
  ultimo: "2026-12-24", base: "", dias: [["2026-12-24", .52, "sem", 0, ""]]}]});
ROTAS["/t/performance/sala-de-controle/abaixo"] = () => baixo("Usina A");
const ep = {usina: "Usina A", inversor: "Inversor 1.1", string: "String 3", inicio: "2026-12-24 10:00", d0: "2026-12-24",
  d1: "2026-12-26", fim: "", dias: 3, h_sol: 20, perda_kwh: 12, estado: "em_aberto", cliente: "Thopen", fonte: "pg",
  plant_id: 101, flags: []};
const PACOTE = {gerado_em: "2026-12-26 09:50", regua_ocorr: "nova", periodo: ["2026-12-01", "2026-12-26"], meses: ["2026-12"],
  strings: {rows: [{dia: "2026-12-26", usina: "Usina A", inversor: "Inversor 1.1", qtd: 1, strings: "String 3", dur_h: 3,
    perda_kwh: 4, cliente: "Thopen", fonte: "pg", plant_id: 101, flags: []}], episodios: [ep]}, strings_os: [],
  trackers: {rows: [], sem_comunicacao: [], frota_parada: []}, trackers_os: [], disponibilidade: {oss: []}};
ROTAS["/api/painel/falhas?mes="] = () => PACOTE; ROTAS["/api/sala/provas"] = () => ({ok: true, p: {"101": []}});
const boa = () => ({inversores: [{nome: "Inversor 1.1", id: 1, strings: [
  {id: "String 3", corrente: 0, status: "sem_corrente"}]}]});
const chega = async () => { await passa(5); await lerAbaixo(); };      // o pacote de falhas e o Abaixo dos demais, lidos
const ver = async (a, pv) => { PV = pv || "usina"; return vai(a); };
const botoes = () => ($("corpo").innerHTML.match(/data-denovo="1"/g) || []).length;
const potencias = () => pedidos("/api/relatorio/potencia-ativa");
"""
FORA = "A API PV deixou de listar esta usina · última leitura em 11/12 17:20"
SEM_NOVA, SEM_INV = "Sem leitura nova da fonte · ", "Não consegui ler os inversores desta usina."


def _pagina(caso):
    return _abre_a_pagina(TELA + LEITURAS + caso)


def _tem_a_potencia(aba):
    return (aba.startswith("Potência ativa da usina") and "(hoje) lido às" in aba and "[svg]" in aba
            and "Não consegui" not in aba)


def _tem_o_abaixo(aba):
    return aba.startswith("Inversores desta usina com 70% ou menos") and "Inversor 1.2 3 1 52% 24/12 nenhuma" in aba


@pytest.mark.parametrize("strings", ["falha", "nunca"], ids=["falhou", "ainda_lendo"])
@pytest.mark.parametrize("hora", ["", "await passa(12 * 60);"], ids=["de_dia", "de_noite"])
def test_a_aba_que_nao_usa_as_strings_mostra_o_conteudo_dela(strings, hora):
    antes, abaixo, potencia, depois, ocorrencias = _pagina("""
STR = %s; await chega(); %s await abre(); await passa(1); R.push(potencias());
R.push(await ver("bx")); R.push(await ver("pot"));
for (let k = 0; k < 20; k++) await ver(k %% 2 ? "pot" : "bx"); R.push([potencias(), pedidos("/api/pg/plant/")]);
R.push(await ver("oc"));""" % (strings, hora))
    assert _tem_o_abaixo(abaixo), abaixo[:200]
    assert _tem_a_potencia(potencia), potencia[:200]
    assert "1 ocorrência · 1 em aberto" in ocorrencias
    assert antes == 0 and depois == [1, 2 if strings == "falha" else 1]           # a potência só ao abrir a aba dela, e uma vez


def test_so_a_aba_strings_espera_as_strings():
    """Os nomes saem da barra da própria página: a aba nova que voltar a nascer presa cai aqui."""
    abas = _pagina("""
await chega(); await abre(); await passa(1);
const ids = [...$("corpo").innerHTML.matchAll(/data-aba="([^"]+)"/g)].map(x => x[1]);
for (const a of ids) R.push([a, await ver(a), ABA]);""")
    assert len(abas) >= 9 and all(a == ficou for a, _t, ficou in abas)
    assert [a for a, t, _f in abas if t.startswith(ERRO)] == ["str"]
    assert "As outras abas têm leitura própria" in dict((a, t) for a, t, _f in abas)["str"]


def test_a_corrente_das_strings_diz_qual_leitura_faltou_e_fica_no_lugar():
    lendo, falhou, voltou, vazia = _pagina("""
let solta; STR = () => new Promise((r, x) => { solta = x; }); await abre(); R.push(await ver("pot", "str")); STR = falha;
solta(new Error("rede")); await passa(1); R.push([estacao(), botoes()]);
STR = boa; await clica("[data-denovo]"); R.push([estacao(), ABA, PV]);
STR = () => ({inversores: []}); await abre("Usina B"); R.push(await ver("pot", "str"));""")
    assert "Lendo os inversores desta usina…" in lendo and "Por usina Por inversor" in lendo
    assert SEM_INV + " rede Tentar de novo" in falhou[0] and falhou[1] == 1 and "Por usina Por inversor" in falhou[0]
    assert SEM_INV not in voltou[0] and "Inversor 1.1" in voltou[0] and voltou[1:] == ["pot", "str"]
    assert "A leitura desta usina não trouxe inversor nenhum." in vazia


def test_na_pausa_da_sunop_cada_aba_diz_a_pausa_e_nenhuma_pede_de_novo():
    strings, corrente, conferir, abaixo, potencia = _pagina("""
await chega(); pausa("%s"); await passa(5); POTENCIA = u => ({dias: [{dia: "2026-12-26", situacao: "falhou",
  motivo: "a SunOp está pausada: domingo", inversores: []}]});
await abre(); await passa(1);
for (const [a, pv] of [["str"], ["pot", "str"], ["cf"]]) R.push([await ver(a, pv), botoes()]);
R.push(await ver("bx")); R.push(await ver("pot"));""" % PAUSA)
    for texto, nb in (strings, corrente, conferir):
        assert SEM_NOVA + PAUSA in texto and nb == 0 and "Não consegui ler esta usina" not in texto, texto[:200]
    assert "Sem a lista de inversores não há corrente das strings." in corrente[0]
    assert _tem_o_abaixo(abaixo)
    assert "Não consegui ler a potência deste dia nesta fonte: a SunOp está pausada: domingo Ler de novo" in potencia


# a usina que a API PV deixou de listar (15/12/2026): repetir a leitura só devolve o mesmo 409, então não há "Tentar de novo"
LISTA_SEM_ELA = LOGGER.replace("await passa(5);", "") + """
ROTAS["/api/entrada/tempo-real"] = () => ({ttl_s: 300, cache_ts: "10:05:00", grupos: [{fonte_id: "thopen-pv", usinas: [
  {usina: "Usina P", plant_id: "201", status: "sem_comm", fora_da_fonte: true, causa: "%s"}]}]});
ROTAS["/api/plant/"] = () => { throw new Error("a API PV deixou de listar esta usina"); };
ROTAS["/t/performance/sala-de-controle/abaixo"] = () => baixo("Usina P"); await chega();
abrirUsina("thopen-pv", "Usina P"); ABA = "us"; desenhar(); await passa(1);
""" % FORA


def test_na_usina_que_a_fonte_deixou_de_listar_nenhuma_aba_manda_tentar_de_novo():
    usina, strings, corrente, conferir, abaixo, potencia = _pagina(LISTA_SEM_ELA + """
for (const [a, pv] of [["us"], ["str"], ["pot", "str"], ["cf"]]) R.push([await ver(a, pv), botoes()]);
R.push(await ver("bx")); R.push(await ver("pot"));""")
    assert FORA in usina[0] and usina[1] == 0 and "A fonte não respondeu agora" not in usina[0]
    for texto, nb in (strings, corrente, conferir):
        assert SEM_NOVA + FORA in texto and nb == 0, texto[:200]
    assert _tem_o_abaixo(abaixo) and _tem_a_potencia(potencia)


def test_o_logger_do_cos_que_chega_depois_da_falha_serve_a_corrente_das_strings():
    antes, depois = _pagina(LISTA_SEM_ELA + """
R.push([await ver("pot", "str"), !!D.drill["Usina P"]]);
ROTAS["/api/sala/cos/retrato"] = () => ({ok: true, usinas: [{id: 7, nome: "Usina P", fonte: "SCADA Grid"}]});
await passa(10); R.push([estacao(), D.drill["Usina P"] && !!D.drill["Usina P"].cos, ABA, PV]);""")
    assert SEM_NOVA + FORA in antes[0] and antes[1] is False
    assert depois[1:] == [True, "pot", "str"] and SEM_NOVA not in depois[0] and "Inversor 1 " in depois[0]


@pytest.mark.parametrize("aba", ["us", "str", "trk", "etm", "oc", "bx", "gp", "pot", "pot/str", "dp", "cf"])
def test_a_aba_escolhida_nao_pula_quando_a_leitura_falha_ou_volta(aba):
    passos = _pagina("""
await chega(); const a = "%s".split("/"), onde = () => R.push([ABA, PV, estacao()]);
STR = falha; await abre(); await ver(...a); onde(); await passa(1); onde(); STR = boa; await clica("[data-denovo]"); onde();
await passa(5); onde(); STR = falha; await passa(5); onde();""" % aba)
    pv = "str" if "/" in aba else "usina"
    assert [p[:2] for p in passos] == [[aba.split("/")[0], pv]] * 5
    if aba == "bx":
        assert all(_tem_o_abaixo(p[2]) for p in passos)
    if aba == "pot":
        assert all(_tem_a_potencia(p[2]) for p in passos)


@pytest.mark.parametrize("aba", ["us", "oc", "bx", "gp", "pot"])
def test_a_falha_das_strings_nao_apaga_o_que_a_pessoa_digita(aba):
    """A aba já mostra o conteúdo enquanto as strings são lidas, e a falha delas pode levar 90 s para chegar."""
    ficou, falhou = _pagina("""
let solta; STR = () => new Promise((r, x) => { solta = x; }); await chega(); await abre(); await ver("%s");
solta(new Error("rede")); await passa(0.05); $("corpo").innerHTML = "o campo aberto";
document.activeElement = {tagName: "INPUT", value: "12", dataset: {}, closest: s => s === "#corpo" ? {} : null};
solta(new Error("rede")); await passa(0.1); R.push($("corpo").innerHTML === "o campo aberto", FALHOU["Usina A"]);""" % aba)
    assert ficou is True and falhou == "rede"


def test_o_excel_da_potencia_nao_leva_os_numeros_da_usina_aberta_antes():
    """A potência que não chegou deixa em `D.pot` a da outra: o arquivo saía com o nome desta usina e os números daquela."""
    recusou, sem_nada, leu = _pagina("""
ROTAS["/api/sala/exportar"] = () => ({}); STR = boa;
const saiu = () => CORPOS.filter(c => c[0] === "/api/sala/exportar").map(c => [c[1].arquivo, c[1].abas[0].linhas]);
await abre("Usina B"); await ver("pot"); POTENCIA = falha; await abre("Usina A"); await ver("pot");
await exportar("pot"); R.push([saiu(), $("toast").textContent]);
D.pot = {usina: null}; let erro = ""; await exportar("pot").catch(e => { erro = String(e); }); R.push(erro);
CORPOS.length = 0;
POTENCIA = POT_OK; delete D.potd.dias[HOJE]; await ver("pot"); await exportar("pot"); R.push(saiu());""")
    assert recusou[0] == [] and "Ainda não há o que exportar" in recusou[1]
    assert sem_nada == ""                                                         # sem potência nenhuma lida, quebrava calado
    assert leu == [["Potência Usina A 2026-12-26", [["09:00", 80, 82, 162], ["10:00", 95, 97, 192]]]]


def test_o_excel_da_potencia_leva_o_dia_que_esta_na_tela():
    """Na volta a um dia já lido, e no dia que falhou, o arquivo saía com a última potência que tinha chegado, de outro dia."""
    voltou, falhou = _pagina(r"""
ROTAS["/api/sala/exportar"] = () => ({}); STR = boa;
POTENCIA = u => { const dia = /ini=([\d-]+)/.exec(u)[1]; if (dia === "2026-12-24") throw new Error("rede");
  return {grandeza: "Potência ativa", dias: [{dia, inversores: [{nome: "Inversor 1.1", pontos: [[540, +dia.slice(8)]]}]}]}; };
const saiu = async () => { CORPOS.length = 0; await exportar("pot");
  return CORPOS.filter(c => c[0] === "/api/sala/exportar").map(c => [c[1].arquivo, c[1].abas[0].linhas]); };
const dia = async (...a) => { moverDia("pot", ...a); await passa(1); };
await abre(); await ver("pot"); await dia(-1); await dia(1); R.push(await saiu());
await dia(0, "2026-12-24"); R.push([await saiu(), $("toast").textContent]);""")
    assert voltou == [["Potência Usina A 2026-12-26", [["09:00", 26, 26]]]]
    assert falhou[0] == [] and "Ainda não há o que exportar" in falhou[1]


def test_a_linha_aberta_das_ocorrencias_tem_o_tentar_de_novo():
    """A lista sai do pacote; a curva por string, sem gráfico guardado, precisa da lista de inversores: diz isso ali mesmo."""
    falhou, desenhos, voltou, pausada = _pagina(r"""
await chega(); await abre(); await ver("oc"); await passa(1); OC.aberta = ocorrenciasDe(usinas()[0])[0].k; const k = OC.aberta;
desenhar(); await passa(0); const linha = () => $("corpo").innerHTML.split('<div class="ocx">')[1].replace(/<[^>]+>/g, " ")
  .replace(/\s+/g, " ").trim(), novos = () => [...$("corpo").innerHTML.matchAll(/data-ocnovo="([^"]*)"/g)].map(x => x[1]);
R.push([linha(), novos().length]);
for (let i = 0; i < 20; i++) { desenhar(); await passa(0); } R.push(pedidos("/api/pg/plant/"));
const de = novos()[0]; STR = boa; M_.OUVE.click.forEach(f => f({target: {closest: x => x === "[data-ocnovo]"
  ? {dataset: {ocnovo: de}} : null}, preventDefault() {}}));
await passa(0.1); R.push([linha(), ABA, OC.aberta === k, pedidos("/api/pg/plant/")]);
STR = falha; delete D.drill["Usina A"]; pausa("%s"); await passa(5); desenhar(); await passa(1);
R.push([linha(), novos().length]);""" % PAUSA)
    assert falhou[0].startswith("Não consegui ler a usina agora: rede Tentar de novo") and falhou[1] == 1
    assert desenhos == 2                                               # a leitura e a segunda tentativa: desenhar não pede
    assert "Não consegui ler a usina agora" not in voltou[0] and voltou[1:] == ["oc", True, 3]
    assert pausada[0].startswith(SEM_NOVA + PAUSA) and pausada[1] == 0
