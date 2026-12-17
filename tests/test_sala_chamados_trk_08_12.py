# -*- coding: utf-8 -*-
"""Os chamados de tracker na aba Trackers da Sala de controle (08/12/2026, Levi: "ter a lista de chamados de trackers
abertos para aquela usina de forma que seja possível relacionar um chamado a um tracker e a linha do tracker ficar em
azul"). A regra pura mora em `plataforma/sala_chamados.py`."""
import json
from datetime import datetime

import pytest

import sala_chamados as sc

AGORA = datetime(2026, 12, 8, 15, 0)


def _ch(os_, code, site="Thopen - Altair 1 - SP", comp="Estrutura Trackers", sit="aberto", ab=20261201, **k):
    return dict({"os": os_, "codigo_ativo": code, "site_fracttal": site, "componente": comp, "situacao": sit,
                 "data_id_abertura": ab, "fabricante": "STI", "status": "Aguardando retorno do Fabricante"}, **k)


def test_de_tracker_pelo_componente_ou_pelo_codigo():
    assert sc.de_tracker({"componente": "Tracker (TCU)", "codigo_ativo": "X"})
    assert sc.de_tracker({"componente": "NCU"})
    # a OS 17307 veio com o componente "Sem OS de abertura", mas o código é de tracker
    assert sc.de_tracker({"componente": "Sem OS de abertura", "codigo_ativo": "GDEN-GJR100-ETKR1"})
    assert not sc.de_tracker({"componente": "Inversor", "codigo_ativo": "MAB100-INVR3.3"})


def test_prefixo_do_codigo():
    assert sc.prefixo("ALT100-ETKR1.101") == "ALT100"
    assert sc.prefixo("THPN-DMT100-ETKR1") == "THPN-DMT100"
    assert sc.prefixo(" cdr100-rsu1 ") == "CDR100"
    assert sc.prefixo("FRN100") == ""


def test_liga_sozinho_pelo_codigo_do_depara_e_tira_o_de_outra_usina_do_mesmo_site():
    # Altair 3: o TRK5 do gráfico tem o code ALT100-ETKR5.103 no de-para; o ALT100-ETKR5.102 é da Altair 2 (mesmo site)
    linhas = [_ch(1, "ALT100-ETKR5.103"), _ch(2, "ALT100-ETKR5.102"), _ch(3, "ALT100-ETKR1"),
              _ch(4, "ALT100-INVR1.1", comp="Inversor"), _ch(5, "ALT100-ETKR7.103", sit="concluido")]
    itens = sc.chamados_da_usina(linhas, sites=["Thopen - Altair 1 - SP"],
                                 codes_tracker={"ALT100-ETKR5.103": ["TRK5"]},
                                 codes_depara={"ALT100-ETKR5.103": "TRK5", "ALT100-ETKR6.103": "TRK6"},
                                 codes_outras={"ALT100-ETKR5.102"}, agora=AGORA)
    por_os = {x["os"]: x for x in itens}
    assert set(por_os) == {1, 3}                         # o da Altair 2, o de inversor e o concluído ficam fora
    assert por_os[1]["auto"] == ["TRK5"] and por_os[1]["trackers"] == ["TRK5"]
    assert por_os[3]["trackers"] == [] and por_os[3]["depara"] is None      # o ETKR1 (a estrutura) liga à mão
    # o nº da OS abre o Raio X da OS de Garantias em outra aba, não o card do OS Creator (Levi, 17/12/2026)
    assert por_os[1]["dias"] == 7 and por_os[1]["link"] == "/t/engenharia/equipe/os/1?de=garantias"
    assert sc.por_tracker(itens) == {"TRK5": [1]}


def test_entra_pelo_code_base_quando_o_site_difere_e_diz_o_tracker_do_depara_fora_do_grafico():
    linhas = [_ch(10, "THPN-DMT100-ETKR3.100", site="Thopen - Diamantino - MT"),
              _ch(11, "XYZ100-ETKR3.100", site="Outra - Usina - SP")]
    itens = sc.chamados_da_usina(linhas, sites=["Thopen - Diamantino 1 - MT"], codes_tracker={},
                                 codes_depara={"THPN-DMT100-ETKR3.100": "TRK3", "THPN-DMT100-ETKR4.100": "TRK4"},
                                 agora=AGORA)
    assert [x["os"] for x in itens] == [10]
    assert itens[0]["depara"] == "TRK3" and itens[0]["trackers"] == []


def test_sem_depara_entra_pelo_site_e_os_mais_antigos_primeiro():
    linhas = [_ch(20, "VRG100-ETKR92.100", site="Thopen - Vargem Grande 1 - ES", ab=20261120),
              _ch(21, "VRG100-ETKR1", site="Thopen - Vargem Grande 1 - ES", ab=20261010, sit="verificacao")]
    itens = sc.chamados_da_usina(linhas, sites=["Thopen - Vargem Grande 1 - ES"], agora=AGORA)
    assert [x["os"] for x in itens] == [21, 20]


def test_ligacao_manual_soma_a_automatica_e_desliga(tmp_path):
    lig = sc.Ligacoes(str(tmp_path / "sala_chamados_trk.json"))
    lig.ligar("pv|123", 3, ["TRK8", "TRK9", "TRK8", " "], "Levi", AGORA)
    assert lig.da_usina("pv|123") == {"3": {"trackers": ["TRK8", "TRK9"], "por": "Levi", "em": "2026-12-08 15:00"}}
    linhas = [_ch(3, "ALT100-ETKR1"), _ch(1, "ALT100-ETKR5.103")]
    lig.ligar("pv|123", 1, ["TRK5", "TRK7"], "Levi", AGORA)
    itens = sc.chamados_da_usina(linhas, sites=["Thopen - Altair 1 - SP"], codes_tracker={"ALT100-ETKR5.103": ["TRK5"]},
                                 codes_depara={"ALT100-ETKR5.103": "TRK5"}, ligacoes=lig.da_usina("pv|123"), agora=AGORA)
    por_os = {x["os"]: x for x in itens}
    assert por_os[3]["manual"] == ["TRK8", "TRK9"] and por_os[3]["por"] == "Levi"
    assert por_os[1]["auto"] == ["TRK5"] and por_os[1]["manual"] == ["TRK7"]   # o automático não repete na manual
    lig.ligar("pv|123", 3, [], "Levi", AGORA)
    assert "3" not in lig.da_usina("pv|123")
    lig.ligar("pv|123", 1, [], "Levi", AGORA)
    assert json.loads((tmp_path / "sala_chamados_trk.json").read_text(encoding="utf-8")) == {}   # a usina vazia sai


def test_ligacao_recusa_o_que_nao_presta(tmp_path):
    lig = sc.Ligacoes(str(tmp_path / "x.json"))
    with pytest.raises(ValueError):
        lig.ligar("pv|1", "abc", ["TRK1"], "x", AGORA)
    with pytest.raises(ValueError):
        lig.ligar("", 1, ["TRK1"], "x", AGORA)
    with pytest.raises(ValueError):
        lig.ligar("pv|1", 1, "TRK1", "x", AGORA)
    with pytest.raises(ValueError):
        lig.ligar("pv|1", 1, [f"T{i}" for i in range(sc.MAX_TRACKERS + 1)], "x", AGORA)


# ── a rota /api/sala/chamados-trk, com o livro, o de-para e o cadastro dublados ──────────────────────────────────────
class _Livro:
    def __init__(self, linhas):
        self._l = linhas

    def linhas(self):
        return self._l, False, "2026-12-08T15:00:00"


@pytest.fixture
def rota(monkeypatch, tmp_path):
    import app
    import diag_tratamento as dt
    linhas = [[c.get(k) for k in dt.CAB_CHAMADO] for c in (
        _ch(101, "ALT100-ETKR5.103"), _ch(102, "ALT100-ETKR1"), _ch(103, "ALT100-ETKR5.102"))]
    dp = {"usinas": ["Altair 3 (75)"], "usina_fracttal": "Thopen - Altair 1 - SP",
          "trackers": [{"tracker": "TRK5", "code": "ALT100-ETKR5.103"}, {"tracker": "TRK6", "code": "ALT100-ETKR6.103"}]}
    outra = {"trackers": [{"tracker": "TRK5", "code": "ALT100-ETKR5.102"}]}
    monkeypatch.setattr(app, "_dtr_chamados_livro", lambda: _Livro(linhas))
    monkeypatch.setattr(app, "_falhas_trk_nome_cadastro", lambda pid: "Altair 3 (75)")
    monkeypatch.setattr(app, "_trk_depara_usina", lambda f, n: dp)
    monkeypatch.setattr(app, "_trk_depara_carregar", lambda: {"por_usina": {("pv", "altair 3"): dp, ("pv", "altair 2"): outra}})
    monkeypatch.setattr(app, "_frac_fractall_map", lambda: {"altair 3 (75)": "Thopen - Altair 1 - SP"})
    monkeypatch.setattr(app, "_falhas_os_trk_par",
                        lambda f, pid, u, t: ({"code": "ALT100-ETKR5.103"}, None) if t == "TRK5" else (None, "fora"))
    monkeypatch.setattr(app, "_SALA_CHAMADOS_TRK", sc.Ligacoes(str(tmp_path / "lig.json")))
    return app


def test_rota_lista_liga_e_desliga(rota):
    q = "/api/sala/chamados-trk?fonte=pv&pid=75&usina=Altair%203%20(75)&ids=TRK5|TRK6|TRK7"
    with rota.app.test_client() as c:
        with c.session_transaction() as s:
            s["auth"] = True
        j = c.get(q).get_json()
        assert j["ok"] and j["chamados_ok"]
        assert [x["os"] for x in j["chamados"]] == [101, 102]          # o 103 é o TRK5 da Altair 2
        assert j["por_tracker"] == {"TRK5": [101]}
        r = c.post("/api/sala/chamados-trk", json={"fonte": "pv", "pid": "75", "os": 102, "trackers": ["TRK7"]})
        assert r.status_code == 200 and r.get_json()["ligacao"]["trackers"] == ["TRK7"]
        assert c.get(q).get_json()["por_tracker"] == {"TRK5": [101], "TRK7": [102]}
        c.post("/api/sala/chamados-trk", json={"fonte": "pv", "pid": "75", "os": 102, "trackers": []})
        assert c.get(q).get_json()["por_tracker"] == {"TRK5": [101]}


def test_rota_recusa_quem_so_le(rota, monkeypatch):
    monkeypatch.setattr(rota, "_eu_para_a_tela", lambda: {"grava": False})
    with rota.app.test_client() as c:
        with c.session_transaction() as s:
            s["auth"] = True
        r = c.post("/api/sala/chamados-trk", json={"fonte": "pv", "pid": "75", "os": 102, "trackers": ["TRK7"]})
        assert r.status_code == 403
def test_a_os_do_chamado_abre_o_raio_x_de_garantias_e_nao_o_card():
    """Levi, 17/12/2026: "quando abrir os trackers, abrir os chamados naqueles trackers e clicar na OS, vai abrir uma aba
    do raio-x da OS da parte de garantia de chamados [...] Não inicie o card da OS". A mesma regra do Prontuário do Nexus
    (a parada do COS abre o card da OS; o chamado, o Raio X noutra aba)."""
    import os
    html = open(os.path.join(os.path.dirname(__file__), "..", "plataforma", "templates", "sala_controle.html"),
                encoding="utf-8").read()
    i = html.index("function blocoChamadosTrk(")
    bloco = html[i:html.index("\n}\n", i)]
    assert 'href="${esc(c.link)}" target="_blank"' in bloco, "o nº da OS abre noutra aba"
    assert "Raio X da OS" in bloco and "OS Creator" not in bloco
