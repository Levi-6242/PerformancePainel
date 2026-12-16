# -*- coding: utf-8 -*-
"""O PR anômalo com a causa (15/12/2026). Levi, depois da Aparecida 3 com PR de −5.766,6%: "Pode marcar esse traço e
avisar por que o PR está anômalo [...] Se é por causa da potência, que é muito baixa, a usina está gerando muito mais que
a potência, ou se é o valor do IPOA, que está muito baixo ou muito alto [...] E isso tem que conversar com a parte inicial
também. Mas não é aceitável não aparecer geração, esconder valores". As réguas, escolhidas por ele no mesmo dia: o PR
abaixo de 0 ou acima de 130% (a do Gerencial); dentro dele, a POA abaixo de 50% da prevista é a culpa da POA, e acima, a
da potência; e a POA acima de 1,5× a prevista é a POA alta. Os números são os do Gerencial de dezembro e novembro."""
import pytest

import analise_usinas as A
import inicio_performance as ip


def _an(pr, ipoa, prev, pot=3.3, prod=96.5, dias=15):
    return A.pr_anomalia(pr, ipoa, prev, pot, prod, dias)


def test_a_causa_do_pr_anomalo_com_os_casos_reais():
    a = _an(-5677.2, -0.5, 107.8)                                              # Aparecida 3, dez
    assert a["causa"] == "poa_negativa" and a["curto"] == "POA negativa" and "−0,5 kWh/m²" in a["txt"]
    b = _an(513.4, 13.9, 117.8, pot=0.994, prod=70.7)                          # Aparecida do Taboado 1, dez
    assert b["causa"] == "poa_baixa" and b["curto"] == "POA baixa (12% da prevista)" and "117,8" in b["txt"]
    c = _an(18.5, 262.8, 106.5, pot=2.07, prod=100.5)                          # Caxambu, dez: o PR sai baixo demais
    assert c["causa"] == "poa_alta" and c["curto"] == "POA alta (2,5× a prevista)"
    d = _an(150.0, 100.0, 105.0, pot=1.0, prod=150.0, dias=15)                  # POA no previsto: a potência
    assert d["causa"] == "potencia" and d["curto"] == "potência baixa (10,0 kWh/kWp/dia)" and "1.000 kWp" in d["txt"]
    e = _an(223.4, 29.8, None, pot=3.2, prod=213.0, dias=18)                    # sem a prevista para comparar
    assert e["causa"] == "sem_prevista"
    assert _an(-20.0, 80.0, 100.0, prod=-5.0)["causa"] == "geracao_negativa"
    assert _an(15581.6, 0.6, 194.7, pot=1.246, prod=120.8, dias=26)["curto"] == "POA baixa (0,3% da prevista)"   # Ipixuna 1, nov


def test_o_pr_normal_e_a_usina_sem_pr_nao_sao_anomalos():
    assert _an(70.0, 100.0, 100.0) is None
    assert _an(49.9, 268.3, 200.5) is None                                     # Tanabi, nov: 1,34× a prevista, normal
    assert _an(130.0, 50.0, 100.0) is None and _an(0.0, 100.0, 100.0) is None  # a régua exata não é anômala
    assert _an(None, 0, 100.0) is None                                         # sem POA: sem PR, o "sem dados de POA"
    assert _an(95.0, 160.0, 100.0)["causa"] == "poa_alta" and _an(95.0, 150.0, 100.0) is None


def _g(usina, pr, ipoa, prev, pot=3.3, prod=96.5, cli="Thopen", at=100.0):
    return {"usina": usina, "cliente": cli, "atingimento": at, "pr": pr, "pr_meta": 76.0, "prod": prod, "prod_pr": prod,
            "ipoa": ipoa, "ipoa_prev": prev, "p50": 120.0, "pot_mwp": pot, "dias_cob": 15, "pr_motivo": None}


GER = {"mes": "12/2026", "usinas": [_g("Aparecida 3", -5677.2, -0.5, 107.8), _g("Normal", 75.0, 100.0, 100.0, pot=1.0, prod=75.0)]}


def test_a_visao_inicial_marca_o_traco_guarda_o_numero_e_tira_da_soma_do_cliente():
    us = {u["u"]: u for u in A.visao(GER, None, {}, {})["usinas"]}
    ap = us["Aparecida 3"]
    # o PR some do lugar do PR (o traço), mas o número calculado vai junto, com a causa; a geração fica
    assert ap["pr"] is None and ap["pr_calc"] == -5677.2 and ap["pr_anom"]["causa"] == "poa_negativa" and ap["prod"] == 96.5
    assert ap["sinal"] == "ok"                     # a cor sai da geração × P50 (100%), não do PR que não vale
    assert us["Normal"]["pr"] == 75.0 and "pr_anom" not in us["Normal"]
    # o PR do cliente sem a anômala: só a Normal (75,0%); antes, a POA negativa entrava na soma
    assert A.agrega(list(us.values()))["pr"] == pytest.approx(75.0)


def test_o_inicio_poe_a_anomala_nos_suspeitos_com_a_causa_e_fora_do_pr_do_cliente():
    linhas = A.visao(GER, None, {}, {})["usinas"]
    us = ip.usinas_do_mes(linhas, {})
    s = ip.suspeitos(us)
    ap = next(x for x in s["linhas"] if x["u"] == "Aparecida 3")
    assert ap["motivos"] == ["PR anômalo: POA negativa"] and ap["pr"] is None and ap["pr_calc"] == -5677.2
    assert ["PR anômalo (POA ou potência)", 1] in s["barras"] and "anômalo" in s["regua_txt"]
    c = ip.resultado(us)["clientes"][0]
    assert c["com_pr"] == 1 and c["prx"] == 75.0                              # o PR do cliente só com a Normal
