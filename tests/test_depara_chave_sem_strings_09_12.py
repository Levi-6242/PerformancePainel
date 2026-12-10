# -*- coding: utf-8 -*-
"""A chave do cadastro SEM as strings preenchidas também é do cadastro para o de-para (09/12/2026).

O caso: a Sapopema entrou no tempo real em 08/12 e a API PV a manda como "Sapopema"; o Nexus a tem como "Sapopema (39)",
com 20 inversores e nenhuma "Strings Ativas". A ponte pelo id (`/api/admin/de-para/decidir`) respondia 400 "a usina
\"Sapopema (39)\" não está no cadastro", embora a lista de chaves do Modo de-para (`/api/admin/de-para/cadastro`) a
mostrasse: o de-para só conhecia o ESPERADO, que nasce das strings. E a Monte Aprazivel (9) e as Sol Maior GD I a V,
incluídas no tempo real em 09/12 com o nome igual à chave, iam aparecer como "sem de-para" falsas. Agora o de-para olha
também os inversores do cadastro (EQUIP_NAMES); a usina liga e o diagnóstico diz o que de fato falta (as strings).
Nada vai à rede: o livro do de-para é dublado."""
import app
import depara_diag as dd
from test_porta_nexus import _sem_rede, cli, entrar_com_senha  # noqa: F401  (fixtures e passos da porta)
from test_depara_equipamentos import ligado  # noqa: F401  (o livro do de-para dublado)

COM = {"Santa Cecilia 1": {"inv_esp": 2, "str_esp": 36}}
NOMES = {"Santa Cecilia 1": {"INVERSOR01": "Inversor 1.1", "INVERSOR02": "Inversor 1.2"},
         "Sapopema (39)": {"INVERSOR01": "Inversor 1.1", "INVERSOR02": "Inversor 1.2", "INVERSOR03": "Inversor 1.3"},
         "Sol Maior GD I (184)": {"INVERSOR01": "Inversor 1.1"}}


def _cadastro(monkeypatch):
    monkeypatch.setattr(app, "ESPERADO", dict(COM))
    monkeypatch.setattr(app, "ESPERADO_INV", {"Santa Cecilia 1": {"INVERSOR01": 18, "INVERSOR02": 18}})
    monkeypatch.setattr(app, "EQUIP_NAMES", {k: dict(v) for k, v in NOMES.items()})
    monkeypatch.setattr(app, "USINA_DISPLAY", {"Sapopema (39)": "Sapopema", "Sol Maior GD I (184)": "Sol Maior GD I"})
    monkeypatch.setattr(app, "ESTRUTURA_NEXUS", False)


def test_a_ponte_pelo_id_aceita_a_chave_sem_strings(cli, ligado, monkeypatch):
    _cadastro(monkeypatch)
    entrar_com_senha(cli)
    decide = lambda alvo: cli.post("/api/admin/de-para/decidir",  # noqa: E731
                                   json={"fonte": "pv", "id": "18750016", "usina_supervisorio": alvo})
    r = decide("Sapopema (39)")
    assert r.status_code == 200, r.get_json()
    assert ligado.linhas[-1][5] == "Sapopema (39)"
    r = decide("Não Existe")                                     # o que o cadastro não tem segue recusado
    assert r.status_code == 400 and "não está no cadastro" in r.get_json()["error"]


def test_o_nome_igual_a_chave_sem_strings_liga_pelo_nome(monkeypatch):
    _cadastro(monkeypatch)
    ix = app._dp_indice_cadastro()
    assert app._dp_chaves_do_nome("Sol Maior GD I (184)", ix, {}) == {"Sol Maior GD I (184)"}
    assert app._dp_chaves_do_nome("Sapopema", ix, {}) == {"Sapopema (39)"}         # pelo nome de exibição
    assert app._dp_chaves_do_nome("Não Existe", ix, {}) == set()
    assert app._dp_chave_pelo_texto("Sapopema  (39)") == "Sapopema (39)"
    assert app._pv_chave_da_linha({"nome": "Sol Maior GD I (184)"}) == {"chave_cadastro": "Sol Maior GD I (184)"}


def test_a_lista_da_ponte_oferece_a_chave_sem_strings_sem_inventar_as_esperadas(monkeypatch):
    _cadastro(monkeypatch)
    monkeypatch.setattr(app, "_dp_ligacoes", lambda excluir=None: {})
    por = {u["chave"]: u for u in app._dp_cadastro_usinas()}
    assert set(por) == {"Santa Cecilia 1", "Sapopema (39)", "Sol Maior GD I (184)"}
    assert por["Sapopema (39)"]["nome"] == "Sapopema"
    assert por["Sapopema (39)"]["inv_esp"] == 3 and por["Sapopema (39)"]["str_esp"] is None
    assert por["Santa Cecilia 1"]["inv_esp"] == 2 and por["Santa Cecilia 1"]["str_esp"] == 36


def test_o_editor_casa_os_inversores_pelo_nome_do_cadastro_sem_strings(monkeypatch):
    """10/12/2026, depois do 0ade8e5: a Sapopema ligava, mas o editor marcava os inversores "sem" e mandava ligar a usina."""
    _cadastro(monkeypatch)
    monkeypatch.setattr(app._dp, "inversores", lambda est, fontes, pid: {})
    monkeypatch.setattr(app, "_dp_nomes_api", lambda pid: {1: "INVERSOR01", 2: "INVERSOR02", 3: "INV-X"})
    monkeypatch.setattr(app, "_dp_ids_hoje_api_pv", lambda pid: ([1, 2, 3], None))
    out = app._dp_editor_inv_pv(18750016, "Sapopema (39)", {})
    assert {x["nome"]: x["origem"] for x in out["inversores"]} == {"INVERSOR01": "nome", "INVERSOR02": "nome",
                                                                    "INV-X": "sem"}
    assert "nota_inversor" not in out
    assert [a["nome"] for a in out["alvos"]] == ["INVERSOR01", "INVERSOR02", "INVERSOR03"]
    fora = app._dp_editor_inv_pv(1, "Não Existe", {})                # a usina fora do cadastro segue com o aviso
    assert "ligue a usina primeiro" in fora["nota_inversor"]


def test_o_diagnostico_diz_que_faltam_as_strings_e_nao_o_de_para(monkeypatch):
    """Ligada, a linha sem esperadas cai no alerta de strings ("string morta não acusa"), não no "sem de-para"."""
    _cadastro(monkeypatch)
    r = {"plant_id": 18745219, "usina": "Sol Maior GD I (184)", "str_esp_cadastro": None, "qtd_inversores": 1}
    fora = set() if app._dp_chaves_da_linha("pv", r, app._dp_indice_cadastro(), {}, {}) else {("pv", 18745219)}
    d = dd.diagnostico({"pv": [r]}, {"fora": fora})
    (u,) = [u for f in d["fontes"] for u in f["usinas"]]
    assert u["sem_depara"] != "usina" and u["liga"] == "pelo nome"
    assert any("sem strings esperadas no cadastro" in a["texto"] for a in u["alertas"])
