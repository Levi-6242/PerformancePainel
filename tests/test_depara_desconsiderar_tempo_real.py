"""O "desconsiderar o equipamento" do de-para vale no tempo real e no editor que o Nexus lê (10/12/2026).

Levi, com os prints de uma usina da API PV: "Quando tiver inversores sem par deve ter a opção de ignorar" e "Inversor 3.4
tem dois na fonte porém eu não consigo escolher qual eu quero visualizar, acaba ficando ligado em dois". A fonte lista o
inversor SUBSTITUÍDO (o nº de série com "@") ao lado do novo, com o mesmo nome, e os dois ligavam pelo nome. O
desconsiderado (10/11/2026) era só da tela Modo de-para; agora, na conta principal da API PV, ele sai das leituras do
tempo real e do drill, e o editor diz `desconsiderado`, `substituido` e `desconsidera`. Junto: sem a leitura de hoje, o
editor listava as CAIXAS DE JUNÇÃO (COMBINER, sem nome) como "id 753 (sem nome na fonte)"; com o tipo na mão, só INVERTER.

A API PV nunca é chamada (o conftest recusa): as leituras e os dispositivos são dublados."""
import json

import pytest

import app
from test_depara_editor_rapido import PID, _editor_rapido
from test_depara_equipamentos import ligado  # noqa: F401  (fixture)
from test_porta_nexus import _sem_rede, cli, entrar_com_senha  # noqa: F401  (fixtures da porta)


@pytest.fixture
def estado(monkeypatch, tmp_path):
    """O ufv_state.json num arquivo do teste; `gravar({chave: {...}})` põe os desconsiderados."""
    caminho = tmp_path / "ufv_state.json"
    monkeypatch.setattr(app, "STATE_PATH", str(caminho))
    monkeypatch.setattr(app, "_DP_DESC_MEMO", {"mtime": None, "itens": {}, "lido": 0.0})

    def gravar(desc):
        caminho.write_text(json.dumps({"depara_desconsiderados": desc}), encoding="utf-8")
        app._DP_DESC_MEMO["lido"] = 0.0
    gravar({})
    return gravar


def test_so_a_conta_principal_da_api_pv_e_desta_usina(estado):
    estado({f"pv|{PID}|502": {}, f"pv|{PID}|x": {}, f"semp|{PID}|503": {}, "pv|999|504": {}})
    assert app._dp_desc_ids(PID) == {502} and app._dp_desc_ids(str(PID)) == {502}
    recs = [{"idefinversor": 501, "pac": 1}, {"idefinversor": 502, "pac": 2}, "lixo"]
    assert app._pv_sem_desconsiderados(PID, recs) == [{"idefinversor": 501, "pac": 1}, "lixo"]
    erro = {"error": "cota"}
    assert app._pv_sem_desconsiderados(PID, erro) is erro                     # o erro da API sobe como veio


def test_a_leitura_do_dia_sai_sem_o_desconsiderado(estado, monkeypatch):
    estado({f"pv|{PID}|502": {}})
    recs = [{"idefinversor": 501}, {"idefinversor": 502}]

    class Http:
        def post(self, url, **k):
            class R:
                @staticmethod
                def json():
                    return list(recs)
            return R()
    monkeypatch.setattr(app, "_pv_scada_dia", lambda pid: None)
    monkeypatch.setattr(app, "_http", lambda: Http())
    out, fonte = app._pv_dia_do_inversor(PID, "tok", 5)
    assert fonte == "API PV" and out == [{"idefinversor": 501}]
    monkeypatch.setattr(app, "_pv_scada_dia", lambda pid: list(recs))
    assert app._pv_dia_do_inversor(PID, "tok", 5) == ([{"idefinversor": 501}], "scadaGridco")


def test_a_rota_zera_a_memoria_e_o_desconsiderado_vale_na_hora(cli, ligado, estado, monkeypatch):  # noqa: F811
    entrar_com_senha(cli)
    assert app._dp_desc_ids(PID) == set()                     # lido agora: a memória vale 10 s
    r = cli.post("/api/admin/de-para/desconsiderar", json={"fonte": "pv", "plant_id": str(PID), "inv_id": "502",
                                                            "nome_api": "INV-02", "desconsiderar": True})
    assert r.status_code == 200 and r.get_json()["ok"]
    assert app._dp_desc_ids(PID) == {502}
    cli.post("/api/admin/de-para/desconsiderar", json={"fonte": "pv", "plant_id": str(PID), "inv_id": "502",
                                                       "desconsiderar": False})
    assert app._dp_desc_ids(PID) == set()


def test_o_editor_marca_o_desconsiderado_e_o_substituido(cli, ligado, estado, monkeypatch):  # noqa: F811
    entrar_com_senha(cli)
    _editor_rapido(monkeypatch, ids=(501,))                   # o 502 não manda mais leitura (saiu das leituras)
    monkeypatch.setattr(app, "_pv_devs_cache", {PID: {"ts": 0.0, "devs": [
        {"device_id": 501, "device_name": "Inversor 1.1", "device_type": "INVERTER", "device_esn": "T2421604883"},
        {"device_id": 502, "device_name": "Inversor 1.1", "device_type": "INVERTER", "device_esn": "A2342902158@1787587001"}]}})
    estado({f"pv|{PID}|502": {"nome_api": "Inversor 1.1"}})
    d = cli.get(f"/api/admin/de-para/usina?fonte=pv&id={PID}").get_json()
    por = {x["id"]: x for x in d["inversores"]}
    assert d["desconsidera"] is True and set(por) == {"501", "502"}
    assert por["502"]["desconsiderado"] and por["502"]["substituido"] and not por["502"]["na_fonte_hoje"]
    assert not por["501"]["desconsiderado"] and not por["501"]["substituido"]


def test_sem_a_leitura_de_hoje_o_editor_lista_so_os_inversores_e_nao_as_caixas_de_juncao(cli, ligado, estado, monkeypatch):  # noqa: F811
    entrar_com_senha(cli)
    _editor_rapido(monkeypatch, ids=())
    monkeypatch.setattr(app, "_dp_ids_hoje_api_pv", lambda pid: ([], "sem leitura hoje"))
    monkeypatch.setattr(app, "_pv_devs_cache", {PID: {"ts": 0.0, "devs": [
        {"device_id": 501, "device_name": "Inversor 1.1", "device_type": "INVERTER", "device_esn": "S1"},
        {"device_id": 502, "device_name": "Inversor 1.2", "device_type": "INVERTER", "device_esn": "S2"},
        {"device_id": 753, "device_name": None, "device_type": "COMBINER", "device_esn": "CMBS1"},
        {"device_id": 754, "device_name": None, "device_type": "COMBINER", "device_esn": "CMBS2"},
        {"device_id": 800, "device_name": "Logger", "device_type": "DATALOGGER", "device_esn": "L1"}]}})
    d = cli.get(f"/api/admin/de-para/usina?fonte=pv&id={PID}").get_json()
    assert {x["id"] for x in d["inversores"]} == {"501", "502"}


def test_sem_o_tipo_do_dispositivo_vale_a_regua_do_nome_de_antes(cli, ligado, estado, monkeypatch):  # noqa: F811
    entrar_com_senha(cli)
    _editor_rapido(monkeypatch, ids=())
    monkeypatch.setattr(app, "_dp_ids_hoje_api_pv", lambda pid: ([], "sem leitura hoje"))
    monkeypatch.setattr(app, "_pv_dev_names_cache", {PID: {"ts": 0.0, "names": {501: "Inversor 1.1", 900: "Medidor", 901: ""}}})
    d = cli.get(f"/api/admin/de-para/usina?fonte=pv&id={PID}").get_json()
    assert {x["id"] for x in d["inversores"]} == {"501", "901"}


def test_a_sala_diz_sem_corrente_por_string_em_vez_de_todas_gerando():
    html = (app._AQUI and open(app.os.path.join(app._AQUI, "templates", "sala_controle.html"), encoding="utf-8").read())
    assert "sv: !!i.sem_visao" in html
    assert 'i.sv && !i.s.length ? "Sem corrente por string na fonte"' in html
    assert "<b>Sem corrente por string na fonte</b>" in html
