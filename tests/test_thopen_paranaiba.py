# -*- coding: utf-8 -*-
"""A Paranaíba (MS) na carteira Thopen de dezembro/2026 (25/12/2026).

Operação assistida desde 18/12/2026; a Thopen quer a usina já no relatório de dezembro. A aba com dado e sem o nome na
carteira não aparece em nenhum botão (o caso da Cambé e das Rodrigues 1 e 2), e o relatório diário da PV Operation a chama
de "UFV Colares - Paranaíba", que não casa sozinho com o nome do dashboard. Sem rede."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "thopen"))

import pvop_relatorio  # noqa: E402

P = "Paranaíba"


@pytest.fixture
def d(monkeypatch):
    monkeypatch.setenv("THOPEN_LOGIN", "0")
    import dashboard_thopen
    return dashboard_thopen


def test_a_paranaiba_e_da_carteira_thopen_e_so_dela(d):
    assert [c for c, us in d.CARTEIRAS.items() if P in us] == ["Thopen"]
    assert d._CARTEIRA_DE[P] == "Thopen" and P in d._usinas_do_5080(2026, 12)


def test_a_paranaiba_nao_se_confunde_com_a_paranavai(d):
    assert {P, "Paranavaí"} <= set(d.CARTEIRAS["Thopen"])
    assert pvop_relatorio.sem_id("Paranaíba") != pvop_relatorio.sem_id("Paranavaí")


@pytest.mark.parametrize("nome", ["UFV Colares - Paranaíba", "Paranaíba - Colares (207)"])
def test_o_nome_da_pv_operation_casa_mesmo_sem_a_aba_equipamentos(nome):
    assert pvop_relatorio.casar(nome, {}, {}) == (P, None)
    # com a usina na aba Equipamentos, a parte ganha o kWp dos inversores
    kwp = pvop_relatorio.depara([{"Usina": P, "Usina Supervisório": "Paranaíba - Colares (207)",
                                  "Equipamento": "Inversor 1.1", "Potência (kWp)": 409.92}])
    assert pvop_relatorio.casar(nome, *kwp) == (P, 409.92)
