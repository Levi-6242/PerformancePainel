# -*- coding: utf-8 -*-
"""O vínculo automático OS × ocorrência de string (30/11/2026). Levi: "faz o vínculo automático OS × ocorrência". Os casos
são os de novembro: a Tanabi 1.14 com a OS 20180 (Ipv2, 4, 9, 12), a Mandaguaçu 4.4 com a 9915 de julho (anterior à
parada: não liga), a Aparecida 3 (o "Inversor 3" da fonte é o "Inversor 1.3" do Fracttal)."""
import app
import falhas_vinculos as FV


def _ep(usina, pid, inv, st, d0, fonte="pv"):
    return {"fonte": fonte, "plant_id": pid, "usina": usina, "inversor": inv, "string": st, "d0": d0,
            "inicio": d0 + " 07:00"}


def _os(n, usina, inv, strings, evento, status="Em andamento", pid=None):
    return {"os": n, "usina": usina, "inversor": inv, "strings": strings, "data_evento": evento, "status": status,
            "plant_id": pid}


def _chaves(novas):
    return sorted((d["equipamento"], d["dia_inicio"], d["os"]) for d in FV.vigentes(novas))


def test_liga_a_os_que_cita_a_string_parada_no_mesmo_inversor():
    eps = [_ep("Tanabi", "175", "Inversor 1.14", s, "2026-11-20") for s in ("Ipv2", "Ipv4", "Ipv9", "Ipv12")]
    oss = [_os("20180", "Tanabi", "Inversor 1.14", "ST 02, ST 04, ST 09, ST 12", "2026-11-20", pid="175")]
    novas = FV.automaticos(eps, oss, [])
    assert _chaves(novas) == [("Inversor 1.14", "2026-11-20", 20180)]          # uma por inversor e dia de início
    assert {d["origem"] for d in FV.vigentes(novas)} == {"auto"}


def test_nao_liga_a_os_de_antes_da_parada_a_cancelada_nem_a_de_outra_string():
    eps = [_ep("Mandaguaçu", "140", "Inversor 4.4", "Ipv5", "2026-10-01")]
    assert FV.automaticos(eps, [_os("9915", "Mandaguaçu", "Inversor 4.4", "5", "2026-07-23", "Concluída", "140")], []) == []
    assert FV.automaticos(eps, [_os("9", "Mandaguaçu", "Inversor 4.4", "5", "2026-10-02", "Cancelada", "140")], []) == []
    assert FV.automaticos(eps, [_os("8", "Mandaguaçu", "Inversor 4.4", "6", "2026-10-02", pid="140")], []) == []
    assert FV.automaticos(eps, [_os("7", "Mandaguaçu", "Inversor 4.5", "5", "2026-10-02", pid="140")], []) == []
    # a concluída DEPOIS do início entra: é ela que diz "concluída e a string segue parada"
    assert _chaves(FV.automaticos(eps, [_os("10", "Mandaguaçu", "Inversor 4.4", "ST 05", "2026-10-03", "Concluída", "140")],
                                  [])) == [("Inversor 4.4", "2026-10-01", 10)]


def test_a_ocorrencia_que_ja_voltou_nao_liga_a_os_aberta_depois():
    # Tanabi 1.14: caiu e voltou em 10/11; a 20180 é de 20/11 e não é dela; a de 22/11 (em aberto) é
    eps = [dict(_ep("Tanabi", "175", "Inversor 1.14", "Ipv2", "2026-11-10"), fim="2026-11-10 15:00"),
           _ep("Tanabi", "175", "Inversor 1.14", "Ipv2", "2026-11-22")]
    oss = [_os("20180", "Tanabi", "Inversor 1.14", "2", "2026-11-20", pid="175")]
    assert _chaves(FV.automaticos(eps, oss, [])) == [("Inversor 1.14", "2026-11-22", 20180)]


def test_o_inversor_de_um_nivel_casa_com_o_1_ponto_do_fracttal():
    assert FV.mesmo_inversor("Inversor 3", "Inversor 1.3") and FV.mesmo_inversor("INVERSOR03", "Inversor 1.3")
    assert not FV.mesmo_inversor("Inversor 3", "Inversor 2.3") and not FV.mesmo_inversor("Inversor 1.3", "Inversor 3")
    eps = [_ep("Aparecida 3", "298", "Inversor 3", "ST 28", "2026-11-17", fonte="pg")]
    assert _chaves(FV.automaticos(eps, [_os("19895", "Aparecida 3", "Inversor 1.3", "ST 28", "2026-11-18")], [])) == [
        ("Inversor 3", "2026-11-17", 19895)]


def test_a_decisao_da_pessoa_vence_o_automatico():
    eps = [_ep("Tanabi", "175", "Inversor 1.14", "Ipv2", "2026-11-20")]
    oss = [_os("20180", "Tanabi", "Inversor 1.14", "2", "2026-11-20", pid="175"),
           _os("20199", "Tanabi", "Inversor 1.14", "2", "2026-11-21", pid="175")]
    desv = [FV.linha("strings", "pv", "175", "Inversor 1.14", "2026-11-20", 20180, "desvincular")]
    assert _chaves(FV.automaticos(eps, oss, desv)) == [("Inversor 1.14", "2026-11-20", 20199)]   # a desvinculada não volta
    mao = [FV.linha("strings", "pv", "175", "Inversor 1.14", "2026-11-20", 99, "vincular")]
    assert FV.automaticos(eps, oss, mao) == []                                   # vinculada à mão: o automático não entra
    ja = FV.automaticos(eps, oss, [])
    assert FV.automaticos(eps, oss, ja) == []                                    # a 2ª volta não repete


def test_o_worker_grava_so_o_que_falta_e_a_tela_mostra_o_auto(monkeypatch):
    gravadas = []
    monkeypatch.setattr(app, "FV_AUTO", True)
    monkeypatch.setattr(app._FV_DECISOES, "linhas", lambda: [])
    monkeypatch.setattr(app._FV_DECISOES, "acrescentar", lambda novas: gravadas.extend(novas) or len(novas))
    pac = {"strings": {"episodios": [_ep("Tanabi", "175", "Inversor 1.14", "Ipv2", "2026-11-20")]},
           "strings_os": [_os("20180", "Tanabi", "Inversor 1.14", "2", "2026-11-20", pid="175")]}
    assert app._fv_auto(pac) == 1 and len(gravadas) == 1
    monkeypatch.setattr(app._FV_DECISOES, "linhas", lambda: None)                # sem leitura boa do livro: não grava
    assert app._fv_auto(pac) == 0
    html = open(app.os.path.join(app._AQUI, "templates", "falhas.html"), encoding="utf-8").read()
    assert "Vínculo automático: a OS de recomposição cita esta string neste inversor" in html
