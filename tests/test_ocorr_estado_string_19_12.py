# -*- coding: utf-8 -*-
"""O ESTADO de cada queda de string sai do worker, uma vez (auditoria das Ocorrências, 19/12/2026).

Levi, 18/12/2026: "garantir que a gente tenha ocorrências confiáveis e que possam ser validadas". O que a auditoria achou
no pacote de 19/12 10:14 e estes testes prendem:
- 813 das 1.752 voltas de dezembro levavam o NASCER DO SOL como hora da volta, em negrito na Sala;
- 191 "voltaram de madrugada" no dia de HOJE, que ainda não tinha fechado (146 de 164 reabriram no dia seguinte);
- Caroá 1.2, 18/12: seis inversores inteiros faltavam no registro do dia e as 123 strings deles "voltaram"; em 19/12
  apareceram mortas das 06:00 às 18:00;
- 67 sem notícia (a usina deixou de ser lida) apareciam "em aberto" (47) ou "encerrada" (20).
"""
from datetime import datetime

import app
import falhas_job
import sol

PID = "18748739"          # Inhapi na API PV
INV, OUTRO = "Inversor 3.3", "Inversor 3.4"


def morta(st, saiu="07:00", voltou=None, inv=INV):
    return {"inversor": inv, "string": st, "saiu": saiu, "voltou": voltou, "min_morta": 600, "trechos": [[saiu, voltou]],
            "criterio": {"zerada": 600, "abaixo_das_vizinhas": 0}, "ini_producao": "07:00", "fim_producao": "17:00",
            # leu corrente em algum momento do dia: é string que morreu, não entrada vazia (que a régua tira antes)
            "sempre_zero": False}


def dia(d, mortas=(), vivas=(INV,), pid=PID, usina="Inhapi"):
    """O registro de um dia (falhas_strings.json): `vivas` = os inversores que a régua avaliou (geraram 2 h)."""
    return {f"2026-09-{d}": {"pv": {pid: {"usina": usina, "ts": 0, "mortas": list(mortas), "vivas": {i: 24 for i in vivas}}}}}


def monta(reg, fim, agora, regua=None):
    p = falhas_job.montar(app, sol, "2026-09-01", fim, geracao={}, str_store={}, trk_store={}, book={},
                          hist_2c=lambda d: {}, agora=agora, mortas_curva=reg, log=lambda m: None, regua_ocorr=regua)
    return [e for e in p["strings"]["episodios"] if e["string"] == "Ipv1"], p


def test_volta_sem_hora_leva_so_o_dia_nunca_o_nascer_do_sol():
    reg = {**dia("01", [morta("Ipv1")]), **dia("02")}
    (e,), p = monta(reg, "2026-09-03", datetime(2026, 9, 3, 12, 0))
    assert e["estado"] == "voltou" and e["voltou_tipo"] == "sem_hora"
    assert e["fim"] == "2026-09-02" and e["fim_motivo"] == "voltou de madrugada"
    assert p["regua_ocorr"] == falhas_job.REGUA_OCORR and p["strings"]["estados"] == {"voltou": 1}


def test_volta_lida_segue_com_a_hora_da_leitura():
    (e,), _ = monta(dia("01", [morta("Ipv1", voltou="11:00")]), "2026-09-03", datetime(2026, 9, 3, 12, 0))
    assert (e["estado"], e["voltou_tipo"], e["fim"]) == ("voltou", "leitura", "2026-09-01 11:00")


def test_volta_no_dia_de_hoje_fica_a_confirmar():
    # o inversor já foi avaliado hoje e a string não amanheceu morta, mas o dia não fechou: nem em aberto, nem voltou
    reg = {**dia("01", [morta("Ipv1")]), **dia("02")}
    (e,), _ = monta(reg, "2026-09-02", datetime(2026, 9, 2, 12, 0))
    assert e["estado"] == "a_confirmar" and e["fim"] is None and e["voltou_tipo"] is None
    assert any(f.startswith("volta a confirmar") for f in e["flags"])


def test_inversor_fora_do_registro_do_dia_seguinte_nao_fecha_a_string():
    # Caroá 1.2, 18/12/2026: a usina está no registro do dia 02, o inversor da string não
    reg = {**dia("01", [morta("Ipv1")]), **dia("02", vivas=(OUTRO,))}
    (e,), _ = monta(reg, "2026-09-03", datetime(2026, 9, 3, 12, 0))
    assert e["fim"] is None and e["estado"] == "sem_noticia" and e["sem_noticia_desde"] == "2026-09-01"
    # ...e quando ele reaparece com ela morta desde cedo é a MESMA queda, com o dia do meio dentro dela
    reg.update(dia("03", [morta("Ipv1")]))
    (e,), _ = monta(reg, "2026-09-03", datetime(2026, 9, 3, 12, 0))
    assert (e["d0"], e["d1"], e["dias"], e["estado"]) == ("2026-09-01", "2026-09-03", 3, "em_aberto")
    # a usina foi varrida no dia 02 e o inversor não: o dia entra no episódio sem perda estimada (ver o teste abaixo)
    assert "inversor fora do registro no dia: perda não estimada" in e["flags"] and e["dias_inferidos"] == 1


def test_inversor_que_reaparece_com_a_string_viva_voltou_entre_leituras():
    reg = {**dia("01", [morta("Ipv1")]), **dia("02", vivas=(OUTRO,)), **dia("03")}
    (e,), _ = monta(reg, "2026-09-04", datetime(2026, 9, 4, 12, 0))
    assert (e["estado"], e["voltou_tipo"], e["fim"]) == ("voltou", "entre_leituras", "2026-09-03")
    assert e["voltou_entre"] == ["2026-09-01", "2026-09-03"]


def test_sem_noticia_so_depois_da_hora_em_que_a_regua_ja_teria_lido_o_inversor():
    # 02/09 de manhã: outra usina já tem registro do dia e esta ainda não. Antes de o inversor ter 2 h de sol, a parada
    # de ontem é em aberto; passada a hora, sem registro, é sem notícia
    reg = {**dia("01", [morta("Ipv1")])}
    reg["2026-09-02"] = dia("02", pid="999", usina="Outra")["2026-09-02"]
    (cedo,), _ = monta(reg, "2026-09-02", datetime(2026, 9, 2, 7, 0))
    (tarde,), _ = monta(reg, "2026-09-02", datetime(2026, 9, 2, 10, 30))
    assert cedo["estado"] == "em_aberto" and tarde["estado"] == "sem_noticia"
    assert cedo["fim"] is None and tarde["fim"] is None and tarde["fim_motivo"] == "em aberto"


def test_regua_antiga_fica_a_mao_para_o_modo_sombra():
    reg = {**dia("01", [morta("Ipv1")]), **dia("02")}
    (e,), p = monta(reg, "2026-09-03", datetime(2026, 9, 3, 12, 0), regua=falhas_job.REGUA_OCORR_ANTIGA)
    assert len(e["fim"]) == 16 and e["fim"].startswith("2026-09-02 0") and p["regua_ocorr"] == "antiga"


def test_dia_do_meio_com_o_inversor_fora_do_registro_nao_estima_perda():
    """Novembro remontado (19/12/2026): a régua nova mantinha a queda enquanto o inversor ficava fora do registro e
    estimava a perda desses dias pelo rendimento da usina: 8.808 dias e 316 MWh a mais que a régua de antes
    (Guaratinguetá V, Inversor 1.4). Inversor sem leitura não prova string sem corrente."""
    # dia 02: a usina foi varrida (o outro inversor está lá) e o inversor da string não foi avaliado
    reg = {**dia("01", [morta("Ipv1")]), **dia("02", vivas=(OUTRO,)), **dia("03", [morta("Ipv1")])}
    (e,), _ = monta(reg, "2026-09-03", datetime(2026, 9, 4, 12, 0))
    assert (e["d0"], e["d1"], e["dias"], e["dias_inferidos"]) == ("2026-09-01", "2026-09-03", 3, 1)
    assert e["perda_inferida_kwh"] == 0 and "inversor fora do registro no dia: perda não estimada" in e["flags"]
    so_dois = monta({**dia("01", [morta("Ipv1")]), **dia("03", [morta("Ipv1")])}, "2026-09-03", datetime(2026, 9, 4, 12, 0))[0][0]
    # sem varredura nenhuma da usina no dia 02, a estimativa segue como era (e as horas do dia contam)
    assert so_dois["dias_inferidos"] == 1 and "dias sem varredura estimados" in so_dois["flags"]
    assert so_dois["h_sol"] > e["h_sol"] and so_dois["perda_kwh"] >= e["perda_kwh"]
