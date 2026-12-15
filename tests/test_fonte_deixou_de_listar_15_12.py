# -*- coding: utf-8 -*-
"""A usina que a fonte deixou de listar não some da tela (15/12/2026).

Ana Barros, 15/12/2026, 10:09, na Sala de controle: "tem algumas usinas que não tem aparecido para mim [...] Segredo e
Pharmas são casos". A conta principal da API PV deixou de devolver 17 plantas no /plants em 11/12 (última leitura 17:20):
Segredo 1.1 a 1.5, Pharmas 2, 3 e 4, Sarandi 1 e 2, Santo Antônio da Platina 1 e 2, Cipó-Guaçu 1 a 3, Alvares Machado e
Santo Anastácio, todas "incluídas" nas Fontes do tempo real. A lista de coleta é a do /plants: quem saía dela saía da
tabela, da Entrada, da Sala, do Painel e da ronda, sem linha e sem aviso, e ficou assim 4 dias. Levi: "Sim, pode fazer"
(a usina segue na tela como sem comunicação, com o motivo, e sai um aviso no sino).
"""
import time
from datetime import datetime

import pytest

import cobertura as cb
import sala_controle as S

Q1 = "2026-10-11T12:00:00Z"
AGORA = datetime(2026, 12, 15, 11, 0)
PV = "Thopen · API PV"


# ── a regra pura ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_sumida_e_a_incluida_que_a_lista_de_agora_nao_trouxe():
    estado = cb.vigente(cb.semente("pv", ["11", "12", "13"], ["11", "12"], Q1) + cb.semente("semp", ["7"], ["7"], Q1))
    assert cb.sumidas("pv", [11, 13], estado) == ["12"]             # a 13 está excluída: não é sumiço
    assert cb.sumidas("pv", [11, 12, 13], estado) == []
    assert cb.sumidas("semp", [], estado) == ["7"]                   # cada fonte com as suas
    assert cb.sumidas("pv", [11], {}) == []                          # sem decisão nada se afirma


def test_o_inventario_guarda_o_nome_de_quem_saiu_e_esquece_quem_voltou(tmp_path):
    inv = cb.Inventario(str(tmp_path / "inv.json"))
    inv.registrar("pv", [(1, "Segredo 1.1 (643)"), (2, "Pharma 3")])
    inv.registrar("pv", [(2, "Pharma 3")])                           # a 1 saiu da conta
    assert sorted(inv.ler()["fontes"]["pv"]) == ["2"]               # a lista da fonte segue sendo a de agora
    s = inv.saiu("pv")
    assert list(s) == ["1"] and s["1"]["nome"] == "Segredo 1.1 (643)" and s["1"]["saiu_em"] and s["1"]["visto_em"]
    inv.registrar("pv", [(1, "Segredo 1.1 (643)"), (2, "Pharma 3")])   # voltou
    assert inv.saiu("pv") == {} and inv.saiu("semp") == {}


def _ent(usinas, fonte_id="thopen-pv", cliente="Thopen", fonte="API PV"):
    return {"grupos": [{"cliente": cliente, "fonte": fonte, "fonte_id": fonte_id, "usinas": usinas}]}


def test_a_entrada_diz_quem_a_fonte_deixou_de_listar_planta_por_planta():
    ent = _ent([{"usina": "Segredo", "plant_id": 1, "fora_da_fonte": True,
                 "partes": [{"plant_id": 1, "nome": "Segredo 1.1", "fora_da_fonte": True},
                            {"plant_id": 2, "nome": "Segredo 1.2", "fora_da_fonte": False}]},
                {"usina": "Pharma 3", "plant_id": 3, "fora_da_fonte": True},
                {"usina": "Altair", "plant_id": 4}])
    fora, presentes = S.fora_da_fonte_da_entrada(ent)
    assert fora == {"thopen-pv|1": {"usina": "Segredo 1.1", "fonte": PV}, "thopen-pv|3": {"usina": "Pharma 3", "fonte": PV}}
    assert presentes == {"thopen-pv|2", "thopen-pv|4"}
    assert S.fora_da_fonte_da_entrada(None) == ({}, set())
    # o cliente que tem o nome da fonte não se repete
    assert S.fora_da_fonte_da_entrada(_ent([{"usina": "Tucano 1", "plant_id": 9, "fora_da_fonte": True}], "semp", "SEMP",
                                           "SEMP"))[0] == {"semp|9": {"usina": "Tucano 1", "fonte": "SEMP"}}


def test_o_aviso_da_fonte_sai_um_por_fonte_e_nao_repete(tmp_path):
    av = S.Avisos(str(tmp_path / "avisos.json"))
    fora = {"thopen-pv|1": {"usina": "Segredo 1.2", "fonte": PV}, "thopen-pv|2": {"usina": "Segredo 1.1", "fonte": PV},
            "semp|9": {"usina": "Tucano 1", "fonte": "SEMP"}}
    assert av.da_fonte(fora, set(), AGORA) == 2                      # um aviso por fonte, não um por usina
    a, b = av.depois_de(None)["avisos"]
    assert (a["tipo"], a["fonte"], a["usinas"], a["usina"]) == ("fonte", "SEMP", ["Tucano 1"], "Tucano 1")
    assert (b["tipo"], b["fonte"], b["usinas"], b["usina"]) == ("fonte", PV, ["Segredo 1.1", "Segredo 1.2"], "Segredo 1.1")
    assert b["em"] == "2026-12-15 11:00" and b["trackers"] == [] and b["strings"] == [] and b["id"] == a["id"] + 1
    assert av.da_fonte(fora, set(), AGORA) == 0                      # a mesma leitura não avisa de novo
    # logo depois de um reinício a Entrada vem sem a usina: ela não "voltou", e não avisa de novo quando reaparece
    assert av.da_fonte({}, set(), AGORA) == 0 and av.da_fonte(fora, set(), AGORA) == 0
    # a comparação do pacote de falhas (o aviso de tracker e de string) não apaga essa memória
    av.atualizar({}, "2026-12-15", ["2026-12", 1.0], AGORA)
    assert av.da_fonte(fora, set(), AGORA) == 0
    # voltou a ser listada: esquece; saiu de novo: avisa de novo, só ela
    resto = {k: v for k, v in fora.items() if k != "thopen-pv|1"}
    assert av.da_fonte(resto, {"thopen-pv|1"}, AGORA) == 0
    assert av.da_fonte(fora, set(), AGORA) == 1
    assert av.depois_de(None)["avisos"][-1]["usinas"] == ["Segredo 1.2"]


# ── a ligação com o app ──────────────────────────────────────────────────────────────────────────────────────────────
import app  # noqa: E402
from test_cobertura_tempo_real import ligado  # noqa: E402,F401  (o filtro ligado, com o banco de mentira)

BOA = {"usina": "Altair 1", "plant_id": 11, "qtd_inversores": 2, "strings_ativas": 20, "str_esp": 20, "diferenca": 0,
       "temp_media": 30.0, "ultima_leitura": "2026-12-15 10:55:00", "sem_dados": False, "falha_comunicacao": False}
VELHA = {"usina": "Altair 2", "plant_id": 12, "qtd_inversores": 2, "strings_ativas": 18, "str_esp": 20, "diferenca": -2,
         "temp_media": 31.0, "ultima_leitura": "2026-12-11 17:20:00", "sem_dados": False, "falha_comunicacao": False}


@pytest.fixture
def sem_a_12(ligado, monkeypatch):
    """A tela mandou incluir a 11 e a 12 e excluir a 13; a lista de agora da API PV veio sem a 12."""
    ligado.linhas = cb.semente("pv", ["11", "12", "13"], ["11", "12"], Q1)
    app._COB_INV.registrar("pv", [(11, "Altair 1"), (12, "Altair 2"), (13, "Sem Full OM")])
    lista = [{"id": 11, "nome": "Altair 1"}, {"id": 13, "nome": "Sem Full OM"}]
    monkeypatch.setattr(app, "_plants_cache", {"data": lista, "ts": time.time()})
    monkeypatch.setattr(app, "_last_known", {})
    app._pv_plantas_da_fonte(lista, None)                            # a volta da tabela: registra o inventário
    monkeypatch.setattr(app, "fetch_all", lambda fonte=None: [dict(BOA)])
    return ligado


def test_a_tabela_guarda_a_linha_da_usina_que_a_fonte_deixou_de_listar(sem_a_12, monkeypatch):
    monkeypatch.setattr(app, "_last_known", {12: dict(VELHA)})
    p = app._build_data_payload()
    assert sorted(r["plant_id"] for r in p["rows"]) == [11, 12]     # a 13 (excluída) não volta
    r = next(r for r in p["rows"] if r["plant_id"] == 12)
    # a última leitura que chegou, marcada: histórica, sem comunicação e fora da lista da fonte
    assert r["fora_da_fonte"] is True and r["dado_historico"] is True and r["falha_comunicacao"] is True
    assert (r["usina"], r["ultima_leitura"], r["strings_ativas"]) == ("Altair 2", "2026-12-11 17:20:00", 18)
    assert p["summary"]["alertas_comm"] == 1 and p["summary"]["total_strings"] == 20     # fora das somas
    assert "fora_da_fonte" not in next(r for r in p["rows"] if r["plant_id"] == 11)
    assert "fora_da_fonte" not in app._last_known[12]               # a marca é da volta, não da leitura guardada


def test_sem_leitura_guardada_a_linha_sai_com_o_nome_do_inventario(sem_a_12):
    r = next(r for r in app._build_data_payload()["rows"] if r["plant_id"] == 12)
    assert r["usina"] == "Altair 2" and r["sem_dados"] is True and r["fora_da_fonte"] is True
    assert r["strings_ativas"] is None and r["ultima_leitura"] is None


def test_sem_lista_de_usinas_ou_sem_decisoes_nada_se_afirma(sem_a_12, monkeypatch):
    monkeypatch.setattr(app, "_plants_cache", {"data": None, "ts": 0.0})
    assert app._pv_fora_da_lista(None) == []
    monkeypatch.setattr(app, "_plants_cache", {"data": [{"id": 11, "nome": "Altair 1"}], "ts": time.time()})
    assert [pid for pid, _n in app._pv_fora_da_lista(None)] == [12]
    monkeypatch.setattr(app, "COBERTURA_LIGADA", False)
    assert app._pv_fora_da_lista(None) == []


def test_a_causa_diz_que_a_fonte_deixou_de_listar_e_a_entrada_leva_a_marca():
    r = dict(VELHA, dado_historico=True, falha_comunicacao=True, fora_da_fonte=True)
    it = app._macro_item("API PV", r)
    assert it["status"] == "sem_comm" and it["fora_da_fonte"] is True
    assert it["causa"] == "A API PV deixou de listar esta usina · última leitura em 11/12 17:20"
    # sem leitura guardada, o motivo sem a data
    it = app._macro_item("API PV", {"usina": "Altair 2", "plant_id": 12, "sem_dados": True, "falha_comunicacao": True,
                                    "fora_da_fonte": True, "ultima_leitura": None})
    assert it["status"] == "sem_comm" and it["causa"] == "A API PV deixou de listar esta usina"
    # a linha comum sem comunicação segue como era
    it = app._macro_item("API PV", dict(VELHA, dado_historico=True, falha_comunicacao=True))
    assert it["causa"] == "Sem comunicação" and it["fora_da_fonte"] is False


def test_a_planta_de_uma_usina_agrupada_leva_a_marca_dela():
    a = dict(app._macro_item("API PV", dict(VELHA, usina="Segredo 1.1", plant_id=1, dado_historico=True,
                                            falha_comunicacao=True, fora_da_fonte=True)), usina_fonte="Segredo 1.1")
    b = dict(app._macro_item("API PV", dict(BOA, usina="Segredo 1.2", plant_id=2)), usina_fonte="Segredo 1.2")
    item = dict(a)
    app._somar_partes_da_usina(item, [a, b])
    assert [(p["plant_id"], p["fora_da_fonte"]) for p in item["partes"]] == [(1, True), (2, False)]
    partes = app._entrada_partes(dict(item, fonte="API PV", usina="Segredo"), "thopen-pv", {}, set())
    assert [(p["plant_id"], p["fora_da_fonte"]) for p in partes] == [(1, True), (2, False)]
    assert partes[0]["causa"].startswith("A API PV deixou de listar esta usina")


def test_abrir_a_usina_que_a_fonte_nao_lista_nao_gasta_chamada_na_api_pv(monkeypatch):
    monkeypatch.setitem(app._cache, "payload", {"rows": [dict(VELHA, fora_da_fonte=True), dict(BOA)]})
    monkeypatch.setattr(app, "_pv_det_da_tabela", lambda pid: None)

    def _nao(*a, **k):
        raise AssertionError("foi à API PV por uma usina que ela não lista")
    monkeypatch.setattr(app, "_pv_plant_inversores", _nao)
    with app.app.test_request_context("/api/plant/12?tabela=1"):
        resp, cod = app.api_plant_detail(12)
    j = resp.get_json()
    assert cod == 409 and j["error"] == "fora_da_fonte" and "deixou de listar" in j["motivo"]
    assert app._pv_fora_da_fonte(12) is True and app._pv_fora_da_fonte(11) is False and app._pv_fora_da_fonte(99) is False


def test_o_aviso_sai_da_entrada_uma_vez(monkeypatch, tmp_path):
    monkeypatch.setattr(app, "_SALA_AVISOS", S.Avisos(str(tmp_path / "avisos.json")))
    monkeypatch.setattr(app, "_sala_fonte_vista", {"ent": None})
    ent = {"grupos": [{"cliente": "Thopen", "fonte": "API PV", "fonte_id": "thopen-pv", "usinas": [
        {"usina": "Pharma 3", "plant_id": 3, "fora_da_fonte": True}, {"usina": "Pharma 4", "plant_id": 4, "fora_da_fonte": True},
        {"usina": "Altair", "plant_id": 5, "fora_da_fonte": False}]}]}
    monkeypatch.setitem(app._ENTRADA_TR_CACHE, "data", ent)
    app._sala_avisos_da_fonte()
    app._sala_avisos_da_fonte()                                      # a mesma Entrada não é comparada de novo
    monkeypatch.setitem(app._ENTRADA_TR_CACHE, "data", dict(ent))    # outra montagem, as mesmas usinas
    app._sala_avisos_da_fonte()
    avs = app._SALA_AVISOS.depois_de(None)["avisos"]
    assert [(a["tipo"], a["fonte"], a["usinas"]) for a in avs] == [("fonte", PV, ["Pharma 3", "Pharma 4"])]
