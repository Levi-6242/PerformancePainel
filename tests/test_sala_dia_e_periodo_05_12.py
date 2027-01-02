# -*- coding: utf-8 -*-
"""Duas sugestões do Levi entregues em 05/12/2026, pelo Scrum master do Nexus.

sc645fcf0d60 (24/11): "Adicionar ao final das páginas de curva dos inversores uma seta para passar a data e um botão para
selecionar o dia". As curvas vieram do Tempo real para a Sala de controle em 03/12: a troca de dia fica no fim da
Potência e da Corrente das strings, e a barra fixa da aba Strings ganha as setas.

se9df9f07d64 (06/11): Strings e trackers com "filtro de período livre (ex. 15/10 a 31/10 mostra todas as ocorrências que
cruzaram o período)" que alcance os meses passados. Conferido com os pacotes de produção de outubro a dezembro: a tela
junta exatamente as 177 + 366 paradas de tracker e as 28 de string que o worker marca "vem do mês anterior", nenhuma a
mais (71 trackers da 2C paravam no dia 1º sem a marca: parada nova para o worker) e a perda fecha com a soma dos pacotes.
"""
import json
import os
import shutil
import subprocess

import pytest

import app

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SALA = open(os.path.join(RAIZ, "plataforma", "templates", "sala_controle.html"), encoding="utf-8").read()
ST = open(os.path.join(RAIZ, "plataforma", "templates", "strings_trackers.html"), encoding="utf-8").read()
NODE = shutil.which("node")


def _node(script):
    r = subprocess.run(["node", "-e", script], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def _tela(caminho):
    app.app.config["TESTING"] = True
    with app.app.test_client() as c:
        r = c.get(caminho)
    assert r.status_code == 200
    return r.get_data(as_text=True)


# ── item 1: a troca de dia no fim das curvas da Sala ──

def test_a_troca_de_dia_fica_no_fim_da_potencia_e_da_corrente_das_strings():
    h = _tela("/painel/sala-de-controle")
    # entre o último dia e a troca de dia, só o recado de quem está sem a linha do limite de potência (01/01/2027)
    assert '${dias.map(umDia).join("")}${semLim ? `<div class="mais">${esc(semLim)}</div>` : ""}${navDia("pot", POT.ini, POT.fim, addDia(HOJE, -45))}</div>' in h, "depois do último dia da Potência"
    assert '.map(um).join("")}${navDia("str", dia, dia, "")}</div>' in h, "depois do último inversor da Corrente das strings"
    nav = h[h.index("function navDia("):h.index("function moverDia(")]
    assert "‹ ${rot[0]}" in nav and "${rot[1]} ›" in nav and 'data-navpick="1">Escolher o dia' in nav
    assert 'type="date"' in nav, "o campo do dia é digitável (o navegador abre o calendário e aceita o teclado)"
    # a barra fixa da aba Strings anda um dia para cada lado, e o próximo desliga em hoje
    assert 'data-navdia="sdia" data-passo="-1"' in h and 'data-navdia="sdia" data-passo="1" title="Próximo dia" aria-label="Próximo dia" ${dia >= hoje ? "disabled" : ""}' in h
    # dentro do Nexus (moldura de outra origem) o showPicker é recusado: o botão põe o cursor no campo
    assert 'try { c.showPicker(); } catch (e2) { c.focus(); }' in h
    assert "@media (max-width:560px){.navdia{display:grid" in h, "no celular o campo em cima e as setas embaixo"


@pytest.mark.skipif(not NODE, reason="node não instalado")
def test_as_setas_andam_o_periodo_inteiro_e_respeitam_hoje_e_os_45_dias():
    js = SALA[SALA.index("const addDia = "):SALA.index("\n", SALA.index("const addDia = "))] + "\n" + SALA[SALA.index("const nDias = "):SALA.index("function correnteStrings(")]
    script = ("let HOJE = '2026-12-05', DIA = null; const POT = {ini: null, fim: null}; const desenhar = () => {}, $ = () => null, scrollTo = () => {}, scrollY = 0;\n"
              "globalThis.document = {querySelector: () => null};\n" + js + "\nconst o = [];\n"
              "POT.ini = POT.fim = HOJE; moverDia('pot', -1); o.push([POT.ini, POT.fim]); moverDia('pot', 1); o.push([POT.ini, POT.fim]); moverDia('pot', 1); o.push([POT.ini, POT.fim]);\n"
              "POT.ini = '2026-12-01'; POT.fim = HOJE; moverDia('pot', -1); o.push([POT.ini, POT.fim]); moverDia('pot', 1); o.push([POT.ini, POT.fim]);\n"
              "POT.ini = '2026-10-22'; POT.fim = '2026-10-24'; moverDia('pot', -1); o.push([POT.ini, POT.fim]);\n"
              "moverDia('pot', 0, '2026-11-15'); o.push([POT.ini, POT.fim]); moverDia('pot', 0, '2026-01-01'); o.push([POT.ini, POT.fim]);\n"
              "POT.ini = '2026-11-01'; POT.fim = '2026-11-05'; moverDia('str', -1); o.push([POT.ini, POT.fim]); moverDia('str', 0, '2026-12-09'); o.push([POT.ini, POT.fim]);\n"
              "moverDia('sdia', -1); o.push(DIA); moverDia('sdia', 1); o.push(DIA); moverDia('sdia', 1); o.push(DIA);\n"
              "o.push(navDia('pot', '2026-12-01', '2026-12-05', '2026-10-21').match(/‹ [^<]+|[^>]+ ›/g)); o.push(/data-passo=\"1\" disabled/.test(navDia('pot', HOJE, HOJE, '')));\n"
              "console.log(JSON.stringify(o));")
    o = _node(script)
    assert o[0] == ["2026-12-04", "2026-12-04"] and o[1] == ["2026-12-05", "2026-12-05"] and o[2] == ["2026-12-05", "2026-12-05"], "um dia; não passa de hoje"
    assert o[3] == ["2026-11-26", "2026-11-30"] and o[4] == ["2026-12-01", "2026-12-05"], "5 dias andam 5"
    assert o[5] == ["2026-10-21", "2026-10-23"], "não passa dos 45 dias da Potência"
    assert o[6] == ["2026-11-15", "2026-11-15"] and o[7] == ["2026-10-21", "2026-10-21"], "o dia escolhido, dentro do limite"
    assert o[8] == ["2026-11-01", "2026-11-04"] and o[9] == ["2026-12-01", "2026-12-05"], "a corrente das strings anda o dia final"
    assert o[10] == "2026-12-04" and o[11] is None and o[12] is None, "a aba Strings: hoje é DIA = null"
    assert o[13] == ["‹ 5 dias antes", "5 dias depois ›"] and o[14] is True


# ── item 2: o período livre em Strings e trackers ──

def test_strings_e_trackers_tem_o_periodo_livre_ao_lado_do_mes():
    h = _tela("/painel/falhas")
    assert 'id="pini"' in h and 'id="pfim"' in h and 'id="pver"' in h and 'id="pmes" hidden>Voltar ao mês' in h
    assert '<option value="per" selected>${dh(D.per.ini)} a ${dh(D.per.fim)}</option>' in h, "o seletor de mês mostra o período"
    assert 'if (t.id === "mes" && t.value !== "per" && (PER || t.value !== MES)) { PER = null;' in h, "escolher um mês sai do período, até o mesmo mês"
    car = h[h.index("async function carregar(calada)"):h.index("carregar();\n", h.index("async function carregar(calada)"))]
    assert "const vez = ++CARGA, P = PER;" in car and car.count("if (vez !== CARGA) return;") == 2, "a leitura atrasada não pinta por cima"
    assert "P ? falPeriodo(P)" in car and "const b = P ? null : daSala(MES);" in car
    assert 'if (d.gc === "st-dados") { if (PER) return;' in h, "dentro da Sala, a releitura do mês não troca o período"
    # tirar da conta a parada que atravessou o mês leva as chaves dos dois meses
    assert 'o.chaves.map(c => ({tipo: "trackers", chave: c,' in h and "string: o.strDe[c]" in h


def _pacote(mes, strings, trackers, os_=(), cob=()):
    return {"mes": mes, "meses": ["2026-10", "2026-11"], "gerado_em": mes + "-28 23:35", "quente": True, "regua": {"r": mes},
            "strings": {"episodios": list(strings), "desconsideradas": [], "qualidade": {"q": 1}},
            "trackers": {"rows": list(trackers), "desconsideradas": [], "qualidade": {"t": 2}},
            "strings_os": list(os_), "cobertura": list(cob)}


def _trk(t, ini, fim, perda, flags=(), pid="21", cli="Thopen"):
    return {"chave": f"pg|{pid}|{t}|{ini[:10]}", "fonte": "pg", "plant_id": pid, "cliente": cli, "usina": "Usina A", "tracker": t,
            "inicio": ini, "fim": fim, "h_sol": 10.0, "perda_kwh": perda, "desvio_pico": 30.0, "cronico": False, "sem_com_desde": None,
            "flags": list(flags), "dias": [[ini[:10]]]}


def _str(s, ini, fim, perda, flags=()):
    return {"chave": f"pg|21|Inversor 1|{s}|{ini[:10]}", "fonte": "pg", "plant_id": "21", "cliente": "Thopen", "usina": "Usina A",
            "inversor": "Inversor 1", "string": s, "inicio": ini, "fim": fim, "dias": 2, "h_sol": 8.0, "perda_kwh": perda, "flags": list(flags)}


@pytest.mark.skipif(not NODE, reason="node não instalado")
def test_o_periodo_junta_os_meses_pela_marca_do_worker_e_fica_com_o_que_cruzou():
    js = ST[ST.index("const MES_N = "):ST.index("// a ocorrência sem volta")] + "\n" + ST[ST.index("const VEM = "):ST.index("async function falPeriodo(")]
    out = _pacote("2026-10",
                  [_str("ST 01", "2026-10-02 08:00", "2026-10-10 06:00", 5.0),            # voltou antes do período: fica fora
                   _str("ST 02", "2026-10-14 09:00", "2026-10-16 06:00", 7.0)],           # cruza o 1º dia
                  [_trk("Tracker 1", "2026-10-26 08:00", None, 100.0, ["em aberto no fim do período"]),
                   _trk("Tracker 2", "2026-10-31 12:10", None, 3.0, ["em aberto"], pid="IPX", cli="2C")],
                  os_=[{"data_evento": "2026-10-20", "os": "15000", "plant_id": "21", "inversor": "Inversor 1"}],
                  cob=[{"fonte": "pg", "plant_id": "21", "usina": "Usina A", "dias_strings": 31, "dias_trackers": 31, "dias_comunicou": 31}])
    nov = _pacote("2026-11",
                  [_str("ST 03", "2026-11-20 09:00", None, 9.0)],                         # começou depois do período: fora
                  [_trk("Tracker 1", "2026-11-01 06:30", "2026-11-05", 40.0, ["vem do mês anterior (desde 26/10 08:00)", "saiu: severo"]),
                   _trk("Tracker 2", "2026-11-01 12:20", "2026-11-02", 2.0, ["saiu: severo"], pid="IPX", cli="2C")],   # sem a marca: parada nova
                  os_=[{"data_evento": "2026-10-20", "os": "15000", "plant_id": "21", "inversor": "Inversor 1"},
                       {"data_evento": "2026-11-03", "os": "16000", "plant_id": "21", "inversor": "Inversor 1"}],
                  cob=[{"fonte": "pg", "plant_id": "21", "usina": "Usina A", "dias_strings": 30, "dias_trackers": 28, "dias_comunicou": 30}])
    script = ("let D = null;\n" + js + "\nconst P = {ini: '2026-10-15', fim: '2026-11-10'}, ms = mesesDo(P);\n"
              "const r = juntar([" + json.dumps(out) + ", " + json.dumps(nov) + "], ms, P);\n"
              "console.log(JSON.stringify({ms, s: r.strings.episodios.map(e => e.string), t: r.trackers.rows.map(e => [e.cliente, e.tracker, e.inicio, e.fim, e._chaves.length, e.perda_kwh, e.h_sol, e.dias.length, e._mf, e.flags]),"
              " os: r.strings_os.map(o => o.os), cob: r.cobertura.map(c => [c.dias_strings, c.dias_trackers, c.dias_comunicou]), q: [r.strings.qualidade, r.trackers.qualidade],"
              " per: r._per, mes: r.mes, regua: r.regua, gerado: r.gerado_em, jan: mesesDo({ini: '2026-12-20', fim: '2027-01-05'})}));")
    o = _node(script)
    assert o["ms"] == ["2026-10", "2026-11"] and o["jan"] == ["2026-12", "2027-01"]
    assert o["s"] == ["ST 02"], "só a que cruzou o período: a que voltou antes e a que começou depois ficam fora"
    t1, t2a, t2b = o["t"]
    assert t1[:9] == ["Thopen", "Tracker 1", "2026-10-26 08:00", "2026-11-05", 2, 140.0, 20.0, 2, "2026-11"], "a parada que atravessou a virada numa linha só"
    assert t1[9] == ["saiu: severo", "atravessou a virada de outubro para novembro (os dois meses numa linha só)"], "sem o 'em aberto' e sem repetir a marca"
    assert [t2a[:5], t2b[:5]] == [["2C", "Tracker 2", "2026-10-31 12:10", None, 1], ["2C", "Tracker 2", "2026-11-01 12:20", "2026-11-02", 1]], \
        "sem a marca do worker não junta, mesmo começando no dia 1º"
    assert o["os"] == ["15000", "16000"], "a OS repetida nos dois pacotes conta uma vez, em ordem de data"
    assert o["cob"] == [[61, 59, 61]] and o["q"] == [{"q": 2}, {"t": 4}], "a cobertura e a qualidade somam os meses"
    assert o["per"] == {"ini": "2026-10-15", "fim": "2026-11-10"} and o["mes"] == "2026-11" and o["regua"] == {"r": "2026-11"} and o["gerado"] == "2026-11-28 23:35"


@pytest.mark.skipif(not NODE, reason="node não instalado")
def test_a_linha_costurada_entre_dois_meses_termina_com_o_estado_do_mes_que_a_continua():
    """Revisão de 19/12/2026: a costura copiava o fim e esquecia o `estado`. A parada em aberto no fim de outubro que
    voltou em novembro ficava com fim E "em_aberto" (contada aberta), e a que ficou sem notícia em novembro, "em aberto"."""
    js = ST[ST.index("const MES_N = "):ST.index("// a ocorrência sem volta")] + "\n" + ST[ST.index("const VEM = "):ST.index("async function falPeriodo(")]
    vem = ["vem do mês anterior (desde 26/10 08:00)"]
    out = _pacote("2026-10", [], [dict(_trk("Tracker 1", "2026-10-26 08:00", None, 100.0), estado="em_aberto"),
                                  dict(_trk("Tracker 2", "2026-10-26 08:00", None, 100.0), estado="em_aberto")])
    nov = _pacote("2026-11", [], [dict(_trk("Tracker 1", "2026-11-01 06:30", "2026-11-05 10:00", 40.0, vem), estado="voltou"),
                                  dict(_trk("Tracker 2", "2026-11-01 06:30", None, 40.0, vem), estado="sem_noticia")])
    script = ("let D = null;\n" + js + "\nconst P = {ini: '2026-10-15', fim: '2026-11-10'}, ms = mesesDo(P);\n"
              "const r = juntar([" + json.dumps(out) + ", " + json.dumps(nov) + "], ms, P);\n"
              "console.log(JSON.stringify(r.trackers.rows.map(e => [e.tracker, e.inicio, e.fim, e.estado, e._chaves.length])));")
    assert _node(script) == [["Tracker 1", "2026-10-26 08:00", "2026-11-05 10:00", "voltou", 2],
                             ["Tracker 2", "2026-10-26 08:00", None, "sem_noticia", 2]]


@pytest.mark.skipif(not NODE, reason="node não instalado")
def test_a_situacao_da_ocorrencia_sem_volta_no_mes_e_no_periodo():
    js = ST[ST.index("const dh = "):ST.index("\n", ST.index("const dh = "))] + "\n" + ST[ST.index("// no período livre (D.per)"):ST.index("\nasync function pega(")]
    script = ("let D = {mes: null, per: null};\n" + js + "\nconst hm = hojeIso().slice(0, 7), o = []; D.mes = hm;\n"
              "o.push(aberta({mf: hm}, 'Parada agora', 'Em aberto no fim do mês'));\n"
              "D = {mes: '2026-10', per: null}; o.push(aberta({mf: '2026-10'}, 'Parada agora', 'Em aberto no fim do mês'));\n"
              "D = {mes: hm, per: {ini: '2026-10-15', fim: '2026-10-31'}}; o.push(aberta({mf: '2026-10'}, 'Parada agora', 'Em aberto no fim do mês'));\n"
              "o.push(aberta({mf: hm}, 'Parada agora', 'Em aberto no fim do mês')); o.push(ag('paradas agora', 'em aberto no fim do mês', 'sem volta'));\n"
              "console.log(JSON.stringify(o));")
    o = _node(script)
    assert o[0] == "Parada agora" and o[1] == "Em aberto no fim do mês"
    assert o[2] == "Em aberto em 31/10", "no período, a de um mês passado diz o dia em que o pacote dela terminou"
    assert o[3] == "Parada agora" and o[4] == "sem volta"
