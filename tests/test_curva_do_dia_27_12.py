# -*- coding: utf-8 -*-
"""A curva de potência de HOJE, guardada das voltas que o servidor já faz (27/12/2026).

A ficha da usina na Sala de controle ganhou uma aba que abre no clique, com a curva da usina e uma faixa do dia por
inversor. A curva de um dia saía da fonte (`/api/relatorio/potencia-ativa`): medido em produção em 27/12/2026, a 1ª leitura
leva de 9,5 a 22,8 s na API PV e de 19 a 25 s na GreenYellow e na Apolo, e na Athon gasta a cota paga da SunOp. Levi, no
mesmo dia: "Poderia ter uma tabela que reiniciasse todo dia, já calculando [...], os dados que chegam".

A potência de cada inversor já passa pelo servidor a cada volta do tempo real e era jogada fora. O que este arquivo prova:
- a conta (`curva_dia.py`): o ponto é da hora da LEITURA, falta de leitura não é zero, o bloco preenchido não muda, o dia
  virado começa de novo e o arquivo só é regravado quando há ponto novo;
- um gancho por fonte: a volta com e sem ele dá a MESMA tabela, sem pedido a mais, e a falha dele não derruba a linha;
- a rota que a tela lê, que nunca vai à fonte e não abre nada fora da pasta.
"""
import copy
import json
import math
import os
import re
import tempfile
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest

import app
import curva_dia as C
import leitura_nexus as L
import pv_trecho as T
import scadagridco as sg

HOJE = "2026-12-27"
AGORA = datetime(2026, 12, 27, 10, 7, 30)


def _bloco(hora):
    return (int(hora[:2]) * 60 + int(hora[3:5]) - 300) // 5


@pytest.fixture
def pasta(tmp_path):
    return str(tmp_path / "curva")


def _soma(pasta, pontos, agora=AGORA, fonte="pv", pid=297410, **k):
    return C.soma(fonte, pid, pontos, agora, pasta=pasta, **k)


def _kw(pasta, inv, hora, fonte="pv", pid=297410, hoje=HOJE):
    return C.le(fonte, pid, hoje, pasta=pasta)["inv"][str(inv)]["kw"][_bloco(hora)]


def _pontos(d):
    """{(inversor, "HH:MM"): kW} do que está preenchido no arquivo."""
    return {(i, f"{(300 + 5 * b) // 60:02d}:{(300 + 5 * b) % 60:02d}"): v
            for i, e in d["inv"].items() for b, v in enumerate(e["kw"]) if v is not None}


# ── a conta, pura ───────────────────────────────────────────────────────────────────────────────────────────────────

def test_o_arquivo_da_usina_tem_o_formato_combinado(pasta):
    assert _soma(pasta, [(11, "Inversor 1.1", "2026-12-27 10:02:41", 118.24),
                         (12, "Inversor 1.2", "2026-12-27 10:03", 0)]) is True
    assert os.listdir(pasta) == ["pv_297410.json"]
    with open(os.path.join(pasta, "pv_297410.json"), encoding="utf-8") as f:
        d = json.load(f)
    assert {k: v for k, v in d.items() if k != "inv"} == {"dia": HOJE, "fonte": "pv", "pid": "297410", "ini": 300,
                                                          "passo": 5, "n": 168, "lido": "10:07"}
    assert list(d["inv"]) == ["11", "12"] and d["inv"]["11"]["nome"] == "Inversor 1.1"
    assert len(d["inv"]["11"]["kw"]) == len(d["inv"]["12"]["kw"]) == 168
    assert _pontos(d) == {("11", "10:00"): 118.2, ("12", "10:00"): 0}          # leitura de 0 kW é leitura


@pytest.mark.parametrize("quando, hora", [
    ("2026-12-27 09:41:10", "09:40"), ("2026-12-27T09:41:10", "09:40"), ("2026-12-27 09:44", "09:40"),
    (datetime(2026, 12, 27, 9, 45), "09:45"), ("2026-12-27 05:00:00", "05:00"), ("2026-12-27 18:59:59", "18:55")])
def test_o_ponto_cai_no_bloco_da_hora_da_leitura_e_nao_da_volta(pasta, quando, hora):
    assert _soma(pasta, [("INV_1", "Inversor 1", quando, 50.0)], agora=datetime(2026, 12, 27, 19, 10)) is True
    assert _pontos(C.le("pv", 297410, HOJE, pasta=pasta)) == {("INV_1", hora): 50.0}


@pytest.mark.parametrize("quando", ["2026-12-26 10:02:00", "2026-12-28 10:02:00", "2026-12-27 04:59:59",
                                    "2026-12-27 19:00:00", None, "", "10:02", "2026-12-27", "27/12/2026 10:02",
                                    "2026-12-27 1x:02:00", datetime(2026, 12, 26, 10, 2), 1766840520])
def test_de_outro_dia_fora_da_janela_ou_sem_hora_nao_entra_nem_cria_arquivo(pasta, quando):
    assert _soma(pasta, [(11, "Inversor 1.1", quando, 50.0)]) is False
    assert not os.path.exists(pasta) or os.listdir(pasta) == []


@pytest.mark.parametrize("kw", [None, "-", "118.2", True, float("nan"), float("inf"), float("-inf"), -2.1, -32768.0])
def test_o_que_nao_e_leitura_nao_vira_ponto(pasta, kw):
    """Falta de leitura é buraco, nunca 0; o negativo grande é registrador sem valor, não consumo da noite."""
    assert _soma(pasta, [(11, "Inversor 1.1", "2026-12-27 10:02:00", kw)]) is False
    assert C.le("pv", 297410, HOJE, pasta=pasta) is None


@pytest.mark.parametrize("kw, fica", [(0, 0.0), (-0.04, 0.0), (-0.4, 0.0), (-2.0, 0.0), (0.04, 0.0), (118.26, 118.3),
                                      (250, 250.0)])
def test_zero_e_leitura_e_o_consumo_da_noite_vira_zero(pasta, kw, fica):
    assert _soma(pasta, [(11, "Inversor 1.1", "2026-12-27 05:02:00", kw)]) is True
    v = _kw(pasta, 11, "05:00")
    assert v == fica and math.copysign(1, v) == 1                               # nunca -0.0: a tela escreveria "-0"


def test_bloco_preenchido_fica_com_o_primeiro_valor_e_nao_regrava(pasta):
    trocas = []

    def troca(origem, destino):
        trocas.append(os.path.basename(destino))
        os.replace(origem, destino)
    ponto = [(11, "Inversor 1.1", "2026-12-27 10:02:00", 100.0)]
    assert _soma(pasta, ponto, troca=troca) is True
    assert _soma(pasta, ponto, troca=troca) is False                            # a mesma leitura, na volta seguinte
    mais5 = AGORA + timedelta(minutes=5)
    assert _soma(pasta, [(11, "Inversor 1.1", "2026-12-27 10:04:00", 140.0)], agora=mais5, troca=troca) is False
    assert trocas == ["pv_297410.json"] and _kw(pasta, 11, "10:00") == 100.0
    assert C.le("pv", 297410, HOJE, pasta=pasta)["lido"] == "10:07"             # a hora da volta que pôs o último ponto
    assert _soma(pasta, [(11, "Inversor 1.1", "2026-12-27 10:06:00", 140.0)], agora=mais5, troca=troca) is True
    d = C.le("pv", 297410, HOJE, pasta=pasta)
    assert len(trocas) == 2 and d["lido"] == "10:12" and _pontos(d) == {("11", "10:00"): 100.0, ("11", "10:05"): 140.0}


def test_no_lote_vale_a_leitura_mais_antiga_do_bloco(pasta):
    """A API PV manda do registro mais novo para o mais antigo: o dia lido de uma vez tem de dar a curva das voltas."""
    _soma(pasta, [(11, "Inversor 1.1", f"2026-12-27 10:0{m}:30", 10.0 + m) for m in (4, 2, 0, 1, 3)])
    assert _kw(pasta, 11, "10:00") == 10.0


def test_a_leitura_seguinte_do_bloco_vale_quando_a_primeira_nao_tem_potencia(pasta):
    _soma(pasta, [(11, "Inversor 1.1", "2026-12-27 10:00:30", None), (11, "Inversor 1.1", "2026-12-27 10:01:30", 11.0)])
    assert _kw(pasta, 11, "10:00") == 11.0


def test_virou_o_dia_comeca_de_novo_e_nao_vira_historico(pasta):
    """Decisão de 08/09/2026: sem acumulador próprio de histórico. Isto é só o dia de hoje na tela."""
    _soma(pasta, [(11, "Inversor 1.1", "2026-12-27 10:02:00", 100.0)])
    amanha = AGORA + timedelta(days=1)
    assert C.le("pv", 297410, "2026-12-28", pasta=pasta) is None                # o de ontem não é o de hoje
    # a usina parada manda a última leitura, de ontem, na volta de hoje: nem apaga, nem começa o dia
    assert _soma(pasta, [(11, "Inversor 1.1", "2026-12-27 18:00:00", 3.0)], agora=amanha) is False
    assert _soma(pasta, [(12, "Inversor 1.2", "2026-12-28 10:02:00", 90.0)], agora=amanha) is True
    assert _pontos(C.le("pv", 297410, "2026-12-28", pasta=pasta)) == {("12", "10:00"): 90.0}
    assert os.listdir(pasta) == ["pv_297410.json"] and C.le("pv", 297410, HOJE, pasta=pasta) is None


@pytest.mark.parametrize("conteudo", [
    None, b"", b"{", b"[]", b"null", b'"x"', b'{"dia": "2026-12-27"}', b"\xff\xfe\x00",
    json.dumps({"dia": HOJE, "fonte": "pv", "pid": "1", "ini": 300, "passo": 5, "n": 168, "lido": "10:00", "inv": {}}).encode(),
    json.dumps({"dia": HOJE, "fonte": "pv", "pid": "297410", "ini": 0, "passo": 15, "n": 96, "lido": "10:00", "inv": {}}).encode(),
    json.dumps({"dia": HOJE, "fonte": "pv", "pid": "297410", "ini": 300, "passo": 5, "n": 168, "lido": "10:00",
                "inv": {"11": {"nome": "Inversor 1.1", "kw": [1.0]}}}).encode()])
def test_arquivo_ausente_corrompido_ou_de_outra_usina_e_none_e_a_soma_recomeca(pasta, conteudo):
    os.makedirs(pasta)
    if conteudo is not None:
        with open(os.path.join(pasta, "pv_297410.json"), "wb") as f:
            f.write(conteudo)
    assert C.le("pv", 297410, HOJE, pasta=pasta) is None
    assert _soma(pasta, [(11, "Inversor 1.1", "2026-12-27 10:02:00", 100.0)]) is True
    assert _pontos(C.le("pv", 297410, HOJE, pasta=pasta)) == {("11", "10:00"): 100.0}


@pytest.mark.parametrize("pid", ["../../app", "..\\..\\app", "C:/Windows/win.ini", "a/b", "TST 400", "São João", "x" * 300,
                                 "", ".", "a\x00b"])
def test_o_nome_do_arquivo_nao_sai_da_pasta(pasta, pid):
    _soma(pasta, [("INV_1", "Inversor 1", "2026-12-27 10:02:00", 7.0)], fonte="sunop", pid=pid)
    (nome,) = os.listdir(pasta)
    assert re.fullmatch(r"sunop_[A-Za-z0-9_-]+\.json", nome) and len(nome) < 100
    assert C.le("sunop", pid, HOJE, pasta=pasta)["pid"] == pid


def test_dois_ids_que_a_limpeza_iguala_nao_se_misturam(pasta):
    ids = {"a b": 1.0, "a_b": 2.0, "a/b": 3.0}
    for pid, kw in ids.items():
        _soma(pasta, [("INV_1", "Inversor 1", "2026-12-27 10:02:00", kw)], fonte="axis", pid=pid)
    assert {pid: _kw(pasta, "INV_1", "10:00", fonte="axis", pid=pid) for pid in ids} == ids


def test_troca_que_falha_sobe_o_erro_e_nao_perde_o_que_ja_estava(pasta):
    _soma(pasta, [(11, "Inversor 1.1", "2026-12-27 10:02:00", 100.0)])

    def falha(origem, destino):
        raise PermissionError("WinError 5")
    with pytest.raises(PermissionError):
        _soma(pasta, [(11, "Inversor 1.1", "2026-12-27 10:06:00", 120.0)], troca=falha)
    assert _pontos(C.le("pv", 297410, HOJE, pasta=pasta)) == {("11", "10:00"): 100.0}


def test_inversor_novo_entra_e_o_nome_novo_vale(pasta):
    _soma(pasta, [(11, "INV-11", "2026-12-27 10:02:00", 100.0)])
    _soma(pasta, [(11, "Inversor 1.1", "2026-12-27 10:06:00", 101.0), (12, "", "2026-12-27 10:06:00", 90.0)])
    inv = C.le("pv", 297410, HOJE, pasta=pasta)["inv"]
    assert (inv["11"]["nome"], inv["12"]["nome"]) == ("Inversor 1.1", "12")     # sem nome, o id: a linha nunca fica muda
    _soma(pasta, [(11, None, "2026-12-27 10:11:00", 102.0)])                    # a volta sem o nome não apaga o que há
    assert C.le("pv", 297410, HOJE, pasta=pasta)["inv"]["11"]["nome"] == "Inversor 1.1"


def test_duas_gravacoes_ao_mesmo_tempo_nao_se_apagam(pasta):
    """A volta da API PV lê 8 usinas ao mesmo tempo, e a nova tentativa pode alcançar a primeira."""
    def poe(i):
        _soma(pasta, [(i, f"Inversor 1.{i}", "2026-12-27 10:02:00", float(i))])
    ts = [threading.Thread(target=poe, args=(i,)) for i in range(1, 21)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert _pontos(C.le("pv", 297410, HOJE, pasta=pasta)) == {(str(i), "10:00"): float(i) for i in range(1, 21)}


def test_a_faxina_apaga_so_os_da_curva_parados_ha_mais_de_7_dias(pasta):
    os.makedirs(pasta)
    for nome, dias in (("pv_1.json", 8), ("pv_2.json", 6), ("sunop_TST100.json.tmp", 8), ("leia.txt", 30), ("pv.json.bak", 30)):
        arq = os.path.join(pasta, nome)
        open(arq, "w").close()
        os.utime(arq, (AGORA.timestamp() - dias * 86400,) * 2)
    assert C.faxina(AGORA, pasta=pasta) == 2
    assert sorted(os.listdir(pasta)) == ["leia.txt", "pv.json.bak", "pv_2.json"]
    assert C.faxina(AGORA, pasta=os.path.join(pasta, "nao_existe")) == 0


# ── a API PV: os pontos juntados enquanto a leitura passa ───────────────────────────────────────────────────────────

def _reg(inv, minuto, kw, texto=False, dia=datetime(2026, 12, 27)):
    ts = (dia + timedelta(minutes=minuto)).strftime("%Y-%m-%d %H:%M:%S")
    cj = {"Ipv1": 8.0, "Ipv2": 8.1, "Pac": kw, "Eday": 100.0, "Temp": 40.0}
    return {"idefinversor": inv, "tsleitura_new": ts, "conteudojson": json.dumps(cj) if texto else cj}


def _corpo(regs):
    """Como a API PV responde: do registro mais novo para o mais antigo."""
    return json.dumps(sorted(regs, key=lambda r: r["tsleitura_new"], reverse=True)).encode()


def _pedacos(dados, n=2000):
    return [dados[i:i + n] for i in range(0, len(dados), n)]


@pytest.mark.parametrize("texto, sabe", [(False, False), (True, False), (False, True), (True, True)])
def test_o_trecho_de_cada_volta_da_a_mesma_curva_que_o_dia_inteiro(pasta, texto, sabe):
    regs = [_reg(i, m, round(m / 7 + i, 1), texto) for m in range(290, 700) for i in (1, 2, 3) if not (i == 2 and 400 < m < 460)]
    antes, trechos = None, 0
    for minuto in range(306, 704, 5):
        agora = datetime(2026, 12, 27) + timedelta(minutes=minuto)
        col = C.Coletor(HOJE, C.le("pv", 297410, HOJE, pasta=pasta) if sabe else None)
        _recs, antes, conta = T.le(_pedacos(_corpo([r for r in regs if r["tsleitura_new"] <= f"{agora}"])),
                                   app._pv_reg_tem_corrente, antes, agora, ve=col.ve)
        trechos += not conta["inteira"]
        _soma(pasta, [(i, f"Inversor {i}", ts, kw) for i, ts, kw in col.pontos()], agora=agora)
    inteiro = C.Coletor(HOJE)
    T.le(_pedacos(_corpo(regs)), app._pv_reg_tem_corrente, None, AGORA, ve=inteiro.ve)
    _soma(pasta, [(i, f"Inversor {i}", ts, kw) for i, ts, kw in inteiro.pontos()], pid=1)
    por_volta, de_uma_vez = _pontos(C.le("pv", 297410, HOJE, pasta=pasta)), _pontos(C.le("pv", 1, HOJE, pasta=pasta))
    assert trechos > 60 and por_volta == de_uma_vez
    # 05:00 a 11:35 = 80 blocos dos inversores 1 e 3; o 2 ficou mudo das 06:41 às 07:39 e o buraco dele fica buraco
    assert sum(k[0] == "1" for k in de_uma_vez) == 80 and ("2", "07:00") not in de_uma_vez and ("2", "06:35") in de_uma_vez
    assert de_uma_vez[("1", "10:00")] == round(600 / 7 + 1, 1)                  # a leitura das 10:00, a 1ª do bloco


def test_o_leitor_do_trecho_devolve_o_mesmo_com_o_coletor():
    regs = [_reg(i, m, m / 7) for m in range(290, 600) for i in (1, 2, 3)]
    a = T.le(_pedacos(_corpo(regs)), app._pv_reg_tem_corrente, None, AGORA)
    b = T.le(_pedacos(_corpo(regs)), app._pv_reg_tem_corrente, None, AGORA, ve=C.Coletor(HOJE).ve)
    assert a[0] == b[0] and a[2] == b[2] and a[1].corte() == b[1].corte()


def test_o_registro_do_bloco_que_o_arquivo_ja_tem_nem_e_aberto(pasta):
    """A leitura do dia inteiro volta de hora em hora com 12 mil registros por usina, quase todos de blocos já guardados: só o
    que falta é aberto, inclusive o buraco que o registrador mandou atrasado."""
    class Conteudo(dict):
        abertos = 0

        def get(self, *a):
            Conteudo.abertos += 1
            return super().get(*a)
    _soma(pasta, [(1, "Inversor 1", f"{HOJE} {h}:01:00", 50.0) for h in ("09", "10")])
    regs = [_reg(i, m, float(m)) for m in (540, 545, 600, 604) for i in (1, 2)]
    for r in regs:
        r["conteudojson"] = Conteudo(r["conteudojson"])
    col = C.Coletor(HOJE, C.le("pv", 297410, HOJE, pasta=pasta))
    for r in reversed(regs):
        col.ve(r, r["tsleitura_new"])
    assert Conteudo.abertos == 1 + 4 and col.falhas == 0                          # do inversor 1, só o bloco das 09:05
    assert sorted(col.pontos()) == [(1, f"{HOJE} 09:05:00", 545.0), (2, f"{HOJE} 09:00:00", 540.0),
                                    (2, f"{HOJE} 09:05:00", 545.0), (2, f"{HOJE} 10:00:00", 600.0)]


def test_registro_estranho_e_pulado_e_contado_sem_derrubar_a_leitura():
    col = C.Coletor(HOJE)
    ts = f"{HOJE} 10:00:00"
    for rec, quando in (({}, ts), ({"idefinversor": 1}, ts), ({"idefinversor": 1, "conteudojson": "{"}, ts),
                        ({"idefinversor": 1, "conteudojson": {"Pac": "-"}}, ts), ({"idefinversor": 1, "conteudojson": [1]}, ts),
                        ({"idefinversor": [1], "conteudojson": {"Pac": 5.0}}, ts), ({"idefinversor": 1, "conteudojson": {"Pac": 5.0}}, None),
                        ({"idefinversor": 1, "conteudojson": {"Pac": 5.0}}, "2026-12-26 10:00:00"), (None, ts)):
        col.ve(rec, quando)
    assert col.pontos() == [] and col.falhas >= 1
    col.ve(_reg(1, 602, 5.0), f"{HOJE} 10:02:00")
    assert col.pontos() == [(1, f"{HOJE} 10:02:00", 5.0)]


@pytest.mark.parametrize("texto, kw", [('{"Pac": 118.2, "Ipv1": 8}', 118.2), ('{"Ipv1":8,"Pac":-0.3}', 0.0), ('{"Pac": 12}', 12.0),
                                       ('{"Pac": 1.2e2}', 120.0), ('{"Pac": null}', None), ('{"Pac": "-"}', None),
                                       ('{"Pac": "55.1"}', None), ('{"Ipv1": 8}', None), ('{"xPac": 9.0}', None), ("", None)])
def test_a_potencia_do_registro_que_vem_como_texto(texto, kw):
    col = C.Coletor(HOJE)
    col.ve({"idefinversor": 1, "conteudojson": texto}, f"{HOJE} 10:02:00")
    assert col.pontos() == ([] if kw is None else [(1, f"{HOJE} 10:02:00", kw)]) and col.falhas == 0


# ── os ganchos: a volta com e sem eles ──────────────────────────────────────────────────────────────────────────────

def _sem_e_com(monkeypatch, volta):
    """A mesma volta sem a curva e com ela: devolve os dois resultados em texto, para comparar valor a valor."""
    monkeypatch.setattr(app, "CURVA_DIA_LIGADA", False)
    sem = json.dumps(volta(), sort_keys=True, default=str)
    assert not os.path.exists(app.CURVA_DIA_DIR)                                 # desligada, nada vai ao disco
    monkeypatch.setattr(app, "CURVA_DIA_LIGADA", True)
    return sem, json.dumps(volta(), sort_keys=True, default=str)


def _curva(fonte, pid):
    d = C.le(fonte, pid, HOJE, pasta=app.CURVA_DIA_DIR)
    return _pontos(d) if d else None


PID, NOME = 987771, "Usina Teste Curva Do Dia"
DEVS = [{"device_id": i, "device_name": f"INVERSOR 0{i}", "device_type": "INVERTER"} for i in (1, 2, 3)]


class _Resp:
    """A resposta do day_inverter, inteira (`json`) ou aos pedaços (o trecho)."""
    status_code = 200

    def __init__(self, dados):
        self.content, self.headers = dados, {"Content-Length": str(len(dados))}

    def json(self):
        return json.loads(self.content)

    def iter_content(self, n):
        return iter(_pedacos(self.content))

    def close(self):
        pass


@pytest.fixture
def api_pv(monkeypatch, freeze_now):
    """Uma usina da API PV com 3 inversores, um registro por minuto desde as 05:00. O 3 não gera: 0 kW."""
    freeze_now(AGORA)
    est = {"regs": [_reg(i, m, 0 if i == 3 else float(m - 300)) for m in range(300, 608) for i in (1, 2, 3)],
           "pedidos": [], "corpo": None, "fora": set()}

    class _Http:
        def post(self, url, **k):
            est["pedidos"].append(url.rsplit("/", 1)[-1])
            if isinstance(est["corpo"], Exception):
                raise est["corpo"]
            return _Resp(est["corpo"] or _corpo(est["regs"]))

        def get(self, url, **k):
            raise AssertionError(f"a volta não pede {url}")
    monkeypatch.setattr(app, "_http", lambda: _Http())
    monkeypatch.setattr(app, "_pv_token_for", lambda pid: "")
    monkeypatch.setattr(app, "_pv_tok_da_conta", lambda pid, tok: tok)
    monkeypatch.setattr(app, "_pv_scada_dia", lambda pid: None)
    monkeypatch.setattr(app, "_dp_desc_ids", lambda pid: est["fora"])
    monkeypatch.setattr(app, "_os_atribuidas_map", lambda: {})
    monkeypatch.setattr(app, "_macro_eh_dia", lambda r: True)
    monkeypatch.setattr(app, "_pv_devs_cache", {p: {"ts": time.time(), "devs": copy.deepcopy(DEVS)} for p in (PID, PID + 1, 18771915)})
    monkeypatch.setattr(app, "_plants_cache", {"data": [{"id": p, "nome": NOME} for p in (PID, PID + 1, 18771915)], "ts": time.time()})
    monkeypatch.setattr(app, "_pv_det_cache", {"ts": 0.0, "payload": None})
    monkeypatch.setattr(app, "_persist_mark", lambda: None)
    monkeypatch.setattr(app, "PV_DET_CICLO", True)
    monkeypatch.setattr(app, "PV_TRECHO", True)
    monkeypatch.setattr(app, "_PV_TRECHO_GUARDADO", {})
    monkeypatch.setattr(app, "_pv_relogio", {})
    monkeypatch.setitem(app.EQUIP_NAMES, NOME, {f"INVERSOR 0{i}": f"Inversor 1.{i}" for i in (1, 2, 3)})
    monkeypatch.setitem(app.ESPERADO_INV, NOME, {f"INVERSOR 0{i}": 2 for i in (1, 2, 3)})
    monkeypatch.setitem(app._cache, "volta_ini", time.time())
    app._pv_det_nova_volta()
    return est


def _volta_pv(pid=PID, do_zero=True):
    if do_zero:
        app._PV_TRECHO_GUARDADO.clear()
    app._pv_det_nova_volta()
    linha = app.process_plant("t", {"id": pid, "nome": NOME})
    det = ((app._pv_det_cache["payload"] or {}).get("plantas") or {}).get(str(pid)) or {}
    return linha, det.get("inversores")


@pytest.fixture
def cli(monkeypatch):
    monkeypatch.setattr(app, "DASH_PASSWORD", "")
    app.app.config["TESTING"] = True
    with app.app.test_client() as c:
        yield c


def test_api_pv_a_tabela_e_a_mesma_e_a_curva_casa_com_o_drill(api_pv, cli, monkeypatch):
    sem, com = _sem_e_com(monkeypatch, _volta_pv)
    assert com == sem and api_pv["pedidos"] == ["day_inverter"] * 2              # um pedido por volta, com ou sem a curva
    # a 1ª leitura do processo é a do dia inteiro: a curva sai completa desde as 05:00
    c = _curva("pv", PID)
    assert len(c) == 3 * 62 and c[("1", "05:00")] == 0 and c[("2", "10:05")] == 305.0 and c[("3", "10:05")] == 0
    monkeypatch.setitem(app._cache, "payload", {"rows": [_volta_pv()[0]]})
    d = cli.get(f"/api/sala/curva-dia?fonte=pv&id={PID}").get_json()
    drill = cli.get(f"/api/plant/{PID}?tabela=1").get_json()
    assert drill["da_tabela"] is True
    assert [(i["id"], i["nome"]) for i in d["inv"]] == [(i["id"], i["nome"]) for i in drill["inversores"]] == [
        (1, "Inversor 1.1"), (2, "Inversor 1.2"), (3, "Inversor 1.3")]


def test_api_pv_a_volta_seguinte_le_so_o_trecho_e_poe_o_ponto_novo(api_pv, freeze_now):
    _volta_pv()
    api_pv["regs"] += [_reg(i, m, float(m - 300)) for m in range(608, 613) for i in (1, 2, 3)]
    freeze_now(AGORA + timedelta(minutes=5))
    antes = dict(app._pv_trecho_volta)
    _volta_pv(do_zero=False)
    assert app._pv_trecho_volta["trecho"] == antes["trecho"] + 1                 # não foi a leitura inteira
    assert _curva("pv", PID)[("1", "10:10")] == 310.0 and C.le("pv", PID, HOJE, pasta=app.CURVA_DIA_DIR)["lido"] == "10:12"


def test_api_pv_a_curva_nao_depende_do_detalhe_nem_gasta_do_orcamento_dele(api_pv, monkeypatch):
    """A usina adiada pelo orçamento de processador do detalhe segue com a curva, com o nome do resumo da linha."""
    monkeypatch.setattr(app, "_pv_det_nova_volta", lambda: {})
    monkeypatch.setitem(app._pv_det_volta, "gasto", app.PV_DET_ORCAMENTO_S)
    linha, det = _volta_pv()
    assert det is None and app._pv_det_volta["gasto"] == app.PV_DET_ORCAMENTO_S
    d = C.le("pv", PID, HOJE, pasta=app.CURVA_DIA_DIR)
    assert [e["nome"] for e in d["inv"].values()] == [i["nome"] for i in linha["inv_resumo"]] == [f"Inversor 1.{i}" for i in (1, 2, 3)]


def test_api_pv_o_inversor_desconsiderado_fica_fora(api_pv):
    api_pv["fora"] = {2}
    _volta_pv()
    assert {i for i, _h in _curva("pv", PID)} == {"1", "3"}


@pytest.mark.parametrize("corpo", [b'{"error": "Invalid id"}', b"[]", b"<html>502</html>", RuntimeError("Read timed out")])
def test_api_pv_sem_leitura_nao_ha_curva_e_a_linha_e_a_de_sempre(api_pv, monkeypatch, corpo):
    api_pv["corpo"] = corpo

    def volta():
        try:
            return app.process_plant("t", {"id": PID, "nome": NOME})
        except Exception as e:                                                  # o erro da API é um dict: o build_summary quebra, como antes
            return f"{type(e).__name__}: {e}"
    sem, com = _sem_e_com(monkeypatch, volta)
    assert com == sem and _curva("pv", PID) is None
    assert getattr(app._pv_rede_local, "curva", None) is None                    # nada fica preso na thread para a próxima usina


def test_api_pv_a_leitura_que_caiu_no_meio_nao_marca_a_usina_seguinte(api_pv):
    """As 8 threads da volta servem uma usina depois da outra: o que se juntou da que falhou não pode vazar."""
    api_pv["corpo"] = _corpo(api_pv["regs"])[:-200]
    assert app.process_plant("t", {"id": PID, "nome": NOME})["fonte_sem_resposta"] is True
    api_pv.update(corpo=None, regs=[_reg(2, 600, 77.0)])
    _volta_pv(PID + 1)
    assert _curva("pv", PID) is None and _curva("pv", PID + 1) == {("2", "10:00"): 77.0}


def test_api_pv_o_que_o_drill_nao_mostra_nao_entra_na_curva(api_pv):
    """A tela casa pelo id do drill, e ele só lista os dispositivos da usina: o id que só aparece nas leituras fica fora."""
    api_pv["regs"] += [_reg(9, m, 40.0) for m in range(300, 608)]
    _linha, det = _volta_pv()
    assert [i["id"] for i in det] == [1, 2, 3] and {i for i, _h in _curva("pv", PID)} == {"1", "2", "3"}


@pytest.mark.parametrize("fonte", ["semp", "alveslima", "2capi"])
def test_as_outras_contas_da_api_pv_vao_com_o_nome_da_fonte(api_pv, monkeypatch, fonte):
    monkeypatch.setitem(app.PV_FONTES, fonte, set(app.PV_FONTES[fonte]) | {PID})
    sem, com = _sem_e_com(monkeypatch, _volta_pv)
    assert com == sem and _curva("pv", PID) is None and len(_curva(fonte, PID)) == 3 * 62


def test_a_2c_pelo_scada_da_grid_traz_o_dia_inteiro(api_pv, monkeypatch):
    """A Ipixuna do Pará não passa pelo day_inverter: os registros do dia vêm do supervisório, com o conteúdo em texto."""
    regs = [_reg(i, m, float(m - 300), texto=True) for m in range(300, 608) for i in (1, 2, 3)]
    monkeypatch.setattr(app, "_pv_scada_dia", lambda pid: regs)
    sem, com = _sem_e_com(monkeypatch, lambda: _volta_pv(18771915))
    assert com == sem and api_pv["pedidos"] == []
    c = _curva("2capi", 18771915)
    assert len(c) == 3 * 62 and c[("1", "10:05")] == 305.0


def test_pv_trecho_desligado_a_curva_sai_da_leitura_inteira(api_pv, monkeypatch):
    monkeypatch.setattr(app, "PV_TRECHO", False)
    sem, com = _sem_e_com(monkeypatch, _volta_pv)
    assert com == sem and len(_curva("pv", PID)) == 3 * 62


def test_o_relogio_do_registrador_atrasado(api_pv, cli, monkeypatch):
    """Diamantino 1 e 2 (28/09/2026): o registrador está 1 h atrás de Brasília. A curva guarda a hora crua, e a resposta diz
    quantas horas somar para pôr ao lado da irradiância (a da estação já vem corrigida). O detalhe por inversor já sai na hora
    de Brasília: em 27/12/2026, com a hora crua, todos os inversores de Diamantino saíam "sem comunicação" gerando 60 a 70 kW."""
    monkeypatch.setattr(app, "_pv_relogio", {str(PID): {"h": 1, "cand": 1, "n": 2, "ts": None}})
    api_pv["regs"] = [_reg(i, m - 60, float(m)) for m in range(400, 608) for i in (1, 2, 3)]
    linha, det = _volta_pv()
    assert [(i["falha_comunicacao"], i["ultima_leitura"][:16]) for i in det] == [(False, f"{HOJE} 10:07")] * 3
    assert max(h for _i, h in _curva("pv", PID)) == "09:05"
    monkeypatch.setitem(app._cache, "payload", {"rows": [linha]})
    assert cli.get(f"/api/sala/curva-dia?fonte=pv&id={PID}").get_json()["relogio_h"] == 1


# ── Athon e Axis ────────────────────────────────────────────────────────────

def _meta(usina, n=3):
    return {"inv_strings": {f"INV_{i}": [f"{usina}.INV_{i}.MEDIDAS.STR.I_PV{s}" for s in (1, 2)] for i in range(1, n + 1)},
            "inv_other": {f"INV_{i}": {"P": f"{usina}.INV_{i}.MEDIDAS.P"} for i in range(1, n + 1)}, "plant_paths": {}}


@pytest.fixture
def sunop(monkeypatch, freeze_now):
    freeze_now(AGORA)
    est = {"pedidos": 0, "p": {"INV_1": (52.04, "2026-12-27T10:01:12"), "INV_2": (0.0, "2026-12-27T10:03:00"),
                               "INV_3": (48.0, "2026-12-26T17:40:00")}}         # o 3 devolve a última leitura, de ontem
    metas = {inst: _meta(u) for inst, u in (("gridco", "TST500"), ("axis", "TSTAXIS"))}

    class _R:
        status_code = 200

        def __init__(self, usina, meta):
            self.d = [{"pathname": p, "value": 8.0, "timestamp": est["p"][i][1]} for i, ps in meta["inv_strings"].items() for p in ps]
            self.d += [{"pathname": meta["inv_other"][i]["P"], "value": v, "timestamp": ts} for i, (v, ts) in est["p"].items()]

        def json(self):
            return self.d

    def _req(metodo, url, *a, **k):
        est["pedidos"] += 1
        inst = "axis" if "TSTAXIS" in json.dumps(k, default=str) else "gridco"
        return _R("", metas[inst])
    for inst, u in (("gridco", "TST500"), ("axis", "TSTAXIS")):
        monkeypatch.setitem(app._si(inst)["meta"], u, metas[inst])
        monkeypatch.setitem(app.ESPERADO_INV, u, {f"INV_{i}": 2 for i in (1, 2, 3)})
    monkeypatch.setitem(app.EQUIP_NAMES, "TST500", {f"INV_{i}": f"Inversor 1.{i}" for i in (1, 2, 3)})
    monkeypatch.setattr(app, "_sunop_req", _req)
    monkeypatch.setattr(app, "ensure_sunop_meta", lambda *a, **k: None)
    monkeypatch.setattr(app, "_macro_eh_dia", lambda r: True)
    return est


@pytest.mark.parametrize("inst, usina, fonte", [("gridco", "TST500", "sunop"), ("axis", "TSTAXIS", "axis")])
def test_athon_e_axis_guardam_a_potencia_que_a_volta_ja_traz(sunop, monkeypatch, inst, usina, fonte):
    sem, com = _sem_e_com(monkeypatch, lambda: app.process_plant_sunop(usina, inst))
    assert com == sem and sunop["pedidos"] == 2                                  # um por volta: nenhuma tag a mais
    assert _curva(fonte, usina) == {("INV_1", "10:00"): 52.0, ("INV_2", "10:00"): 0}
    nomes = {i: e["nome"] for i, e in C.le(fonte, usina, HOJE, pasta=app.CURVA_DIA_DIR)["inv"].items()}
    drill = {i["id"]: i["nome"] for i in app._sunop_plant_build(usina, inst)}
    assert nomes == {k: drill[k] for k in nomes}


def test_athon_a_medida_que_vem_sem_valor_e_buraco(sunop):
    sunop["p"]["INV_2"] = (None, "2026-12-27T10:03:00")
    app.process_plant_sunop("TST500", "gridco")
    assert _curva("sunop", "TST500") == {("INV_1", "10:00"): 52.0}


def test_athon_pelo_scada_da_grid_vai_na_chave_da_athon(sunop, monkeypatch):
    """O supervisório entra nos pathnames da SunOp (25/11/2026): o equipamento 1 é o Inversor 1.2 = INV_2."""
    cfg = {"id": "tst_500", "usina": "TST500", "inversores": {"1": "Inversor 1.2", "2": "Inversor 1.1", "3": "Inversor 1.3"}}
    ts = datetime(2026, 12, 27, 10, 6, tzinfo=sg.TZ).timestamp()
    monkeypatch.setitem(sg.FONTES["athonscada"], "usinas", list(sg.FONTES["athonscada"]["usinas"]) + [cfg])
    monkeypatch.setattr(sg, "configurado", lambda: True)
    monkeypatch.setattr(sg, "leituras", lambda fonte, pid: [
        {"equip": str(n), "ts": ts, "ok": True, "pot_kw": 10.0 * n, "eday": 1.0, "temp": 40.0, "serial": None,
         "strings": {1: 8.0, 2: 8.0}} for n in (1, 2, 3)])
    monkeypatch.setattr(app.time, "time", lambda real=time.time: ts + 60)
    monkeypatch.delenv("ATHON_SCADA", raising=False)
    monkeypatch.setattr(app, "_athon_sg_estado", {})
    assert app.process_plant_sunop("TST500", "gridco")["fonte_strings"] == "scadaGridco"
    assert sunop["pedidos"] == 0
    assert _curva("sunop", "TST500") == {("INV_1", "10:05"): 20.0, ("INV_2", "10:05"): 10.0, ("INV_3", "10:05"): 30.0}


def test_athon_com_lote_falho_nao_guarda_a_foto_incompleta(sunop, monkeypatch):
    r = app.process_plant_sunop("TST500", "gridco", _lv=([{"pathname": "TST500.INV_1.MEDIDAS.P", "value": 52.0,
                                                           "timestamp": "2026-12-27T10:01:12"}], 1))
    assert r["sem_dados"] is True and _curva("sunop", "TST500") is None


# ── RenoGrid (SolarEdge) ────────────────────────────────────────────────────

@pytest.fixture
def renogrid(monkeypatch, freeze_now):
    freeze_now("2026-12-27 10:20:00")
    nome, site_id = "UFV Teste SE Curva", 777031
    devs = [{"deviceType": "INVERTER", "deviceSerial": f"I{i}", "deviceName": f"Inverter {i}"} for i in (1, 2)]
    devs += [{"deviceType": "STRING", "deviceSerial": f"S{i}.{s}", "deviceName": f"String {i}.{s}", "partOfSerial": f"I{i}"}
             for i in (1, 2) for s in (1, 2, 3, 4)]
    est = {"serie": {f"S{i}.{s}": [("06:00", 0.0), ("09:45", 2400.0), ("10:00", 2500.0)] for i in (1, 2) for s in (1, 2, 3, 4)},
           "falhos": 0, "idas": 0}

    def _power(sid, uuids, tz):
        est["idas"] += 1
        app._se_serie_ultima[sid] = copy.deepcopy(est["serie"])
        return {u: (s[-1][1] if s else None) for u, s in est["serie"].items()}, "2026-12-27T13:00:00Z", est["falhos"]
    monkeypatch.setattr(app, "se_devices", lambda sid: devs)
    monkeypatch.setattr(app, "se_string_power", _power)
    monkeypatch.setattr(app, "_falhas_solaredge", lambda *a: None)
    monkeypatch.setitem(app.ESPERADO_INV, nome, {"Inverter 1": 4, "Inverter 2": 4})
    monkeypatch.setitem(app.EQUIP_NAMES, nome, {"Inverter 1": "Inversor 1", "Inverter 2": "Inversor 2"})
    monkeypatch.setattr(app, "_macro_eh_dia", lambda r: True)
    est["site"] = {"id": site_id, "nome": nome, "timezone": "America/Sao_Paulo", "inv": 2}
    return est


def test_renogrid_guarda_a_soma_das_strings_potencia_cc(renogrid, monkeypatch):
    sem, com = _sem_e_com(monkeypatch, lambda: app.process_site_solaredge(renogrid["site"]))
    assert com == sem and renogrid["idas"] == 2
    assert _curva("solaredge", 777031) == {(i, h): kw for i in ("I1", "I2") for h, kw in (("06:00", 0), ("09:45", 9.6), ("10:00", 10.0))}
    assert C.le("solaredge", 777031, HOJE, pasta=app.CURVA_DIA_DIR)["inv"]["I1"]["nome"] == "Inversor 1"


def test_renogrid_quarto_recem_fechado_pela_metade_espera_a_volta_seguinte(renogrid, freeze_now):
    """O bloco fica com o primeiro valor: a soma sem uma string que ainda não chegou ficaria errada o dia todo."""
    renogrid["serie"]["S1.4"] = [("06:00", 0.0), ("09:45", 2400.0)]
    app.process_site_solaredge(renogrid["site"])
    c = _curva("solaredge", 777031)
    assert ("I1", "10:00") not in c and c[("I2", "10:00")] == 10.0 and c[("I1", "09:45")] == 9.6
    freeze_now("2026-12-27 10:40:00")                                            # chegou
    renogrid["serie"]["S1.4"].append(("10:00", 2500.0))
    app.process_site_solaredge(renogrid["site"])
    assert _curva("solaredge", 777031)[("I1", "10:00")] == 10.0


def test_renogrid_a_volta_que_atravessa_a_meia_noite_nao_grava_ontem_como_hoje(renogrid, freeze_now):
    """A SolarEdge só diz "HH:MM". Pedida às 23:59:50 e respondida às 00:00:10, a curva inteira de ontem ficava gravada como a de
    hoje, e às 08:00 a ficha mostrava a usina até o fim da tarde. Hora que ainda não chegou não é de hoje."""
    freeze_now("2026-12-28 00:00:10")
    app.process_site_solaredge(renogrid["site"])
    assert not (C.le("solaredge", 777031, "2026-12-28", pasta=app.CURVA_DIA_DIR) or {}).get("inv")
    freeze_now("2026-12-28 09:50:00")                                            # de manhã, só até agora
    app.process_site_solaredge(renogrid["site"])
    assert {h for _i, h in _pontos(C.le("solaredge", 777031, "2026-12-28", pasta=app.CURVA_DIA_DIR))} == {"06:00", "09:45"}


def test_renogrid_string_que_parou_nao_apaga_o_inversor(renogrid, freeze_now):
    renogrid["serie"]["S1.4"] = [("06:00", 0.0), ("09:45", 2400.0)]
    freeze_now("2026-12-27 11:00:00")                                            # não chegou em 1 h: é a soma das que leram
    app.process_site_solaredge(renogrid["site"])
    assert _curva("solaredge", 777031)[("I1", "10:00")] == 7.5


def test_renogrid_duas_leituras_seguidas_pela_metade_esperam_as_duas(renogrid, freeze_now):
    """Com 4, 3 e 3 strings, o segundo quarto incompleto não pode valer por ter tantas quanto o que ainda espera."""
    for u in renogrid["serie"]:
        renogrid["serie"][u] = [("09:30", 2300.0), ("09:45", 2400.0), ("10:00", 2500.0)]
    renogrid["serie"]["S1.4"] = [("09:30", 2300.0)]
    app.process_site_solaredge(renogrid["site"])
    assert _curva("solaredge", 777031) == {("I1", "09:30"): 9.2, ("I2", "09:30"): 9.2, ("I2", "09:45"): 9.6, ("I2", "10:00"): 10.0}
    freeze_now("2026-12-27 10:35:00")                                            # a string parou: o quarto das 09:45 já esperou o
    app.process_site_solaredge(renogrid["site"])                                 # que podia, e o das 10:00 tem as mesmas 3
    c = _curva("solaredge", 777031)
    assert c[("I1", "09:45")] == 7.2 and c[("I1", "10:00")] == 7.5


def test_renogrid_o_quarto_que_ainda_sobe_fica_com_o_ultimo_valor(renogrid, freeze_now):
    """O quarto recém-fechado chega parcial e sobe na volta seguinte (Xavantina 2, 25/09/2026: 10,5 kW, e 13,3 vinte minutos
    depois). Com o primeiro valor no bloco, a curva ficava abaixo da Potência Ativa o dia todo."""
    for u in renogrid["serie"]:
        renogrid["serie"][u] = [("09:45", 2400.0), ("10:00", 1900.0)]
    app.process_site_solaredge(renogrid["site"])
    assert _curva("solaredge", 777031)[("I1", "10:00")] == 7.6
    freeze_now("2026-12-27 10:40:00")
    for u in renogrid["serie"]:
        renogrid["serie"][u] = [("09:45", 2400.0), ("10:00", 2500.0), ("10:15", 2600.0)]
    app.process_site_solaredge(renogrid["site"])
    assert _curva("solaredge", 777031) == {(i, h): v for i in ("I1", "I2") for h, v in (("09:45", 9.6), ("10:00", 10.0), ("10:15", 10.4))}


def test_renogrid_string_que_nem_voltou_na_resposta_espera_a_volta_seguinte(renogrid, freeze_now):
    """O limite de pedidos da SolarEdge responde 200 vazio a um lote de 50 strings, sem contar como falha: o inversor saía com a
    soma das que vieram, e na primeira leitura do dia a manhã inteira ficava menor."""
    falta = {u: renogrid["serie"].pop(u) for u in ("S1.2", "S1.3", "S1.4")}
    app.process_site_solaredge(renogrid["site"])
    c = _curva("solaredge", 777031)
    assert not any(i == "I1" for i, _h in c) and c[("I2", "09:45")] == 9.6
    renogrid["serie"].update(falta)
    freeze_now("2026-12-27 10:35:00")
    app.process_site_solaredge(renogrid["site"])
    assert _curva("solaredge", 777031)[("I1", "09:45")] == 9.6


def test_renogrid_em_outro_fuso_diz_quantas_horas_somar(renogrid, cli, monkeypatch, freeze_now):
    """A SolarEdge fala na hora da usina: a Colíder 1, a 2 e a Xavantina 2 (Mato Grosso) saíam 1 h atrás das ocorrências."""
    freeze_now("2026-12-27 11:20:00")                                            # 10:20 lá: a leitura das 10:00 já existe
    linha = app.process_site_solaredge(dict(renogrid["site"], timezone="America/Cuiaba"))
    monkeypatch.setitem(app._se_cache, "payload", {"rows": [linha]})
    d = cli.get("/api/sala/curva-dia?fonte=solaredge&id=777031").get_json()
    assert d["relogio_h"] == 1 and ("I1", "09:45") in _curva("solaredge", 777031)
    monkeypatch.setattr(app, "CURVA_DIA_DIR", app.CURVA_DIA_DIR + "_sp")
    linha = app.process_site_solaredge(renogrid["site"])
    monkeypatch.setitem(app._se_cache, "payload", {"rows": [linha]})
    assert "relogio_h" not in cli.get("/api/sala/curva-dia?fonte=solaredge&id=777031").get_json()


def test_renogrid_com_lote_falho_nao_guarda_a_soma_menor(renogrid):
    renogrid["falhos"] = 1
    assert app.process_site_solaredge(renogrid["site"])["sem_dados"] is True and _curva("solaredge", 777031) is None


# ── SCADA da Grid: GreenYellow, Apolo, Sal e a Axis que chega por ele ───────────────────────────────────────────────

@pytest.fixture
def scada(monkeypatch, freeze_now):
    freeze_now(AGORA)
    ts = datetime(2026, 12, 27, 10, 2, 40, tzinfo=sg.TZ).timestamp()              # noutro bloco que o da volta, das 10:07
    est = {"pedidos": [], "ts": ts, "pot": {1: 190.0, 2: 0.0, 3: 180.0}, "modbus_w": None}

    def _eq(n):
        m = {"active_power": est["pot"].get(n), "total_daily_energy": 1200.0, "temperature_current": 60.0}
        m.update({f"string_current_{i:02d}": 9.0 for i in range(1, 5)})
        ruim = n == 3                                                            # o 3 está sem comunicação com o gateway
        return {"equipamento": str(n), "indice": n, "tipo": "inverter", "communication_fault": 0 if ruim else 192,
                "falha_comunicacao": ruim, "stale": False, "ts": est["ts"], "measurements": m}

    def _get(rota, params=None, timeout=None):
        est["pedidos"].append(rota)
        if rota.startswith("/api/mqtt/"):
            return {"equipamentos": [_eq(n) for n in (1, 2, 3)]}
        return {"units": [{"slave_id": n, "read_error": None, "stale": False, "updated_at": est["ts"],
                           "measurements": {"string_current_01": 9.0, **({} if est["modbus_w"] is None else {"active_power_w": est["modbus_w"]})}}
                          for n in (1, 2)]}
    cfgs = {"greenyellow": "tst_gy", "apolo": "tst_apo", "axisscada": "tst_axs", "salenergia": "tst_sal"}
    for fonte, uid in cfgs.items():
        monkeypatch.setitem(sg.FONTES[fonte], "usinas", [{"id": uid, "usina": f"Usina {uid}"}])
        monkeypatch.setitem(app._SG_CACHE[fonte], "payload", None)
    monkeypatch.setattr(sg, "EXTRAS", {})
    monkeypatch.setattr(sg, "get", _get)
    monkeypatch.setattr(sg, "hoje", lambda: HOJE)
    monkeypatch.setattr(app, "_sg_descobre_se_preciso", lambda agora=None: None)
    monkeypatch.setattr(app, "ESPERADO_INV_DISP",
                        {app._nrm(f"Usina {u}"): {f"Inversor 1.{i}": 4 for i in (1, 2, 3)} for u in cfgs.values()}, raising=False)
    monkeypatch.setattr(app, "_macro_eh_dia", lambda r: True)
    return est


@pytest.mark.parametrize("fonte, uid, chave", [("greenyellow", "tst_gy", "greenyellow"), ("apolo", "tst_apo", "apolo"),
                                               ("axisscada", "tst_axs", "axis")])
def test_scada_da_grid_guarda_a_potencia_da_leitura_de_agora(scada, monkeypatch, fonte, uid, chave):
    sem, com = _sem_e_com(monkeypatch, lambda: app._sg_build(fonte))
    assert com == sem and len(scada["pedidos"]) == 2                             # um pedido por usina e volta, como antes
    # o 3 não falou com o gateway: buraco, e não 0. A Axis do supervisório vai na chave que a Sala usa ("axis")
    assert _curva(chave, uid) == {("1", "10:00"): 190.0, ("2", "10:00"): 0}
    nomes = {i: e["nome"] for i, e in C.le(chave, uid, HOJE, pasta=app.CURVA_DIA_DIR)["inv"].items()}
    assert nomes == {"1": "Inversor 1.1", "2": "Inversor 1.2"}


def test_sal_energia_sem_potencia_na_leitura_nao_tem_arquivo(scada, monkeypatch):
    via = sg.via
    monkeypatch.setattr(sg, "via", lambda fonte, pid: "modbus" if fonte == "salenergia" else via(fonte, pid))
    sem, com = _sem_e_com(monkeypatch, lambda: app._sg_build("salenergia"))
    assert com == sem and _curva("salenergia", "tst_sal") is None
    scada["modbus_w"] = 41250.0                                                  # se um dia vier (em W), entra
    app._sg_build("salenergia")
    assert _curva("salenergia", "tst_sal") == {("1", "10:00"): 41.2, ("2", "10:00"): 41.2}


# ── Banco da Thopen ─────────────────────────────────────────────────────────

@pytest.fixture
def banco(monkeypatch, freeze_now):
    freeze_now(AGORA)
    sup, pid = "Usina PG Curva Do Dia", 900031
    est = {"ana": {1: (52.0, "2026-12-27 10:05"), 2: (0.0, "2026-12-27 10:05"), 3: (31.0, "2026-12-26 17:50")}, "consultas": 0}

    class _Cur:
        def execute(self, sql):
            est["consultas"] += 1

        def fetchall(self):
            return [(pid, sup, d, f"INV {d}", s, 8.0, datetime(2026, 12, 27, 9, 58) if d != 3 else datetime(2026, 12, 26, 17, 50))
                    for d in (1, 2, 3) for s in (1, 2)]

    class _Conn:
        def cursor(self):
            return _Cur()

        def close(self):
            pass
    monkeypatch.setattr(app, "_pg_conn", lambda: _Conn())
    monkeypatch.setattr(app, "_pg_analogic_snapshot", lambda force=False: {
        pid: [{"device_id": d, "active_power": p, **({"ts": ts} if ts else {})} for d, (p, ts) in est["ana"].items()]})
    monkeypatch.setitem(app.ESPERADO_INV, sup, {f"INV {d}": 2 for d in (1, 2, 3)})
    monkeypatch.setitem(app.EQUIP_NAMES, sup, {f"INV {d}": f"Inversor 1.{d}" for d in (1, 2, 3)})
    monkeypatch.setattr(app, "_macro_eh_dia", lambda r: True)
    est["pid"] = pid
    return est


def test_banco_guarda_a_potencia_na_hora_dela(banco, monkeypatch):
    """A potência vem de outra consulta (o retrato analógico, 3 min na memória): a hora do ponto é a dela, 10:05, e não a
    das strings, 09:58. A leitura de ontem do inversor 3 não entra."""
    sem, com = _sem_e_com(monkeypatch, app._pg_build_snapshot)
    assert com == sem and banco["consultas"] == 2
    assert _curva("pg", banco["pid"]) == {("1", "10:05"): 52.0, ("2", "10:05"): 0}
    assert C.le("pg", banco["pid"], HOJE, pasta=app.CURVA_DIA_DIR)["inv"]["1"]["nome"] == "Inversor 1.1"


def test_banco_sem_a_hora_da_potencia_vale_a_da_leitura(banco):
    banco["ana"] = {1: (52.0, None)}
    app._pg_build_snapshot()
    assert _curva("pg", banco["pid"]) == {("1", "09:55"): 52.0}


# ── quem grava, a falha e a faxina ──────────────────────────────────────────

def _nao_abre(monkeypatch, vezes=99):
    """O antivírus ou o OneDrive segurando o arquivo por um instante, ou o processo sem descritor: abrir para LER falha."""
    est = {"n": 0}

    def _open(caminho, *a, **k):
        if not (a and "w" in a[0]) and est["n"] < vezes:
            est["n"] += 1
            raise PermissionError(13, "segurado", caminho)
        return open(caminho, *a, **k)
    monkeypatch.setattr(C, "open", _open, raising=False)
    return est


def test_o_arquivo_que_nao_abre_por_um_instante_nao_apaga_a_manha(scada, cli, monkeypatch, capsys, freeze_now):
    """Falhar ao abrir era lido como "não há arquivo": a volta recomeçava do zero e gravava por cima. A Athon, a Axis, o banco e
    o SCADA só trazem a leitura de agora: a manhã delas não voltava."""
    app._sg_build("apolo")
    scada["ts"] += 1200
    freeze_now(AGORA + timedelta(minutes=20))
    est = _nao_abre(monkeypatch)
    monkeypatch.setattr(app, "_curva_dia_avisou", {})
    app._sg_build("apolo")
    monkeypatch.setitem(app._SG_CACHE["apolo"], "payload", {"rows": [{"plant_id": "tst_apo", "ultima_leitura": f"{HOJE} 10:22"}]})
    r = cli.get("/api/sala/curva-dia?fonte=apolo&id=tst_apo")
    assert r.status_code == 200 and r.get_json()["vazia"] is True and "não abriu agora" in r.get_json()["motivo"]
    assert "[curva-dia] apolo, usina tst_apo: PermissionError" in capsys.readouterr().out
    monkeypatch.setattr(C, "open", open, raising=False)
    assert ("1", "10:00") in _curva("apolo", "tst_apo") and ("1", "10:20") not in _curva("apolo", "tst_apo")
    est = _nao_abre(monkeypatch, vezes=1)                                        # solto logo em seguida: insiste, e nada se perde
    app._sg_build("apolo")
    monkeypatch.setattr(C, "open", open, raising=False)
    assert est["n"] == 1 and {("1", "10:00"), ("1", "10:20")} <= set(_curva("apolo", "tst_apo"))


def test_o_inversor_desconsiderado_no_meio_do_dia_sai_da_curva(api_pv, cli, monkeypatch):
    linha, _det = _volta_pv()
    monkeypatch.setitem(app._cache, "payload", {"rows": [linha]})
    ids = lambda: [i["id"] for i in cli.get(f"/api/sala/curva-dia?fonte=pv&id={PID}").get_json()["inv"]]      # noqa: E731
    assert ids() == [1, 2, 3]
    api_pv["fora"] = {2}
    assert ids() == [1, 3]


def test_o_processo_web_nunca_grava(api_pv, sunop, renogrid, scada, monkeypatch):
    """O "Atualizar" da tela refaz a tabela no web, com a leitura dele: quem grava é só o worker (ou o processo único)."""
    monkeypatch.setattr(app, "_MODO_WEB", True)
    monkeypatch.setattr(C, "soma", lambda *a, **k: pytest.fail("o web gravou a curva"))
    monkeypatch.setattr(C, "le", lambda *a, **k: pytest.fail("a volta do web não precisa da curva"))
    assert app._curva_dia_coletor(PID) is None
    _volta_pv()
    app.process_plant_sunop("TST500", "gridco")
    app.process_site_solaredge(renogrid["site"])
    app._sg_build("greenyellow")
    assert not os.path.exists(app.CURVA_DIA_DIR)


def test_a_falha_da_curva_nao_derruba_a_linha_e_avisa_uma_vez_por_volta(api_pv, monkeypatch, capsys):
    monkeypatch.setattr(app, "_curva_dia_avisou", {})
    monkeypatch.setattr(app, "CURVA_DIA_LIGADA", False)
    boas = [json.dumps(_volta_pv(p), sort_keys=True, default=str) for p in (PID, PID + 1)]
    monkeypatch.setattr(app, "CURVA_DIA_LIGADA", True)

    def cheio(*a, **k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(C, "soma", cheio)
    capsys.readouterr()
    assert [json.dumps(_volta_pv(p), sort_keys=True, default=str) for p in (PID, PID + 1)] == boas
    avisos = [li for li in capsys.readouterr().out.splitlines() if li.startswith("[curva-dia]")]
    assert len(avisos) == 1 and "pv" in avisos[0] and str(PID) in avisos[0] and len(avisos[0]) < 220


def test_a_falha_ao_ler_a_curva_guardada_tambem_nao_derruba(api_pv, monkeypatch, capsys):
    monkeypatch.setattr(app, "_curva_dia_avisou", {})

    def quebra(*a, **k):
        raise MemoryError()
    sem = json.dumps(_volta_pv()[0], sort_keys=True, default=str)
    monkeypatch.setattr(C, "le", quebra)
    capsys.readouterr()
    assert json.dumps(_volta_pv()[0], sort_keys=True, default=str) == sem
    assert [li for li in capsys.readouterr().out.splitlines() if "[curva-dia]" in li] == [f"[curva-dia] pv, usina {PID}: MemoryError: "]


@pytest.mark.parametrize("quebra", ["_curva_dia_nomes_pv", "_pv_fonte_de", "_dp_desc_ids"])
def test_a_falha_ao_montar_os_pontos_tambem_nao_derruba(api_pv, monkeypatch, quebra):
    linha = _volta_pv()[0]
    records = [r for r in api_pv["regs"] if r["tsleitura_new"].endswith("10:07:00")]

    def explode(*a, **k):
        raise KeyError("x")
    monkeypatch.setattr(app, quebra, explode)
    col = C.Coletor(HOJE)
    assert app._curva_dia_api_pv(PID, col, records, linha) is False


def test_a_faxina_roda_na_primeira_volta_e_nao_em_toda_volta(monkeypatch):
    monkeypatch.setattr(app, "_curva_dia_faxina_ts", 0.0)
    os.makedirs(app.CURVA_DIA_DIR)
    velho = os.path.join(app.CURVA_DIA_DIR, "pv_1.json")

    def envelhece():
        open(velho, "w").close()
        os.utime(velho, (time.time() - 8 * 86400,) * 2)
    envelhece()
    agora = datetime.now().replace(hour=10, minute=2)
    ponto = [(1, "Inversor 1.1", agora, 5.0)]
    app._curva_dia_soma("pv", 2, list, ponto)
    assert sorted(os.listdir(app.CURVA_DIA_DIR)) == ["pv_2.json"]
    envelhece()
    app._curva_dia_soma("pv", 2, list, ponto)
    assert os.path.exists(velho)                                                 # a pasta não é varrida a cada usina


def test_ligada_por_padrao_e_o_ambiente_desliga():
    with open(app.__file__, encoding="utf-8") as f:
        assert 'CURVA_DIA_LIGADA = os.environ.get("CURVA_DIA", "1") == "1"' in f.read()


# ── a rota ──────────────────────────────────────────────────────────────────

def _linha(pid, **k):
    return {"plant_id": pid, "usina": f"Usina {pid}", "ultima_leitura": "2026-12-27 10:05:00", "sem_dados": False,
            "pot_med": 100.0, **k}


@pytest.fixture
def rota(cli, monkeypatch, freeze_now):
    """A rota com uma usina em cada fonte e toda saída para a rede quebrada: ela só lê o que está guardado."""
    freeze_now(AGORA)

    def foi(*a, **k):
        raise AssertionError("a rota da curva do dia foi à fonte")
    for nome in ("_http", "_sunop_req", "_pg_conn", "se_devices", "get_token"):
        monkeypatch.setattr(app, nome, foi)
    monkeypatch.setattr(sg, "get", foi)
    caches = {"pv": app._cache, "semp": app._semp_cache, "alveslima": app._alveslima_cache, "2capi": app._2capi_cache,
              "greenyellow": app._gy_cache, "salenergia": app._sal_cache, "apolo": app._apo_cache, "solaredge": app._se_cache,
              "sunop": app._sunop_cache}
    pids = {"pv": 297410, "semp": 18758732, "alveslima": 18766373, "2capi": 18771898, "greenyellow": "irece_2",
            "salenergia": "salvales", "apolo": "rio_do_peixe_1", "solaredge": 777031, "sunop": "CPP100"}
    for f, c in caches.items():
        monkeypatch.setitem(c, "payload", {"rows": [_linha(pids[f])]})
    monkeypatch.setitem(app._axis_cache, "payload", {"rows": [_linha("IRC100")]})
    monkeypatch.setitem(app._axs_cache, "payload", {"rows": [_linha("marialva")]})
    monkeypatch.setitem(app._pg_cache, "summary", [_linha(41)])

    def pede(fonte, pid):
        return cli.get("/api/sala/curva-dia", query_string={"fonte": fonte, "id": pid})
    pede.pids = {**pids, "axis": "IRC100", "pg": 41}
    return pede


def _guarda(fonte, pid, pontos, **k):
    assert C.soma(fonte, pid, pontos, AGORA, pasta=app.CURVA_DIA_DIR, **k)


def test_rota_devolve_a_curva_guardada_em_ordem_de_gente(rota):
    _guarda("pv", 297410, [(12, "Inversor 1.10", "2026-12-27 10:02:00", 90.0), (11, "Inversor 1.2", "2026-12-27 10:02:00", 118.2)])
    r = rota("pv", 297410)
    d = r.get_json()
    assert r.status_code == 200 and {k: v for k, v in d.items() if k != "inv"} == {
        "ok": True, "dia": HOJE, "ini": 300, "passo": 5, "n": 168, "lido": "10:07", "grandeza": "Potência ativa",
        "limite": None}
    assert [(i["id"], i["nome"]) for i in d["inv"]] == [(11, "Inversor 1.2"), (12, "Inversor 1.10")]     # o id do drill é número
    assert [len(i["kw"]) for i in d["inv"]] == [168, 168] and d["inv"][0]["kw"][_bloco("10:00")] == 118.2
    assert set(d["inv"][0]) == {"id", "nome", "kw"}


@pytest.mark.parametrize("fonte, inv, no_drill", [("pv", 11, 11), ("semp", 11, 11), ("alveslima", 11, 11), ("2capi", 11, 11), ("pg", 11, 11),
                                                  ("sunop", "INV_1", "INV_1"), ("axis", "SKID_1.INV_2", "SKID_1.INV_2"),
                                                  ("solaredge", "7E1A2B-C3", "7E1A2B-C3"), ("greenyellow", "4", "4"),
                                                  ("salenergia", "4", "4"), ("apolo", "4", "4")])
def test_rota_id_do_inversor_no_tipo_do_drill_e_a_grandeza_de_cada_fonte(rota, fonte, inv, no_drill):
    """A tela casa a faixa do inversor com a linha do drill pelo id: "11" não é 11 num `===`."""
    _guarda(fonte, rota.pids[fonte], [(inv, "Inversor 1.1", "2026-12-27 10:02:00", 5.0)])
    d = rota(fonte, rota.pids[fonte]).get_json()
    assert d["inv"][0]["id"] == no_drill and type(d["inv"][0]["id"]) is type(no_drill)
    assert d["grandeza"] == ("Potência CC" if fonte == "solaredge" else "Potência ativa")


def test_rota_a_2c_e_a_axis_pelos_nomes_que_a_sala_usa(rota):
    """A aba 2C da Sala chama "owen" e mostra as linhas da 2capi; a Axis é uma aba só, com as do supervisório juntas."""
    _guarda("2capi", 18771898, [(400771, "Inversor 1.1", "2026-12-27 10:02:00", 250.0)])
    _guarda("axis", "marialva", [("1", "Inversor 1.1", "2026-12-27 10:02:00", 120.0)])
    assert rota("owen", 18771898).get_json()["inv"][0]["kw"][_bloco("10:00")] == 250.0
    assert rota("axis", "marialva").get_json()["inv"][0]["kw"][_bloco("10:00")] == 120.0
    assert rota("axisscada", "marialva").get_json()["ok"] is True


def test_rota_a_ipixuna_do_para_e_a_curva_das_tres_plantas(rota, monkeypatch):
    """Uma linha na Sala, três plantas na API PV: a curva da usina era a de 8 dos 20 inversores."""
    monkeypatch.setitem(app._2capi_cache, "payload", {"rows": [{"plant_id": 18771915, "usina": "Ipixuna do Pará"}]})
    monkeypatch.setattr(app, "_dp_desc_ids", lambda pid: {400883} if str(pid) == "18771929" else set())        # o desconsiderado é por planta
    for pid, inv, nome, hora in ((18771915, 400840, "Inversor 1.1", "10:02"), (18771929, 400882, "Inversor 2.1", "10:01"), (18771929, 400883, "Inversor 2.2", "10:01")):
        _guarda("2capi", pid, [(inv, nome, f"2026-12-27 {hora}:00", 250.0)])
    d = rota("owen", 18771915).get_json()
    assert [(i["id"], i["nome"], i["kw"][_bloco("10:00")]) for i in d["inv"]] == [(400840, "Inversor 1.1", 250.0), (400882, "Inversor 2.1", 250.0)]
    assert d["dia"] == HOJE and d["lido"]
    monkeypatch.setitem(app._2capi_cache, "payload", {"rows": [{"plant_id": 18771930, "usina": "Santa Cecilia 3"}]})
    assert [i["nome"] for i in rota("owen", 18771930).get_json()["inv"]] == ["Inversor 1.1", "Inversor 2.1"]   # a planta sem leitura não esconde as irmãs


@pytest.mark.parametrize("fonte, pid", [("", "297410"), ("pv", ""), ("xpto", "297410"), ("athonscada", "cpp_100"), ("../pv", "297410"),
                                        ("pv", "../../tokens_runtime"), ("pv", "..\\..\\app"), ("pv", "297410/../x"), ("pv", "999999"),
                                        ("sunop", "C:/Windows/win"), ("pv", "a" * 500), ("pv", "297410\x00"), ("pg", "297410")])
def test_rota_recusa_o_que_nao_conhece_sem_ir_ao_disco(rota, monkeypatch, fonte, pid):
    monkeypatch.setattr(C, "le", lambda *a, **k: pytest.fail("foi ao disco com um id que a fonte não tem"))
    r = rota(fonte, pid)
    d = r.get_json()
    assert r.status_code == 400 and d["ok"] is False and d["motivo"] and "\x00" not in d["motivo"] and len(d["motivo"]) < 120


def test_rota_com_a_tabela_fria_aceita_pelo_formato(rota, monkeypatch):
    """Nos primeiros segundos do web não há linha em memória: o arquivo do dia já vale, e id torto segue recusado."""
    monkeypatch.setitem(app._cache, "payload", None)
    _guarda("pv", 297410, [(11, "Inversor 1.1", "2026-12-27 10:02:00", 5.0)])
    assert rota("pv", 297410).get_json()["inv"][0]["id"] == 11
    assert rota("pv", 5).get_json()["vazia"] is True and rota("pv", "../x").status_code == 400


NAO_COMECOU = "a leitura de hoje desta usina ainda não começou"
NAO_MANDA = "a fonte não manda a potência por inversor"


@pytest.mark.parametrize("fonte, muda, motivo", [
    ("pv", {"ultima_leitura": "2026-12-26 17:50:00"}, NAO_COMECOU), ("pv", {"ultima_leitura": None, "sem_dados": True}, NAO_COMECOU),
    ("pv", {"ultima_leitura": "2026-12-27 00:10:00"}, NAO_COMECOU),
    ("sunop", {"ultima_leitura": "2026-12-26 23:38:00"}, "SunOp pausada (domingo): a usina não foi lida hoje"),     # 27/12/2026 é domingo
    ("salenergia", {"pot_med": None}, NAO_MANDA), ("sunop", {"pot_med": 999.0, "pot_inv_med": None}, NAO_MANDA),
    ("pv", {}, "a curva de hoje desta usina entra na próxima leitura dela"),
    ("solaredge", {"pot_med": None, "ultima_leitura": "2026-12-27T13:00:00Z"}, "a curva de hoje desta usina entra na próxima leitura dela")])
def test_rota_sem_curva_diz_o_motivo_em_portugues(rota, monkeypatch, fonte, muda, motivo):
    pid = rota.pids[fonte]
    cache = {"pv": app._cache, "salenergia": app._sal_cache, "sunop": app._sunop_cache, "solaredge": app._se_cache}[fonte]
    monkeypatch.setitem(cache, "payload", {"rows": [_linha(pid, **muda)]})
    monkeypatch.setattr(app, "SUNOP_PAUSA_LIGADA", True)                     # o conftest a desliga para todos
    r = rota(fonte, pid)
    assert r.status_code == 200 and r.get_json() == {"ok": True, "vazia": True, "motivo": motivo}


def test_no_pc_a_curva_do_dia_fica_fora_do_onedrive():
    """No PC do Levi a pasta da plataforma está no OneDrive, e cada volta regrava um arquivo por usina: seriam mais de cem
    arquivos para a nuvem subir a cada poucos minutos. No Windows ela mora no TEMP; no servidor, na pasta de cache de sempre."""
    fonte = Path(app.__file__).read_text(encoding="utf-8-sig")
    assert re.search(r'^CURVA_DIA_DIR = _p_cache_do_dia\("cache_curva_dia"\)', fonte, re.M)
    assert app._p_cache_do_dia("x", windows=False, ambiente={}) == app._p_cache("x")
    assert app._p_cache_do_dia("x", windows=True, ambiente={"GRIDCO_CACHE_DIR": "D:/estado"}) == app._p_cache("x")
    pc = app._p_cache_do_dia("x", windows=True, ambiente={})
    assert Path(pc).is_relative_to(tempfile.gettempdir()) and "OneDrive" not in pc


def test_rota_a_curva_de_ontem_nao_e_a_de_hoje(rota):
    assert C.soma("pv", 297410, [(11, "Inversor 1.1", "2026-12-26 10:02:00", 5.0)], AGORA - timedelta(days=1), pasta=app.CURVA_DIA_DIR)
    assert rota("pv", 297410).get_json()["vazia"] is True


def test_rota_no_pc_em_modo_ronda_e_com_a_curva_desligada_diz_por_que(rota, monkeypatch):
    monkeypatch.setattr(app, "SUNOP_COLETA", "ronda")
    assert "servidor" in rota("sunop", "CPP100").get_json()["motivo"]
    monkeypatch.setattr(app, "CURVA_DIA_LIGADA", False)
    assert "desligada" in rota("pv", 297410).get_json()["motivo"]


def test_rota_segue_o_acesso_das_outras_da_sala(cli, monkeypatch):
    """Sem sessão, o mesmo portão; o gestor pelo Nexus lê (a rota não vai à fonte). A chave da ponte alcança a curva
    desde 29/12/2026, para a tela da usina do técnico no Nexus: só o GET do caminho exato; o resto da Sala segue fora."""
    monkeypatch.setattr(app, "DASH_PASSWORD", "senha-de-teste")
    with app.app.test_client() as sem_sessao:
        curva, idade = (sem_sessao.get(c) for c in ("/api/sala/curva-dia?fonte=pv&id=1", "/api/sala/idade"))
    assert curva.status_code == idade.status_code and curva.status_code in (302, 401)
    assert L.permitido_gestor("GET", "/api/sala/curva-dia") and not L.permitido_gestor("POST", "/api/sala/curva-dia")
    assert L.permitido("GET", "/api/sala/curva-dia") and not L.permitido("POST", "/api/sala/curva-dia")
    assert not L.permitido("GET", "/api/sala/idade")
