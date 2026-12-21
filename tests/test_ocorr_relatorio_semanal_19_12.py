# -*- coding: utf-8 -*-
"""O relatório semanal quebrava com linha real de tracker (auditoria das Ocorrências, 19/12/2026, achado A18): a linha
do pacote leva o dia a dia em `dias` (lista) desde 21/10/2026 e a conta da perda no período fazia `max(1, lista)`."""
from datetime import date

import relatorio_semanal as R

INI, FIM = date(2026, 12, 7), date(2026, 12, 13)


def trk(dias, **mais):
    return dict({"tracker": "TRK1", "inicio": dias[0][0] + " 08:00", "fim": None,
                 "perda_kwh": round(sum(d[4] for d in dias), 1), "dias": dias}, **mais)


def test_perda_do_tracker_no_periodo_e_a_soma_dos_dias_dele():
    dias = [[f"2026-12-{d:02d}", "06:00", "18:00", 10.0, 5.0, "sim"] for d in range(5, 16)]     # 05 a 15/12
    assert R._kwh_no_periodo(trk(dias), INI, FIM) == 35.0                # 7 dias da semana × 5,0 kWh
    assert R._kwh_no_periodo(trk(dias[:2]), INI, FIM) == 0.0            # 05 e 06/12: fora da semana


def test_ofensores_monta_com_linha_real_de_tracker_e_de_string():
    dias = [[f"2026-12-{d:02d}", "06:00", "18:00", 10.0, 5.0, "sim"] for d in range(7, 10)]
    strs = [{"inversor": "Inv 1", "string": "3", "d0": "2026-12-08", "d1": "2026-12-09", "dias": 2, "perda_kwh": 8.0}]
    out = R.ofensores({}, [trk(dias)], strs, {}, 0, INI, FIM)
    por = {o["tipo"]: o for o in out}
    assert por["tracker"]["kwh"] == 15.0 and por["tracker"]["texto"] == "Trackers parados (1)"
    assert por["string"]["kwh"] == 8.0
