# -*- coding: utf-8 -*-
"""Combiner com a corrente CONGELADA e o canal que manda 32,77 A (Levi, 02/12/2026).

Santo Antônio da Platina 1, Inversor 1.18 (combiner CMBA2353014755), medido na API PV com 1 consulta do custom_query:
de 00:00 a 11:05 a combiner mandou o MESMO retrato de corrente em 430 leituras (Ipv1 6,14 A, Ipv2-4 e Ipv7-9 a zero,
Ipv5/6/11 a 32,77 A), com a tsleitura nova a cada 2 min e a tensão viva. A régua das falhas leu 6 strings "sem
corrente" das 07:40 às 10:56 (o "6" da coluna "+2 h hoje" da Sala) com o inversor gerando igual aos vizinhos; as mesmas
6 já tinham caído em 7 dias de novembro. 32,77 A é 32767 mA, o teto do campo: o canal não mede.
"""
import falhas
import app

DEVS = [{"device_id": 365567, "device_name": "INVERSOR18", "device_type": "INVERTER", "device_esn": "A2353014755"},
        {"device_id": 365566, "device_name": "INVERSOR17", "device_type": "INVERTER", "device_esn": "A2343000150"}]
CONG = [6.14, 0, 0, 0, 32.77, 32.77, 0, 0, 0, 0, 32.77]          # o retrato congelado do 1.18 (Ipv1..Ipv11)


def _linha(idc, sn, ts, ipvs):
    cj = {f"Ipv{i + 1}": v for i, v in enumerate(ipvs)}
    cj.update({"sn": sn, "tsleitura": ts, "Pac": 0})
    return {"idcombiner": idc, "conteudojson": cj, "tsleitura": ts}


def _ts(m):
    return f"2026-12-02 {m // 60:02d}:{m % 60:02d}:00"


def _real(m, base):
    """Corrente de verdade: muda de uma leitura para a outra (sol subindo + ruído de 0,01 A)."""
    sol = max(0.0, min(1.0, (m - 6 * 60) / 300))
    return [round(base * sol + (m % 7) * 0.01 + k * 0.003, 2) for k in range(9)]


def _dia(ate_congela=11 * 60 + 5, fim=12 * 60):
    """1.18 congelado de 00:00 até `ate_congela`, depois real (com o 32,77 nos canais 5, 6 e 11); 1.17 real o dia todo."""
    rows = []
    for m in range(0, fim + 1, 2):
        if m <= ate_congela:
            rows.append(_linha(795, "CMBA2353014755", _ts(m), CONG))
        else:
            r = _real(m, 5.0)
            rows.append(_linha(795, "CMBA2353014755", _ts(m), [r[0] * 1.6] + r[1:4] + [32.77, 32.77] + r[4:7] + [0, 32.77]))
        rows.append(_linha(790, "CMBA2343000150", _ts(m), _real(m, 5.0)))
    return rows


def test_acha_o_trecho_congelado_e_nao_a_corrente_de_verdade():
    rows = _dia()
    l18 = sorted((r["tsleitura"], r["conteudojson"]) for r in rows if r["idcombiner"] == 795)
    l17 = sorted((r["tsleitura"], r["conteudojson"]) for r in rows if r["idcombiner"] == 790)
    assert app._pv_comb_congeladas(l18) == [("2026-12-02 00:00:00", "2026-12-02 11:04:00")]
    assert app._pv_comb_congeladas(l17) == []


def test_noite_a_zero_nao_e_congelada():
    l = [(_ts(m), {"Ipv1": 0, "Ipv2": 0.05}) for m in range(0, 300, 2)]
    assert app._pv_comb_congeladas(l) == [], "zero e ruído de noite repetidos não são leitura congelada"


def test_menos_de_30_min_igual_nao_e_congelada():
    l = [(_ts(m), {"Ipv1": 5.0, "Ipv2": 5.1}) for m in range(600, 628, 2)]   # 26 min iguais
    assert app._pv_comb_congeladas(l) == []


def test_leitura_de_agora_congelada_vira_sem_visao_sem_a_reserva(monkeypatch):
    rows = _dia(ate_congela=12 * 60)                                     # ainda congelada na última leitura
    out = app._pv_comb_parse(rows, DEVS, agora="2026-12-02 12:01:00")
    assert out[365567]["congelada"] is True and out[365567]["strings"] == []
    assert out[365566]["strings"], "o vizinho segue normal"
    chamou = []
    monkeypatch.setattr(app, "_pv_combiner_usina", lambda pid, force=False: out)
    monkeypatch.setattr(app, "_plat_combiner_strings", lambda idinv: chamou.append(idinv) or {"strings": [("Ipv1", 0.0)]})
    assert app._combiner_strings(18749703, 365567) is None
    assert chamou == [], "a reserva (PV Plataforma) lê o mesmo aparelho: não pode trazer o retrato congelado de volta"
    monkeypatch.setitem(app._pv_comb_cache, 18749703, {"ts": 0, "por_inv": out})
    assert app._combiner_guardada(18749703, 365567) is None


def test_depois_que_destrava_a_leitura_de_agora_volta():
    out = app._pv_comb_parse(_dia(), DEVS, agora="2026-12-02 12:01:00")
    assert not out[365567].get("congelada")
    assert dict(out[365567]["strings"])["Ipv2"] > 4


def test_curva_da_regua_sem_o_congelado_e_sem_o_32_77():
    curv = app._pv_comb_curvas(_dia(), DEVS, "2026-12-02")[365567]
    assert "Ipv5" not in curv and "Ipv6" not in curv and "Ipv11" not in curv, "32,77 A não é corrente"
    assert min(h for h, _v in curv["Ipv2"]) == "11:06", "nada do trecho congelado entra na curva"


def test_a_regua_nao_acusa_as_6_strings_do_1_18():
    """O caso inteiro: com a curva crua (antes), a régua acusava Ipv2-4 e Ipv7-9; com a curva nova, nada."""
    rows = _dia()
    nova = app._pv_comb_curvas(rows, DEVS, "2026-12-02")
    regua = dict(zero=app.STRING_SEM_CORRENTE_A, piso_inv=app.STR_EV_INV_MIN_MED)
    crua = {}
    for r in rows:
        if r["idcombiner"] == 795:
            for k, v in r["conteudojson"].items():
                if k.startswith("Ipv") and k != "Ipv10":                  # Ipv10 trancada, como na usina
                    crua.setdefault(k, []).append((r["tsleitura"][11:16], float(v)))
    antes = {m["string"] for m in falhas.avaliar_dia({"Inversor 1.18": crua}, **regua)["mortas"]}
    assert antes == {"Ipv2", "Ipv3", "Ipv4", "Ipv7", "Ipv8", "Ipv9"}, "a prova reproduz o falso alarme de 02/12"
    curv = {k: v for k, v in nova[365567].items() if k != "Ipv10"}
    assert falhas.avaliar_dia({"Inversor 1.18": curv}, **regua)["mortas"] == []


def test_32_77_na_leitura_de_agora_e_sem_leitura_e_nao_mexe_na_conta():
    keys = [f"Ipv{i}" for i in range(1, 12)]
    corr = [8.03, 4.9, 4.97, 4.95, 32.77, 32.77, 5.05, 5.11, 5.14, 0.0, 32.77]
    app._trancadas.add(app._str_key(18749703, 365567, "Ipv10"))
    try:
        st = app._classifica_strings(18749703, 365567, keys, corr)
    finally:
        app._trancadas.discard(app._str_key(18749703, 365567, "Ipv10"))
    assert [st[i] for i in (4, 5, 10)] == ["sem_leitura"] * 3
    assert st[9] == "trancada" and st[1] == "ativa"
    assert app._str_ativas(st) == 10, "a sem leitura segue na conta como antes: não vira falta sem medida"


def test_32_77_sai_da_mediana_do_inversor():
    """Com 5 de 9 canais a 32,77 A, a mediana virava 32,77 e as 4 strings de verdade (5 A) saíam 'corrente baixa'."""
    st = app._classifica_strings(1, 2, [f"Ipv{i}" for i in range(1, 10)], [5.0, 5.1, 4.9, 5.0] + [32.77] * 5)
    assert st[:4] == ["ativa"] * 4
