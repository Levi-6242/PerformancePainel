# -*- coding: utf-8 -*-
"""A recarga de 10 em 10 min que traz o MESMO BD_Thopen não troca o workbook (09/12/2026, fonte_api._recarrega_em_fundo).

Caso: o Levi achou o dashboard lento para carregar. O BD muda poucas vezes por dia, mas o workbook novo de cada recarga,
mesmo igual, refazia o índice dentro do pedido e esfriava as contas guardadas (medido no PC: 0,09 s quente, 4,07 s logo
depois da recarga igual). Sem rede: o `_baixa` é de mentira."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "thopen"))

import fonte_api  # noqa: E402


def _pacote(valor):
    return [{"aba": "Segredo", "header_row": 1, "headers": ["Usina", "Data", "Energia Produzida (kWh)"],
             "linhas": [[2, "Segredo", "2026-11-01", valor]]}]


@pytest.fixture
def cache_limpo(monkeypatch):
    monkeypatch.setattr(fonte_api, "_cache", {"ts": 0.0, "wb": None, "erro": None, "origem": None, "proxima": 0.0,
                                              "recarregando": False, "assinatura": None})
    monkeypatch.setattr(fonte_api, "_grava_cache", lambda pacote, ts: None)
    monkeypatch.setattr(fonte_api, "_token", lambda: "tok")
    montados = []
    real = fonte_api._workbook_de
    monkeypatch.setattr(fonte_api, "_workbook_de", lambda p: montados.append(1) or real(p))
    return montados


def test_a_recarga_com_o_mesmo_bd_segue_o_mesmo_workbook(cache_limpo, monkeypatch):
    monkeypatch.setattr(fonte_api, "_baixa", lambda tok: _pacote(29056.5))
    fonte_api._recarrega_em_fundo()
    wb, ts = fonte_api._cache["wb"], fonte_api._cache["ts"]
    assert wb is not None and len(cache_limpo) == 1
    fonte_api._recarrega_em_fundo()
    assert fonte_api._cache["wb"] is wb                 # o mesmo objeto: o índice e as contas do dashboard ficam quentes
    assert len(cache_limpo) == 1                        # e não montou o workbook de novo (6 s de processador no PC)
    assert fonte_api._cache["ts"] >= ts and fonte_api._cache["recarregando"] is False


def test_a_recarga_com_o_bd_mudado_troca_o_workbook(cache_limpo, monkeypatch):
    monkeypatch.setattr(fonte_api, "_baixa", lambda tok: _pacote(29056.5))
    fonte_api._recarrega_em_fundo()
    wb = fonte_api._cache["wb"]
    monkeypatch.setattr(fonte_api, "_baixa", lambda tok: _pacote(30000.0))
    fonte_api._recarrega_em_fundo()
    assert fonte_api._cache["wb"] is not wb and len(cache_limpo) == 2
    assert fonte_api._cache["wb"]["Segredo"]["C2"].value == 30000.0


def test_o_atualizar_com_o_mesmo_bd_nao_remonta(cache_limpo, monkeypatch):
    monkeypatch.setattr(fonte_api, "_baixa", lambda tok: _pacote(1.0))
    wb = fonte_api.workbook()
    assert fonte_api.workbook(forcar=True) is wb and len(cache_limpo) == 1
    monkeypatch.setattr(fonte_api, "_baixa", lambda tok: _pacote(2.0))
    assert fonte_api.workbook(forcar=True) is not wb and len(cache_limpo) == 2
