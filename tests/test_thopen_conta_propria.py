# -*- coding: utf-8 -*-
"""A conta do próprio dashboard (02/12/2026, Levi: "resolva no dashboard, não podemos ficar tão dependentes assim"): a AP.
do Taboado pela Ronda COS, com 3 inversores (o 1.3 parado desde 19/10 dá 66,667% por dia), e a OS de cabine da Barretos
que a plataforma contou como a usina inteira (19/11: 87,5% → 93,75%). Os casos são os da conferência de novembro do COS
(aba Pendente); registros e números de OS fictícios."""
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "thopen"))

import conta_propria as cp  # noqa: E402
import operacao_mes  # noqa: E402

HOJE = dt.date(2026, 12, 2)
AGORA = dt.datetime(2026, 12, 2, 15, 0)
ABERTA_13 = {"registro": "r-aberta", "usina_codigo": "THPN-ADT300", "tipo_falha": "DESLIGAMENTO_INVERSOR",
             "equipamentos_codigos": "THPN-ADT300-INVR1.3", "inicio": "2026-10-19T10:20:00-03:00", "geracao_parou": 1}


def _dados(normalizadas=(), abertas=(ABERTA_13,)):
    # a leitura da Ronda COS tem sempre outras usinas; a lista vazia é "não leu"
    outra = {"registro": "r-outra", "usina_codigo": "THPN-XYZ100", "tipo_falha": "DESLIGAMENTO_USINA",
             "inicio": "2026-11-03T08:00:00-03:00", "normalizado_em": "2026-11-03T12:00:00-03:00", "normalizada": 1,
             "hora_real": 1}
    return {"ocorrencia_cos": [outra, *normalizadas], "ocorrencia_aberta_cos": list(abertas)}


def _mes(dados):
    return cp.por_dia(dados, "AP. do Taboado", 2026, 11, hoje=HOJE, agora=AGORA)


def test_o_inversor_parado_o_mes_inteiro_tira_um_terco_de_cada_dia():
    d = _mes(_dados())
    assert len(d) == 30 and {round(v, 3) for v in d.values()} == {66.667}


def test_sem_ocorrencia_o_dia_e_100():
    d = _mes(_dados(abertas=()))
    assert set(d.values()) == {100.0}


def test_o_inversor_1_4_nao_e_da_usina():
    so_14 = dict(ABERTA_13, registro="r-14", equipamentos_codigos="THPN-ADT300-INVR1.4")
    assert set(_mes(_dados(abertas=(so_14,))).values()) == {100.0}
    os_dois = dict(ABERTA_13, equipamentos_codigos="THPN-ADT300-INVR1.3;THPN-ADT300-INVR1.4")
    assert {round(v, 3) for v in _mes(_dados(abertas=(os_dois,))).values()} == {66.667}


def test_a_normalizada_conta_ate_a_volta_e_uma_vez_so():
    # o 1.3 voltou em 10/11 ao meio-dia (a aberta ainda na fotografia, com o mesmo registro: conta pela volta)
    volta = dict(ABERTA_13, normalizado_em="2026-11-10T12:00:00-03:00", normalizada=1, hora_real=1)
    d = _mes(_dados(normalizadas=(volta,)))
    assert round(d[dt.date(2026, 11, 9)], 3) == 66.667
    assert round(d[dt.date(2026, 11, 10)], 3) == round(100 * (1 - (4.5 / 3) / 10), 3)     # 07:30 a 12:00, 1/3
    assert d[dt.date(2026, 11, 11)] == 100.0


def test_a_usina_inteira_e_a_comunicacao_sem_a_geracao_parada():
    usina = {"registro": "r-u", "usina_codigo": "THPN-ADT300", "tipo_falha": "DESLIGAMENTO_USINA",
             "inicio": "2026-11-05T07:30:00-03:00", "normalizado_em": "2026-11-05T12:30:00-03:00", "normalizada": 1,
             "hora_real": 1}
    comunicacao = dict(usina, registro="r-c", tipo_falha="FALHA_COMUNICACAO", inicio="2026-11-06T07:30:00-03:00",
                       normalizado_em="2026-11-06T17:30:00-03:00", geracao_parou=0)
    d = _mes(_dados(normalizadas=(usina, comunicacao), abertas=()))
    assert d[dt.date(2026, 11, 5)] == 50.0 and d[dt.date(2026, 11, 6)] == 100.0
    comunicacao_parada = dict(comunicacao, geracao_parou=1)
    assert _mes(_dados(normalizadas=(comunicacao_parada,), abertas=()))[dt.date(2026, 11, 6)] == 0.0


def test_sem_a_leitura_da_ronda_nada_de_100_de_mentira():
    assert _mes({"ocorrencia_cos": [], "ocorrencia_aberta_cos": []}) == {}
    assert _mes({"ocorrencia_cos": _dados()["ocorrencia_cos"]}) == {}        # o cache de antes das abertas


def test_a_disponibilidade_do_dia_da_ap_do_taboado_e_a_do_dashboard_desde_novembro(monkeypatch):
    monkeypatch.setattr(cp, "por_dia", lambda dados, nome, ano, mes: {dt.date(ano, mes, 1): 66.667})
    assert operacao_mes.disp_por_dia(_dados(), "AP. do Taboado", 2026, 11) == {dt.date(2026, 11, 1): 66.667}
    # outubro está fechado: segue a conta de antes (a plataforma, que não tem a usina)
    assert operacao_mes.disp_por_dia({"disponibilidade_dia": []}, "AP. do Taboado", 2026, 10) == {}
    assert not cp.pela_ronda("Areia Branca", 2026, 11)


def _barretos(kwp=6139, escopo="Cabine 2"):
    dia = {"dia": "2026-11-19", "usina": "Barretos", "pot_kwp": 6139, "disp": 87.5, "h_perdidas": 1.25}
    os_ = {"dia": "2026-11-19", "usina": "Barretos", "os": "1", "escopo": escopo, "kwp": kwp, "h_perdidas": 1.25 * kwp / 6139}
    return {"disponibilidade_dia": [dia], "disponibilidade_os_dia": [os_]}


def test_a_cabine_contada_como_a_usina_inteira_vale_meia_usina_na_barretos():
    dados = _barretos()
    assert cp.corrigir_cabines(dados) == 1
    dia, os_ = dados["disponibilidade_dia"][0], dados["disponibilidade_os_dia"][0]
    assert dia["disp"] == 93.75 and dia["h_perdidas"] == 0.625
    assert os_["kwp"] == 3069.5 and os_["h_perdidas"] == 0.625
    assert cp.corrigir_cabines(dados) == 0 and dia["disp"] == 93.75          # não corrige duas vezes


def test_a_cabine_que_a_plataforma_ja_deu_certa_e_outra_usina_nao_mudam():
    certa = _barretos(kwp=3069.5)
    assert cp.corrigir_cabines(certa) == 0 and certa["disponibilidade_dia"][0]["disp"] == 87.5
    usina = _barretos(escopo="Usina inteira")
    assert cp.corrigir_cabines(usina) == 0
    outra = _barretos()
    for r in outra["disponibilidade_dia"] + outra["disponibilidade_os_dia"]:
        r["usina"] = "Colorado 1"
    assert cp.corrigir_cabines(outra) == 0


def test_a_barretos_corrigida_chega_ao_dia_do_dashboard():
    dados = dict(_barretos(), de_para=[])
    cp.corrigir_cabines(dados)
    assert operacao_mes.disp_por_dia(dados, "Barretos", 2026, 11) == {dt.date(2026, 11, 19): 93.75}
