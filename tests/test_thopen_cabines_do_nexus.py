# -*- coding: utf-8 -*-
"""As cabines pelo cadastro do Nexus quando o BD_Thopen as numera de outro jeito (16/12/2026, a Fernandópolis).

Levi: "A cabine 1 vai do inversor 1.1 ao 1.8. Cabine 2 vai do inversor 2.1 ao 2.4. E cabine 3 vai do inversor 3.1 ao
3.8 (...) a gente aplica a partir de dezembro mesmo, mas só para considerar a cabine certa". O BD tinha a 2 e a 3
trocadas (2.1 a 2.8 e 3.1 a 3.4, com o SKID 2 e o SKID 3 iguais); o Nexus e a PV Operation têm 8, 4 e 8 (a parte
"Fernandópolis 2", 730,8 kWp, bate kWh a kWh com o SKID 3 do BD em dezembro). Sem rede: os dados são de mentira."""
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "thopen"))

import operacao_mes  # noqa: E402

D = dt.date
F = "Fernandópolis"
BD_TROCADO = {1: 8, 2: 8, 3: 4}
NEXUS = {1: 8, 2: 4, 3: 8}


def _d(monkeypatch, bd=BD_TROCADO, nexus=NEXUS):
    monkeypatch.setenv("THOPEN_LOGIN", "0")
    import dashboard_thopen as d
    monkeypatch.setattr(d, "_inv_por_cabine", lambda u: dict(bd))
    monkeypatch.setattr(d, "_inv_por_cabine_nexus", lambda u: dict(nexus))
    return d


def test_a_fernandopolis_esta_declarada_de_dezembro_em_diante():
    assert operacao_mes.CABINES_DO_NEXUS[F] == (2026, 12)


def test_o_bd_com_a_2_e_a_3_trocadas_vale_o_nexus(monkeypatch):
    d = _d(monkeypatch)
    assert d._bd_para_ug(F) == {1: 1, 2: 3, 3: 2}
    assert d._ug_cfg(F, 2026, 12) == {"n": 3, "inv": NEXUS, "pvop": None}
    assert d._ug_cfg(F, 2027, 1)["inv"] == NEXUS
    assert d._ug_cfg(F, 2026, 11) is None                       # antes de dezembro não há UG (o mês fechado fica)


def test_o_bd_corrigido_da_o_mesmo(monkeypatch):
    """A correção do BD (Levi trocou as colunas no OneDrive) chega quando chegar: a conta não muda."""
    d = _d(monkeypatch, bd=NEXUS)
    assert d._bd_para_ug(F) == {1: 1, 2: 2, 3: 3}
    assert d._ug_cfg(F, 2026, 12) == {"n": 3, "inv": NEXUS, "pvop": None}


def test_sem_as_mesmas_contagens_nao_se_chuta(monkeypatch):
    # o Nexus com outro total, ou sem o cadastro lido ainda: a Fernandópolis fica sem UG, nunca com a cabine errada
    for nexus in ({1: 8, 2: 4, 3: 9}, {}, {1: 20}):
        d = _d(monkeypatch, nexus=nexus)
        assert d._bd_para_ug(F) is None
        assert d._ug_cfg(F, 2026, 12) is None
    # duas cabines do BD com a mesma contagem e nenhuma com o número certo: não dá para dizer qual é qual
    d = _d(monkeypatch, bd={1: 4, 2: 8, 3: 8, 4: 4}, nexus={1: 8, 2: 4, 3: 4, 4: 8})
    assert d._bd_para_ug(F) is None


def test_usina_fora_da_lista_segue_o_bd(monkeypatch):
    d = _d(monkeypatch)
    assert d._bd_para_ug("Guatambu") is None
    assert d._ug_cfg("Guatambu", 2026, 12) == {"n": 3, "inv": BD_TROCADO, "pvop": None}


def test_a_geracao_do_skid_vai_para_a_ug_certa(monkeypatch):
    d = _d(monkeypatch)
    hdr = ["Data", "Energia Produzida (kWh)", "SKID 1 (kWh)", "SKID 2 (kWh)", "SKID 3 (kWh)"]
    linhas = [hdr, [dt.datetime(2026, 11, 30), 10.0, 4.0, 4.0, 2.0], [dt.datetime(2026, 12, 4), 14.0, 5.4, 5.7, 2.9]]
    monkeypatch.setattr(d, "_wb", lambda: {F: None})
    monkeypatch.setattr(d, "_range_rows", lambda ws, ref: linhas)
    monkeypatch.setattr(d, "_state", dict(d._state, daily={F: (F, "A1")}, df={}))
    g = d._ger_por_ug(F)
    assert g[D(2026, 11, 30)] == {1: 4.0, 2: 4.0, 3: 2.0}         # antes de dezembro, como o BD diz
    assert g[D(2026, 12, 4)] == {1: 5.4, 2: 2.9, 3: 5.7}          # a UG 2 é o SKID 3 do BD (4 inversores)
    assert d._ger_por_ug(F)[D(2026, 12, 4)] == {1: 5.4, 2: 2.9, 3: 5.7}    # a 2ª leitura (do cache) igual
    # sem o de-para confirmado, dezembro fica sem a geração por UG (nunca a da cabine errada)
    monkeypatch.setattr(d, "_inv_por_cabine_nexus", lambda u: {})
    assert d._ger_por_ug(F)[D(2026, 12, 4)] == {}
    assert d._ger_por_ug(F)[D(2026, 11, 30)] == {1: 4.0, 2: 4.0, 3: 2.0}


def test_a_pv_operation_confere_com_as_cabines_do_nexus():
    import pvop_relatorio as p
    fern = [{"usina": F, "nome": n, "kwp": k, "dia": "2026-12-04", "disp_geracao": 100}
            for n, k in (("Fernandópolis 1 (123)", 1461.6), ("Fernandópolis 2 (125)", 730.8),
                         ("Fernandópolis 3 (124)", 1461.6))]
    assert p.partes_por_ug(fern, BD_TROCADO) is None             # pelo BD trocado não confere (o caso de 14/12)
    par = p.partes_por_ug(fern, NEXUS)
    assert par and sorted(par.values()) == [1, 2, 3]
    assert par[p.sem_id("Fernandópolis 2 (125)")] == 2
