# -*- coding: utf-8 -*-
"""O sino da Sala confere a leitura do momento (22/12/2026).

Levi: "como podemos melhorar a identificação de strings sem corrente e trackers parados sem gerar informações
precipitadas?"; "faz tudo". Dos 377 "parou" de tracker de 18, 19 e 21/12, só 108 fecharam o dia parados, e de 99 com a
hora da volta lida, 79 já andavam quando o aviso saiu. O sino passa a conferir o registro de agora (`trk_hoje.json`), a
dizer "voltou" pela leitura, a dar um aviso só por frota parada e a marcar o recorrente. A régua nova roda ao lado da
atual até a troca (`sala_avisos_regua.txt`)."""
import json
import os
import time
from datetime import datetime, timedelta

import pytest

import sala_controle as S

HOJE = "2026-12-22"
T0 = datetime(2026, 12, 22, 10, 0)


def _ent(ts, classes, eventos=(), mudos=()):
    return {"ts": ts, "classes": {t: {"status": s} for t, s in classes.items()}, "sem_comunicacao": list(mudos),
            "eventos": [{"tracker": t, "parada": p, "retorno": r} for t, p, r in eventos]}


def _vivo(ts, *a, pid="7", em=None, **k):
    return {**S.registro_de_agora({pid: _ent(ts, *a, **k)}, HOJE), "em": em if em is not None else ts}


def _oc(*trk, pid="7", usina="Usina A", ini="08:00", aberta=True, voltou=False, **mais):
    return {f"t|{usina}|{t}|{HOJE}": {"tipo": "t", "usina": usina, "inversor": "", "item": t, "inicio": f"{HOJE} {ini}",
                                      "aberta": aberta, "voltou": voltou, "pids": [pid], "fim": "", **mais} for t in trk}


@pytest.fixture
def av(tmp_path):
    a = S.Avisos(str(tmp_path / "a.json"))
    a.atualizar({}, HOJE, ["m", 0], T0, vivo={})              # a semente do dia
    return a


def _tipos(a):
    return [(x["tipo"], x["trackers"]) for x in a.depois_de(None)["avisos"]]


def test_registro_de_agora_parado_andando_e_mudo():
    pl = _vivo(1, {"T1": "parado", "T2": "normal", "T3": "severo", "T4": "normal", "T5": "normal", "T6": "parado"},
               [("T2", "07:10", "09:20"), ("T3", "08:00", None), ("T4", "08:00", "17:10"), ("T6", "07:00", "08:00")],
               mudos=["T5"])["pl"]["7"]
    assert pl["par"] == ["T1", "T3", "T4", "T6"]               # sem volta, ou "volta" depois de 16:30: foi dormir
    assert pl["anda"] == {"T2": "09:20"}                       # o mudo não está em nenhum: emudecer não é voltar
    assert S.registro_de_agora({"7": {"ts": 1, "classes": None, "eventos": []}}, HOJE)["pl"] == {}


def test_nao_avisa_quem_ja_anda_e_avisa_quem_segue_parado(av):
    v = _vivo(1, {"T1": "parado", "T2": "normal"}, [("T2", "08:00", "09:10")])
    assert av.atualizar(_oc("T1", "T2"), HOJE, ["m", 1], T0, vivo=v) == 1
    assert _tipos(av) == [("parou", ["T1"])]
    assert [x["chave"] for x in av.resumo()["seguradas"]] == [f"t|Usina A|T2|{HOJE}"]


def test_o_segurado_que_para_de_novo_avisa_na_publicacao_seguinte(av):
    av.atualizar(_oc("T2"), HOJE, ["m", 1], T0, vivo=_vivo(1, {"T2": "normal"}, [("T2", "08:00", "09:10")]))
    assert _tipos(av) == []
    v = _vivo(2, {"T2": "parado"}, [("T2", "08:00", "09:10"), ("T2", "10:20", None)])
    av.atualizar(_oc("T2"), HOJE, ["m", 2], T0 + timedelta(hours=1), vivo=v)
    assert _tipos(av) == [("parou", ["T2"])] and av.resumo()["seguradas"] == []


@pytest.mark.parametrize("vivo", [{}, {"dia": "2026-12-21", "pl": {}},
                                  {"dia": HOJE, "pl": {"7": {"ts": 1, "par": [], "anda": {"outro": ""}}}},
                                  {"dia": HOJE, "pl": {"8": {"ts": 1, "par": [], "anda": {"T1": ""}}}}])
def test_sem_leitura_do_tracker_avisa_como_antes(av, vivo):
    assert av.atualizar(_oc("T1"), HOJE, ["m", 1], T0, vivo=vivo) == 1


def test_a_string_nao_passa_pela_conferencia(av):
    k = f"s|Usina A|Inversor 1.1|3|{HOJE}"
    oc = {k: {"tipo": "s", "usina": "Usina A", "inversor": "Inversor 1.1", "item": "3", "inicio": f"{HOJE} 09:00",
              "aberta": True, "voltou": False, "pids": ["7"], "fim": ""}}
    assert av.atualizar(oc, HOJE, ["m", 1], T0, vivo=_vivo(1, {"3": "normal"})) == 1


def test_corrige_com_a_hora_so_depois_de_duas_leituras_diferentes(av):
    av.atualizar(_oc("T1"), HOJE, ["m", 1], T0, vivo=_vivo(1, {"T1": "parado"}))
    volta = {"classes": {"T1": "normal"}, "eventos": [("T1", "08:00", "10:35")]}
    assert av.conferir(_vivo(2, **volta), HOJE, T0) == 0       # a 1ª leitura andando ainda não basta
    assert av.conferir(_vivo(2, em=3, **volta), HOJE, T0) == 0  # o arquivo regravou, mas a leitura da planta é a mesma
    assert av.conferir(_vivo(4, **volta), HOJE, T0 + timedelta(hours=1)) == 1
    u = av.depois_de(None)["avisos"][-1]
    assert (u["tipo"], u["usina"], u["trackers"], u["volta"]) == ("voltou", "Usina A", ["T1"], ["10:35", "10:35"])
    assert av.conferir(_vivo(5, **volta), HOJE, T0) == 0       # disse uma vez só
    # o pacote ainda o traz em aberto (atrasado): a leitura diz que anda, então não vira "parou" de novo
    assert av.atualizar(_oc("T1"), HOJE, ["m", 2], T0 + timedelta(hours=2), vivo=_vivo(5, **volta)) == 0


def test_a_leitura_que_volta_a_dizer_parado_zera_a_conta(av):
    av.atualizar(_oc("T1"), HOJE, ["m", 1], T0, vivo=_vivo(1, {"T1": "parado"}))
    assert av.conferir(_vivo(2, {"T1": "normal"}), HOJE, T0) == 0
    assert av.conferir(_vivo(3, {"T1": "parado"}), HOJE, T0) == 0
    assert av.conferir(_vivo(4, {"T1": "normal"}), HOJE, T0) == 0
    assert av.conferir({"dia": HOJE, "pl": {}, "em": 5}, HOJE, T0) == 0     # sem leitura: nem conta nem zera
    assert av.conferir(_vivo(6, {"T1": "normal"}), HOJE, T0) == 1
    assert "volta" not in av.depois_de(None)["avisos"][-1]                  # o registro não tem a hora: não inventa


def test_mudo_nao_e_volta(av):
    av.atualizar(_oc("T1"), HOJE, ["m", 1], T0, vivo=_vivo(1, {"T1": "parado"}))
    for ts in (2, 3, 4):
        assert av.conferir(_vivo(ts, {"T1": "normal"}, mudos=["T1"]), HOJE, T0) == 0


def test_a_frota_parada_e_um_aviso_so_no_dia(av):
    fr = {"frota": {"7": [40, 60]}}
    v = _vivo(1, {f"T{i}": "parado" for i in range(1, 9)})
    assert av.atualizar(_oc("T1", "T2", "T3", **fr), HOJE, ["m", 1], T0, vivo=v) == 1
    assert av.depois_de(None)["avisos"][-1]["frota"] == [40, 60]
    oc = {**_oc("T1", "T2", "T3", "T4", "T5", **fr), **_oc("T1", usina="Usina B", pid="9")}
    assert av.atualizar(oc, HOJE, ["m", 2], T0 + timedelta(hours=1), vivo=v) == 1        # só a outra usina
    assert [x["usina"] for x in av.depois_de(None)["avisos"]] == ["Usina A", "Usina B"]


def test_a_volta_do_pacote_leva_a_hora(av):
    v = _vivo(1, {"T1": "parado"})
    av.atualizar(_oc("T1"), HOJE, ["m", 1], T0, vivo=v)
    fechou = _oc("T1", aberta=False, voltou=True)
    fechou[f"t|Usina A|T1|{HOJE}"]["fim"] = f"{HOJE} 11:05"
    av.atualizar(fechou, HOJE, ["m", 2], T0, vivo=v)
    assert av.atualizar(fechou, HOJE, ["m", 3], T0, vivo=v) == 1
    assert av.depois_de(None)["avisos"][-1]["volta"] == ["11:05", "11:05"]


def test_a_regua_de_antes_nao_muda(av):
    """`vivo=None`: nada segurado, sem frota juntada nem marca — o arquivo sai como em 19/12/2026."""
    oc = _oc("T1", frota={"7": [40, 60]}, rec=8)
    assert av.atualizar(oc, HOJE, ["m", 1], T0) == 1
    a = av.depois_de(None)["avisos"][-1]
    assert set(a) == {"tipo", "usina", "em", "inicio", "trackers", "strings", "inv", "trk", "id"}
    assert av.atualizar({**oc, **_oc("T2", frota={"7": [40, 60]})}, HOJE, ["m", 2], T0) == 1


def _pac(trk=(), eps=(), frota=()):
    return {"strings": {"episodios": list(eps)}, "trackers": {"rows": list(trk), "frota_parada": list(frota)}}


def _t(dia, t="T1", pid="7", fim=None, h="08:00"):
    return {"usina": "Usina A", "plant_id": pid, "tracker": t, "inicio": f"{dia} {h}", "fim": fim, "dias": [],
            "estado": "voltou" if fim else "em_aberto"}


def test_a_marca_do_recorrente_conta_dias_fora_da_frota_parada():
    velhas = [_t(f"2026-12-{d:02d}", fim=f"2026-12-{d:02d} 12:00") for d in (3, 5, 9, 14)]
    k = f"t|Usina A|T1|{HOJE}"
    assert S.ocorrencias_de_hoje(_pac(velhas + [_t(HOJE)]), HOJE)[k]["rec"] == 5
    assert "rec" not in S.ocorrencias_de_hoje(_pac(velhas[1:] + [_t(HOJE)]), HOJE)[k]
    fr = [{"plant_id": "7", "dia": "2026-12-05", "parados": 50, "frota": 60}]
    assert "rec" not in S.ocorrencias_de_hoje(_pac(velhas + [_t(HOJE)], frota=fr), HOJE)[k]
    hoje = S.ocorrencias_de_hoje(_pac([_t(HOJE)], frota=[{"plant_id": 7, "dia": HOJE, "parados": 50, "frota": 60}]), HOJE)[k]
    assert hoje["frota"] == {"7": [50, 60]} and hoje["pids"] == ["7"]
    eps = [{"usina": "Usina A", "plant_id": "7", "inversor": "Inversor 1.1", "string": 3, "d0": f"2026-12-{d:02d}",
            "inicio": f"2026-12-{d:02d} 08:00", "estado": "aberta" if d == 22 else "voltou"} for d in (1, 4, 8, 11, 15, 22)]
    k = f"s|Usina A|Inversor 1.1|3|{HOJE}"
    assert S.ocorrencias_de_hoje(_pac(eps=eps), HOJE)[k]["rec"] == 6
    oc = S.ocorrencias_de_hoje(_pac(velhas + [_t(HOJE)], eps), HOJE)
    assert S.aviso_por_usina(list(oc), oc, "parou", "x")[0]["rec"] == {"n": 2, "dias": 6}


# ── a gravação do worker, a sombra e a troca ────────────────────────────────────────────────────────────────────────
@pytest.fixture
def plat(tmp_path, monkeypatch):
    app = pytest.importorskip("app")
    monkeypatch.setattr(app, "_TRK_HOJE_PATH", str(tmp_path / "trk_hoje.json"))
    monkeypatch.setattr(app, "_sala_vivo_mem", {"mt": None, "d": {}})
    monkeypatch.setattr(app, "_trk_hoje_gravacao", {"ultima": 0.0, "pendente": False})
    monkeypatch.setattr(app, "_sala_avisos_regua_arquivo", lambda: str(tmp_path / "regua.txt"))
    monkeypatch.setattr(app, "_SALA_AVISOS", S.Avisos(str(tmp_path / "vale.json")))
    monkeypatch.setattr(app, "_SALA_AVISOS_SOMBRA", S.Avisos(str(tmp_path / "sombra.json")))
    return app


def test_o_worker_grava_o_registro_pequeno_e_o_web_nao(plat, monkeypatch):
    hoje = datetime.now().strftime("%Y-%m-%d")
    monkeypatch.setattr(plat, "_trk_eventos", {hoje: {"7": _ent(time.time(), {"T1": "parado", "T2": "normal"})}})
    monkeypatch.setattr(plat, "_MODO_WEB", True)
    plat._trk_hoje_save()
    assert not os.path.exists(plat._TRK_HOJE_PATH) and plat._sala_vivo() == {}
    monkeypatch.setattr(plat, "_MODO_WEB", False)
    plat._trk_hoje_save()
    v = plat._sala_vivo()
    assert v["dia"] == hoje and v["pl"]["7"]["par"] == ["T1"] and v["em"] == os.path.getmtime(plat._TRK_HOJE_PATH)
    plat._trk_hoje_save()                                      # dentro do minuto: fica pendente para o laço
    assert plat._trk_hoje_gravacao["pendente"] is True


def test_a_nova_roda_na_sombra_ate_a_troca(plat, tmp_path, monkeypatch):
    assert plat.SALA_AVISOS_REGUA == "nova" and plat._sala_avisos_regua() == "nova"      # de fábrica desde 25/12/2026
    monkeypatch.setattr(plat, "SALA_AVISOS_REGUA", "antiga")                            # aqui, a troca de uma para a outra
    agora = datetime.now()
    hoje = agora.strftime("%Y-%m-%d")
    pub = tmp_path / "pacote.json"
    pub.write_text("{}", encoding="utf-8")
    pac = {"d": _pac()}
    monkeypatch.setattr(plat, "_falhas_arquivo", lambda mes: str(pub))
    monkeypatch.setattr(plat, "_sala_pacote_do_mes", lambda: pac["d"])
    monkeypatch.setattr(plat, "_falhas_bytes", lambda mes: None)
    monkeypatch.setitem(plat._ENTRADA_TR_CACHE, "data", {"grupos": []})

    def publica(d, n):
        pac["d"] = d
        os.utime(pub, (1_800_000_000 + n, 1_800_000_000 + n))
        plat._sala_avisos_atualizar()

    def leitura(ts, classes, eventos=()):
        d = S.registro_de_agora({"7": _ent(ts, classes, eventos)}, hoje)
        with open(plat._TRK_HOJE_PATH, "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.utime(plat._TRK_HOJE_PATH, (1_800_000_000 + ts, 1_800_000_000 + ts))
        plat._sala_avisos_conferir()

    publica(_pac(), 1)
    leitura(1, {"T1": "normal", "T2": "parado"}, [("T1", "00:01", "00:02")])
    publica(_pac([_t(hoje, "T1", h="00:01"), _t(hoje, "T2", h="00:01")]), 2)
    assert _tipos(plat._SALA_AVISOS) == [("parou", ["T1", "T2"])]            # a que vale: como antes
    assert _tipos(plat._SALA_AVISOS_SOMBRA) == [("parou", ["T2"])]           # a nova: só quem segue parado
    leitura(2, {"T1": "normal", "T2": "normal"})
    leitura(3, {"T1": "normal", "T2": "normal"})
    assert len(_tipos(plat._SALA_AVISOS)) == 1 and _tipos(plat._SALA_AVISOS_SOMBRA)[-1] == ("voltou", ["T2"])

    with plat.app.test_request_context("/api/painel/falhas/regua/avisos"):
        r = plat.api_painel_falhas_regua_avisos().get_json()
    assert r["em_vigor"] == "antiga" and r["vale"]["dias"][hoje]["trackers"] == 2 and r["sombra"]["dias"][hoje]["trackers"] == 1
    assert [x["chave"] for x in r["sombra"]["seguradas"]] == [f"t|Usina A|T1|{hoje}"] and r["leitura"]["plantas"] == 1
    monkeypatch.setattr(plat, "_log_arquivo", lambda *a: None)
    monkeypatch.setattr(plat, "_quem_na_sessao", lambda: "teste")
    with plat.app.test_request_context("/api/painel/falhas/regua/avisos", method="POST", json={"regua": "nova"}):
        assert plat.api_painel_falhas_regua_avisos().get_json()["em_vigor"] == "nova"
    with plat.app.test_request_context("/api/painel/falhas/regua/avisos", method="POST", json={"regua": "x"}):
        assert plat.api_painel_falhas_regua_avisos()[1] == 400
    leitura(4, {"T1": "normal", "T2": "parado", "T3": "normal"})
    publica(_pac([_t(hoje, "T1", h="00:01"), _t(hoje, "T3", h="00:01")]), 3)
    assert len(_tipos(plat._SALA_AVISOS)) == 1                 # agora a que vale segura o T3
    assert _tipos(plat._SALA_AVISOS_SOMBRA)[-1] == ("parou", ["T1", "T3"])      # a de antes, que não sabia do T1


def test_a_troca_da_regua_do_sino_e_so_do_admin():
    import porta_nexus
    assert porta_nexus.so_admin("/api/painel/falhas/regua/avisos")
