# -*- coding: utf-8 -*-
"""Guardar uma curva grande num bloco só da memória (25/12/2026).

O caso: às 18:45 de 25/12 o worker tinha ~1,8 GB já soltos que o Linux não recolhia, em 2,8 milhões de pedaços de ~2,7 KB
(o Raio-X do Nexus). A resposta da fonte tem dezenas de milhares de pontos; o cache fica com uma parte deles, e cada ponto
é um objeto pequeno no meio do que foi solto. O Linux só recolhe página inteira (4 KB): um ponto vivo prende a página toda.
Trocar o alocador não resolve. Medido no Linux com dados inventados, os mesmos 778 mil pontos (só 184 MB em uso) seguravam
de 976 a 1.082 MB nos quatro alocadores; guardados num bloco por resposta, 76 MB, e a limpeza de 10 em 10 min volta a valer.

`guarda` devolve o bloco e `abre` devolve o mesmo dado, com os mesmos tipos, valores e nulos. É o pickle do Python, só na
memória deste processo: o bloco nunca vai ao disco nem à rede, e `abre` nunca lê o que veio de fora. Quem lê recebe uma
cópia, então mexer nela não estraga o que está guardado. Prova: tests/test_curvas_num_bloco_25_12.py."""
import pickle
from collections.abc import Mapping


def guarda(dado) -> bytes:
    return pickle.dumps(dado, pickle.HIGHEST_PROTOCOL)


def abre(guardado):
    """O dado de `guarda`; o que não é bloco (vazio, ou posto à mão num teste) volta como está."""
    return pickle.loads(guardado) if isinstance(guardado, bytes) else guardado


class Linhas:
    """As linhas de um livro grande num bloco só, lidas como a lista (28/12/2026: a dimensão de equipamento tem 49 mil linhas,
    e soltas eram 395 mil objetos). O tamanho sai na hora; cada `for` abre uma cópia, que some no fim dele. Quem precisa delas
    toda hora guarda o que tirou. Prova: tests/test_depara_foto_em_bloco_28_12.py."""
    __slots__ = ("_bloco", "_n")

    def __init__(self, linhas):
        self._bloco, self._n = guarda(linhas), len(linhas)

    def __len__(self):
        return self._n

    def __iter__(self):
        return iter(abre(self._bloco))


class EmBlocos(Mapping):
    """Um dicionário lido por chave, com o valor de cada chave num bloco: quem pede uma abre só a dela, na hora, e recebe uma
    cópia (28/12/2026, o índice da disponibilidade). `soltos` = as chaves que ficam como vieram, por serem lidas uma vez por
    item num laço; número, texto e nulo também ficam. Prova: tests/test_indice_disp_em_bloco_28_12.py."""
    __slots__ = ("_guardado",)

    def __init__(self, dado, soltos=()):
        self._guardado = {k: guarda(v) if isinstance(v, (dict, list)) and k not in soltos else v for k, v in dado.items()}

    def __getitem__(self, chave):
        return abre(self._guardado[chave])

    def __contains__(self, chave):                       # o do Mapping abriria o bloco para responder
        return chave in self._guardado

    def __iter__(self):
        return iter(self._guardado)

    def __len__(self):
        return len(self._guardado)
