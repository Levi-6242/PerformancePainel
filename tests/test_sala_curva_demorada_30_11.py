# -*- coding: utf-8 -*-
"""A curva demorada do banco não vira erro em inglês que fica para sempre (30/11/2026).

Sala de controle, Aparecida 3 (banco da Thopen, plant_id 8), aba Strings, 30/11 às 16:47: o Inversor 2 aberto dizia
"Não consegui ler a curva: signal is aborted without reason" (Levi: "qual o erro aqui?"). A tela desiste da curva em
90 s (`pega`) e o servidor demorou mais que isso naquela hora: a mesma leitura levou 39,9 s às 17:27 (`tempos` da
resposta), quando o normal é 3 a 5 s, e a consulta daqui de fora leva 1,3 s. O servidor terminou e guardou a cópia, mas
a tela guardava o erro e nunca mais pedia. Agora: o tempo esgotado sai em português e, no banco (fonte nossa, sem
custo), a curva é pedida de novo uma vez; o 2º pedido pega a cópia ou espera a leitura que já está no ar.
"""
import re
import shutil as _sh
import subprocess as _sp
from pathlib import Path

import pytest as _pt

_SALA = (Path(__file__).resolve().parent.parent / "plataforma" / "templates" / "sala_controle.html").read_text(
    encoding="utf-8")


def _fn(nome):
    m = re.search(r"(?:async )?function " + nome + r"\(.*?\n}\n", _SALA, re.S)
    assert m, nome
    return m.group(0)


def _node(js):
    node = _sh.which("node")
    if not node:
        _pt.skip("node não instalado")
    base = ("var location={pathname:'/sala',href:''};" + 'const EM_FILA=["greenyellow","salenergia","apolo","axis","sunop"];'
            + _fn("pega") + _fn("pedirCurva"))
    p = _sp.run([node, "-e", base + js], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0, p.stderr
    return p.stdout.strip()


# fetch falso: os N primeiros pedidos nunca respondem (só caem pelo AbortController); os seguintes respondem na hora
_FETCH = """
let pedidos = 0;
function fetchFalso(lentos) {
  globalThis.fetch = (url, o) => { pedidos++;
    if (pedidos <= lentos) return new Promise((_, rej) => o.signal.addEventListener('abort', () => rej(new DOMException('signal is aborted without reason', 'AbortError'))));
    return Promise.resolve({ok: true, status: 200, redirected: false, url, json: async () => ({inversores: [{id: 1}]})}); };
}
"""


def test_tempo_esgotado_sai_em_portugues():
    out = _node(_FETCH + "fetchFalso(9); pega('/x', 50).then(() => console.log('ok'), e => console.log(e.message + '|' + !!e.demorou));")
    assert out == "a fonte não respondeu em 1 s|true"            # 50 ms arredonda para 1 s


def test_curva_do_banco_e_pedida_de_novo_uma_vez():
    out = _node(_FETCH + "fetchFalso(1); pega0 = pega; pega = (u, ms) => pega0(u, 30);"
                "pedirCurva('pg', '/api/pg/curva/8?data=2026-11-30').then(d => console.log(pedidos + '|' + d.inversores.length), e => console.log('erro ' + e.message));")
    assert out == "2|1"


def test_curva_do_banco_desiste_na_segunda_e_diz_por_que():
    out = _node(_FETCH + "fetchFalso(9); pega0 = pega; pega = (u, ms) => pega0(u, 30);"
                "pedirCurva('pg', '/api/pg/curva/8').then(() => console.log('ok'), e => console.log(pedidos + '|' + e.message));")
    assert out == "2|a fonte não respondeu em 1 s"


def test_fonte_paga_nao_ganha_o_segundo_pedido():
    """As fontes fora da fila seguem com um pedido só (a SolarEdge): o 2º seria mais uma chamada à fonte. A API PV ganhou
    o 2º em 16/12/2026 (a Matão 2 de 14/12): o servidor monta a curva UMA vez por chave (`api_spv_usina`), e o 2º pedido
    espera essa montagem sem nova busca paga (`tests/test_sala_curva_e_cor_16_12.py`)."""
    out = _node(_FETCH + "fetchFalso(9); pega0 = pega; pega = (u, ms) => pega0(u, 30);"
                "pedirCurva('solaredge', '/api/solaredge/curva/1?inv=1').then(() => console.log('ok'), e => console.log(pedidos + '|' + e.message));")
    assert out == "1|a fonte não respondeu em 1 s"
    out = _node(_FETCH + "fetchFalso(9); pega0 = pega; pega = (u, ms) => pega0(u, 30);"
                "pedirCurva('pv', '/api/spv/usina/1').then(() => console.log('ok'), e => console.log(pedidos + '|' + e.message));")
    assert out == "2|a fonte não respondeu em 1 s"


def test_lercurva_usa_o_pedido_unico():
    assert "pedir = () => pedirCurva(sk, url, () => { ESPERA_CURVA[ek] = 1;" in _SALA
