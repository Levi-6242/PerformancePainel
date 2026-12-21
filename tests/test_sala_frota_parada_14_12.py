# -*- coding: utf-8 -*-
"""Frota parada = um evento da usina, com a perda marcada como estimada (14/12/2026).

Item 4 da revisão das Ocorrências da Sala (Levi, 12/12/2026: "faça uma revisão geral das ocorrências da sala de
controle"; 14/12: "Sim, item 4"). No pacote de 14/12 00:21, 2.151 das 5.740 paradas de tracker do mês levavam a marca
"maioria da frota parada" (158 dos 434 MWh), cada tracker uma parada própria e, quando não caíam no mesmo minuto, uma
linha do feed para cada grupo (Paranavaí em 11/12: 62 trackers em horas diferentes; Sarandi em 08/12: 35 às 06:20, 35 às
08:10, 3 às 10:40). A perda delas sai pelo fator fixo de 25%, porque sem a frota girando não há ângulo de referência.

A regra: o pacote diz os dias em que a régua deu metade ou mais da frota como parada (`trackers.frota_parada`, por
planta). O tracker cuja parada COMEÇA num dia assim entra na linha da frota daquele dia, uma por usina e dia; o que já
vinha parado e só atravessou o dia segue na linha dele. A perda calculada pelo fator fixo aparece com "≈". Nos
Recorrentes a frota é um equipamento só (a usina que para a frota em 5 ou mais dias vira caso), e o dia de frota não
conta como reincidência de cada tracker. Aqui as regras puras, rodadas no node, e a ligação delas na tela."""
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
const nf = n => Number(n).toLocaleString('pt-BR', {maximumFractionDigits: 0}), Z = '0', T = '-';
const D = {drill: {}};
const FEED = {tipo: '', sit: '', os: '', kmin: '', de: '', ate: ''}, feedPassaU = () => true, osLendo = () => false;
const osDaOc = (u, o) => o._os || [];
const UA = {u: 'Usina A', g: 'pv'};
const D2 = n => '2026-12-' + String(n).padStart(2, '0');
const SEM = 'sem ângulo (fator 25%)', FROTA = 'maioria da frota parada (sem referência de ângulo)';
// uma parada de tracker do pacote: dia e hora em que começou, a planta, as marcas da régua
const trk = (id, d, hora, o) => Object.assign({usina: 'Usina A', plant_id: '1', tracker: id, inicio: D2(d) + ' ' + hora, fim: D2(d) + ' 17:00',
  perda_kwh: 10, flags: [SEM, FROTA]}, o || {});
const pac = (rows, frota, eps) => ({eps: eps || {}, trkRows: rows, frota});
const res = o => ({k: o.k, t: o.t, ts: o.ts.map(e => e.id), ss: o.ss.length, frota: o.frota, est: o.est, kwh: o.kwh, aberta: o.aberta});
"""


def _node(js):
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    base = (APOIO + _bloco("const OC_TOL_MIN = ", "\n") + _bloco("const plu = ", "\n") + _bloco("const ocMin = ", "\n")
            + _bloco("const OCIX = ", "\n") + _bloco("function ocIx(", "return x; }\n")
            + _bloco("const FL_SEM_ANG = ", "\n") + _bloco("const frotaDe = ", "\n")
            + _bloco("const DESC = ", "\n") + _bloco("const scSegue = ", "\n")
            # o estado da parada é o que o worker publica (19/12/2026): a `ocorrenciasDe` lê pelo `trkAb`
            + _bloco("const trkAb = ", "\n")
            + _bloco("function ocorrenciasDe(", "\n}\n")
            + _bloco("const trkRot = ", "\n") + _bloco("const ocEquip = ", "\n") + _bloco("const ocOque = ", ' (juntos)" : "");\n')
            + _bloco("const ocPerda = ", "\n")
            + _bloco("const ocN = ", "\n") + _bloco("const REC_DIAS = ", "\n") + _bloco("const recChaves = ", "\n")
            + _bloco("function recModelo(", "\n}\n") + _bloco("function recCasos(", "\n}\n"))
    p = subprocess.run([node, "-e", base + js], capture_output=True, text=True, encoding="utf-8", timeout=60,
                       stdin=subprocess.DEVNULL)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def test_o_tracker_que_para_duas_vezes_no_dia_conta_uma_vez():
    """Barretos, 13/12/2026 (1º pacote da régua nova, 14/12 02:26): 46 paradas de 39 trackers no dia da frota, e a linha
    dizia "46 trackers" ao lado de "Frota parada: 39 de 63". O rótulo conta tracker, não parada (o sino da Sala, que
    também contava, saiu em 17/12/2026)."""
    r = _node("""const rows = []; for (let i = 1; i <= 6; i++) rows.push(trk('T' + i, 5, '06:20'));
      rows.push(trk('T1', 5, '10:00'), trk('T2', 5, '15:00', {fim: null}));
      const o = ocorrenciasDe(UA, pac(rows, {'1|2026-12-05': {n: 6, m: 8}}))[0];
      process.stdout.write(JSON.stringify({equip: ocEquip(o), paradas: o.ts.length, frota: o.frota, kwh: o.kwh}));""")
    assert r["paradas"] == 8 and r["kwh"] == 80                # as paradas e a perda seguem todas na linha
    assert r["equip"] == "6 trackers" and r["frota"] == {"n": 6, "m": 8, "ab": 1}


def test_o_dia_de_frota_parada_e_uma_linha_da_usina():
    # Sarandi, 08/12: 35 trackers às 06:20, 35 às 08:10 e 3 às 10:40 eram três linhas
    r = _node("""const dd = pac([trk('T1', 5, '06:20'), trk('T2', 5, '08:10'), trk('T3', 5, '10:40', {fim: null}),
        trk('T4', 6, '07:00', {flags: []}), trk('T5', 6, '07:05', {flags: []}), trk('T6', 6, '09:00', {flags: []})],
        {'1|2026-12-05': {n: 30, m: 40}});
      process.stdout.write(JSON.stringify(ocorrenciasDe(UA, dd).map(res)));""")
    assert [(o["t"], o["ts"]) for o in r] == [("2026-12-06 09:00", ["T6"]), ("2026-12-06 07:00", ["T4", "T5"]),
                                              ("2026-12-05 06:20", ["T1", "T2", "T3"])]
    frota = r[2]
    assert frota["frota"] == {"n": 30, "m": 40, "ab": 1} and frota["k"] == "2026-12-05|frota"
    assert frota["aberta"] is True and frota["kwh"] == 30
    assert r[0]["frota"] is None and r[1]["frota"] is None


def test_quem_ja_vinha_parado_e_so_atravessou_o_dia_da_frota_fica_na_linha_dele():
    # SMP100: 5 trackers parados havia 13 dias levavam a marca da frota por um dia do meio; não são o evento da usina
    r = _node("""const dd = pac([trk('T9', 4, '10:00'), trk('T1', 5, '06:20')], {'1|2026-12-05': {n: 30, m: 40}});
      process.stdout.write(JSON.stringify(ocorrenciasDe(UA, dd).map(res)));""")
    assert [(o["ts"], bool(o["frota"])) for o in r] == [(["T1"], True), (["T9"], False)]


def test_a_string_que_caiu_na_mesma_hora_nao_entra_na_linha_da_frota():
    r = _node("""const dd = pac([trk('T1', 5, '06:20')], {'1|2026-12-05': {n: 30, m: 40}},
        {'Usina A|Inversor 1': [{s: 'ST 01', ini: D2(5) + ' 06:25', fim: '', aberta: true, kwh: 4}]});
      process.stdout.write(JSON.stringify(ocorrenciasDe(UA, dd).map(res)));""")
    assert sorted((o["ss"], len(o["ts"]), bool(o["frota"])) for o in r) == [(0, 1, True), (1, 0, False)]


def test_pacote_sem_os_dias_de_frota_fica_como_era():
    # o mês montado antes de 14/12 não traz `frota_parada`: nada se deduz da marca da linha
    r = _node("""const dd = pac([trk('T1', 5, '06:20'), trk('T2', 5, '08:10'), trk('T3', 5, '10:40')], undefined);
      process.stdout.write(JSON.stringify(ocorrenciasDe(UA, dd).map(res)));""")
    assert [o["ts"] for o in r] == [["T3"], ["T2"], ["T1"]] and all(o["frota"] is None for o in r)


def test_duas_plantas_com_o_mesmo_nome_somam_a_frota_do_dia():
    r = _node("""const dd = pac([trk('T1', 5, '06:20'), trk('T1', 5, '06:30', {plant_id: '2'})],
        {'1|2026-12-05': {n: 30, m: 40}, '2|2026-12-05': {n: 12, m: 20}});
      process.stdout.write(JSON.stringify(ocorrenciasDe(UA, dd).map(res)));""")
    assert len(r) == 1 and r[0]["frota"] == {"n": 42, "m": 60, "ab": 0}


def test_a_perda_pelo_fator_fixo_sai_marcada_como_estimada():
    r = _node("""const dd = pac([trk('T1', 5, '06:20'), trk('T2', 5, '08:10', {flags: [FROTA], perda_kwh: 7}),
        trk('T7', 9, '07:00', {flags: [SEM], perda_kwh: 3}), trk('T8', 9, '11:00', {flags: [], perda_kwh: 5})], {'1|2026-12-05': {n: 30, m: 40}});
      const l = ocorrenciasDe(UA, dd);
      process.stdout.write(JSON.stringify({l: l.map(res), txt: l.map(ocPerda)}));""")
    com, sem_ang, frota = r["l"]
    assert (com["est"], com["kwh"]) == (0, 5) and r["txt"][0] == "5 kWh"
    assert (sem_ang["est"], sem_ang["kwh"]) == (3, 3)           # sem ângulo fora de dia de frota também é estimada
    assert "≈ 3 kWh" in r["txt"][1] and "estimada" in r["txt"][1] and "fator fixo de 25%" in r["txt"][1]
    assert (frota["est"], frota["kwh"]) == (10, 17)             # o T2 tem ângulo de outro dia: só os 10 kWh do T1
    assert "≈ 17 kWh" in r["txt"][2] and "10 kWh dela" in r["txt"][2]


def test_o_texto_da_linha_da_frota():
    r = _node("""const dd = pac([trk('T1', 5, '06:20'), trk('T2', 5, '08:10'), trk('T3', 5, '10:40', {fim: null}),
        trk('T4', 5, '10:41'), trk('T5', 5, '10:42'), trk('T6', 7, '09:00', {flags: []})], {'1|2026-12-05': {n: 30, m: 40}});
      const l = ocorrenciasDe(UA, dd);
      process.stdout.write(JSON.stringify(l.map(o => [ocEquip(o), ocOque(o)])));""")
    assert r[0] == ["Tracker T6", "1 tracker parado"]
    assert r[1] == ["5 trackers", "Frota parada: 30 de 40 trackers no dia · 1 segue parado"]


def test_nos_recorrentes_a_frota_e_um_equipamento_e_o_dia_dela_nao_conta_para_o_tracker():
    # Guatambu, dezembro: a frota parou junta em 01, 03, 07, 10 e 11; era lida como 70 trackers recorrentes
    r = _node("""const rows = [];
      [1, 3, 7, 10, 11].forEach(d => ['T1', 'T2', 'T3'].forEach(t => rows.push(trk(t, d, '16:50', d === 11 && t !== 'T3' ? {fim: null} : {}))));
      [2, 4, 5, 6].forEach(d => rows.push(trk('T1', d, '09:00', {flags: []})));           // T1: 4 dias dele + 5 de frota
      [2, 4, 5, 6, 8].forEach(d => rows.push(trk('T2', d, '11:00', {flags: []})));        // T2: 5 dias dele
      const fr = {}; [1, 3, 7, 10, 11].forEach(d => { fr['1|' + D2(d)] = {n: 3, m: 4}; });
      const dd = pac(rows, fr), l = ocorrenciasDe(UA, dd).map(o => ({u: UA, o, fk: o.k})), m = recModelo(l);
      const c = recCasos(m, dd)[0];
      FEED.tipo = 's'; const soStr = recCasos(m, dd).length; FEED.tipo = 't'; const soTrk = recCasos(m, dd).length; FEED.tipo = '';
      process.stdout.write(JSON.stringify({rec: [...m.rec].sort(), dob: m.dob.length, fica: m.fica.length,
        caso: {nt: c.nt, nfr: c.nfr, ns: c.ns, ab: c.ab, dias: c.dias.size, kwh: c.kwh, est: c.est,
               eq: c.eq.map(q => [q.tp, q.id, q.dias.size, q.par, q.ab])}, soStr, soTrk}));""")
    assert r["rec"] == ["Usina A|f|frota", "Usina A|t|T2"]       # o T1 tem só 4 dias dele: não é recorrente
    assert (r["dob"], r["fica"]) == (10, 4)                      # 5 linhas da frota + 5 do T2; ficam as 4 do T1
    c = r["caso"]
    assert (c["nfr"], c["nt"], c["ns"]) == (1, 1, 0)
    assert c["ab"] == 2                                          # T1 e T2 seguem parados da frota de 11/12
    assert sorted(c["eq"]) == [["f", "frota", 5, 5, True], ["t", "T2", 5, 5, False]]
    assert (c["kwh"], c["est"]) == (200, 150)                    # 15 paradas da frota a 10 kWh (estimadas) + 5 do T2
    assert (r["soStr"], r["soTrk"]) == (0, 1)                    # o filtro "Trackers" mostra a frota; "Strings" não


def test_a_os_do_caso_vale_para_a_frota():
    r = _node("""const rows = [];
      [1, 3, 7, 10, 11].forEach(d => rows.push(trk('T1', d, '16:50')));
      const fr = {}; [1, 3, 7, 10, 11].forEach(d => { fr['1|' + D2(d)] = {n: 3, m: 4}; });
      const dd = pac(rows, fr), l = ocorrenciasDe(UA, dd).map(o => ({u: UA, o, fk: o.k}));
      l[0].o._os = [{os: '900', st: 'Em processo', eq: 'T1', de: ['chamado do Nexus']}];
      const c = recCasos(recModelo(l), dd)[0];
      process.stdout.write(JSON.stringify(c.os.map(z => z.os)));""")
    assert r == ["900"]


def test_a_tela_liga_a_frota_do_pacote_as_ocorrencias():
    montar = _bloco("function montar(", "\n  return d;\n}\n")
    assert "frota_parada" in montar and "d.frota[" in montar                 # o pacote vira o mapa planta|dia
    feed = _bloco("function feedHtml() {", "\n  return h;\n}\n")
    assert "ocPerda(o)" in feed and "ocOque(o)" in feed
    assert "frota parada" in feed.lower() and "≈" in feed                    # a legenda acima da lista
    bloco = _bloco("function recBloco(", "\n}\n")
    assert 'q.tp === "f"' in bloco and "Frota da usina" in bloco
    # a aba Ocorrências da usina usa os mesmos textos do feed (antes tinha cópias próprias)
    aba = _bloco('} else if (ABA === "oc") {', '} else if (ABA === "cf") {')
    assert "ocEquip(o)" in aba and "ocOque(o)" in aba and "ocPerda(o)" in aba and "const equip = " not in aba
def test_o_sino_novas_saiu_da_sala():
    """Levi, 17/12/2026, com o print "Novas 982": "pode tirar essa porcaria aí, não usa isso não"."""
    assert 'id="sino"' not in TPL and "function sino()" not in TPL and "sinoN" not in TPL
    assert "function irAoNovo()" in TPL, "abrir a usina pela notificação do Nexus segue"
