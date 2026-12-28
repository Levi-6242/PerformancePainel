# -*- coding: utf-8 -*-
"""A medida ampliada (27/12/2026): todas as variáveis, bibliotecas, funções e o que o alocador do Linux tem vivo sem dono."""
import io
import os
import struct
import sys
import types

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plataforma"))
import medida_heap as mh  # noqa: E402
import medida_memoria as mm  # noqa: E402

LINUX_MALLOC = sys.platform.startswith("linux") and os.environ.get("PYTHONMALLOC") == "malloc"


# ── as variáveis ──
def test_passando_do_teto_as_pequenas_viram_uma_linha_sem_perder_nada():
    muitas = [("g", ["%06d" % i * 50 for i in range(4000)])] + [(f"v{i}", ["%d-%d" % (i, k) * 9 for k in range(6)]) for i in range(300)]
    inteira = mm.paginas_presas(muitas, fora=False, teto=1000)
    curta = mm.paginas_presas(muitas, fora=False, teto=5)
    assert len(inteira["variaveis"]) == 301 and len(curta["variaveis"]) == 6
    juntas = curta["variaveis"][-1]
    assert juntas["nome"] == "Outras 296 variáveis, juntas"
    assert sum(v["objetos"] for v in curta["variaveis"]) == sum(v["objetos"] for v in inteira["variaveis"])
    # somando as arredondadas, 296 variáveis de menos de 0,05 MB dariam zero
    assert juntas["dado_mb"] >= 0.1 and curta["tocadas_mb"] == inteira["tocadas_mb"]


def test_a_grande_e_compacta_nao_some_entre_as_outras():
    todos = ["%05d" % i * 10 for i in range(64000)]
    soltas = [(f"solta{i}", [todos[k] for k in range(i * 4096, (i + 1) * 4096, 64)]) for i in range(15)]
    r = mm.paginas_presas([("compacta", ["%06d" % i * 60 for i in range(9000)])] + soltas, fora=False, teto=4)["variaveis"]
    assert len(r) == 5 and "compacta" in [v["nome"] for v in r]
    assert r[-1]["so_dela_mb"] > r[-1]["dado_mb"]               # o que as pequenas prendem continua à vista


def test_o_cache_escondido_em_funcao_aparece_no_resto():
    def cria():
        guardado = ["%06d" % i * 60 for i in range(5000)]

        def responde():
            return guardado
        return responde
    r = mm.paginas_presas([("f", [cria()])], fora=False)
    assert r["variaveis"][0]["objetos"] == 1                    # a medida das variáveis não entra em função
    r = mm.paginas_presas([], fora=False, resto=[("casa", [cria()])])
    assert r["variaveis"][0]["nome"] == "casa" and r["variaveis"][0]["dado_mb"] > 1.5


def test_a_funcao_nao_leva_as_variaveis_do_modulo_dela():
    global _GRANDE
    _GRANDE = ["%06d" % i * 60 for i in range(5000)]
    try:
        r = mm.paginas_presas([], fora=False, resto=[("casa", [test_a_funcao_nao_leva_as_variaveis_do_modulo_dela])])
        assert r["variaveis"][0]["dado_mb"] < 1
    finally:
        del _GRANDE


def test_o_objeto_comum_e_o_de_slots_sem_criar_dicionario():
    class Comum:
        def __init__(self):
            self.a = "x" * 5000

    class Curto:
        __slots__ = ("b",)

        def __init__(self):
            self.b = "y" * 7000
    r = mm.paginas_presas([("c", [Comum()]), ("s", [Curto()])], fora=False, teto=9)["variaveis"]
    assert [v["objetos"] >= 3 for v in r] == [True, True]
    assert Curto().b[0] == "y" and mm._filhos_de(Curto())[0].startswith("y")


def test_o_resto_separa_a_casa_das_bibliotecas():
    nomes = dict(mm.resto_do_processo(os.path.dirname(os.path.abspath(mm.__file__))))
    assert mm.paginas_presas in nomes["Funções e classes da plataforma"]
    assert "Biblioteca json" in nomes or "Biblioteca os" in nomes
    r = mm.paginas_presas([], fora=False, resto=list(nomes.items()), cpu_s=30.0)
    assert not r["parcial"] and r["tocadas_mb"] > 0


def test_as_marcas_trazem_o_objeto_e_a_area_a_parte():
    lista, marcas = [1.5, 2.5], {}
    mm.paginas_presas([("l", lista)], fora=False, marcas=marcas)

    def marcado(e):
        c = marcas["visto"].get(e >> 20)
        return bool(c and c[(e >> 7) & 8191] & (1 << ((e >> 4) & 7)))
    assert marcado(id(lista)) and marcado(id(lista[0])) and marcado(mm._blocos_de(lista)[1][0]) and marcas["paginas"]


# ── o alocador, numa memória de mentira ──
BASE = 0x7F0000000000                       # múltiplo de 64 MB
TIPO_A, TIPO_B = 0x55550000AA00, 0x55550000BB00
TIPOS = {TIPO_A: "str", TIPO_B: "dict"}


class Memoria:
    """Monta os pedaços da glibc como ela escreve: o tamanho no cabeçalho e, no seguinte, se este está em uso."""
    def __init__(self, base=BASE):
        self.base, self.b, self.antes_usado = base, bytearray(), 1

    def solto(self, bruto):
        self.b += bruto
        return self

    def pedaco(self, s, usado=True, dado=b""):
        p = self.base + len(self.b)
        corpo = struct.pack("<QQ", 0, s | self.antes_usado) + dado
        self.b += corpo + b"\0" * (s - len(corpo))
        self.antes_usado = int(usado)
        return p

    def ler(self, e, n):
        i = e - self.base
        return bytes(self.b[i:i + n]) if 0 <= i and i + n <= len(self.b) else None

    @property
    def fim(self):
        return self.base + len(self.b)


def _obj(tipo, gc=False, fora=False):
    return b"\0" * (16 if fora else 0) + b"\0" * (16 if gc else 0) + struct.pack("<QQ", 1, tipo)


def _marca_visto(e, visto):
    visto.setdefault(e >> 20, bytearray(8192))[(e >> 7) & 8191] |= 1 << ((e >> 4) & 7)


def _mede(m, visto=None, **k):
    return mh.percorre(m.ler, [(m.base, m.fim)], visto or {}, TIPOS, **k)


def test_separa_livre_com_dono_e_sem_dono_pelo_tipo():
    m, visto = Memoria(), {}
    m.solto(b"\xff" * 48)                                     # o cabeçalho da arena não é pedaço
    for _ in range(50):
        m.pedaco(64, dado=_obj(TIPO_A))
    com = m.pedaco(96, dado=_obj(TIPO_B, gc=True))
    _marca_visto(com + 32, visto)                               # o objeto com coletor começa 32 bytes depois do pedaço
    m.pedaco(96, dado=_obj(TIPO_B, gc=True))
    m.pedaco(112, dado=_obj(TIPO_B, gc=True, fora=True))
    m.pedaco(4096, usado=False)
    m.pedaco(48, dado=b"\x07" * 24)
    m.pedaco(80, dado=struct.pack("<QQ", 1, 5 | 5 << 8 | 1 << 16))
    m.pedaco(8192, usado=False)                                 # o topo
    r = _mede(m, visto)
    grupos = {n: (g[0], g[1]) for n, g in r["grupos"].items()}
    assert grupos == {"str": (50, 3200), "dict": (2, 208), "sem tipo, até 128 B": (1, 48), "tabela de dicionário": (1, 80)}
    assert (r["n_dono"], r["b_dono"], r["n_livre"], r["b_livre"]) == (1, 96, 2, 12288)
    assert r["perdidos"] == 0 and not r["parcial"] and r["andou"] == m.fim - m.base - 48


def test_a_janela_nao_muda_a_conta(monkeypatch):
    m = Memoria()
    for i in range(3000):
        m.pedaco(32 + 16 * (i % 40), usado=i % 3 != 0, dado=_obj(TIPO_A) if i % 40 > 1 else b"")
    m.pedaco(300000, dado=_obj(TIPO_A))                         # maior que a janela pequena
    m.pedaco(48)
    m.pedaco(4096, usado=False)
    grande = _mede(m)
    for janela in (4096, 8208, 65536):
        monkeypatch.setattr(mh, "JANELA", janela)
        r = _mede(m)
        assert {n: g[:2] for n, g in r["grupos"].items()} == {n: g[:2] for n, g in grande["grupos"].items()}
        assert (r["b_livre"], r["andou"], r["perdidos"]) == (grande["b_livre"], grande["andou"], 0)


def test_o_pedaco_que_mudou_no_meio_e_pulado_e_a_leitura_segue():
    m = Memoria()
    for _ in range(100):
        m.pedaco(64, dado=_obj(TIPO_A))
    estragado = len(m.b)
    m.pedaco(256, dado=b"\xff" * 200)
    for _ in range(100):
        m.pedaco(64, dado=_obj(TIPO_A))
    m.pedaco(4096, usado=False)
    m.b[estragado + 8:estragado + 16] = b"\xff" * 8
    r = _mede(m)
    assert r["grupos"]["str"][0] >= 199                         # perde no máximo o que vem colado no estragado
    assert 0 < r["perdidos"] <= 320


def test_a_arena_cheia_termina_nos_pedacos_de_guarda_sem_contar_perda():
    m = Memoria()
    for _ in range(60):
        m.pedaco(64, dado=_obj(TIPO_A))
    m.solto(struct.pack("<QQQQ", 0, 17, 0, 1))
    r = _mede(m)
    assert r["grupos"]["str"][0] == 60 and r["perdidos"] == 0


def test_lixo_nao_vira_pedaco():
    m = Memoria().solto(os.urandom(65536))
    r = _mede(m)
    assert not r["grupos"] and r["perdidos"] == 65536


def test_para_no_teto_de_processador():
    m = Memoria()
    for _ in range(100):
        m.pedaco(64)
    assert _mede(m, cpu_s=-1.0)["parcial"]


def test_as_paginas_se_dividem_em_tres_e_somam_o_que_ocupa():
    m, visto = Memoria(), {}
    a = m.pedaco(4096, dado=_obj(TIPO_A))                       # página 0: com dono
    _marca_visto(a + 16, visto)
    m.pedaco(4096, dado=_obj(TIPO_B, gc=True))                  # página 1: sem dono, só dict
    m.pedaco(8192, usado=False)                                 # 2 e 3: vazias; a 3 já voltou ao Linux
    m.pedaco(2048, dado=_obj(TIPO_A))                           # 4: sem dono, de dois tipos
    m.pedaco(2048, dado=_obj(TIPO_B, gc=True))
    for _ in range(40):
        m.pedaco(4096, dado=_obj(TIPO_A))
    m.pedaco(4096, usado=False)
    pag = {BASE >> 20: sum(1 << i for i in range(45)) & ~(1 << 3)}
    r = mh.resumo(_mede(m, visto), pag)
    mb = lambda n: round(n * 4096 / 2**20, 1)                   # noqa: E731
    assert (r["residente_mb"], r["com_dono_mb"], r["sem_dono_mb"], r["vazias_mb"]) == (mb(44), mb(1), mb(42), mb(1))
    prende = {g["nome"]: g["prende_mb"] for g in r["grupos"]}
    assert prende == {"str": mb(40), "dict": mb(1)}             # a página dos dois não é de nenhum
    r = mh.resumo(_mede(m, visto), pag, {BASE >> 20: 0b11, 5: 1})
    assert r["com_dono_mb"] == mb(2) and r["residente_mb"] == mb(44)


def test_as_arenas_do_maps():
    a1, a2 = BASE, BASE + mh.ARENA
    cab = {a1: struct.pack("<QQQQ", a1 + 0x30, 0, 0x200000, 0x300000), a2: struct.pack("<QQQQ", a1 + 0x30, a1, 0x100000, 0x100000),
           BASE + 4 * mh.ARENA: b"\x01" * 32}
    ini = a1 - 0x1000                                           # o Linux juntou a arena com o que vinha antes dela
    linhas = ["5555-6666 r-xp 0 08:01 99 /usr/bin/python3", "555500000000-555500200000 rw-p 00000000 00:00 0   [heap]",
              f"{ini:x}-{a2 + 0x100000:x} rw-p 00000000 00:00 0", f"{a2 + 0x100000:x}-{a2 + 0x4000000:x} ---p 00000000 00:00 0",
              f"{BASE + 4 * mh.ARENA:x}-{BASE + 5 * mh.ARENA:x} rw-p 00000000 00:00 0",
              f"{BASE + 6 * mh.ARENA:x}-{BASE + 7 * mh.ARENA:x} rw-p 00000000 08:01 77 /tmp/x"]
    assert mh.regioes_do_maps(linhas, lambda e, n: cab.get(e)) == [
        (0x555500000000, 0x555500200000), (a1, a1 + 0x200000), (a2, a2 + 0x100000)]


def test_os_tipos_e_fora_do_linux_nao_mede():
    t = mh.tipos_do_python()
    assert t[id(dict)] == "dict" and t[id(str)] == "str" and any(n.endswith("OrderedDict") for n in t.values())
    if not LINUX_MALLOC:
        assert mh.medir({}, {}) is None


def test_o_que_ocupa_memoria_se_le_antes_de_percorrer(monkeypatch):
    # 27/12, 22:59, no servidor: 4.808 MB "vazios" num processo de 2.960
    ordem = []
    # os dublês entram no módulo, nunca no `os` do Python inteiro: o pytest também abre arquivo
    monkeypatch.setattr(mh, "sys", types.SimpleNamespace(platform="linux", maxsize=sys.maxsize))
    monkeypatch.setattr(mh, "os", types.SimpleNamespace(environ={"PYTHONMALLOC": "malloc"}, O_RDONLY=0, open=lambda *a: 99,
                                                        close=lambda fd: None))
    monkeypatch.setattr(mh, "tipos_do_python", dict)
    monkeypatch.setattr(mh, "open", lambda *a, **k: io.StringIO(""), raising=False)
    monkeypatch.setattr(mh, "_leitor", lambda fd: None)
    monkeypatch.setattr(mh, "regioes_do_maps", lambda *a: [])
    monkeypatch.setattr(mh, "_residentes", lambda r: ordem.append("ocupa") or {})
    percorre = mh.percorre
    monkeypatch.setattr(mh, "percorre", lambda *a, **k: ordem.append("percorre") or percorre(*a, **k))
    assert mh.medir({}, {})["residente_mb"] == 0
    assert ordem == ["ocupa", "percorre"]


# ── o alocador de verdade ──
@pytest.mark.skipif(not LINUX_MALLOC, reason="só no Linux, com PYTHONMALLOC=malloc")
def test_no_linux_acha_o_que_ninguem_segura_por_variavel():
    import ctypes
    libc = ctypes.CDLL(None)
    libc.malloc.restype, libc.malloc.argtypes, libc.free.argtypes = ctypes.c_void_p, [ctypes.c_size_t], [ctypes.c_void_p]
    perdidos = [libc.malloc(700) for _ in range(40000)]         # memória de biblioteca: nenhum objeto do Python nela
    textos = tuple("%06d" % i * 40 for i in range(50000))       # vivos, e fora da medida das variáveis
    sabidos = tuple("%06d" % i * 40 for i in range(50000, 90000))
    marcas = {}
    mm.paginas_presas([("sabidos", sabidos)], fora=False, marcas=marcas)
    antes = mm.do_alocador(libc)
    r = mh.medir(marcas["visto"], marcas["paginas"])
    print(r, antes)
    grupos = {g["nome"]: g for g in r["grupos"]}
    assert not r["parcial"] and r["perdidos_mb"] < 1
    assert grupos["sem tipo, até 1 KB"]["pedacos"] >= 40000 and grupos["sem tipo, até 1 KB"]["dado_mb"] >= 27
    assert grupos["str"]["pedacos"] >= 50000
    assert r["dado_com_dono_mb"] >= 11
    # a soma dos pedaços em uso tem de bater com a conta do próprio alocador
    assert abs(r["dado_com_dono_mb"] + r["dado_sem_dono_mb"] - antes["em_uso_mb"]) <= 0.1 * antes["em_uso_mb"] + 5
    assert abs(r["com_dono_mb"] + r["sem_dono_mb"] + r["vazias_mb"] - r["residente_mb"]) < 0.5
    for e in perdidos:
        libc.free(e)
    assert len(textos) == 50000


@pytest.mark.skipif(not LINUX_MALLOC, reason="só no Linux, com PYTHONMALLOC=malloc")
def test_no_linux_a_pagina_que_ja_voltou_nao_conta_como_ocupada():
    import ctypes
    libc = ctypes.CDLL(None)
    libc.malloc.restype, libc.malloc.argtypes, libc.free.argtypes = ctypes.c_void_p, [ctypes.c_size_t], [ctypes.c_void_p]
    grandes, pinos = [], []
    for _ in range(12000):                                      # 1,1 GB em pedaços de 96 KB, cada um seguido de um que fica
        e = libc.malloc(96 * 1024)
        ctypes.memset(e, 1, 96 * 1024)
        grandes.append(e)
        pinos.append(libc.malloc(64))
    for e in grandes:
        libc.free(e)
    try:
        for _volta in range(2):                                 # a 2ª não pode herdar o que a 1ª leu
            libc.malloc_trim(0)
            marcas = {}
            mm.paginas_presas([("pinos", pinos)], fora=False, marcas=marcas)
            ocupa = mm._campos_kb("/proc/self/status")["VmRSS"] / 1024
            r = mh.medir(marcas["visto"], marcas["paginas"])
            depois = mm._campos_kb("/proc/self/status")["VmRSS"] / 1024
            print(ocupa, depois, r)
            assert r["regioes_mb"] > 1000 and r["residente_mb"] <= ocupa * 1.02
            assert depois <= ocupa + 40                         # a leitura não faz o processo crescer
    finally:
        for e in pinos:
            libc.free(e)
