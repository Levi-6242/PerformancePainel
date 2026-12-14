# -*- coding: utf-8 -*-
"""Reincidência num caso só, nas Ocorrências da Sala (13/12/2026).

Levi, 12/12/2026, pedindo a revisão das Ocorrências: "Se os dados são confiáveis, se não tem nenhum dado que fica se
repetindo ali diariamente. E aí a gente poderia unificar". Medido no pacote de 13/12 14:07: das 1.593 linhas do feed,
710 só tinham equipamento que para e volta em 5 ou mais dias do mês (o mesmo tracker, a mesma string, todo dia uma linha
nova). Visto o esboço com dado real (docs/mockups/ocorrencias-reincidencia), ele escolheu: "A, corte de 5 dias".

A regra: o equipamento (tracker ou string) que aparece em 5 ou mais DIAS do mês numa linha do feed é recorrente. A linha
só sai do feed quando TODO o equipamento dela é recorrente; a mista fica. Os recorrentes viram um caso por usina, num
bloco acima do feed. Aqui as regras puras, rodadas no node, e a ligação delas na tela."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
TPL = (RAIZ / "plataforma" / "templates" / "sala_controle.html").read_text(encoding="utf-8")


def _bloco(ini, fim):
    i = TPL.index(ini)
    return TPL[i:TPL.index(fim, i) + len(fim)]


APOIO = r"""
const natural = (a, b) => String(a).localeCompare(String(b), 'pt-BR', {numeric: true});
const FEED = {tipo: '', sit: '', os: '', kmin: '', de: '', ate: ''}, feedPassaU = u => !FEED.u || u.u === FEED.u, osLendo = () => false;
const osDaOc = (u, o) => o._os || [];
const U = {A: {u: 'Usina A', g: 'pv'}, B: {u: 'Usina B', g: 'pv'}};
const D2 = n => '2026-12-' + String(n).padStart(2, '0');
// uma linha do feed: trk = [[id, aberta, kwh]], str = [[inversor, string, aberta, kwh]]
const lin = (u, d, hora, trk, str, extra) => ({u: U[u], fk: u + d + hora, o: Object.assign({t: D2(d) + ' ' + hora, dia: D2(d), aberta: false, kwh: 0,
  invs: [...new Set((str || []).map(x => x[0]))],
  ts: (trk || []).map(x => ({id: x[0], aberta: !!x[1], kwh: x[2] || 0, fim: x[1] ? '' : D2(d)})),
  ss: (str || []).map(x => ({inv: x[0], s: x[1], aberta: !!x[2], kwh: x[3] || 0, fim: ''}))}, extra || {})});
"""


def _node(js):
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    base = (APOIO + _bloco("const ocN = ", "\n") + _bloco("const REC_DIAS = ", "\n") + _bloco("const recChaves = ", "\n")
            + _bloco("function recModelo(", "\n}\n") + _bloco("function recCasos(", "\n}\n"))
    p = subprocess.run([node, "-e", base + js], capture_output=True, text=True, encoding="utf-8", timeout=60,
                       stdin=subprocess.DEVNULL)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def test_o_corte_e_o_que_o_levi_escolheu():
    assert _node("process.stdout.write(JSON.stringify(REC_DIAS));") == 5


def test_cinco_dias_vira_caso_e_quatro_nao():
    r = _node("""const l = [];
      [1, 2, 3, 4, 5].forEach(d => l.push(lin('A', d, '07:10', [['TRK1']])));          // 5 dias: recorrente
      [1, 2, 3, 4].forEach(d => l.push(lin('A', d, '09:00', [['TRK2']])));             // 4 dias: não
      [1, 2, 3, 3, 4].forEach((d, i) => l.push(lin('A', d, '1' + i + ':00', [['TRK3']])));   // 5 paradas em 4 dias: não
      const m = recModelo(l);
      process.stdout.write(JSON.stringify({rec: [...m.rec], dob: m.dob.length, fica: m.fica.length,
        casos: m.casos.map(c => [c.u.u, c.eq.map(q => [q.tp, q.id, q.dias.size, q.par]), c.linhas.length])}));""")
    assert r["rec"] == ["Usina A|t|TRK1"]
    assert (r["dob"], r["fica"]) == (5, 9)                       # só as 5 linhas do TRK1 saem do feed
    assert r["casos"] == [["Usina A", [["t", "TRK1", 5, 5]], 5]]


def test_a_linha_mista_fica_no_feed_e_diz_quantos_sao_recorrentes():
    r = _node("""const l = [];
      [1, 2, 3, 4].forEach(d => l.push(lin('A', d, '07:10', [['TRK1']])));
      l.push(lin('A', 5, '07:10', [['TRK1'], ['TRK9']]));          // o recorrente caiu junto com um tracker novo
      const m = recModelo(l), mista = l[4];
      process.stdout.write(JSON.stringify({dob: m.dob.length, fica: m.fica.map(i => i.fk), nrec: m.nrec(mista), dias: m.casos[0].eq[0].dias.size}));""")
    assert r["dob"] == 4 and r["fica"] == ["A507:10"]            # a linha de 05/12 fica inteira
    assert r["nrec"] == 1 and r["dias"] == 5                     # e o dia dela conta para o caso do TRK1


def test_um_caso_por_usina_com_parados_agora_ultima_parada_e_perda():
    r = _node("""const l = [];
      [1, 2, 3, 4].forEach(d => { l.push(lin('A', d, '07:10', [['TRK1', 0, 10]])); l.push(lin('A', d, '10:00', null, [['Inversor 1', 'PV3', 0, 5]])); l.push(lin('B', d, '08:00', [['TRK1', 0, 1]])); });
      l.push(lin('A', 6, '07:30', [['TRK1', 1, 12]]));              // o TRK1 da A segue parado
      l.push(lin('A', 6, '10:00', null, [['Inversor 1', 'PV3', 0, 5]], {_os: [{os: '900', st: 'Em Processo', eq: 'Inversor 1', strings: 'String 3'}]}));
      l.push(lin('B', 7, '08:00', [['TRK1', 0, 1]]));               // o mesmo nome de tracker, outra usina: outro caso
      const c = recCasos(recModelo(l), null);
      process.stdout.write(JSON.stringify(c.map(x => [x.u.u, x.nt, x.ns, x.ab, x.ult, Math.round(x.kwh), x.dias.size, x.os.map(o => o.os)])));""")
    assert r == [["Usina A", 1, 1, 1, "2026-12-06 10:00", 77, 5, ["900"]],      # com parado agora vem primeiro
                 ["Usina B", 1, 0, 0, "2026-12-07 08:00", 5, 5, []]]


def test_a_os_do_caso_e_a_do_equipamento_recorrente_mesmo_em_linha_mista():
    """Aparecida 3, 13/12/2026: a OS 17610 estava numa linha de 34 trackers em que 24 eram recorrentes. A OS do tracker
    recorrente é do caso; a do tracker novo, que só caiu junto, não; a OS de string que cita outra string também não."""
    r = _node("""const l = [];
      [1, 2, 3, 4].forEach(d => { l.push(lin('A', d, '07:10', [['TRK1']])); l.push(lin('B', d, '09:00', null, [['Inversor 1', 'PV3']])); });
      l.push(lin('A', 5, '07:10', [['TRK1'], ['TRK9']], null, {_os: [{os: '17610', st: 'Em processo', eq: 'TRK1'}, {os: '555', st: 'Em processo', eq: 'TRK9'}]}));
      l.push(lin('B', 5, '09:00', null, [['Inversor 1', 'PV3'], ['Inversor 1', 'PV7']], {_os: [{os: '700', st: 'Em Processo', eq: 'Inversor 1', strings: 'String 7'}, {os: '701', st: 'Em Processo', eq: 'Inversor 1', strings: 'Strings 3 e 7'}, {os: '702', st: '', eq: 'Inversor 1'}]}));
      const c = recCasos(recModelo(l), null);
      process.stdout.write(JSON.stringify(c.map(x => [x.u.u, x.os.map(o => o.os).sort()])));""")
    assert r == [["Usina A", ["17610"]], ["Usina B", ["701", "702"]]]


def test_os_filtros_do_feed_valem_para_os_casos():
    r = _node("""const l = [];
      [1, 2, 3, 4, 5].forEach(d => { l.push(lin('A', d, '07:10', [['TRK1', d === 5, 10]])); l.push(lin('A', d, '10:00', null, [['Inversor 1', 'PV3', 0, 5]], d === 5 ? {_os: [{os: '900', st: '', eq: 'Inversor 1'}]} : {}));
        l.push(lin('B', d, '08:00', [['TRK1', 0, 1]])); });
      const m = recModelo(l), nomes = () => recCasos(m, null).map(x => x.u.u + ':' + x.nt + '+' + x.ns), out = {};
      out.tudo = nomes();
      FEED.tipo = 's'; out.strings = nomes(); FEED.tipo = '';
      FEED.sit = 'ab'; out.abertos = nomes(); FEED.sit = 'volt'; out.voltaram = nomes(); FEED.sit = '';
      FEED.os = 'com'; out.comOs = nomes(); FEED.os = 'sem'; out.semOs = nomes(); FEED.os = '';
      FEED.kmin = '50'; out.kmin = nomes(); FEED.kmin = '';
      FEED.u = 'Usina B'; out.usina = nomes(); FEED.u = '';
      FEED.de = '2026-12-06'; out.fora = nomes(); FEED.de = '';
      process.stdout.write(JSON.stringify(out));""")
    assert r["tudo"] == ["Usina A:1+1", "Usina B:1+0"]
    assert r["strings"] == ["Usina A:0+1"]                        # só as strings do caso
    assert r["abertos"] == ["Usina A:1+1"] and r["voltaram"] == ["Usina B:1+0"]
    assert r["comOs"] == ["Usina A:1+1"] and r["semOs"] == ["Usina B:1+0"]
    assert r["kmin"] == ["Usina A:1+1"]                           # 75 kWh no mês contra 5
    assert r["usina"] == ["Usina B:1+0"]
    assert r["fora"] == []                                        # nenhuma parada de 06/12 em diante


def test_a_tela_liga_o_bloco_acima_do_feed_e_o_numero_da_aba():
    feed = _bloco("function feedHtml() {", "\n  let dia = \"\";")
    assert "recModelo(tudo)" in feed and "feedFiltra(rm.fica, dd)" in feed      # a lista é a que sobrou
    assert feed.index('FEED.vis === "cards"') < feed.index("recBloco(")         # os cards seguem como estão
    assert feed.index("recBloco(") < feed.index('class="fres"')                 # o bloco vem antes da contagem e da lista
    bloco = _bloco("function recBloco(", "\n}\n")
    assert "<table>" in bloco and 'data-reccaso="' in bloco and 'data-recmais="1"' in bloco
    assert "pulsa" not in bloco                                                 # número neutro, sem pulsar (10/12/2026)
    i = TPL.index("function abasVg(")
    assert "recModelo(feedTodas(D)).fica" in TPL[i:TPL.index("\n}\n", i)]       # o número da aba é o da lista
    assert 'q("[data-reccaso]")' in TPL and 'q("[data-recmais]")' in TPL
    # o equipamento do caso leva à aba da usina (a curva e a OS dele), pelo clique que a tela já tem
    # (14/12/2026: a frota parada, tp "f", também abre nos trackers; só a string abre no inversor)
    assert 'data-pa="${q.tp === "s" ? "str" : "trk"}"' in bloco
