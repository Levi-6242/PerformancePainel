# -*- coding: utf-8 -*-
"""A prova da régua das ocorrências com o dado do servidor e a volta atrás sem deploy (auditoria das Ocorrências,
19/12/2026): o modo sombra (`falhas_job.sombra`), os insumos guardados e a régua em vigor por arquivo."""
import gzip
import json
from datetime import datetime

import pytest

import app
import falhas_job
import sol

PID = "18748739"          # Inhapi na API PV


def _trk(**por_dia):
    out = {}
    for k, (st, evs) in por_dia.items():
        out[f"2026-09-{k[1:]}"] = {PID: {"nome": "Inhapi", "cobertura": 1.0, "classes": {"TRK1": {"status": st}},
                                         "eventos": [{"tracker": "TRK1", "parada": a, "retorno": b, "desvio": 35.0}
                                                     for a, b in evs]}}
    return out


def _monta(regua, trk, strs=None):
    return falhas_job.montar(app, sol, "2026-09-01", "2026-09-03", geracao={}, str_store=strs or {}, trk_store=trk,
                             book={}, hist_2c=lambda d: {}, agora=datetime(2026, 9, 4, 12, 0), mortas_curva={},
                             log=lambda m: None, regua_ocorr=regua)


def test_a_sombra_conta_o_tracker_dia_nas_duas_classes_so_na_regua_antiga():
    trk = _trk(d01=("parado", [("08:00", None)]), d02=("severo", [("07:00", "10:00")]))
    nova, antiga = _monta(None, trk), _monta(falhas_job.REGUA_OCORR_ANTIGA, trk)
    assert nova["regua_ocorr"] == falhas_job.REGUA_OCORR and antiga["regua_ocorr"] == falhas_job.REGUA_OCORR_ANTIGA
    d = falhas_job.sombra(nova, antiga)["trackers"]
    assert d["nas_duas_classes"] == {"nova": 0, "antiga": 1}
    assert d["tracker_dias_parado"]["nova"] == 2 and d["tracker_dias_severo"] == {"nova": 0, "antiga": 1}
    assert d["fechadas_por_saiu_na_antiga"] == 1


def test_a_sombra_diz_para_onde_foi_cada_queda_de_string():
    ev = lambda s, caiu, voltou=None: {"inversor": "Inversor 1", "string": s, "caiu": caiu, "voltou": voltou,   # noqa: E731
                                       "dur_min": 240, "gerando_agora": True}
    strs = {"2026-09-01": {"pv": {PID: {"usina": "Inhapi", "ts": 0, "eventos": [ev("Ipv1", "10:00")]}}},
            "2026-09-02": {"pv": {PID: {"usina": "Inhapi", "ts": 0, "eventos": [ev("Ipv2", "12:00", "15:00")]}}}}
    nova, antiga = _monta(None, {}, strs), _monta(falhas_job.REGUA_OCORR_ANTIGA, {}, strs)
    d = falhas_job.sombra(nova, antiga)["strings"]
    assert d["quedas"]["nova"] == d["quedas"]["antiga"] and d["so_na_antiga"] == 0
    assert any(k.startswith("voltou (hora inventada: o nascer do sol) → voltou (sem_hora)") for k in d["mudancas"])


@pytest.fixture
def cli(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "_falhas_regua_arquivo", lambda: str(tmp_path / "falhas_regua_ocorr.txt"))
    monkeypatch.setattr(app, "_falhas_sombra_arquivo", lambda mes: str(tmp_path / f"falhas_{mes}_sombra.json"))
    monkeypatch.setattr(app, "_falhas_sombra_pedido", lambda: str(tmp_path / "falhas_sombra.pedido"))
    monkeypatch.setattr(app, "_falhas_insumos_arquivo", lambda mes: str(tmp_path / f"falhas_insumos_{mes}.json.gz"))
    monkeypatch.setattr(app, "_falhas_insumos_pedido", lambda: str(tmp_path / "falhas_insumos.pedido"))
    c = app.app.test_client()
    with c.session_transaction() as s:
        s["auth"] = True
    return c


def test_a_regua_volta_atras_sem_deploy(cli):
    assert app._falhas_regua_ocorr() == falhas_job.REGUA_OCORR
    r = cli.post("/api/painel/falhas/regua", json={"regua": "antiga"})
    assert r.status_code == 200 and r.get_json()["em_vigor"] == "antiga" and app._falhas_regua_ocorr() == "antiga"
    assert cli.post("/api/painel/falhas/regua", json={"regua": "qualquer"}).status_code == 400
    assert cli.post("/api/painel/falhas/regua", json={"regua": "nova"}).get_json()["em_vigor"] == falhas_job.REGUA_OCORR


def test_a_sombra_e_os_insumos_se_pedem_e_se_leem_pela_rota(cli, tmp_path):
    assert cli.get("/api/painel/falhas/sombra?mes=2026-12").status_code == 404
    assert cli.post("/api/painel/falhas/sombra").get_json() == {"ok": True, "pedido": True}
    (tmp_path / "falhas_2026-12_sombra.json").write_text(json.dumps({"mes": "2026-12", "strings": {}}), encoding="utf-8")
    d = cli.get("/api/painel/falhas/sombra?mes=2026-12").get_json()
    assert d["ok"] and d["mes"] == "2026-12" and d["em_vigor"] == falhas_job.REGUA_OCORR
    assert cli.get("/api/painel/falhas/sombra?mes=dezembro").status_code == 400
    # os insumos: o worker guarda o que entregou à montagem, e a rota entrega o gz
    assert cli.get("/api/painel/falhas/insumos?mes=2026-12").status_code == 404
    kw = dict(geracao={}, str_store={"2026-12-01": {}}, trk_store={}, book={}, abertos_antes=None,
              desconsideradas={"strings": {"a"}, "trackers": set()}, trk_semcom={"2026-12-01": {"x"}}, hist_2c=len,
              lido_2c={"2026-12-18": {}})
    assert app._falhas_insumos_guardar("2026-12", "2026-12-01", "2026-12-19", kw, forcar=True) is True
    info = cli.get("/api/painel/falhas/insumos?mes=2026-12&info=1").get_json()
    assert info["ok"] and info["bytes"] > 0
    r = cli.get("/api/painel/falhas/insumos?mes=2026-12")
    g = json.loads(gzip.decompress(r.data).decode("utf-8"))
    assert g["ini"] == "2026-12-01" and g["str_store"] == {"2026-12-01": {}} and g["lido_2c"] == {"2026-12-18": {}}
    assert g["desconsideradas"] == {"strings": ["a"], "trackers": []} and "hist_2c" not in g
