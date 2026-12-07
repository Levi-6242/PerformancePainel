# -*- coding: utf-8 -*-
"""O de-para da Athon pelo valor (07/12/2026, Levi: "já preparo todo o background para a gente só executar"): a conta do
`plataforma/athon_depara_valor.py` com números pequenos, nos casos reais da JCD100 e da MRO100."""
import athon_depara_valor as adv

BD = {"2026-12-04": {"Inversor 1.1": 1258.20, "Inversor 1.2": 1237.70, "Inversor 6.1": 1221.10, "Inversor 6.3": 1221.10,
                     "Inversor 9.1": 1250.75, "Inversor 9.2": 1243.93},
      "2026-12-05": {"Inversor 1.1": 1485.38, "Inversor 1.2": 1471.08, "Inversor 6.1": 1463.42, "Inversor 6.3": 1463.42,
                     "Inversor 9.1": 1465.02, "Inversor 9.2": 1460.87}}


def test_casa_pelo_valor_em_todos_os_dias_e_acha_a_troca():
    en = {"2026-12-04": {"1": 1258.2, "2": 1237.7, "19": 1243.93, "20": 1250.75},
          "2026-12-05": {"1": 1485.38, "2": 1471.08, "19": 1460.87, "20": 1465.02}}
    r = adv.casar(en, BD)
    assert r["mapa"] == {"1": "Inversor 1.1", "2": "Inversor 1.2", "19": "Inversor 9.2", "20": "Inversor 9.1"}


def test_o_bd_que_repete_uma_coluna_deixa_os_dois_ambiguos_e_diz():
    """JCD100: o BD tem o 6.3 igual ao 6.1 desde junho/2026; o equipamento do 6.1 não pode escolher sozinho e o do 6.3,
    que gera diferente, fica sem par."""
    en = {"2026-12-04": {"11": 1221.10, "13": 1207.17}, "2026-12-05": {"11": 1463.42, "13": 1461.40}}
    r = adv.casar(en, BD)
    assert r["ambiguos"] == {"11": ["Inversor 6.1", "Inversor 6.3"]} and r["sem_par"] == ["13"]
    assert ["Inversor 6.1", "Inversor 6.3"] in r["bd_repete"]


def test_par_que_muda_de_um_dia_para_o_outro_nao_vale_e_sem_leitura_e_sem_dado():
    """MRO100: o 1 a 12 sem leitura boa ficam em sem_dado; um par que só bate num dia não casa."""
    en = {"2026-12-04": {"1": None, "5": 1258.20}, "2026-12-05": {"1": None, "5": 1471.08}}
    r = adv.casar(en, BD)
    assert r["sem_dado"] == ["1"] and r["sem_par"] == ["5"] and r["mapa"] == {}


def test_o_bloco_para_colar_e_o_id_do_supervisorio():
    assert adv.sid_de("MRO100") == "mro_100" and adv.sid_de("TIM 200") == "tim_200"
    assert adv.linha_config("MRO100", {"13": "Inversor 1.1"}) == '{"id": "mro_100", "usina": "MRO100",\n "inversores": {"13": "Inversor 1.1"}},'
