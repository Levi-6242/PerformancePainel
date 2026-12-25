# -*- coding: utf-8 -*-
"""O web não grava os registros de tracker (levantamento de desempenho, 25/12/2026).

O caso: o web carrega o `trk_eventos.json` e o `paradas_book.json` só na subida e não os relia. Uma rota de ocorrências
(ou o livro de paradas com mais de 1 h, que a cascata do Diagnóstico também pede) recalculava em cima dessa cópia velha e
regravava o arquivo INTEIRO por cima do que o worker escreveu: os dias gravados desde a subida do web sumiam até o worker
regravar. Se o worker reiniciasse nesse meio-tempo, carregava o arquivo velho, e a GreenYellow e a Apolo não têm
recoleta. Agora quem grava é só o worker (ou o processo único); o web relê o livro de paradas quando o arquivo muda."""
import json
import os
import time

import pytest

import app


@pytest.fixture
def arquivos(monkeypatch, tmp_path):
    ev, livro = tmp_path / "trk_eventos.json", tmp_path / "paradas_book.json"
    ev.write_text(json.dumps({"2026-12-24": {"1": {"eventos": ["do worker"]}}}), encoding="utf-8")
    livro.write_text(json.dumps({"pv": {"ts": time.time(), "rows": [{"usina": "A"}, {"usina": "B"}],
                                        "dias_classificados": 2}}), encoding="utf-8")
    monkeypatch.setattr(app, "_TRK_EV_PATH", str(ev))
    monkeypatch.setattr(app, "_TRK_FIM_DIA_PATH", str(tmp_path / "fim_dia.json"))
    monkeypatch.setattr(app, "_TRK_HOJE_PATH", str(tmp_path / "hoje.json"))
    monkeypatch.setattr(app, "_PARADAS_PATH", str(livro))
    monkeypatch.setattr(app, "_trk_eventos", {"2026-12-20": {"1": {"eventos": ["da subida"]}}})
    monkeypatch.setattr(app, "_trk_ev_gravacao", {"ultima": 0.0, "pendente": False})
    monkeypatch.setattr(app, "_paradas_book", {"pv": {"ts": 1.0, "rows": [{"usina": "A"}], "dias_classificados": 1}})
    monkeypatch.setattr(app, "_paradas_book_marca", None, raising=False)
    monkeypatch.setattr(app, "_MODO_WEB", True)
    return ev, livro


@pytest.mark.parametrize("forcar", [False, True])
def test_o_web_nao_regrava_os_eventos(arquivos, forcar):
    antes = arquivos[0].read_bytes()
    app._trk_ev_save(forcar=forcar)
    app._trk_ev_grava_pendente()
    assert arquivos[0].read_bytes() == antes and not app._trk_ev_gravacao["pendente"]


def test_o_worker_continua_gravando(arquivos, monkeypatch):
    monkeypatch.setattr(app, "_MODO_WEB", False)
    app._trk_ev_save(forcar=True)
    assert "2026-12-20" in json.loads(arquivos[0].read_text(encoding="utf-8"))


@pytest.mark.parametrize("force", [False, True])
def test_o_livro_de_paradas_do_web_e_o_do_worker(arquivos, monkeypatch, force):
    """A cópia do web tem mais de 1 h (ts 1.0): antes ele recalculava com os eventos da subida e gravava."""
    monkeypatch.setattr(app, "_trk_paradas_hist", lambda *a: pytest.fail("o web não recalcula o livro que existe"))
    antes = arquivos[1].read_bytes()
    assert [r["usina"] for r in app._paradas_book_get("pv", force=force)["rows"]] == ["A", "B"]
    assert arquivos[1].read_bytes() == antes


def test_o_web_rele_o_livro_quando_o_worker_regrava(arquivos):
    assert len(app._paradas_book_get("pv")["rows"]) == 2
    livro = arquivos[1]
    livro.write_text(json.dumps({"pv": {"ts": 2.0, "rows": [{"usina": "C"}] * 3}}), encoding="utf-8")
    os.utime(livro, ns=(1, livro.stat().st_mtime_ns + 5_000_000_000))
    assert len(app._paradas_book_get("pv")["rows"]) == 3


def test_livro_ilegivel_nao_apaga_a_copia_do_web(arquivos):
    assert len(app._paradas_book_get("pv")["rows"]) == 2
    arquivos[1].write_text('{"pv": {"ro', encoding="utf-8")
    os.utime(arquivos[1], ns=(1, time.time_ns() + 9_000_000_000))
    assert len(app._paradas_book_get("pv")["rows"]) == 2


def test_fonte_que_o_worker_ainda_nao_escreveu_e_calculada_sem_gravar(arquivos, monkeypatch):
    """Sem a fonte no arquivo, devolver vazio seria dizer 'zero paradas': o web calcula e não grava."""
    monkeypatch.setattr(app, "_trk_paradas_hist", lambda f: ([{"usina": "Z"}], ["2026-12-20"]))
    antes = arquivos[1].read_bytes()
    assert app._paradas_book_get("owen")["rows"] == [{"usina": "Z"}]
    assert arquivos[1].read_bytes() == antes


@pytest.mark.parametrize("metodo,rota", [("post", "/api/pv/trackers/eventos/gerar"),
                                         ("post", "/api/trk/eventos/rebackfill"),
                                         ("get", "/api/perdas/fechamento?run=1&dia=2026-12-20")])
def test_rota_que_refaz_o_registro_e_recusada_no_web(arquivos, monkeypatch, metodo, rota):
    """Rodaria horas no web, gastando a cota das fontes, e o resultado não iria a lugar nenhum."""
    for nome in ("_trk_ev_backfill", "_trk_ev_rebackfill_mes", "_fecha_dia_anterior"):
        monkeypatch.setattr(app, nome, lambda *a, **k: pytest.fail("não pode rodar no web"))
    with app.app.test_request_context(rota, method=metodo.upper(), json={} if metodo == "post" else None):
        vista = app.app.view_functions[app.flask_request.endpoint]
        r = app.app.make_response(vista())
    assert r.status_code == 409 and "worker" in r.get_json()["error"]


def test_o_status_do_fechamento_continua_no_web(arquivos):
    with app.app.test_request_context("/api/perdas/fechamento"):
        assert app.app.make_response(app.api_perdas_fechamento()).status_code == 200
