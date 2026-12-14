# -*- coding: utf-8 -*-
"""A curva das strings pelo logger do COS SEMPRE que a usina tem logger (Levi, 11/12/2026).

"O COS, na parte de monitoramento, guarda os dados de string até 90 dias, e a gente não está aproveitando esse dado [...]
para o histórico às vezes demora uns 15, 10, 20 segundos, sendo que quando eu abro lá no monitoramento do COS é muito
rápido. Algo de errado está sendo feito." E, à proposta: "Sim, tem que fazer. A curva das strings, se tem no COS, tem
que aparecer aí na sala de controle."

Medido em produção nesse dia (só leitura): das 147 usinas que a Sala lê da API PV, 106 têm logger no COS; dos 846
inversores delas, 686 casavam pelo nome com um do logger e só 374 tinham a prova guardada. O resto ia à API PV, que
baixa o dia da usina inteira (Cambé, 20 inversores: 14,4 s na primeira vez). E 160 inversores do logger não casam pelo
nome (a Tupi Paulista: o logger numera pelo endereço, "INV11" a "INV20", e a API PV chama "Inversor 1.1" a "1.10").

A regra nova roda de verdade aqui (no node):
- com par pelo nome, a curva vem do logger HOJE também, sem esperar a prova (que virou etiqueta no rodapé do gráfico);
- só fica na fonte o inversor em que as duas leituras DISCORDARAM, agora ou na última conclusiva (a Rodrigues 1);
- o inversor do logger SEM par não some quando a fonte responde: fica num quadro próprio na aba Strings, com os nomes e
  a numeração do logger e a curva no clique. Ligar pela ordem continua proibido (17/11/2026).
"""
import json
import os
import shutil
import subprocess

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SALA = open(os.path.join(RAIZ, "plataforma", "templates", "sala_controle.html"), encoding="utf-8").read()
NODE = shutil.which("node")
sem_node = pytest.mark.skipif(not NODE, reason="node não instalado")


def _trecho(ini, fim):
    a = SALA.index(ini)
    return SALA[a:SALA.index(fim, a)]


def _node(script, tmp_path):
    arq = tmp_path / "t.js"                      # por arquivo: o trecho da tela não cabe na linha de comando do Windows
    arq.write_text(script, encoding="utf-8")
    r = subprocess.run([NODE, str(arq)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


IV = {"n": "Inversor 1.3", "s": [["Ipv1", 8.8, "ativa"], ["Ipv2", 9.1, "ativa"], ["Ipv3", 0, "sem_corrente"],
                                  ["Ipv4", 8.9, "ativa"], ["Ipv5", 4.0, "baixa_perf"], ["Ipv6", 8.7, "ativa"]]}
CERTO = [[1, 8.9], [2, 9.0], [3, 0], [4, 9.1], [5, 4.1], [6, 8.6]]
TROCADO = [[1, 8.9], [2, 0], [3, 9.0], [4, 9.1], [5, 4.1], [6, 8.6]]         # a 2 e a 3 trocadas: discordam
NOITE = [[1, 0], [2, 0], [3, 0], [4, 0], [5, 0], [6, 0]]
HOJE = "2026-12-11"


def _curva(casos, tmp_path):
    """casos: [{dia, ss (o logger agora), conf (a guardada no servidor)}] → o que o `curvaCos` de verdade devolve."""
    js = (_trecho("const chaveInv = n =>", "function invsCos(u, nomes)") + "\n"
          + _trecho("const CONFG = {};", "\nasync function curvaCos(") + "\n"
          + _trecho("async function curvaCos(u, dr, invNome, dia) {", "\n}\n") + "\n}\n")
    stubs = """
const HOJE = "%s", dm = d => d.slice(8) + "/" + d.slice(5, 7);
let COS = {usinas: []}, COSI = {cartoes: []}, CASO = null; const PEDIDOS = [];
const lerCos = async () => {}, lerCosInv = async () => {};
const cosDe = u => [{fonte: "SCADA Grid"}];
const paresCos = (u, dr) => ({porNome: true, pares: [{iv: dr.inv[0], s: {id: "cmb:3", nome: "INV03", logger: "Cambé", ss: CASO.ss}}]});
const nexusPega = async url => { PEDIDOS.push(url); return {ok: 1}; };
const cosCurvaDe = r => !r.ok ? null : CASO.zerada ? {s: {"String 1": [["10:00", "10:05"], [0, 0]], "String 2": [["10:00", "10:05"], [0, null]]}, passo: 5}
  : {s: {"String 1": [["10:00"], [8.9]]}, passo: 5};
const pega = async url => ({conferencia: CASO.conf || {}});
""" % HOJE
    corpo = """
(async () => { const out = [];
  for (const c of CASOS) { CASO = c; for (const k in CONFG) delete CONFG[k];
    const r = await curvaCos({u: "Cambé", g: "thopen-pv", pid: 18747343}, {inv: [IV]}, "Inversor 1.3", c.dia);
    out.push(r && r.s ? {curva: true, semConf: r.cos.semConf} : {curva: false, porque: r.porque}); }
  console.log(JSON.stringify({out, pedidos: PEDIDOS})); })();
"""
    return _node(stubs + js + "\nconst IV = " + json.dumps(IV) + ", CASOS = " + json.dumps(casos) + ";\n" + corpo, tmp_path)


@sem_node
def test_hoje_sem_prova_a_curva_ja_vem_do_logger(tmp_path):
    r = _curva([{"dia": HOJE, "ss": NOITE},                         # nunca conferido, e agora não dá para conferir
                {"dia": HOJE, "ss": CERTO},                         # conferido agora
                {"dia": "2026-11-02", "ss": NOITE}], tmp_path)      # 39 dias atrás: o mesmo caminho
    a, b, c = r["out"]
    assert a["curva"] is True and "de noite" in a["semConf"]        # vem do logger; a etiqueta diz que não foi conferido
    assert b == {"curva": True, "semConf": ""}
    assert c["curva"] is True
    base = "/t/performance/sala-de-controle/cos/entradas?inv=cmb%3A3&dia="
    assert r["pedidos"] == [base + HOJE, base + HOJE, base + "2026-11-02"]


@sem_node
def test_o_inversor_que_discordou_segue_na_fonte_hoje_tambem(tmp_path):
    contradita = {"1.3": {"ok_em": "2026-11-20T10:00:00", "falhou_em": "2026-11-27T11:00:00", "motivo": "2 de 6 strings não batem"}}
    provado = {"1.3": {"ok_em": "2026-11-27T11:00:00", "zer_em": "2026-11-27T11:00:00"}}
    so_inversor = {"1.3": {"ok_em": "2026-11-27T11:00:00"}}
    r = _curva([{"dia": HOJE, "ss": TROCADO},                           # discordam agora
                {"dia": HOJE, "ss": NOITE, "conf": contradita},         # a última comparação conclusiva discordou
                {"dia": HOJE, "ss": TROCADO, "conf": provado},          # a numeração provada antes: a prova é uma vez só (08/12)
                {"dia": HOJE, "ss": TROCADO, "conf": so_inversor}], tmp_path)   # 14/12/2026: "inversor" não segura a discordância
    a, b, c, d = r["out"]
    assert a == {"curva": False, "porque": "COS: as strings do logger não conferem com as da fonte agora (2 de 6 strings não batem)"}
    assert b["curva"] is False and "última comparação" in b["porque"]
    assert c == {"curva": True, "semConf": ""}
    assert d == a                                                       # a Nova Londrina 2 (test_sala_strings_nulas_e_logger_contradito_14_12.py)
    assert len(r["pedidos"]) == 1


@sem_node
def test_sem_prova_e_logger_sem_corrente_no_dia_fica_a_fonte(tmp_path):
    """12/12/2026, na comparação do histórico de 10/12 da API PV com o do logger (Levi: "puxa um horário de pico e compara
    com o dado histórico do monitoramento do COS"): na Nova Londrina 2 o Inversor 2.9 tinha 20 strings com ~8,5 A na API PV
    e as 21 entradas do logger em 0 A o dia inteiro. Sem a prova como portão (11/12), a Sala desenharia a curva zerada do
    logger no lugar da da fonte. Logger que não viu corrente em entrada nenhuma não prova nada: sem a prova, fica a fonte."""
    provado = {"1.3": {"ok_em": "2026-11-27T11:00:00"}}
    r = _curva([{"dia": "2026-12-10", "ss": [], "zerada": True},                      # nunca conferido, logger em 0 A o dia todo
                {"dia": "2026-12-10", "ss": [], "zerada": True, "conf": provado},     # provado: a prova é uma vez só (08/12)
                {"dia": "2026-12-10", "ss": []}], tmp_path)                           # nunca conferido, logger com corrente
    a, b, c = r["out"]
    assert a["curva"] is False and "não registrou corrente" in a["porque"]
    assert b["curva"] is True and c["curva"] is True


def test_o_portao_da_prova_saiu_do_codigo():
    cc = _trecho("async function curvaCos(u, dr, invNome, dia) {", "\n}\n")
    assert "ainda não foi conferido" not in SALA and "passado" not in cc
    assert 'const cf = confereCos(p), eg = (await confGuardada(u))[chaveInv(invNome)] || "", provado = cf.ok || PROVADA.includes(eg);' in cc
    # 14/12/2026: a discordância de agora barra também o par provado só como "inversor" (a Nova Londrina 2)
    assert 'if (cf.discorda && eg !== "numeracao") return {porque:' in cc and 'if (!provado && eg === "contradita") return {porque:' in cc


# os nomes de verdade, lidos do COS e do cadastro em 11/12/2026
def _logger(pid, pref, nums):
    return {"pid": pid, "inversores": [{"id": "%s:%d" % (pref, n), "nome": "INV%02d" % n, "modbus_id": n, "kw": 50.0 + n,
                                        "ss": [[1, 2.3], [2, 1.8], [9, 0.0]]} for n in nums]}


USINAS = {
    # dois loggers, cada um com os inversores no endereço 11 a 20; a API PV chama "Inversor 1.1" a "2.10": nenhum par
    "Tupi Paulista": {"cos": [{"id": "scada-tup", "nome": "Tupi Paulista 1"}, {"id": "scada-tupb", "nome": "Tupi Paulista 2"}],
                      "cartoes": [_logger("scada-tup", "TUP", range(11, 21)), _logger("scada-tupb", "TUPB", range(11, 21))],
                      "nossos": ["Inversor %d.%d" % (c, n) for c in (1, 2) for n in range(1, 11)]},
    # seis casam pelo número; o INV09 e o INV11 do logger e o 1.1 e o 1.3 da API PV ficam sem par
    "Altair 1": {"cos": [{"id": "scada-alt1", "nome": "Altair 1"}],
                 "cartoes": [_logger("scada-alt1", "ALT1", [2, 4, 5, 6, 7, 8, 9, 11])],
                 "nossos": ["Inversor 1.%d" % n for n in range(1, 9)]},
    "Monte Alto": {"cos": [{"id": "scada-mta", "nome": "Monte Alto"}],        # todos casam: não há quadro
                   "cartoes": [_logger("scada-mta", "MTA", range(1, 5))], "nossos": ["Inversor 1.%d" % n for n in range(1, 5)]},
}


def _quadro(tmp_path, depois):
    js = _trecho("const chaveInv = n =>", "// A CURVA DE STRINGS PELO LOGGER DO COS")
    antes = """
const natural = (a, b) => String(a).localeCompare(String(b), 'pt-BR', {numeric: true}), esc = s => String(s), nf = (v, d) => Number(v).toFixed(d || 0).replace('.', ',');
const horaSP = () => '15:20', mm = s => 0, hm = m => '', dm = d => d.slice(8) + '/' + d.slice(5, 7), linhas = (ser, rot) => '[grafico ' + rot + ']';
const USINAS = __USINAS__, NOME = {pv: 'Thopen · API PV'}, SKEY = {pv: 'pv'}, ehApiPv = sk => sk === 'pv', GRAF = new Set(), HOJE = '2026-12-11', PROVADA = ['numeracao', 'inversor'];
const COSU = {}; Object.keys(USINAS).forEach(n => { COSU['pv|' + n] = USINAS[n].cos.length; });
const cosDe = u => (USINAS[u.u] || {cos: []}).cos.map(x => Object.assign({fonte: 'SCADA Grid'}, x));
let COS = {usinas: []}, COSI = {cartoes: Object.values(USINAS).flatMap(x => x.cartoes)}, COSI_EM = 0, ABA = 'str', DIA = null, SOLAR = false, SEL = {}, D = {drill: {}};
let pedidosInv = 0, redesenhos = 0, GUARDADA = {}; const pedidos = [];
function lerCosInv() { pedidosInv++; return new Promise(() => {}); }
function nexusPega(url) { pedidos.push(url); return new Promise(() => {}); }
const redesenhar = () => { redesenhos++; }, desenhar = () => { redesenhos++; }, confGuardada = async u => GUARDADA;
const U = n => ({u: n, g: 'pv', pid: 1}), DR = n => ({inv: USINAS[n].nossos.map(x => ({n: x, s: [['Ipv1', 2.2, 'ativa'], ['Ipv2', 1.9, 'ativa'], ['Ipv9', 0, 'sem_corrente'], ['Ipv10', 2.0, 'ativa']]}))});
""".replace("__USINAS__", json.dumps(USINAS))
    return _node(antes + js + depois, tmp_path)


@sem_node
def test_os_inversores_do_logger_sem_par_ficam_na_aba_strings(tmp_path):
    o = _quadro(tmp_path, """
const tp = cosSemPar(U('Tupi Paulista'), DR('Tupi Paulista')), al = cosSemPar(U('Altair 1'), DR('Altair 1')), ma = cosSemPar(U('Monte Alto'), DR('Monte Alto'));
const hTp = cosSobra(U('Tupi Paulista'), DR('Tupi Paulista')), hAl = cosSobra(U('Altair 1'), DR('Altair 1')), hMa = cosSobra(U('Monte Alto'), DR('Monte Alto'));
const semLogger = cosSobra({u: 'Sem logger', g: 'pv', pid: 9}, {inv: [{n: 'Inversor 1.1', s: []}]});
COSI = null; const lendo = cosSobra(U('Altair 1'), DR('Altair 1')), pediu = pedidosInv;
console.log(JSON.stringify({tp: tp.map(s => s.id), al: al.map(s => s.id), ma: ma.length, hTp, hAl, hMa, semLogger, lendo, pediu}));
""")
    assert len(o["tp"]) == 20 and o["tp"][0] == "TUP:11" and o["tp"][-1] == "TUPB:20"           # nenhum casa: os 20 ficam
    assert o["al"] == ["ALT1:9", "ALT1:11"] and o["ma"] == 0                                    # só os que não casam
    h = o["hTp"]
    assert 'data-cosprov="sobra"' in h and "Pelo logger do COS · 20 inversores sem par na API PV · lido às 15:20" in h
    assert h.count("data-cosinv=") == 20 and "<th>Tupi Paulista 1</th>" in h and "<th>Tupi Paulista 2</th>" in h
    assert "não casa com nenhum da API PV" in h and "numeração <b>do logger</b>" in h and "Clique num inversor" in h
    assert "data-sdia-campo" not in h and "data-solar" not in h                                 # o dia é o da barra da aba, lá em cima
    assert "sem_corrente" not in h and "baixa_perf" not in h and "data-st=" not in h            # sem cor de defeito nem string clicável
    assert "Pelo logger do COS · 2 inversores sem par na API PV" in o["hAl"] and o["hAl"].count("data-cosinv=") == 2
    assert "INV09" in o["hAl"] and "INV11" in o["hAl"] and "INV02" not in o["hAl"]
    assert o["hMa"] == "" and o["semLogger"] == ""                                              # tudo casado, ou sem logger: nada
    assert o["lendo"] == "" and o["pediu"] == 1                                                 # sem a leitura do logger: pede uma vez, sem aviso


@sem_node
def test_o_quadro_de_enquanto_a_fonte_nao_responde_continua_o_mesmo(tmp_path):
    o = _quadro(tmp_path, "console.log(JSON.stringify({h: cosProv(U('Tupi Paulista'))}));")
    h = o["h"]
    assert 'data-cosprov="1"' in h and "Strings pelo logger do COS · lido às 15:20" in h and h.count("data-cosinv=") == 20
    assert "data-sdia-campo" in h and "data-solar" in h                                         # ali não há a barra do dia: o campo é dele
    assert "45 dias" not in h and "o logger guarda a curva de 5 em 5 min" in h                  # o prazo é do COS: a tela não inventa


@sem_node
def test_o_quadro_diz_desde_quando_o_logger_guarda_quando_ele_responde(tmp_path):
    o = _quadro(tmp_path, """
GRAFC.add('Altair 1|ALT1:9'); CURVC['ALT1:9|2026-12-11'] = {s: {'String 1': [['10:00'], [2]]}, passo: 5, primeiro: '2026-09-14'};
console.log(JSON.stringify({h: cosSobra(U('Altair 1'), DR('Altair 1'))}));
""")
    assert "[grafico Curva por entrada · INV09]" in o["h"] and "o histórico deste logger começa em 14/09" in o["h"]
    assert 'class="cosl on" data-cosinv="ALT1:9"' in o["h"]


@sem_node
def test_a_curva_aberta_no_quadro_nao_fecha_quando_a_fonte_responde(tmp_path):
    """A do inversor sem par segue no quadro; a do inversor com par passa para a linha dele (a não ser que as leituras
    discordem, ou que a última comparação guardada tenha discordado: aí fecha, e a tela não pede a curva à fonte sozinha)."""
    o = _quadro(tmp_path, """
(async () => {
  const u = U('Altair 1'), dr = DR('Altair 1');
  // as strings do 1.4 conferem com as do INV04 (a 9 parada nas duas); as do 1.5 discordam; o 1.6 e o 1.7 não têm como conferir
  const inv = COSI.cartoes.find(c => c.pid === 'scada-alt1').inversores, de = n => inv.find(i => i.modbus_id === n);
  de(5).ss = [[1, 2.3], [2, 0.0], [9, 2.1], [10, 2.0]];      // 4 comparáveis (o piso do `confereCos`), 2 não batem de(6).ss = [[1, 0], [2, 0], [9, 0]]; de(7).ss = [[1, 0], [2, 0], [9, 0]];
  dr.inv.forEach(i => { if (i.n === 'Inversor 1.4') i.s = [['Ipv1', 2.2, 'ativa'], ['Ipv2', 1.9, 'ativa'], ['Ipv9', 0, 'sem_corrente'], ['Ipv3', 2.0, 'ativa']]; });
  de(4).ss = [[1, 2.3], [2, 1.8], [9, 0.0], [3, 2.0]];
  ['ALT1:9', 'ALT1:4', 'ALT1:5', 'ALT1:6', 'ALT1:7'].forEach(id => GRAFC.add('Altair 1|' + id));
  SEL = {u: 'Altair 1'}; GUARDADA = {'1.7': 'contradita'};
  levaCurvasCos(u, dr); const naHora = {graf: [...GRAF], grafc: [...GRAFC]};
  await new Promise(r => setTimeout(r, 5));
  console.log(JSON.stringify({naHora, depois: {graf: [...GRAF], grafc: [...GRAFC]}, redesenhos}));
})();
""")
    assert o["naHora"] == {"graf": ["Altair 1|Inversor 1.4"], "grafc": ["Altair 1|ALT1:9"]}       # o conferido passa na hora; o sem par fica
    assert o["depois"] == {"graf": ["Altair 1|Inversor 1.4", "Altair 1|Inversor 1.6"], "grafc": ["Altair 1|ALT1:9"]}
    assert o["redesenhos"] == 1


def test_a_aba_strings_desenha_o_quadro_e_o_clique_redesenha_com_a_fonte_na_tela():
    assert "${cosSobra(u, dr)}\n      <div class=\"painel\"><h3>Comentários " in SALA.replace("\r\n", "\n")
    lc = _trecho("async function lerCurvaCos(u, id, dia) {", "\n}\n")
    assert 'if (SEL.u === u.u && ABA === "str") desenhar();' in lc and "!D.drill[u.u]" not in lc
    assert 'primeiro: r.primeiro_dia || ""' in lc
    assert "por 45 dias<" not in SALA and "${guarda}" in _trecho("function cosProv(u, sobra) {", "// A CURVA DE STRINGS PELO LOGGER DO COS")
    # ligar pela ordem continua proibido: o par é pela chave do nome, e só quando UM inversor do logger a tem
    assert "return l.length === 1 ? {iv, s: l[0]} : null;" in SALA
