# -*- coding: utf-8 -*-
"""Leitura de data e hora sem a trava do `datetime.strptime` (21/12/2026).

POR QUE EXISTE. O `strptime` do Python consulta a expressão compilada do formato atrás de uma trava única do processo
(`_strptime._cache_lock`), a cada chamada. Sozinho isso não custa nada; no worker, com várias threads lendo a hora de cada
leitura em laço (as combiners da API PV, os trackers da 2C, a montagem das ocorrências) e outras ocupando o processador, a
trava vira fila: quem a segura perde a vez do GIL, e todos os outros esperam por ele. Medido fora do servidor em
21/12/2026, 8 threads lendo hora e 3 só calculando: 3,9 mil chamadas por segundo pelo strptime, 2,8 milhões sem a trava,
com 100% das amostras na linha da trava. Era o que as pilhas do worker mostravam naquele dia: a tabela da API PV parada
desde as 13:15 (64 usinas "sem comunicação" que estavam lendo) e o pacote das ocorrências desde as 13:00.

`ler_data(texto, formato)` devolve o MESMO que `datetime.strptime(texto, formato)`, e recusa o mesmo com ValueError: os
formatos da casa saem pelo leitor em C do `fromisoformat`, que não tem trava; o texto que não pode ser daquele formato
(quem tenta um formato atrás do outro) é recusado aqui; o resto cai no strptime. **Leitura de data na plataforma é por
aqui** (`tests/test_data_sem_trava_21_12.py` recusa `strptime(` nos outros módulos)."""
from datetime import datetime

# formato → (tamanho exato do texto, o que separa a data da hora, quantos ":")
_ISO = {"%Y-%m-%d": (10, "", 0), "%Y-%m-%d %H:%M": (16, " ", 1), "%Y-%m-%d %H:%M:%S": (19, " ", 2),
        "%Y-%m-%dT%H:%M": (16, "T", 1), "%Y-%m-%dT%H:%M:%S": (19, "T", 2)}


def _pelo_strptime(texto, formato):
    return datetime.strptime(texto, formato)


def ler_data(texto, formato):
    """O `datetime` que `datetime.strptime(texto, formato)` devolve, sem passar pela trava dele."""
    if type(texto) is not str:
        return _pelo_strptime(texto, formato)
    iso = _ISO.get(formato)
    if iso is not None:
        tam, sep, pontos = iso
        if texto.count(":") != pontos or (sep != "T" and "T" in texto) or (sep == "T" and "T" not in texto.upper()):
            raise ValueError("time data %r does not match format %r" % (texto, formato))
        # só o texto que os dois leem igual: o fromisoformat aceita também "20261221", "2026-W51-1" e a hora 24
        if len(texto) == tam and texto[4] == "-" and texto[7] == "-" and (
                not sep or (texto[10] == sep and texto[13] == ":" and texto[11:13] != "24")):
            try:
                return datetime.fromisoformat(texto)
            except ValueError:
                pass
    elif formato == "%d/%m/%Y" and len(texto) == 10 and texto[2] == "/" and texto[5] == "/":
        d, m, a = texto[:2], texto[3:5], texto[6:]
        if (d + m + a).isdigit() and texto.isascii():
            try:
                return datetime(int(a), int(m), int(d))
            except ValueError:
                pass
    return _pelo_strptime(texto, formato)
