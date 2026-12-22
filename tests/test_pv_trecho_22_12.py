"""A tabela da API PV lê só o trecho novo do dia (22/12/2026).

Às 22:49 de 21/12/2026 uma volta da tabela baixou 1.351 MB em 26 min: o day_inverter devolve o dia inteiro das 142 usinas, e
a tabela usa no máximo dois registros de cada inversor. A resposta vem do mais novo para o mais antigo: a leitura para onde a
anterior começou, com folga, e tem de dar o MESMO que o dia inteiro.
"""
import json
import random
from datetime import datetime, timedelta

import pytest

import app
import pv_trecho as T

DIA = datetime(2026, 12, 22)


def _reg(inv, minuto, corrente=5.0):
    ts = (DIA + timedelta(minutes=minuto)).strftime("%Y-%m-%d %H:%M:%S")
    cj = {"Pac": minuto / 10, "Eday": float(minuto)}
    if corrente is not None:
        cj["Ipv1"] = corrente
    return {"conteudojson": cj, "idefinversor": inv, "tsleitura_new": ts, "tsleitura": ts}


def _resposta(regs):
    return json.dumps(sorted(regs, key=lambda r: r["tsleitura_new"], reverse=True)).encode()


class _Corpo:
    """O corpo da resposta em pedaços, contando o que foi lido."""

    def __init__(self, dados, pedaco=2000):
        self.dados, self.pedaco, self.lido = dados, pedaco, 0

    def __iter__(self):
        for i in range(0, len(self.dados), self.pedaco):
            p = self.dados[i:i + self.pedaco]
            self.lido += len(p)
            yield p


def _le(regs, antes, minuto, **k):
    c = _Corpo(_resposta(regs) if isinstance(regs, list) else regs)
    recs, novo, conta = T.le(c, app._pv_reg_tem_corrente, antes, DIA + timedelta(minutes=minuto), **k)
    return recs, novo, conta, c


def _do_dia(regs):
    """O que a tabela e o drill tiram do dia inteiro: o último registro e o último com corrente, por inversor."""
    out = {}
    for inv in {r["idefinversor"] for r in regs}:
        meus = sorted((r for r in regs if r["idefinversor"] == inv), key=lambda r: r["tsleitura_new"], reverse=True)
        out[inv] = (meus[0], next((r for r in meus if app._pv_reg_tem_corrente(r)), None))
    return out


def test_le_so_o_comeco_e_da_o_mesmo_que_o_dia_inteiro():
    regs = [_reg(i, m) for m in range(0, 600) for i in range(1, 9)]
    _, g, conta, c = _le(regs, None, 600)
    assert conta["inteira"] and c.lido == len(c.dados)
    regs += [_reg(i, m) for m in range(600, 606) for i in range(1, 9)]
    recs, g, conta, c = _le(regs, g, 606)
    assert not conta["inteira"] and c.lido < 0.06 * len(c.dados)
    assert _do_dia(recs) == _do_dia(regs) and len(recs) == 8


def test_o_inversor_calado_de_manha_e_o_ping_sem_corrente_seguem():
    regs = [_reg(1, m) for m in range(0, 600)] + [_reg(2, m) for m in range(0, 420)]
    _, g, _, _ = _le(regs, None, 600)
    regs += [_reg(1, m, corrente=None) for m in range(600, 640)]            # só Eday: o último com corrente é o das 09:59
    recs, g, conta, _ = _le(regs, g, 640)
    assert not conta["inteira"] and _do_dia(recs) == _do_dia(regs)
    assert _do_dia(recs)[2][0]["tsleitura_new"].endswith("06:59:00")


def test_o_inversor_atrasado_recua_o_corte():
    """O inversor 2 chega 50 min atrás dos outros: o trecho volta até ele, senão a leitura nova dele nunca seria vista."""
    regs = [_reg(1, m) for m in range(0, 600)] + [_reg(2, m) for m in range(0, 550)]
    _, g, _, _ = _le(regs, None, 600)
    regs += [_reg(1, m) for m in range(600, 610)] + [_reg(2, m) for m in range(550, 560)]
    recs, _, conta, _ = _le(regs, g, 610)
    assert not conta["inteira"] and _do_dia(recs) == _do_dia(regs)


def test_resposta_fora_de_ordem_e_lida_inteira_e_segue_inteira():
    regs = [_reg(i, m) for m in range(0, 600) for i in (1, 2)]
    _, g, _, _ = _le(regs, None, 600)
    baguncada = json.dumps([_reg(1, 601), _reg(2, 590), _reg(2, 602)] + sorted(regs, key=lambda r: r["tsleitura_new"],
                                                                              reverse=True)).encode()
    recs, g, conta, c = _le(baguncada, g, 605)
    assert conta["inteira"] and c.lido == len(c.dados) and _do_dia(recs)[2][0] == _reg(2, 602)
    assert _le(baguncada, g, 610)[2]["inteira"]


def test_de_hora_em_hora_le_inteira_e_confere_o_trecho():
    regs = [_reg(i, m) for m in range(0, 600) for i in (1, 2)] + [_reg(3, m) for m in range(0, 480)]
    _, g, _, _ = _le([r for r in regs if r["idefinversor"] != 3 or r["tsleitura_new"] < "2026-12-22 05:00"], None, 600)
    regs += [_reg(i, m) for m in range(600, 661) for i in (1, 2)]
    # o inversor 3, calado desde as 05:00 quando foi lido, despejou depois as leituras de 05:00 a 07:59: abaixo do corte
    recs, g2, conta, _ = _le(regs, g, 655)
    assert not conta["inteira"] and _do_dia(recs)[3][0] == _reg(3, 299)       # o trecho não vê
    recs, g2, conta, _ = _le(regs, g2, 661)
    assert conta["inteira"] and conta["conferida"] and conta["diferentes"] == [3]
    assert _do_dia(recs) == _do_dia(regs)
    # divergiu: pelo resto do dia ela é lida inteira; no dia seguinte volta ao trecho
    for minuto in (662, 670, 800):
        recs, g2, conta, _ = _le(regs, g2, minuto)
        assert conta["inteira"] and not conta["conferida"] and _do_dia(recs) == _do_dia(regs)
    amanha = [_reg(i, m) for m in range(1440, 1600) for i in (1, 2, 3)]
    _, g2, conta, _ = _le(amanha, g2, 1600)
    assert conta["inteira"] and not _le(amanha, g2, 1601)[2]["inteira"]


@pytest.mark.parametrize("ontem_min,agora_min", [(-5, 5), (-5, 65), (20, 40)])
def test_a_virada_do_dia_le_inteira(ontem_min, agora_min):
    """Na 1ª hora a API PV ainda devolve o dia de ontem; depois que ela vira, o guardado de ontem não vale."""
    _, g, _, _ = _le([_reg(1, ontem_min - 1), _reg(2, ontem_min - 300)], None, ontem_min)
    recs, _, conta, _ = _le([_reg(1, agora_min)], g, agora_min)
    assert conta["inteira"] and [r["idefinversor"] for r in recs] == [1]


def test_dia_sorteado_com_atraso_buraco_e_ping_vazio():
    rnd = random.Random(2212)
    for _ in range(25):
        invs = range(1, rnd.randint(2, 7))
        atraso = {i: rnd.choice([0, 0, 0, 1, 7, 40, 100]) for i in invs}
        morre = {i: rnd.choice([9999, 9999, 9999, rnd.randint(60, 700)]) for i in invs}
        todos = [_reg(i, m, rnd.choice([5.0, 5.0, None])) for i in invs for m in range(0, 900, rnd.choice([1, 2, 5]))
                 if m < morre[i] and rnd.random() > 0.1]
        # começa depois de todos terem aparecido: o inversor que ESTREIA no dia já com mais atraso que a folga só entra na
        # leitura inteira (até 1 h), e aqui nenhuma vence
        g, agora = None, 170
        while agora < 900:
            vistos = [r for r in todos if (datetime.fromisoformat(r["tsleitura_new"]) - DIA).seconds // 60
                      <= agora - atraso[r["idefinversor"]]]
            recs, g, conta, _ = _le(vistos, g, agora, vale_s=10 ** 6)
            assert _do_dia(recs) == _do_dia(vistos), (agora, atraso, morre)
            assert conta["diferentes"] == []
            agora += rnd.randint(4, 12)


def test_erro_da_api_passa_como_veio_e_corpo_cortado_e_erro():
    with pytest.raises(T.NaoEhLista) as e:
        _le(b'{"error": "Invalid id, incident will be reported 2"}', None, 600)
    assert e.value.corpo == {"error": "Invalid id, incident will be reported 2"}
    assert _le(b"[]", None, 600)[0] == []
    for ruim in (_resposta([_reg(1, 5), _reg(1, 6)])[:-30], b"", b"<html>502</html>"):
        with pytest.raises(ValueError):
            _le(ruim, None, 600)


# ── ligado na tabela ────────────────────────────────────────────────────────

class _Resp:
    def __init__(self, dados):
        self.corpo, self.headers, self.fechada = _Corpo(dados), {"Content-Length": str(len(dados))}, False

    def iter_content(self, n):
        self.corpo.pedaco = n
        return iter(self.corpo)

    def close(self):
        self.fechada = True


@pytest.fixture()
def api(monkeypatch):
    est = {"regs": [], "dados": None, "resps": []}

    class S:
        def post(self, url, stream=False, **k):
            assert url.endswith("/day_inverter") and stream is True
            est["resps"].append(_Resp(est["dados"] if est["dados"] is not None else _resposta(est["regs"])))
            return est["resps"][-1]
    monkeypatch.setattr(app, "_http", lambda: S())
    monkeypatch.setattr(app, "_pv_scada_dia", lambda pid: None)
    monkeypatch.setattr(app, "_pv_tok_da_conta", lambda pid, tok: tok)
    monkeypatch.setattr(app, "_dp_desc_ids", lambda pid: set())
    monkeypatch.setattr(app, "_PV_TRECHO_GUARDADO", {})
    monkeypatch.setattr(app, "_pv_trecho_volta", {"trecho": 0, "inteiras": 0, "conferidas": 0, "diferentes": 0, "mb_do_dia": 0.0})
    monkeypatch.setattr(app, "PV_TRECHO", True)
    return est


@pytest.fixture()
def dez_horas(freeze_now):
    return freeze_now(DIA + timedelta(hours=10))


def test_a_tabela_fecha_a_conexao_e_conta_o_que_leu(api, dez_horas):
    api["regs"] = [_reg(i, m) for m in range(0, 598) for i in range(1, 21)]
    assert app._pv_ultimas_do_inversor(7, "t", 45)[1] == "API PV"
    app._pv_rede_local.s = app._pv_rede_local.corpo = app._pv_rede_local.mb = 0.0
    try:
        recs, via = app._pv_ultimas_do_inversor(7, "t", 45)
        lido = app._pv_rede_local.mb
    finally:
        app._pv_rede_local.s = None
    assert _do_dia(recs) == _do_dia(api["regs"]) and via == "API PV"
    assert all(r.fechada for r in api["resps"]) and api["resps"][1].corpo.lido < 0.2 * len(api["resps"][1].corpo.dados)
    assert lido == pytest.approx(api["resps"][1].corpo.lido / 1e6)
    v = app._pv_trecho_volta
    assert (v["trecho"], v["inteiras"], v["diferentes"]) == (1, 1, 0) and v["mb_do_dia"] > 5 * lido


def test_a_tabela_com_erro_da_api(api, dez_horas):
    api["dados"] = b'{"error": "x"}'
    assert app._pv_ultimas_do_inversor(7, "t", 45) == ({"error": "x"}, "API PV")
    api["dados"] = b"<html>502 Bad Gateway</html>"
    linha = app.process_plant("t", {"id": 7, "nome": "Usina X"})
    assert linha["sem_dados"] is True and linha["fonte_sem_resposta"] is True and api["resps"][-1].fechada
    assert app._PV_TRECHO_GUARDADO == {}


def test_o_desconsiderado_sai_e_o_desligar_volta_a_leitura_inteira(api, dez_horas, monkeypatch):
    api["regs"] = [_reg(i, 590) for i in (1, 2)]
    monkeypatch.setattr(app, "_dp_desc_ids", lambda pid: {2})
    assert [r["idefinversor"] for r in app._pv_ultimas_do_inversor(7, "t", 45)[0]] == [1]
    monkeypatch.setattr(app, "PV_TRECHO", False)
    monkeypatch.setattr(app, "_pv_dia_do_inversor", lambda pid, token, timeout: ("dia inteiro", "API PV"))
    assert app._pv_ultimas_do_inversor(7, "t", 45)[0] == "dia inteiro"


def test_as_usinas_nao_vencem_todas_na_mesma_volta():
    g = T.Guardado(T._Ultimas(app._pv_reg_tem_corrente), "2026-12-22", 0.0)
    g.lidas = 1
    v = [app._pv_trecho_vale_s(p, g) for p in range(22850, 22992)]
    assert min(v) >= 0.3 * T.INTEIRA_S and max(v) <= T.INTEIRA_S and len({int(x // 300) for x in v}) >= 7
    g.lidas = 2
    assert app._pv_trecho_vale_s(22850, g) == T.INTEIRA_S == app._pv_trecho_vale_s(22850, None)
