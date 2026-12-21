# -*- coding: utf-8 -*-
"""Integração da régua de padrão por inversor (inv_padrao) no app: macro, nomes do cadastro e sino.

O núcleo puro está em tests/test_inv_padrao.py. Aqui é o encaixe: a usina String Box sem visão (Ceilândia 1,
Céu Azul, Ouro Branco) e Barretos saem do 'ok' eterno quando um inversor cai do padrão; o id da API PV vira o nome
do cadastro ('INVERSOR03' → 'Inversor 1.3'); e o sino recebe UM evento por inversor e dia, não um por ciclo."""
import json

import app
import inv_padrao as ip


def _row(**extra):
    r = {"usina": "Céu Azul II (103)", "plant_id": 60009, "sem_visao": True, "stringbox": True, "strings_ativas": 0,
         "str_esp": 0, "qtd_inversores": 8, "inv_off": 0, "pot_med": 100.0, "ultima_leitura": "2026-09-10 13:07:00"}
    r.update(extra)
    return r


_ALERTA = {"status": "critico", "dia": "2026-09-09", "n_dias_base": 29,
           "alertas": [{"inv": "Inversor 1.1", "status": "critico", "razao": 68.0, "base": 91.0, "delta": -23.0}],
           "cronicos": [], "previa": None}


def test_macro_status_padrao_de_inversor_tira_a_string_box_do_ok_eterno():
    """Sem a régua, `sem_visao` devolvia 'ok' sempre. Com um inversor 23 pp abaixo do padrão ontem, é crítico."""
    r = _row(inv_padrao=_ALERTA)
    assert app._macro_status(r) == "critico"
    causa = app._macro_causa(r, "critico")
    assert "Inversor 1.1" in causa and "68" in causa and "23" in causa
    assert app._macro_status(_row()) == "ok"                       # sem a régua, o comportamento antigo


def test_macro_sem_comunicacao_vence_o_padrao_de_inversor():
    r = _row(falha_comunicacao=True, inv_padrao=_ALERTA)
    assert app._macro_status(r) == "sem_comm"


def test_macro_item_leva_o_padrao_e_nao_inventa_string_faltando():
    item = app._macro_item("API PV", _row(inv_padrao=_ALERTA))
    assert item["status"] == "critico" and item["strings_faltando"] == 0
    assert item["inv_padrao"]["alertas"][0]["inv"] == "Inversor 1.1"
    assert item["sev"] == 1                                          # mesmo degrau de 'falha de string' no ranking


def test_resumo_traduz_o_id_da_api_no_nome_do_cadastro(monkeypatch, freeze_now):
    """A API PV dá 'INVERSOR03' (id 364576); o cadastro chama de 'Inversor 1.3' — é esse que a tela conhece."""
    E = {f"2026-08-{d:02d}": {"364574": 500.0, "364575": 500.0, "364576": 500.0, "364577": 500.0} for d in range(1, 21)}
    E["2026-08-21"] = {"364574": 500.0, "364575": 500.0, "364576": 340.0, "364577": 500.0}
    aval = ip.avaliar_dia(E, "2026-08-21")
    st = ip.Store(None)
    st.gravar_devs(297410, {"364574": "INVERSOR01", "364575": "INVERSOR02", "364576": "INVERSOR03", "364577": "INVERSOR04"},
                   "Barretos 1 (83)")
    monkeypatch.setattr(app, "_inv_padrao_store", st)
    monkeypatch.setitem(app._inv_padrao_cache, "data", {"297410": {"nome": "Barretos 1 (83)", "d1": aval, "previa": None}})
    freeze_now("2026-08-22 10:00:00")
    assert app.EQUIP_NAMES["Barretos 1 (83)"]["INVERSOR03"] == "Inversor 1.3", "o cadastro real mudou; ajuste o caso"
    res = app._inv_padrao_resumo(297410)
    assert res["status"] == "critico" and res["dia"] == "2026-08-21"
    assert res["alertas"] == [{"inv": "Inversor 1.3", "status": "critico", "razao": 68.0, "base": 100.0, "delta": -32.0}]
    assert app._inv_padrao_resumo(999999) is None
    freeze_now("2026-08-23 00:20:00")                                # de madrugada, antes da 1ª volta do dia, ainda vale
    assert app._inv_padrao_resumo(297410)["status"] == "critico"
    freeze_now("2026-08-24 00:20:00")                                # o veredito que parou não pinta a usina de crítica
    assert app._inv_padrao_resumo(297410) is None


def _mesa_do_ciclo(monkeypatch, freeze_now, posta):
    """O ciclo de verdade, com a API PV dublada: `posta(payload)` devolve a resposta do custom_query energy."""
    class _R:
        def __init__(self, d):
            self._d = d

        def json(self):
            return self._d

    class _S:
        def post(self, url, headers=None, json=None, timeout=None):
            return _R(posta(json))
    freeze_now("2026-12-21 15:30:00")
    st = ip.Store(None)
    st.gravar_devs(297410, {str(i): f"INVERSOR{i:02d}" for i in range(1, 5)}, "Barretos 1 (83)")
    monkeypatch.setattr(app, "_inv_padrao_store", st)
    monkeypatch.setattr(app, "_inv_padrao_cache", {"ts": 0.0, "data": {}})
    monkeypatch.setattr(app, "INV_PADRAO_PLANTAS", {297410})
    monkeypatch.setattr(app, "_pv_trk_monitorada", lambda pid: True)
    monkeypatch.setattr(app, "get_token", lambda force=False: "t")
    monkeypatch.setattr(app, "get_plants", lambda token, force=False: [{"id": 297410, "nome": "Barretos 1 (83)"}])
    monkeypatch.setattr(app, "_http", lambda: _S())
    monkeypatch.setattr(app.time, "sleep", lambda s: None)
    return st


def test_o_ciclo_da_regua_julga_o_dia_de_ontem(monkeypatch, freeze_now):
    """12/12/2026, 01:25: o Início importou outro módulo como `_ip`, o apelido da régua, e o ciclo passou a falhar em toda
    usina, de hora em hora: 13 usinas com o veredito de 11/12 até 21/12. Nenhum teste rodava o ciclo."""
    pedidos = []

    def posta(p):
        pedidos.append(p)
        queda = p["period"] == "2026-12" and p["day"] == 20
        return [{"idinversor": i, "eday": 300.0 if queda and i == 3 else 500.0} for i in range(1, 5)]
    _mesa_do_ciclo(monkeypatch, freeze_now, posta)
    app._inv_padrao_ciclo()
    res = app._inv_padrao_resumo(297410)
    assert res["dia"] == "2026-12-20" and res["status"] == "critico" and len(res["alertas"]) == 1
    assert len(pedidos) == ip.INV_PADRAO_JANELA + 5 + 1               # a janela e a prévia de hoje
    with app.app.test_request_context():
        d = app.api_inv_padrao().get_json()                          # a rota respondia 500 pelo mesmo motivo
    assert d["usinas"]["297410"]["dia"] == "2026-12-20" and d["usinas"]["297410"]["erro"] is None
    assert d["regua"]["janela_dias"] == ip.INV_PADRAO_JANELA


def test_o_ciclo_que_falha_diz_o_erro_na_rota(monkeypatch, freeze_now):
    def posta(p):
        raise RuntimeError("fora do ar")
    _mesa_do_ciclo(monkeypatch, freeze_now, posta)
    app._inv_padrao_ciclo()
    with app.app.test_request_context():
        d = app.api_inv_padrao().get_json()
    assert d["usinas"]["297410"]["erro"] == "RuntimeError: fora do ar" and d["usinas"]["297410"]["status"] is None


def test_usina_fatiada_mantem_a_causa_do_padrao_ao_somar_as_partes():
    """Barretos e uma usina fisica em duas plantas (Barretos 1 e 2). O add() elege a pior fatia (Barretos 2, atencao)
    e _somar_partes_da_usina RECALCULA a causa com um dicionario reduzido — sem o inv_padrao a causa voltava a
    'Normal' com o status em atencao (visto ao vivo em 10/09, primeiro ciclo no ar)."""
    r1 = _row(usina="Barretos 1 (83)", plant_id=297410, sem_visao=False, stringbox=True, strings_ativas=120, str_esp=None,
              qtd_inversores=20, inv_padrao={"status": "ok", "dia": "2026-09-09", "alertas": [], "cronicos": ["Inversor 1.3"]})
    r2 = _row(usina="Barretos 2 (83)", plant_id=297415, sem_visao=False, stringbox=True, strings_ativas=24, str_esp=None,
              qtd_inversores=20, inv_padrao={"status": "atencao", "dia": "2026-09-09", "cronicos": [],
                                             "alertas": [{"inv": "Inversor 2.7", "status": "atencao", "razao": 88.0, "base": 98.8, "delta": -10.8}]})
    i1, i2 = app._macro_item("API PV", r1), app._macro_item("API PV", r2)
    assert i2["status"] == "atencao" and "Inversor 2.7" in i2["causa"]
    app._somar_partes_da_usina(i2, [i1, i2])
    assert i2["status"] == "atencao" and i2["n_partes"] == 2 and i2["qtd_inversores"] == 40
    assert "Inversor 2.7" in i2["causa"], i2["causa"]
