# -*- coding: utf-8 -*-
"""O vermelho falso com pouca luz (28/12/2026).

A Ribeirão Cascalheiras ficou vermelha das 08:54 às 09:03 com "114 string(s) abaixo do esperado", sem defeito nenhum: às
08:49 os nove inversores davam de 11 a 15 kW com as strings a ~0,49 A. Quem passou do piso de 0,5 A contou; os outros cinco
geravam igual e deviam as strings inteiras. Às 09:04 eram 200 de 200. A mesma coisa em 27/12, no banco da Thopen: no
amanhecer, no temporal da tarde e no pôr do sol. O Levi, em 28/12: "Pode corrigir".

Pouca luz é a usina gerando com a corrente típica abaixo de 1 A E abaixo de 1 kW por string. Nela:
  - com a típica abaixo de 0,5 A e todos gerando parecido, ninguém é julgado: "Baixa irradiância", como já era com nenhuma ativa;
  - senão, sai da conta (ativas e esperadas) o inversor abaixo de 0,5 A que gera COMO OS VIZINHOS, e a linha diz quantos são.
Quem gera menos da metade dos vizinhos está com defeito e segue devendo as strings, com muita ou pouca luz.

As leituras são as das fontes nesses dias. Cada teste diz o que a tela mostrava.
"""
import json
from datetime import datetime

import pytest

import app
import test_sala_acomp_sobrando_14_12 as _ac
from test_depara_tabela_telas import _node as _depara
from test_sala_aba_usina_27_12 import _grupo, _tela
from test_sala_estacao_acompanha_a_volta_27_12 import NODE, _pagina
from test_status_sala_28_12 import Sala

Z = [0.0]
LUZ_1 = "1 inversor(es) com pouca luz (14 strings fora da conta)"

# ── as leituras ───────────────────────────────────────────────────────────────
RIBEIRAO = {                                                   # API PV, 28/12/2026 08:49
    "Inversor 1.1": (15.07, [0.91, 0.44, 0.46, 0.46, 0.7, 0.45, 0.45, 0.45, 0.0, 0.87, 0.44, 0.47, 0.44, 0.0, 0.85, 0.44, 0.46, 0.46, 0.84, 0.46, 0.44, 0.49, 0.0, 0.87, 0.47, 0.48, 0.43, 0.0]),
    "Inversor 1.2": (15.57, [0.81, 0.48, 0.52, 0.5, 0.0, 0.48, 0.48, 0.5, 0.67, 0.79, 0.49, 0.51, 0.47, 0.0, 0.72, 0.47, 0.47, 0.49, 0.75, 0.49, 0.51, 0.5, 0.0, 0.8, 0.48, 0.52, 0.48, 0.0]),
    "Inversor 1.3": (15.44, [0.89, 0.45, 0.5, 0.49, 0.7, 0.46, 0.49, 0.5, 0.0, 0.82, 0.47, 0.52, 0.48, 0.0, 0.87, 0.46, 0.48, 0.5, 0.84, 0.46, 0.48, 0.48, 0.0, 0.82, 0.47, 0.49, 0.49, 0.0]),
    "Inversor 1.4": (11.29, [0.75, 0.46, 0.51, 0.0, 0.62, 0.5, 0.49, 0.0, 0.0, 0.84, 0.49, 0.52, 0.0, 0.0, 0.78, 0.5, 0.51, 0.0, 0.78, 0.53, 0.51, 0.0, 0.0, 0.74, 0.52, 0.52, 0.0, 0.0]),
    "Inversor 1.5": (14.39, [0.92, 0.47, 0.47, 0.48, 0.77, 0.47, 0.47, 0.46, 0.0, 0.86, 0.48, 0.5, 0.47, 0.0, 0.87, 0.44, 0.46, 0.48, 0.87, 0.48, 0.49, 0.49, 0.0, 0.8, 0.45, 0.0, 0.0, 0.0]),
    "Inversor 1.6": (14.13, [0.95, 0.44, 0.44, 0.45, 0.78, 0.47, 0.44, 0.48, 0.12, 0.95, 0.46, 0.45, 0.44, 0.0, 0.88, 0.46, 0.44, 0.45, 0.91, 0.48, 0.44, 0.46, 0.0, 0.81, 0.44, 0.0, 0.0, 0.11]),
    "Inversor 1.7": (14.22, [0.85, 0.45, 0.49, 0.5, 0.69, 0.0, 0.48, 0.51, 0.67, 0.83, 0.5, 0.53, 0.55, 0.0, 0.91, 0.52, 0.47, 0.47, 0.82, 0.47, 0.47, 0.51, 0.0, 0.8, 0.46, 0.0, 0.0, 0.0]),
    "Inversor 1.8": (14.21, [0.8, 0.48, 0.51, 0.5, 0.62, 0.51, 0.5, 0.52, 0.0, 0.79, 0.51, 0.5, 0.5, 0.0, 0.8, 0.49, 0.5, 0.49, 0.79, 0.5, 0.46, 0.5, 0.01, 0.81, 0.47, 0.0, 0.0, 0.16]),
    "Inversor 1.9": (14.33, [0.96, 0.42, 0.46, 0.46, 0.82, 0.46, 0.48, 0.5, 0.0, 1.01, 0.43, 0.46, 0.42, 0.0, 0.86, 0.42, 0.46, 0.47, 0.89, 0.45, 0.45, 0.45, 0.0, 0.94, 0.46, 0.0, 0.0, 0.0]),
}
ESP_RIBEIRAO = [24, 24, 24, 18, 22, 22, 22, 22, 22]

SANTAREM_2 = {                                                 # banco da Thopen, 27/12/2026 07:10; o 2.7 está parado o dia todo
    "Inversor 2.1": (7.61, Z * 9 + [0.73] + Z * 18),
    "Inversor 2.2": (6.96, [0.39, 0.2, 0.21, 0.27, 0.31, 0.21, 0.24, 0.27, 0.45, 0.75, 0.23, 0.26, 0.0, 0.02, 0.42, 0.19, 0.23, 0.25, 0.41, 0.0, 0.14, 0.18, 0.27, 0.45, 0.23, 0.26, 0.25, 0.36]),
    "Inversor 2.3": (7.6, [0.1, 0.33, 0.32, 0.33, 0.06, 0.33, 0.3, 0.35, 0.43, 0.53, 0.31, 0.33, 0.0, 0.0, 0.14, 0.3, 0.32, 0.31, 0.13, 0.0, 0.32, 0.33, 0.34, 0.15, 0.27, 0.26, 0.25, 0.36]),
    "Inversor 2.4": (6.78, [0.5, 0.17, 0.17, 0.22, 0.35, 0.21, 0.19, 0.25, 0.45, 0.76, 0.2, 0.2, 0.0, 0.0, 0.48, 0.19, 0.18, 0.23, 0.45, 0.0, 0.14, 0.17, 0.29, 0.44, 0.21, 0.21, 0.25, 0.33]),
    "Inversor 2.5": (7.43, Z * 9 + [0.63] + Z * 18),
    "Inversor 2.6": (7.65, [0.56, 0.17, 0.17, 0.22, 0.4, 0.0, 0.2, 0.24, 0.44, 0.74, 0.19, 0.24, 0.24, 0.02, 0.42, 0.2, 0.18, 0.25, 0.42, 0.21, 0.22, 0.25, 0.37, 0.45, 0.19, 0.25, 0.24, 0.37]),
    "Inversor 2.7": (0.0, Z * 28),
    "Inversor 2.8": (7.78, Z * 9 + [0.74] + Z * 18),
    "Inversor 2.9": (7.68, [0.22, 0.24, 0.28, 0.3, 0.2, 0.0, 0.29, 0.3, 0.42, 0.61, 0.25, 0.3, 0.28, 0.0, 0.23, 0.26, 0.28, 0.31, 0.23, 0.27, 0.29, 0.3, 0.36, 0.26, 0.29, 0.28, 0.31, 0.34]),
    "Inversor 2.10": (7.58, Z * 9 + [0.64] + Z * 18),
}
ESP_SANTAREM_2 = [20, 20, 20, 20, 20, 21, 21, 21, 21, 20]

SANTO_INACIO = {                                               # banco da Thopen, 27/12/2026 14:50, no temporal: só o 1.6 abaixo de 0,5 A
    "Inversor 1.1": (10.27, [0.63, 0.69, 0.58, 0.58, 0.42, 0.59, 0.42, 0.52, 0.65, 0.59, 0.62, 0.0, 0.67, 0.0, 0.78, 0.0, 0.54] + Z * 11),
    "Inversor 1.2": (10.37, [0.45, 0.74, 0.53, 0.66, 0.53, 0.52, 0.65, 0.58, 0.68, 0.47, 0.5, 0.0, 0.52, 0.0, 0.76, 0.0, 0.59] + Z * 11),
    "Inversor 1.3": (10.03, [0.56, 0.63, 0.56, 0.51, 0.55, 0.65, 0.61, 0.65, 0.56, 0.44, 0.48, 0.0, 0.67, 0.0, 0.68, 0.0, 0.48] + Z * 11),
    "Inversor 1.4": (11.19, [0.81, 0.95, 0.75, 0.71, 0.48, 0.49, 0.55, 0.71, 0.63, 0.63, 0.42, 0.0, 0.63, 0.0, 0.54, 0.0, 0.48] + Z * 11),
    "Inversor 1.5": (9.97, [0.61, 0.66, 0.66, 0.44, 0.53, 0.65, 0.55, 0.63, 0.58, 0.56, 0.55, 0.0, 0.51, 0.0, 0.6, 0.0, 0.6] + Z * 11),
    "Inversor 1.6": (7.77, [0.41, 0.4, 0.52, 0.32, 0.33, 0.53, 0.41, 0.44, 0.39, 0.44, 0.33, 0.0, 0.52, 0.0, 0.64, 0.0, 0.49] + Z * 11),
    "Inversor 1.7": (10.16, [0.61, 0.65, 0.68, 0.6, 0.62, 0.66, 0.6, 0.66, 0.63, 0.44, 0.48, 0.0, 0.53, 0.0, 0.67, 0.0, 0.57] + Z * 11),
    "Inversor 1.8": (10.23, [0.58, 0.69, 0.55, 0.55, 0.45, 0.61, 0.52, 0.57, 0.64, 0.45, 0.48, 0.0, 0.49, 0.0, 0.74, 0.0, 0.63] + Z * 11),
}

IPIXUNA_1 = {                                                  # banco da Thopen, 27/12/2026 ~10:32: o 1.2 é fraco de verdade
    "Inversor 1.1": (30.05, [3.51, 3.35, 3.45, 3.4, 3.49, 0.19, 3.5, 0.0, 0.0, 3.4, 0.0, 3.5, 3.33, 0.04, 3.48, 3.74, 0.03, 3.45] + Z * 10),
    "Inversor 1.2": (2.46, [0.56, 0.33, 1.1, 0.04, 0.0, 0.0, 0.0, 0.0, 0.31, 0.08, 0.0, 0.0, 0.47, 0.14] + Z * 14),
    "Inversor 1.3": (30.47, [3.52, 3.17, 3.17, 3.12, 3.05, 0.04, 2.88, 0.03, 3.01, 3.07, 2.82, 0.02, 2.8, 2.65, 3.07, 0.04, 2.97, 0.03] + Z * 10),
    "Inversor 1.4": (31.47, [3.38, 3.33, 3.19, 3.29, 3.07, 0.02, 3.16, 0.03, 3.32, 3.05, 3.3, 0.03, 3.22, 0.05, 2.79, 2.62, 0.05, 3.17] + Z * 10),
}
ESP_IPIXUNA_1 = [12, 12, 13, 13]


@pytest.fixture
def sala(monkeypatch):
    return Sala(monkeypatch)


def _diz(u):
    return u["status"], u["causa"], u["strings_faltando"]


# ── o caso: a usina inteira na penumbra ───────────────────────────────────────
def _ribeirao(sala, freeze_now):
    freeze_now("2026-12-28 08:54:00")
    sala.estado("Ribeirão Cascalheiras", "Mato Grosso")
    return sala.api_pv(28127, "Ribeirão Cascalheiras", RIBEIRAO, "2026-12-28 08:49", ESP_RIBEIRAO)


def test_ribeirao_no_amanhecer_nublado_nao_fica_vermelha(sala, freeze_now):
    linha = _ribeirao(sala, freeze_now)
    assert (linha["strings_ativas"], linha["str_esp"]) == (0, 200), "ninguém conta string a 0,49 A; as 200 do cadastro seguem lá"
    u = sala.agora()["Ribeirão Cascalheiras"]
    assert _diz(u) == ("ok", "Baixa irradiância", 0), 'era ("critico", "114 string(s) abaixo do esperado", 114)'
    assert u["sem_luz"] is True, "a usina aberta não reconta a linha"
    assert [i["ativas"] for i in linha["inv_resumo"]] == [None] * 9, "o Modo de-para diz pouca luz, e não 0 de 28"


def test_ribeirao_aberta_diz_a_mesma_coisa(sala, freeze_now):
    """O detalhe com as mesmas leituras: os nove inversores neutros, com as correntes à vista."""
    _ribeirao(sala, freeze_now)
    sala.mp.setattr(app, "_plants_cache", {"ts": 9e12, "data": [{"id": 28127, "nome": "Ribeirão Cascalheiras"}]})
    sala.mp.setattr(app, "_pv_devs_guardados", app._pv_plant_devices)
    invs = app._pv_plant_inversores_busca(28127, force=True, records=sala.recs, so_cache=True)
    assert len(invs) == 9
    for i in invs:
        assert (i["rampa"], i["strings_ativas"], i["diferenca"], i["desligado"]) == (True, None, None, False), i["nome"]
        assert {s["status"] for s in i["strings"]} == {"inativa"}, "nenhuma string julgada: nem gerando, nem sem corrente"
        assert max(s["corrente"] for s in i["strings"]) > 0.7, "as correntes continuam lá"


def test_santarem_2_no_amanhecer_so_o_inversor_parado(sala, freeze_now):
    """07:10 de 27/12: quatro inversores mandavam uma entrada só com corrente (0,7 A) e 27 a zero, gerando 7,6 kW como os outros."""
    freeze_now("2026-12-27 07:10:30")
    sala.estado("Santarém 2", "Pará")
    linha = sala.banco(318, "Santarém 2", SANTAREM_2, "2026-12-27 07:10", ESP_SANTAREM_2)
    assert linha["inv_desligados_nomes"] == ["Inversor 2.7"] and linha["strings_fora"] == 21
    assert _diz(sala.agora()["Santarém 2"]) == ("critico", "Baixa irradiância · 1 inversor(es) desligado(s)", 0), \
        'era "1 inversor(es) parado(s) · 179 string(s) abaixo do esperado"'


# ── o inversor que ainda não chegou à corrente mínima, com os outros já contando ──────────────────
def _santo_inacio(sala, freeze_now):
    freeze_now("2026-12-27 14:50:30")
    sala.estado("Santo Inácio XII", "Paraná")
    return sala.banco(327, "Santo Inácio XII", SANTO_INACIO, "2026-12-27 14:50", [14] * 8)


def test_santo_inacio_no_temporal_tira_da_conta_so_o_que_esta_com_pouca_luz(sala, freeze_now):
    linha = _santo_inacio(sala, freeze_now)
    assert (linha["strings_ativas"], linha["str_esp"], linha["diferenca"]) == (98, 98, 0), "era 98 de 112, −14"
    assert (linha["inv_pouca_luz"], linha["strings_pouca_luz"]) == (["Inversor 1.6"], 14), "as 14 têm de aparecer em algum lugar"
    assert linha["inv_desligados"] == 0 and linha["strings_fora"] == 0, "ele gera 7,8 kW: não é inversor desligado"
    u = sala.agora()["Santo Inácio XII"]
    assert _diz(u) == ("ok", LUZ_1, 0), 'era ("critico", "14 string(s) abaixo do esperado", 14)'
    assert app._entrada_tr_strings_de(u)["strings_pouca_luz"] == 14, "o número chega à Sala"


def test_santo_inacio_aberta_mostra_o_inversor_neutro(sala, freeze_now):
    """O banco dizia "desligado" no inversor a 7,8 kW, e a rota do detalhe reclassifica as strings: as duas têm de concordar."""
    _santo_inacio(sala, freeze_now)
    with app.app.test_request_context("/api/pg/plant/327"):
        invs = {i["nome"]: i for i in app.api_pg_plant(327).get_json()["inversores"]}
    i = invs["Inversor 1.6"]
    assert (i["rampa"], i["strings_ativas"], i["diferenca"], i["desligado"], i["fora_da_conta"]) == (True, None, None, False, False)
    assert {s["status"] for s in i["strings"]} == {"inativa"}
    outros = [x for n, x in invs.items() if n != "Inversor 1.6"]
    assert all(x["strings_ativas"] == 14 and x["diferenca"] == 0 and not x.get("rampa") for x in outros)


def _pela_api_pv(sala, freeze_now, inversores=None, esperadas=None, **kw):
    """As leituras da Santo Inácio XII como se viessem pela API PV → (linha, inversores da usina aberta)."""
    freeze_now("2026-12-27 14:50:30")
    sala.estado("Usina API PV Teste", "Paraná")
    inversores = inversores or SANTO_INACIO
    sala.api_pv(32701, "Usina API PV Teste", inversores, "2026-12-27 14:50", esperadas or [14] * len(inversores), **kw)
    return _abre_api_pv(sala, 32701, "Usina API PV Teste")


def _abre_api_pv(sala, pid, usina):
    """A linha e a usina aberta com as leituras que estão em `sala.recs`."""
    sala.mp.setattr(app, "_plants_cache", {"ts": 9e12, "data": [{"id": pid, "nome": usina}]})
    sala.mp.setattr(app, "_pv_devs_guardados", app._pv_plant_devices)
    app._cache["payload"]["rows"][:] = [app.build_summary({"id": pid, "nome": usina}, sala.recs)]
    return app._cache["payload"]["rows"][0], app._pv_plant_inversores_busca(pid, force=True, records=sala.recs, so_cache=True)


def test_na_api_pv_tambem_sai_so_o_que_esta_com_pouca_luz(sala, freeze_now):
    """A linha e a usina aberta tiram o 1.6, com as 14 dele, e mais ninguém."""
    linha, invs = _pela_api_pv(sala, freeze_now)
    assert (linha["strings_ativas"], linha["str_esp"], linha["diferenca"]) == (98, 98, 0)
    assert (linha["inv_pouca_luz"], linha["strings_pouca_luz"], linha["rampa"]) == (["Inversor 1.6"], 14, False)
    assert _diz(sala.agora()["Usina API PV Teste"]) == ("ok", LUZ_1, 0)
    invs = {i["nome"]: i for i in invs}
    i = invs.pop("Inversor 1.6")
    assert (i["rampa"], i["strings_ativas"], i["diferenca"], i["desligado"]) == (True, None, None, False)
    assert all(x["strings_ativas"] == 14 and x["diferenca"] == 0 and not x["rampa"] for x in invs.values())


# ── o defeito não se esconde atrás da pouca luz ───────────────────────────────
TRAVADO = (2.46, [0.21, 0.2, 0.22, 0.19, 0.2, 0.2, 0.21, 0.23, 0.2, 0.2, 0.19, 0.0, 0.2, 0.0, 0.2, 0.0, 0.2] + Z * 11)


@pytest.mark.parametrize("fonte", ["banco", "api_pv"])
def test_o_inversor_travado_continua_vermelho_com_pouca_luz(sala, freeze_now, fonte):
    """O 1.4 a 2,5 kW com os vizinhos a 10: mesmo no temporal ele gera menos da metade dos outros, e deve as 14. O 1.6, a 7,8 kW, sai."""
    invs = dict(SANTO_INACIO, **{"Inversor 1.4": TRAVADO})
    if fonte == "api_pv":
        linha, abertos = _pela_api_pv(sala, freeze_now, invs)
        nome = "Usina API PV Teste"
    else:
        freeze_now("2026-12-27 14:50:30")
        sala.estado("Santo Inácio XII", "Paraná")
        linha, nome = sala.banco(327, "Santo Inácio XII", invs, "2026-12-27 14:50", [14] * 8), "Santo Inácio XII"
        with app.app.test_request_context("/api/pg/plant/327"):
            abertos = app.api_pg_plant(327).get_json()["inversores"]
    assert (linha["strings_ativas"], linha["str_esp"], linha["inv_pouca_luz"]) == (84, 98, ["Inversor 1.6"])
    assert _diz(sala.agora()[nome]) == ("critico", "14 string(s) abaixo do esperado · " + LUZ_1, 14)
    assert {i["nome"]: i["diferenca"] for i in abertos if i["diferenca"]} == {"Inversor 1.4": -14}, "a usina aberta diz o mesmo"


@pytest.mark.parametrize("fonte", ["banco", "api_pv"])
def test_o_inversor_mudo_desde_cedo_nao_e_pouca_luz(sala, freeze_now, fonte):
    """A leitura do 1.6 é das 07:20: a corrente baixa é a do amanhecer, e nada diz dele às 14:50. Segue na conta, como sempre foi."""
    horas = {"Inversor 1.6": "2026-12-27 07:20"}
    if fonte == "api_pv":
        linha, _invs = _pela_api_pv(sala, freeze_now, horas=horas)
    else:
        freeze_now("2026-12-27 14:50:30")
        linha = sala.banco(327, "Santo Inácio XII", SANTO_INACIO, "2026-12-27 14:50", [14] * 8, horas=horas)
    assert (linha["strings_ativas"], linha["str_esp"], linha["diferenca"], linha["inv_pouca_luz"]) == (98, 112, -14, [])


def test_o_ultimo_aviso_sem_potencia_nao_separa_a_linha_da_usina_aberta(sala, freeze_now):
    """O 1.6 manda um último registro só com a energia do dia: a corrente vem do anterior, e a potência que vale é a dele também."""
    _pela_api_pv(sala, freeze_now)
    sala.recs.append({"idefinversor": 6, "tsleitura_new": "2026-12-27 14:52:00", "conteudojson": json.dumps({"Eday": 101.0, "Temp": 30.0})})
    linha, invs = _abre_api_pv(sala, 32701, "Usina API PV Teste")
    assert (linha["strings_ativas"], linha["str_esp"], linha["inv_pouca_luz"]) == (98, 98, ["Inversor 1.6"])
    assert [i["nome"] for i in invs if i["rampa"]] == ["Inversor 1.6"] and sum(i["diferenca"] or 0 for i in invs) == 0


def test_na_penumbra_o_ultimo_aviso_sem_potencia_nao_vira_usina_sem_producao(sala, freeze_now):
    """O mesmo registro sem corrente e sem potência, agora nos nove inversores da Ribeirão às 08:53."""
    _ribeirao(sala, freeze_now)
    sala.recs += [{"idefinversor": r["idefinversor"], "tsleitura_new": "2026-12-28 08:53:00", "conteudojson": json.dumps({"Eday": 20.0, "Temp": 25.0})}
                  for r in list(sala.recs)]
    _linha, invs = _abre_api_pv(sala, 28127, "Ribeirão Cascalheiras")
    assert _diz(sala.agora()["Ribeirão Cascalheiras"]) == ("ok", "Baixa irradiância", 0)
    assert all(i["rampa"] and i["active_power"] > 11 for i in invs)


def test_as_esperadas_de_quem_sai_sao_as_dele_e_nao_a_media_da_usina(sala, freeze_now):
    """A Morada Nova (conta oem@, sem a lista de dispositivos): dois inversores têm 6 strings e os outros, 19 ou 20. Com os dois
    pequenos em pouca luz, descontar a média (16 cada) sobrava 20 strings, e as 10 paradas do INVERSOR01 saíam "Normal"."""
    freeze_now("2026-12-27 17:10:30")
    sala.estado("MORADA NOVA", "Ceará")
    ids, esp = [388162, 388159, 388158, 388165, 388161, 388163, 388160, 402513], [19, 19, 19, 20, 20, 19, 6, 6]
    invs = {f"INVERSOR0{k}": (e * .6, [.44 if e == 6 else .62] * e) for k, e in enumerate(esp, 1)}
    invs["INVERSOR01"] = (11.4, [.62] * 9 + Z * 10)
    sala.api_pv(18766373, "MORADA NOVA", invs, "2026-12-27 17:10", esp)
    sala.mp.setattr(app, "_pv_plant_devices", lambda p: [])               # a conta não lê o plant_devices
    sala.mp.setattr(app, "_pv_dev_names", lambda p, t: {})
    for r, i in zip(sala.recs, ids):
        r["idefinversor"] = i
    linha, abertos = _abre_api_pv(sala, 18766373, "MORADA NOVA")
    assert (linha["strings_ativas"], linha["str_esp"], linha["diferenca"]) == (106, 116, -10), "era 106 de 96: +10"
    assert (linha["inv_pouca_luz"], linha["strings_pouca_luz"]) == (["INVERSOR07", "INVERSOR08"], 12)
    assert sum(i["diferenca"] or 0 for i in abertos) == -10 and sum(bool(i["rampa"]) for i in abertos) == 2


# ── String Box e usina sem cadastro: a conta que já existia ───────────────────
def _combiner(sala, freeze_now, amps, kw):
    """A usina String Box: o inversor não manda corrente por string, e a combiner manda (`amps` por inversor; None = não responde)."""
    def ler(_pid, i):
        return None if amps[i - 1] is None else {"strings": [(f"Ipv{s}", amps[i - 1]) for s in range(1, 15)]}
    _pela_api_pv(sala, freeze_now, {f"Inversor 1.{k}": (p, Z) for k, p in enumerate(kw, 1)})
    sala.mp.setattr(app, "_combiner_strings", ler)
    sala.mp.setattr(app, "_combiner_guardada", ler)
    sala.mp.setattr(app, "_falhas_combiner", lambda plant: None)
    return _abre_api_pv(sala, 32701, "Usina API PV Teste")


def test_a_string_box_nao_desconta_duas_vezes(sala, freeze_now):
    """O 1.6 da String Box já saía da conta pela rampa dela: as 14 não saem de novo pela pouca luz."""
    linha, invs = _combiner(sala, freeze_now, [.6] * 5 + [.44] + [.6] * 2, [10.0] * 5 + [8.0] + [10.0] * 2)
    assert (linha["strings_ativas"], linha["str_esp"], linha["diferenca"]) == (98, 98, 0)
    assert [i["nome"] for i in invs if i["rampa"]] == ["Inversor 1.6"]


def test_a_string_box_em_pouca_luz_nao_esconde_o_inversor_parado(sala, freeze_now):
    """A Sarandi 1 em 28/12: a combiner não responde por 10 dos 20 inversores. O 1.8, parado, é um desses, e a usina em pouca luz
    só olha os desligados da conta. A String Box segue com a régua que ela já tinha: quem não chegou à corrente mínima sai."""
    sala.mp.setattr(app, "STRING_BOX", {"Usina API PV Teste"})
    linha, invs = _combiner(sala, freeze_now, [.55, .53, .48, .45, .44, None, None, None], [6.1, 5.9, 5.6, 5.2, 5.0, 5.5, 5.4, 0.0])
    assert (linha["strings_ativas"], linha["str_esp"]) == (28, 28)
    assert _diz(sala.agora()["Usina API PV Teste"]) == ("critico", "1 inversor(es) parado(s)", 0)
    assert [i["nome"] for i in invs if i["rampa"]] == ["Inversor 1.3", "Inversor 1.4", "Inversor 1.5"]


def test_a_combiner_a_zero_com_a_usina_a_90_kw_e_falta_de_visao(sala, freeze_now):
    linha, invs = _combiner(sala, freeze_now, [0.0] * 4, [90.0] * 4)
    assert linha["sem_visao"] is True and all(i["sem_visao"] and not i["rampa"] for i in invs)
    assert sala.agora()["Usina API PV Teste"]["causa"].startswith("Sem visão por string")


def test_um_inversor_sem_visao_nao_esconde_o_parado_na_penumbra(sala, freeze_now):
    """Seis inversores a 0,4 A, um que gera sem mandar a corrente das strings (1.7) e um parado (1.8). A linha saía verde, "Sem
    visão por string", por causa de um só; a usina aberta já dizia que o 1.8 estava desligado."""
    invs = {f"Inversor 1.{k}": (8.0, [.4] * 14) for k in range(1, 7)}
    invs.update({"Inversor 1.7": (8.0, Z * 14), "Inversor 1.8": (0.0, Z * 14)})
    linha, abertos = _pela_api_pv(sala, freeze_now, invs)
    assert _diz(sala.agora()["Usina API PV Teste"]) == ("critico", "Baixa irradiância · 1 inversor(es) desligado(s)", 0)
    assert linha["inv_desligados_nomes"] == ["Inversor 1.8"] == [i["nome"] for i in abertos if i["desligado"]]


def test_a_usina_sem_as_esperadas_no_cadastro_segue_sem_diferenca(sala, freeze_now):
    _pela_api_pv(sala, freeze_now)
    sala.mp.setitem(app.ESPERADO, "Usina API PV Teste", {})
    sala.mp.setitem(app.ESPERADO_INV, "Usina API PV Teste", {})
    linha, _invs = _abre_api_pv(sala, 32701, "Usina API PV Teste")
    assert (linha["strings_ativas"], linha["str_esp"], linha["diferenca"]) == (98, None, None)


def test_o_inversor_fraco_de_verdade_continua_vermelho(sala, freeze_now):
    """A Ipixuna 1: o 1.2 a 2,5 kW e 0,47 A, com os outros a 30 kW e 3,4 A. Há luz: é defeito, e deve as strings."""
    freeze_now("2026-12-27 10:33:30")
    sala.estado("Ipixuna 1", "Pará")
    linha = sala.banco(308, "Ipixuna 1", IPIXUNA_1, "2026-12-27 10:33", ESP_IPIXUNA_1)
    assert linha["diferenca"] == -12 and not linha.get("inv_pouca_luz")
    assert _diz(sala.agora()["Ipixuna 1"]) == ("critico", "12 string(s) abaixo do esperado", 12)


def test_string_sem_corrente_continua_contando_com_pouca_luz(sala, freeze_now):
    """O 1.6 sai da conta, e a string parada de outro inversor, que já tem corrente para ser julgado, não some com ele."""
    freeze_now("2026-12-27 14:50:30")
    sala.estado("Santo Inácio XII", "Paraná")
    kw, amps = SANTO_INACIO["Inversor 1.3"]
    linha = sala.banco(327, "Santo Inácio XII", dict(SANTO_INACIO, **{"Inversor 1.3": (kw, [0.0] + amps[1:])}), "2026-12-27 14:50", [14] * 8)
    assert (linha["strings_ativas"], linha["str_esp"], linha["diferenca"]) == (97, 98, -1)
    assert _diz(sala.agora()["Santo Inácio XII"]) == ("atencao", "1 string(s) abaixo do esperado · " + LUZ_1, 1)


# ── a régua ──────────────────────────────────────────────────────────────────
N4 = [False] * 4


@pytest.mark.parametrize("kw,amps,esp,fora,toda", [
    ([15, 15, 14, 14], [.52, .53, .46, .51], 20, [False, False, True, False], False),         # um abaixo, os outros contam
    ([15, 15, 14, 14], [.52, .44, .46, .45], 20, [True] * 4, True),                            # a usina na penumbra: ninguém conta
    ([15, 15, 14, 14], [1.2, 1.3, .46, 1.1], 20, N4, False),                                   # há luz: o de 0,46 A é defeito
    ([15, 15, 14, 14], [.9, .95, .0, .9], 20, [False, False, True, False], False),             # gera com todas as entradas a zero, na pouca luz
    ([15, 15, 0.1, 14], [.6, .6, .3, .6], 20, N4, False),                                      # parado: é inversor desligado, outra conta
    ([0.3, 0.2, 0.3, 0.1], [.3, .4, .3, .3], 20, N4, False),                                   # usina parada com corrente de retorno
    ([None] * 4, [.3, .6, .3, .3], 20, N4, False),                                             # sem potência não dá para dizer que gera
    ([15, 15, 14, 14], [.6, None, .46, .6], 20, [False, False, True, False], False),           # None = sem corrente por string na fonte
    ([15, 15, 14, 14], [None] * 4, 20, N4, False),
    ([15, 0, 0, 0], [.4, 0, 0, 0], 20, N4, False),                                             # a maioria parada não é pouca luz: segue devendo
    # quem gera bem menos que os vizinhos não sai: um travado; um travado no amanhecer; dois de três travados, com o bom a 26 kW
    ([15, 15, 2.46, 14], [.6, .62, .2, .6], 20, N4, False),
    ([15, 15, 2.46, 14], [.44, .52, .2, .45], 20, [True, False, False, True], False),
    ([2.46, 26, 2.5], [.2, 2.91, .2], 20, [False] * 3, False),
    ([9, 9, 2.46, 9], [.4, .42, .1, .41], 20, [True] * 4, True),                               # ninguém chegou a 0,5 A: como já era, "Baixa irradiância"
    ([60, 60, 60, 60], [0, 0, 0, 0], 14, N4, False),                                           # os canais a zero com a usina a 4 kW por string: não é a luz
    # a Aruanã às 09:20 de 22/12: seis religando depois de uma queda, com quatro a 100 kW ou mais. Há sol
    ([2.24, 3.13, 190.53, 246.89, 227.04, 3.14, 4.78, 7.24, 2.27, 99.99], [.59, .28, 8.3, 12.91, 11.91, .29, .34, .34, .34, 4.51], 20, [False] * 10, False),
    # a Caxambu em 27/12, às 17:20 e às 05:50: as leituras de pouca luz com os inversores mais diferentes entre si
    ([11.52, 12.4, 12.59, 24.85, 10.67, 11.32], [.44, .48, .45, 1.08, .5, .4], [21, 21, 21, 19, 21, 21], [True] * 6, True),
    ([16.5, 16.03, 18.12, 9.75, 17.96, 17.61], [.61, .67, .64, .37, .69, .64], [21, 21, 21, 19, 21, 21], [False] * 3 + [True] + [False] * 2, False),
    # quem diz da luz é a maioria dos inversores lidos: com o bom sem potência na leitura, o fraco sozinho não faz a penumbra
    ([5, None], [.25, 9], 20, [False] * 2, False), ([5, None, None, None, None], [.25, 9, 9, 9, 9], 20, [False] * 5, False),
    ([5], [.3], 10, [True], True),                                                             # a usina de um inversor só
    ([15, 15, 0.0, 14], [.44, .52, 0.0, .45], 20, [True, True, False, True], True),            # na penumbra o parado segue parado
    ([1.7, 1.7, 1.7, 2.05], [.3, .31, .29, .52], 16, [True] * 4, True),                        # todos perto do piso de 2 kW, iguais: geram
    # as esperadas: sem as de um, vale a mediana das outras; sem nenhuma, não há como comparar
    ([15, 15, 14, 14], [.52, .53, .46, .51], [20, 20, None, 20], [False, False, True, False], False),
    ([5, 5, 20, 4.8], [.6, .6, .6, .4], [10, 10, 40, None], [False, False, False, True], False),
    ([15, 15, 14, 14], [.52, .53, .46, .51], None, N4, False),
    # os limites
    ([5, 5, 5, 5], [.6, .6, .5, .6], 10, N4, False), ([5, 5, 5, 5], [.6, .6, .49, .6], 10, [False, False, True, False], False),      # 0,5 A já conta
    ([5, 5, 5, 5], [.5, .5, .4, .5], 10, [False, False, True, False], False),                                                        # e na típica também
    ([5, 5, 5, 5], [1, 1, .4, 1], 10, N4, False), ([5, 5, 5, 5], [.99, .99, .4, .99], 10, [False, False, True, False], False),       # 1 A é luz
    ([10, 10, 10, 10], [.6, .6, .4, .6], 10, N4, False), ([9.9] * 4, [.6, .6, .4, .6], 10, [False, False, True, False], False),      # 1 kW por string é luz
    ([5, 5, 2.5, 5], [.6, .6, .4, .6], 10, [False, False, True, False], False), ([5, 5, 2.4, 5], [.6, .6, .4, .6], 10, N4, False),   # metade da mediana
    ([7.5, 2.5, 2.5, 2.5], [1.2, .45, .45, .45], 10, [True] * 4, True),                                                              # um terço do melhor
    ([7.5, 2.5, 2.5, 2.4], [1.2, .45, .45, .45], 10, [False, True, True, False], False),
])
def test_a_regua(kw, amps, esp, fora, toda):
    assert app._inv_em_pouca_luz(kw, amps, esp if isinstance(esp, list) else [esp] * len(kw)) == (fora, toda)


@pytest.mark.parametrize("hora,fora", [("2026-12-27 14:20:00", True), ("2026-12-27 14:19:00", False), (datetime(2026, 12, 27, 7, 20), False),
                                        ("2026-12-27T14:45:00-03:00", True), (None, True), ("", True)])
def test_a_leitura_velha_de_um_inversor_nao_diz_da_luz_de_agora(hora, fora):
    """Mais de 30 min atrás da leitura mais nova da usina, na hora da fonte. Sem hora, vale a leitura."""
    assert app._inv_em_pouca_luz([15, 15, 14, 14], [.52, .53, .46, .51], [20] * 4, ["2026-12-27 14:50:00"] * 2 + [hora, "2026-12-27 14:50:00"]) \
        == ([False, False, fora, False], False)


def test_com_os_outros_mudos_o_fraco_sozinho_nao_faz_a_penumbra():
    """Dois inversores, sol das 11:50: o bom calou às 10:40 e o fraco lê 5 kW a 0,25 A. Ele não pode decidir que falta luz."""
    assert app._inv_em_pouca_luz([180, 5], [9, .25], [20, 20], ["2026-12-27 10:40:00", "2026-12-27 11:50:00"]) == ([False, False], False)


def test_o_canal_acima_do_teto_nao_e_corrente_zero(sala, freeze_now):
    """A Sol Maior GD V às 08:00 de 22/12: cinco inversores de 63 a 149 kW mandando a soma das strings num canal só, acima dos
    32,76 A que a leitura aceita. Não diz nada da luz: a usina seguia "Normal", e não pode virar "Baixa irradiância" o dia todo."""
    freeze_now("2026-12-22 08:02:00")
    sala.estado("Sol Maior GD V", "Mato Grosso")
    sala.api_pv(188, "Sol Maior GD V", {f"Inversor 5.{k}": (kw, [a] + [0] * 7) for k, (kw, a) in enumerate(
        [(136.38, 147.34), (147.73, 159.27), (137.99, 138.17), (63.42, 65.39), (149.0, 157.91)], 1)}, "2026-12-22 08:00", [1] * 5)
    assert _diz(sala.agora()["Sol Maior GD V"]) == ("ok", "Normal", 0)


def test_a_usina_que_parou_nao_fica_verde(sala, freeze_now):
    """Oito inversores a 0,1 kW com 0,3 A de corrente de retorno e um a 9 kW com 0,4 A: parada, e não pouca luz."""
    freeze_now("2026-12-27 14:50:30")
    sala.estado("Usina Parada", "Paraná")
    invs = {f"Inversor 1.{k}": (0.1, [0.3] * 14) for k in range(1, 9)}
    sala.banco(9001, "Usina Parada", dict(invs, **{"Inversor 1.9": (9.0, [0.4] * 14)}), "2026-12-27 14:50", [14] * 9)
    assert sala.agora()["Usina Parada"]["status"] in ("critico", "sem_producao")


# ── as outras fontes: SunOp (a Athon) e o SCADA da Grid ───────────────────────
AMP = {1: 0.62, 2: 0.6, 3: 0.44, 4: 0.61}                      # quatro inversores de 12 strings, todos a ~10 kW; o 3 abaixo de 0,5 A


def _sunop(monkeypatch, freeze_now, amps, kw=None, horas=None, inst="gridco"):
    """`kw` e `horas`: {inversor: valor} de quem não está a 10 kW, ou leu em outra hora."""
    freeze_now("2026-12-27 14:50:30")
    nome, ts, kw = "TST281", {i: (horas or {}).get(i, "2026-12-27T14:50:00") for i in amps}, {**dict.fromkeys(amps, 10.0), **(kw or {})}
    meta = {"inv_strings": {f"INV_{i}": [f"{nome}.INV_{i}.MEDIDAS.STR.I_PV{s}" for s in range(1, 13)] for i in amps},
            "inv_other": {f"INV_{i}": {"P": f"{nome}.INV_{i}.MEDIDAS.P"} for i in amps}, "plant_paths": {}}
    valores = [{"pathname": p, "value": a, "timestamp": ts[i]} for i, a in amps.items() for p in meta["inv_strings"][f"INV_{i}"]]
    valores += [{"pathname": f"{nome}.INV_{i}.MEDIDAS.P", "value": kw[i], "timestamp": ts[i]} for i in amps]

    class _R:
        status_code = 200

        def json(self):
            return valores
    monkeypatch.setitem(app._si(inst)["meta"], nome, meta)
    monkeypatch.setitem(app.ESPERADO_INV, nome, {f"INV_{i}": 12 for i in amps})
    monkeypatch.setattr(app, "_sunop_req", lambda *a, **k: _R())
    monkeypatch.setattr(app, "ensure_sunop_meta", lambda *a, **k: None)
    monkeypatch.setattr(app, "_macro_eh_dia", lambda r: True)
    return app.process_plant_sunop(nome, inst), app._sunop_plant_build(nome, inst)


def _scada(monkeypatch, freeze_now, amps, kw=None):
    freeze_now("2026-12-27 14:50:30")
    kw = {**dict.fromkeys(amps, 10.0), **(kw or {})}
    monkeypatch.setattr(app._sg, "hoje", lambda: "2026-12-27")
    nomes = {str(i): f"Inversor 1.{i}" for i in amps}
    monkeypatch.setitem(app.ESPERADO_INV_DISP, app._nrm("Usina SCADA Teste"), {n: 12 for n in nomes.values()})
    monkeypatch.setattr(app, "_macro_eh_dia", lambda r: True)
    ts = datetime(2026, 12, 27, 14, 50).timestamp()
    leit = [{"equip": str(i), "ok": True, "pot_kw": kw[i], "eday": None, "temp": None, "serial": None, "ts": ts,
             "strings": {s: a for s in range(1, 13)}} for i, a in amps.items()]
    return app._sg_avalia("greenyellow", {"id": "teste", "usina": "Usina SCADA Teste", "inversores": nomes}, leit)


@pytest.mark.parametrize("fonte", [_sunop, _scada])
def test_as_outras_fontes_tiram_da_conta_o_inversor_com_pouca_luz(monkeypatch, freeze_now, fonte):
    linha, invs = fonte(monkeypatch, freeze_now, AMP)
    assert (linha["strings_ativas"], linha["str_esp"], linha["diferenca"]) == (36, 36, 0), "era 36 de 48, −12"
    assert linha["strings_pouca_luz"] == 12 and len(linha["inv_pouca_luz"]) == 1 and linha["inv_desligados"] == 0
    i = invs[2]
    assert i["nome"] == linha["inv_pouca_luz"][0]
    assert (i["rampa"], i["strings_ativas"], i["diferenca"], i["desligado"]) == (True, None, None, False)
    assert all(x["strings_ativas"] == 12 and x["diferenca"] == 0 and not x.get("rampa") for k, x in enumerate(invs) if k != 2)


@pytest.mark.parametrize("fonte", [_sunop, _scada])
def test_as_outras_fontes_na_penumbra_ninguem_conta(monkeypatch, freeze_now, fonte):
    linha, invs = fonte(monkeypatch, freeze_now, {1: 0.44, 2: 0.45, 3: 0.44, 4: 0.55})
    assert (linha["strings_ativas"], linha["str_esp"]) == (0, 48)
    assert app._pouca_luz_de(linha, {}) and all(i["rampa"] and i["strings_ativas"] is None and i["diferenca"] is None for i in invs)


@pytest.mark.parametrize("fonte", [_sunop, _scada])
def test_as_outras_fontes_com_luz_o_inversor_fraco_deve_as_strings(monkeypatch, freeze_now, fonte):
    linha, _invs = fonte(monkeypatch, freeze_now, {1: 5.2, 2: 5.1, 3: 0.44, 4: 5.3})
    assert (linha["strings_ativas"], linha["str_esp"], linha["diferenca"]) == (36, 48, -12) and not linha.get("inv_pouca_luz")


@pytest.mark.parametrize("fonte", [_sunop, _scada])
def test_nas_outras_fontes_o_travado_tambem_deve_as_strings(monkeypatch, freeze_now, fonte):
    linha, invs = fonte(monkeypatch, freeze_now, {**AMP, 3: 0.2}, {3: 2.46})
    assert (linha["strings_ativas"], linha["str_esp"], linha["diferenca"], linha["inv_pouca_luz"]) == (36, 48, -12, [])
    assert not any(i.get("rampa") for i in invs)


def test_na_sunop_a_usina_quase_toda_parada_nao_vira_pouca_luz(monkeypatch, freeze_now):
    """Três dos quatro a 0 kW e o que sobrou a 0,44 A: a SunOp não conta inversor parado nesta linha, e só a falta das strings a
    deixa vermelha."""
    linha, _invs = _sunop(monkeypatch, freeze_now, {1: 0.44, 2: 0.0, 3: 0.0, 4: 0.0}, {2: 0.0, 3: 0.0, 4: 0.0})
    assert (linha["inv_desligados"], linha["diferenca"], linha["inv_pouca_luz"]) == (3, -12, [])


def test_na_sunop_o_inversor_mudo_nao_e_pouca_luz(monkeypatch, freeze_now):
    linha, invs = _sunop(monkeypatch, freeze_now, AMP, horas={3: "2026-12-27T07:20:00"})
    assert (linha["diferenca"], linha["inv_pouca_luz"]) == (-12, []) and not any(i.get("rampa") for i in invs)


# ── a usina agrupada ─────────────────────────────────────────────────────────
LUZ = {"inv_pouca_luz": ["Inversor 1.6"], "strings_pouca_luz": 14}
LUZ_TODA = {"strings_ativas": 0, "diferenca": -98, "rampa": True}
DE_DIA = "2026-12-28 10:00:00"      # sem a hora fixa, depois das 18:00 a Sala responde "Sem sol na usina" e os testes daqui caem (28/12/2026)


def _fatia(pid, **kw):
    base = {"usina": "Barretos", "plant_id": pid, "qtd_inversores": 8, "strings_ativas": 98, "str_esp": 98, "diferenca": 0, "pot_med": 90.0,
            "inv_off": 0, "sem_dados": False, "falha_comunicacao": False, "ultima_leitura": None}
    return app._macro_item("API PV", dict(base, **kw))


def test_a_usina_agrupada_diz_as_strings_que_sairam_da_conta(freeze_now):
    """A soma das plantas refaz a causa pelos números: a fatia em pouca luz não pode sumir dela, nem a que ninguém julgou entrar."""
    freeze_now(DE_DIA)
    a, b, c = _fatia(1, strings_ativas=88, diferenca=-10), _fatia(2, **LUZ), _fatia(3, sem_dados=True, **LUZ)
    assert b["causa"] == LUZ_1 and "strings_pouca_luz" not in a and "strings_pouca_luz" not in c
    app._somar_partes_da_usina(a, [a, b, c])
    assert a["causa"] == "10 string(s) abaixo do esperado · " + LUZ_1
    assert [p.get("strings_pouca_luz") for p in a["partes"]] == [None, 14, None]


@pytest.mark.parametrize("fatias,causa", [
    ([{}, LUZ, {}], LUZ_1),                                                                    # no empate a primeira planta representa a usina
    ([LUZ, {}, LUZ], "2 inversor(es) com pouca luz (28 strings fora da conta)"),
    ([{}, {}], "Normal"),
    ([LUZ_TODA, LUZ], "Baixa irradiância"),                                              # a planta inteira em pouca luz já diz o que é
], ids=["na_segunda", "em_duas", "em_nenhuma", "inteira_e_parte"])
def test_a_usina_agrupada_verde_tambem_as_diz(fatias, causa, freeze_now):
    """A Ipixuna do Pará, três plantas numa linha só: verde, com 34 strings fora da conta na segunda, dizia "Normal"."""
    freeze_now(DE_DIA)
    us = [_fatia(k, **f) for k, f in enumerate(fatias, 1)]
    app._somar_partes_da_usina(us[0], us)
    assert (us[0]["status"], us[0]["causa"]) == ("ok", causa)


def test_a_leitura_que_envelheceu_leva_a_pouca_luz_junto(freeze_now):
    """A tabela parou às 08:52 com strings em pouca luz; às 11:00 a usina é "sem comunicação", ou a do logger do COS: a pouca luz
    era a das 08:52."""
    freeze_now("2026-12-28 11:00:00")
    fresca = {"usina": "A", "status": "ok", "sev": 5, "ultima_leitura": "2026-12-28 10:58:00", "strings_faltando": 0, "strings_pouca_luz": 14}
    velha = {"usina": "B", "status": "ok", "sev": 5, "ultima_leitura": "2026-12-28 08:52:00", "strings_faltando": 0, "strings_pouca_luz": 60,
             "partes": [{"plant_id": 1, "status": "ok", "ultima_leitura": "2026-12-28 08:52:00", "strings_faltando": 0, "strings_pouca_luz": 60}]}
    app._guarda_telemetria_parada([fresca, velha])
    assert velha["status"] == velha["partes"][0]["status"] == "sem_comm"
    assert "strings_pouca_luz" not in velha and "strings_pouca_luz" not in velha["partes"][0] and fresca["strings_pouca_luz"] == 14


# ── a linha e a usina aberta dizem o mesmo número ─────────────────────────────
@pytest.mark.skipif(not NODE, reason="node não instalado")
def test_a_usina_aberta_na_sala_nao_desfaz_a_linha(sala, freeze_now):
    """Com a usina aberta a Sala reconta a linha pelos inversores: o neutro não volta a dever as 14, e a linha dele diz por quê."""
    _linha, invs = _pela_api_pv(sala, freeze_now)
    ler = """
ROTAS["/api/entrada/tempo-real"] = () => ({ttl_s: 300, grupos: [{fonte_id: "thopen-pv", usinas: [
  {usina: "Usina API PV Teste", plant_id: "32701", status: "ok", causa: "Normal", strings_faltando: 0, strings_ativas: 98, str_esp: 98}]}]});
ROTAS["/api/plant/32701"] = () => ({inversores: %s});
await passa(5); abrirUsina("thopen-pv", "Usina API PV Teste"); ABA = "str"; desenhar(); await passa(0);
R.push([...$("arvore").innerHTML.matchAll(/title="(\\d+) sem corrente agora/g)].map(x => x[1]), estacao());"""
    lista, texto = _pagina(ler % json.dumps(invs))
    assert lista == [], "nenhuma string fora na lista depois de abrir"
    assert (texto.count("Gerando com pouca luz"), texto.count("Todas gerando")) == (1, 7), texto[-1500:]
    invs[5]["active_power"] = 0.0                                   # a noite: a String Box também fica neutra, e não gera nada
    _lista, texto = _pagina(ler % json.dumps(invs))
    assert "Gerando com pouca luz" not in texto and texto.count("Strings sem contagem agora") == 1


def _inv(k, **kw):
    """Um inversor como a usina aberta o recebe: 14 strings, todas na conta, ou neutro (`rampa`)."""
    neutro = kw.get("rampa")
    return dict({"id": k, "nome": f"Inversor 1.{k}", "active_power": 8.0, "str_esp": 14, "str_cad": 14, "strings_ativas": None if neutro else 14,
                 "diferenca": None if neutro else 0, "ultima_leitura": "2026-12-26 10:05:00",
                 "strings": [{"id": f"Ipv{s}", "corrente": .44, "status": "inativa" if neutro else "ativa"} for s in range(1, 15)]}, **kw)


def _aberta(lz, invs, aba="str", passa="", linha_=""):
    """A usina do banco aberta na Sala às 10:05, com `lz` strings fora da conta na lista."""
    return _pagina("""
Object.assign(us[0], {causa: "Normal", strings_faltando: 0, str_esp: 28, strings_ativas: 28, strings_pouca_luz: %d}, %s);
ROTAS["/api/pg/plant/101"] = () => ({inversores: %s}); await passa(5); %s
abrirUsina("thopen-db", "Usina A"); ABA = "%s"; desenhar(); await passa(0); R.push(texto(), D.grupos[0].usinas[0]);""" % (
        lz, linha_ or "{}", json.dumps(invs), passa, aba))


@pytest.mark.skipif(not NODE, reason="node não instalado")
def test_o_rotulo_e_de_quem_gera_agora():
    """No SCADA da Grid a potência vem em `pot_kw`, e a Sala não a tem. De noite o banco devolve a leitura das 17:10, a 6 kW e com
    pouca luz: às 22:00 ela não diz que o inversor está gerando."""
    sem_kw = {k: v for k, v in _inv(2, rampa=True).items() if k != "active_power"}
    assert _aberta(14, [_inv(1), sem_kw])[0].count("Gerando com pouca luz") == 1
    tarde = {"ultima_leitura": "2026-12-26 17:10:00", "rampa": True}
    noite, _u = _aberta(0, [_inv(1, **tarde), _inv(2, **tarde)], passa="await passa(715);", linha_="{sem_luz: true, causa: 'Sem sol'}")
    assert "Gerando" not in noite and noite.count("Strings sem contagem agora") == 2


@pytest.mark.skipif(not NODE, reason="node não instalado")
def test_a_usina_aberta_reconta_tambem_as_que_sairam_da_conta():
    """A lista é de minutos antes: o número da pouca luz é o da leitura que está na tela, para mais e para menos."""
    voltou, u = _aberta(14, [_inv(1), _inv(2)], aba="us")
    assert "com pouca luz" not in voltou and u["lz"] == 0
    saiu, u = _aberta(0, [_inv(1), _inv(2, rampa=True)], aba="us")
    assert "14 com pouca luz" in saiu and u["lz"] == 14


@pytest.mark.skipif(not NODE, reason="node não instalado")
def test_a_pouca_luz_nao_manda_zerar_o_acompanhamento(monkeypatch):
    """Cinco strings paradas em acompanhamento, num inversor que saiu da conta: elas não voltaram, só não estão sendo contadas."""
    monkeypatch.setattr(_ac, "DADOS", {"falhas_em": "2026-12-28 08:50:00", "novas": {"s": [], "t": []},
                                       "grupos": [{"id": "axis", "usinas": [dict(_ac.T.U("PEII", sa=5), lz=60), dict(_ac.T.U("PEIII", sf=3, sa=3), lz=14)]}]})
    h = _ac._arvore(monkeypatch)
    titulo = lambda u: _ac.T._usina(h, u)["f"][2]["a"]["title"]
    assert titulo("PEII") == "Em acompanhamento: 5, e 60 strings fora da conta agora, por pouca luz. Clique para mudar"
    assert titulo("PEIII") == "Em acompanhamento: 3 de 3 fora. Clique para mudar"
    s = _ac._muda(dict(_ac._u(sa=5), lz=60), "7")
    assert s["grava"] == [["/api/state/tracking", {"key": "sg:77", "value": 7}]] and s["toast"] == ["Em acompanhamento: 7"]
    assert _ac._muda(dict(_ac._u(sf=3, sa=3), lz=14), "9")["toast"] == ["Em acompanhamento: 9 de 3 fora"], "as de antes, com as 14, são 17"


@pytest.mark.skipif(not NODE, reason="node não instalado")
def test_a_aba_usina_diz_quantas_strings_sairam_da_conta(tmp_path):
    """O cartão das strings diz "0" e quantas ninguém conta agora; o da potência segue com o que explica a potência."""
    rotas = dict(_grupo("thopen-pv", {"usina": "Usina Q", "plant_id": 7, "status": "critico", "inv_off": 1, "str_esp": 98, "strings_pouca_luz": 14,
                                      "causa": "1 inversor(es) parado(s) · " + LUZ_1}), **{
        "/api/plant/7": {"inversores": [], "idade_s": 60}, "/api/sala/curva-dia": {"ok": True, "vazia": True, "motivo": "x"}})
    strs, pot = _tela("""await abre("thopen-pv", "Usina Q"); return [cartao("str"), cartao("pot")];""", rotas, tmp_path)
    assert strs == "Strings fora0de 98 esperadas14 com pouca luz"
    assert pot == "Potência agora—1 inversor parado", "a pouca luz não entra aqui, e o parado não some por causa dela"


@pytest.mark.skipif(not NODE, reason="node não instalado")
def test_o_modo_de_para_nao_chama_pouca_luz_de_falta_de_visao(tmp_path):
    """Com a usina inteira em pouca luz, cada linha dizia "pouca luz" e o cabeçalho, "sem visão por string"."""
    r = _depara("""for (const l of F.linhas) for (const i of l.inv_resumo) i.ativas = null; F.linhas[1].inv_resumo.forEach(i => { i.sem_visao = true; });
      const inst = DT.criar({fonte: 'pv'}); await inst.entrar(F.linhas, 'pv');
      return inst.html().split('class="dp-grupo"').slice(1).map(g => [/sem visão por string/.test(g), /pouca luz agora/.test(g)]);""", tmp_path)
    assert sorted(r) == [[False, True]] * 3 + [[True, False]], r


# ── os tickets do inversor sem luz ────────────────────────────────────────────
def _ticket(inv, linha, qtd=3):
    ch = app._tk_inv_chave(inv) if inv else "todos"
    return {"usina": "Santo Inácio XII", "inv": ch, "inv_bloco": int(ch.split(".")[0]) if inv else None, "inversor": inv or "Todos",
            "qtd": qtd, "linha": linha, "strings": []}


def test_ticket_do_inversor_sem_luz_nao_sai_como_para_fechar(monkeypatch):
    """Com o 1.6 fora da conta a diferença da usina é 0: o ticket dele dizia "para fechar" sem ninguém ter visto a string voltar."""
    linha = {"usina": "Santo Inácio XII", "plant_id": 327, "strings_ativas": 98, "str_esp": 98, "diferenca": 0, "strings_fora": 0,
             "inv_desligados_nomes": [], "inv_pouca_luz": ["Inversor 1.6"], "strings_pouca_luz": 14}
    tks = [_ticket("Inversor 1.6", 10), _ticket("Inversor 1.3", 11), _ticket("", 12)]
    monkeypatch.setattr(app, "TICKETS_STR", {"x": tks})
    monkeypatch.setattr(app, "_tk_str_achados", lambda rows: [tks for _r in rows])
    monkeypatch.setattr(app, "_tk_str_fechado_aqui", lambda n: False)
    ts = app._com_tickets_str({"rows": [linha]})["rows"][0]["tickets_str"]
    assert {t["linha"]: t["normalizado"] for t in ts["lista"]} == {10: False, 11: True, 12: False}, "nem o dele, nem o da usina inteira"
    assert ts["para_fechar"] == 1 and "luz" in ts["motivo"]
    sem = app._com_tickets_str({"rows": [dict(linha, inv_pouca_luz=[], strings_pouca_luz=0)]})["rows"][0]["tickets_str"]
    assert sem["para_fechar"] == 3, "com todos na conta, a régua de sempre"
