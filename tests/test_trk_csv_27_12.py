# -*- coding: utf-8 -*-
"""O "Baixar CSV" do gráfico dos trackers em toda fonte que tem o gráfico (27/12/2026). O botão monta `<rota da fonte>/<usina>/chart.csv`,
e a rota não existia na GreenYellow, na Apolo e na 2C: o clique dava 404. O arquivo é o dado cru do período De/Até, no mesmo formato
longo das outras fontes, sem o corte de pontos do desenho; o ângulo fora de ±90° é leitura que não veio e não entra."""
import csv
import io
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

import pytest

import app
import leitura_nexus
import scadagridco as sg

SALA = (Path(__file__).resolve().parent.parent / "plataforma" / "templates" / "sala_controle.html").read_text(encoding="utf-8")
LIXO = -1.9e43


@pytest.fixture
def cli(monkeypatch):
    monkeypatch.setattr(app, "DASH_PASSWORD", "")
    monkeypatch.setattr(app, "_2c_trk_api_memo", {})
    monkeypatch.setattr(sg, "hoje", lambda: "2026-12-27")             # a janela de 45 dias não vence com o tempo
    for f in ("greenyellow", "apolo"):
        monkeypatch.setitem(sg.EXTRAS, f, [{"id": "usina_prova", "usina": "Usina de prova", "inversores": {}}])
    return app.app.test_client()


def _linhas(r):
    assert r.status_code == 200 and r.mimetype == "text/csv"
    cab, *lin = csv.reader(io.StringIO(r.get_data(as_text=True)))
    assert cab == ["tracker", "hora", "angulo"]
    return lin


def test_toda_fonte_com_o_grafico_de_trackers_tem_o_csv_e_quem_ve_o_grafico_baixa():
    ept = json.loads(re.sub(r"(\w+):", r'"\1":', re.search(r"const EPT = (\{.*?\});", SALA).group(1)).replace('""', '"'))
    assert {"greenyellow", "apolo", "owen"} <= set(ept)
    rotas, gestor = app.app.url_map.bind("x"), lambda c: leitura_nexus.permitido_gestor("GET", c)
    for fonte, base in ept.items():
        assert rotas.match(base + "/1/chart") and rotas.match(base + "/1/chart.csv")              # NotFound = o 404 do botão
        assert gestor(base + "/1/chart.csv") == gestor(base + "/1/chart")                         # o detalhe da API PV é negado aos dois
        assert gestor(base + "/1/chart.csv") or fonte not in ("greenyellow", "apolo", "owen")


@pytest.mark.parametrize("fonte", ["greenyellow", "apolo"])
def test_o_csv_do_supervisorio_e_o_periodo_inteiro_sem_o_corte_do_desenho(cli, monkeypatch, fonte):
    pedidos = []

    def dia(f, cfg, d):
        pedidos.append((f, cfg["id"], d))
        t0 = datetime.strptime(d, "%Y-%m-%d") + timedelta(hours=7)
        pts = [(t0 + timedelta(minutes=k), -50 + k / 10) for k in range(500)]
        return {"t10": {"atual": [(t0, 1.234)], "alvo": []}, "t2": {"atual": pts[:3] + [(t0 + timedelta(minutes=3), LIXO)] + pts[4:], "alvo": [(t0, 12.5), (t0, 655.35)]}}, {}
    monkeypatch.setattr(app, "_sg_trk_curvas_dia", dia)
    r = cli.get(f"/api/{fonte}/trackers/usina_prova/chart.csv?ini=2026-12-22&fim=2026-12-23")
    lin = _linhas(r)
    assert pedidos == [(fonte, "usina_prova", "2026-12-22"), (fonte, "usina_prova", "2026-12-23")]
    assert [n for n in dict.fromkeys(x[0] for x in lin)] == ["t2", "t10", "Alvo (referência)"]
    t2 = [x for x in lin if x[0] == "t2"]
    assert len(t2) == 2 * 499 and t2[0] == ["t2", "2026-12-22 07:00:00", "-50.0"] and t2[-1] == ["t2", "2026-12-23 15:19:00", "-0.1"]
    assert [x for x in lin if x[0] == "t10"] == [["t10", "2026-12-22 07:00:00", "1.23"], ["t10", "2026-12-23 07:00:00", "1.23"]]
    assert lin[-2:] == [["Alvo (referência)", "2026-12-22 07:00:00", "12.5"], ["Alvo (referência)", "2026-12-23 07:00:00", "12.5"]]
    assert r.headers["Content-Disposition"] == f'attachment; filename="trackers_{fonte}_usina_prova_2026-12-22_a_2026-12-23.csv"'


def test_usina_desconhecida_e_supervisorio_fora_nao_viram_arquivo_vazio(cli, monkeypatch):
    assert cli.get("/api/apolo/trackers/outra/chart.csv").status_code == 404

    def cai(*a):
        raise sg.SemAcesso("o supervisório não respondeu")
    monkeypatch.setattr(app, "_sg_trk_curvas_dia", cai)
    r = cli.get("/api/apolo/trackers/usina_prova/chart.csv?ini=2026-12-23&fim=2026-12-23")
    assert r.status_code == 503 and r.get_json()["error"] == "o supervisório não respondeu"


def test_o_csv_da_2c_sai_pelo_codigo_e_pelo_id_da_api_pv(cli, monkeypatch):
    def dia(pid, data_br, fetch=True):
        h = data_br[6:] + "-" + data_br[3:5] + "-" + data_br[:2]
        return {"curva": {"TRK2": [{"x": h + " 10:00:00", "y": -7.0}], "TRK1": [{"x": h + " 10:00:00", "y": 10.129}, {"x": h + " 10:05:00", "y": 172.0}]},
                "alvo": {"TRK1": [{"x": h + " 10:00:00", "y": 11.0}]}, "ultima": {}, "ultima_ts": None}
    monkeypatch.setattr(app, "_pv_trk_dia", dia)
    r = cli.get("/api/owen/trackers/STL/chart.csv?ini=2026-10-01&fim=2026-10-02")
    assert _linhas(r) == [["Tracker 1.1", "2026-10-01 10:00:00", "10.13"], ["Tracker 1.1", "2026-10-02 10:00:00", "10.13"],
                          ["Tracker 1.2", "2026-10-01 10:00:00", "-7.0"], ["Tracker 1.2", "2026-10-02 10:00:00", "-7.0"],
                          ["Alvo (referência)", "2026-10-01 10:00:00", "11.0"], ["Alvo (referência)", "2026-10-02 10:00:00", "11.0"]]
    assert 'filename="trackers_2c_STL_2026-10-01_a_2026-10-02.csv"' in r.headers["Content-Disposition"]
    # a mesma usina pelo id da API PV (o que a Sala usa na maior parte da 2C): o CSV da API PV, com os nomes dela
    monkeypatch.setitem(app.PV_FONTES, "2capi", {101})
    monkeypatch.setattr(app, "_pv_trk_grafico", lambda pid, data_br: dia(pid, data_br)["curva"])
    lin = _linhas(cli.get("/api/owen/trackers/101/chart.csv?ini=2026-10-01&fim=2026-10-02"))
    assert [x[0] + " " + x[2] for x in lin] == ["TRK1 10.13", "TRK1 10.13", "TRK2 -7.0", "TRK2 -7.0"]
