# -*- coding: utf-8 -*-
"""O que é um problema só é uma ocorrência só (22/12/2026).

Levi: "como podemos melhorar a identificação de strings sem corrente e trackers parados sem gerar informações
precipitadas?"; "faz tudo". Na lista da Sala, as strings do mesmo inversor que caem no mesmo dia são uma linha (a frota e
os recorrentes já eram: 14 e 13/12/2026). No Mural, a frota parada é uma ocorrência por usina e dia, e o equipamento que
para em 5 ou mais dias do mês é uma recorrente. A soma em kWh não muda."""
import json

import mural_perdas as mp
from test_mural_perdas_22_12 import cos, os_cos, pacote, parada, rend, soma, string, tracker
from test_sala_frota_parada_14_12 import _node

EP = """
const ep = (inv, s, d, h, o) => Object.assign({s: String(s), ini: D2(d) + ' ' + h, fim: '', aberta: true, kwh: 5, ch: 'c' + inv + s + d + h}, o || {});
const eps = l => ({'Usina A|Inversor 1.1': l.filter(x => x[0] === 1).map(x => ep('1.1', ...x.slice(1))), 'Usina A|Inversor 1.2': l.filter(x => x[0] === 2).map(x => ep('1.2', ...x.slice(1)))});
const linhas = (l, trks) => ocorrenciasDe(UA, {eps: eps(l), trkRows: trks || []}).map(o => ({t: o.t, ult: o.ult, invs: o.invs, ss: o.ss.map(e => e.s), ts: o.ts.length, kwh: o.kwh, eq: ocEquip(o), oque: ocOque(o)}));
"""


def test_strings_do_mesmo_inversor_no_dia_sao_uma_linha_com_a_hora_da_ultima():
    r = _node(EP + "console.log(JSON.stringify(linhas([[1, 3, 22, '08:10'], [1, 4, 22, '09:40'], [1, 5, 22, '13:05']])));")
    (o,) = r
    assert (o["t"][-5:], o["ult"][-5:], o["ss"], o["kwh"]) == ("08:10", "13:05", ["3", "4", "5"], 15)
    assert o["oque"] == "3 strings sem corrente, a última às 13:05" and o["eq"] == "Inv. 1.1 (st. 3, 4, 5)"


def test_outro_inversor_e_outro_dia_seguem_em_linhas_proprias():
    r = _node(EP + "console.log(JSON.stringify(linhas([[1, 3, 21, '08:10'], [1, 3, 22, '08:10'], [2, 1, 22, '10:00']])));")
    assert [(o["t"][8:], o["invs"]) for o in r] == [("22 10:00", ["Inversor 1.2"]), ("22 08:10", ["Inversor 1.1"]), ("21 08:10", ["Inversor 1.1"])]
    assert all(o["ult"] == "" and "última" not in o["oque"] for o in r)


def test_a_string_que_cai_duas_vezes_no_dia_conta_uma():
    r = _node(EP + "console.log(JSON.stringify(linhas([[1, 3, 22, '08:10'], [1, 3, 22, '12:00']])));")
    assert len(r) == 1 and r[0]["oque"] == "1 string sem corrente, a última às 12:00" and r[0]["eq"] == "Inv. 1.1 (st. 3)"


def test_o_que_caiu_junto_continua_junto():
    r = _node(EP + "console.log(JSON.stringify(linhas([[1, 3, 22, '08:10'], [2, 1, 22, '08:15'], [2, 2, 22, '11:00']],"
              " [trk('T1', 22, '08:12')])));")
    (o,) = r
    assert o["invs"] == ["Inversor 1.1", "Inversor 1.2"] and o["ts"] == 1 and o["ult"][-5:] == "11:00"


def test_a_segunda_queda_junto_com_outro_inversor_fica_na_linha_dela():
    """08:00 o 1.1; 11:00 o 1.1 e o 1.2 juntos: o que caiu junto não se separa (a tolerância de 10 min, 16/11/2026)."""
    r = _node(EP + "console.log(JSON.stringify(linhas([[1, 3, 22, '08:00'], [1, 4, 22, '11:00'], [2, 1, 22, '11:05']])));")
    assert [(o["t"][-5:], o["invs"]) for o in r] == [("11:00", ["Inversor 1.1", "Inversor 1.2"]), ("08:00", ["Inversor 1.1"])]


# ── o Mural ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def _d(dia, a="08:00", b="12:00", kwh=10.0):
    return [f"2026-12-{dia:02d}", a, b, 4, kwh]


def _par(nome, dia, *dias, **k):
    return tracker(list(dias) or [_d(dia)], nome=nome, inicio=f"2026-12-{dia:02d} 08:00",
                   **{"fim": f"2026-12-{dia:02d} 12:00", "estado": "voltou", **k})


def _pac(linhas, frota=(), strings=(), episodios=()):
    p = pacote(linhas, strings)
    p["trackers"]["frota_parada"] = list(frota)
    p["strings"]["episodios"] = list(episodios)
    return p


FR = {"plant_id": "10", "dia": "2026-12-03", "parados": 40, "frota": 60}


def test_a_frota_parada_e_uma_ocorrencia_da_usina():
    L = [_par("TRK2", 3), _par("TRK10", 3, _d(3, "06:00", "18:00"), _d(4), fim="", estado="em_aberto"), _par("TRK1", 4)]
    m = mp.montar(_pac(L, [FR]), None, cos(), rend())
    fr, solto = sorted(m["occ"], key=lambda o: o[3])
    assert (fr[2], m["sub"][fr[11]], fr[7], fr[8]) == ("Frota da usina", [1, "Frota parada"], "40 de 60 trackers no dia", 2)
    assert fr[13] == {"trk": ["TRK2", "TRK10"]} and fr[5] == 1 and fr[4] == ""           # um segue parado: em aberto
    assert solto[2] == "TRK1" and solto[13] == 0
    assert [(f[1], f[2], f[3], f[4]) for f in m["f"] if m["occ"][f[0]] is fr] == [(2, 20.0, "06:00", "18:00"), (3, 10.0, "08:00", "12:00")]
    sem = mp.montar(_pac(L), None, cos(), rend())                                         # o pacote antigo, sem a lista
    assert len(sem["occ"]) == 3 and soma(sem) == soma(m) == 40.0


def test_o_tracker_que_para_em_cinco_dias_e_uma_recorrente_com_os_dias():
    L = [_par("TRK1", d) for d in (2, 4, 5, 7, 9)] + [_par("TRK2", d) for d in (2, 4, 5, 7)]
    m = mp.montar(_pac(L), None, cos(), rend())
    rec = [o for o in m["occ"] if o[2] == "TRK1"]
    assert len(rec) == 1 and rec[0][13] == {"rec": 5} and (rec[0][3], rec[0][4]) == ("2026-12-02 08:00", "2026-12-09 12:00")
    assert sorted(f[1] for f in m["f"] if m["occ"][f[0]] is rec[0]) == [1, 3, 4, 6, 8]
    assert len([o for o in m["occ"] if o[2] == "TRK2"]) == 4                              # quatro dias: segue uma por parada
    # o dia de frota parada é da frota: sobram quatro dias dele, e ele não é recorrente
    m = mp.montar(_pac(L, [{**FR, "dia": "2026-12-04"}]), None, cos(), rend())
    assert not [o for o in m["occ"] if o[13] and "rec" in o[13]] and soma(m) == 90.0


def test_o_inversor_cuja_string_vai_e_volta_e_um_caso_so():
    dias = (1, 3, 5, 7, 9)
    eps = [{"usina": "Alfa", "inversor": "inversor 4.2", "string": 1, "d0": f"2026-12-{d:02d}", "estado": "voltou"} for d in dias]
    L = [string(f"2026-12-{d:02d}") for d in dias]
    m = mp.montar(_pac([], strings=L, episodios=eps), None, cos(), rend())
    (o,) = m["occ"]
    assert o[13] == {"rec": 5} and len(m["f"]) == 5 and soma(m) == 50.0
    assert len(mp.montar(_pac([], strings=L, episodios=eps[:4]), None, cos(), rend())["occ"]) == 5
    # cinco strings diferentes, um dia cada: nenhuma vai e volta
    outras = [{**e, "string": i} for i, e in enumerate(eps)]
    assert len(mp.montar(_pac([], strings=L, episodios=outras), None, cos(), rend())["occ"]) == 5


def test_a_frota_com_a_usina_desligada_nao_conta_duas_vezes():
    c = cos({"Alfa": {"2026-12-03": {"h_eq": 12, "os": [parada()]}}}, [os_cos()])
    m = mp.montar(_pac([_par("TRK1", 3), _par("TRK2", 3)], [FR]), None, c, rend())
    assert soma(m, mp.TRACKER) == 0 and soma(m, mp.DESLIGAMENTO) == 5000.0


def test_a_tela_do_mural_le_o_campo_novo():
    from test_sala_frota_parada_14_12 import RAIZ
    t = (RAIZ / "plataforma" / "templates" / "_sala_mural.html").read_text(encoding="utf-8")
    assert "x[14] = x[13] || 0" in t and "osDosTrackers(u, trksDe(o)" in t and "vai e volta: " in t
    assert json.dumps({"rec": 5})                                                          # o campo sai em JSON simples
