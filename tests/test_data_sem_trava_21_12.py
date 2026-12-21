# -*- coding: utf-8 -*-
"""A TRAVA DO strptime (21/12/2026). O `datetime.strptime` do Python guarda a expressão compilada atrás de uma trava única
do processo (`_strptime._cache_lock`). No worker, com várias threads lendo hora em laço e outras ocupando o processador, a
trava vira fila: cada chamada espera a vez do GIL segurando a vez das outras. Em 21/12 a tabela da API PV parou às 13:15 e
o pacote das ocorrências às 13:00, e 22 das 23 amostras das threads em strptime estavam na linha da trava."""
import glob
import os
import re
import sys
import threading
import time
from datetime import datetime

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLAT = os.path.join(RAIZ, "plataforma")
sys.path.insert(0, PLAT)

from datas import ler_data  # noqa: E402

F19, F16, F10, FBR = "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%d/%m/%Y"
CASOS = [("2026-12-21 13:15:55", F19), ("2026-12-21 13:15", F16), ("2026-12-21", F10), ("21/12/2026", FBR),
         ("2026-12-21T13:15:55", "%Y-%m-%dT%H:%M:%S"), ("2026-12-21T13:15", "%Y-%m-%dT%H:%M"),
         ("2026-12-21T13:15:55Z", "%Y-%m-%dT%H:%M:%SZ"),
         ("2026-1-5 7:05:09", F19), ("2026-1-5", F10), ("5/1/2026", FBR), ("2026-12-21  13:15", F16),
         # recusados pelo strptime: têm de continuar recusados (o fromisoformat aceita vários destes)
         ("2026-12-21 24:00:00", F19), ("2026-12-21 24:00", F16), ("2026-02-30", F10), ("30/02/2026", FBR),
         ("2026-12-21T13:15:55", F19), ("2026-12-21 13:15", F19), ("2026-12-21 13:15:55", F16), ("20261221", F10),
         ("2026-W51-1", F10), ("", F10), ("lixo", F19), ("2026-12-21 13:15:55", F10), ("+1/12/2026", FBR),
         (" 1/12/2026", FBR), ("2026-12-21t13:15:55", "%Y-%m-%dT%H:%M:%S"), ("2026-12-21 13:15:55", "%Y-%m-%dT%H:%M:%S"),
         ("2026-12-21\t13:15", F16), ("٢٠٢٦-12-21", F10), ("٢١/12/2026", FBR), ("0000-01-01", F10), ("01/01/0000", FBR), ("2026-12-21 13-15-55", F19), ("2026-12-21 13:15:60", F19), ("2026-12-21 13:15:61", F19)]


@pytest.mark.parametrize("texto,fmt", CASOS)
def test_o_mesmo_resultado_do_strptime(texto, fmt):
    def roda(f):
        try:
            return f(texto, fmt)
        except ValueError:
            return "recusado"
    assert roda(ler_data) == roda(datetime.strptime)


def test_o_que_nao_e_texto_levanta_como_antes():
    for v in (None, 5, datetime(2026, 12, 21)):
        with pytest.raises(TypeError):
            datetime.strptime(v, F10)
        with pytest.raises(TypeError):
            ler_data(v, F10)


def test_o_formato_certo_e_a_tentativa_errada_nao_passam_pelo_strptime(monkeypatch):
    """`_macro_idade_h` tenta quatro formatos em ordem: a tentativa que não serve também não pode ir para a trava."""
    import datas
    monkeypatch.setattr(datas, "_pelo_strptime", lambda t, f: pytest.fail(f"foi ao strptime: {t!r} {f!r}"))
    assert ler_data("2026-12-21 13:15:55", F19) == datetime(2026, 12, 21, 13, 15, 55)
    assert ler_data("21/12/2026", FBR) == datetime(2026, 12, 21)
    for t, f in (("2026-12-21 13:15", F19), ("2026-12-21T13:15:55", F19), ("2026-12-21T13:15:55", F16),
                 ("2026-12-21 13:15:55", "%Y-%m-%dT%H:%M:%S"), ("2026-12-21 13:15:55", F10)):
        with pytest.raises(ValueError):
            ler_data(t, f)


def _ritmo(f, segundos=1.5):
    """Chamadas por segundo com 6 threads lendo hora e 3 só ocupando o processador (o retrato do worker de dia)."""
    para, conta = [False], [0] * 6

    def cpu():
        x = 0
        while not para[0]:
            for i in range(1000):
                x += i * i

    def le(k):
        while not para[0]:
            for m in range(60):
                f(f"2026-12-21 13:{m:02d}:00", F19)
            conta[k] += 60
    ts = [threading.Thread(target=le, args=(k,), daemon=True) for k in range(6)]
    ts += [threading.Thread(target=cpu, daemon=True) for _ in range(3)]
    for t in ts:
        t.start()
    time.sleep(segundos)
    n = sum(conta)
    para[0] = True
    for t in ts:
        t.join(20)
    return n / segundos


def test_nao_entra_na_fila_da_trava():
    """Medido em 21/12 (8 + 3 threads): 3,9 mil chamadas/s pelo strptime e 2,8 milhões/s sem a trava."""
    assert _ritmo(ler_data) > 50_000


def test_ninguem_na_plataforma_volta_a_chamar_o_strptime():
    """Um laço só já basta para formar a fila, e quem chama de vez em quando espera junto. Leitura de data na plataforma é
    pelo `datas.ler_data`; só ele (a reserva) chama o strptime."""
    achados = []
    for arq in sorted(glob.glob(os.path.join(PLAT, "*.py"))):
        if os.path.basename(arq) == "datas.py":
            continue
        with open(arq, encoding="utf-8-sig") as f:
            for n, linha in enumerate(f, 1):
                if re.search(r"\bstrptime\s*\(", linha.split("#", 1)[0]):
                    achados.append(f"{os.path.basename(arq)}:{n}")
    assert not achados, achados


def test_a_mediana_da_frota_da_o_mesmo_valor_com_a_busca_binaria():
    """`_valor_no_tempo` varria a curva inteira a cada consulta (a 2ª que mais ocupava o processador em 21/12)."""
    import random
    import trk_regua_v2 as v2

    def antes(serie, t):
        if not serie or t < serie[0][0] or t > serie[-1][0]:
            return None
        prev = None
        for (tt, yy) in serie:
            if tt == t:
                return yy
            if tt > t:
                if prev is None:
                    return None
                t0, y0 = prev
                if tt == t0:
                    return y0
                return y0 + (yy - y0) * (t - t0) / (tt - t0)
            prev = (tt, yy)
        return None
    rnd = random.Random(21)
    for _ in range(300):
        s = sorted(((rnd.randint(300, 1100), round(rnd.uniform(-60, 60), 2)) for _ in range(rnd.randint(0, 40))),
                   key=lambda p: p[0])                       # minutos repetidos ficam na ordem de chegada
        for t in range(290, 1110, 7):
            assert v2._valor_no_tempo(s, t) == antes(s, t)
