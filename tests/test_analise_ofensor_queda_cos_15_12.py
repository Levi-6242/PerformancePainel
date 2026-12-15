# -*- coding: utf-8 -*-
"""Análise das usinas › Ofensores: a queda da usina ou da cabine pelas ocorrências do COS (Levi, 15/12/2026: "Em análise
de usinas, está puxando as ocorrências do COS? Na parte de ofensores" → "Sim, baseado no COS").

Até aqui só a ocorrência de INVERSOR virava ofensor. Em dezembro a Inhapi tinha 18 desligamentos de QGBT (15 na Cabine
2), a Canarana 1 12 desligamentos de usina e a Marialva 44 religamentos, e nenhuma delas tinha cartão de queda. E o
cartão do inversor escrevia "Ocorrência do COS" também para a OS do Fracttal sem ocorrência nenhuma no COS.
Usinas e números de mentira no molde dos casos reais."""
from datetime import date

import analise_usinas as A


def _q(dia, os_, escopo, trechos, perda, **mais):
    return dict({"dia": dia, "os": str(os_), "escopo": escopo, "trechos": trechos, "perda": perda, "aberta": False,
                 "tipo": "desligamento de QGBT", "fonte": "cos", "cos": None, "prot": None, "ini": dia + "T10:00:00"}, **mais)


def test_a_queda_vira_ofensor_por_escopo_com_as_vezes_as_horas_e_a_perda():
    # o molde da Inhapi: a Cabine 2 cai várias vezes, a Cabine 1 uma; uma ocorrência sem OS (nº negativo) e uma de 2 dias
    oc = [_q("2026-12-01", -1092232413, "Cabine 2", "15:23-17:30", 1370),
          _q("2026-12-02", -1092232413, "Cabine 2", "07:30-08:00", 200),
          _q("2026-12-03", 21500, "Cabine 2", "10:00-10:30; 11:00-11:30", 430, prot="27ABC; 59"),
          _q("2026-12-04", 21600, "Cabine 1", "12:00-12:15", 90, prot="27ABC"),
          {"dia": "2026-12-04", "os": "21690", "escopo": "Inversor 1.2", "perda": 500, "aberta": False, "fonte": "cos", "cos": None}]
    (o,) = [x for x in A.ofensores(oc, [], [], [], [], None) if x["t"] == "Queda da usina ou da cabine"]
    # uma vez por ocorrência (a de 2 dias conta 1), a que mais perde primeiro; o inversor não entra na conta
    assert o["s"] == "Cabine 2 caiu 2 vezes · Cabine 1 caiu 1 vez · 2,1 MWh no mês" and o["kwh"] == 2090
    assert o["eq"] == ["Cabine 2", "Cabine 1"] and o["sev"] == "severo"
    assert o["cob"] == {"tom": "ok", "txt": "Ocorrência do COS: 3 no mês"}
    assert o["p"] == "Investigar a causa: Cabine 2 caiu 2 vezes no mês (proteção 27ABC, 59)."
    assert o["c"][0] == ["Ocorrência do COS", "Cabine 2 · desligamento de QGBT · 2 vezes em 3 dias · 3,6 h fora · 2,00 MWh · proteção 27ABC, 59"]
    assert o["c"][1] == ["Ocorrência do COS", "Cabine 1 · desligamento de QGBT · 1 vez em 1 dia · 0,2 h fora · 0,09 MWh · proteção 27ABC"]
    assert "-1092232413" not in str(o)                      # a ocorrência sem OS nunca vira "OS -1092232413"


def test_a_usina_inteira_e_dita_a_usina_e_uma_queda_so_nao_pede_investigacao():
    (o,) = A.ofensores([_q("2026-12-02", 21148, "Usina inteira", "09:40-09:48", 151, tipo="desligamento de usina", prot="27ABC")],
                       [], [], [], [], None)
    assert o["s"] == "A usina caiu 1 vez · 0,2 MWh no mês" and o["sev"] == "alerta"
    assert o["p"] == "Conferir se a causa foi tratada."
    oc = [_q("2026-12-%02d" % d, 21000 + d, "Usina inteira", "09:40-09:48", 100, tipo="desligamento de usina") for d in (2, 3, 5)]
    (o,) = A.ofensores(oc, [], [], [], [], None)
    assert o["p"] == "Investigar a causa: a usina caiu 3 vezes no mês."


def test_a_ocorrencia_aberta_no_cos_pede_o_religamento_antes_de_tudo():
    oc = [_q("2026-12-10", 22000, "Cabine 5", "06:00-18:00", 900), _q("2026-12-11", 22001, "Cabine 5", "06:00-18:00", 900),
          _q("2026-12-14", 22340, "Cabine 5", "06:00-18:00", 4000, aberta=True, ini="2026-12-14T18:51:00")]
    (o,) = A.ofensores(oc, [], [], [], [], None)
    assert o["sev"] == "critico" and o["cob"]["txt"] == "Ocorrência do COS: 3 no mês, 1 aberta"
    assert o["p"] == "Cobrar o religamento: Cabine 5 fora desde 14/12 (OS 22340)."
    assert o["c"][0][1].endswith("aberta desde 14/12")


def test_fora_da_thopen_vale_a_ocorrencia_do_cos_ligada_a_os_do_fracttal():
    # a OS do Fracttal diz "Religamento Remoto"; a ocorrência ligada diz o que foi, e é ela que diz se segue aberta
    lig = [{"tipo": "desligamento de QGBT", "aberta": False, "ini": "2026-12-14T19:00:00", "fim": "2026-12-15T09:00:00"}]
    oc = [_q("2026-12-15", 22328, "Usina inteira", "06:00-18:00", 800, tipo="Religamento", fonte="fracttal", cos=lig, aberta=True),
          _q("2026-12-09", 21900, "Usina inteira", "10:00-10:20", 100, tipo="Religamento Remoto", fonte="fracttal", cos=[])]
    (o,) = A.ofensores(oc, [], [], [], [], None)
    # a OS 22328 ficou aberta no Fracttal com a ocorrência normalizada no COS: não é parada em andamento (Colider 1, 26/11)
    assert o["sev"] == "severo" and "aberta" not in o["c"][0][1]
    assert o["cob"] == {"tom": "alerta", "txt": "Sem ocorrência no COS: OS 21900"}
    assert o["c"][0] == ["Ocorrência do COS", "Usina inteira · desligamento de QGBT e Religamento Remoto · 2 vezes em 2 dias · 3,3 h fora · 0,90 MWh"]
    assert o["c"][-1] == ["Sem ocorrência no COS", "OS 21900: OS do Fracttal sem ocorrência ligada"]
    # todas sem ocorrência: descoberto, e a linha diz que é OS do Fracttal
    (o,) = A.ofensores([oc[1]], [], [], [], [], None)
    assert o["cob"]["tom"] == "critico" and o["c"][0][0] == "OS do Fracttal" and o["p"] == "Conferir no COS a ocorrência da OS 21900."
    # com a ocorrência ligada ainda aberta, o início é o dela
    lig = [{"tipo": "desligamento de usina", "aberta": True, "ini": "2026-12-13T08:00:00", "fim": None}]
    (o,) = A.ofensores([_q("2026-12-14", 22400, "Usina inteira", "06:00-18:00", 5000, tipo="Religamento", fonte="fracttal", cos=lig,
                           ini="2026-12-14T07:00:00")], [], [], [], [], None)
    assert o["p"] == "Cobrar o religamento: Usina inteira fora desde 13/12 (OS 22400)."


def test_a_os_esquecida_aberta_no_fracttal_nao_infla_a_queda():
    # o molde da Marialva (OS 20683): aberta no Fracttal de 26/11 a 07/12, a ocorrência do COS de 26/11 20:00 a 27/11 07:28.
    # A régua conta a usina parada das 06 às 18 h em cada dia de dezembro; pelo COS, nenhum minuto
    velha = [{"tipo": "desligamento de usina", "aberta": False, "ini": "2026-11-26T20:00:00", "fim": "2026-11-27T07:28:00"}]
    nova = [{"tipo": "desligamento de usina", "aberta": False, "ini": "2026-12-03T10:00:00", "fim": "2026-12-03T10:30:00"}]
    oc = [_q("2026-12-0%d" % d, 20683, "Usina inteira", "06:00-18:00", 0, tipo="Religamento", fonte="fracttal", cos=velha) for d in (1, 2, 3)]
    oc.append(_q("2026-12-03", 21300, "Usina inteira", "06:00-18:00", 400, tipo="Religamento Remoto", fonte="fracttal", cos=nova))
    (o,) = A.ofensores(oc, [], [], [], [], None)
    # só a queda que o COS registrou no mês: 1 vez, 30 min (o pedaço da OS dentro da ocorrência), e a outra é dita
    assert o["s"] == "A usina caiu 1 vez · 0,4 MWh no mês" and o["kwh"] == 400
    assert o["c"][0][1] == "Usina inteira · desligamento de usina · 1 vez em 1 dia · 0,5 h fora · 0,40 MWh"
    assert o["c"][-1] == ["Fora da conta", "OS 20683: aberta no Fracttal com a ocorrência já normalizada no COS"]
    # só a OS esquecida: pelo COS a usina não caiu no mês, e não há cartão
    assert A.ofensores(oc[:3], [], [], [], [], None) == []
    # duas ocorrências na mesma hora não somam a hora duas vezes
    oc = [_q("2026-12-05", 1, "Cabine 1", "10:00-11:00", 10), _q("2026-12-05", 2, "Cabine 1", "10:30-11:30", 10)]
    assert "2 vezes em 1 dia · 1,5 h fora" in A.ofensores(oc, [], [], [], [], None)[0]["c"][0][1]


def test_com_o_indice_de_antes_do_campo_nada_se_afirma_sobre_o_cos():
    oc = [{"dia": "2026-11-03", "os": "18501", "escopo": "Usina inteira", "aberta": False, "perda": 830}]
    (o,) = A.ofensores(oc, [], [], [], [], None)
    assert o["cob"] == {"tom": "ok", "txt": "1 ocorrência na régua da Disponibilidade"} and o["c"][0][0] == "Ocorrência"
    assert "COS" not in o["cob"]["txt"]


def test_sem_queda_nao_ha_cartao():
    oc = [{"dia": "2026-12-04", "os": "21690", "escopo": "Inversor 1.2", "perda": 500, "aberta": False}]
    assert [x["t"] for x in A.ofensores(oc, [], [], [], [], None)] == ["Inversor parado"]


def test_o_cartao_do_inversor_diz_quando_a_os_do_fracttal_nao_tem_ocorrencia_no_cos():
    lig = [{"tipo": "inversor offline", "aberta": True, "ini": "2026-12-09T08:00:00"}]
    oc = [{"dia": "2026-12-09", "os": "21792", "escopo": "Inversor 1.5", "perda": 66, "aberta": True, "ini": "2026-12-09T08:00:00",
           "dias_aberta": 6, "fonte": "fracttal", "cos": lig},
          {"dia": "2026-12-01", "os": "20995", "escopo": "Inversor 5.7", "perda": 0, "aberta": False, "ini": "2026-12-01T06:35:00",
           "fonte": "fracttal", "cos": []}]
    (o,) = A.ofensores(oc, [], [], [], [], None)
    assert o["cob"] == {"tom": "ok", "txt": "Ocorrência do COS: OS 21792 aberta; OS do Fracttal sem ocorrência no COS: OS 20995 fechada"}
    assert [c[0] for c in o["c"]] == ["Ocorrência do COS", "OS do Fracttal"] and o["p"] == "Cobrar a OS 21792 (Inversor 1.5)."
    # a ocorrência do COS aberta sem OS (nº negativo) não vira "Cobrar a OS -123"
    (o,) = A.ofensores([{"dia": "2026-12-09", "os": "-123", "escopo": "Inversor 1.1", "perda": 10, "aberta": True,
                         "ini": "2026-12-09T08:00:00", "dias_aberta": 6, "fonte": "cos", "cos": None}], [], [], [], [], None)
    assert o["cob"]["txt"] == "Ocorrência do COS: sem OS aberta" and "-123" not in str(o)
    assert o["p"] == "Cobrar a volta do Inversor 1.1 (ocorrência do COS aberta, sem OS)."


def test_a_ocorrencia_da_usina_leva_a_fonte_e_a_ocorrencia_do_cos_ligada():
    disp = {"periodo": ["2026-12-01", "2026-12-15"],
            "diario": {"Colider 2": {"2026-12-14": {"disp": 80.0, "os": [{"folio": 22328, "h": 3.0, "trechos": "06:00-09:00"},
                                                                          {"folio": 21900, "h": 0.3, "trechos": "10:00-10:20"},
                                                                          {"folio": 1, "h": 0.1, "trechos": "11:00-11:05"}]}}},
            "oss": [{"folio": 22328, "tipos": ["Religamento"], "origem": "queda", "aberta": True, "ini": "2026-12-14T19:00:00",
                     "fonte": "fracttal", "escopo": [{"usina": "Colider 2", "rotulo": "Usina inteira"}],
                     "cos": [{"aberta": False, "fim": "2026-12-15T09:00:00", "ini": "2026-12-14T19:00:00", "por": "os",
                              "registro": "b6463b50", "tipo": "desligamento de QGBT"}]},
                    {"folio": 21900, "tipos": ["Religamento Remoto"], "origem": "queda", "fonte": "fracttal", "cos": [],
                     "escopo": [{"usina": "Colider 2", "rotulo": "Usina inteira"}]},
                    {"folio": 1, "tipos": ["Religamento"], "origem": "queda", "fonte": "fracttal", "cos": None,
                     "escopo": [{"usina": "Colider 2", "rotulo": "Usina inteira"}]}]}
    a, b, c = A.ocorrencias_usina(disp, "Colider 2", hoje=date(2026, 12, 15))
    # só o que a tela usa: o registro (um identificador do COS) não vai para a página
    assert a["fonte"] == "fracttal" and a["cos"] == [{"tipo": "desligamento de QGBT", "aberta": False, "ini": "2026-12-14T19:00:00",
                                                      "fim": "2026-12-15T09:00:00"}]
    assert b["cos"] == [] and c["cos"] is None
    assert A.tipo_no_cos(a) == "desligamento de QGBT" and A.tipo_no_cos(b) == "Religamento Remoto"
    assert not A.aberta_no_cos(a) and A.sem_cos(b) and not A.sem_cos(a) and not A.sem_cos(c)
