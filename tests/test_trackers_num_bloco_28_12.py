# -*- coding: utf-8 -*-
"""O dia de trackers da API PV guardado em blocos (28/12/2026; `compacto.py`).

O caso: nas quatro medidas do worker de 27 e 28/12 o `_pv_trk_dia_cache` foi o cache que mais prendeu memória já solta, de
143 a 261 MB além do que ocupa. O texto da hora de cada leitura e as listas de cada tracker ficavam soltos no meio do que já
tinha saído, e um objeto vivo segura a página de 4 KB inteira. A curva, o alvo e a última leitura passam a um bloco cada. O
que se prova aqui: no cache não fica objeto solto, quem lê recebe exatamente o mesmo de antes, e quem não quer a curva não
a abre."""
import types
from datetime import datetime, timedelta

import pytest

import app
import compacto
import medida_memoria


def _br(dias_atras=0):
    return (datetime.now() - timedelta(days=dias_atras)).strftime("%d/%m/%Y")


def _corpo(data_br, n_trk=6, n_leit=20):
    """O dia como a API entrega: fora de ordem, 38 campos por tracker, com posição nula, inteira e -0.0, um tracker que some em
    algumas leituras, um que chega tarde e um que não está na última."""
    iso, out = f"{data_br[6:]}-{data_br[3:5]}-{data_br[:2]}", []
    for i in range(n_leit):
        trks = []
        for t in range(n_trk, 0, -1):                                     # a ordem é a da fonte, não a do nome
            if (t == 2 and i % 7 == 3) or (t == 3 and i < 5) or (t == 4 and i == n_leit - 1):
                continue
            pos = {4: None, 5: -0.0, 6: 7}.get(i, (t * 100 + i) / 7) if t == 1 else (t * 100 + i) / 7
            v = {"posAg": pos, "posAl": None if i % 5 == 0 else t - i / 3, "aComm": t % 2, "sTrkOK": True, "modo": "auto",
                 "obs": None, "serie": 2 ** 40 + t}
            v.update({f"c{n}": i / (n + 1) for n in range(31)})
            trks.append({f"TRK{t}": v})
        out.append({"tsleitura": f"{iso} {6 + i // 60:02d}:{i % 60:02d}:07", "conteudojson": {"Trackers": trks}})
    return out[::-1]


class _Api:
    def __init__(self):
        self.pedidos, self.fora, self.tam = [], False, (6, 20)

    def post(self, url, headers=None, json=None, timeout=None):
        self.pedidos.append((json["idusina"], json["date"]))
        if self.fora:
            raise ConnectionError("a API não respondeu")
        corpo = _corpo(json["date"], *self.tam)
        return types.SimpleNamespace(status_code=200, json=lambda: corpo)


@pytest.fixture
def api(monkeypatch):
    a = _Api()
    monkeypatch.setattr(app, "_http", lambda: a)
    monkeypatch.setattr(app, "_pv_token_for", lambda pid: "t")
    monkeypatch.setattr(app, "_pv_trk_fora", lambda pid: pid == 2)        # a usina 2 guarda também o alvo
    monkeypatch.setattr(app, "_pv_trk_dia_cache", {})
    monkeypatch.setattr(app, "_pv_trk_dia_locks", {})
    return a


@pytest.fixture
def abertos(monkeypatch):
    """Os blocos que alguém abriu, na ordem."""
    lidos, abre = [], compacto.abre
    monkeypatch.setattr(compacto, "abre", lambda b: (lidos.append(b) if isinstance(b, bytes) else None, abre(b))[1])
    return lidos


def _cru(pid, *tam):
    return app._pv_trk_parse_dia(_corpo(_br(), *tam), com_alvo=(pid == 2))


@pytest.mark.parametrize("pid, campos", [(1, ["curva", "ultima"]), (2, ["curva", "ultima", "alvo"])])
def test_no_cache_ficam_so_os_blocos(api, pid, campos):
    api.tam = (20, 300)
    app._pv_trk_dia(pid, _br(), fetch=True)
    ent, cru = app._pv_trk_dia_cache[(pid, _br())], _cru(pid, 20, 300)
    assert [c for c, v in ent["d"].items() if isinstance(v, bytes)] == campos
    assert ent["n"] == sum(len(pts) for c in ("curva", "alvo") for pts in cru.get(c, {}).values()) > 5800
    soltos = medida_memoria.paginas_presas([("dia", ent)], fora=False)["variaveis"][0]["objetos"]
    assert soltos < 25, f"{soltos} objetos soltos num dia de {ent['n']} pontos"
    assert sum(len(ent["d"][c]) for c in campos if c != "ultima") < 12 * ent["n"], "a lista de horas repetida por tracker"


@pytest.mark.parametrize("pid", [1, 2])
def test_quem_le_recebe_o_mesmo_de_antes(api, pid):
    """Pelo repr: o valor, o tipo, o nulo, o sinal do zero e a ordem dos trackers e dos campos."""
    cru = _cru(pid)
    assert cru["curva"]["TRK1"][4]["y"] is None and str(cru["curva"]["TRK1"][5]["y"]) == "-0.0" and list(cru["curva"])[0] == "TRK6"
    assert "TRK4" not in cru["ultima"] and len(cru["ultima"]["TRK1"]) == 38 and ("alvo" in cru) == (pid == 2)
    for vez in ("busca", "cache", "cache de novo"):
        assert repr(app._pv_trk_dia(pid, _br(), fetch=True)) == repr(cru), vez
    assert repr(app._pv_trk_dia(pid, _br(), fetch=False)) == repr(cru) and len(api.pedidos) == 1


def test_quem_so_quer_a_ultima_leitura_nao_abre_a_curva(api, abertos):
    cheio = app._pv_trk_dia(2, _br(), fetch=True)
    leve = app._pv_trk_dia(2, _br(), fetch=True, curva=False)
    assert abertos == [app._pv_trk_dia_cache[(2, _br())]["d"]["ultima"]]
    assert repr(leve["ultima"]) == repr(cheio["ultima"]) and leve["ultima_ts"] == cheio["ultima_ts"] and leve["curva"]


def test_mexer_no_que_se_leu_nao_muda_o_guardado(api):
    certa = repr(app._pv_trk_dia(2, _br(), fetch=True))
    for curva in (False, True):
        d = app._pv_trk_dia(2, _br(), fetch=True, curva=curva)
        d["ultima"]["TRK1"]["posAg"] = 999.0
        d["ultima"].pop("TRK5")
    d["curva"]["TRK1"].clear()
    d["alvo"].clear()
    assert repr(app._pv_trk_dia(2, _br(), fetch=True)) == certa


def test_a_poda_nao_abre_bloco_e_a_entrada_sem_a_conta_e_contada(api, abertos, monkeypatch):
    for k in (5, 4, 3):
        app._pv_trk_dia(2, _br(k), fetch=True)
    n = app._pv_trk_dia_cache[(2, _br(5))]["n"]
    monkeypatch.setattr(app, "PV_TRK_DIA_TETO_PONTOS", 2 * n)
    assert app._pv_trk_dia_poda() == 1 and (2, _br(5)) not in app._pv_trk_dia_cache and abertos == []
    assert app._pv_trk_dia_pontos({"d": app._pv_trk_dia_cache[(2, _br(4))]["d"]}) == n


def test_a_renovacao_do_fundo_ve_que_ha_curva_sem_abrir(api, abertos, monkeypatch):
    """Com a API fora, a renovação recebe o dia que já havia: dia com curva, não dia vazio (a marca de vazio a faria esperar)."""
    monkeypatch.setattr(app, "_2C_TRK_FAIXAS", (("USN", 1, 1, 6, 2, 0),))
    monkeypatch.setattr(app, "_cob_entra", lambda fonte, pid: True)
    monkeypatch.setattr(app, "_2c_trk_vazio", {})
    assert app._2c_trk_renova_dias() == [2] and app._2c_trk_renova_dias() == []
    app._pv_trk_dia_cache[(2, _br())]["ts"], api.fora = 0.0, True
    assert app._2c_trk_renova_dias() == [2] and app._2c_trk_vazio == {}
    assert app._pv_trk_dia_cache[(2, _br())]["d"]["curva"] not in abertos


def test_a_montagem_com_alvo_e_a_mesma_da_busca_e_do_cache(api, monkeypatch):
    monkeypatch.setattr(app, "_2C_TRK_FAIXAS", (("USN", 1, 1, 6, 2, 0),))
    monkeypatch.setattr(app, "_cob_entra", lambda fonte, pid: True)
    monkeypatch.setattr(app, "_2c_trk_api_memo", {})
    dia = datetime.now().strftime("%Y-%m-%d")
    da_busca = app._2c_trk_build_api(dia)["USN"]
    app._2c_trk_api_memo.clear()
    do_cache, cru = app._2c_trk_build_api(dia)["USN"], _cru(2)
    assert repr(do_cache) == repr(da_busca) and len(api.pedidos) == 1 and len(do_cache) == 6
    for nome, campo in (("atual", "curva"), ("alvo", "alvo")):
        assert [v for _t, v in do_cache["1.1"][nome]] == [p["y"] for p in cru[campo]["TRK1"] if p["y"] is not None]


def test_o_overview_do_cache_e_o_da_busca(api, trk_accum, monkeypatch):
    monkeypatch.setattr(app, "_trk_cruza_tickets", lambda nome, lst: {})
    da_busca = app._pv_trackers_analise(1, "Usina 1")
    assert da_busca["total"] == 5 and da_busca["ultima_leitura"].endswith("06:19:07")
    assert repr(app._pv_trackers_analise(1, "Usina 1")) == repr(da_busca) and len(api.pedidos) == 1
