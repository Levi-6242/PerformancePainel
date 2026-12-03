# -*- coding: utf-8 -*-
"""O worker mais enxuto sem perder função (auditoria do worker, 02/11/2026, achados 16, 19 e 20).

- 16: a ronda do WhatsApp, o vigia dele e o túnel só funcionam no PC Windows (PowerShell, C:\\GridcoWhats, cloudflared),
  mas subiam em qualquer máquina: no servidor, três threads à toa, e um `whats_ronda.json` ligado lá faria o vigia
  "reiniciar" o nada a cada 6 min.
- 19: o `_qualidade_loop` baixava de hora em hora, também de madrugada, o dia inteiro dos inversores das 7 usinas da 2C
  (fonte paga). Saiu de vez em 02/12/2026, com a ronda e o vigia do WhatsApp do item 16.
- 20: o mesmo minuto criado de novo em cada ponto: a combiner recortava o horário para cada string de cada leitura
  (~65 MB dos 199 MB do `_pv_comb_cache` em 01/11) e a 2C fazia um `strptime` por ponto (~860 mil por montagem).
"""
import pytest

import app


# ── 20 ────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_combiner_guarda_um_texto_por_minuto():
    devs = [{"device_type": "INVERTER", "device_esn": "ABC", "device_id": 7}]
    rows = [{"conteudojson": {"tsleitura": "2026-11-02 10:00:00", "sn": "CMBABC", "Ipv1": 1.0, "Ipv2": 2.0, "Ipv3": 3.0}}]
    curv = app._pv_comb_curvas(rows, devs, "2026-11-02")[7]
    horas = [curv[k][0][0] for k in ("Ipv1", "Ipv2", "Ipv3")]
    assert horas == ["10:00"] * 3
    assert horas[0] is horas[1] is horas[2], "um texto por string: o mesmo minuto repetido em cada ponto"


def test_a_2c_guarda_um_datetime_por_minuto(monkeypatch):
    x = "2026-11-02 10:00"
    monkeypatch.setattr(app, "_2C_TRK_FAIXAS", [("ARA", None, None, None, 999)])
    monkeypatch.setattr(app, "_cob_entra", lambda fonte, pid: True)
    monkeypatch.setattr(app, "_2c_trk_api_memo", {})
    monkeypatch.setattr(app, "_2c_trk_memo_poda", lambda *a, **k: None)
    monkeypatch.setattr(app, "_2c_trk_da_api", lambda pid, trk: ("ARA", int(trk[3:])))
    monkeypatch.setattr(app, "_pv_trk_dia", lambda pid, data, fetch=True, **_: {
        "curva": {"TRK1": [{"x": x, "y": 1.0}], "TRK2": [{"x": x, "y": 2.0}]}, "alvo": {}})
    out = app._2c_trk_build_api("2026-11-02")
    t1, t2 = out["ARA"][1]["atual"][0][0], out["ARA"][2]["atual"][0][0]
    assert t1 == t2 and t1.hour == 10
    assert t1 is t2, "um datetime por ponto: o mesmo minuto montado de novo em cada tracker"


# ── 16 ────────────────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("sistema, no_pc", [("nt", True), ("posix", False)])
def test_o_tunel_so_sobe_no_pc_e_os_lacos_mortos_nao_sobem(monkeypatch, sistema, no_pc):
    subiram = []

    class _Thread:
        def __init__(self, target=None, daemon=None, **k):
            self.target = target

        def start(self):
            subiram.append(self.target)

    monkeypatch.setattr(app.threading, "Thread", _Thread)
    monkeypatch.setattr(app.os, "name", sistema)
    app._iniciar_loops_de_fundo()
    so_no_pc = {app._tunnel_url_loop}
    # 02/12/2026: o WhatsApp morreu e as telas foram para a Sala e a Análise; os laços saíram com as funções
    for nome in ("_ronda_whats_loop", "_whats_watchdog_loop", "_trk_parada_loop", "_notif_strings_loop",
                 "_qualidade_loop"):
        assert not hasattr(app, nome), f"{nome} voltou"
    if no_pc:
        assert so_no_pc <= set(subiram)
    else:
        assert so_no_pc.isdisjoint(subiram), "laço que só funciona no Windows subiu no servidor"
    assert app._pv_trk_loop in subiram and app._janitor_loop in subiram          # o resto sobe nos dois
