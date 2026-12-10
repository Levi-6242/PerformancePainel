# -*- coding: utf-8 -*-
"""A lista da Sala sem o que repete (Levi, 10/12/2026, as Guatambu da API PV).

"Esse lance de sem comunicação, ele já está pintado em lilás. Aí seria uma redundância [...] Se for redundante, pode
tirar. Outra coisa, tira esse selo de COS aí. Pode ter algum traço ali antes da bolinha, mas esse selo causa muita
poluição visual desnecessária."

O "!" das fontes que não batem saía em toda usina da API PV com a fonte sem comunicação e o logger do COS lendo: a
bolinha lilás ao lado já dizia que a fonte está sem comunicação. Agora o "!" fica para o que a lista não mostra (a
quantidade de inversores; a fonte lendo e o logger mudo), e o "COS está lendo" segue no lado a lado. O selo "COS" virou um
traço fino. Os testes rodam a função REAL (`calcDvg`) no node."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

TPL = (Path(__file__).resolve().parent.parent / "plataforma" / "templates" / "sala_controle.html").read_text(encoding="utf-8")


def _ate(prefixo, fim):
    i = TPL.index("\n" + prefixo) + 1
    return TPL[i:TPL.index(fim, i) + len(fim)]


def _calc(usinas, cos):
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    js = "\n".join([
        "let D = {grupos: [{id: 'thopen', usinas: %s}]}, COS = {usinas: %s};" % (json.dumps(usinas), json.dumps(cos)),
        # o casamento pelo nome tem testes próprios: aqui, o logger diz a usina dele
        "const trDoCos = x => D.grupos[0].usinas.filter(u => u.u === x.tr).map(u => ({...u, g: 'thopen'}));",
        "const doScadaGrid = u => false, nomesDoCos = x => [x.tr.toLowerCase()], normN = s => String(s).toLowerCase();",
        _ate("let DVG = {}", "\n}"),
        "calcDvg(); console.log(JSON.stringify({DVG, DVGI, COSU}));"])
    p = subprocess.run([node, "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def _log(tr, grupo="lendo", inv=5, min_=3):
    return {"fonte": "SCADA Grid", "tr": tr, "nome": tr, "grupo": grupo, "inversores_total": inv, "minutos_atras": min_}


def test_a_fonte_sem_comunicacao_com_o_cos_lendo_nao_ganha_o_aviso():
    r = _calc([{"u": "Guatambu 2", "st": "sem_comm", "inv": 5}], [_log("Guatambu 2")])
    assert r["DVG"] == {}                                                              # a bolinha lilás já diz
    assert r["DVGI"] == {"thopen|Guatambu 2": "a fonte está sem comunicação e o logger do COS está lendo"}   # o lado a lado diz
    assert r["COSU"] == {"thopen|Guatambu 2": 1}                                        # o traço do COS segue


def test_o_que_a_lista_nao_mostra_segue_com_o_aviso():
    r = _calc([{"u": "A", "st": "ok", "inv": 5}, {"u": "B", "st": "sem_comm", "inv": 13}],
              [_log("A", grupo="sem_comunicacao"), _log("B", inv=12)])
    assert r["DVG"]["thopen|A"] == "a fonte está lendo e o logger do COS está sem comunicação"   # o logger mudo: a lista não mostra
    assert r["DVG"]["thopen|B"] == "a fonte tem 13 inversores e o logger do COS, 12"            # a quantidade, mesmo sem comunicação
    assert "thopen|A" not in r["DVGI"]


def test_o_selo_cos_virou_um_traco_e_o_lado_a_lado_diz_a_comunicacao():
    css = TPL[TPL.index(".cosm{"):TPL.index("}", TPL.index(".cosm{"))]
    assert "width:2px" in css and "border:" not in css and "font-size" not in css
    i = TPL.index('<span class="cosm"')
    assert TPL[TPL.index(">", i) + 1:TPL.index("</span>", i)] == ""                  # sem a palavra COS
    assert 'aria-label="tem logger no COS"' in TPL[i:TPL.index("</span>", i)]
    assert '"<b>Comunicação:</b> " + esc(di)' in TPL and 'di = DVGI[u.g + "|" + u.u]' in TPL
