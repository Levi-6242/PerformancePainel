# -*- coding: utf-8 -*-
"""Os comentários escritos à mão para os dias de outubro/2026 sem comentário (26/11/2026, `comentarios_pv`): os 42 dias
de perda menor que 1 ponto, pela PV Operation, mais Santo Antônio da Platina em 01/10. Só entram no dia sem comentário;
o relato do COS, a frase das OS e o comentário do BD_Thopen vencem sempre."""
import datetime as dt
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "thopen"))

import comentarios_pv  # noqa: E402
import operacao_mes  # noqa: E402

OS42 = {
    "Santana do Ipanema": [6, 11, 18, 27, 28, 29],
    "Lyon": [2, 16, 21, 22, 24, 29], "Santo Anastacio": [3, 9, 15], "Cambé": [21, 23], "Pharma IV": [13, 15],
    "Sitio dos Nogueiras": [4, 24], "Pharma II": [29], "Santo Antonio da Platina": [29], "Alvares Machado": [14],
    "Itajá": [14], "Ouro Branco III": [18], "Ouro Branco V": [26], "Ceilândia 1": [8], "Céu Azul": [1],
    "Guatambu": [5], "Junco": [23], "Nova Londrina": [27], "Primavera": [25], "Tanabi": [5], "São Bento do Una": [27],
}


def test_os_dias_da_obs_sem_ocorrencia_e_santo_antonio_da_platina_em_01_10_pelos_nomes_do_5080():
    for nome, dias in OS42.items():
        tem = comentarios_pv.por_dia(nome, 2026, 10)
        assert set(dias) <= {d.day for d in tem}, nome
    assert sum(len(v) for v in OS42.values()) == 35            # os 42 menos os 7 da Segredo, cadastrados na Ronda COS
    assert len(comentarios_pv.COMENTARIOS) == 36
    assert comentarios_pv.por_dia("Segredo", 2026, 10) == {}
    assert dt.date(2026, 10, 1) in comentarios_pv.por_dia("Santo Antonio da Platina", 2026, 10)
    assert comentarios_pv.por_dia("Santo Antonio do Platina", 2026, 10) == comentarios_pv.por_dia(
        "Santo Antônio da Platina", 2026, 10)
    assert all(linhas and all(x.strip() for x in linhas) for linhas in comentarios_pv.COMENTARIOS.values())


def test_so_outubro_e_so_a_usina():
    assert comentarios_pv.por_dia("Lyon", 2026, 11) == {}
    assert comentarios_pv.por_dia("Usina Nenhuma", 2026, 10) == {}
    a = comentarios_pv.por_dia("Itajá", 2026, 10)
    a[dt.date(2026, 10, 14)].append("mexido")                      # a cópia não muda o texto guardado
    assert comentarios_pv.por_dia("Itajá", 2026, 10)[dt.date(2026, 10, 14)] == [
        "Inversor 2.1 parado das 10:34 às 11:19 (45 min)."]


D14, D15, D16 = dt.date(2026, 10, 14), dt.date(2026, 10, 15), dt.date(2026, 10, 16)


@pytest.fixture
def _card(monkeypatch):
    monkeypatch.setattr(operacao_mes, "_da_usina", lambda *a: lambda x: False)
    monkeypatch.setattr(operacao_mes, "_e_da_usina", lambda *a: lambda x: False)
    monkeypatch.setattr(operacao_mes, "contar", lambda *a: {"por_dia": [], "strings": 0, "trackers": 0})
    monkeypatch.setattr(operacao_mes, "_mes_info", lambda *a: (None, None))
    monkeypatch.setattr(operacao_mes, "disp_por_dia", lambda *a, **k: {D14: 99.1, D15: 98.0, D16: 99.2})
    monkeypatch.setattr(operacao_mes, "os_por_dia", lambda *a, **k: {D15: ["OS 9 - linha seca"]})
    monkeypatch.setattr(comentarios_pv, "_POR_USINA", {"usina a": {D14: ["Inversor 1.1 parado das 10:00 às 10:10."],
                                                                    D15: ["texto da PV que não deve aparecer"]}})
    return {"trackers_episodios": [], "trackers_dia": [], "de_para": [], "comentario_cos_dia": [], "rondas_com_os": []}


def test_o_dia_sem_comentario_leva_o_texto_e_o_dia_com_comentario_fica_com_o_dele(_card):
    r = operacao_mes.resposta(_card, "Usina A", 2026, 10, dt.date(2026, 11, 26))
    dia = {p["dia"]: p for p in r["por_dia"]}
    assert dia["14/10"]["os"] == ["Inversor 1.1 parado das 10:00 às 10:10."]
    assert dia["15/10"]["os"] == ["OS 9 - linha seca"]
    assert dia["16/10"]["os"] == []
    assert set(r) == set(operacao_mes.CHAVES)


def test_o_complemento_vai_depois_do_comentario_do_dia_sem_tirar_nada(_card, monkeypatch):
    monkeypatch.setattr(comentarios_pv, "_COMPL_POR_USINA", {"usina a": {D15: ["A perda vem da leitura da PV."],
                                                                          D16: ["Texto num dia sem comentário."]}})
    r = operacao_mes.resposta(_card, "Usina A", 2026, 10, dt.date(2026, 11, 26))
    dia = {p["dia"]: p for p in r["por_dia"]}
    assert dia["15/10"]["os"] == ["OS 9 - linha seca", "A perda vem da leitura da PV."]
    assert dia["16/10"]["os"] == ["Texto num dia sem comentário."]
    assert dia["14/10"]["os"] == ["Inversor 1.1 parado das 10:00 às 10:10."]


def test_os_complementos_de_outubro():
    nl = comentarios_pv.complementos("Nova Londrina", 2026, 10)
    assert {d.day for d in nl} == {2, 3, 7, 17, 18, 20, 21, 22, 23, 24, 25, 26}
    assert all("inversor 3" in ls[0] for ls in nl.values())
    assert set(comentarios_pv.complementos("Mandaguaçu", 2026, 10)) == {dt.date(2026, 10, 12)}
    assert comentarios_pv.complementos("Nova Londrina", 2026, 9) == {}       # novembro ganhou os seus em 02/12/2026
    santana = sum(comentarios_pv.por_dia("Santana do Ipanema", 2026, 10).values(), [])
    assert not any("1.20" in x or "1.21" in x for x in santana)


def test_com_o_bd_tambem_so_no_dia_sem_comentario(_card):
    bd = ({D14: 99.1, D15: 98.0}, {D15: ["Comentário da equipe no BD"]})
    r = operacao_mes.resposta(_card, "Usina A", 2026, 10, dt.date(2026, 11, 26), bd=bd)
    dia = {p["dia"]: p for p in r["por_dia"]}
    assert dia["14/10"]["os"] == ["Inversor 1.1 parado das 10:00 às 10:10."]
    assert dia["15/10"]["os"] == ["Comentário da equipe no BD"]


def test_a_linha_fixa_da_aberta_da_lugar_a_que_diz_o_que_houve_e_o_complemento_vem_depois(_card, monkeypatch):
    fixa = "Inversor 1.2 desligado desde 15/10 às 06:00, em atendimento pelo COS."
    monkeypatch.setattr(operacao_mes, "os_por_dia", lambda *a, **k: {D15: ["Relato do COS.", fixa],
                                                                      D16: ["Inversor 1.2 desligado (outro texto)."]})
    monkeypatch.setattr(comentarios_pv, "_TROCAS_POR_USINA", {"usina a": {
        D15: [(fixa, "Inversor 1.2 desligado por furto das strings (OS 1).")],
        D16: [(fixa, "não entra: a linha do dia não é a fixa")]}})
    monkeypatch.setattr(comentarios_pv, "_COMPL_POR_USINA", {"usina a": {D15: ["Furto também no 1.3."]}})
    r = operacao_mes.resposta(_card, "Usina A", 2026, 10, dt.date(2026, 11, 26))
    dia = {p["dia"]: p for p in r["por_dia"]}
    assert dia["15/10"]["os"] == ["Relato do COS.", "Inversor 1.2 desligado por furto das strings (OS 1).",
                                  "Furto também no 1.3."]
    assert dia["16/10"]["os"] == ["Inversor 1.2 desligado (outro texto)."]


def test_os_furtos_de_novembro_na_aparecida_3_e_na_guaratingueta_5():
    nov = dt.date(2026, 11, 1)
    apr = comentarios_pv.complementos("Aparecida III", 2026, 11)
    assert apr == comentarios_pv.complementos("Aparecida 3", 2026, 11)          # o nome da tela e o canônico
    assert {d.day for d in apr} == set(range(16, 31))
    assert {d.day for d in comentarios_pv.complementos("Guaratinguetá V", 2026, 11)} == set(range(25, 31))
    assert comentarios_pv.complementos("Guaratinguetá 5", 2026, 11) == comentarios_pv.complementos("Guaratinguetá V", 2026, 11)
    for ls in list(apr.values()) + list(comentarios_pv.complementos("Guaratinguetá V", 2026, 11).values()):
        assert all("furto" in x.lower() and "OS " in x for x in ls)
    tr = comentarios_pv.trocas("Aparecida III", 2026, 11)
    assert {d.day for d in tr} == set(range(19, 31))
    assert all(a.endswith("em atendimento pelo COS.") and "OS " in b for ps in tr.values() for a, b in ps)
    assert comentarios_pv.trocas("Aparecida 3", 2026, 10) == {} and comentarios_pv.complementos("Aparecida 3", 2026, 10) == {}
    assert nov not in apr


def test_santo_anastacio_e_leitura_da_pv():
    """01/12/2026: a PV zerava o 1.1 e o 1.3 de Santo Anastácio, mas o contador do supervisório mostra que geraram (o logger
    da usina estava instável). Outubro e novembro levam o texto da leitura; nos dias com relato do COS (os cadastros
    errados de outubro), ele fica sozinho."""
    out = comentarios_pv.por_dia("Santo Anastacio", 2026, 10)
    assert all(any("leitura da PV" in x for x in out[dt.date(2026, 10, d)]) for d in (3, 9, 15))
    assert not any("parado" in x for ls in out.values() for x in ls)
    sub = comentarios_pv.substituicoes("Santo Anastácio", 2026, 10)
    assert {d.day for d in sub} == {19, 20, 21, 24, 26, 28, 31}
    assert len(comentarios_pv.substituicoes("Santo Anastacio", 2026, 11)) == 21          # 01 a 20 e 27 a 30/11
    assert comentarios_pv.substituicoes("Santo Anastacio", 2026, 9) == {}


def test_novembro_clima_e_leitura_da_pv_vem_depois_do_comentario():
    """02/12/2026: o dia de novembro em que a PV contou como saída a baixa geração por clima, ou a leitura do logger, leva o
    texto que diz isso, depois do comentário do dia (sem tirar nada)."""
    cg = comentarios_pv.complementos("Cidade Gaúcha", 2026, 11)
    assert set(cg) == {dt.date(2026, 11, 2), dt.date(2026, 11, 30)}
    assert all(ls[0].startswith("Baixa geração por clima, com a usina disponível") for ls in cg.values())
    assert comentarios_pv.complementos("Monte Aprazível", 2026, 11)[dt.date(2026, 11, 2)][0].startswith("Baixa geração provavelmente por clima")
    caico = comentarios_pv.complementos("Caicó", 2026, 11)
    assert {d.day for d in caico} == {1, 2, 3, 4, 5, 6} and all("contador de energia" in ls[0] for ls in caico.values())
    nl = comentarios_pv.complementos("Nova Londrina", 2026, 11)
    assert any("inversor 3" in x for x in nl[dt.date(2026, 11, 7)]) and nl[dt.date(2026, 11, 7)][0].startswith("Baixa geração por clima")
    assert comentarios_pv.complementos("Santo Anastacio", 2026, 11) == {}                # Santo Anastácio fica no SUBSTITUI
    textos = [x for u in ("Altair", "Barretos", "Sarandi", "Pharma II") for ls in comentarios_pv.complementos(u, 2026, 11).values() for x in ls]
    assert textos and not any("Grid" in x or "Contestar" in x for x in textos)


def test_o_texto_que_substitui_fica_sozinho_no_dia_e_o_complemento_vem_depois(_card, monkeypatch):
    monkeypatch.setattr(comentarios_pv, "_SUBST_POR_USINA", {"usina a": {D15: ["Leitura da PV."]}})
    monkeypatch.setattr(comentarios_pv, "_COMPL_POR_USINA", {"usina a": {D15: ["Complemento."]}})
    r = operacao_mes.resposta(_card, "Usina A", 2026, 10, dt.date(2026, 11, 26))
    dia = {p["dia"]: p for p in r["por_dia"]}
    assert dia["15/10"]["os"] == ["Leitura da PV.", "Complemento."]          # a linha seca da OS sai; o complemento fica
    assert dia["14/10"]["os"] == ["Inversor 1.1 parado das 10:00 às 10:10."]


def test_linhares_16_11_resume_as_22_janelas_em_um_paragrafo_no_os_e_no_com_grid(_card, monkeypatch):
    sub = comentarios_pv.substituicoes("Linhares", 2026, 11)
    d16 = dt.date(2026, 11, 16)
    assert list(sub) == [d16]
    assert len(sub[d16]) == 1 and "OS 19542" in sub[d16][0] and "1.1" in sub[d16][0] and "1.4" in sub[d16][0]
    monkeypatch.setattr(operacao_mes, "disp_por_dia", lambda *a, **k: {d16: 56.5})
    monkeypatch.setattr(operacao_mes, "os_por_dia", lambda *a, **k: {})
    monkeypatch.setattr(operacao_mes, "cos_por_dia", lambda *a, **k: {d16: [f"Inversor {i}" for i in range(22)]})
    r = operacao_mes.resposta(_card, "Linhares", 2026, 11, dt.date(2026, 12, 3),
                              disp={d16: 56.5}, grid={d16: 56.5}, com_bd={d16: []})
    dia16 = next(p for p in r["por_dia"] if p["dia"] == "16/11")
    assert dia16["os"] == sub[d16]
    assert dia16["com_grid"] == sub[d16]

def test_vertentes_1_8_leva_o_motivo_e_a_os_original():
    # 04/12/2026 (a Ana): a causa que o relato do COS não escreve
    nov = comentarios_pv.trocas("Vertentes", 2026, 11)
    assert len(nov) == 30 and "isolação nas fases" in nov[dt.date(2026, 11, 15)][0][1]
    assert "OS original 7071" in comentarios_pv.trocas("Vertentes", 2026, 12)[dt.date(2026, 12, 1)][0][1]
