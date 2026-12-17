# -*- coding: utf-8 -*-
"""O logger do COS com o outro nome entre parênteses casa com a usina da Sala (16/12/2026).

Levi, 16/12/2026, com o print do cartão do Monitoramento do COS "Topázio (Matão 2)", 10/10 inversores, SCADA Grid, lido
17:23: "é esse daí que você busca, e já tá com os dados quase que instantâneos". A Sala liga a usina do Tempo real ao
logger pelo nome, e o "Topázio (Matão 2)" virava só "topazio matao 2" (e "topazio matao" sem o número): nunca "matao 2".
A Matão 2 (API PV, plant 18746667) ficava sem logger para a Sala: a curva do dia passado ia à API PV (a do Herbert de
14/12, "a fonte não respondeu em 90 s; COS: não há logger desta usina no Monitoramento do COS"), sem o selo COS e sem as
strings pelo logger. A regra é a do cadastro do Nexus (`nexus/cadastro/casamento.py`, `variantes`): o nome de dentro e
o de fora dos parênteses valem cada um. As funções REAIS da tela (`nomesDoCos`, `trDoCos`, `cosDe`) rodam no node.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

TPL = (Path(__file__).resolve().parent.parent / "plataforma" / "templates" / "sala_controle.html").read_text(encoding="utf-8")
NODE = shutil.which("node")
TR = [{"u": "Matão 2", "g": "apipv", "st": "ok", "inv": 10}, {"u": "Matão 1", "g": "apipv", "st": "ok", "inv": 8},
      {"u": "Coração 1", "g": "thopen-pv", "st": "ok", "inv": 4}, {"u": "Coração 2", "g": "thopen-pv", "st": "ok", "inv": 4},
      {"u": "Guatambu", "g": "apipv", "st": "ok", "inv": 16}, {"u": "Altair 1", "fis": "Altair", "g": "thopen-pv", "st": "ok", "inv": 5}]


def _trecho(rx):
    m = re.search(rx, TPL, re.S | re.M)
    assert m, f"sumiu da Sala: {rx}"
    return m.group(0)


def _roda(js):
    if not NODE:
        pytest.skip("node não instalado")
    fonte = "\n".join([
        "const GR = %s; const todas = () => GR, natural = (a, b) => String(a).localeCompare(String(b), 'pt-BR', {numeric: true});" % json.dumps(TR),
        _trecho(r"^const normN = .*?;\n"), _trecho(r"^const COS_APELIDO = .*?;\n"), _trecho(r"^let COS_PLANTAS = .*?;\n"), _trecho(r"^const numDe = .*?; \};\n"),
        _trecho(r"^const porCodigo = .*?; \};\n"), _trecho(r"^const nomesDoCos = .*?; \};\n"),
        _trecho(r"^const trDoCos = .*?: \[\]; \};\n"), _trecho(r"^const cosDe = .*?;\n"), js])
    p = subprocess.run([NODE, "-e", fonte], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def test_o_nome_entre_parenteses_do_cos_casa_com_a_usina_da_sala():
    r = _roda("""const de = n => trDoCos({nome: n, codigo: "X"}).map(u => u.u);
        let COS = {usinas: [{nome: "Topázio (Matão 2)", fonte: "SCADA Grid"}, {nome: "Guatambú 2", fonte: "SCADA Grid"}]};
        console.log(JSON.stringify({a: de("Topázio (Matão 2)"), b: de("Matão 2 (Topázio)"), c: de("Topázio (Matão 3)"),
                                    d: de("Coração 1 e 2"), e: de("Altair 1"), f: de("Guatambú 2"),
                                    g: cosDe(GR[0]).map(x => x.nome), h: cosDe(GR[1]).map(x => x.nome)}));""")
    assert r["a"] == ["Matão 2"]                 # o caso do print: o nome de dentro dos parênteses
    assert r["b"] == ["Matão 2"]                 # e o de fora, quando é ele o nosso
    assert r["c"] == []                          # o número de dentro manda: a Matão 2 não pega a Matão 3, nem a 1
    assert r["d"] == ["Coração 1", "Coração 2"] and r["e"] == ["Altair 1"] and r["f"] == ["Guatambu"]   # as regras de antes
    assert r["g"] == ["Topázio (Matão 2)"]       # a Sala acha o logger da Matão 2 (o selo COS, a curva, as strings)
    assert r["h"] == []                          # e a Matão 1 segue sem logger
