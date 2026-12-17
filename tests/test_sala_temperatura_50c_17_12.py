# -*- coding: utf-8 -*-
"""O alarme de temperatura da Sala de controle (17/12/2026).

Levi: "quero que fique mostrando o sensor de temperatura em tempo real. Caso chegue a 50 graus, manda um alarme, certo?
Manda notificação avisando"; do inversor e do módulo, "caso tenha"; confirmou os 50 °C sabendo que às 12:17 eram 121 das
172 usinas com a média dos inversores em 50 °C ou mais. Escolha dele: um aviso por usina por dia, na 1ª vez que um
inversor ou o módulo passa de 50 °C, no pop-up e no sino do Nexus.

Uma hora depois de subir (14:03 a 14:18, 23 avisos): "esse alarme de temperatura eu quero só para Alves Lima, tá? Pode tirar
de todas as outras usinas". O aviso passou a ser só das fontes de `TEMP_AVISO_FONTES`; a temperatura segue na tela de todas,
sem o vermelho, e os avisos já soltos das outras saem do arquivo.
"""
import json
from datetime import datetime
from pathlib import Path

import app
import sala_controle as S

RAIZ = Path(__file__).resolve().parent.parent
TPL = (RAIZ / "plataforma" / "templates" / "sala_controle.html").read_text(encoding="utf-8")
HOJE = "2026-12-17"
AGORA = datetime(2026, 12, 17, 12, 30)


def test_o_mais_quente_sem_a_leitura_podre_do_sensor():
    q = app._temp_mais_quente([("1.1", 48.2), ("1.2", 57.44), ("1.3", 6553.5), ("1.4", 0), ("1.5", None), ("1.6", 51)])
    assert q == {"temp_max": 57.4, "temp_max_inv": "1.2", "temp_n_aviso": 2}
    assert app._temp_mais_quente([("1.1", 0), ("1.2", 6553.5)]) == {}
    assert app.TEMP_AVISO_C == 50.0 and app.TEMP_ALERT == 65.0      # o status da usina segue nos 65 °C


def test_a_temperatura_do_modulo_de_hoje_agora_e_pico():
    t = app._temp_mod_do_dia([("2026-12-17 13:05:00", 58.0), ("2026-12-17 12:40:00", 61.5), ("2026-12-17 13:10:00", 0)])
    assert t == {"agora": 58.0, "pico": 61.5, "em": "13:05", "ts": "2026-12-17 13:05"}
    assert app._temp_mod_do_dia([("12:00", 40), ("12:15", 52)], hoje=HOJE)["ts"] == "2026-12-17 12:15"     # SCADA da Grid
    assert app._temp_mod_do_dia([(datetime(2026, 12, 17, 9, 0), 33.3)])["em"] == "09:00"                   # banco da Thopen
    assert app._temp_mod_do_dia([("2026-12-17 13:05:00", None)]) is None
    # o registro do day_meteo: tempMod/tempCell na API PV, TempMod no SCADA da Grid
    assert app._etm_temp_mod_cj({"tempMod": "47.5"}) == 47.5 and app._etm_temp_mod_cj({"TempMod": 50}) == 50.0
    assert app._etm_temp_mod_cj({"tempCell1": 44}) == 44.0 and app._etm_temp_mod_cj({"IrPOA": 900}) is None


def test_as_quentes_do_rollup_e_da_estacao_so_da_alves_lima(monkeypatch):
    AL = "Alves Lima"
    monkeypatch.setattr(app, "_macro_cache", {"ts": 1.0, "data": {"usinas": [
        {"usina": "Quente", "fonte": AL, "status": "ok", "temp_max": 55.0, "temp_max_inv": "Inversor 1.2", "temp_n_aviso": 3,
         "ultima_leitura": "2026-12-17 12:25:00"},
        {"usina": "Morna", "fonte": AL, "status": "ok", "temp_max": 49.9, "temp_max_inv": "1.1",
         "ultima_leitura": "2026-12-17 12:25:00"},
        {"usina": "Calada", "fonte": AL, "status": "sem_comm", "temp_max": 70.0, "ultima_leitura": "2026-12-17 09:00:00"},
        {"usina": "De ontem", "fonte": AL, "status": "ok", "temp_max": 60.0, "ultima_leitura": "2026-12-16 15:00:00"},
        # de outra fonte: quente, mas o alarme é só da Alves Lima (Levi, 17/12: "Pode tirar de todas as outras usinas")
        {"usina": "PEII", "fonte": "GreenYellow", "status": "ok", "temp_max": 83.2, "temp_max_inv": "Inversor 1.3",
         "ultima_leitura": "2026-12-17 12:25:00"},
    ]}})
    monkeypatch.setattr(app, "_alveslima_etm_analise_cache", {"ts": 1.0, "payload": {"rows": [
        {"usina": "Morna", "temp_mod": {"agora": 61.0, "pico": 62.0, "em": "12:20", "ts": "2026-12-17 12:20"}},
        {"usina": "Estação parada", "temp_mod": {"agora": 58.0, "pico": 58.0, "em": "10:00", "ts": "2026-12-17 10:00"}},
        {"usina": "Fora do rollup", "temp_mod": {"agora": 58.0, "pico": 58.0, "em": "12:20", "ts": "2026-12-17 12:20"}},
    ]}})
    # a estação das outras fontes não entra, mesmo quente
    monkeypatch.setattr(app, "_etm_analise_cache", {"ts": 1.0, "payload": {"rows": [
        {"usina": "PEII", "temp_mod": {"agora": 70.0, "pico": 70.0, "em": "12:20", "ts": "2026-12-17 12:20"}}]}})
    q = app._sala_quentes(AGORA)
    assert q == {"Quente": {"inv": "Inversor 1.2", "c": 55.0, "n": 3}, "Morna": {"mod": 61.0}}
    assert app.TEMP_AVISO_FONTES == ("Alves Lima",) and app._SALA_TEMP_ETM == (("_alveslima_etm_analise_cache",),)


def test_os_avisos_de_temperatura_das_outras_usinas_saem_do_arquivo(tmp_path):
    av = S.Avisos(str(tmp_path / "sala_avisos.json"))
    av.da_temperatura({}, HOJE, AGORA)                                             # semeia
    av.da_temperatura({"PEII": {"c": 83.2}, "Morada Nova": {"c": 62.4}, "Irece 2": {"mod": 56.0}}, HOJE, AGORA)
    assert len(av.depois_de(None)["avisos"]) == 3
    assert av.so_temperatura_de({"Morada Nova"}) == 2
    assert [a["usina"] for a in av.depois_de(None)["avisos"]] == ["Morada Nova"]
    d = json.loads((tmp_path / "sala_avisos.json").read_text(encoding="utf-8"))
    assert d["quente"]["usinas"] == ["Morada Nova"] and d["seq"] == 3              # a conta não volta: o Nexus segue dela
    assert av.so_temperatura_de({"Morada Nova"}) == 0                              # nada a tirar: não grava


def test_um_aviso_por_usina_por_dia_e_a_primeira_vez_so_semeia(tmp_path):
    av = S.Avisos(str(tmp_path / "sala_avisos.json"))
    assert av.da_temperatura({"A": {"inv": "1.1", "c": 55.0}}, HOJE, AGORA) == 0          # o dia da subida: só semeia
    assert av.depois_de(None)["avisos"] == []
    assert av.da_temperatura({"A": {"inv": "1.1", "c": 58.0}, "B": {"mod": 61.0}}, HOJE, AGORA) == 1
    a = av.depois_de(None)["avisos"]
    assert [(x["tipo"], x["usina"], x["temp"], x["inv"]) for x in a] == [("temperatura", "B", {"mod": 61.0}, [])]
    assert av.da_temperatura({"A": {}, "B": {"mod": 63.0}}, HOJE, AGORA) == 0                # uma vez por dia
    # no dia seguinte a mesma usina avisa de novo, com o inversor citado (o link abre a Sala nele)
    amanha = datetime(2026, 12, 18, 11, 0)
    assert av.da_temperatura({"A": {"inv": "Inversor 2.1", "c": 52.0, "n": 1}}, "2026-12-18", amanha) == 1
    x = av.depois_de(None)["avisos"][-1]
    assert x["usina"] == "A" and x["inv"] == ["Inversor 2.1"] and x["temp"] == {"inv": "Inversor 2.1", "c": 52.0, "n": 1}
    assert x["trackers"] == [] and x["strings"] == [] and x["trk"] == []


def test_a_comparacao_do_pacote_nao_apaga_a_memoria_da_temperatura(tmp_path):
    av = S.Avisos(str(tmp_path / "sala_avisos.json"))
    av.da_temperatura({"A": {"c": 55.0}}, HOJE, AGORA)
    av.atualizar({}, HOJE, ["2026-12", 1.0], AGORA)
    d = json.loads((tmp_path / "sala_avisos.json").read_text(encoding="utf-8"))
    assert d["quente"] == {"dia": HOJE, "usinas": ["A"]}
    assert av.da_temperatura({"A": {"c": 56.0}}, HOJE, AGORA) == 0


def test_a_rota_entrega_as_quentes_sem_esperar_fonte(monkeypatch, tmp_path):
    monkeypatch.setattr(app, "_SALA_AVISOS", S.Avisos(str(tmp_path / "sala_avisos.json")))
    monkeypatch.setattr(app, "_sala_temp_visto", {"dia": None, "usinas": frozenset()})
    monkeypatch.setattr(app, "_sala_temp_limpo", [True])
    monkeypatch.setattr(app, "_macro_cache", {"ts": 0.0, "data": None})
    app._sala_avisos_temperatura()                                  # sem o rollup montado: espera, não semeia vazio
    assert not (tmp_path / "sala_avisos.json").exists()
    chamadas = []
    monkeypatch.setattr(app, "_macro_cache", {"ts": 1.0, "data": {"usinas": []}})
    monkeypatch.setattr(app, "_sala_quentes", lambda agora=None: chamadas.append(1) or {"A": {"c": 51.0}})
    app._sala_avisos_temperatura()
    app._sala_avisos_temperatura()                                  # a mesma lista do dia não grava de novo
    d = json.loads((tmp_path / "sala_avisos.json").read_text(encoding="utf-8"))
    assert d["quente"]["usinas"] == ["A"] and len(chamadas) == 2
    src = Path(app.__file__).read_text(encoding="utf-8-sig")
    rota = src[src.index("def api_sala_avisos():"):src.index("d = _SALA_AVISOS.depois_de(")]
    assert "_sala_avisos_temperatura()" in rota


def test_a_rota_tira_uma_vez_os_avisos_das_outras_fontes(monkeypatch, tmp_path):
    av = S.Avisos(str(tmp_path / "sala_avisos.json"))
    av.da_temperatura({}, HOJE, AGORA)
    av.da_temperatura({"PEII": {"c": 83.2}, "Morada Nova": {"c": 62.4}}, HOJE, AGORA)
    monkeypatch.setattr(app, "_SALA_AVISOS", av)
    monkeypatch.setattr(app, "_sala_temp_visto", {"dia": None, "usinas": frozenset()})
    monkeypatch.setattr(app, "_sala_temp_limpo", [False])
    monkeypatch.setattr(app, "_sala_quentes", lambda agora=None: {})
    monkeypatch.setattr(app, "_macro_cache", {"ts": 1.0, "data": {"usinas": [
        {"usina": "Morada Nova", "fonte": "Alves Lima"}, {"usina": "PEII", "fonte": "GreenYellow"}]}})
    app._sala_avisos_temperatura()
    assert [a["usina"] for a in av.depois_de(None)["avisos"]] == ["Morada Nova"] and app._sala_temp_limpo == [True]


def test_a_sala_mostra_a_temperatura_do_inversor_e_do_modulo():
    assert 'const TEMP_AVISO = 50, TEMP_ALARME_G = ["alveslima"], tempOk = t => typeof t === "number" && t > 0 && t <= 100;' in TPL
    assert "t >= TEMP_AVISO && TEMP_ALARME_G.includes(g)" in TPL                   # o vermelho só onde sai o aviso
    assert '<span>${tempCel(i.temp, u.g)}</span>' in TPL and ">Temp.</span>" in TPL
    assert "<b>${tempCel(e.tm.agora, u.g)}</b>" in TPL
    assert "grid-template-columns:24px minmax(150px,1.3fr) 84px 96px 62px 104px" in TPL     # a coluna nova na grade
    assert "tm: r.temp_mod || null" in TPL and "Temperatura do módulo" in TPL


def test_as_fontes_mandam_o_inversor_mais_quente_e_o_modulo():
    src = Path(app.__file__).read_text(encoding="utf-8-sig")
    assert src.count("_temp_mais_quente(temps_inv)") == 3              # API PV, SunOp e SCADA da Grid
    assert '"temp_max": r.get("temp_max"), "temp_max_inv": r.get("temp_max_inv")' in src    # o rollup leva
    assert "(w.json_data->>'module_temperature')::float" in src[src.index("def _build_pg_analise_payload"):]
    assert '"temp_mod": _temp_mod_do_dia(tmod_serie)' in src and '"temp_mod": _temp_mod_do_dia(p["tm"])' in src
    assert '"temp_mod": _temp_mod_do_dia(est.get("temp_modulo"))' in src
