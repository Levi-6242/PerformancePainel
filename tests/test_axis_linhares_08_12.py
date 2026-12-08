# -*- coding: utf-8 -*-
"""Linhares 1 na Axis pelo scadaGridco (08/12/2026, Levi: "Inclua Linhares da Axis na sala de controle!"). O supervisório
escreve "Linhares" e o cadastro "Linhares 1": a descoberta não casa, e ela mora na lista fixa da `axisscada`."""
import scadagridco as sg


def test_linhares_na_lista_fixa_da_axis_pela_ordem():
    us = {c["id"]: c for c in sg.FONTES["axisscada"]["usinas"]}
    c = us["linhares"]
    assert c["usina"] == "Linhares 1" and sg.scada_id("axisscada", "linhares") == "linhares"
    assert c["inversores"] == {str(i): f"Inversor 1.{i}" for i in range(1, 11)}
    assert "pela ordem" in c["provisorio"]
