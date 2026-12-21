# -*- coding: utf-8 -*-
"""No dia 1 do mês a parada que vem do mês anterior segue EM ABERTO (01/12/2026).

Sala de controle, Jucurutu 1.2, Inversor 2.1: a string 23 a 0 A na aba Strings e, nas Ocorrências, "23/11 10:00 · 1 string
sem corrente · encerrada" com "0 em aberto" (Levi: "Por qual motivo a ocorrência está encerrada?"). O pacote de falhas de
dezembro, às 10:45 do dia 1, só tinha o próprio dia 1; a tela chama de aberta a parada que seguia no último dia FECHADO
do pacote, e não havia nenhum: tudo saía "encerrada", a contagem zerava e a idade e as novidades sumiam, na tela e no
sino do Nexus. O dia fechado do dia 1 é ontem, que mora no pacote do mês anterior.
"""
import re
import shutil as _sh
import subprocess as _sp
from pathlib import Path

import pytest as _pt

import sala_controle as S

_SALA = (Path(__file__).resolve().parent.parent / "plataforma" / "templates" / "sala_controle.html").read_text(
    encoding="utf-8")


def _fn(nome):
    m = re.search(r"function " + nome + r"\(.*?\n}\n", _SALA, re.S)
    assert m, nome
    return m.group(0)


def _node(js):
    node = _sh.which("node")
    if not node:
        _pt.skip("node não instalado")
    isode = re.search(r"const isoDe = .*?;\n", _SALA).group(0)
    p = _sp.run([node, "-e", isode + _fn("ultimoFechado") + js], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0, p.stderr
    return p.stdout.strip()


_NOV = ["2026-11-%02d" % d for d in range(1, 31)]
_CASOS = [
    (["2026-12-01"], "2026-12-01", "2026-11-30"),                 # o caso: dia 1, o pacote só com hoje
    (["2026-01-01"], "2026-01-01", "2025-12-31"),                 # virada do ano
    (_NOV[:16], "2026-11-16", "2026-11-15"),                      # dia comum: ontem, do próprio pacote
    (_NOV[:14], "2026-11-16", "2026-11-14"),                      # pacote atrasado: o último fechado que ele tem
    (_NOV, "2026-12-01", "2026-11-30"),                           # o pacote de novembro visto no dia 1
]


def test_ultimo_fechado_na_tela():
    for dias, hoje, ult in _CASOS:
        assert _node("console.log(ultimoFechado(%r, %r))" % (dias, hoje)) == ult, (dias[-1], hoje)
    assert _node("console.log(String(ultimoFechado([], '2026-12-01')))") == "undefined"      # sem pacote, nada é aberto


def test_ultimo_fechado_no_servidor_e_a_mesma_regra():
    for dias, hoje, ult in _CASOS:
        assert S.ultimo_fechado(dias, hoje) == ult, (dias[-1], hoje)
    assert S.ultimo_fechado([], "2026-12-01") is None


def test_a_sala_usa_a_regra_e_nao_a_conta_antiga():
    assert "ult = ultimoFechado(d.dias, hoje)" in _SALA
    assert "fechados = d.dias.filter(x => x < hoje)" not in _SALA
    # a regra de aberta mudou em 19/12/2026 (auditoria das Ocorrências): `d1 >= ult` sozinho dizia "em aberto" a 284
    # quedas que já tinham fim (Primavera 1, Inv 1.4: voltou 17/12 09:20, "em aberto há 29 h"). Vale o estado que o
    # worker publica; o pacote de antes do campo usa a regra daqui, agora olhando também o fim
    assert "aberta: !!ult && e.d1 >= ult" not in _SALA
    assert 'aberta: estStr(e, ult) === "em_aberto"' in _SALA
    assert 'e.estado || (e.fim ? "voltou" : (!!ult && e.d1 >= ult ? "em_aberto" : "sem_noticia"))' in _SALA


def test_o_sino_ve_a_parada_nova_no_dia_1():
    """A string que parou no dia 1 de manhã é novidade no sino; antes saía como "já voltou" até o dia 2."""
    pac = {"strings": {"rows": [{"dia": "2026-12-01"}],
                       "episodios": [{"usina": "Usina A", "inversor": "Inversor 2.1", "string": "ST 23", "d0": "2026-12-01",
                                      "d1": "2026-12-01", "inicio": "2026-12-01 09:10"}]},
           "trackers": {"rows": []}}
    r = S.novas_por_usina(pac, {}, "2026-11-30 18:00", set(), "2026-12-01")
    assert [(u["usina"], u["strings"], u["inv"]) for u in r] == [("Usina A", 1, ["Inversor 2.1"])]
    # a que vinha de novembro (idade real de 23/11) segue fora: já existia antes da pessoa abrir a Sala
    idade = {"strings": {"Usina A|Inversor 2.1|ST 23": {"d0": "2026-11-23", "inicio": "2026-11-23 10:00", "antes": False}}}
    assert S.novas_por_usina(pac, idade, "2026-11-30 18:00", set(), "2026-12-01") == []
