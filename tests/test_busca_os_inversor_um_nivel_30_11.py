# -*- coding: utf-8 -*-
"""A busca de OS do "Vincular OS" casa o inversor de um nível da fonte com o "1.N" do Fracttal (30/11/2026, Levi: "faz a
busca de OS do Fracttal casar o inversor 1.x"). A Aparecida 3 é "Inversor 3" na plataforma e APR300-INVR1.3 no Fracttal;
a busca pedia APR300-INVR3, que não existe."""
import app
from test_falhas_vincular_os import _busca, _w, fr  # noqa: F401  (o dublê do Fracttal)

W19895 = _w("19895", "[Inversor 1.3] - Recomposição de String", 1, "2026-11-18T14:00:00+00:00", "2026-11-18T12:00:00+00:00",
            task_note="String ST 28 com corrente nula")


def test_o_inversor_de_um_nivel_acha_o_ativo_1_ponto_n(fr, monkeypatch):
    monkeypatch.setattr(app, "USINA_COD", dict(app.USINA_COD, **{"aparecida 3": "APR300"}))
    fr.ativos["APR300-INVR1.3"] = 505
    fr.wos[505] = [W19895]
    j = _busca(app.app.test_client(), tipo="strings", fonte="pg", plant_id="298", usina="Aparecida 3",
               inversor="Inversor 3", desde="2026-11-17").get_json()
    assert j["ok"] and j["ativo"]["code"].endswith("APR300-INVR1.3")
    assert [o["folio"] for o in j["os"]] == ["19895"] and j["os"][0]["strings"] == [28]


def test_sem_o_1_ponto_n_o_motivo_diz_as_duas_tentativas(fr, monkeypatch):
    monkeypatch.setattr(app, "USINA_COD", dict(app.USINA_COD, **{"aparecida 3": "APR300"}))
    j = _busca(app.app.test_client(), tipo="strings", fonte="pg", plant_id="298", usina="Aparecida 3",
               inversor="Inversor 8").get_json()
    assert j["ativo"] is None and "APR300-INVR8" in j["motivo"] and "APR300-INVR1.8" in j["motivo"]


def test_o_inversor_de_dois_niveis_nao_muda(fr):
    j = _busca(app.app.test_client(), tipo="strings", fonte="pv", plant_id="18747508", usina="Guatambu",
               inversor="Inversor 1.2", desde="2026-10-01").get_json()
    assert j["ativo"]["code"] == "THPN-GTB100-INVR1.2"


def test_a_reserva_do_indice_tambem_casa_o_1_ponto_n(fr, monkeypatch):
    monkeypatch.setattr(app, "USINA_COD", dict(app.USINA_COD, **{"aparecida 3": "APR300"}))
    monkeypatch.setattr(app, "_frac_disp_dados", lambda: {"ts": 0, "os_string": [
        {"os": "19895", "cb": "APR300", "inv": "1.3", "status": "Em andamento", "evento": "2026-11-18", "cit": [28],
         "code": "APR300-INVR1.3", "prefixo": ""}]})
    res = app._falhas_os_reserva({"cb": "APR300", "n": "3", "code": "APR300-INVR3", "pref": "THPN", "dois": False}, None)
    assert res and [o["folio"] for o in res["os"]] == ["19895"]
