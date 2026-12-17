# -*- coding: utf-8 -*-
"""Os inversores da 2C ligam aos do logger do COS pela série (17/12/2026).

Levi, 17/12/2026: "eu preciso que você faça a ligação do monitoramento do COS com as usinas da 2C. Muitas vezes o COS faz a
nomenclatura em série, né? E aí é só seguir a ordem". As usinas da 2C já casavam com o logger, mas nenhum inversor: nos
loggers da 2C a numeração começa no 11 (a Tupi Paulista 1 e 2 e a Sete Lagoas 2 vão de INV11 a INV20; cada SKID da
Ipixuna 2C e da União 1, de INV11 a INV16 ou INV18), e o INV11 virava a chave 1.11, que nenhum "Inversor 1.1" tem. Na 2C o
INV11 é o 1º da série. E a União 1 e 2 chega da API PV como "UG1 INVERSOR01" a "UG2 INVERSOR06", sem o "1.1" que a Sala
usa: a UG é a cabine. Os nomes são os de 17/12 (a tabela da Sala e a lista dos loggers). Fora da 2C nada muda: o Canarana 1
da Thopen vai do INV11 ao INV19 com 8 inversores (um buraco), e seguir a ordem ali ligaria o inversor errado (a Rodrigues 1
de 17/11, o Roger Lélis). As funções REAIS da tela rodam no node; a chave do servidor (`sala_cos.chave_inv`) é a mesma.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import sala_cos

TPL = (Path(__file__).resolve().parent.parent / "plataforma" / "templates" / "sala_controle.html").read_text(encoding="utf-8")
NODE = shutil.which("node")


def _cartao(pid, nomes, mods=None):
    return {"pid": pid, "inversores": [{"id": f"{pid.split('-')[1].upper()}:{m}", "nome": n, "modbus_id": m}
                                       for n, m in zip(nomes, mods or [int(re.search(r"(\d+)$", n).group(1)) for n in nomes])]}


LOG = lambda pid, nome, cliente="2C", codigo="2C-X": {"id": pid, "nome": nome, "fonte": "SCADA Grid", "cliente": cliente, "codigo": codigo}
LOGS = {"Tupi Paulista": [LOG("scada-tup", "Tupi Paulista 1"), LOG("scada-tupb", "Tupi Paulista 2")],
        "Sete Lagoas": [LOG("scada-slg", "Sete Lagoas 2")],
        "Ipixuna do Pará": [LOG("scada-ipc", "Ipixuna 2C")],
        "União 1 e 2": [LOG("scada-uni", "União 1")],
        "Buraco": [LOG("scada-bur", "Buraco 1")],
        "Canarana 1": [LOG("scada-cana", "Canarana 1", "Thopen", "THPN-CNN100")]}
CARTOES = [_cartao("scada-tup", [f"INV{n}" for n in range(11, 21)]), _cartao("scada-tupb", [f"INV{n}" for n in range(11, 21)]),
           _cartao("scada-slg", [f"INV{n}" for n in range(11, 21)]),
           _cartao("scada-ipc", [f"SKID {s} · INV{n}" for s, a in ((1, 18), (2, 16), (3, 16)) for n in range(11, a + 1)]),
           _cartao("scada-uni", [f"SKID {s} · INV{n}" for s in (1, 2) for n in range(11, 17)]),
           _cartao("scada-bur", [f"INV{n}" for n in (11, 12, 14, 15)]),          # o INV13 fora do ar
           _cartao("scada-cana", [f"INV{n}" for n in (11, 12, 13, 14, 16, 17, 18, 19)])]
MEUS = {"Tupi Paulista": [f"Inversor {c}.{n}" for c in (1, 2) for n in range(1, 11)],
        "Sete Lagoas": [f"Inversor 1.{n}" for n in range(1, 11)],
        "Ipixuna do Pará": [f"Inversor 2.{n}" for n in range(1, 7)],      # a planta 18771929 (a SKID 2)
        "União 1 e 2": [f"UG{c} INVERSOR0{n}" for c in (1, 2) for n in range(1, 7)],
        "Buraco": [f"Inversor 1.{n}" for n in range(1, 6)],
        "Canarana 1": [f"Inversor 1.{n}" for n in range(1, 9)]}


def _trecho(rx):
    m = re.search(rx, TPL, re.S | re.M)
    assert m, f"sumiu da Sala: {rx}"
    return m.group(0)


def _pares():
    if not NODE:
        pytest.skip("node não instalado")
    fonte = "\n".join([
        "const LOGS = %s, MEUS = %s; let COS = {usinas: []}, COSI = {cartoes: %s};" % (json.dumps(LOGS), json.dumps(MEUS), json.dumps(CARTOES)),
        "const cosDe = u => LOGS[u.u] || [], natural = (a, b) => String(a).localeCompare(String(b), 'pt-BR', {numeric: true});",
        _trecho(r"^const chaveInv = .*?;\n"), _trecho(r"^const chaveCos = .*?: null; \};\n"), _trecho(r"^const serieCos = .*?\}; \};\n"),
        _trecho(r"^function invsCos\(u, nomes\) \{.*?\n\}\n"), _trecho(r"^function paresCos\(u, dr\) \{.*?\n\}\n"),
        """const r = {}; for (const u of Object.keys(MEUS)) { const p = paresCos({u}, {inv: MEUS[u].map(n => ({n}))});
          r[u] = p && p.pares ? Object.fromEntries(p.pares.map(x => [x.iv.n, x.s.id])) : {}; }
        console.log(JSON.stringify(r));"""])
    p = subprocess.run([NODE, "-e", fonte], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def test_a_serie_da_2c_liga_cada_inversor_ao_do_logger():
    r = _pares()
    assert len(r["Tupi Paulista"]) == 20 and r["Tupi Paulista"]["Inversor 1.1"] == "TUP:11"
    assert r["Tupi Paulista"]["Inversor 1.10"] == "TUP:20" and r["Tupi Paulista"]["Inversor 2.1"] == "TUPB:11"
    assert len(r["Sete Lagoas"]) == 10 and r["Sete Lagoas"]["Inversor 1.1"] == "SLG:11" and r["Sete Lagoas"]["Inversor 1.10"] == "SLG:20"
    assert r["Ipixuna do Pará"] == {f"Inversor 2.{n}": f"IPC:{10 + n}" for n in range(1, 7)}       # a SKID 2 do logger
    assert len(r["União 1 e 2"]) == 12 and r["União 1 e 2"]["UG1 INVERSOR01"] == "UNI:11" and r["União 1 e 2"]["UG2 INVERSOR06"] == "UNI:16"


def test_o_inversor_fora_do_ar_nao_empurra_a_serie():
    r = _pares()["Buraco"]
    assert r == {"Inversor 1.1": "BUR:11", "Inversor 1.2": "BUR:12", "Inversor 1.4": "BUR:14", "Inversor 1.5": "BUR:15"}


def test_fora_da_2c_a_serie_nao_vale():
    assert _pares()["Canarana 1"] == {}       # o INV11 do Canarana 1 segue sendo o 1.11: sem par, não o 1.1


def test_a_chave_do_servidor_e_a_mesma_da_tela():
    assert sala_cos.chave_inv("UG1 INVERSOR01") == "1.1" and sala_cos.chave_inv("UG2 INVERSOR06") == "2.6"
    assert sala_cos.chave_inv("Inversor 1.10") == "1.10" and sala_cos.chave_inv("INVERSOR03") is None
