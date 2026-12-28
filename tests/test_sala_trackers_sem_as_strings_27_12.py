# -*- coding: utf-8 -*-
"""As strings que falham não escondem os trackers nem a estação (27/12/2026). No domingo, com a SunOp pausada, a MAB100 tinha os
150 trackers lidos até as 17:45, e as abas Trackers e ETM diziam só "Sem leitura nova da fonte": os trackers moravam dentro da
leitura das strings e caíam com ela. Cada um tem agora a leitura dele (`TRKS`). Os casos rodam a PÁGINA inteira no node, no mesmo
navegador de mentira da estação que acompanha a volta: a Sala abre às 10:00 de sábado, 26/12/2026."""
import pytest

from test_sala_estacao_acompanha_a_volta_27_12 import NODE, _pagina as _abre_a_pagina

pytestmark = pytest.mark.skipif(not NODE, reason="node ausente")

# STR, TRKS e SCADA são o que a fonte responde às strings e aos trackers, e o que o SCADA da Grid tem; o caso troca no meio.
TELA = """
const trk = (hora, dia) => ({tem_trackers: true, total: 3, parados: 1, parados_com: 0, parados_sem: 1, severos: 0, sem_comunicacao: false, ultima_leitura: (dia || "2026-12-26") + " " + hora,
  trackers: [{id: "Tracker 07", atual: 12.5, alvo: 40, disparidade: 27.5, status: "parado"}, {id: "Tracker 08", atual: 40, alvo: 40, disparidade: 0, status: "normal"},
  {id: "Tracker 09", atual: null, alvo: 40, disparidade: null, status: "normal", sem_comunicacao: true}]});
const mudos = () => ({tem_trackers: true, total: 119, parados: 0, parados_com: 0, parados_sem: 0, severos: 0, sem_comunicacao: true, ultima_leitura: null, trackers: [{id: "Tracker 07", atual: null, status: "normal"}]});
const vazia = () => ({tem_trackers: false, trackers: []});      // a usina sem tracker e, na API PV, também a madrugada
const curva = (dia, id) => ({trackers: [{id: id || "Tracker 07", status: "parado", x: [dia + " 06:30", dia + " 07:00"], y: [12, 12.5]}]}), GRAF = "/api/pg/trackers/101/chart";
const comScada = () => ({ok: true, situacao: "tem", quando: "10:03", scada: {nome: "Usina A"}, trackers: {total: 59, fora_do_alvo: 1, sem_comunicacao: 0, com_alarme: 0, lista: [{eq: "TRK-01", fora: true, atual: 5, alvo: 40, desvio: 35}]},
  estacoes: [{eq: "ETM-01", ok: true, medidas: [{nome: "POA", valor: 812, unidade: "W/m²"}]}]});
let STR = falha, TRKS = () => trk("10:00"), SCADA = () => ({ok: true, situacao: "fora_do_scada"});
ROTAS["/api/pg/plant/"] = () => STR(); ROTAS["/api/pg/trackers/"] = () => TRKS(); ROTAS[GRAF] = () => ({}); ROTAS["/api/sala/scada"] = () => SCADA();
ROTAS["/api/sala/chamados-trk"] = () => ({chamados: [], por_tracker: {}}); ROTAS["/api/trackers/parado-desde"] = () => ({desde: {}});
const pausa = p => { us.forEach(u => Object.assign(u, {status: p ? "sem_comm" : "ok", causa: p, fonte_pausada: p})); STR = () => { throw new Error("2 lote(s) do last_values sem resposta: " + p); }; };
const vai = async a => { ABA = a; desenhar(); await passa(0); return estacao(); };
const leituras = () => [pedidos("/api/pg/plant/"), PEDIDOS.filter(x => x === "/api/pg/trackers/101").length, pedidos()];
const cartoes = () => [...$("corpo").innerHTML.matchAll(/data-tc="([^"]+)"/g)].map(x => x[1]);
const grafico = () => (/aria-label="(Ângulo dos trackers[^"]*)"/.exec($("corpo").innerHTML) || ["", ""])[1];      // o que está desenhado; vazio, só a frase
const clica = async s => { M_.OUVE.click.forEach(f => f({target: {closest: x => x === s ? {dataset: {}} : null}, preventDefault() {}})); await passa(0); };
"""
# a API PV fora, e as strings da usina pelo logger do COS (15/12/2026)
LOGGER = """
ROTAS["/api/plant/"] = falha; ROTAS["/api/pv/trackers/"] = () => TRKS(); ROTAS["/api/pv/trackers/201/chart"] = () => ({});
ROTAS["/api/entrada/tempo-real"] = () => ({ttl_s: 300, cache_ts: "10:05:00", grupos: [{fonte_id: "thopen-pv", usinas: [{usina: "Usina P", plant_id: "201", status: "ok"}]}]});
ROTAS["/t/performance/sala-de-controle/cos/inversores"] = () => ({cartoes: [{pid: 7, inversores: [{id: "t:1", nome: "INVERSOR01", modbus_id: 1, kw: 98.4, ss: [[1, 4.0]]}]}]});
ROTAS["/api/sala/cos/strings"] = () => ({ok: true, lido_em: "10:06", inversores: [{nome: "Inversor 1", id: "1", strings: [{id: "String 1", corrente: 4, status: "ativa"}]}]});
const cos = () => { COS = {usinas: [{id: 7, nome: "Usina P", fonte: "SCADA Grid"}]}; calcDvg(); }; await passa(5);
"""
ERRO, PAUSA = "Não consegui ler esta usina.", "SunOp pausada (domingo)"
SEM_TRK, SEM_ETM = "Não consegui ler os trackers desta usina.", "Não consegui ler a estação desta usina."


def _pagina(caso):
    return _abre_a_pagina(TELA + caso)


def _tem_os_trackers(aba, lido="às 10:00"):
    return "Tracker 07 Parado" in aba and "Tracker 09 normal sem comunicação" in aba and f"lido {lido}" in aba and "Não consegui ler" not in aba and "Sem leitura nova" not in aba


def test_os_trackers_e_a_estacao_ficam_quando_as_strings_falham():
    lendo, falhou, strings, etm, volta, lidas = _pagina("""
await abre(); R.push(await vai("trk")); await passa(1); R.push(estacao());
R.push(await vai("str")); R.push(await vai("etm")); R.push(await vai("trk")); R.push(leituras());""")
    assert _tem_os_trackers(lendo) and _tem_os_trackers(falhou) and _tem_os_trackers(volta)
    assert "700 W/m² pico de hoje" in etm and "lido às 10:00" in etm and "Não consegui" not in etm
    assert strings.startswith(ERRO + " rede Tentar de novo") and "As abas Trackers e ETM têm leitura própria" in strings
    assert lidas == [2, 1, 1]                       # as strings e a segunda tentativa de 1,5 s; trocar de aba não pede de novo


def test_a_falha_das_strings_nao_mexe_na_aba_aberta():
    lendo, chegou, digitando = _pagina("""
let solta; TRKS = () => new Promise(r => { solta = r; }); await abre(); await vai("trk"); await passa(1); R.push(estacao());
solta(trk("10:01")); await passa(0); R.push(estacao());
await abre("Usina B"); await vai("trk"); const antes = $("corpo").innerHTML = "o campo Ligar aberto"; await passa(1); R.push($("corpo").innerHTML === antes && Object.keys(FALHOU));""")
    assert lendo.startswith("Lendo os trackers desta usina") and "Não consegui" not in lendo
    assert _tem_os_trackers(chegou, "às 10:01") and digitando == ["Usina A", "Usina B"]


def test_cada_aba_diz_o_que_nao_leu_e_o_tentar_de_novo_pede_tudo():
    trackers, estacao, strings, lidas, voltou, etm, depois = _pagina("""
TRKS = falha; ETM = falha; await abre(); await passa(1); R.push(await vai("trk")); R.push(await vai("etm")); R.push(await vai("str"));
for (let k = 0; k < 20; k++) await vai("trk"); R.push(leituras());
STR = () => ({inversores: []}); TRKS = () => trk("10:02"); ETM = () => ({rows: [linha("2026-12-26 10:02", 812)]});
await clica("[data-denovo]"); R.push(estacao()); R.push(await vai("etm")); R.push(leituras());""")
    for aba, frase in ((trackers, SEM_TRK), (estacao, SEM_ETM), (strings, ERRO)):
        assert aba.startswith(frase + " rede Tentar de novo"), aba[:200]
    assert "Não consegui ler 26/12:" in estacao and "Sem leitura da estação" not in estacao                       # falhou: não se sabe se leu
    assert lidas == [2, 1, 1]                       # o erro não pede de novo a cada desenho
    assert _tem_os_trackers(voltou, "às 10:02") and "812 W/m² pico de hoje" in etm and depois == [3, 2, 2]


def test_so_os_trackers_falharam_e_o_tentar_de_novo_pede_so_eles():
    falhou, voltou, lidas = _pagina("""
STR = () => ({inversores: []}); TRKS = falha; await abre(); await passa(1); R.push(await vai("trk")); TRKS = () => trk("10:02"); await clica("[data-denovo]"); R.push(estacao()); R.push(leituras());""")
    assert falhou.startswith(SEM_TRK + " rede Tentar de novo") and _tem_os_trackers(voltou, "às 10:02") and lidas == [1, 2, 1]


@pytest.mark.parametrize("aba", ["trk", "etm"])
def test_o_tentar_de_novo_com_as_strings_do_logger_le_a_api_pv_de_novo(aba):
    """O botão das abas Trackers e ETM esquecia a falha das strings sem pedir outra leitura: com as do logger do COS no lugar, a aba
    Strings passava a dizer que a API PV "entra no lugar quando chegar", sem ninguém a ler e sem o botão dela."""
    antes, ainda, voltou = _pagina(LOGGER + """
cos(); TRKS = falha; const n = () => pedidos("/api/plant/"), tenta = async () => { if (!/Tentar de novo/.test(await vai("%s"))) throw new Error("sem o botão"); await clica("[data-denovo]"); await passa(1); R.push([n(), await vai("str")]); };
abrirUsina("thopen-pv", "Usina P"); await vai("str"); await passa(1); R.push([n(), await vai("str")]); await tenta(); ROTAS["/api/plant/"] = () => ({inversores: []}); await tenta();""" % aba)
    for lida in (antes, ainda):
        assert "Strings pelo logger do COS" in lida[1] and "a API PV não respondeu (rede)" in lida[1] and "Ler a API PV de novo" in lida[1]
    assert [ainda[0], voltou[0]] == [antes[0] + 1, antes[0] + 2] and "Strings pelo logger do COS" not in voltou[1]


def test_a_releitura_que_falha_sem_leitura_da_fonte_na_tela_diz_a_falha():
    """Depois de criar a OS a usina é lida de novo por baixo (`lerUsina(u, true)`). Com as strings falhando, a aba ficava em "Lendo os
    inversores…" sem pedido nenhum no ar, até a volta seguinte."""
    aba, = _pagina("""await abre(); await passa(1); await vai("str"); lerUsina(usinas()[0], true); await passa(1); R.push(estacao());""")
    assert aba.startswith(ERRO + " rede Tentar de novo")
    aba, = _pagina(LOGGER + """cos(); abrirUsina("thopen-pv", "Usina P"); await vai("str"); await passa(1); lerUsina(usinas()[0], true); await passa(1); R.push(estacao());""")
    assert "a API PV não respondeu (rede)" in aba and "entra no lugar quando chegar" not in aba


def test_os_trackers_que_falharam_sao_pedidos_de_novo_na_volta():
    caiu, relendo, voltou = _pagina("""
TRKS = falha; await abre(); await vai("trk"); let solta; TRKS = () => new Promise(r => { solta = r; }); await passa(5); R.push([leituras()[1], estacao()]);
for (let k = 0; k < 20; k++) await vai("trk"); R.push([leituras()[1], estacao()]); solta(trk("10:05")); await passa(0); R.push(estacao());""")
    assert caiu[0] == 2 and caiu[1].startswith(SEM_TRK) and "Lendo os trackers" not in caiu[1]      # sem piscar a cada volta
    assert relendo[0] == 2 and _tem_os_trackers(voltou, "às 10:05")


def test_abrir_de_novo_a_usina_le_de_novo_os_trackers_que_falharam():
    falhou, reabriu, lidas = _pagina("""
TRKS = falha; await abre(); await passa(1); R.push(await vai("trk")); TRKS = nunca; await abre("Usina B"); await abre(); R.push(await vai("trk")); R.push(leituras()[1]);""")
    assert falhou.startswith(SEM_TRK) and reabriu.startswith("Lendo os trackers desta usina") and lidas == 2


def test_na_pausa_da_sunop_cada_aba_diz_so_o_que_nao_leu():
    sem_trk, sem_etm, trackers, strings, etm, antes, acabou, depois = _pagina("""
pausa("SunOp pausada (domingo)"); ROTAS["/api/pg/trackers/102"] = falha; await passa(5);
await abre("Usina B"); await passa(1); R.push(await vai("trk")); R.push(await vai("etm"));
await abre(); await passa(1); R.push(await vai("trk")); R.push(await vai("str")); R.push(await vai("etm")); await vai("trk"); R.push(leituras());
pausa(""); STR = () => ({inversores: []}); await passa(5); R.push(estacao()); for (let k = 0; k < 20; k++) await vai("trk"); R.push(leituras());""")
    assert _tem_os_trackers(trackers) and "700 W/m² pico de hoje" in etm and "Sem leitura nova" not in etm
    for aba in (sem_trk, sem_etm.split("Histórico da estação")[0], strings):      # a Usina B não está na lista das estações: é a pausa
        assert aba.startswith(f"Sem leitura nova da fonte · {PAUSA}.") and "Tentar de novo" not in aba and "Não consegui" not in aba and "não traz" not in aba
    assert _tem_os_trackers(acabou) and depois[:2] == [antes[0] + 1, antes[1] + 1]                    # a pausa acabou: a usina é lida de novo, uma vez


def test_de_um_dia_para_o_outro_os_trackers_dizem_de_quando_sao_e_sao_lidos_de_novo_com_sol():
    """A usina aberta de um dia para o outro, com a SunOp pausada no domingo: antes das 7h a fonte ainda não tem a leitura do dia,
    e a de ontem fica com a data. Com sol ela é pedida a cada volta, também na pausa, até vir a de hoje, e mais nenhuma vez."""
    noite, falhou, muda, leu, parou, outra = _pagina("""
await abre("Usina B"); await vai("trk"); await abre(); await vai("trk"); pausa("SunOp pausada (domingo)"); const n = leituras()[1], lidas = () => leituras()[1] - n;
await passa(20 * 60 + 59); R.push([HOJE, lidas(), estacao()]);
TRKS = falha; await passa(6); R.push([lidas(), estacao()]);
TRKS = mudos; await passa(5); R.push([lidas(), estacao()]);
TRKS = () => trk("07:15", "2026-12-27"); await passa(5); R.push([lidas(), estacao()]); await passa(60); R.push(lidas());
await abre("Usina B"); R.push(await vai("trk"));""")
    assert noite[:2] == ["2026-12-27", 0] and _tem_os_trackers(noite[2], "em 26/12 às 10:00")
    assert falhou[0] == 2 and _tem_os_trackers(falhou[1], "em 26/12 às 10:00")                       # 07:00 e 07:05; a falha não apaga
    assert muda[0] == 3 and f"nenhuma leitura hoje · {PAUSA} · 119 trackers" in muda[1] and "A fonte não trouxe leitura de nenhum tracker desta usina hoje." in muda[1]
    assert leu[0] == 4 and _tem_os_trackers(leu[1], "às 07:15") and parou == 4
    assert _tem_os_trackers(outra, "às 07:15")                                                       # a que estava fechada é lida ao abrir


@pytest.mark.parametrize("antes", ['() => trk("10:00")', "vazia"], ids=["com_trackers", "lista_vazia"])
def test_os_trackers_saem_de_novo_sempre_que_a_usina_e_lida(antes):
    """A usina das 10h, lida de novo às 15h pelo "Tentar de novo" das strings: os trackers são os das 15h, também quando a fonte
    tinha respondido que não há nenhum."""
    as15, lidas = _pagina("""
TRKS = %s; await abre(); await passa(5 * 60); STR = () => ({inversores: []}); TRKS = () => trk("15:00"); await vai("str"); await clica("[data-denovo]");
R.push(await vai("trk")); R.push(leituras()[1]);""" % antes)
    assert _tem_os_trackers(as15, "às 15:00") and lidas == 2


@pytest.mark.parametrize("com_sol, tem", [("vazia", False), ('() => trk("07:00", "2026-12-27")', True)], ids=["usina_sem_tracker", "usina_com_trackers"])
def test_a_lista_vazia_da_madrugada_nao_vale_para_o_dia(com_sol, tem):
    cedo, sol, lidas = _pagina("""
await passa(20 * 60); TRKS = vazia; await abre(); await vai("trk"); await passa(59); R.push([HOJE, leituras()[1], estacao()]);
TRKS = %s; await passa(6 * 60); R.push(estacao()); R.push(leituras()[1]);""" % com_sol)
    assert cedo[:2] == ["2026-12-27", 1] and cedo[2].startswith("A fonte ainda não trouxe trackers desta usina hoje.")
    assert lidas == 2 and (_tem_os_trackers(sol, "às 07:00") if tem else sol.startswith("A fonte desta usina no Tempo real não tem trackers dela."))


def test_a_primeira_leitura_do_dia_traz_a_curva_junto():
    """A curva de hoje pedida antes de os trackers lerem volta vazia: sem pedir outra, o gráfico dizia "Sem leitura neste dia" em cima
    da tabela de agora. É pedida de novo uma vez, e não a cada releitura (é a rota mais pesada da aba)."""
    cedo, sol, curvas = _pagina("""
await passa(20 * 60); TRKS = mudos; await abre(); await vai("trk"); await passa(1); R.push([pedidos(GRAF), estacao()]);
ROTAS[GRAF] = () => curva("2026-12-27"); TRKS = () => trk("07:00", "2026-12-27"); await passa(2 * 60); R.push([grafico(), estacao()]); for (let k = 0; k < 5; k++) { lerUsina(usinas()[0], true); await passa(1); } R.push(pedidos(GRAF));""")
    assert cedo[0] == 1 and "Sem leitura neste dia." in cedo[1]
    assert sol[0] == "Ângulo dos trackers em 27/12" and _tem_os_trackers(sol[1], "às 07:00") and curvas == 2


@pytest.mark.parametrize("nova", ["falha", "() => ({})"], ids=["nao_respondeu", "vazia"])
def test_a_curva_pedida_de_novo_so_troca_a_que_havia_se_trouxer_leitura(nova):
    """A lista pode ficar atrás da curva: às 07:04 o gráfico já está desenhado e a tabela ainda é a de ontem."""
    cedo, sol, curvas = _pagina("""
await passa(21 * 60 - 1); TRKS = () => trk("17:45"); ROTAS[GRAF] = () => curva("2026-12-27"); await abre(); await vai("trk"); await passa(5); R.push([grafico(), estacao()]);
ROTAS[GRAF] = %s; TRKS = () => trk("07:05", "2026-12-27"); await passa(5); desenhar(); R.push([grafico(), estacao()]); R.push(pedidos(GRAF));""" % nova)
    assert cedo[0] == sol[0] == "Ângulo dos trackers em 27/12" and curvas == 2
    assert _tem_os_trackers(cedo[1], "em 26/12 às 17:45") and _tem_os_trackers(sol[1], "às 07:05")


@pytest.mark.parametrize("ordem", ["[0, 1]", "[1, 0]"], ids=["a_vazia_antes", "a_vazia_depois"])
def test_a_curva_vazia_que_ainda_estava_no_ar_nao_fica_no_lugar_da_nova(ordem):
    """A usina aberta às 06:59: a curva pedida antes da primeira leitura ainda não voltou quando a leitura chega."""
    lendo, chegou = _pagina("""
const no_ar = [], vem = [{}, curva("2026-12-27")]; ROTAS[GRAF] = () => new Promise(r => { no_ar.push(r); }); await passa(21 * 60 - 0.5); TRKS = mudos; await abre(); await vai("trk");
TRKS = () => trk("07:00", "2026-12-27"); await passa(0.6); R.push([no_ar.length, estacao()]);
for (const k of %s) { no_ar[k](vem[k]); await passa(0); } desenhar(); R.push([grafico(), estacao()]);""" % ordem)
    assert lendo[0] == 2 and "Lendo a curva dos trackers…" in lendo[1]
    assert chegou[0] == "Ângulo dos trackers em 27/12" and _tem_os_trackers(chegou[1], "às 07:00")


def test_a_curva_que_chega_atrasada_fica_com_a_usina_que_a_pediu():
    """A curva leva até 90 s. Aberta outra usina no meio, a que chegava entrava no gráfico dela: os trackers de uma na tela da outra."""
    antes, depois, falhou = _pagina("""
let solta, cai; ROTAS["/api/pg/trackers/102/chart"] = () => curva("2026-12-26", "Tracker 21"); ROTAS[GRAF] = () => new Promise((r, x) => { solta = r; cai = x; });
await abre(); await vai("trk"); await abre("Usina B"); await vai("trk"); R.push(cartoes()); solta(curva("2026-12-26")); await passa(0); desenhar(); R.push(cartoes());
await abre(); await vai("trk"); await abre("Usina B"); await vai("trk"); cai(new Error("rede")); await passa(0); desenhar(); R.push([cartoes(), grafico()]);""")
    assert antes == depois == ["Tracker 21"] and falhou == [["Tracker 21"], "Ângulo dos trackers em 26/12"]


def test_a_curva_que_falhou_diz_de_que_dia_e_o_tentar_de_novo_a_pede():
    vezes, falhou, voltou, periodo, ultimo, lendo, os_dois = _pagina("""
ROTAS[GRAF] = falha; await abre(); await vai("trk"); await abre(); const f = await vai("trk"); R.push(pedidos(GRAF), f); ROTAS[GRAF] = () => curva("2026-12-26"); await clica("[data-denovo]"); R.push([grafico(), estacao()]);
ROTAS[GRAF + "?ini=2026-12-24"] = falha; TRK.ini = "2026-12-23"; TRK.fim = "2026-12-25"; await vai("trk"); R.push([grafico(), estacao()]);
TRK.ini = "2026-12-22"; TRK.fim = "2026-12-24"; await vai("trk"); R.push([cartoes(), estacao()]);
ROTAS[GRAF + "?ini=2026-12-20"] = nunca; TRK.ini = TRK.fim = "2026-12-20"; R.push(await vai("trk"));
TRK.ini = "2026-12-19"; ROTAS[GRAF + "?ini=2026-12-19"] = falha; R.push(await vai("trk"));""")
    assert vezes == 2                                                                                            # abrir de novo também a pede
    assert "Não consegui ler a curva dos trackers de 26/12: rede Tentar de novo" in falhou and "Sem leitura neste dia" not in falhou and "Tracker 07 Parado" in falhou
    assert voltou[0] == "Ângulo dos trackers em 26/12" and _tem_os_trackers(voltou[1])
    assert periodo[0] == "Ângulo dos trackers de 23/12 a 25/12" and "Não consegui ler a curva dos trackers de 24/12: rede Tentar de novo" in periodo[1]
    # os trackers do gráfico eram os do último dia do período: falho ele, sumiam os dos outros dias
    assert ultimo[0] == ["Tracker 07"] and "1 parado · " in ultimo[1] and "mostrando 1 de 1" in ultimo[1] and "de 24/12: rede Tentar de novo" in ultimo[1]
    assert "0 parado" not in falhou + lendo and "nenhum selecionado" not in falhou + lendo                       # nada lido não é "0 parado"
    assert "Lendo a curva dos trackers…" in lendo and "Não consegui" not in lendo                                # a falha de outro dia não é a deste
    assert "Lendo a curva dos trackers…" in os_dois and "Não consegui ler a curva dos trackers de 19/12: rede" in os_dois


def test_na_virada_o_grafico_segue_o_dia_novo_e_a_curva_de_ontem_e_lida_de_novo():
    """Como o da estação: a tela aberta em "hoje" passa ao dia novo, e a curva de ontem, lida às 10:00, termina às 10:00."""
    virou, ontem = _pagina("""
ROTAS[GRAF] = () => curva("2026-12-26"); await abre(); await vai("trk"); const n = () => pedidos(GRAF + "?ini=2026-12-26"); await passa(14 * 60 + 1); R.push([estacao(), n()]);
TRK.ini = TRK.fim = "2026-12-26"; await vai("trk"); R.push([grafico(), n()]);""")
    assert "Ângulo dos trackers · 27/12" in virou[0] and virou[1] == 1 and ontem == ["Ângulo dos trackers em 26/12", 2]


def test_a_hora_em_outro_formato_vale_o_dia_em_que_a_tela_leu():
    """A reserva da API PV (a PV Plataforma) manda a hora dela sem tratar: sem a data em ISO, a leitura é do dia em que a tela a leu, e
    não de hoje para sempre."""
    aba, lidas, outro_dia = _pagina("""
TRKS = () => trk("10:00", "05/12/2026"); await abre(); await vai("trk"); await passa(60); R.push(estacao()); R.push(leituras()[1]); STR = () => ({inversores: []}); TRKS = falha; await passa(20 * 60 + 5); R.push([leituras()[1], estacao()]);""")
    assert _tem_os_trackers(aba) and lidas == 1
    assert outro_dia[0] > 1 and _tem_os_trackers(outro_dia[1], "em 26/12 às 10:00")


@pytest.mark.parametrize("ruim", ["falha", "vazia", "mudos"], ids=["nao_respondeu", "sem_trackers", "sem_leitura_no_dia"])
def test_a_releitura_nao_troca_a_leitura_de_hoje_por_uma_pior(ruim):
    """A releitura de quem já está na tela (`lerUsina(u, true)`, depois de criar a OS): as strings que falham não seguram os
    trackers novos, e a resposta que não traz a leitura de hoje não apaga a que há."""
    ficou, novos, falhas = _pagina("""
STR = () => ({inversores: []}); await abre(); await vai("trk"); const u = usinas()[0];
STR = falha; TRKS = %s; lerUsina(u, true); await passa(1); R.push(estacao());
TRKS = () => trk("10:05"); lerUsina(u, true); await passa(1); R.push(estacao()); R.push(Object.keys(FALHOU));""" % ruim)
    assert _tem_os_trackers(ficou) and _tem_os_trackers(novos, "às 10:05") and falhas == []


def test_a_mesma_usina_em_duas_fontes_nao_troca_de_trackers():
    outra, lida, primeira = _pagina("""
ROTAS["/api/entrada/tempo-real"] = () => ({ttl_s: 300, cache_ts: "10:05:00", grupos: [{fonte_id: "thopen-db", usinas: us}, {fonte_id: "thopen-pv", usinas: [{usina: "Usina A", plant_id: "901", status: "ok"}]}]});
let solta; ROTAS["/api/plant/"] = falha; ROTAS["/api/pv/trackers/"] = () => new Promise(r => { solta = r; }); ROTAS["/api/pv/trackers/901/chart"] = () => ({});
await passa(5); await abre(); await vai("trk"); abrirUsina("thopen-pv", "Usina A"); R.push(await vai("trk")); solta(trk("10:06")); await passa(0); R.push(estacao()); await abre(); R.push(await vai("trk"));""")
    assert outra.startswith("Lendo os trackers desta usina") and _tem_os_trackers(lida, "às 10:06") and _tem_os_trackers(primeira)


def test_sem_leitura_de_hoje_na_fonte_o_scada_da_grid_aparece_embaixo():
    trackers, etm, pedidos, com_leitura = _pagina("""
SCADA = comScada; TRKS = mudos; ETM = () => ({rows: [linha("2026-12-24 09:00", 555)]}); await abre(); await passa(1); R.push(await vai("trk")); R.push(await vai("etm")); R.push(PEDIDOS.filter(x => x.startsWith("/api/sala/scada")).length);
TRKS = () => trk("10:05"); lerUsina(usinas()[0], true); await passa(0); R.push(await vai("trk"));""")
    assert "nenhuma leitura hoje · 119 trackers" in trackers and "Trackers no SCADA da Grid · lido às 10:03 O SCADA da Grid tem 59 trackers desta usina: 1 fora do alvo" in trackers and "TRK-01 fora do alvo" in trackers
    assert "A última leitura da estação na fonte é de 24/12 às 09:00." in etm and "Estação no SCADA da Grid · lido às 10:03" in etm and "O SCADA da Grid tem uma estação desta usina." in etm and "ETM-01 lendo POA 812 W/m²" in etm
    assert pedidos == 1 and _tem_os_trackers(com_leitura, "às 10:05") and "SCADA" not in com_leitura
    trackers, etm = _pagina("""SCADA = comScada; TRKS = ETM = falha; await abre(); await passa(1); R.push(await vai("trk")); await vai("etm"); await passa(1); R.push(estacao());""")
    assert trackers.startswith(SEM_TRK) and "O SCADA da Grid tem 59 trackers desta usina" in trackers
    assert etm.startswith(SEM_ETM) and "ETM-01 lendo POA 812 W/m²" in etm


def test_o_aviso_do_historico_de_hoje_nao_sai_em_cima_da_leitura_de_ontem():
    hoje, amanha = _pagina("""
TRKS = () => ({...trk("10:00"), sem_historico: true, curva_propria_desde: "05:10"}); await abre(); R.push(await vai("trk")); TRKS = falha; await passa(23 * 60); R.push(estacao());""")
    assert "O histórico de hoje dos trackers não respondeu" in hoje and _tem_os_trackers(hoje)
    assert "O histórico de hoje" not in amanha and _tem_os_trackers(amanha, "em 26/12 às 10:00")


def test_a_os_dos_trackers_leva_a_leitura_deles_e_diz_a_data_da_que_nao_e_de_hoje():
    hoje, amanha = _pagina("""
await abre(); await passa(1); await vai("trk"); MARCT.add("Tracker 07"); R.push(obsTrackers(usinas()[0])); TRKS = falha; await passa(23 * 60); R.push(obsTrackers(usinas()[0]));""")
    assert hoje == {"Tracker 07": "Tracker 07 parado no ângulo 12,5° (alvo 40°): verificar e normalizar"}
    assert amanha == {"Tracker 07": "Tracker 07 parado no ângulo 12,5° (alvo 40°), lido em 26/12 às 10:00: verificar e normalizar"}


def test_fora_da_aba_os_trackers_saem_da_mesma_leitura():
    potencia, ligar = _pagina("""
ROTAS["/api/sala/potencia"] = () => ({}); STR = () => ({inversores: []}); await abre(); await vai("trk"); await passa(1); R.push(await vai("pot"));
const q = document.querySelector; document.querySelector = s => s === "input[data-escin]" ? {value: ""} : q.call(document, s); CHIDS = ["Tracker 03", "Tracker 07"]; ESC = {t: "t", k: "1"};
R.push(escOpcoes().map(x => x.html.replace(/<[^>]+>/g, " ").replace(/\\s+/g, " ").trim())); ESC = null; document.querySelector = q;""")
    assert "Correlação com trackers" in potencia
    assert [("Tracker 07" in x, "Parado" in x) for x in ligar if "Tracker" in x] in ([(True, True), (False, False)], [(False, False), (True, True)])


def test_a_usina_que_o_logger_do_cos_le_fica_com_os_trackers():
    """A API PV falhou antes de a lista do COS chegar: as strings vêm do logger, e os trackers da fonte ficam."""
    trackers, strings, volta = _pagina(LOGGER + """
abrirUsina("thopen-pv", "Usina P"); R.push(await vai("trk")); await passa(1); cos(); await vai("str"); R.push(estacao()); R.push(await vai("trk"));""")
    assert _tem_os_trackers(trackers)
    assert strings.startswith("Strings pelo logger do COS · lido às 10:06") and "a API PV não respondeu (rede)" in strings
    assert _tem_os_trackers(volta)
