# -*- coding: utf-8 -*-
"""A medida de memória do Raio-X conta certo e vai até o fim (levantamento de desempenho, 25/12/2026).

O caso: 5 a 7 GB do servidor sem explicação. A conta media só os 10 primeiros itens de um dicionário grande (uma variável
de 338 MB saía com 1,7 MB), o teto de relógio contava a espera pelas outras threads, e o que não coube numa passada não
cabia em nenhuma. O `medida_memoria.py` é o mesmo arquivo aqui e no Nexus (`nexus/casca/medida_memoria.py`)."""
import sys
import threading
import types

import medida_memoria as M


def _real(raiz):
    vistos, total, pilha = set(), 0, [raiz]
    while pilha:
        o = pilha.pop()
        if id(o) in vistos:
            continue
        vistos.add(id(o))
        total += sys.getsizeof(o)
        if isinstance(o, dict):
            pilha += [*o.keys(), *o.values()]
        elif isinstance(o, (list, tuple, set)):
            pilha += o
        elif hasattr(o, "__dict__"):
            pilha.append(vars(o))
    return total


def _linhas(n):
    return [{f"col{j}": f"{i}-{j}-valor" for j in range(8)} for i in range(n)]


def _perto(obj):
    return 0.85 < M.tamanho_estimado(obj, set()) / _real(obj) < 1.15


def test_os_itens_grandes_no_meio_do_dicionario_contam():
    """Os 3 livros grandes não estão entre os 10 primeiros: a conta antiga dava menos de 1% do tamanho."""
    livros = {f"l{i}": {"linhas": _linhas(5000 if i in (120, 200, 240) else 2), "em": i} for i in range(242)}
    assert _perto(livros)
    assert _perto({"por_app": livros})                              # um nível abaixo também
    assert _perto(types.SimpleNamespace(livros=livros))             # e dentro de um objeto


def test_o_que_todos_os_itens_apontam_conta_uma_vez():
    cadastro = _linhas(1500)
    assert _perto([{"i": i + 10**6, "cadastro": cadastro} for i in range(20_000)])


def test_itens_parecidos_continuam_por_amostra():
    olhados = {"n": 0}

    class Ponto:
        __slots__ = ()

        def __sizeof__(self):
            olhados["n"] += 1
            return 1000
    total = M.tamanho_estimado([Ponto() for _ in range(200_000)], set())
    assert olhados["n"] < 100 and 180 < total / 2**20 < 210


def _estado_com_relogio(monkeypatch, custo):
    relogio = {"t": 0.0}

    def tamanho(valor, vistos, prazo=None):
        relogio["t"] += custo.get(valor[0], 1.0)
        return 2 * 2**20
    monkeypatch.setattr(M.time, "thread_time", lambda: relogio["t"])
    return tamanho


def test_a_passada_seguinte_comeca_pelo_que_faltou(monkeypatch):
    tamanho = _estado_com_relogio(monkeypatch, {})
    variaveis, estado = [(f"v{i}", [i], (i,)) for i in range(5)], {}
    r1 = M.medir_variaveis(variaveis, estado, tamanho=tamanho, cpu_s=2.5)
    assert ([c["nome"] for c in r1["caches"]], r1["faltam"], r1["parcial"]) == (["v0", "v1"], 3, True)
    r2 = M.medir_variaveis(variaveis, estado, tamanho=tamanho, cpu_s=2.5)
    assert (r2["variaveis"], r2["faltam"], r2["soma_mb"]) == (4, 1, 8)
    assert {c["nome"] for c in r2["caches"] if "medida_em" in c} == {"v0", "v1"}     # a de antes diz a hora dela
    r3 = M.medir_variaveis(variaveis, estado, tamanho=tamanho, cpu_s=2.5)
    assert (r3["faltam"], r3["parcial"], r3["soma_mb"]) == (0, False, 10)


def test_variavel_que_sozinha_passa_do_teto_nao_trava_o_rodizio(monkeypatch):
    tamanho = _estado_com_relogio(monkeypatch, {0: 99.0})
    variaveis, estado = [(f"v{i}", [i], (i,)) for i in range(3)], {}
    r = M.medir_variaveis(variaveis, estado, tamanho=tamanho, cpu_s=5)
    assert r["caches"][0] == {"nome": "v0", "mb": 2.0, "itens": 1, "ao_menos": True}
    r = M.medir_variaveis(variaveis, estado, tamanho=tamanho, cpu_s=5)
    assert r["faltam"] == 0 and r["parcial"]                        # as outras foram medidas, e a cortada continua dita


def test_variavel_que_saiu_do_processo_sai_da_soma():
    estado = {}
    M.medir_variaveis([("a", ["x" * 3 * 2**20], (0,)), ("b", [1], (1,))], estado)
    assert M.medir_variaveis([("b", [1], (1,))], estado)["soma_mb"] == 0


def test_com_as_outras_threads_ocupadas_mede_tudo():
    """O teto é de processador: a espera pelas outras threads não come a medida."""
    para = threading.Event()

    def ocupa():
        while not para.is_set():
            sum(range(500))
    for _ in range(4):
        threading.Thread(target=ocupa, daemon=True).start()
    try:
        r = M.medir_variaveis([(f"v{i}", _linhas(400), (i,)) for i in range(30)], {}, cpu_s=5)
    finally:
        para.set()
    assert r["faltam"] == 0 and not r["parcial"] and r["variaveis"] == 30


def test_o_alocador_diz_o_que_esta_em_uso_e_sem_ele_nada():
    class _Func:
        def __call__(self):
            return M._Mallinfo2(uordblks=300 * 2**20, hblkhd=200 * 2**20, fordblks=50 * 2**20, ordblks=9, smblks=1)
    assert M.do_alocador(types.SimpleNamespace(mallinfo2=_Func())) == {"em_uso_mb": 500, "livre_mb": 50,
                                                                               "livre_pedacos": 10}
    assert M.do_alocador(None) == {} and M.do_alocador(types.SimpleNamespace()) == {}


def test_o_mesmo_modulo_registrado_duas_vezes_nao_zera_a_medida():
    grande, outra = _linhas(3000), _linhas(3000)
    r = M.medir_variaveis([("m.x", grande, (0,)), ("m.x", grande, (0,)), ("m.x", outra, (0,))], {})
    assert [c["nome"] for c in r["caches"]] in (["m.x", "m.x (2)"], ["m.x (2)", "m.x"]) and r["variaveis"] == 2


def test_o_que_o_sistema_diz_separa_biblioteca_de_pagina_grande():
    kb = {"Rss": 3000 * 1024, "Anonymous": 2800 * 1024, "AnonHugePages": 900 * 1024}
    assert M.do_sistema(lambda _c: kb) == {"biblioteca_mb": 200, "paginas_grandes_mb": 900}
    assert M.do_sistema(lambda _c: {}) == {}                        # fora do Linux a tela não mostra a linha


def test_os_campos_do_proc(tmp_path):
    (tmp_path / "s").write_text("55d0-7ffe ---p 0 00:00 0   [rollup]\nRss:   1200 kB\nThreads:\t30\n", encoding="ascii")
    assert M._campos_kb(str(tmp_path / "s")) == {"Rss": 1200} and M._campos_kb(str(tmp_path / "nao")) == {}


def test_a_devolucao_diz_quanto_tirou_e_sempre_acontece():
    rss, vezes = [3500 * 1024, 3000 * 1024], []
    assert M.devolver(lambda: vezes.append(1), lambda _c: {"VmRSS": rss[len(vezes)]}) == {"devolveu_mb": 500,
                                                                                       "apos_devolver_mb": 3000}
    assert M.devolver(lambda: vezes.append(1), lambda _c: {}) == {} and len(vezes) == 2
