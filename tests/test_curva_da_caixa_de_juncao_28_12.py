# -*- coding: utf-8 -*-
"""A curva por string da usina de String Box vem da caixa de junção (28/12/2026).

"Santo Antônio da Platina 2: como tem dados de tempo real e não tem curva?". O Inversor 2.2 aberto na Sala às 09:03, com
as 9 strings em número (5,69 A, 16,14 A, duas a zero) e, no lugar do gráfico, "A fonte não trouxe curva por string deste
inversor neste dia: COS: não há logger desta usina". O registro do inversor dessa usina não tem nenhuma `Ipv`: a corrente
por string dela vem da caixa de junção (o `combiner` da API PV), de onde saem os números da lista. A rota da curva lia só
o registro do inversor, jogava fora quem não tinha corrente sem dizer por quê, e o dia inteiro da caixa, que a mesma
consulta já traz, nunca era desenhado.
"""
import json
import os
import shutil
import subprocess
from datetime import datetime

import pytest

import app

NODE = shutil.which("node")
SALA = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plataforma", "templates",
                         "sala_controle.html"), encoding="utf-8").read()

PLATINA, NOME = 641, "Usina de String Box (teste)"
HOJE, ONTEM = "2026-12-28", "2026-12-27"
I21, I22, I23 = 365501, 365502, 365503
DEVS = [{"device_id": I21, "device_name": "INVERSOR 2.1", "device_type": "INVERTER", "device_esn": "A2350000021"},
        {"device_id": I22, "device_name": "INVERSOR 2.2", "device_type": "INVERTER", "device_esn": "A2350000022"},
        {"device_id": I23, "device_name": "INVERSOR 2.3", "device_type": "INVERTER", "device_esn": "A2350000023"}]
S21 = [15.0, 15.2, 15.1, 15.3]
S22 = [5.69, 16.14, 0.0, 15.56]                    # a 1ª fraca e a 3ª a zero, como na tela dele


class _Resp:
    def __init__(self, status, corpo=None, headers=None, text=""):
        self.status_code, self._c, self.headers, self.text = status, corpo, headers or {}, text

    def json(self):
        return self._c


class _Fonte:
    """A API PV de mentira: o dia do inversor (hoje e passado), o das caixas e a lista de dispositivos."""

    def __init__(self, inversor=(), caixas=(), devs=DEVS):
        self.inversor, self.caixas, self.devs, self.pedidos = list(inversor), caixas, devs, []
        self.inversor_fora = False                                  # a consulta de um inversor só, no dia passado

    def post(self, url, headers=None, json=None, timeout=None):
        tipo = "hoje" if url.endswith("/day_inverter") else json["data_type"]
        self.pedidos.append((tipo, json))
        if tipo == "combiner":
            if isinstance(self.caixas, Exception):
                raise self.caixas
            return self.caixas if isinstance(self.caixas, _Resp) else _Resp(200, list(self.caixas))
        if tipo == "inverter" and json.get("idinverter") is None:
            return _Resp(400, {}, text='{"error": "Resposta grande demais"}')      # a usina de 20 inversores
        if tipo == "inverter" and self.inversor_fora:
            return _Resp(503, {})
        if tipo == "inverter":
            return _Resp(200, [r for r in self.inversor if r["idefinversor"] == json["idinverter"]])
        return _Resp(200, self.inversor)

    def get(self, *a, **k):
        return _Resp(200, self.devs)

    def tipos(self):
        return [t for t, _j in self.pedidos]


def _sol(h):
    return max(0.0, 1 - abs(h - 12) / 6)


def _do_inversor(inv, dia=HOJE, ate=12, ipvs=None, passo=1):
    """O registro do inversor de String Box: potência e energia, e nenhuma `Ipv` (`ipvs` = a corrente de quem a manda).
    Da leitura mais nova para a mais velha, como a API manda."""
    out = []
    for h in range(6, ate + 1, passo):
        cj = {"Pac": round(120 * _sol(h), 1), "Eday": 20.0 * (h - 5), "Imppt1": 100.0}
        cj.update({f"Ipv{i + 1}": round(c * _sol(h), 2) for i, c in enumerate(ipvs or [])})
        out.append({"idefinversor": inv, "tsleitura_new": f"{dia} {h:02d}:00:00", "conteudojson": json.dumps(cj)})
    return out[::-1]


def _da_caixa(esn, correntes, dia=HOJE, ini=6, ate=12, idc=790):
    """As leituras da caixa de junção: de 30 em 30 min, com o `sn` = "CMB" + o número de série do inversor."""
    out = []
    for m in range(ini * 60, ate * 60 + 1, 30):
        ts, sol = f"{dia} {m // 60:02d}:{m % 60:02d}:05", _sol(m / 60)
        cj = {f"Ipv{i + 1}": round(c * sol, 2) for i, c in enumerate(correntes)}
        out.append({"idcombiner": idc, "tsleitura": ts, "conteudojson": dict(cj, sn="CMB" + esn, tsleitura=ts, Upv1=900)})
    return out[::-1]


CAIXAS = _da_caixa("A2350000021", S21, idc=790) + _da_caixa("A2350000022", S22, idc=791)
TODOS = _do_inversor(I21) + _do_inversor(I22) + _do_inversor(I23)


@pytest.fixture
def usina(monkeypatch):
    """A rota da curva com a API PV de mentira, às 12:01 de 28/12/2026. Devolve abre(fonte, dia) → a resposta."""
    class _Relogio(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 28, 12, 1, 0)
    monkeypatch.setattr(app, "datetime", _Relogio)
    for nome in ("_spv_cache", "_spv_feito", "_spv_hist_recs", "_spv_hist_uso", "_pv_comb_cache", "_pv_comb_falhou",
                 "_pv_devs_cache", "_spv_inv_hist_cache", "_pv_dev_names_cache"):
        monkeypatch.setattr(app, nome, {})
    monkeypatch.setattr(app, "_spv_caixa_hist", {}, raising=False)
    monkeypatch.setattr(app, "_pv_cota", {"dia": None, "hora": None, "ts": 0.0, "zerada_ate": 0.0})
    monkeypatch.setattr(app, "_trancadas", set())
    monkeypatch.setattr(app, "DASH_PASSWORD", "")
    monkeypatch.setattr(app, "_pv_token_for", lambda idusina: "tok")
    monkeypatch.setattr(app, "get_token", lambda: "tok")
    monkeypatch.setattr(app, "get_plants", lambda tok: [{"id": PLATINA, "nome": NOME}])
    monkeypatch.setattr(app, "STRING_BOX", {NOME})
    monkeypatch.setattr(app, "EQUIP_NAMES", {NOME: {d["device_name"]: d["device_name"].replace("INVERSOR", "Inversor")
                                                    for d in DEVS}})
    monkeypatch.setattr(app, "_spv_load_notas", lambda: {})
    monkeypatch.setattr(app, "_plat_token", lambda: "")                 # a reserva em potência sem token, como hoje

    def abre(fonte, dia=HOJE):
        monkeypatch.setattr(app, "_http", lambda: fonte)
        br = f"{dia[8:]}/{dia[5:7]}/{dia[:4]}"
        r = app.app.test_client().get(f"/api/spv/usina/{PLATINA}?full=1&data={br}")
        assert r.status_code == 200, r.get_data(as_text=True)
        return r.get_json()
    return abre


def _inv(d, nome):
    return next((i for i in d["inversores"] if i["nome"] == nome), None)


# ── hoje ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_hoje_a_curva_e_a_da_caixa_de_juncao_com_a_hora_e_a_corrente_dela(usina):
    d = usina(_Fonte(TODOS, CAIXAS))
    i = _inv(d, "Inversor 2.2")
    assert i, "o inversor com número na lista ficava sem curva: " + json.dumps(d)[:300]
    assert i["unidade"] == "corrente"
    assert i["curva"]["ST 01"]["x"][0] == "06:00" and i["curva"]["ST 01"]["x"][1] == "06:30", "a hora é a da caixa"
    assert i["curva"]["ST 02"]["y"][-1] == 16.14, "a corrente do meio-dia é a que a caixa leu"
    assert [s["nome"] for s in i["strings"]] == ["ST 01", "ST 02", "ST 03", "ST 04"]
    assert [s["ativa"] for s in i["strings"]] == [True, True, False, True], "a que está a zero aparece, como sem corrente"


def test_o_inversor_sem_caixa_diz_por_que_nao_tem_curva(usina):
    d = usina(_Fonte(TODOS, CAIXAS))
    assert _inv(d, "Inversor 2.3") is None
    assert d["faltando"] == [{"id": I23, "nome": "Inversor 2.3", "caixa": "sem_leitura"}]


def test_a_string_trancada_nao_entra_na_curva(usina):
    app._trancadas.add(app._str_key(PLATINA, I22, "Ipv3"))
    i = _inv(usina(_Fonte(TODOS, CAIXAS)), "Inversor 2.2")
    assert sorted(i["curva"]) == ["ST 01", "ST 02", "ST 04"]


def test_quem_manda_a_propria_corrente_fica_com_ela(usina):
    """Usina mista: o 2.1 tem as `Ipv` no registro dele. A caixa não troca a curva dele."""
    fonte = _Fonte(_do_inversor(I21, ipvs=[9.0, 9.1, 9.2]) + _do_inversor(I22), CAIXAS)
    d = usina(fonte)
    assert _inv(d, "Inversor 2.1")["curva"]["ST 01"]["y"][-1] == 9.0
    assert _inv(d, "Inversor 2.2")["curva"]["ST 02"]["y"][-1] == 16.14


def test_a_corrente_agregada_do_inversor_nao_passa_por_string(usina):
    """A Tanabi manda uma `Ipv1` só, a soma do inversor: com a caixa lendo, valem as strings dela."""
    d = usina(_Fonte(_do_inversor(I21, ipvs=[61.0]) + _do_inversor(I22), CAIXAS))
    assert sorted(_inv(d, "Inversor 2.1")["curva"]) == ["ST 01", "ST 02", "ST 03", "ST 04"]
    assert _inv(d, "Inversor 2.1")["curva"]["ST 01"]["y"][-1] == 15.0


def test_a_soma_do_dia_so_se_compara_com_quem_le_no_mesmo_passo(usina):
    """O inversor lê de hora em hora e a caixa de 30 em 30 min: a soma do dia da caixa dá o dobro. Comparadas juntas, as
    strings boas do inversor que manda a própria corrente sairiam em laranja, "corrente baixa"."""
    fonte = _Fonte(_do_inversor(I21, ipvs=[15.0, 15.1, 15.2, 15.0]) + _do_inversor(I22) + _do_inversor(I23),
                   _da_caixa("A2350000022", [15.0, 15.2, 15.1, 15.3], idc=791)
                   + _da_caixa("A2350000023", [15.0, 15.2, 15.1, 15.3], idc=792))
    d = usina(fonte)
    assert len(d["inversores"]) == 3
    assert [s["nome"] for i in d["inversores"] for s in i["strings"] if s["sub"]] == []
    assert not any(i["inv_sub"] for i in d["inversores"]) and d["total_abaixo"] == 0


def test_a_leitura_de_ontem_guardada_nao_vira_a_curva_de_hoje(usina):
    """A caixa só era lida de 12 em 12 h à noite: de manhã cedo a cópia guardada é a de ontem."""
    usina(_Fonte(_do_inversor(I21) + _do_inversor(I22), CAIXAS))
    ent = app._pv_comb_cache[PLATINA]
    ent.update(dia=ONTEM, ts=app.time.time())
    app._spv_cache.clear()
    fonte = _Fonte(TODOS, _Resp(503, {}))
    app._pv_comb_cache[PLATINA]["ts"] -= 3600                      # velha: pede de novo, e a fonte não responde
    d = usina(fonte)
    assert d["inversores"] == [], "a curva de ontem não é a de hoje"
    assert {x["caixa"] for x in d["faltando"]} == {"fora"}


def test_a_curva_aberta_na_tela_traz_o_dia_ate_agora(usina):
    """A lista relê a caixa de hora em hora; quem abre a curva quer o dia até agora, com no máximo 5 min."""
    usina(_Fonte(TODOS, _da_caixa("A2350000021", S21, ate=11)))
    app._pv_comb_cache[PLATINA]["ts"] -= 600
    app._spv_cache.clear()
    assert _inv(usina(_Fonte(TODOS, CAIXAS)), "Inversor 2.1")["curva"]["ST 01"]["x"][-1] == "12:00"


def test_a_caixa_que_nao_respondeu_nao_fica_guardada_e_volta_na_proxima(usina, monkeypatch):
    d = usina(_Fonte(TODOS, ConnectionError("sem resposta")))
    assert d["inversores"] == [] and {x["caixa"] for x in d["faltando"]} == {"fora"}
    assert not app._spv_cache, "guardada, o 'Tentar de novo' mostraria a mesma falha por 5 min"
    monkeypatch.setattr(app, "_pv_comb_falhou", {})                 # passou o minuto de espera da falha
    assert _inv(usina(_Fonte(TODOS, CAIXAS)), "Inversor 2.2")


@pytest.mark.parametrize("motivo, permite", [("fora", True), ("cota", False)])
def test_a_copia_da_manha_nao_responde_pela_leitura_que_falhou(usina, monkeypatch, motivo, permite):
    """A caixa lida às 05:40, sem corrente ainda, e a consulta do meio-dia que falha: a tela dizia "nenhuma string deste
    inversor passou de 1 A neste dia" ao lado das strings com 8 A, e a resposta ficava guardada."""
    usina(_Fonte(TODOS, _da_caixa("A2350000021", S21, ini=5, ate=6) + _da_caixa("A2350000022", S22, ini=5, ate=6, idc=791)))
    app._pv_comb_cache[PLATINA]["ts"] -= 3600
    app._spv_cache.clear()
    monkeypatch.setattr(app, "_pv_cota_permite", lambda: permite)
    d = usina(_Fonte(TODOS, _Resp(503, {})))
    assert d["inversores"] == [] and {x["caixa"] for x in d["faltando"]} == {motivo}
    assert not app._spv_cache, "guardada, o 'Tentar de novo' mostraria a mesma falha"


@pytest.mark.parametrize("motivo, permite", [("fora", True), ("cota", False)])
def test_a_curva_que_para_na_copia_da_manha_diz_que_parou_ali(usina, monkeypatch, motivo, permite):
    usina(_Fonte(TODOS, _da_caixa("A2350000021", S21, ate=9)))
    app._pv_comb_cache[PLATINA]["ts"] -= 3600
    app._spv_cache.clear()
    monkeypatch.setattr(app, "_pv_cota_permite", lambda: permite)
    i = _inv(usina(_Fonte(TODOS, _Resp(503, {}))), "Inversor 2.1")
    assert i["curva"]["ST 01"]["x"][-1] == "09:00" and i["caixa_velha"] == motivo and not app._spv_cache
    monkeypatch.setattr(app, "_pv_cota_permite", lambda: True)
    monkeypatch.setattr(app, "_pv_comb_falhou", {})
    i = _inv(usina(_Fonte(TODOS, CAIXAS)), "Inversor 2.1")
    assert i["curva"]["ST 01"]["x"][-1] == "12:00" and "caixa_velha" not in i and app._spv_cache


def test_com_a_cota_na_reserva_diz_a_cota_e_nao_pede(usina, monkeypatch):
    monkeypatch.setattr(app, "_pv_cota_permite", lambda: False)
    fonte = _Fonte(TODOS, CAIXAS)
    d = usina(fonte)
    assert {x["caixa"] for x in d["faltando"]} == {"cota"} and "combiner" not in fonte.tipos()


def test_a_caixa_congelada_diz_desde_quando(usina):
    """Platina 1, 1.18 (02/12/2026): o mesmo retrato de corrente com o relógio andando não é curva."""
    cong = _da_caixa("A2350000022", [6.14, 1.0, 2.0], idc=791)
    for r in cong:
        r["conteudojson"].update(Ipv1=6.14, Ipv2=1.0, Ipv3=2.0)
    d = usina(_Fonte(_do_inversor(I21) + _do_inversor(I22), _da_caixa("A2350000021", S21) + cong))
    assert _inv(d, "Inversor 2.1") and _inv(d, "Inversor 2.2") is None
    assert d["faltando"] == [{"id": I22, "nome": "Inversor 2.2", "caixa": "congelada", "caixa_desde": "06:00"}]


def test_a_caixa_que_travou_depois_da_meia_noite_diz_que_travou(usina):
    """A madrugada lida em zero ficava na curva, e a caixa travada às 05:30 saía como "nenhuma string passou de 1 A"."""
    cong = _da_caixa("A2350000022", [6.14, 1.0, 2.0], ini=0, idc=791)
    for r in cong:
        if r["tsleitura"][11:16] >= "05:30":
            r["conteudojson"].update(Ipv1=6.14, Ipv2=1.0, Ipv3=2.0)
    d = usina(_Fonte(_do_inversor(I21) + _do_inversor(I22), _da_caixa("A2350000021", S21, ini=0) + cong))
    assert d["faltando"] == [{"id": I22, "nome": "Inversor 2.2", "caixa": "congelada", "caixa_desde": "05:30"}]


def _sem(leituras, ini, fim):
    """As leituras da caixa sem o trecho de `ini` a `fim`: o que ela travou ou calou não entra na curva."""
    return [r for r in leituras if not ini <= r["tsleitura"][11:16] <= fim]


@pytest.mark.parametrize("calou", [("00:00", "11:05"), ("10:00", "12:00")], ids=["a_manha", "duas_horas_do_meio_dia"])
def test_a_caixa_que_perdeu_parte_do_sol_nao_deixa_laranja_as_strings_boas(usina, calou):
    """Platina 1, 1.18 (02/12/2026): a caixa parada de 00:00 a 11:05. A soma do dia dela é menor porque ela leu menos, e as
    strings, iguais às vizinhas, saíam em laranja. Contar leitura não serve: a caixa lê 24 h, e duas horas do meio do dia são 8%
    das leituras e um terço da soma. A que é fraca de verdade segue marcada."""
    dia = dict(dia=ONTEM, ini=0, ate=23)
    caixas = (_da_caixa("A2350000021", [15.0] * 4, **dia) + _sem(_da_caixa("A2350000022", [15.0] * 4, idc=791, **dia), *calou)
              + _da_caixa("A2350000023", [15.0, 15.0, 15.0, 12.0], idc=792, **dia))
    d = usina(_Fonte([], caixas), ONTEM)
    assert {i["nome"]: [s["nome"] for s in i["strings"] if s["sub"]] for i in d["inversores"]} == {
        "Inversor 2.1": [], "Inversor 2.2": [], "Inversor 2.3": ["ST 04"]}
    assert not any(i.get("inv_sub") for i in d["inversores"]) and d["total_abaixo"] == 1


def test_a_caixa_que_perdeu_pouco_sol_se_compara_no_mesmo_trecho(usina):
    """Meia hora perto do meio-dia são 8% da soma: a string a 97% das vizinhas cairia abaixo dos 90%, e a fraca segue fraca."""
    dia = dict(dia=ONTEM, ini=0, ate=23)
    caixas = (_da_caixa("A2350000021", [15.0] * 4, **dia) + _da_caixa("A2350000023", [15.0] * 4, idc=792, **dia)
              + _sem(_da_caixa("A2350000022", [14.55, 14.55, 14.55, 12.9], idc=791, **dia), "11:30", "11:35"))
    i = _inv(usina(_Fonte([], caixas), ONTEM), "Inversor 2.2")
    assert [(s["nome"], s["pct"], s["sub"]) for s in i["strings"]] == [
        ("ST 01", 97, False), ("ST 02", 97, False), ("ST 03", 97, False), ("ST 04", 86, True)]


def test_a_caixa_que_so_leu_zero_nao_e_falta_de_leitura(usina):
    d = usina(_Fonte(_do_inversor(I21) + _do_inversor(I22), _da_caixa("A2350000021", S21) + _da_caixa("A2350000022", [0, 0, 0], idc=791)))
    assert d["faltando"] == [{"id": I22, "nome": "Inversor 2.2", "caixa": "sem_corrente"}]


def test_usina_com_corrente_no_inversor_nao_gasta_consulta_com_caixa(usina, monkeypatch):
    monkeypatch.setattr(app, "STRING_BOX", set())
    fonte = _Fonte(_do_inversor(I21, ipvs=S21) + _do_inversor(I22, ipvs=S22), CAIXAS)
    d = usina(fonte)
    assert len(d["inversores"]) == 2 and fonte.tipos() == ["hoje"] and "faltando" not in d


def test_a_usina_que_o_cadastro_nao_marca_tambem_acha_a_caixa(usina, monkeypatch):
    """Sarandi (05/08/2026): sem a marca de String Box no cadastro, o inversor gerando sem corrente por string é a pista."""
    monkeypatch.setattr(app, "STRING_BOX", set())
    d = usina(_Fonte(TODOS, CAIXAS))
    assert _inv(d, "Inversor 2.2") and d["faltando"][0]["caixa"] == "sem_leitura"


# ── o dia que passou ────────────────────────────────────────────────────────────────────────────────────────────────
def test_dia_passado_uma_consulta_traz_a_usina_inteira(usina):
    """A usina de 20 inversores custava 21 consultas do histórico (a API recusa a usina inteira) para não achar nada."""
    caixas = _da_caixa("A2350000021", S21, dia=ONTEM, ate=18) + _da_caixa("A2350000022", S22, dia=ONTEM, ate=18, idc=791)
    caixas += _da_caixa("A2350000023", S21, dia=ONTEM, ate=18, idc=792)
    fonte = _Fonte([], caixas)
    d = usina(fonte, ONTEM)
    assert [i["nome"] for i in d["inversores"]] == ["Inversor 2.1", "Inversor 2.2", "Inversor 2.3"]
    assert d["historico"] == "api_pv" and d["unidade"] == "corrente" and not d.get("faltando")
    assert fonte.tipos() == ["combiner"]
    assert fonte.pedidos[0][1] == {"id": PLATINA, "data_type": "combiner", "period": "202612", "day": 27}
    usina(fonte, ONTEM)
    assert fonte.tipos() == ["combiner"], "dia passado não muda: não pede de novo"


def test_dia_passado_so_pergunta_do_inversor_que_a_caixa_nao_trouxe(usina):
    caixas = _da_caixa("A2350000021", S21, dia=ONTEM, ate=18) + _da_caixa("A2350000022", S22, dia=ONTEM, ate=18, idc=791)
    fonte = _Fonte(_do_inversor(I23, dia=ONTEM, ate=18), caixas)
    d = usina(fonte, ONTEM)
    assert [i["nome"] for i in d["inversores"]] == ["Inversor 2.1", "Inversor 2.2"]
    assert fonte.tipos() == ["combiner", "inverter"] and fonte.pedidos[1][1]["idinverter"] == I23
    f = d["faltando"][0]
    assert (f["nome"], f["caixa"], f["motivo"]) == ("Inversor 2.3", "sem_leitura", "sem_token")


def test_dia_passado_sem_caixa_na_fonte_segue_como_era(usina, monkeypatch):
    """10 das 20 String Box medidas em 16/09/2026 não têm caixa na API PV: vale o caminho de antes."""
    fonte = _Fonte(_do_inversor(I21, dia=ONTEM, ate=18, ipvs=S21), [])
    d = usina(fonte, ONTEM)
    assert _inv(d, "Inversor 2.1") and d["historico"] == "api_pv"


def test_dia_passado_com_a_cota_na_reserva_nao_gasta_consulta(usina, monkeypatch):
    monkeypatch.setattr(app, "_pv_cota_permite", lambda: False)
    fonte = _Fonte(_do_inversor(I21, dia=ONTEM, ate=18), CAIXAS)
    d = usina(fonte, ONTEM)
    assert fonte.tipos() == [] and d["inversores"] == [] and d["motivo_api"] == "cota_api"


def test_dia_passado_com_a_caixa_fora_nao_fica_guardado(usina):
    """Dia fechado fica guardado para sempre: com a caixa fora, a curva que saiu só do inversor não pode virar a do dia."""
    fonte = _Fonte(_do_inversor(I21, dia=ONTEM, ate=18, ipvs=S21), _Resp(503))
    d = usina(fonte, ONTEM)
    assert [i["nome"] for i in d["inversores"]] == ["Inversor 2.1"] and not app._spv_cache
    fonte.caixas = _da_caixa("A2350000022", S22, dia=ONTEM, ate=18, idc=791)
    assert _inv(usina(fonte, ONTEM), "Inversor 2.2"), "a caixa voltou, e a tela segue sem o 2.2"


def test_dia_passado_com_a_consulta_de_um_inversor_fora_nao_fica_guardado(usina, monkeypatch):
    """A caixa traz dois dos três, a consulta do terceiro dá 503 e a reserva responde sem curva: o dia ficava guardado sem ele,
    e a tela dizia que a fonte respondeu."""
    monkeypatch.setattr(app, "_spv_trygenerate_st", lambda inv, data: (None, "sem_curva_na_fonte"))
    caixas = _da_caixa("A2350000021", S21, dia=ONTEM, ate=18) + _da_caixa("A2350000022", S22, dia=ONTEM, ate=18, idc=791)
    fonte = _Fonte(_do_inversor(I23, dia=ONTEM, ate=18, ipvs=S21), caixas)
    fonte.inversor_fora = True
    d = usina(fonte, ONTEM)
    assert [x["nome"] for x in d["faltando"]] == ["Inversor 2.3"] and d["motivo_api"] == "http_503" and not app._spv_cache
    fonte.inversor_fora = False
    d = usina(fonte, ONTEM)
    assert _inv(d, "Inversor 2.3") and not d.get("faltando") and "motivo_api" not in d and app._spv_cache


def test_o_inversor_cadastrado_duas_vezes_sai_uma_vez_so(usina, monkeypatch):
    """Tanabi 2 (25/09/2026): o mesmo inversor aparece duas vezes na fonte, com o mesmo número de série, e só um dos nomes
    está no cadastro."""
    devs = DEVS[:2] + [{"device_id": 999, "device_name": "INVERSOR 2.2 No", "device_type": "INVERTER",
                        "device_esn": "A2350000022@1"}]
    caixas = _da_caixa("A2350000021", S21, dia=ONTEM, ate=18) + _da_caixa("A2350000022", S22, dia=ONTEM, ate=18, idc=791)
    d = usina(_Fonte([], caixas, devs), ONTEM)
    assert [i["id"] for i in d["inversores"]] == [I21, I22]


# ── a tela ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def _porque(casos):
    a = SALA.index("const SPV_PORQUE = {")
    js = SALA[a:SALA.index("\n// a curva por string do dia:", a)]
    r = subprocess.run([NODE, "-e", js + "\nconsole.log(JSON.stringify(" + json.dumps(casos)
                        + ".map(c => semCurvaPorque(c[0], c[1], c[2]))));"],
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@pytest.mark.skipif(not NODE, reason="node não instalado")
def test_a_tela_diz_que_a_corrente_vem_da_caixa_de_juncao():
    cos = "COS: não há logger desta usina no Monitoramento do COS"
    f = {"id": I23, "nome": "Inversor 2.3"}
    hoje, cong, zero, fora, cota, ontem = _porque([
        [{"faltando": [dict(f, caixa="sem_leitura")]}, "Inversor 2.3", cos],
        [{"faltando": [dict(f, caixa="congelada", caixa_desde="06:00")]}, "Inversor 2.3", ""],
        [{"faltando": [dict(f, caixa="sem_corrente")]}, "Inversor 2.3", ""],
        [{"faltando": [dict(f, caixa="fora")]}, "Inversor 2.3", ""],
        [{"faltando": [dict(f, caixa="cota")]}, "Inversor 2.3", ""],
        [{"faltando": [dict(f, caixa="sem_leitura", motivo="token_vencido")]}, "Inversor 2.3", ""]])
    assert hoje == ("a corrente por string desta usina vem das caixas de junção, e a deste inversor não mandou leitura "
                    "válida à API PV neste dia; " + cos)
    assert cong == "a caixa de junção deste inversor repete a mesma leitura desde 06:00, e leitura parada não vale para a curva"
    assert zero == "nenhuma string deste inversor passou de 1 A na caixa de junção neste dia"
    assert "não respondeu com a leitura das caixas de junção" in fora and "cota" in cota
    assert "caixas de junção" in ontem and ontem.endswith("a reserva em potência (PV Plataforma) está com o token vencido: "
                                                         "renove na tela Tokens")
