# -*- coding: utf-8 -*-
"""Ocorrências da Sala: tracker sem comunicação, desconsiderar e ligar a OS (14/12/2026).

Levi, 14/12/2026, vendo as Ocorrências depois da revisão: "os trackers sem comunicação tem que estar ali, tá? E aí e
também tem que ter a opção da pessoa desconsiderar ocorrência, que aí a gente vai usar para os cálculos de relatório, e
também a opção da pessoa ligar a um OS, tá certo? E aí ter essas ligações de OS também automático. Então, tá tendo uma
ocorrência, eu criei um OS de recomposição de string, de tracker parado, já vai ligar direto".

Medido no pacote de 14/12 10:02: 320 trackers sem comunicação em 45 usinas, nenhum na lista (a régua os tira das paradas
desde 08/09 e a tela só lia as paradas); 781 paradas de tracker em aberto e só 32 com chamado ligado, com a OS de
"Verificação de Tracker Parado" já aberta no ativo do tracker no Fracttal (Coração 1 TRK34: 18650, 19525 e 19600).

Aqui as regras da tela, rodadas no node, e a ligação delas no template."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
TPL = (RAIZ / "plataforma" / "templates" / "sala_controle.html").read_text(encoding="utf-8")
FV = (RAIZ / "plataforma" / "falhas_vinculos.py").read_text(encoding="utf-8")


def _bloco(ini, fim):
    i = TPL.index(ini)
    return TPL[i:TPL.index(fim, i) + len(fim)]


APOIO = r"""
const natural = (a, b) => String(a).localeCompare(String(b), 'pt-BR', {numeric: true});
const nf = n => Number(n).toLocaleString('pt-BR', {maximumFractionDigits: 0}), Z = '0', T = '-';
const esc = s => String(s), dm = d => d.slice(8, 10) + '/' + d.slice(5, 7);
const D = {drill: {}}, HOJE = '2026-12-14';
const FEED = {tipo: '', sit: '', os: '', kmin: '', de: '', ate: ''}, feedPassaU = () => true;
let FEEDCH = {d: {chamados: {}, por_usina: {}}}, FEEDVIN = {d: {vinculos: [], desligados: []}}, OSVER = 0;
const UA = {u: 'Usina A', g: 'pv'};
const D2 = n => '2026-12-' + String(n).padStart(2, '0');
// uma parada de tracker do pacote
const trk = (id, d, hora, o) => Object.assign({chave: 'pv|Usina A|' + id + '|' + D2(d), fonte: 'pv', usina: 'Usina A', plant_id: '1', tracker: id,
  inicio: D2(d) + ' ' + hora, fim: D2(d) + ' 17:00', perda_kwh: 10, flags: []}, o || {});
// um tracker sem comunicação do pacote: do dia `de` ao dia `ate`
const sc = (id, de, ate, o) => Object.assign({fonte: 'pv', plant_id: '1', usina: 'Usina A', tracker: id, dias: ate - de + 1, de: D2(de), ate: D2(ate)}, o || {});
// um episódio de string como a `montar` guarda
const ep = (s, d, o) => Object.assign({s, d0: D2(d), d1: D2(d), ini: D2(d) + ' 08:00', fim: D2(d) + ' 15:00', aberta: false, kwh: 5, antes: false,
  k: 's|Usina A|Inversor 1|' + s + '|' + D2(d), f: 'pv', pid: '1', ch: 'pv|Usina A|Inversor 1|' + s + '|' + D2(d)}, o || {});
const pac = o => Object.assign({eps: {}, trkRows: [], frota: {}, semCom: [], trkOs: {}, osMes: {}, ultT: '2026-12-14', iniT: '2026-12-01'}, o || {});
const res = o => ({k: o.k, dia: o.dia, ts: o.ts.map(e => e.id), sc: o.sc.map(e => e.id), ss: o.ss.map(e => e.s), aberta: o.aberta, fim: o.fim, kwh: o.kwh, antes: o.antes});
const sai = x => process.stdout.write(JSON.stringify(x));
"""


def _node(js):
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    base = (APOIO + _bloco("const OC_TOL_MIN = ", "\n") + _bloco("const plu = ", "\n") + _bloco("const ocMin = ", "\n")
            + _bloco("const addDia = ", "\n")
            + _bloco("const OS_TRK_DIAS_ANTES = ", "\n") + _bloco("const DESC = ", "\n") + _bloco("const scSegue = ", "\n")
            + _bloco("const OCIX = ", "\n") + _bloco("function ocIx(", "return x; }\n")
            + _bloco("const FL_SEM_ANG = ", "\n") + _bloco("const frotaDe = ", "\n")
            # o estado da parada é o que o worker publica (19/12/2026): a `ocorrenciasDe` lê pelo `trkAb`
            + _bloco("const trkAb = ", "\n")
            + _bloco("function ocorrenciasDe(", "\n}\n")
            + _bloco("const ocNumInv = ", "\n") + _bloco("function osDoInversor(", "\n}\n")
            + _bloco("const ocN = ", "\n") + _bloco("const ocTrk = ", "\n") + _bloco("function osDaOc(", "\n}\n")
            + _bloco("const osLendo = ", "\n") + _bloco("function alvosDaOc(", "\n}\n") + _bloco("const descChaves = ", "\n")
            + _bloco("const trkRot = ", "\n") + _bloco("const scOque = ", "\n") + _bloco("const ocEquip = ", "\n")
            + _bloco("const ocOque = ", ' (juntos)" : "");\n') + _bloco("const ocPerda = ", "\n")
            + _bloco("function feedFiltra(", "\n")[:0]            # (o filtro vem inteiro abaixo)
            + _bloco("function feedFiltra(", "osDaOc(u, o, dd).length > 0))); }\n")
            + _bloco("const REC_DIAS = ", "\n") + _bloco("const recChaves = ", "\n") + _bloco("function recModelo(", "\n}\n"))
    p = subprocess.run([node, "-e", base + js], capture_output=True, text=True, encoding="utf-8", timeout=60,
                       stdin=subprocess.DEVNULL)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


# ── 1. os trackers sem comunicação ────────────────────────────────────────────────────────────────────────────────
def test_sem_comunicacao_e_uma_linha_por_usina_e_dia_em_que_ficou_mudo():
    """Altair, 03/12/2026: 54 trackers mudos desde o mesmo dia eram zero linha. Uma linha por usina e dia de início, com
    quem segue mudo; sem perda (a régua não calcula perda de tracker sem leitura) e fora dos Recorrentes."""
    r = _node("""const dd = pac({trkRows: [trk('T9', 3, '07:00')],
        semCom: [sc('T1', 3, 4, {segue: false}), sc('T2', 3, 3, {segue: false}), sc('T10', 3, 4, {segue: false}),
                 sc('T3', 12, 14, {segue: true}), sc('T4', 12, 13, {segue: false})]});
      const l = ocorrenciasDe(UA, dd), m = recModelo(l.map(o => ({u: UA, o})));
      sai({l: l.map(res), equip: l.map(ocEquip), oque: l.map(ocOque), perda: l.map(ocPerda), fica: m.fica.length, dob: m.dob.length,
           segue: l[0].sc.map(e => e.segue), det: l[0].sc[0]});""")
    assert [(o["k"], o["sc"], o["aberta"], o["fim"]) for o in r["l"]] == [
        ("2026-12-12|semcom", ["T3", "T4"], True, ""),
        ("2026-12-03 07:00|T9", [], False, "2026-12-03 17:00"),          # a parada do dia vem antes da linha dos mudos
        ("2026-12-03|semcom", ["T1", "T2", "T10"], False, "2026-12-04")]
    assert r["l"][0]["ts"] == [] and r["l"][0]["ss"] == [] and r["l"][0]["kwh"] == 0
    assert r["equip"][0] == "T3, T4" or r["equip"][0] == "Tracker T3, Tracker T4"
    assert r["oque"][0] == "2 trackers sem comunicação · 1 segue" and r["oque"][2] == "3 trackers sem comunicação"
    assert "—" in r["perda"][0] and "kWh" not in r["perda"][0]
    assert r["segue"] == [True, False] and r["det"]["ate"] == "2026-12-14" and r["det"]["dias"] == 3
    assert r["fica"] == 3 and r["dob"] == 0                       # sem comunicação não vira caso recorrente


def test_o_segue_vem_do_pacote_e_sem_a_marca_vale_o_ultimo_dia_do_periodo():
    # o pacote montado antes da marca: segue quem estava mudo no último dia do período; o mudo desde o 1º dia "ou antes"
    r = _node("""const l = ocorrenciasDe(UA, pac({semCom: [sc('T1', 1, 14), sc('T2', 1, 13)]}));
      sai({segue: l[0].sc.map(e => e.segue), aberta: l[0].aberta, antes: l[0].antes, n: l.length});""")
    assert r == {"segue": [True, False], "aberta": True, "antes": True, "n": 1}


def test_o_filtro_de_tipo_separa_os_sem_comunicacao():
    r = _node("""const dd = pac({trkRows: [trk('T9', 3, '07:00')], semCom: [sc('T1', 3, 4)], eps: {'Usina A|Inversor 1': [ep('PV1', 5)]}});
      const l = ocorrenciasDe(UA, dd).map(o => ({u: UA, o})), k = t => { FEED.tipo = t; return feedFiltra(l, dd).map(i => i.o.k); };
      sai({todas: k(''), s: k('s'), t: k('t'), c: k('c')});""")
    assert len(r["todas"]) == 3 and len(r["s"]) == 1 and r["t"] == ["2026-12-03 07:00|T9"] and r["c"] == ["2026-12-03|semcom"]
    assert '["c", "Sem comunicação"]' in TPL


# ── 2. desconsiderar ──────────────────────────────────────────────────────────────────────────────────────────────
def test_a_ocorrencia_desconsiderada_sai_da_lista_na_hora():
    """A pessoa desconsidera e a linha some sem esperar a próxima volta do pacote (até 30 min): a tela tira pelas chaves
    que o servidor guarda. A linha de vários equipamentos perde só o que foi desconsiderado."""
    r = _node("""const dd = pac({trkRows: [trk('T1', 3, '07:00'), trk('T2', 3, '07:05'), trk('T3', 6, '09:00')],
        eps: {'Usina A|Inversor 1': [ep('PV1', 5), ep('PV2', 5)]}});
      const antes = ocorrenciasDe(UA, dd).map(res), ch = ocorrenciasDe(UA, dd).map(descChaves);
      DESC.t.add('pv|Usina A|T3|2026-12-06'); DESC.t.add('pv|Usina A|T1|2026-12-03'); DESC.s.add('pv|Usina A|Inversor 1|PV1|2026-12-05');
      sai({antes, ch, depois: ocorrenciasDe(UA, dd).map(res)});""")
    assert [(o["ts"], o["ss"]) for o in r["antes"]] == [(["T3"], []), ([], ["PV1", "PV2"]), (["T1", "T2"], [])]
    assert r["ch"][1] == {"strings": ["pv|Usina A|Inversor 1|PV1|2026-12-05", "pv|Usina A|Inversor 1|PV2|2026-12-05"], "trackers": []}
    assert r["ch"][2] == {"strings": [], "trackers": ["pv|Usina A|T1|2026-12-03", "pv|Usina A|T2|2026-12-03"]}
    assert [(o["ts"], o["ss"], o["kwh"]) for o in r["depois"]] == [([], ["PV2"], 5), (["T2"], [], 10)]


def test_o_tracker_sem_comunicacao_nao_tem_o_que_desconsiderar():
    # não entra na conta do mês (a régua já o tirou): a linha não leva chave e a tela não mostra o botão
    r = _node("""sai(ocorrenciasDe(UA, pac({semCom: [sc('T1', 3, 4)]})).map(descChaves));""")
    assert r == [{"strings": [], "trackers": []}]
    i = TPL.index("data-fddesc=")
    assert "descTem(o)" in TPL[TPL.rindex("\n", 0, i):i]


# ── 3 e 4. a OS da ocorrência: o índice do Fracttal, o vínculo à mão e o desligado ────────────────────────────────
OS_TRK = """const os_ = (n, ev, o) => Object.assign({os: String(n), status: 'Em andamento', tipo: 'Corretiva', data_evento: ev,
        descricao: '[Tracker] - Verificação de Tracker Parado', code: 'USA100-ETKR1.100', fonte: 'pv', plant_id: '1', tracker: 'T1'}, o || {});
      const oss = l => ({'pv|1|T1': l});
      const de = (rows, l, semCom) => { OSVER++; const dd = pac({trkRows: rows, trkOs: oss(l), semCom: semCom || []});
        return ocorrenciasDe(UA, dd).map(o => osDaOc(UA, o, dd).map(x => ({os: x.os, de: x.de, st: x.st, tp: x.tp, alvos: x.alvos, grav: !!x.grav}))); };"""


def test_a_os_de_tracker_parado_aparece_sozinha_pelo_indice_do_pacote():
    """Coração 1 TRK34: a OS de Verificação de Tracker Parado do ativo do tracker aparece na ocorrência sem ninguém
    ligar. A janela é a do vínculo automático do servidor: o evento da OS de 7 dias antes do início de verdade até a
    volta."""
    r = _node(OS_TRK + """
      const C = {status: 'Concluída'};
      sai({aberta: de([trk('T1', 10, '08:00', {fim: null})], [os_(100, '2026-12-02', C), os_(101, '2026-12-03', C), os_(102, '2026-12-13')]),
           voltou: de([trk('T1', 10, '08:00', {fim: D2(11)})], [os_(98, '2026-11-01'), os_(101, '2026-12-05'), os_(102, '2026-12-12')]),
           desde: de([trk('T1', 1, '06:00', {fim: null, desde: '2026-11-07 09:10'})], [os_(90, '2026-10-30', C), os_(91, '2026-10-31', C), os_(92, '2026-11-20')]),
           // Sete Lagoas Tracker 1.58: parado desde 07/11, a OS 17480 em andamento desde 25/10 e a 17262 concluída em 14/10
           antiga: de([trk('T1', 1, '07:40', {fim: null, desde: '2026-11-07 09:10'})], [os_(17480, '2026-10-25'), os_(17262, '2026-10-14', C)]),
           outro: de([trk('T2', 10, '08:00', {fim: null})], [os_(101, '2026-12-09')])});""")
    assert [x["os"] for x in r["aberta"][0]] == ["102", "101"]            # a 100, concluída, é de 8 dias antes: fora
    # a OS ainda aberta no ativo do tracker que segue parado é a dele, por mais antiga; a que já voltou não a leva (98)
    assert [x["os"] for x in r["antiga"][0]] == ["17480"]
    a = r["aberta"][0][0]
    assert a["de"] == ["Fracttal"] and a["tp"] == "Corretiva" and a["grav"] is False
    assert a["alvos"] == [{"tipo": "trackers", "fonte": "pv", "plant_id": "1", "equipamento": "T1", "dia_inicio": "2026-12-10"}]
    assert [x["os"] for x in r["voltou"][0]] == ["101"]                   # a 102 é de depois da volta
    assert [x["os"] for x in r["desde"][0]] == ["92", "91"]               # conta do início de verdade (07/11), não do dia 1
    assert r["outro"] == [[]]
    assert re.search(r"^DIAS_ANTES_OS = (\d+)", FV, re.M).group(1) == re.search(r"const OS_TRK_DIAS_ANTES = (\d+)", TPL).group(1)


def test_a_os_do_tracker_sem_comunicacao_tambem_aparece():
    r = _node(OS_TRK + """
      sai({segue: de([], [os_(101, '2026-12-01'), os_(102, '2026-12-13')], [sc('T1', 5, 14, {segue: true})]),
           voltou: de([], [os_(101, '2026-12-06'), os_(102, '2026-12-13')], [sc('T1', 5, 8, {segue: false})])});""")
    assert [x["os"] for x in r["segue"][0]] == ["102", "101"]
    assert r["segue"][0][0]["alvos"][0]["dia_inicio"] == "2026-12-05"
    assert [x["os"] for x in r["voltou"][0]] == ["101"]


def test_a_os_desligada_pela_pessoa_nao_volta_pelo_indice():
    """Quem desliga uma OS que o índice apontou grava a decisão no livro; a leitura traz os desligados e a tela não
    mostra de novo (nem a de string, que vem do `strings_os`)."""
    r = _node(OS_TRK + """
      const rows = [trk('T1', 10, '08:00', {fim: null})], l = [os_(101, '2026-12-09'), os_(102, '2026-12-12')];
      const antes = de(rows, l)[0].map(x => x.os);
      FEEDVIN.d.desligados = [{tipo: 'trackers', fonte: 'pv', plant_id: '1', equipamento: 'T1', dia_inicio: '2026-12-10', os: 102}];
      const depois = de(rows, l)[0].map(x => x.os);
      // string: a OS do inversor no índice do mês, desligada à mão
      OSVER++; const dd = pac({eps: {'Usina A|Inversor 1': [ep('PV1', 5)]}, osMes: {'Usina A|Inversor 1': [{os: '300', status: 'Em andamento', data_evento: '2026-12-05', strings: ''}]}});
      const o = ocorrenciasDe(UA, dd)[0], s0 = osDaOc(UA, o, dd).map(x => ({os: x.os, alvos: x.alvos}));
      FEEDVIN.d.desligados.push({tipo: 'strings', fonte: 'pv', plant_id: '1', equipamento: 'Inversor 1', dia_inicio: '2026-12-05', os: 300});
      OSVER++; sai({antes, depois, s0, s1: osDaOc(UA, o, dd).length});""")
    assert r["antes"] == ["102", "101"] and r["depois"] == ["101"]
    assert r["s0"] == [{"os": "300", "alvos": [{"tipo": "strings", "fonte": "pv", "plant_id": "1", "equipamento": "Inversor 1",
                                              "dia_inicio": "2026-12-05"}]}]
    assert r["s1"] == 0


def test_o_vinculo_gravado_do_tracker_sem_comunicacao_aparece_e_pode_ser_desligado():
    r = _node(OS_TRK + """
      FEEDVIN.d.vinculos = [{tipo: 'trackers', fonte: 'pv', plant_id: '1', equipamento: 'T1', dia_inicio: '2026-12-05', os: 555, origem: 'forcado'}];
      sai(de([], [], [sc('T1', 5, 14, {segue: true})])[0]);""")
    assert [(x["os"], x["de"], x["grav"]) for x in r] == [("555", ["vínculo gravado"], True)]
    assert r[0]["alvos"][0] == {"tipo": "trackers", "fonte": "pv", "plant_id": "1", "equipamento": "T1", "dia_inicio": "2026-12-05"}


def test_ligar_a_mao_vale_para_todos_os_equipamentos_da_ocorrencia():
    """O nº da OS digitado liga a OS a cada equipamento da linha: o inversor (pelo 1º dia da string dele na linha) e cada
    tracker; o tracker que parou duas vezes no dia entra uma vez."""
    r = _node("""const dd = pac({trkRows: [trk('T1', 5, '08:00'), trk('T2', 5, '08:03'), trk('T1', 5, '08:06')],
        eps: {'Usina A|Inversor 1': [ep('PV1', 5), ep('PV2', 5)], 'Usina A|Inversor 2': [ep('PV9', 5, {f: '', pid: ''})]},
        semCom: [sc('T7', 2, 3)]});
      sai(ocorrenciasDe(UA, dd).map(alvosDaOc));""")
    assert r[0] == [
        {"tipo": "strings", "fonte": "pv", "plant_id": "1", "equipamento": "Inversor 1", "dia_inicio": "2026-12-05"},
        # o Inversor 2 veio sem fonte nem planta (pacote antigo): não há como gravar o vínculo dele, e ele fica de fora
        {"tipo": "trackers", "fonte": "pv", "plant_id": "1", "equipamento": "T1", "dia_inicio": "2026-12-05"},
        {"tipo": "trackers", "fonte": "pv", "plant_id": "1", "equipamento": "T2", "dia_inicio": "2026-12-05"}]
    assert r[1] == [{"tipo": "trackers", "fonte": "pv", "plant_id": "1", "equipamento": "T7", "dia_inicio": "2026-12-02"}]


# ── a ligação na tela ─────────────────────────────────────────────────────────────────────────────────────────────
def test_a_tela_liga_as_pecas():
    # a `montar` guarda o que o pacote traz
    i = TPL.index("  d.trkRows = fal.trackers.rows || [];")
    trecho = TPL[i:i + 1500]
    assert "d.semCom = fal.trackers.sem_comunicacao || []" in trecho and "fal.trackers_os" in trecho
    assert "ch: e.chave ||" in TPL                                         # a chave do episódio de string, do pacote
    # a sub-usina leva o nome dela também nos sem comunicação
    assert "sem_comunicacao: ((fal.trackers || {}).sem_comunicacao || []).map(ren)" in TPL
    # as rotas: as que já existem (a conta do mês e o livro do Nexus), nenhuma nova
    assert '"/api/painel/falhas/desconsiderar"' in TPL and '"/api/painel/falhas/desconsideradas"' in TPL
    assert 'grava("/api/painel/falhas/vinculos"' in TPL
    # os botões só para quem grava
    for marca in ("data-fddesc=", "data-osliga=", "data-osdesl=", "data-osdig=", "data-descdev="):
        j = TPL.index(marca)
        linha = TPL[TPL.rindex("\n", 0, j):TPL.index("\n", j)]
        assert "PODE" in linha or "PODE" in TPL[TPL.rindex("\n", 0, TPL.rindex("\n", 0, j)):j], marca
    # o nº da OS é digitável (a regra de ouro) e a busca no Fracttal segue só no clique
    assert 'inputmode="numeric"' in TPL[TPL.index("data-osdig="):TPL.index("data-osdig=") + 400]
    assert TPL.count('"/api/painel/falhas/os?"') == 1 and "data-fdfrac" in TPL
    # o lote do vínculo e o do desconsiderar cabem nos limites do servidor
    app_py = (RAIZ / "plataforma" / "app.py").read_text(encoding="utf-8")
    assert int(re.search(r"const VINC_LOTE = (\d+)", TPL).group(1)) <= int(re.search(r"^FALHAS_VINC_LOTE_MAX = (\d+)", app_py, re.M).group(1))
    assert int(re.search(r"const DESC_LOTE = (\d+)", TPL).group(1)) <= int(re.search(r"^FALHAS_DESC_LOTE_MAX = (\d+)", app_py, re.M).group(1))
