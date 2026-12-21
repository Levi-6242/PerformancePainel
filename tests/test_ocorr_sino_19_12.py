# -*- coding: utf-8 -*-
"""O sino do tempo real não repete, não diz "voltou" sem prova e não chama de nova a parada que vem de antes (auditoria
das Ocorrências, 19/12/2026, achado A10: de 960 avisos "parou" de 16 a 18/12, 71 eram repetição e 13 dos 29 "voltou" eram
falsos)."""
from datetime import datetime

import sala_controle as S

HOJE = "2026-12-16"


def oc(aberta=True, voltou=None, k="t|Ibaté 2|Tracker 7|" + HOJE):
    return {k: {"tipo": "t", "usina": "Ibaté 2", "inversor": "", "item": "Tracker 7", "inicio": HOJE + " 11:40",
                "aberta": aberta, "voltou": (not aberta) if voltou is None else voltou}}


def sino(tmp_path):
    a = S.Avisos(str(tmp_path / "sala_avisos.json"))
    a.atualizar({}, HOJE, ["m", 0], datetime(2026, 12, 16, 6, 0))          # a 1ª vez só semeia
    return a


def passo(a, n, ocs, hora):
    return a.atualizar(ocs, HOJE, ["m", n], datetime(2026, 12, 16, hora, 8))


def tipos(a):
    return [x["tipo"] for x in a.depois_de(None)["avisos"]]


def test_a_chave_que_some_e_reaparece_nao_avisa_de_novo(tmp_path):
    # Ibaté 2, 16/12/2026: os mesmos 42 trackers avisados às 12:08 e de novo às 14:28
    a = sino(tmp_path)
    assert passo(a, 1, oc(), 12) == 1
    assert passo(a, 2, {}, 13) == 0            # a publicação veio sem a chave: a memória do dia a guarda
    assert passo(a, 3, oc(), 14) == 0
    assert tipos(a) == ["parou"]


def test_voltou_so_com_a_chave_fechada_em_duas_publicacoes_seguidas(tmp_path):
    # Ipixuna do Pará, Inv 2.5 string 10: parou 09:17, "voltou" 11:27, parou 12:08 e seguiu parada até 19/12
    a = sino(tmp_path)
    passo(a, 1, oc(), 9)
    assert passo(a, 2, oc(aberta=False), 11) == 0         # uma publicação fechada não basta
    assert passo(a, 3, oc(), 12) == 0                     # reabriu: para o sino nunca deixou de estar parada
    assert passo(a, 4, oc(aberta=False), 13) == 0
    assert passo(a, 5, oc(aberta=False), 14) == 1         # a segunda seguida: voltou
    assert tipos(a) == ["parou", "voltou"]
    assert passo(a, 6, oc(), 15) == 1                     # parou de novo DEPOIS de um voltou dito: avisa
    assert tipos(a) == ["parou", "voltou", "parou"]


def test_sem_a_volta_provada_o_sino_nao_diz_voltou(tmp_path):
    a = sino(tmp_path)
    passo(a, 1, oc(), 9)
    for n in (2, 3, 4):                                   # fora do aberto, mas "a confirmar" / "sem notícia"
        assert passo(a, n, oc(aberta=False, voltou=False), 9 + n) == 0
    assert tipos(a) == ["parou"]


def test_parada_que_cruza_a_meia_noite_vem_de_antes():
    rows = [{"usina": "U", "tracker": "T1", "inicio": "2026-12-13 08:00", "fim": None},              # aberta desde 13/12
            {"usina": "U", "tracker": "T2", "inicio": "2026-12-14 08:00", "fim": "2026-12-16 09:00"},  # cruzou o dia 15
            {"usina": "U", "tracker": "T3", "inicio": "2026-12-15 08:00", "fim": "2026-12-15 16:00"},  # voltou ontem
            {"usina": "U", "tracker": "T4", "inicio": "2026-12-16 07:00", "fim": None}]              # é de hoje
    assert S.parados_no_fim_do_dia(rows, "2026-12-15") == {("U", "T1"), ("U", "T2")}


def test_a_ocorrencia_de_hoje_leva_o_estado_do_worker():
    pac = {"strings": {"episodios": [
               {"usina": "U", "inversor": "Inv 1", "string": "3", "d0": HOJE, "d1": HOJE, "inicio": HOJE + " 09:00",
                "fim": None, "estado": "em_aberto"},
               {"usina": "U", "inversor": "Inv 1", "string": "4", "d0": HOJE, "d1": HOJE, "inicio": HOJE + " 09:00",
                "fim": HOJE + " 11:00", "estado": "voltou"},
               {"usina": "U", "inversor": "Inv 1", "string": "5", "d0": HOJE, "d1": HOJE, "inicio": HOJE + " 09:00",
                "fim": None, "estado": "sem_noticia"}]},
           "trackers": {"rows": [
               {"usina": "U", "tracker": "T1", "inicio": HOJE + " 08:00", "fim": None, "estado": "em_aberto"},
               {"usina": "U", "tracker": "T2", "inicio": HOJE + " 08:00", "fim": None, "estado": "sem_noticia"}]}}
    o = S.ocorrencias_de_hoje(pac, HOJE)
    est = {k.split("|")[-2]: (v["aberta"], v["voltou"]) for k, v in o.items()}
    assert est == {"3": (True, False), "4": (False, True), "5": (False, False), "T1": (True, False), "T2": (False, False)}
