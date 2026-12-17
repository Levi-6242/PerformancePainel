"""A usina da Thopen que a conta principal da API PV deixou de listar e a conta oem@ enxerga (17/12/2026).

Em 11/12/2026 a conta principal parou de devolver 17 plantas (Segredo, Pharmas, Sarandi, Cipó-Guaçu, Santo Antônio da
Platina, Alvares Machado, Santo Anastácio). Levi, 17/12: "lá na própria API PV tá aparecendo normalmente". A conta oem@
lista as 17 e lê o dia de 14 delas. A usina entra na lista da Thopen e passa a ser lida com o token da oem@; as outras
usinas não mudam de conta.
"""
import time

import pytest

import cobertura as cb
import app
from test_cobertura_tempo_real import ligado  # noqa: F401  (o filtro ligado, com o banco de mentira)

Q1 = "2026-12-17T10:00:00Z"
SEMP = 18758732                                                     # UFV Tucano 1, da SEMP (PV_FONTES)


class _Resp:
    def __init__(self, dado, status=200):
        self._d, self.status_code, self.headers = dado, status, {}

    def json(self):
        return self._d


class _Rede:
    """A API PV de mentira: a lista de cada conta pelo token, e quem pediu o quê com qual token."""

    def __init__(self, principal, oem):
        self.listas = {"tok-principal": principal, "tok-oem": oem}
        self.pedidos = []

    def get(self, url, headers=None, json=None, timeout=None, **kw):
        tok = (headers or {}).get("x-access-token")
        self.pedidos.append(("GET", url.rsplit("/", 1)[-1], tok, (json or {}).get("id")))
        if url.endswith("/plants"):
            lst = self.listas.get(tok)
            if isinstance(lst, Exception):
                raise lst
            return _Resp([dict(p) for p in lst])
        return _Resp([{"plant_devices": []}])

    def post(self, url, headers=None, json=None, timeout=None, **kw):
        tok = (headers or {}).get("x-access-token")
        self.pedidos.append(("POST", url.rsplit("/", 1)[-1], tok, (json or {}).get("id")))
        return _Resp([])


@pytest.fixture
def contas(ligado, monkeypatch):
    """A tela manda incluir a 11 e a 12 na Thopen e excluir a 13; a principal lista a 11 e a 13; a oem@ lista a 12, a 13,
    a da SEMP e a 99 (que ninguém mandou incluir)."""
    ligado.linhas = cb.semente("pv", ["11", "12", "13"], ["11", "12"], Q1)
    rede = _Rede([{"id": 11, "nome": "Altair 1"}, {"id": 13, "nome": "Sem Full OM"}],
                 [{"id": 12, "nome": "Altair 2"}, {"id": 13, "nome": "Sem Full OM"}, {"id": SEMP, "nome": "UFV Tucano 1"},
                  {"id": 99, "nome": "De outro dono"}])
    monkeypatch.setattr(app, "_http", lambda: rede)
    monkeypatch.setattr(app, "get_token", lambda force=False: "tok-principal")
    monkeypatch.setattr(app, "get_token_oem", lambda force=False: "tok-oem")
    monkeypatch.setattr(app, "PV_OEM_USERNAME", "oem")
    monkeypatch.setattr(app, "_plants_cache", {"ts": 0.0, "data": None})
    monkeypatch.setattr(app, "_PV_PELA_OEM", frozenset())
    monkeypatch.setattr(app, "_pv_scada_dia", lambda pid: None)
    monkeypatch.setattr(app, "_pv_scada_meteo", lambda pid: None)
    return rede


def test_a_usina_que_so_a_oem_lista_entra_na_thopen_com_o_token_da_oem(contas):
    lista = app.get_plants("tok-principal", force=True)
    ids = [p["id"] for p in lista]
    assert 12 in ids and SEMP in ids                                # a resgatada e a da SEMP
    assert 99 not in ids                                            # a que a tela não manda incluir não entra
    assert ids.count(13) == 1                                       # a que as duas listam vem só da principal
    assert app._PV_PELA_OEM == {12}
    # a 12 é da Thopen (aba principal), mas lida pela oem@; as outras não mudam de conta
    assert app._pv_fonte_de(12) is None
    assert app._pv_token_for(12) == "tok-oem" and app._pv_token_for(11) == "tok-principal"
    assert app._pv_tok_da_conta(12, "tok-principal") == "tok-oem"
    assert app._pv_tok_da_conta(11, "tok-principal") == "tok-principal"
    # deixou de ser "a API PV deixou de listar esta usina"
    assert app._pv_fora_da_lista(None) == []


def test_os_lacos_com_o_token_da_principal_leem_a_resgatada_pela_oem(contas):
    app.get_plants("tok-principal", force=True)
    contas.pedidos.clear()
    app._pv_dia_do_inversor(12, "tok-principal", 30)
    app._pv_dia_do_inversor(11, "tok-principal", 30)
    app._pv_meteo_do_dia(12, "tok-principal", 30)
    app._pv_devices_map(12, "tok-principal")
    assert ("POST", "day_inverter", "tok-oem", 12) in contas.pedidos
    assert ("POST", "day_inverter", "tok-principal", 11) in contas.pedidos
    assert ("POST", "day_meteo", "tok-oem", 12) in contas.pedidos
    assert ("GET", "plant_devices", "tok-oem", 12) in contas.pedidos
    assert not [p for p in contas.pedidos if p[3] == 12 and p[2] == "tok-principal"]


def test_a_lista_da_oem_que_nao_veio_fica_com_o_ultimo_resgate(contas):
    app.get_plants("tok-principal", force=True)
    contas.listas["tok-oem"] = RuntimeError("a API PV a 55 s por login")
    lista = app.get_plants("tok-principal", force=True)
    assert 12 in [p["id"] for p in lista] and app._PV_PELA_OEM == {12}


def test_a_que_a_principal_volta_a_listar_sai_do_resgate(contas):
    app.get_plants("tok-principal", force=True)
    contas.listas["tok-principal"] = contas.listas["tok-principal"] + [{"id": 12, "nome": "Altair 2"}]
    lista = app.get_plants("tok-principal", force=True)
    assert [p["id"] for p in lista].count(12) == 1
    assert app._PV_PELA_OEM == frozenset() and app._pv_token_for(12) == "tok-principal"


def test_sem_as_decisoes_da_tela_nada_se_resgata(contas, monkeypatch):
    monkeypatch.setattr(app, "COBERTURA_LIGADA", False)
    lista = app.get_plants("tok-principal", force=True)
    assert 12 not in [p["id"] for p in lista] and app._PV_PELA_OEM == frozenset()


def test_a_recoleta_segue_so_com_a_principal(contas):
    app.get_plants("tok-principal", force=True)
    assert 12 not in app._recoleta_plantas_ler() and 11 in app._recoleta_plantas_ler()


def test_o_snapshot_leva_o_resgate_ao_web():
    """O web nasce com o resgate do worker (o drill e a curva do web pedem com o token certo desde a 1ª abertura)."""
    import inspect
    carga = inspect.getsource(app._cache_load)
    assert 'ex.get("pv_pela_oem")' in carga and "_pv_pela_oem_define(" in carga
    fonte = inspect.getsource(app)
    assert '"pv_pela_oem":  list(_plants_cache.get("pv_pela_oem") or [])' in fonte
