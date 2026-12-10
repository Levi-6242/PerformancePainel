# -*- coding: utf-8 -*-
"""A lista "Fontes do tempo real" da Sala de controle não pulsa mais (Levi, 10/12/2026: "tira esse pulsar escroto").

Desde a 15ª rodada a fonte com ocorrência nova pulsava a borda do cartão, a usina pulsava a linha e a etiqueta com a
contagem piscava, até alguém clicar. Em 10/12, com 6 das 10 fontes com novidade, a lateral inteira ficava piscando.
Sai o movimento da lateral; a contagem das novas segue na etiqueta, parada. O pulso de dentro da usina (o inversor e a
aba, pedido em 17/11: "até eu clicar e ser levado para o problema") não foi pedido para sair e fica."""
import re
from pathlib import Path

TPL = (Path(__file__).resolve().parent.parent / "plataforma" / "templates" / "sala_controle.html").read_text(encoding="utf-8")


def _arvore():
    i = TPL.index("function arvore() {")
    return TPL[i:TPL.index('$("arvore").innerHTML = h;', i)]


def test_a_lista_de_fontes_nao_marca_nada_para_pulsar():
    a = _arvore()
    assert "pulsa" not in a, "nem a fonte nem a usina levam mais a classe que anima"
    # a contagem das ocorrências novas continua na fonte e na usina
    assert "pill(nNovas(g.usinas))" in a and "pill(nNovas([u]))" in a


def test_nao_sobrou_regra_de_pulso_para_a_lateral():
    assert ".lado .f.pulsa" not in TPL and ".lado .u.pulsa" not in TPL
    assert "pulsoF" not in TPL, "a animação da borda do cartão da fonte não tem mais quem use"


def test_a_etiqueta_das_novas_so_pisca_onde_ainda_ha_pulso():
    regras = re.findall(r"([^{}]+)\{[^{}]*animation:pulsoN[^{}]*\}", TPL)
    assert regras, "a etiqueta segue piscando no inversor e na aba"
    assert all(".lado" not in r for r in regras)


def test_o_pulso_de_dentro_da_usina_fica():
    assert ".tela .il.pulsa{animation:pulsoL 1.8s ease-in-out infinite}" in TPL
    assert ".abas .aba.pulsa{animation:pulsoL 1.8s ease-in-out infinite" in TPL
    assert "@keyframes pulsoL" in TPL and "@keyframes pulsoI" in TPL and "@keyframes pulsoN" in TPL
