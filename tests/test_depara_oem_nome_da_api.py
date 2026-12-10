"""A conta oem@ no de-para segue o nome que a Sala usa (10/12/2026). Levi, na União 1 e 2: "Fui tirar a chave do
supervisório UNI [...] a ligação ainda continuou ligada ao uni, modelo antigo". Desde 26/10/2026 a API manda o nome dos
inversores dessa conta ("UG1 INVERSOR01".."UG2 INVERSOR06") e o drill nomeia por ele; o editor seguia mostrando o de-para
em código ("UNI_Inv_1.1") e punha esses nomes como alvo, e o cartão do Nexus dizia "12 de 12 ligados" ao lado do aviso
"12 de 12 sem esperadas". E o decidido na tela para a fonte da conta oem@ (o que o Nexus grava) não chegava à Sala: o
nome da API vencia."""
import app
import depara as dp
from test_depara_equipamentos import Q1, ligado  # noqa: F401  (fixture do livro do de-para)
from test_porta_nexus import _sem_rede, cli, entrar_com_senha  # noqa: F401  (fixtures da porta)

UNIAO = 18772125
UG = {401322 + k: f"UG1 INVERSOR0{k + 1}" for k in range(6)} | {401313 + k: f"UG2 INVERSOR0{k + 1}" for k in range(6)}


def _uniao(monkeypatch, nomes_api=None, cadastro=None):
    """A União como a plataforma a vê: os 12 ids de hoje, o nome que a API deu (guardado; nunca a API) e o cadastro."""
    monkeypatch.setattr(app, "_dp_planta", lambda pid: {"id": pid, "nome": "União 1 e 2", "nome_api": "União "})
    monkeypatch.setattr(app, "_dp_ids_hoje_api_pv", lambda pid: (sorted(UG), None))
    monkeypatch.setattr(app, "_pv_devs_cache", {})
    monkeypatch.setattr(app, "_pv_dev_names_cache", {UNIAO: {"ts": 0.0, "names": dict(nomes_api or {})}} if nomes_api else {})
    monkeypatch.setattr(app, "_FALHAS_PV_DEV", "nao-existe.json")
    monkeypatch.setattr(app, "ESPERADO_INV", {"União 1 e 2": dict(cadastro or {})})
    monkeypatch.setattr(app, "EQUIP_NAMES", {"União 1 e 2": {k: k.replace("UG1 INVERSOR0", "Inversor 1.")
                                                             for k in (cadastro or {})}})

    def nao(pid):
        raise AssertionError("o editor não espera a API PV para mostrar o nome")
    monkeypatch.setattr(app, "_pv_plant_devices", nao)


def test_com_o_nome_da_api_o_editor_mostra_o_que_a_sala_usa(cli, ligado, monkeypatch):  # noqa: F811
    entrar_com_senha(cli)
    _uniao(monkeypatch, nomes_api=UG)                                    # a chave UNI saiu: o cadastro ficou vazio
    d = cli.get(f"/api/admin/de-para/usina?fonte=2capi&id={UNIAO}").get_json()
    x = {i["id"]: i for i in d["inversores"]}
    assert len(x) == 12
    assert (x["401322"]["nome"], x["401322"]["nome_api"], x["401322"]["origem"]) == ("UG1 INVERSOR01", "UG1 INVERSOR01", "sem")
    assert x["401322"]["codigo"] == "UNI_Inv_1.1"                         # o código segue à vista, sem valer
    assert not [a for a in d["alvos"] if a["nome"].startswith("UNI_Inv")]  # o código não vira alvo: nada "ligado" a ele
    assert d["provisorio"] is None                                       # a nota do código só enquanto ele vale


def test_o_nome_da_api_que_esta_no_cadastro_liga_pelo_nome(cli, ligado, monkeypatch):  # noqa: F811
    entrar_com_senha(cli)
    _uniao(monkeypatch, nomes_api=UG, cadastro={"UG1 INVERSOR01": 18, "UG1 INVERSOR02": 18})
    x = {i["id"]: i for i in cli.get(f"/api/admin/de-para/usina?fonte=2capi&id={UNIAO}").get_json()["inversores"]}
    assert x["401322"]["origem"] == "nome" and x["401323"]["origem"] == "nome" and x["401324"]["origem"] == "sem"


def test_o_decidido_vence_o_nome_da_api_no_editor_e_na_sala(cli, ligado, monkeypatch):  # noqa: F811
    entrar_com_senha(cli)
    _uniao(monkeypatch, nomes_api=UG, cadastro={"UNI_Inv_1.1": 18})
    ligado.linhas = [dp.linha_inversor("2capi", UNIAO, 401322, "UNI_Inv_1.1", Q1)]
    x = {i["id"]: i for i in cli.get(f"/api/admin/de-para/usina?fonte=2capi&id={UNIAO}").get_json()["inversores"]}
    assert (x["401322"]["origem"], x["401322"]["nome"], x["401322"]["nome_api"]) == ("tela", "UNI_Inv_1.1", "UG1 INVERSOR01")
    # a Sala: o nome guardado da API com o decidido por cima (antes, só o decidido da conta principal, "pv")
    assert app._pv_inv_da_tela(UNIAO) == {401322: "UNI_Inv_1.1"}
    assert app._pv_nomes_com_a_tela(UNIAO, dict(UG))[401322] == "UNI_Inv_1.1"
    assert app._pv_nomes_com_a_tela(UNIAO, dict(UG))[401323] == "UG1 INVERSOR02"
    # o "" (desfazer) volta ao nome da API
    ligado.linhas = ligado.linhas + [dp.linha_inversor("2capi", UNIAO, 401322, "", "2026-10-11T13:00:00Z")]
    assert app._pv_inv_da_tela(UNIAO) == {}


def test_a_conta_principal_segue_so_com_o_decidido_dela(ligado):  # noqa: F811
    ligado.linhas = [dp.linha_inversor("2capi", 555, 1, "INVERSOR01", Q1), dp.linha_inversor("pv", 555, 2, "INVERSOR02", Q1)]
    assert 555 not in app.PV_OEM_PLANTS
    assert app._pv_inv_da_tela(555) == {2: "INVERSOR02"}


def test_sem_nome_da_api_vale_o_codigo_como_antes(cli, ligado, monkeypatch):  # noqa: F811
    entrar_com_senha(cli)
    _uniao(monkeypatch)
    d = cli.get(f"/api/admin/de-para/usina?fonte=2capi&id={UNIAO}").get_json()
    x = {i["id"]: i for i in d["inversores"]}
    assert (x["401322"]["origem"], x["401322"]["nome"], x["401322"]["nome_api"]) == ("codigo", "UNI_Inv_1.1", None)
    assert {"UNI_Inv_1.1", "UNI_Inv_2.6"} <= {a["nome"] for a in d["alvos"]} and "pela ordem" in d["provisorio"]
