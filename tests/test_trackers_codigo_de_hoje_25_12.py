# -*- coding: utf-8 -*-
"""O tracker que trocou de código no Fracttal segue ligado ao supervisório (25/12/2026). O PCM trocou 11,5 mil códigos em
23/12; o de-para dos trackers e os chamados abertos guardam o código antigo. Sem a tradução, o "Criar OS" procurava um
ativo que não existe mais e o chamado aberto deixava de pintar o tracker de azul."""
import app
import sala_chamados as sc
from datetime import datetime

ANT, HOJE, OUTRO = "UFV100-ETKR1.1", "CLI-UFV100-ETKR1.1", "CLI-UFV100-ETKR1.2"


def _liga(monkeypatch, antigos):
    def t(num, code):
        return {"tracker": f"TRK{num}", "num": num, "fracttal": None, "code": code, "cabine": None, "casou": "", "obs": None,
                "situacao": "casado"}
    ls = [t(1, ANT), t(2, OUTRO), t(3, None)]
    u = {"fonte": "pv", "usina": "Alfa 1", "usina_fracttal": "Cliente - Alfa 1", "trackers": ls,
         "por_num": {x["num"]: x for x in ls}}
    monkeypatch.setattr(app, "_trk_depara_carregar", lambda: {"por_usina": {("pv", app._trk_depara_nrm("Alfa 1")): u}})
    monkeypatch.setattr(app, "_falhas_trk_nome_cadastro", lambda pid: "Alfa 1")
    monkeypatch.setitem(app._NEXUS_COD, "antigos", antigos)
    return ls


def test_o_depara_sai_com_o_codigo_de_hoje(monkeypatch):
    ls = _liga(monkeypatch, {ANT: HOJE})
    d = app._trk_depara_usina("pv", "Alfa 1")
    assert [x["code"] for x in d["trackers"]] == [HOJE, OUTRO, None]
    assert [d["por_num"][n]["code"] for n in ("1", "2", "3")] == [HOJE, OUTRO, None]
    assert ls[0]["code"] == ANT                              # a planilha em memória não muda
    par, motivo = app._falhas_os_trk_par("pv", "9", "Alfa 1", "TRK1")
    assert par["code"] == HOJE and motivo is None
    assert app._sala_ch_todos_codes() == {HOJE, OUTRO}


def test_sem_troca_fica_como_era(monkeypatch):
    _liga(monkeypatch, {})
    assert [x["code"] for x in app._trk_depara_usina("pv", "Alfa 1")["trackers"]] == [ANT, OUTRO, None]


def test_o_chamado_aberto_com_o_codigo_antigo_ou_o_novo_liga_no_tracker():
    def ch(os_, code):
        return {"os": os_, "codigo_ativo": code, "site_fracttal": "Outro nome", "componente": "Tracker", "situacao": "aberto",
                "data_id_abertura": 20261201}
    linhas = [ch(1, ANT), ch(2, HOJE)]
    k = dict(codes_tracker={HOJE: ["TRK1"]}, codes_depara={HOJE: "TRK1"}, agora=datetime(2026, 12, 25, 12))
    itens = sc.chamados_da_usina(linhas, hoje={ANT: HOJE}, **k)
    assert {x["os"]: x["trackers"] for x in itens} == {1: ["TRK1"], 2: ["TRK1"]}
    assert itens[0]["codigo"] == ANT                         # a tela mostra o código que está na OS
    assert [x["os"] for x in sc.chamados_da_usina(linhas, **k)] == [2]


def test_a_busca_no_fracttal_vai_no_codigo_de_hoje(monkeypatch):
    pedidos = []
    monkeypatch.setitem(app._NEXUS_COD, "antigos", {ANT: HOJE})
    monkeypatch.setattr(app, "_frac_ativo_exato", lambda code, falhas=None: pedidos.append(code) or {"id": 1, "code": code})
    assert app._frac_ativo(ANT)["code"] == HOJE and app._frac_ativo(OUTRO)["code"] == OUTRO
    assert pedidos == [HOJE, OUTRO]
