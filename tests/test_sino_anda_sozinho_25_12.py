# -*- coding: utf-8 -*-
"""O sino da Sala anda sozinho no servidor (25/12/2026).

O caso: em 24/12 pararam 66 equipamentos e nenhum aviso saiu; em 25/12, às 09:46, um pedido só soltou de uma vez os 12
avisos da manhã. A comparação só rodava quando alguém pedia `/api/sala/avisos` (o Nexus aberto). Levi: "Pode fazer" (a "Faço
o sino rodar sozinho, sem depender de alguém com o Nexus aberto?"). E o recorte do pacote que o sino lê
(`_sala_pacote_do_mes`) deixava de fora a frota parada, a régua e o estado da parada de tracker: o aviso único da frota,
de 22/12, nunca tinha valido no ar."""
import json
import os
import time
from datetime import datetime

import pytest

import sala_controle as S

app = pytest.importorskip("app")


def _trk(usina, t, ini, pid="7", estado="em_aberto", fim=None, **mais):
    return {"usina": usina, "plant_id": pid, "tracker": t, "inversor": "", "inicio": ini, "fim": fim, "estado": estado, **mais}


@pytest.fixture
def sino(tmp_path, monkeypatch):
    """O sino com o pacote num arquivo, lido pelo caminho de verdade (`_sala_pacote_do_mes`), sem pedido nenhum."""
    agora = datetime.now()
    mes, hoje = agora.strftime("%Y-%m"), agora.strftime("%Y-%m-%d")
    arq = tmp_path / f"falhas_{mes}.json"
    monkeypatch.setattr(app, "_SALA_AVISOS", S.Avisos(str(tmp_path / "vale.json")))
    monkeypatch.setattr(app, "_SALA_AVISOS_SOMBRA", S.Avisos(str(tmp_path / "sombra.json")))
    monkeypatch.setattr(app, "_sala_avisos_regua_arquivo", lambda: str(tmp_path / "regua.txt"))
    monkeypatch.setattr(app, "_TRK_HOJE_PATH", str(tmp_path / "trk_hoje.json"))
    monkeypatch.setattr(app, "_sala_vivo_mem", {"mt": None, "d": {}})
    monkeypatch.setattr(app, "_falhas_arquivo", lambda m: str(arq) if m == mes else str(tmp_path / "nao.json"))
    monkeypatch.setattr(app, "_falhas_mem", {})
    monkeypatch.setattr(app, "_sala_pacote_mem", {"marca": None, "dado": None})
    monkeypatch.setattr(app, "_sala_fonte_vista", {"ent": None})
    monkeypatch.setattr(app, "_sala_avisos_laco", {"ultima": None, "entrada": 0.0, "erros": {}})
    monkeypatch.setitem(app._ENTRADA_TR_CACHE, "data", {"grupos": []})
    monkeypatch.setitem(app._ENTRADA_TR_CACHE, "ts", time.time())
    monkeypatch.setitem(app._macro_cache, "data", {"usinas": []})
    disparos = []
    monkeypatch.setattr(app, "_entrada_tr_disparar", lambda forcar=False: disparos.append(1) or True)

    class Sino:
        pass
    s = Sino()
    s.hoje, s.disparos, s.n = hoje, disparos, 0

    def publicar(rows, frota=()):
        s.n += 1
        s.pac = {"regua_ocorr": "2026-12-19", "strings": {"rows": [{"dia": hoje}], "episodios": []},
                 "trackers": {"rows": rows, "frota_parada": list(frota)}}
        arq.write_text(json.dumps(s.pac), encoding="utf-8")
        os.utime(arq, (1_000_000 + s.n, 1_000_000 + s.n))
    s.publicar = publicar
    s.avisos = lambda: app._SALA_AVISOS.depois_de(None)["avisos"]
    return s


def test_a_volta_avisa_sem_ninguem_pedir(sino):
    sino.publicar([])
    app._sala_avisos_volta()                                   # semeia o dia
    sino.publicar([_trk("Usina A", "T7", f"{sino.hoje} 00:01")])
    app._sala_avisos_volta()
    assert [(a["tipo"], a["usina"], a["trackers"]) for a in sino.avisos()] == [("parou", "Usina A", ["T7"])]
    app._sala_avisos_volta()                                   # a mesma publicação não repete
    assert len(sino.avisos()) == 1
    assert app._sala_avisos_laco["ultima"] and app._sala_avisos_laco["erros"] == {}


def test_o_pedido_do_nexus_e_a_volta_nao_avisam_duas_vezes(sino):
    sino.publicar([])
    app._sala_avisos_volta()
    sino.publicar([_trk("Usina A", "T7", f"{sino.hoje} 00:01")])
    app._sala_avisos_volta()
    with app.app.test_client() as c:
        r = c.get("/api/sala/avisos?desde=0").get_json()
    assert r["seq"] == 1 and len(r["avisos"]) == 1


def test_um_passo_que_falha_nao_para_os_outros_e_fala_uma_vez(sino, monkeypatch, capsys):
    def quebra():
        raise RuntimeError("arquivo preso")
    monkeypatch.setattr(app, "_sala_avisos_conferir", quebra)
    sino.publicar([])
    app._sala_avisos_volta()
    sino.publicar([_trk("Usina A", "T7", f"{sino.hoje} 00:01")])
    app._sala_avisos_volta()
    assert len(sino.avisos()) == 1
    assert capsys.readouterr().out.count("arquivo preso") == 1
    assert list(app._sala_avisos_laco["erros"]) == ["conferir"]
    monkeypatch.setattr(app, "_sala_avisos_conferir", lambda: None)
    app._sala_avisos_volta()
    assert app._sala_avisos_laco["erros"] == {}                # voltou a rodar: o erro sai da conta


@pytest.mark.parametrize("hora, tem, idade, macro, quer", [
    (9, False, 0, True, 1),             # o web acabou de subir e ninguém abriu a Sala: monta
    (9, True, 600, True, 0),            # montada há 10 min: serve
    (9, True, 3700, True, 1),           # mais de 1 h: refaz (a usina que a fonte deixou de listar sai dela)
    (9, False, 0, False, 0),            # sem o rollup a Entrada sairia sem as usinas: espera
    (2, False, 0, True, 0),             # de madrugada nada para: não gasta fonte
    (21, True, 9000, True, 0),
])
def test_a_entrada_so_e_montada_de_dia_e_quando_falta(sino, monkeypatch, hora, tem, idade, macro, quer):
    monkeypatch.setitem(app._ENTRADA_TR_CACHE, "data", {"grupos": []} if tem else None)
    monkeypatch.setitem(app._ENTRADA_TR_CACHE, "ts", time.time() - idade)
    monkeypatch.setitem(app._macro_cache, "data", {"usinas": []} if macro else None)
    agora = datetime.now().replace(hour=hora, minute=0)
    app._sala_avisos_entrada(agora)
    app._sala_avisos_entrada(agora)                            # a montagem que falhou não vira um pedido por minuto
    assert len(sino.disparos) == quer


def test_a_rota_da_regua_diz_quando_foi_a_ultima_volta(sino):
    sino.publicar([])
    app._sala_avisos_volta()
    with app.app.test_request_context("/api/painel/falhas/regua/avisos"):
        r = app.api_painel_falhas_regua_avisos().get_json()
    assert r["laco"]["ultima"][:10] == sino.hoje and r["laco"]["erros"] == {}


def test_o_laco_so_sobe_no_servidor(monkeypatch):
    monkeypatch.delenv("SALA_AVISOS_SOZINHO", raising=False)
    assert app._sala_avisos_sozinho("posix") and not app._sala_avisos_sozinho("nt")       # o PC não tem quem leia o sino dele
    monkeypatch.setenv("SALA_AVISOS_SOZINHO", "0")
    assert not app._sala_avisos_sozinho("posix")
    monkeypatch.setenv("SALA_AVISOS_SOZINHO", "1")
    assert app._sala_avisos_sozinho("nt")


# ── o recorte do pacote leva o que a régua usa ──────────────────────────────────────────────────────────────────────
def test_a_frota_parada_e_um_aviso_so_pelo_caminho_de_verdade(sino):
    sino.publicar([])
    app._sala_avisos_volta()
    frota = [{"dia": sino.hoje, "plant_id": "7", "parados": 2, "frota": 3}]
    sino.publicar([_trk("Usina A", "T1", f"{sino.hoje} 00:01"), _trk("Usina A", "T2", f"{sino.hoje} 00:01")], frota)
    app._sala_avisos_volta()
    sino.publicar([_trk("Usina A", t, f"{sino.hoje} 00:01") for t in ("T1", "T2", "T3")], frota)
    app._sala_avisos_volta()
    assert [(a["trackers"], a.get("frota")) for a in sino.avisos()] == [(["T1", "T2"], [2, 3])]


def test_o_recorte_diz_o_mesmo_que_o_pacote_inteiro(sino):
    h, ant = sino.hoje, sino.hoje[:8] + "01"
    rows = [_trk("Usina A", "T1", f"{h} 00:01"), _trk("Usina A", "T2", f"{h} 00:01", estado="sem_noticia"),
            _trk("Usina B", "T3", f"{h} 00:01", pid="8", fim=f"{h} 00:03", estado="voltou"),
            _trk("Usina B", "T4", f"{h} 00:01", pid="8", estado="sem_comunicacao", sem_com_desde=f"{h} 00:02"),
            _trk("Usina B", "T5", f"{h} 00:01", pid="8", cronico=True)]
    sino.publicar(rows, [{"dia": h, "plant_id": "7", "parados": 2, "frota": 3}])
    curto = app._sala_pacote_do_mes()
    assert S.ocorrencias_de_hoje(curto, h) == S.ocorrencias_de_hoje(sino.pac, h)
    assert curto["regua_ocorr"] == "2026-12-19" and ant            # sem ela, o "parou de novo" que cruzou a noite calava
    assert S.ocorrencias_de_hoje(curto, h)[f"t|Usina A|T2|{h}"]["aberta"] is False       # sem notícia não é "parou"
