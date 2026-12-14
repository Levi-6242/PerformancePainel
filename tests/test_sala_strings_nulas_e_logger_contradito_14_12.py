# -*- coding: utf-8 -*-
"""A coluna Str. da Sala não acusa string de corrente baixa, e a curva do logger não desmente o chip (Levi, 14/12/2026).

Com dois prints da Sala: "está mostrando uma referência de strings de 4 em Brodowski. E aí eu clico e é só porque essas
strings estão [com] corrente [baixa]. Eu não acho que seria caso de ficar falando não. Nova Londrina também. Eu passo o
mouse ali na string 18 e destaca que está com corrente, não está zerado não."

Lido em produção nesse dia (só leitura; nenhuma fonte paga):

1. BRODOWSKI, Inversor 2.4, Ipv6 a Ipv9. O pacote das falhas trazia quatro episódios de hoje (06:10/07:00 → 09:10/09:20,
   "voltou"), e a tabela do Tempo real, às 10:30, as quatro com 1,6 a 1,8 A ao lado de vizinhas com 11 A: corrente baixa,
   não string parada. O "+2 h hoje" (a coluna Str. da lateral, com a marca 2h) contava o episódio da régua das falhas, que
   dá como "sem corrente" também a string abaixo de 10% das vizinhas (o ruído da string morta, pedido de 24/09). A régua
   já separa os minutos ZERADOS dos minutos só ABAIXO DAS VIZINHAS (`criterio`); a linha do dia passa a dizer quais
   strings ficaram 2 h ou mais zeradas (`nulas`), e só essas contam no "+2 h hoje". O episódio e a perda seguem iguais.

2. NOVA LONDRINA 2, Inversor 2.6, string 18. Está parada DE VERDADE: a API PV dá 0 A desde 13/12 07:10, e no logger do
   COS a entrada 18 do INV07 vai a 0 A no mesmo minuto (07:00 = 2,18 A; 07:10 = 0). Só que a curva da tela era a do
   INV06, o par pelo nome, que é OUTRO inversor (a entrada 18 dele segue com 9,6 A). A prova guardada do par era
   "inversor": as duas leituras com todas as strings com corrente, o que quaisquer dois inversores sãos passam. E, por
   ser "uma vez só" (08/12), a discordância de hoje não barrava a curva nem ia ao servidor. Na mesma leitura, a
   comparação de 104 pares em 12 usinas: 7 dos 93 "provados" assim discordam agora (Poconé 1 1.1, 1.3 e 1.9, Bernardino
   de Campos 1.2, Nova Londrina 2 2.4, 2.6 e 2.7), 3 deles só à vista da string TRANCADA na fonte (0 A) com corrente no
   logger. Daí:
   - a discordância de AGORA barra a curva do logger, menos no par com a prova de verdade (string parada igual nas
     duas, "numeracao"), que segue "uma vez só";
   - a trancada entra na comparação pela corrente; a discordância só conta se for clara (um lado parado, o outro com
     1 A ou mais): no amanhecer, com as leituras a minutos uma da outra, quatro pares deram "não batem" e 16 min
     depois bateram (10 e 11/12, 09:10 a 09:39);
   - a discordância do par provado só como "inversor" vai ao servidor e passa a valer de noite e no dia que passou.
"""
import json
import os
import shutil
import subprocess
from datetime import datetime

import pytest

import app
import falhas_job
import sala_cos
import sol

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SALA = open(os.path.join(RAIZ, "plataforma", "templates", "sala_controle.html"), encoding="utf-8").read()
NODE = shutil.which("node")
sem_node = pytest.mark.skipif(not NODE, reason="node não instalado")
PID = "18748739"          # Inhapi na API PV (cadastro local: a perda sai com kWp e estado do sol reais)


def _trecho(ini, fim):
    a = SALA.index(ini)
    return SALA[a:SALA.index(fim, a)]


def _node(script, tmp_path):
    arq = tmp_path / "t.js"
    arq.write_text(script, encoding="utf-8")
    r = subprocess.run([NODE, str(arq)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


# ── 1. o pacote das falhas: a linha do dia diz quais strings ficaram 2 h ou mais ZERADAS ───────────────────────────
def _morta(st, zerada, abaixo, saiu="07:00", voltou="10:10", inv="Inversor 3.3"):
    return {"inversor": inv, "string": st, "saiu": saiu, "voltou": voltou, "min_morta": zerada + abaixo,
            "trechos": [[saiu, voltou]], "criterio": {"zerada": zerada, "abaixo_das_vizinhas": abaixo},
            "ini_producao": "07:00", "fim_producao": "17:00", "sempre_zero": False}


def _monta(mortas=None, str_store=None):
    curva = {"2026-09-02": {"pv": {PID: {"usina": "Inhapi", "ts": 0, "mortas": mortas, "vivas": {"Inversor 3.3": 24}}}}} if mortas else {}
    return falhas_job.montar(app, sol, "2026-09-01", "2026-09-03", geracao={}, str_store=str_store or {}, trk_store={},
                             book={}, hist_2c=lambda dia: {}, pv_dev=None, agora=datetime(2026, 9, 3, 23, 0),
                             mortas_curva=curva, desconsideradas=None, log=lambda m: None)


def test_a_linha_do_dia_separa_a_string_zerada_da_de_corrente_baixa():
    # a Brodowski de 14/12: mesma janela, uma string a 0 A e a outra só abaixo de 10% das vizinhas
    p = _monta([_morta("Ipv1", 190, 0), _morta("Ipv2", 0, 190), _morta("Ipv3", 110, 80)])
    (linha,) = [r for r in p["strings"]["rows"] if r["dia"] == "2026-09-02"]
    assert linha["strings"] == "Ipv1, Ipv2, Ipv3"          # as três seguem na ocorrência (a régua de 24/09 não mudou)
    assert linha["nulas"] == "Ipv1"                        # só a que ficou 2 h ou mais a zero; 110 min não chega
    assert len(p["strings"]["episodios"]) == 3 and all(e["h_sol"] > 2 for e in p["strings"]["episodios"])


def test_a_queda_gravada_ja_e_zerada_e_conta_pelo_relogio():
    # as quedas gravadas são a régua antiga (corrente <= 0,1 A): não há o que separar; vale a duração do dia da string
    ev = lambda st, caiu, voltou: {"inversor": "Inversor 3.3", "string": st, "caiu": caiu, "voltou": voltou, "dur_min": 0,
                                   "gerando_agora": False}
    st = {"2026-09-02": {"pv": {PID: {"usina": "Inhapi", "ts": 0, "eventos": [ev("Ipv1", "08:00", "12:00"),
                                                                             ev("Ipv2", "08:00", "10:30")]}}}}
    (linha,) = [r for r in _monta(str_store=st)["strings"]["rows"] if r["dia"] == "2026-09-02"]
    assert linha["strings"] == "Ipv1, Ipv2" and linha["nulas"] == "Ipv1, Ipv2"


def test_o_que_vai_ao_banco_nao_muda_com_o_campo_novo():
    import falhas_publicar
    fonte = open(falhas_publicar.__file__, encoding="utf-8").read()
    assert "nulas" not in fonte                            # a tabela publicada tem colunas fixas: o campo é só do pacote


# ── 2. a Sala: o "+2 h hoje" conta a zerada, não a de corrente baixa ───────────────────────────────────────────────
HOJE = "2026-12-14"
LINHA = {"dia": HOJE, "usina": "Brodowski", "inversor": "Inversor 2.4", "strings": "Ipv6, Ipv7, Ipv8, Ipv9", "dur_h": 3.33}


def _nula(casos, tmp_path):
    js = "const hoje = " + json.dumps(HOJE) + ";\n" + _trecho("const nulaHoje = (e, r) => {", "\n  };\n") + "\n  };\n"      # mora dentro do `montar`
    return _node(js + "console.log(JSON.stringify(" + json.dumps(casos) + ".map(c => nulaHoje(c[0], c[1]))));", tmp_path)


@sem_node
def test_corrente_baixa_nao_entra_no_mais_de_2h_hoje(tmp_path):
    ep = lambda s, d0=HOJE, h=2.17: {"string": s, "d0": d0, "d1": HOJE, "h_sol": h}
    r = _nula([
        [ep("Ipv6"), dict(LINHA, nulas="")],                      # a Brodowski: 2 h abaixo das vizinhas, nenhuma zerada
        [ep("Ipv6"), dict(LINHA, nulas="Ipv6, Ipv7")],            # ficou 2 h a zero: conta
        [ep("Ipv8"), dict(LINHA, nulas="Ipv6, Ipv7")],
        [ep("Ipv6"), LINHA],                                      # pacote de antes do campo: a regra de sempre
        [ep("Ipv6", h=1.5), dict(LINHA, nulas="Ipv6")],           # menos de 2 h de sol: nunca contou
        [ep("Ipv12", d0="2026-12-01"), dict(LINHA, strings="Ipv12, Ipv13", nulas="Ipv12, Ipv13", dur_h=4.03)],   # a que já vinha
        [ep("Ipv12", d0="2026-12-01"), dict(LINHA, strings="Ipv12, Ipv13", nulas="", dur_h=4.03)],
        [ep("Ipv12", d0="2026-12-01"), None],                     # sem a linha de hoje: não há prova de 2 h hoje
        [ep("Ipv6"), None],                                       # começou hoje e a linha ainda não veio: a regra de sempre
    ], tmp_path)
    assert r == [False, True, False, True, False, True, False, False, True]


def test_a_conta_da_lateral_passa_pela_regra_nova():
    bloco = _trecho("const rowHoje = {};", "grupos.forEach(g => g.usinas.forEach(u => { u.sd = sdU[u.u] || 0; }));")
    assert "if (nulaHoje(e, r)) {" in bloco and "h_sol" not in bloco


# ── 3. a comparação com o logger: a trancada entra pela corrente, e a discordância tem de ser clara ────────────────
def _confere(pares, tmp_path):
    js = _trecho("const COS_VIVA_A = ", "\nfunction confereCos(p) {") + "\n" + _trecho("function confereCos(p) {", "\n}\n") + "\n}\n"
    return _node(js + "console.log(JSON.stringify(" + json.dumps(pares) + ".map(confereCos)));", tmp_path)


def _iv(strings):
    return {"n": "Inversor 2.4", "s": [["Ipv%d" % n, a, st] for n, a, st in strings]}


VIVAS = [(2, 10.7, "ativa"), (3, 11.6, "ativa"), (4, 10.3, "ativa"), (6, 11.4, "ativa")]


@sem_node
def test_trancada_na_fonte_com_corrente_no_logger_e_discordancia(tmp_path):
    # a Nova Londrina 2 de 14/12: o Inversor 2.4 pelo nome é o INV04, que tem corrente nas entradas que a fonte dá como
    # trancadas a 0 A (é o Inversor 2.5). Sem a trancada na conta, as 11 strings comparadas "batiam".
    iv = _iv(VIVAS + [(5, 0.0, "trancada"), (13, 0.0, "trancada")])
    logger_outro = [[2, 10.2], [3, 10.1], [4, 10.3], [6, 10.1], [5, 9.9], [13, 2.02]]
    logger_certo = [[2, 10.2], [3, 10.1], [4, 10.3], [6, 10.1], [5, 0], [13, 0]]
    a, b = _confere([{"iv": iv, "s": {"ss": logger_outro}}, {"iv": iv, "s": {"ss": logger_certo}}], tmp_path)
    assert a["discorda"] is True and a["ok"] is False and a["motivo"] == "2 de 6 strings não batem"
    assert b["ok"] is True and b["comp"] == 6 and b["viv"] == 4      # o rodapé conta as que têm corrente, não as trancadas
    assert b["zer"] == 0          # a trancada parada nas duas NÃO prova a numeração: o desenho das entradas vazias é o mesmo em todo inversor da usina


@sem_node
def test_trancada_com_corrente_na_fonte_compara_pela_corrente(tmp_path):
    # a string recomposta que ninguém destrancou: a fonte lê corrente, o logger também; não é discordância
    iv = _iv(VIVAS + [(5, 9.4, "trancada")])
    (a,) = _confere([{"iv": iv, "s": {"ss": [[2, 10.2], [3, 10.1], [4, 10.3], [6, 10.1], [5, 9.2]]}}], tmp_path)
    assert a["ok"] is True and a["comp"] == 5


@sem_node
def test_discordancia_fraca_nao_conta(tmp_path):
    # o amanhecer: uma leitura dá 0,08 A e a outra, minutos depois, 0,4 A. Não é string parada de um lado e viva do
    # outro; a string fica fora da comparação (nem bate nem desmente)
    iv = _iv([(2, 0.9, "ativa"), (3, 0.8, "ativa"), (4, 0.7, "ativa"), (6, 0.9, "ativa"), (7, 0.08, "sem_corrente"), (8, 0.3, "ativa")])
    # (a entrada 4 do logger a 1,0 A e não a 0,9: desde a tarde de 14/12 a string só entra com 1 A ou mais num dos lados,
    # concordando ou não; ver test_com_pouca_luz_a_comparacao_nao_diz_que_bate)
    (a,) = _confere([{"iv": iv, "s": {"ss": [[2, 1.1], [3, 1.0], [4, 1.0], [6, 1.2], [7, 0.4], [8, 0.05]]}}], tmp_path)
    assert a["ok"] is True and a["comp"] == 4 and not a.get("discorda")


@sem_node
def test_a_string_parada_de_um_lado_e_viva_do_outro_segue_discordando(tmp_path):
    # a string 18 de 14/12: a fonte a 0 A, o logger (o INV06, outro inversor) a 9,62 A
    iv = _iv(VIVAS + [(18, 0.0, "sem_corrente")])
    a, b = _confere([{"iv": iv, "s": {"ss": [[2, 10.2], [3, 10.1], [4, 10.3], [6, 10.1], [18, 9.62]]}},
                     {"iv": iv, "s": {"ss": [[2, 10.2], [3, 10.1], [4, 10.3], [6, 10.1], [18, 0]]}}], tmp_path)
    assert a["discorda"] is True and a["motivo"] == "1 de 5 strings não batem"
    assert b["ok"] is True and b["zer"] == 1               # parada nas duas e não trancada: é a prova da numeração


# ── 4. a curva: a discordância de agora barra o logger, menos no par com a prova de verdade ────────────────────────
IV = {"n": "Inversor 2.6", "s": [["Ipv2", 10.7, "ativa"], ["Ipv3", 11.6, "ativa"], ["Ipv4", 10.3, "ativa"],
                                  ["Ipv6", 11.4, "ativa"], ["Ipv18", 0.0, "sem_corrente"]]}
INV06 = [[2, 10.2], [3, 10.1], [4, 10.3], [6, 10.1], [18, 9.62]]


def _curva(casos, tmp_path):
    js = (_trecho("const chaveInv = n =>", "function invsCos(u, nomes)") + "\n"
          + _trecho("const CONFG = {};", "\nasync function curvaCos(") + "\n"
          + _trecho("async function curvaCos(u, dr, invNome, dia) {", "\n}\n") + "\n}\n")
    stubs = """
const HOJE = "2026-12-14", dm = d => d.slice(8) + "/" + d.slice(5, 7);
let COS = {usinas: []}, COSI = {cartoes: []}, CASO = null; const PEDIDOS = [];
const lerCos = async () => {}, lerCosInv = async () => {};
const cosDe = u => [{fonte: "SCADA Grid"}];
const paresCos = (u, dr) => ({porNome: true, pares: [{iv: dr.inv[0], s: {id: "NOLOB:6", nome: "INV06", logger: "Nova Londrina 2", ss: CASO.ss}}]});
const nexusPega = async url => { PEDIDOS.push(url); return {ok: 1}; };
const cosCurvaDe = r => ({s: {"String 18": [["10:00"], [9.6]]}, passo: 5});
const pega = async url => ({conferencia: CASO.conf || {}});
"""
    corpo = """
(async () => { const out = [];
  for (const c of CASOS) { CASO = c; for (const k in CONFG) delete CONFG[k];
    const r = await curvaCos({u: "Nova Londrina 2", g: "thopen-pv", pid: 22855}, {inv: [IV]}, "Inversor 2.6", "2026-12-14");
    out.push(r && r.s ? {curva: true, semConf: r.cos.semConf} : {curva: false, porque: r.porque}); }
  console.log(JSON.stringify({out, pedidos: PEDIDOS})); })();
"""
    return _node(stubs + js + "\nconst IV = " + json.dumps(IV) + ", CASOS = " + json.dumps(casos) + ";\n" + corpo, tmp_path)


@sem_node
def test_a_curva_do_logger_nao_desmente_o_chip(tmp_path):
    so_inversor = {"2.6": {"ok_em": "2026-12-09T15:36:21"}}                                    # a prova guardada de verdade
    numeracao = {"2.6": {"ok_em": "2026-12-09T15:36:21", "zer_em": "2026-12-09T15:36:21"}}
    r = _curva([{"ss": INV06, "conf": so_inversor}, {"ss": INV06, "conf": numeracao}], tmp_path)
    a, b = r["out"]
    assert a == {"curva": False, "porque": "COS: as strings do logger não conferem com as da fonte agora (1 de 5 strings não batem)"}
    assert b == {"curva": True, "semConf": ""}             # string parada igual nas duas, um dia: a prova é uma vez só (08/12)
    assert len(r["pedidos"]) == 1                          # o par barrado nem pede a curva ao logger


@sem_node
def test_a_discordancia_do_par_provado_so_como_inversor_vai_ao_servidor(tmp_path):
    js = (_trecho("const chaveInv = n =>", "function invsCos(u, nomes)") + "\n" + _trecho("const estadoConf = e =>", "\nfunction confGuardada(")
          + "\n" + _trecho("function paresConclusivos(u, dr, est) {", "\n}\n") + "\n}\n")
    ivs = [dict(IV, n="Inversor 2.%d" % k) for k in (4, 6, 7, 8)]
    script = ("const paresCos = (u, dr) => ({pares: dr.inv.map(iv => ({iv, s: {ss: " + json.dumps(INV06) + "}}))});\n" + js
              + "\nconsole.log(JSON.stringify(paresConclusivos({}, {inv: " + json.dumps(ivs) + "}, {'2.4': 'numeracao', '2.6': 'inversor', '2.7': 'contradita'})"
              + ".map(x => [x.ch, x.ok])));")
    assert _node(script, tmp_path) == [["2.6", False], ["2.7", False], ["2.8", False]]


def test_o_servidor_guarda_a_discordancia_do_par_provado_so_como_inversor(tmp_path):
    cf = sala_cos.Conferencias(str(tmp_path / "c.json"), os.replace)
    nao_bate = {"ok": False, "comp": 16, "motivo": "1 de 16 strings não batem"}
    cf.gravar(22855, [{"ch": "2.6", "ok": True, "zer": 0, "comp": 16}], "2026-12-09T15:36:21")
    assert sala_cos.estado(cf.ler(22855), "2.6") == "inversor"
    assert cf.gravar(22855, [dict(nao_bate, ch="2.6")], "2026-12-14T10:40:00") == 1
    assert sala_cos.estado(cf.ler(22855), "2.6") == "contradita"
    # a prova de verdade (string parada igual nas duas) segue "uma vez só": a discordância depois não a tira (08/12)
    cf.gravar(22855, [{"ch": "2.7", "ok": True, "zer": 1, "comp": 16}], "2026-12-09T15:36:21")
    assert cf.gravar(22855, [dict(nao_bate, ch="2.7")], "2026-12-14T10:40:00") == 0
    assert sala_cos.estado(cf.ler(22855), "2.7") == "numeracao"
    # e a contradita volta com a comparação conclusiva seguinte que bater (a regra de sempre)
    cf.gravar(22855, [{"ch": "2.6", "ok": True, "zer": 0, "comp": 16}], "2026-12-14T11:00:00")
    assert sala_cos.estado(cf.ler(22855), "2.6") == "inversor"


def test_o_rodape_nao_diz_que_o_inversor_esta_provado():
    assert "o inversor está provado" not in SALA
    assert "as ${cv.cos.viv} strings com corrente são as mesmas nas duas leituras" in SALA and "${cv.cos.comp} strings têm corrente" not in SALA
