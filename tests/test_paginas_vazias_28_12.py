# -*- coding: utf-8 -*-
"""As páginas vazias "que não voltaram" ao Linux, e a memória que o worker juntava entre duas devoluções (28/12/2026).

O caso: a medida deu 498 MB de páginas vazias "que não voltaram" às 07:36 de 28/12 e 1.866 às 12:59. A devolução (`malloc_trim`)
tinha sido minutos antes, e no meio vinham o relatório e a conta de todas as variáveis, com os outros laços soltando memória o
tempo todo: tudo isso saía como preso. Agora a medida devolve logo antes de ler as páginas e de novo no fim, e o que foi solto
sai à parte. E o worker devolve a cada 2 min, não de 10 em 10 (eram 1,5 a 2,2 GB já soltos de uma vez à outra), anotando quanto
tirou e quanto demorou. O processo aqui é de mentira: uma arena da glibc numa memória de teste, com o malloc_trim como ele é."""
import array
import inspect
import io
import json
import os
import pathlib
import struct
import sys
import threading
import time
import types

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plataforma"))
import app  # noqa: E402
import medida_heap as mh  # noqa: E402
import medida_memoria as mm  # noqa: E402

PG, MB = 4096, 2**20
BASE = 0x7F0000000000                                   # múltiplo de 64 MB: o começo de uma arena de thread
BLOCO = 128 * 1024                                      # uma resposta guardada, e 64 bytes vivos antes dela
TIPO = 0x55550000AA00                                   # o endereço de um tipo do Python
FORA_MB = 40                                            # bibliotecas e pilhas, que não passam pelo alocador


class Linux:
    """160 respostas de 128 KB (20 MB) e um topo de 3 MB com 2 ocupados, escritos como a glibc escreve. `ficam`: as páginas que
    ocupam memória. Ler uma que já voltou faz o Linux mostrá-la como presente sem ocupar nada (`zeros`), como no servidor."""
    RESPOSTAS, TOPO = 160, 3 * MB

    def __init__(self):
        topo = PG + self.RESPOSTAS * BLOCO
        self.mem = bytearray(topo + self.TOPO)
        self.mem[:32] = struct.pack("<QQQQ", BASE + 0x30, 0, len(self.mem), len(self.mem))
        for i in range(self.RESPOSTAS):
            for p, s in ((self._em(i), 64), (self._em(i) + 64, BLOCO - 64)):
                self.mem[p:p + 32] = struct.pack("<QQQQ", 0, s | 5, 1, TIPO)       # 5: o de antes em uso, arena de thread
        self.mem[topo:topo + 16] = struct.pack("<QQ", 0, self.TOPO | 5)
        self.ficam, self.zeros, self.livres = set(range((topo + 2 * MB) // PG)), set(), set()
        self.devolucoes, self.ao_ler = 0, None

    @staticmethod
    def _em(i):
        return PG + i * BLOCO

    def solta(self, quais):
        """O free: a página continua ocupando memória até a próxima devolução."""
        for i in quais:
            self.livres.add(i)
            self.mem[self._em(i + 1) + 8] &= 0xFE       # quem diz que o pedaço está livre é o cabeçalho do seguinte

    def pega(self, quais):
        """O malloc que aproveita o pedaço livre: as páginas voltam a ocupar memória."""
        for i in quais:
            self.livres.discard(i)
            self.mem[self._em(i + 1) + 8] |= 1
            self.ficam |= set(range(self._em(i) // PG, self._em(i + 1) // PG))

    def malloc_trim(self, _folga):
        """`mtrim` (malloc.c da glibc): de cada pedaço livre, as páginas inteiras depois do cabeçalho de 48 bytes. O topo da
        arena de thread não está em lista nenhuma, e ela não o devolve."""
        self.devolucoes += 1
        for i in self.livres:
            p = self._em(i) + 64
            a = (p + 48 + PG - 1) // PG
            leva = set(range(a, a + (p + BLOCO - 64 - a * PG) // PG))
            self.ficam -= leva
            self.zeros -= leva
        return 1

    def dono(self, quais):
        """O que a medida das variáveis entrega: um bit a cada 16 bytes do que ela viu, e as páginas tocadas."""
        visto, paginas = {}, {}
        for i in quais:
            e = BASE + self._em(i) + 64 + 16
            visto.setdefault(e >> 20, bytearray(8192))[(e >> 7) & 8191] |= 1 << ((e >> 4) & 7)
            mm._marca(paginas, e, BLOCO - 96)
        return {"visto": visto, "paginas": paginas}

    # ── o /proc ──
    def campos_kb(self, caminho):
        if caminho == "/proc/meminfo":
            return {"MemAvailable": 9_000_000}
        return {"VmRSS": len(self.ficam) * 4 + FORA_MB * 1024, "VmSwap": 0} if caminho == "/proc/self/status" else {}

    def ler(self, ende, n):
        i = ende - BASE
        if i < 0 or i + n > len(self.mem):
            return None
        if self.ao_ler and n > 64:
            self.ao_ler(i)
        self.zeros |= set(range(i // PG, (i + n - 1) // PG + 1)) - self.ficam
        return bytes(self.mem[i:i + n])

    def abre(self, caminho, *_a, **_k):
        if caminho == "/proc/self/maps":
            return io.StringIO(f"{BASE:x}-{BASE + len(self.mem):x} rw-p 00000000 00:00 0 \n")
        linux = self

        class Pagemap(io.BytesIO):
            def seek(self, pos):
                self.pagina = pos // 8 - (BASE >> 12)

            def read(self, n):
                return array.array("Q", [(k in linux.ficam or k in linux.zeros) << 63
                                         for k in range(self.pagina, self.pagina + n // 8)]).tobytes()
        return Pagemap()


class _Para(BaseException):
    """Tira o laço infinito do teste (não é Exception: o laço engole Exception)."""


class _Relogio:
    """O `time` de verdade, com o sleep que só anota a espera, roda o que os outros laços fariam nela e para na hora marcada."""
    def __init__(self, voltas, enquanto_dorme=lambda: None):
        self.voltas, self.enquanto_dorme, self.esperas, self.agora = voltas, enquanto_dorme, [], 0.0

    def __getattr__(self, nome):
        return getattr(time, nome)

    def perf_counter(self):
        return self.agora

    def sleep(self, s):
        self.esperas.append(s)
        if len(self.esperas) > self.voltas:
            raise _Para()
        self.enquanto_dorme()


@pytest.fixture
def linux(monkeypatch, tmp_path):
    lx = Linux()
    # os dublês entram no módulo da medida, nunca no `os` nem no `sys` do Python inteiro: o pytest também abre arquivo
    monkeypatch.setattr(mh, "sys", types.SimpleNamespace(platform="linux", maxsize=sys.maxsize))
    monkeypatch.setattr(mh, "os", types.SimpleNamespace(environ={"PYTHONMALLOC": "malloc"}, O_RDONLY=0, open=lambda *a: 99,
                                                        close=lambda fd: None))
    monkeypatch.setattr(mh, "open", lx.abre, raising=False)
    monkeypatch.setattr(mh, "_leitor", lambda fd: lx.ler)
    monkeypatch.setattr(mh, "tipos_do_python", lambda: {TIPO: "str"})
    monkeypatch.setattr(mm, "_campos_kb", lx.campos_kb)
    monkeypatch.setattr(mm.devolver, "__defaults__", (lx.campos_kb,))
    monkeypatch.setattr(mm, "medir_variaveis", lambda *a, **k: {"caches": [], "soma_mb": 1, "variaveis": 1, "faltam": 0,
                                                                "parcial": False, "segundos": 0.1, "cpu_s": 0.1})
    monkeypatch.setattr(app, "_libc_linux", lambda: lx)
    monkeypatch.setattr(app, "_pasta_relatorio", lambda: str(tmp_path))
    monkeypatch.setattr(app, "_janitor_passada", lambda: "")
    monkeypatch.setattr(app, "_RELATORIO_MEMORIA", [])
    monkeypatch.setattr(app, "_RELATORIO_ESTADO", {})
    monkeypatch.setattr(app, "_PRESAS", {"passada": app.PRESAS_PASSADAS[0] - 1, "ultima": None})
    if hasattr(app, "_DEVOLUCOES"):
        app._DEVOLUCOES.clear()
    return lx


def _faxineiro(monkeypatch, tmp_path, lx, soltam=(), soltam_lendo=(), pegam=()):
    """Duas passadas do faxineiro de verdade: a 1ª mede, e o relatório da 2ª leva a medida, como o Raio-X do Nexus a lê. Das
    160 respostas, 40 têm dono conhecido. O que os outros laços fazem: `soltam` e `pegam` enquanto a medida conta as
    variáveis, `soltam_lendo` enquanto ela percorre a memória."""
    def conta_das_variaveis(alvo, marcas=None, **_k):
        lx.solta(soltam)                                # minutos de relógio: os outros laços não param
        lx.pega(pegam)
        marcas.update(lx.dono(range(40)))
        return {"quando": "2026-12-28T07:36:00", "variaveis": [], "fora": None, "tocadas_mb": 5, "parcial": False, "cpu_s": 19}

    def ja_vai_no_meio(i):
        if i >= 8 * MB:
            lx.solta(soltam_lendo)
    monkeypatch.setattr(mm, "paginas_presas", conta_das_variaveis)
    lx.ao_ler = ja_vai_no_meio
    monkeypatch.setattr(app, "time", _Relogio(2))
    with pytest.raises(_Para):
        app._janitor_loop(intervalo=0)
    return json.loads((tmp_path / app.RELATORIO_MEMORIA_ARQ).read_text(encoding="utf-8"))


# ── a medida ──
def test_o_que_foi_solto_depois_da_devolucao_nao_sai_como_preso(linux, monkeypatch, tmp_path):
    linux.solta(range(144, 160))                        # solto antes de tudo: a devolução do faxineiro já leva
    rel = _faxineiro(monkeypatch, tmp_path, linux, soltam=range(80, 120))
    a = rel["presas"]["alocador"]
    assert a["vazias_mb"] == 2.0, "só o topo da arena, que o malloc_trim não leva: o resto tinha acabado de ser solto"
    assert a["vazias_topo_mb"] == 2.0
    assert (a["solto_antes_mb"], a["solto_lendo_mb"]) == (5, 0)     # 40 respostas, enquanto a medida contava as variáveis


def test_o_que_foi_solto_durante_a_leitura_tambem_nao(linux, monkeypatch, tmp_path):
    a = _faxineiro(monkeypatch, tmp_path, linux, soltam=range(80, 120), soltam_lendo=range(120, 144))["presas"]["alocador"]
    assert (a["vazias_mb"], a["solto_antes_mb"], a["solto_lendo_mb"]) == (2.0, 5, 2.9)


def test_as_partes_da_tela_continuam_somando_o_total(linux, monkeypatch, tmp_path):
    """O Raio-X do Nexus soma as três partes e tira do total o que mora fora do alocador. Às 12:59 as partes passaram do
    total em 345 MB: ele era lido no começo da medida, e elas no fim."""
    linux.solta(range(120, 160))                        # a devolução do faxineiro leva estas, e um laço as pega de novo depois
    rel = _faxineiro(monkeypatch, tmp_path, linux, soltam=range(80, 120), pegam=range(120, 160), soltam_lendo=range(120, 144))
    p, a = rel["presas"], rel["presas"]["alocador"]
    assert abs(a["com_dono_mb"] + a["sem_dono_mb"] + a["vazias_mb"] - a["residente_mb"]) <= 0.2
    assert abs(p["total_mb"] - a["residente_mb"] - FORA_MB) <= 1, "o que foi solto não pode aparecer como fora do alocador"


def test_sem_a_leitura_do_alocador_o_total_segue_o_do_comeco(linux, monkeypatch):
    monkeypatch.setattr(mm, "paginas_presas", lambda alvo, marcas=None, **k: {"variaveis": [1]})
    monkeypatch.setattr(mh, "medir", lambda *a, **k: None)
    assert app._presas_passada()["total_mb"] == round(linux.campos_kb("/proc/self/status")["VmRSS"] / 1024)


def test_o_diario_da_largada_leva_a_medida_sem_o_raio_x(monkeypatch):
    monkeypatch.setattr(app, "_largada_cache", {"ts": 0.0, "payload": None})
    monkeypatch.setattr(app, "_persist_mark", lambda: None)
    monkeypatch.setattr(app, "_RELATORIO_MEMORIA", [{"quando": "2026-12-28T08:37:00", "rss_mb": 2657}])
    monkeypatch.setattr(app, "_PRESAS", {"passada": 6, "ultima": {"alocador": {"vazias_mb": 41.0, "grupos": [1, 2]}}})
    app._largada_pulso({"ciclo": 1})
    assert app._largada_cache["payload"]["memoria"] == {"quando": "2026-12-28T08:37:00", "rss_mb": 2657,
                                                        "alocador": {"vazias_mb": 41.0}}


# ── a devolução a cada 2 min ──
def test_devolve_a_cada_2_min_e_o_relatorio_diz_quanto_tirou_e_quanto_demorou(linux, monkeypatch, tmp_path):
    vezes = iter([range(80, 120), range(120, 140), ()])
    relogio = _Relogio(3, lambda: linux.solta(next(vezes)))
    monkeypatch.setattr(app, "time", relogio)
    with pytest.raises(_Para):
        app._devolve_loop()
    assert relogio.esperas == [120] * 4 and linux.devolucoes == 3
    app._relatorio_memoria_worker()
    app._relatorio_memoria_worker()
    antes, depois = json.loads((tmp_path / app.RELATORIO_MEMORIA_ARQ).read_text(encoding="utf-8"))["historico"]
    assert [(d[1] - d[2], d[3]) for d in antes["devolucoes"]] == [(5, 0), (2, 0), (0, 0)]
    assert len(antes["devolucoes"][0][0]) == 8 and antes["devolucoes"][0][1] == 62      # a hora, e o pico antes de tirar
    assert depois["devolucoes"] == []                                                   # cada relatório leva as suas


def test_a_devolucao_demorada_espera_mais_para_a_seguinte(linux, monkeypatch):
    """O malloc_trim para quem pede memória: nunca mais de 1% do tempo."""
    relogio = _Relogio(3)
    custos = iter([0.4, 3.0, 0.4])
    monkeypatch.setattr(app, "time", relogio)
    monkeypatch.setattr(app, "_devolve_memoria", lambda: setattr(relogio, "agora", relogio.agora + next(custos)))
    with pytest.raises(_Para):
        app._devolve_loop()
    assert [round(e) for e in relogio.esperas] == [120, 120, 300, 120]


def test_a_devolucao_que_falha_nao_derruba_o_laco(linux, monkeypatch):
    relogio = _Relogio(2)
    monkeypatch.setattr(app, "time", relogio)
    monkeypatch.setattr(app, "_devolve_e_anota", lambda: 1 / 0)
    with pytest.raises(_Para):
        app._devolve_loop()
    assert relogio.esperas == [120, 120, 120]


@pytest.mark.parametrize("no_linux,intervalo", [(False, 120), (True, 0)])
def test_fora_do_linux_ou_desligada_a_thread_acaba(linux, monkeypatch, no_linux, intervalo):
    monkeypatch.setattr(app, "_libc_linux", lambda: linux if no_linux else None)
    monkeypatch.setattr(app, "DEVOLVE_S", intervalo)
    monkeypatch.setattr(app, "time", _Relogio(0))
    assert app._devolve_loop() is None and linux.devolucoes == 0


def test_uma_devolucao_por_vez(linux, monkeypatch):
    """Duas juntas contariam a mesma memória, e a segunda diria que tirou o que a primeira tirou."""
    dentro, solta, entrou = [], threading.Event(), threading.Event()

    def devolve():
        dentro.append(1)
        entrou.set()
        solta.wait(10)
    monkeypatch.setattr(app, "_devolve_memoria", devolve)
    ts = [threading.Thread(target=app._devolve_e_anota) for _ in range(2)]
    [t.start() for t in ts]
    assert entrou.wait(10)
    time.sleep(0.1)
    assert len(dentro) == 1
    solta.set()
    [t.join(10) for t in ts]
    assert len(dentro) == 2


def test_o_laco_sobe_no_worker_e_nao_no_web():
    assert "_devolve_loop" in inspect.getsource(app._iniciar_loops_de_fundo)
    web = pathlib.Path(app.__file__).read_text(encoding="utf-8")
    web = web[web.index("_MODO_WEB = True"):]
    assert "_devolve_loop" not in web[:web.index("from waitress import serve")]
