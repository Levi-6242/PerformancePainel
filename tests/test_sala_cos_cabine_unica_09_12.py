# -*- coding: utf-8 -*-
"""A curva por string da Guatambu 2 pelo logger do COS (Levi, 09/12/2026, print da Guatambu 2, Inversor 2.5, dia 08/12:
"COS: o logger não tem um inversor com o nome deste"; "O QUE ESTÁ FALTANDO PARA CONSEGUIRMOS PUXAR AS STRINGS DO COS?").

A causa: a ligação do inversor é pelo nome ("cabine.número"). O logger "Guatambú 2" chama o inversor de "INVERSOR05", sem
a cabine; com a Guatambu como UMA usina no Tempo real (quatro loggers), a cabine vinha do número do logger (2.5). A
Guatambu virou quatro usinas no Tempo real, uma por logger: cada uma tem um logger só, e o "INVERSOR05" virava 1.5, que
não existe na Guatambu 2 (os inversores dela são os 2.x). Sem par, nenhuma curva vinha do COS, e com a cota da API PV na
reserva a tela ficava vazia.

A regra nova: um logger só e todos os nossos inversores numa cabine só = o inversor sem a cabine no nome é dessa cabine.
Roda de verdade aqui (no node) e no `sala_cos.registros` (a reserva do drill pelo logger, com a API PV fora).
"""
import json
import os
import shutil
import subprocess

import pytest

import sala_cos

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SALA = open(os.path.join(RAIZ, "plataforma", "templates", "sala_controle.html"), encoding="utf-8").read()
NODE = shutil.which("node")


def _trecho(ini, fim):
    a = SALA.index(ini)
    return SALA[a:SALA.index(fim, a)]


def _pares(logs, cartoes, meus):
    """logs: [{id, nome}] (os loggers SCADA Grid da usina) · cartoes: {id do logger: [nomes]} · meus: nossos inversores."""
    js = (_trecho("const chaveInv = n =>", "// A CURVA NO QUADRO DO LOGGER") + "\n")
    stubs = """
const natural = (a, b) => String(a).localeCompare(String(b), "pt-BR", {numeric: true});
const D = {drill: {}};
const LOGS = %s, CART = %s, MEUS = %s;
let COS = {usinas: LOGS}, COSI = {cartoes: Object.entries(CART).map(([pid, ns]) => ({pid, inversores: ns.map((n, k) => ({id: pid + ":" + (k + 1), nome: n, modbus_id: k + 1}))}))};
const cosDe = u => LOGS.map(l => Object.assign({fonte: "SCADA Grid"}, l));
""" % (json.dumps(logs), json.dumps(cartoes), json.dumps(meus))
    fim = """
const u = {u: "X", g: "thopen-pv"}, dr = {inv: MEUS.map(n => ({n, s: []}))};
const pr = paresCos(u, dr);
const semDrill = invsCos(u).map(s => [s.nome, s.ch, s.numInv]);
D.drill.X = dr;
const comDrill = invsCos(u).map(s => [s.nome, s.ch, s.numInv]);
console.log(JSON.stringify({pares: pr && pr.pares ? pr.pares.map(p => [p.iv.n, p.s.nome]) : [], semDrill, comDrill}));
"""
    r = subprocess.run(["node", "-e", stubs + js + fim], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@pytest.mark.skipif(not NODE, reason="sem node")
def test_guatambu_2_um_logger_liga_o_inversor_sem_cabine_na_cabine_da_usina():
    r = _pares([{"id": "gtb2", "nome": "Guatambú 2"}], {"gtb2": [f"INVERSOR0{i}" for i in range(1, 8)]},
               [f"Inversor 2.{i}" for i in range(1, 8)])
    assert r["pares"] == [[f"Inversor 2.{i}", f"INVERSOR0{i}"] for i in range(1, 8)]
    # com a lista da fonte na tela, a chave já sai certa; sem ela (a reserva do drill), vai o número e o servidor decide
    assert r["comDrill"][4] == ["INVERSOR05", "2.5", 5]
    assert r["semDrill"][4] == ["INVERSOR05", "1.5", 5]


@pytest.mark.skipif(not NODE, reason="sem node")
def test_a_usina_de_quatro_loggers_segue_pelo_numero_do_logger():
    """A regra de 17/11 continua: com vários loggers, a cabine é o número do fim do nome do logger."""
    r = _pares([{"id": "g1", "nome": "Guatambú 1"}, {"id": "g2", "nome": "Guatambú 2"}],
               {"g1": ["INVERSOR01", "INVERSOR02"], "g2": ["INVERSOR01", "INVERSOR02"]},
               ["Inversor 1.1", "Inversor 1.2", "Inversor 2.1", "Inversor 2.2"])
    assert r["pares"] == [["Inversor 1.1", "INVERSOR01"], ["Inversor 1.2", "INVERSOR02"],
                          ["Inversor 2.1", "INVERSOR01"], ["Inversor 2.2", "INVERSOR02"]]
    assert all(x[2] is None for x in r["comDrill"])                      # o número só vai com um logger só


@pytest.mark.skipif(not NODE, reason="sem node")
def test_skid_e_nome_com_ponto_nao_mudam_e_duas_cabines_num_logger_nao_adivinham():
    r = _pares([{"id": "r1", "nome": "Rodrigues 1"}], {"r1": ["SKID 1 - INV03", "SKID 2 - INV01", "Inversor 1.4"]},
               ["Inversor 1.3", "Inversor 1.4", "Inversor 2.1"])
    assert r["pares"] == [["Inversor 1.3", "SKID 1 - INV03"], ["Inversor 1.4", "Inversor 1.4"], ["Inversor 2.1", "SKID 2 - INV01"]]
    # um logger com os inversores em DUAS cabines: o "INVERSOR05" segue 1.5 (não se adivinha a cabine)
    r = _pares([{"id": "m", "nome": "Mista"}], {"m": ["INVERSOR05"]}, ["Inversor 1.5", "Inversor 2.5"])
    assert r["pares"] == [["Inversor 1.5", "INVERSOR05"]] and r["comDrill"][0][1] == "1.5"


def test_servidor_liga_pelo_numero_quando_a_usina_tem_uma_cabine_so():
    """A reserva do drill pelo logger (`/api/sala/cos/strings`): a tela sem a lista da fonte manda a chave 1.5 e o número 5;
    o servidor, com os inversores da API PV todos na cabine 2, liga ao 2.5."""
    mapa = {f"2.{i}": 900 + i for i in range(1, 8)}
    recs, usados, fora = sala_cos.registros(
        [{"ch": "1.5", "n": 5, "nome": "INVERSOR05", "kw": 41.2, "ss": [[1, 8.1], [2, 7.9]]}], mapa, {}, "2026-12-09 10:00:00")
    assert [r["idefinversor"] for r in recs] == [905] and usados == {905: "2.5"} and not fora
    # duas cabines na API PV: não adivinha
    recs, usados, fora = sala_cos.registros(
        [{"ch": "1.5", "n": 5, "nome": "INVERSOR05", "ss": [[1, 8.1]]}], {"1.4": 1, "2.5": 2}, {}, "2026-12-09 10:00:00")
    assert not recs and fora[0]["motivo"] == "nenhum inversor da API PV com este nome"
    # a chave que já casa não é trocada pelo número
    recs, usados, fora = sala_cos.registros(
        [{"ch": "2.3", "n": 5, "nome": "INVERSOR05", "ss": [[1, 8.1]]}], mapa, {}, "2026-12-09 10:00:00")
    assert usados == {903: "2.3"}
