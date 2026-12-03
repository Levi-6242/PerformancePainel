# -*- coding: utf-8 -*-
"""Strings do tempo real sem depender do caminho /monitoramento (Levi, 22/09/2026).

O sintoma: no servidor, em qualquer fonte (Thopen, Athon, 2C), o tempo real não carregava as
strings. O iframe `monitoramento?fonte=thopen-pv&embed=1&view=strings` voltava **502 em 26 ms, com
corpo vazio** — rápido e pequeno demais para ser fonte de dado lenta.

A causa não está no código. Medido de fora, sem login:

  /monitoramento…     502  `Server: Caddy`, SEM `Via`        ← o próprio Caddy respondeu
  /tempo-real          302  `Server: waitress`, `Via: 1.1 Caddy` ← a plataforma, repassada

Sem login a plataforma responde 302 para o login em qualquer página — então o 502 prova que o
pedido nunca chegou nela. E o formato do caminho entrega a regra: `/monitoramento`,
`/monitoramento/` e `/monitoramento/x` caem; `/monitoramentoX` passa; `/Monitoramento` cai também
(o casamento de caminho do Caddy ignora maiúscula). O Caddyfile do servidor — que hospeda vários
apps no mesmo domínio, cada um num caminho — tem uma rota própria para `/monitoramento` apontando
para um serviço que não está de pé, e ela sequestra a tela da plataforma.

O conserto de verdade é no Caddy (tirar ou renomear essa rota). Enquanto isso, a plataforma para de
depender do caminho: a mesma tela responde em `/monitor`, e todo link interno aponta para lá ou
direto para `/tempo-real`. `/monitoramento` segue funcionando — na máquina local e no dia em que o
Caddy for corrigido, links antigos e favoritos voltam sozinhos.

Desde 02/12/2026 o Monitoramento saiu (a Sala de controle o substituiu) e o /monitor e o /monitoramento só redirecionam
(tests/test_telas_substituidas.py). Fica a regra que segue valendo: nenhum link interno aponta para o caminho
sequestrado.
"""
import pathlib
import re

import app

RAIZ = pathlib.Path(app.__file__).resolve().parents[1]


def _arquivos_com_link():
    base = [RAIZ / "docs" / "redesign" / "Entrada.html", RAIZ / "docs" / "redesign" / "Monitoramento (novo design).html"]
    base += sorted((RAIZ / "plataforma" / "templates").glob("*.html"))
    base += sorted((RAIZ / "plataforma" / "static").glob("*.js"))
    return [p for p in base if p.exists()]


def test_nenhum_link_interno_aponta_para_o_caminho_sequestrado():
    """O coração do conserto. Um único `href="/monitoramento"` esquecido é uma tela que no servidor
    abre em 502 — e em 502 sem corpo, que não diz nada a quem clicou."""
    achados = []
    for p in _arquivos_com_link():
        for n, linha in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"""["'`]/monitoramento\b""", linha):
                achados.append(f"{p.name}:{n}: {linha.strip()[:90]}")
    assert not achados, "links que ainda dependem de /monitoramento:\n" + "\n".join(achados)
