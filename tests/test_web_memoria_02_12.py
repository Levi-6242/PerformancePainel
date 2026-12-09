# -*- coding: utf-8 -*-
"""O web da plataforma sem inchar (Desempenho, 02/12/2026).

O caso: o Raio-X do Nexus em 02/12/2026, ~21 h depois do último reinício, mostrou o web com 4,3 GB e 1,0 GB no swap, e o
worker com 5,0 GB e 0,4 GB; a máquina de 14,9 GB trocava com o disco (30% do tempo esperando), o banco, na mesma
máquina, ficava lento e o Nexus inteiro esperava por ele (30 pedidos presos em 24 h). Por dentro, o relatório do web só
explicava ~550 MB (os eventos dos trackers 243 MB, a curva da SunOp 208 MB com 1.767 entradas). Duas coisas o worker já
tinha e o web não:
- o alocador da glibc no lugar do pymalloc (`PYTHONMALLOC=malloc`, auditoria do worker de 02/11/2026, achado 8): o
  pymalloc guarda os objetos pequenos em blocos de 1 MiB que só voltam ao sistema 100% vazios, e nem o limite de arenas
  nem o `malloc_trim` os alcançam;
- o faxineiro (prazo e teto por cache): no web só eram podados dois caches da API PV. A curva da SunOp tinha 1.767
  entradas no web contra o teto de 300 no worker.
Os caches de TRACKERS seguem fora da poda no web (Levi, 20/10/2026: "não mexa nos trackers agora"). A libc e os caches
aqui são de mentira."""
import pathlib
import sys
import time

import app


# ── o alocador ───────────────────────────────────────────────────────────────────
def _chamadas():
    feitas = []
    return feitas, lambda exe, argv: feitas.append((exe, list(argv)))


def test_no_linux_o_web_se_reinicia_com_o_malloc_da_glibc():
    env, (feitas, executar) = {}, _chamadas()
    assert app._alocador_do_sistema_web(environ=env, plataforma="linux", executar=executar) is True
    assert env["PYTHONMALLOC"] == "malloc"
    assert len(feitas) == 1 and feitas[0][0] == sys.executable


def test_ja_reiniciado_fora_do_linux_e_com_a_volta_nada_muda():
    for env, plataforma in (({"PYTHONMALLOC": "malloc"}, "linux"), ({}, "win32"), ({"GRIDCO_PYMALLOC": "1"}, "linux")):
        feitas, executar = _chamadas()
        assert app._alocador_do_sistema_web(environ=env, plataforma=plataforma, executar=executar) is False
        assert feitas == [] and env.get("PYTHONMALLOC") in (None, "malloc"), plataforma
    env = {"GRIDCO_PYMALLOC": "1"}
    app._alocador_do_sistema_web(environ=env, plataforma="linux", executar=_chamadas()[1])
    assert "PYTHONMALLOC" not in env


def test_o_alocador_vem_antes_do_import_pesado_e_so_quando_o_app_e_o_programa():
    """O exec no meio do arquivo carregaria o app.py inteiro duas vezes (segundos no boot): ele vem logo no começo, e só
    quando o app.py é o programa (num import, como o do worker e o dos testes, nada acontece)."""
    src = pathlib.Path(app.__file__).read_text(encoding="utf-8-sig")
    chamada = src.index("    _alocador_do_sistema_web()")
    assert chamada < src.index("import pandas as pd") and chamada < src.index("import requests")
    assert "__main__" in src[chamada - 80:chamada]


# ── o faxineiro do web ──────────────────────────────────────────────────────────
def test_o_web_poda_os_caches_por_prazo_e_teto_inclusive_os_de_trackers(monkeypatch):
    agora = time.time()
    curva = {("usina", "2026-12-%02d" % (i % 28 + 1), i): {"ts": agora - i, "payload": i} for i in range(400)}
    curva[("velha", "2026-11-01", 0)] = {"ts": agora - 13 * 3600, "payload": 0}           # passou das 12 h
    trackers = {("usina", "2026-12-%02d" % (i % 28 + 1), i): {"ts": agora - 30 * 3600} for i in range(500)}
    monkeypatch.setattr(app, "_sunop_curva_cache", curva)
    monkeypatch.setattr(app, "_pv_trk_graf_cache", trackers)
    nota = app._poda_por_prazo_e_teto(app._JANITOR_REG_WEB)
    assert ("velha", "2026-11-01", 0) not in curva
    assert len(curva) == 300                                     # o teto do worker: sai o mais velho primeiro
    assert all(curva[(("usina", "2026-12-%02d" % (i % 28 + 1), i))] for i in range(300))
    assert trackers == {}                                        # trackers: desde 09/12, o prazo de 12 h também no web
    assert "SunOp curva string:101" in nota


def test_a_lista_do_web_e_a_do_worker():
    """09/12/2026: os de trackers entram (cada usina e dia aberto na Sala ficava no web até o reinício)."""
    web = {r[1] for r in app._JANITOR_REG_WEB}
    assert web == {r[1] for r in app._JANITOR_REG}
    assert {"_pv_trk_graf_cache", "_pv_trk_plant_det", "_pv_trk_chart_cache", "_pg_trk_curva_cache",
            "_sunop_trk_hist"} <= web


def test_o_worker_segue_podando_tudo(monkeypatch):
    agora = time.time()
    trackers = {("u", "d%d" % i): {"ts": agora - 13 * 3600} for i in range(5)}
    monkeypatch.setattr(app, "_pv_trk_graf_cache", trackers)
    monkeypatch.setattr(app, "_pv_trk_dia_poda", lambda: 0)
    monkeypatch.setattr(app, "_2c_trk_memo_poda", lambda: 0)
    monkeypatch.setattr(app, "_spv_hist_poda", lambda: 0)
    app._janitor_passada()
    assert trackers == {}


class _Para(BaseException):
    pass


def _relogio(voltas):
    conta = {"n": 0}

    class _Tempo:
        def __getattr__(self, nome):
            return getattr(time, nome)

        @staticmethod
        def sleep(_s):
            conta["n"] += 1
            if conta["n"] > voltas:
                raise _Para()
    return _Tempo()


def test_o_laco_do_web_poda_antes_de_devolver_a_memoria(monkeypatch):
    ordem = []
    monkeypatch.setattr(app, "_poda_por_prazo_e_teto", lambda regras: ordem.append(("poda", regras)) or "")
    monkeypatch.setattr(app, "_pv_trk_dia_poda", lambda: 0)
    monkeypatch.setattr(app, "_spv_hist_poda", lambda: 0)
    monkeypatch.setattr(app, "_devolve_memoria", lambda: ordem.append("devolve"))
    monkeypatch.setattr(app, "_relatorio_memoria_worker", lambda **k: ordem.append("relatorio"))
    monkeypatch.setattr(app, "time", _relogio(1))
    try:
        app._memoria_web_loop(intervalo=0)
    except _Para:
        pass
    assert ordem == [("poda", app._JANITOR_REG_WEB), "devolve", "relatorio"]


def test_a_poda_que_quebra_nao_derruba_o_laco(monkeypatch):
    ordem = []

    def quebra(regras):
        raise RuntimeError("cache estranho")
    monkeypatch.setattr(app, "_poda_por_prazo_e_teto", quebra)
    monkeypatch.setattr(app, "_pv_trk_dia_poda", lambda: 0)
    monkeypatch.setattr(app, "_spv_hist_poda", lambda: 0)
    monkeypatch.setattr(app, "_devolve_memoria", lambda: ordem.append("devolve"))
    monkeypatch.setattr(app, "_relatorio_memoria_worker", lambda **k: None)
    monkeypatch.setattr(app, "time", _relogio(2))
    try:
        app._memoria_web_loop(intervalo=0)
    except _Para:
        pass
    assert ordem == ["devolve", "devolve"]
