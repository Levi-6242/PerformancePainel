# -*- coding: utf-8 -*-
"""O gêmeo digital pelo SCADA da Grid (30/11/2026, Levi: "ok, começa com Irecê 2 e CPP100, com o aviso").

A plataforma GUARDA, por usina e dia, o que as varreduras do worker já leem do supervisório (a potência dos inversores e a
estação) e o gêmeo lê esse arquivo por `/api/gemeo/scada/<pid>`. O que estes testes seguram:
- a varredura das falhas não faz pedido a mais por causa do gêmeo (a regra da Automação: uma chamada por vez);
- a Athon só entra na varredura pela CPP100 (`GEMEO_SG`), aos pedaços (apos_ts);
- a rota só lê o disco, exige o segredo do gêmeo e manda o carimbo com o fuso de verdade (-03:00, não o "Z" falso);
- o aviso da temperatura na Análise sai do catálogo do gêmeo.
O supervisório é dublado (`scadagridco.get`); nada vai à rede."""
import json
import os
from datetime import datetime, timedelta
from pathlib import Path

import pytest

import app
import scadagridco as sg

HOJE = sg.hoje()


def _reg(equip, hhmm, kw):
    return {"equipamento": equip, "tipo": "inverter", "communication_fault": 192, "ts": 1.0,
            "data_hora": f"{HOJE} {hhmm}:00", "pontos": {"active_power": kw, "string_current_01": 9.0}}


@pytest.fixture
def supervisorio(monkeypatch):
    """O supervisório falso: a telemetria de cada inversor tem 10:00 a 10:09 (1 por minuto), com um nulo às 10:03.
    Conta os pedidos."""
    pedidos = []

    def get(rota, params=None, timeout=None):
        pedidos.append((rota, dict(params or {})))
        if rota == "/api/telemetria":
            eq = str(params["equipamento"])
            regs = [_reg(eq, f"10:0{m}", None if m == 3 else 100.0 + m) for m in range(10)]
            return {"registros": regs if params.get("apos_ts") is None else [], "proximo_apos_ts": None}
        raise AssertionError(f"pedido inesperado ao supervisório: {rota}")
    monkeypatch.setattr(sg, "get", get)
    monkeypatch.setattr(app, "_sg_curvas", sg.CurvasDoDia())
    monkeypatch.setattr(app, "_falhas_registra", lambda *a, **k: None)
    monkeypatch.setattr(app, "_falhas_sg_ult", {"final": None})
    monkeypatch.setattr(app, "_MODO_WEB", False)
    monkeypatch.setattr(app, "ESPERADO_INV_DISP", {app._nrm("Irece 2"): {f"Inversor 1.{i}": 14 for i in range(1, 11)}},
                        raising=False)
    for f, c in app._SG_CACHE.items():                       # só a Irecê 2 leu na tabela
        monkeypatch.setitem(c, "payload", {"rows": [{"plant_id": "irece_2", "sem_dados": False}]} if f == "greenyellow"
                            else {"rows": []})
    monkeypatch.setattr(app, "_athon_sg_cfg", lambda u, inst="gridco": None)    # a Athon fora, salvo quem testa
    return pedidos


def _arquivo(pid, dia=HOJE):
    return Path(app.GEMEO_SG_DIR) / pid / f"{dia}.json"


def test_a_media_de_5_min_carimba_o_comeco_do_balde_e_pula_nulo():
    pts = [("10:00", 100.0), ("10:01", 102.0), ("10:03", None), ("10:04", 104.0), ("10:05", 200.0), ("x", 1.0)]
    assert app._gemeo_sg_media(pts) == [["10:00", 102.0], ["10:05", 200.0]]
    assert app._gemeo_sg_media([(datetime(2026, 11, 30, 12, 7), 800.0)]) == [["12:05", 800.0]]
    assert app._gemeo_sg_media(None) == [] and app._gemeo_sg_media([("10:00", True)]) == []


def test_a_varredura_guarda_a_irece_2_sem_pedido_a_mais(supervisorio):
    app._falhas_sg_varre(datetime(2026, 11, 30, 10, 30))
    tele = [p for r, p in supervisorio if r == "/api/telemetria"]
    assert len(tele) == 10 and {p["usina"] for p in tele} == {"irece_2"}       # 1 por inversor, como sem o gêmeo
    d = json.loads(_arquivo("irece_2").read_text(encoding="utf-8"))
    assert d["usina"] == "Irece 2" and d["fonte"] == "greenyellow" and d["passo_min"] == 5 and d["inversores_em"]
    assert sorted(d["inversores"], key=sg.ordem_par) == [f"Inversor 1.{i}" for i in range(1, 11)]
    i4 = d["inversores"]["Inversor 1.4"]
    assert i4["scada"] == "inversor-04" and i4["sunop"] is None                # o nome de hoje no supervisório
    assert i4["p_ac"] == [["10:00", 101.75], ["10:05", 107.0]]                 # 10:00-10:04 sem o nulo; 10:05-10:09
    assert "strings" not in i4                                                  # só na Athon: a Irecê 2 não tem string no gêmeo
    assert "estacao" not in d


def test_de_madrugada_nao_pergunta_nem_grava(supervisorio):
    app._falhas_sg_varre(datetime(2026, 11, 30, 5, 0))
    assert supervisorio == [] and not _arquivo("irece_2").exists()


def test_a_athon_entra_so_pela_cpp100_e_aos_pedacos(supervisorio, monkeypatch):
    cpp = sg.usina_cfg(app.ATHON_SG_FONTE, "cpp_100")
    monkeypatch.setattr(app, "_athon_sg_cfg", lambda u, inst="gridco": cpp if u == "CPP100" else None)
    monkeypatch.setitem(app.EQUIP_NAMES, "CPP100", {f"INV_{i}": f"Inversor {(i + 1) // 2}.{2 - i % 2}" for i in range(1, 15)})
    for c in app._SG_CACHE.values():                         # nenhuma usina das outras fontes nesta volta
        monkeypatch.setitem(c, "payload", {"rows": []})
    app._falhas_sg_varre(datetime(2026, 11, 30, 10, 30))
    tele = [p for r, p in supervisorio if r == "/api/telemetria"]
    assert len(tele) == 14 and {p["usina"] for p in tele} == {"cpp_100"}        # SMP100, TIM200, MAB200: nada
    assert all(p.get("apos_ts") is None for p in tele)                           # a 1ª do dia traz o dia inteiro
    d = json.loads(_arquivo("cpp_100").read_text(encoding="utf-8"))
    assert len(d["inversores"]) == 14 and d["fonte"] == "athonscada"
    assert d["inversores"]["Inversor 2.1"]["sunop"] == "INV_3" and d["inversores"]["Inversor 2.1"]["scada"] == "3"
    assert d["inversores"]["Inversor 7.2"]["sunop"] == "INV_14"
    # as strings vêm na MESMA curva (07/12/2026, Levi: "Não tem string do CPP100 no SCADA?"): nenhum pedido a mais
    assert d["inversores"]["Inversor 2.1"]["strings"] == {"1": [["10:00", 9.0], ["10:05", 9.0]]}
    # a volta seguinte (30 min depois): só o que chegou, com apos_ts, ainda 1 pedido por inversor
    monkeypatch.setattr(app._sg_curvas, "TTL_HOJE", 0)
    supervisorio.clear()
    app._falhas_sg_varre(datetime(2026, 11, 30, 11, 0))
    tele = [p for r, p in supervisorio if r == "/api/telemetria"]
    assert len(tele) == 14 and all(p.get("apos_ts") == 1.0 for p in tele)
    # fora do GEMEO_SG, a Athon não é perguntada
    monkeypatch.setattr(app, "GEMEO_SG", {"irece_2": "greenyellow"})
    supervisorio.clear()
    app._falhas_sg_varre(datetime(2026, 11, 30, 11, 30))
    assert supervisorio == []


def test_a_etm_guarda_a_estacao_da_irece_2_com_as_temperaturas_que_vierem(supervisorio, monkeypatch):
    h = lambda hhmm: datetime.strptime(f"{HOJE} {hhmm}", "%Y-%m-%d %H:%M")   # noqa: E731
    est = {"estacao": "1", "chuva": False, "poari": [],
           "serie": [(h("12:00"), 800.0, 700.0), (h("12:01"), 810.0, None), (h("12:05"), 820.0, 720.0)],
           "temp_modulo": [(h("12:00"), 50.0), (h("12:01"), 52.0)], "temp_ar": []}
    pedidos = []

    def etm(fonte, pid, dia=None, getter=None):
        pedidos.append(pid)
        return [est] if pid == "irece_2" else []
    monkeypatch.setattr(app._sg, "etm_do_dia", etm)
    app._sg_etm_build("greenyellow")
    assert "irece_2" in pedidos
    d = json.loads(_arquivo("irece_2").read_text(encoding="utf-8"))
    e = d["estacao"]
    assert e["nome"] == "1" and e["poa"] == [["12:00", 805.0], ["12:05", 820.0]] and e["ghi"] == [["12:00", 700.0], ["12:05", 720.0]]
    assert e["temp_modulo"] == [["12:00", 51.0]] and e["temp_ar"] == [] and d["estacao_em"]
    assert not [p for p in os.listdir(app.GEMEO_SG_DIR) if p != "irece_2"]       # Demerval e Macaíba: fora do gêmeo


def test_o_web_nao_grava(monkeypatch):
    monkeypatch.setattr(app, "_MODO_WEB", True)
    assert app._gemeo_sg_grava("irece_2", HOJE, "greenyellow", "Irece 2", inversores={"Inversor 1.1": {"p_ac": []}}) is False
    assert not _arquivo("irece_2").exists()


def test_os_inversores_entram_um_a_um_e_o_velho_e_podado(monkeypatch):
    monkeypatch.setattr(app, "_MODO_WEB", False)
    pasta = Path(app.GEMEO_SG_DIR) / "irece_2"
    pasta.mkdir(parents=True)
    hoje = datetime.strptime(HOJE, "%Y-%m-%d")
    velho, guarda = (hoje - timedelta(days=61)).strftime("%Y-%m-%d"), (hoje - timedelta(days=59)).strftime("%Y-%m-%d")
    for d in (velho, guarda):
        (pasta / f"{d}.json").write_text("{}", encoding="utf-8")
    assert app._gemeo_sg_grava("irece_2", HOJE, "greenyellow", "Irece 2", inversores={"Inversor 1.1": {"p_ac": [["10:00", 1.0]]}})
    assert app._gemeo_sg_grava("irece_2", HOJE, "greenyellow", "Irece 2", inversores={"Inversor 1.2": {"p_ac": [["10:00", 2.0]]}})
    d = json.loads(_arquivo("irece_2").read_text(encoding="utf-8"))
    assert sorted(d["inversores"]) == ["Inversor 1.1", "Inversor 1.2"]          # o que não veio na volta fica
    assert not (pasta / f"{velho}.json").exists() and (pasta / f"{guarda}.json").exists()


# ── a rota que o gêmeo lê ──────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def rota(monkeypatch):
    monkeypatch.setattr(app, "GEMEO_SENHA", "segredo-de-teste")

    def proibido(*a, **k):
        raise AssertionError("a rota do gêmeo não pergunta ao supervisório")
    monkeypatch.setattr(sg, "get", proibido)
    pasta = Path(app.GEMEO_SG_DIR) / "irece_2"
    pasta.mkdir(parents=True)
    (pasta / "2026-11-29.json").write_text(json.dumps({
        "usina": "Irece 2", "inversores_em": "2026-11-29T18:31:00-03:00", "estacao_em": "2026-11-29T18:30:00-03:00",
        "inversores": {"Inversor 1.1": {"scada": "inversor-01", "sunop": None, "p_ac": [["12:00", 250.5], ["12:05", 251.0]]}},
        "estacao": {"poa": [["12:00", 900.0]], "ghi": [["12:00", 800.0]], "temp_modulo": [], "temp_ar": [["12:00", 31.0]]}}),
        encoding="utf-8")
    (pasta / "2026-11-30.json").write_text(json.dumps({
        "usina": "Irece 2", "inversores": {"Inversor 1.1": {"scada": "inversor-01", "p_ac": [["06:00", 3.0]]}}}), encoding="utf-8")
    app.app.config["TESTING"] = True
    with app.app.test_client() as c:
        yield c


def test_a_rota_exige_o_segredo_e_a_usina_do_gemeo(rota):
    assert rota.get("/api/gemeo/scada/irece_2").status_code == 401
    assert rota.get("/api/gemeo/scada/irece_2", headers={"X-Gemeo-Senha": "outro"}).status_code == 401
    cab = {"X-Gemeo-Senha": "segredo-de-teste"}
    assert rota.get("/api/gemeo/scada/macaiba", headers=cab).status_code == 404
    assert rota.get("/api/gemeo/scada/irece_2?ini=30/11/2026", headers=cab).status_code == 400
    assert rota.get("/api/gemeo/scada/irece_2?ini=2026-11-30&fim=2026-11-29", headers=cab).status_code == 400


def test_a_rota_le_o_disco_com_o_fuso_explicito(rota):
    j = rota.get("/api/gemeo/scada/irece_2?ini=2026-11-28&fim=2026-11-30",
                 headers={"X-Gemeo-Senha": "segredo-de-teste"}).get_json()
    assert j["dias"] == ["2026-11-29", "2026-11-30"] and j["usina"] == "Irece 2" and j["fuso"] == "-03:00"
    assert j["inversores"]["Inversor 1.1"] == [["2026-11-29T12:00:00-03:00", 250.5], ["2026-11-29T12:05:00-03:00", 251.0],
                                               ["2026-11-30T06:00:00-03:00", 3.0]]
    assert j["codigos"]["Inversor 1.1"] == {"scada": "inversor-01", "sunop": None}
    assert j["estacao"]["poa"] == [["2026-11-29T12:00:00-03:00", 900.0]] and j["estacao"]["temp_modulo"] == []
    assert j["estacao"]["temp_ar"] == [["2026-11-29T12:00:00-03:00", 31.0]]
    assert j["atualizado"]["2026-11-29"]["inversores"] == "2026-11-29T18:31:00-03:00"
    # o fuso é o do supervisório (`data_hora` = hora das usinas), não um texto solto
    assert datetime.fromisoformat(j["inversores"]["Inversor 1.1"][0][0]).utcoffset() == sg.TZ.utcoffset(None)


def test_a_rota_leva_as_strings_da_athon(rota, monkeypatch):
    monkeypatch.setitem(app.GEMEO_SG, "cpp_100", app.ATHON_SG_FONTE)
    pasta = Path(app.GEMEO_SG_DIR) / "cpp_100"
    pasta.mkdir(parents=True)
    (pasta / "2026-11-30.json").write_text(json.dumps({"usina": "CPP100", "inversores": {"Inversor 2.1": {
        "scada": "3", "sunop": "INV_3", "p_ac": [["12:00", 300.0]], "strings": {"7": [["12:00", 9.5], ["12:05", 9.4]]}}}}),
        encoding="utf-8")
    j = rota.get("/api/gemeo/scada/cpp_100?ini=2026-11-30", headers={"X-Gemeo-Senha": "segredo-de-teste"}).get_json()
    assert j["strings"] == {"Inversor 2.1": {"7": [["2026-11-30T12:00:00-03:00", 9.5], ["2026-11-30T12:05:00-03:00", 9.4]]}}
    assert j["codigos"]["Inversor 2.1"]["sunop"] == "INV_3"


def test_a_rota_esta_fora_do_portao_da_sessao():
    """O gêmeo não tem sessão humana: o portão é o dele (`_gemeo_autorizado`), como o dos trackers da 2C."""
    assert app._rota_publica("/api/gemeo/scada/irece_2")


# ── a temperatura que vem da estação do supervisório ─────────────────────────────────────────────────────────────────
def test_a_serie_da_estacao_leva_as_temperaturas_quando_vierem():
    h = datetime.strptime(f"{HOJE} 10:00", "%Y-%m-%d %H:%M")
    base = {"tipo": "weather", "communication_fault": 192, "ts": h.timestamp(), "data_hora": h.strftime("%Y-%m-%d %H:%M:%S")}
    s = sg.serie_estacao([dict(base, pontos={"irradiance_poa": 800.0, "irradiance_ghi": 700.0, "module_temperature": 48.5,
                                             "air_temperature": 30.1})])
    assert [v for _h, v in s["temp_modulo"]] == [48.5] and [v for _h, v in s["temp_ar"]] == [30.1]
    s = sg.serie_estacao([dict(base, pontos={"irradiance_poa": 800.0, "ambient_temperature": 29.0, "module_temperature": "-"})])
    assert s["temp_modulo"] == [] and [v for _h, v in s["temp_ar"]] == [29.0]
    s = sg.serie_estacao([dict(base, pontos={"irradiance_poa": 800.0, "irradiance_ghi": 700.0})])   # a GreenYellow (11/11)
    assert s["temp_modulo"] == [] and s["temp_ar"] == []
