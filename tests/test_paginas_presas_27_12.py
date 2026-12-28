# -*- coding: utf-8 -*-
"""Quem prende a memória já solta (27/12/2026): as páginas de 4 KB que cada variável toca."""
import ctypes
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plataforma"))
import app  # noqa: E402
import medida_memoria as mm  # noqa: E402


def _na_mao(objs):
    """As páginas tocadas por textos soltos, contadas com um conjunto."""
    return len({p for o in objs for p in range(id(o) >> 12, ((id(o) + sys.getsizeof(o) - 1) >> 12) + 1)})


def test_conta_as_paginas_como_na_mao():
    textos = tuple("%06d" % i * 60 for i in range(3000))
    v = mm.paginas_presas([("a", textos)], fora=False)["variaveis"][0]
    assert v["objetos"] == 3001
    assert v["paginas_mb"] == round(_na_mao((textos,) + textos) * 4096 / 2**20, 1)
    assert v["so_dela_mb"] == v["paginas_mb"]


def test_espalhado_prende_mais_que_seguido():
    """Um texto a cada 64 fica, e o resto sai: o que ficou toca muito mais página do que ocupa."""
    todos = [("%05d" % i) * 10 for i in range(64000)]
    espalhados, bloco = tuple(todos[::64]), (b"x" * sum(sys.getsizeof(t) for t in todos[::64]),)
    a, b = mm.paginas_presas([("solto", espalhados), ("bloco", bloco)], fora=False)["variaveis"]
    assert a["paginas_mb"] > 5 * a["dado_mb"] and b["paginas_mb"] < 2 * max(0.1, b["dado_mb"])


def test_o_objeto_de_duas_variaveis_conta_uma_vez_e_nao_e_so_da_primeira():
    comum = ["%07d" % i * 40 for i in range(2000)]
    a, b = mm.paginas_presas([("a", {"x": comum}), ("b", [comum])], fora=False)["variaveis"]
    assert a["objetos"] > 2000 and b["objetos"] == 1


@pytest.mark.skipif(not mm._AREA, reason="só no CPython de 64 bits")
def test_a_area_da_lista_do_dicionario_e_do_conjunto():
    lista = [object(), object(), object()]
    (_o, _n), (area, n) = mm._blocos_de(lista)
    assert n >= 24 and [ctypes.c_void_p.from_address(area + 8 * i).value for i in range(3)] == [id(x) for x in lista]
    for v in ({i: i for i in range(500)}, set(range(500))):
        blocos = mm._blocos_de(v)
        assert len(blocos) == 2 and blocos[1][0] and sum(n for _e, n in blocos) == sys.getsizeof(v)
    assert len(mm._blocos_de([])) == len(mm._blocos_de({})) == 1


def test_tabela_do_pandas_com_texto_e_ciclo():
    import pandas as pd
    df = pd.DataFrame({"a": pd.Series(["t%05d" % i for i in range(5000)], dtype=object), "b": range(5000)})
    v = mm.paginas_presas([("df", df)], fora=False)["variaveis"][0]
    assert v["objetos"] >= 5000 and v["dado_mb"] > 0.2
    ciclo = []
    ciclo.append(ciclo)
    assert mm.paginas_presas([("c", ciclo)], fora=False)["variaveis"][0]["objetos"] == 1


def test_o_que_uma_funcao_segura_em_outra_thread_aparece_no_fora():
    import threading
    pronto, solta = threading.Event(), threading.Event()

    def conta_das_falhas():
        registro = [{"ponto": "%08d" % i * 30} for i in range(20000)]
        pronto.set()
        solta.wait(30)
        return len(registro)
    t = threading.Thread(target=conta_das_falhas)
    t.start()
    pronto.wait(30)
    try:
        r = mm.paginas_presas([("nada", [])])
    finally:
        solta.set()
        t.join()
    assert r["fora"]["dado_mb"] > 5 and r["fora"]["quem"][0]["nome"] == "conta_das_falhas: registro"
    assert r["parcial"] is False and r["tocadas_mb"] > 0


def test_a_medida_nao_segura_o_que_a_funcao_ja_soltou():
    """O laço que nunca acaba solta o que carregou: até o Python 3.12 o `f_locals` guardaria uma cópia (27/12/2026)."""
    import threading
    import weakref

    class Peso:
        pass
    medido, largado, fim, ref = threading.Event(), threading.Event(), threading.Event(), []

    def laco():
        carga = Peso()
        ref.append(weakref.ref(carga))
        medido.wait(30)
        carga = None                                        # noqa: F841 — é o que o laço faz ao fim da volta
        largado.set()
        fim.wait(30)
    t = threading.Thread(target=laco)
    t.start()
    try:
        while not ref:
            pass
        mm.paginas_presas([("nada", [])])
        medido.set()
        assert largado.wait(30) and ref[0]() is None
    finally:
        medido.set()
        fim.set()
        t.join()


def test_o_modulo_em_execucao_nao_perde_as_variaveis():
    quadro = sys._getframe()
    assert "quadro" in dict(mm._variaveis_da_funcao(quadro)) and quadro is not None
    ns = {"mm": mm, "sys": sys}
    exec("x = 1\nr = mm._variaveis_da_funcao(sys._getframe())", ns)
    assert ns["r"] == [] and ns["x"] == 1


def test_nunca_pelo_coletor():
    """O `gc.get_objects()` devolve lista e tupla pela metade: ler uma derrubou o processo em 27/12/2026."""
    with open(mm.__file__, encoding="utf-8") as f:
        assert "gc.get_objects()" not in "".join(li for li in f if not li.strip().startswith("#"))


def test_para_no_teto_de_processador():
    r = mm.paginas_presas([("g", [[str(i)] for i in range(200000)]), ("h", [1])], cpu_s=0.0)
    assert r["parcial"] and r["variaveis"][0]["ao_menos"] and len(r["variaveis"]) == 1 and r["fora"] is None


def _maquina(monkeypatch, worker_mb, livre_mb, passada=0):
    monkeypatch.setattr(app, "_PRESAS", {"passada": passada, "ultima": None})
    monkeypatch.setattr(app.medida_memoria, "_campos_kb", lambda c: (
        {"MemAvailable": livre_mb * 1024} if c == "/proc/meminfo" else {"VmRSS": worker_mb * 1024, "VmSwap": 0}))


def test_o_worker_mede_com_1h_e_com_4h_no_ar(monkeypatch):
    feitas = []
    _maquina(monkeypatch, 3000, 6000)
    monkeypatch.setattr(app, "_RELATORIO_ESTADO", {"medidas": {"app._trk_eventos": {"mb": 9}, "app.nao_existe": {"mb": 5}}})
    monkeypatch.setattr(app.medida_memoria, "paginas_presas",
                        lambda alvo, resto=(), marcas=None, **k: (feitas.append([n for n, _v in alvo]),
                                                                  marcas.update(visto={1: 2}, paginas={3: 4}), {"ok": 1})[-1])
    lidas = []
    monkeypatch.setattr(app.medida_heap, "medir", lambda visto, paginas, **k: lidas.append((visto, paginas)) or {"regioes": 2})
    assert [i for i in range(1, 80) if app._presas_passada()] == [6, 24]
    assert feitas[0] == ["app._trk_eventos"] and app._PRESAS["ultima"] == {"ok": 1, "total_mb": 3000,
                                                                                         "alocador": {"regioes": 2}}
    assert lidas == [({1: 2}, {3: 4})] * 2


def test_a_leitura_do_alocador_que_falha_nao_leva_a_das_variaveis(monkeypatch):
    _maquina(monkeypatch, 3000, 6000, passada=5)
    monkeypatch.setattr(app, "_RELATORIO_ESTADO", {"medidas": {"app._trk_eventos": {"mb": 9}}})
    monkeypatch.setattr(app.medida_memoria, "resto_do_processo", lambda pasta: [])
    monkeypatch.setattr(app.medida_heap, "medir", lambda *a, **k: 1 / 0)
    r = app._presas_passada()
    assert r["variaveis"][0]["nome"] == "app._trk_eventos" and "alocador" not in r


@pytest.mark.parametrize("worker_mb,livre_mb", [(4600, 6000), (3000, 2000), (0, 6000)])
def test_sem_folga_ou_fora_do_linux_nao_mede(monkeypatch, worker_mb, livre_mb):
    _maquina(monkeypatch, worker_mb, livre_mb, passada=5)
    monkeypatch.setattr(app.medida_memoria, "paginas_presas", lambda *a, **k: pytest.fail("não era para medir"))
    assert app._presas_passada() is None


def test_o_relatorio_leva_a_ultima_medida(tmp_path, monkeypatch):
    import json
    monkeypatch.setattr(app, "_PRESAS", {"passada": 6, "ultima": {"quando": "2026-12-27T02:00:00"}})
    app._relatorio_memoria_worker(pasta=str(tmp_path))
    rel = json.loads((tmp_path / app.RELATORIO_MEMORIA_ARQ).read_text(encoding="utf-8"))
    assert rel["presas"] == {"quando": "2026-12-27T02:00:00"}
