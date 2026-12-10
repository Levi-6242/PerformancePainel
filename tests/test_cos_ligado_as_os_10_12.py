# -*- coding: utf-8 -*-
"""A coluna "Inversores desligados" dos Cards liga cada OS à ocorrência do COS (10/12/2026).

Levi, 10/12/2026: "na coluna de desligados, liga com a ocorrência do COS. Então, procurar a usina do Fracttal junto com o
ativo. Se tiver ocorrência, a gente linka (...) De desligamento. Religamento." A ocorrência é a da Ronda COS, que o Nexus
grava no livro das normalizações (as normalizadas e as ainda abertas). Em dezembro/2026, 404 das 424 traziam o nº da OS:
a ligação é por ele; sem o nº, pelo código do ativo do Fracttal no período da OS, só nas de desligamento. Sem rede."""
from datetime import datetime

import app
import disponibilidade as disp

AGORA = datetime(2026, 12, 10, 12, 0)


def cos(registro, tipo="DESLIGAMENTO_INVERSOR", os_=None, codigos="CPP100-INVR7.1", ini="2026-12-05T16:28:00-03:00",
        fim="2026-12-06T08:25:00-03:00", usina="ATHN-CPP100", aberta=0):
    return {"registro": registro, "os": os_, "usina_codigo": usina, "equipamentos_codigos": codigos, "tipo_falha": tipo,
            "inicio": ini, "normalizado_em": fim, "aberta": aberta, "normalizada": 1}


def os_(folio, code="CPP100-INVR7.1", ini="2026-12-05T16:40:00", fim="2026-12-06T09:00:00", fonte=None):
    return {"folio": folio, "code": code, "ini": ini, "fim": fim, **({"fonte": fonte} if fonte else {})}


def test_liga_pelo_numero_da_os():
    r = disp.ligar_cos([os_(21471)], [cos("reg-1", os_="21471"), cos("reg-2", os_="999")], AGORA)
    (c,) = r[21471]
    assert (c["registro"], c["por"], c["aberta"]) == ("reg-1", "os", False)
    assert (c["ini"], c["fim"]) == ("2026-12-05T16:28:00", "2026-12-06T08:25:00")
    assert c["tipo"] == disp.rotulo_cos("DESLIGAMENTO_INVERSOR")


def test_sem_o_numero_liga_pelo_ativo_do_fracttal_no_periodo_da_os():
    r = disp.ligar_cos([os_(21500)], [cos("reg-3")], AGORA)
    assert [(c["registro"], c["por"]) for c in r[21500]] == [("reg-3", "ativo")]


def test_pelo_ativo_so_desligamento_no_periodo_e_sem_os_de_outra():
    linhas = [cos("outro-ativo", codigos="CPP100-INVR7.2"),
              cos("fora-do-periodo", ini="2026-12-01T08:00:00-03:00", fim="2026-12-01T10:00:00-03:00"),
              cos("de-outra-os", os_="777"),
              cos("nao-e-desligamento", tipo="INVERSOR_FALHA_STRING")]
    assert disp.ligar_cos([os_(21500)], linhas, AGORA) == {}


def test_ocorrencia_ainda_aberta_no_cos_vale_ate_agora():
    r = disp.ligar_cos([os_(21600, ini="2026-12-09T10:00:00", fim=None)],
                       [cos("reg-4", ini="2026-12-08T07:00:00-03:00", fim=None, aberta=1)], AGORA)
    (c,) = r[21600]
    assert (c["registro"], c["aberta"], c["fim"]) == ("reg-4", True, None)


def test_a_linha_da_thopen_e_a_propria_ocorrencia():
    linha = cos("reg-5", os_=None, codigos="THPN-GTB100-INVR4.2", usina="THPN-GTB100")
    folio = disp._folio_cos(linha)                       # sem OS, o negativo estável pelo registro
    r = disp.ligar_cos([os_(folio, code="THPN-GTB100-INVR4.2", fonte="cos")], [linha], AGORA)
    assert [(c["registro"], c["por"]) for c in r[folio]] == [("reg-5", "os")]


def test_o_cliente_na_frente_do_codigo_nao_separa_o_mesmo_ativo():
    # a OS escreve "THPN-JNC100-INVR1.4" e a Ronda COS "JNC100-INVR1.4" (e o contrário): é o mesmo inversor
    r = disp.ligar_cos([os_(21091, code="THPN-JNC100-INVR1.4")], [cos("reg-6", codigos="JNC100-INVR1.4")], AGORA)
    assert [c["registro"] for c in r[21091]] == ["reg-6"]
    r = disp.ligar_cos([os_(21092, code="GTB100-INVR4.2")], [cos("reg-7", codigos="THPN-GTB100-INVR4.2")], AGORA)
    assert [c["registro"] for c in r[21092]] == ["reg-7"]
    # sem a usina no código (uma parte só) não liga: o "INVR4.2" de uma usina não é o de outra
    assert disp.ligar_cos([os_(21093, code="INVR4.2")], [cos("reg-8", codigos="THPN-GTB100-INVR4.2")], AGORA) == {}


def test_a_normalizacao_desfeita_nao_liga():
    desfeita = dict(cos("reg-9", os_="21471"), normalizada=0)
    assert disp.ligar_cos([os_(21471)], [desfeita], AGORA) == {}


def test_a_os_relacionada_tambem_liga():
    linha = dict(cos("reg-10", os_="21000"), os_relacionadas="21471; 21480")
    r = disp.ligar_cos([os_(21471), os_(21480), os_(21000)], [linha], AGORA)
    assert sorted(r) == [21000, 21471, 21480]


def test_o_indice_leva_a_ocorrencia_em_cada_os_e_o_pacote_da_sala_tambem(monkeypatch):
    dados = {"meses": {"2026-12": {"periodo": {"ini": "2026-12-01", "fim": "2026-12-31"},
                                   "usinas": [{"usina": "Campo Alegre", "fracttal": "Athon - CPP", "cliente": "Athon",
                                               "pot_kwp": 1000.0}],
                                   "oss": [dict(os_(21471), tipos=["Corretiva Emergencial"], usinas=["Campo Alegre"]),
                                           dict(os_(21999, code="CPP100-INVR9.9"), tipos=["Religamento"],
                                                usinas=["Campo Alegre"])]}}}
    app._disp_ligar_cos(dados, [cos("reg-1", os_="21471")])
    a, b = dados["meses"]["2026-12"]["oss"]
    assert [c["registro"] for c in a["cos"]] == ["reg-1"]
    assert b["cos"] == []                       # lida e sem ocorrência: a tela pode dizer "sem ocorrência no COS"
    monkeypatch.setattr(app, "_frac_disp_dados", lambda: dados)
    pac = {o["folio"]: o for o in app._falhas_disp_mes("2026-12")["oss"]}
    assert [c["registro"] for c in pac[21471]["cos"]] == ["reg-1"] and pac[21999]["cos"] == []


def test_o_indice_de_antes_do_campo_sai_sem_a_chave_preenchida(monkeypatch):
    dados = {"meses": {"2026-12": {"periodo": {"ini": "2026-12-01", "fim": "2026-12-31"},
                                   "usinas": [{"usina": "Campo Alegre"}], "oss": [dict(os_(21471), usinas=["Campo Alegre"])]}}}
    monkeypatch.setattr(app, "_frac_disp_dados", lambda: dados)
    assert app._falhas_disp_mes("2026-12")["oss"][0]["cos"] is None   # não lida: a tela não diz "sem ocorrência"
