# -*- coding: utf-8 -*-
"""O inversor que ficou horas sem mandar leitura não deixa laranja as próprias strings boas (28/12/2026).

A soma do dia de uma string tem uma parcela por leitura, e a string sai "corrente baixa" abaixo de 90% da mediana da usina. O
inversor calado das 9h às 13h soma menos que os vizinhos, e as strings dele, iguais às deles, saíam todas laranja. É o defeito
da caixa de junção que travou (`test_curva_da_caixa_de_juncao_28_12.py`), aqui em quem manda a própria corrente: até 10% do
sol de diferença, a soma se corrige; acima, o inversor só se compara consigo mesmo.
"""
import json
from datetime import datetime

import pytest

import app
from test_curva_da_caixa_de_juncao_28_12 import DEVS, HOJE, I21, I22, I23, ONTEM, _do_inversor, _Fonte, _inv, _sol, usina  # noqa: F401

BOAS = [9.0, 9.1, 9.0, 9.2]
CALADO = [("09:00", "13:00")]


def _min(h):
    return int(h[:2]) * 60 + int(h[3:])


def _le(inv, correntes, dia=HOJE, fora=(), parado=(), tarde=1.0, ini="06:00", fim="18:00", passo=5):
    """O dia de um inversor que manda a própria corrente, da leitura mais nova para a mais velha, como a API manda. `fora` = os
    trechos (de, até) em que nenhuma leitura chegou; `parado` = os que chegaram com a corrente a zero; `tarde` = quanto da
    corrente ele faz depois do meio-dia."""
    out = []
    for m in range(_min(ini), _min(fim) + 1, passo):
        h = f"{m // 60:02d}:{m % 60:02d}"
        if any(de <= h < ate for de, ate in fora):
            continue
        sol = 0.0 if any(de <= h < ate for de, ate in parado) else _sol(m / 60) * (tarde if h > "12:00" else 1.0)
        cj = {f"Ipv{i + 1}": round(c * sol, 2) for i, c in enumerate(correntes)}
        out.append({"idefinversor": inv, "tsleitura_new": f"{dia} {h}:00", "conteudojson": json.dumps(dict(cj, Pac=100.0))})
    return out[::-1]


def _das_caixas(*leituras):
    """As mesmas leituras, mandadas pela caixa de junção de cada inversor (o `sn` dela é "CMB" + o número de série dele)."""
    esn = {d["device_id"]: d["device_esn"] for d in DEVS}
    return [{"idcombiner": r["idefinversor"] + 1000, "tsleitura": r["tsleitura_new"],
             "conteudojson": dict(json.loads(r["conteudojson"]), sn="CMB" + esn[r["idefinversor"]], tsleitura=r["tsleitura_new"], Upv1=900)}
            for r in leituras]


@pytest.fixture
def abre(usina, monkeypatch):                                                                               # noqa: F811
    """A rota da curva às 18:01 de 28/12/2026, numa usina sem marca de String Box. Devolve abre(leituras, dia) → a resposta."""
    class _Relogio(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 28, 18, 1, 0)
    monkeypatch.setattr(app, "datetime", _Relogio)
    monkeypatch.setattr(app, "STRING_BOX", set())
    return lambda leituras, dia=HOJE, caixas=(): usina(_Fonte(leituras, caixas), dia)


def _laranja(d):
    return {i["nome"]: [s["nome"] for s in i["strings"] if s["sub"]] for i in d["inversores"]}


@pytest.mark.parametrize("dia", [HOJE, ONTEM], ids=["hoje", "ontem"])
def test_o_inversor_sem_leitura_das_9h_as_13h_nao_fica_laranja(abre, dia):
    d = abre(_le(I21, BOAS, dia) + _le(I22, BOAS, dia, fora=CALADO) + _le(I23, BOAS, dia), dia)
    assert _laranja(d) == {"Inversor 2.1": [], "Inversor 2.2": [], "Inversor 2.3": []}
    assert d["total_abaixo"] == 0 and not any(i.get("inv_sub") for i in d["inversores"])


def test_a_string_fraca_do_inversor_que_calou_segue_laranja(abre):
    """Fora da comparação com os vizinhos, fica a de dentro do inversor: a string a 60% das irmãs é defeito de verdade."""
    d = abre(_le(I21, BOAS) + _le(I22, [9.0, 5.4, 9.1, 9.0], fora=CALADO) + _le(I23, BOAS))
    assert _laranja(d) == {"Inversor 2.1": [], "Inversor 2.2": ["ST 02"], "Inversor 2.3": []}
    assert d["total_abaixo"] == 1


@pytest.mark.parametrize("fora", [(), [("06:00", "11:00")]], ids=["dia_inteiro", "calado_de_manha"])
def test_quem_perdeu_muito_sol_nao_se_compara_nem_com_a_soma_corrigida(abre, fora):
    """O 2.2 faz 85% à tarde: no dia inteiro dá 93% dos vizinhos, e nada é laranja. Calado de manhã, sobra só a tarde dele, e a
    soma corrigida pelo sol daria 88%: acima de 10% de diferença, a conta não diz mais nada."""
    d = abre(_le(I21, BOAS) + _le(I22, BOAS, tarde=.85, fora=fora) + _le(I23, BOAS))
    assert _laranja(d) == {"Inversor 2.1": [], "Inversor 2.2": [], "Inversor 2.3": []}


def test_o_inversor_que_calou_pouco_se_compara_no_mesmo_trecho(abre):
    """Meia hora perto do meio-dia são 8% da soma: a string a 97% das vizinhas caía abaixo dos 90%, e a fraca segue fraca."""
    d = abre(_le(I21, [9.0] * 4) + _le(I22, [8.73, 8.73, 8.73, 7.74], fora=[("11:30", "12:00")]) + _le(I23, [9.0] * 4))
    assert [(s["nome"], s["pct"], s["sub"]) for s in _inv(d, "Inversor 2.2")["strings"]] == [
        ("ST 01", 97, False), ("ST 02", 97, False), ("ST 03", 97, False), ("ST 04", 86, True)]


def test_a_leitura_perdida_aos_poucos_tambem_nao_deixa_laranja(abre):
    """A comunicação ruim derruba leituras soltas o dia todo: nenhum trecho fica vazio, e a soma cai do mesmo jeito."""
    d = abre(_le(I21, BOAS) + _le(I22, BOAS, passo=10) + _le(I23, BOAS))
    assert _laranja(d) == {"Inversor 2.1": [], "Inversor 2.2": [], "Inversor 2.3": []}


def test_o_inversor_parado_que_seguiu_lendo_segue_laranja(abre):
    """A leitura que chega a zero é parada de verdade, e não falta de leitura."""
    d = abre(_le(I21, BOAS) + _le(I22, BOAS, parado=CALADO) + _le(I23, BOAS))
    assert _laranja(d) == {"Inversor 2.1": [], "Inversor 2.2": ["ST 01", "ST 02", "ST 03", "ST 04"], "Inversor 2.3": []}
    assert _inv(d, "Inversor 2.2")["inv_sub"] is True


def test_a_string_fraca_de_quem_leu_o_dia_todo_aparece_com_a_maioria_calada(abre):
    """Dois dos três calados: a mediana da usina é a deles, e a string a 60% de quem leu tudo passava por boa, a 107%."""
    d = abre(_le(I21, BOAS, fora=CALADO) + _le(I22, [9.0, 5.4, 9.1, 9.0]) + _le(I23, [7.0] * 4, fora=CALADO))
    assert _laranja(d) == {"Inversor 2.1": [], "Inversor 2.2": ["ST 02"], "Inversor 2.3": ["ST 01", "ST 02", "ST 03", "ST 04"]}


def test_o_tamanho_do_inversor_nao_muda_a_parte_do_sol(abre):
    """Dois inversores de 12 strings e dois de 4, e um dos grandes perde 16% do sol. Pela soma de cada inversor, com ele calado
    o típico da hora seria o pequeno: a perda daria 6%, a correção sairia curta e as 12 strings boas dele ficariam laranja."""
    d = abre(_le(I21, [9.0] * 12, fora=[("11:30", "12:30")]) + _le(I22, [9.0] * 12) + _le(I23, [9.0] * 4) + _le(I23 + 1, [9.0] * 4))
    assert len(d["inversores"]) == 4 and not any(_laranja(d).values())


def test_sem_falha_de_leitura_os_numeros_sao_os_da_soma(abre):
    """Cada inversor lê no seu minuto, um acorda antes e outro já mandou a leitura que os vizinhos ainda não mandaram: nada
    disso é falha, e a soma, a mediana e o % saem como sempre, valor a valor."""
    leituras = {I21: _le(I21, BOAS, ini="05:31", fim="10:01", passo=2), I22: _le(I22, [9.0, 5.4, 9.1, 9.0], ini="06:00", fim="09:58", passo=2),
                I23: _le(I23, [7.9] * 4, ini="06:06", fim="09:58", passo=2)}
    d = abre([r for rr in leituras.values() for r in rr])
    soma = {i: [round(sum(json.loads(r["conteudojson"])[f"Ipv{n}"] for r in rr), 1) for n in range(1, 5)] for i, rr in leituras.items()}
    med = sorted(v for vv in soma.values() for v in vv)[6]
    assert d["mediana_usina"] == med
    for i in d["inversores"]:
        assert [(s["energia"], s["pct"], s["sub"]) for s in i["strings"]] == [(v, round(100 * v / med), v < med * .9) for v in soma[i["id"]]]
        assert (i["mediana"], i["med_usina"]) == (sorted(soma[i["id"]])[2], sorted(sorted(v)[2] for v in soma.values())[1])
        assert set(i) == {"id", "nome", "n_strings", "mediana", "media", "abaixo", "strings", "curva", "nota", "temp", "pac", "unidade",
                          "med_usina", "inv_sub", "mediana_usina"}
    assert _laranja(d) == {"Inversor 2.1": [], "Inversor 2.2": ["ST 02"], "Inversor 2.3": ["ST 01", "ST 02", "ST 03", "ST 04"]}


def test_a_caixa_que_leu_na_frente_nao_fica_laranja(abre):
    """Às 10:00 só a caixa do 2.1 já tinha lido. Os 10 min que se abriam ali valiam por inteiro: as outras duas subiam 8%, e a
    string a 97% das vizinhas saía laranja na que leu primeiro."""
    caixas = _das_caixas(*_le(I21, [9.0, 9.0, 9.0, 8.73], fim="10:00"), *_le(I22, [9.0] * 4, fim="09:55"), *_le(I23, [9.0] * 4, fim="09:55"))
    d = abre(_do_inversor(I21) + _do_inversor(I22) + _do_inversor(I23), caixas=caixas)
    assert _laranja(d) == {"Inversor 2.1": [], "Inversor 2.2": [], "Inversor 2.3": []}
    assert _inv(d, "Inversor 2.2")["strings"][0]["energia"] == round(sum(round(9 * _sol(m / 60), 2) for m in range(360, 596, 5)), 1)
