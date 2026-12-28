# -*- coding: utf-8 -*-
"""Inversor parado de dia aparecia "ok · Normal" na Sala, nas fontes do SCADA da Grid e na RenoGrid (28/12/2026).

Em 27/12/2026 a Castelo do Piauí passou o dia com 3 dos 16 inversores a zero (70 strings) e a Demerval Lobão a manhã com 1 de
20, as duas verdes. A linha dizia `inv_desligados = 3`, com os nomes, e tirava as strings deles da conta; quem pinta o "N
inversor(es) parado(s)" é o `inv_off`, que a API PV, o banco e a SunOp mandam e essas fontes não mandavam.

As potências são as da curva daquele dia e as esperadas, as do cadastro. A linha é a do montador de verdade de cada fonte.
"""
import ast
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import app
from test_status_sala_28_12 import _ao_vivo, sala  # noqa: F401  (`sala` é fixture)

BRT = timezone(timedelta(hours=-3))
SCADA_DA_GRID = [("greenyellow", "_gy_cache"), ("salenergia", "_sal_cache"), ("apolo", "_apo_cache"), ("axisscada", "_axs_cache")]


def _nomes(*por_grupo):
    return [f"Inversor {g}.{i}" for g, n in enumerate(por_grupo, 1) for i in range(1, n + 1)]


CASTELO, ESP_CASTELO = _nomes(8, 8), [22, 22, 22, 24, 24, 22, 22, 22, 23, 23, 23, 24, 24, 23, 23, 23]
KW_CASTELO = {
    "10:00": [136.17, 152.33, 126.57, 188.62, 209.5, 126.75, 160.08, 125.4, 0.0, 164.02, 117.06, 0.0, 121.44, 0.0, 118.01, 181.66],
    "12:00": [300.24, 300.31, 300.32, 300.19, 300.29, 300.37, 300.27, 300.27, 0.0, 300.29, 300.31, 0.0, 300.3, 0.0, 300.33, 300.22],
    "14:00": [217.76, 211.96, 243.79, 266.23, 268.14, 238.44, 194.63, 229.82, 0.0, 187.99, 225.67, 0.0, 220.57, 0.0, 215.86, 219.14],
}
DEMERVAL = _nomes(12, 8)
KW_DEMERVAL = {
    "07:15": [35.38, 35.11, 35.37, 35.34, 35.64, 0.0, 35.24, 35.11, 35.28, 35.44, 34.93, 35.29, 35.73, 35.48, 35.5, 35.9, 35.16,
              36.0, 35.72, 35.3],
    "11:20": [199.92, 200.01, 199.99, 199.97, 199.94, 0.0, 199.91, 199.94, 199.96, 199.96, 199.96, 199.97, 199.95, 199.95, 199.96,
              199.95, 199.95, 199.96, 199.96, 199.96],
    "11:25": [199.95, 200.0, 199.97, 199.98, 191.14, 60.91, 141.74, 151.57, 153.11, 135.81, 121.31, 137.96, 199.93, 196.41, 187.08,
              199.94, 137.97, 153.54, 161.37, 134.44],
}


@pytest.fixture
def scada(sala, freeze_now):
    """A usina lida pelo SCADA da Grid às `hora` de 27/12/2026, {inversor: kW}, na tabela da fonte dela. `kw` None = o
    gateway não tem leitura de agora desse inversor, e `lido` diz de quando é a última; `mortas` = {inversor: quantas strings
    dele estão sem corrente}. → (a linha da fonte, a da Sala)."""
    def monta(usina, nomes, kw, esperadas, hora, estado="Piauí", fonte="greenyellow", cache="_gy_cache", lido=None, mortas=None):
        agora = datetime.fromisoformat(f"2026-12-27 {hora}")
        freeze_now(f"{agora:%Y-%m-%d %H:%M:%S}")
        sala.estado(usina, estado)
        sala.mp.setattr(app._sg, "hoje", lambda: "2026-12-27")
        sala.mp.setitem(app.ESPERADO_INV_DISP, app._nrm(usina), dict(zip(nomes, esperadas)))
        epoch = lambda q: datetime.fromisoformat(q).replace(tzinfo=BRT).timestamp()   # noqa: E731
        leit = [{"equip": str(i), "ok": p is not None, "pot_kw": p, "eday": None, "temp": None, "serial": None,
                 "ts": epoch(str(agora) if p is not None else lido),
                 "strings": {s: 0.0 if s <= (mortas or {}).get(n, 0) else p / 1.1 / e              # A de cada string, a 1.100 V
                             for s in range(1, e + 1)} if p is not None else {}}
                for i, (n, p, e) in enumerate(zip(nomes, kw, esperadas), 1)]
        cfg = {"id": "usina_teste", "usina": usina, "inversores": {str(i): n for i, n in enumerate(nomes, 1)}}
        linha = app._sg_avalia(fonte, cfg, leit)[0]
        sala.linhas(cache, linha)
        return linha, sala.agora()[usina]
    return monta


def _diz(u):
    return u["status"], u["causa"]


# ── o caso: SCADA da Grid ──────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("hora", list(KW_CASTELO))
def test_castelo_do_piaui_com_tres_inversores_a_zero_fica_vermelha(scada, hora):
    linha, u = scada("Castelo do Piauí", CASTELO, KW_CASTELO[hora], ESP_CASTELO, hora)
    assert linha["inv_desligados_nomes"] == ["Inversor 2.1", "Inversor 2.4", "Inversor 2.6"] and linha["strings_fora"] == 70
    assert _diz(u) == ("critico", "3 inversor(es) parado(s)"), 'era "ok · Normal"'
    assert u["strings_faltando"] == 0, "as 70 strings são dos inversores parados, não faltam na usina"
    assert app._sala.cor_porque(u, app.MACRO_STR_CRITICO) == (
        "Vermelho (crítico): 3 inversores parados de 16, com a usina gerando.")
    assert app._comm_status_ufv(u)["chave"] == "inversor", "o quadro de Comunicação dizia Funcionando"


@pytest.mark.parametrize("hora,diz", [("07:15", ("critico", "1 inversor(es) parado(s)")),
                                      ("11:20", ("critico", "1 inversor(es) parado(s)")),
                                      ("11:25", ("ok", "Normal"))])
def test_demerval_lobao_fica_vermelha_ate_o_inversor_voltar(scada, hora, diz):
    """O 1.6 parado das 07:15 às 11:20, com os outros 19 gerando; às 11:25 ele já dá 61 kW."""
    _linha, u = scada("Demerval Lobao", DEMERVAL, KW_DEMERVAL[hora], [14] * 20, hora)
    assert _diz(u) == diz


@pytest.mark.parametrize("fonte,cache", SCADA_DA_GRID)
def test_as_quatro_fontes_do_scada_da_grid(scada, fonte, cache):
    _linha, u = scada("Usina SCADA", _nomes(4), [80.0, 82.0, 0.0, 81.0], [12] * 4, "10:00", fonte=fonte, cache=cache)
    assert _diz(u) == ("critico", "1 inversor(es) parado(s)")


def test_inversor_parado_e_string_fora_saem_os_dois_na_causa(scada):
    """A PEII (Axis) em 28/12: o 1.11 e o 1.17 a zero e uma string sem corrente num que gera. Só a string aparecia."""
    kw = [84.8] * 25
    kw[10] = kw[16] = 0.0
    _linha, u = scada("PEII", _nomes(25), kw, [13] * 25, "10:00", estado="Pernambuco", fonte="axisscada", cache="_axs_cache",
                      mortas={"Inversor 1.3": 1})
    assert _diz(u) == ("critico", "2 inversor(es) parado(s) · 1 string(s) abaixo do esperado"), \
        'era "atenção · 1 string(s) abaixo do esperado"'
    assert app._sala.cor_porque(u, app.MACRO_STR_CRITICO) == (
        "Vermelho (crítico): 2 inversores parados de 25, com a usina gerando, e 1 string abaixo do esperado.")


def test_usina_inteira_parada_diz_quantos_como_nas_outras_fontes(scada):
    _linha, u = scada("Castelo do Piauí", CASTELO, [0.0] * 16, ESP_CASTELO, "12:00")
    assert _diz(u) == ("sem_producao", "Sem produção · 16/16 inversores parados"), 'era "Usina sem produção"'


# ── o que NÃO pode virar inversor parado ───────────────────────────────────────────────────────────────────
def test_inversor_que_calou_no_meio_do_dia_nao_e_parado(scada):
    """Leu hoje e parou de mandar: é falta de comunicação dele, e ninguém sabe se gera. As strings seguem na conta."""
    linha, u = scada("Usina SCADA", _nomes(4), [80.0, 82.0, None, 81.0], [12] * 4, "10:00", lido="2026-12-27 08:10:00")
    assert linha["inv_desligados"] == 0 and linha["inv_off"] == 0
    assert _diz(u) == ("critico", "12 string(s) abaixo do esperado")


def test_sem_leitura_nenhuma_hoje_segue_a_regua_das_outras_fontes(scada):
    """Quem não leu nada hoje sai da conta das strings, mas a API PV e o banco só pintam o inversor com potência lida. Pintar
    este também é régua nova, para todas as fontes de uma vez, e ainda não foi decidida (28/12/2026)."""
    linha, u = scada("Usina SCADA", _nomes(4), [80.0, 82.0, None, 81.0], [12] * 4, "10:00", lido="2026-12-26 17:40:00")
    assert linha["inv_desligados"] == 1 and linha["strings_fora"] == 12
    assert _diz(u) == ("ok", "Normal")


@pytest.mark.parametrize("hora", ["05:40", "18:30", "22:00"])
def test_sem_sol_inversor_a_zero_e_o_normal(scada, hora):
    _linha, u = scada("Castelo do Piauí", CASTELO, [0.0] * 16, ESP_CASTELO, hora)
    assert u["status"] == "ok" and u["causa"].startswith("Sem sol na usina")


def test_pouca_luz_nao_vira_inversor_parado(scada):
    """Céu fechado: todos entre 1,6 e 2,1 kW, com a corrente baixa demais para contar string. Ninguém parou."""
    linha, u = scada("Usina SCADA", _nomes(4), [1.9, 2.05, 1.6, 2.1], [12] * 4, "16:20")
    assert _diz(u) == ("ok", "Baixa irradiância")
    assert linha["inv_off"] == 0, "a causa da pouca luz sai antes de olhar os parados"


# ── a RenoGrid (SolarEdge) ─────────────────────────────────────────────────────────────────────────────────
XAVANTINA_1 = [6, 6, 6, 6, 6, 6, 6, 8, 8, 8, 8, 8, 8, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 7, 8]          # strings de cada inversor


@pytest.fixture
def renogrid(sala, freeze_now):
    """A usina da RenoGrid às `hora` de 28/12/2026, pelo `process_site_solaredge`. `w` = a potência das strings de cada
    inversor: um número para todas as do cadastro, ou a lista das que a SolarEdge tem; None = a string não teve potência
    nenhuma no dia. `antes` = {posição do inversor: a das strings dele até as 08:00}. → (a linha da fonte, a da Sala)."""
    def monta(w, hora="10:00", usina="Xavantina 1", esperadas=XAVANTINA_1, antes=None):
        freeze_now(f"2026-12-28 {hora}:00")
        nome = f"UFV {usina}"
        sala.estado(usina, "Mato Grosso")
        invs = [f"Inverter {i}" for i in range(1, len(esperadas) + 1)]
        strs = lambda n, e, x: [(f"{n}/{s}", p) for s, p in enumerate(x if isinstance(x, list) else [x] * e, 1)]   # noqa: E731
        dele = {n: strs(n, e, x) for n, e, x in zip(invs, esperadas, w)}
        devs = [{"deviceType": "INVERTER", "deviceSerial": n, "deviceName": n} for n in invs]
        devs += [{"deviceType": "STRING", "deviceSerial": s, "deviceName": s, "partOfSerial": n} for n in invs for s, _p in dele[n]]
        pot = dict(par for n in invs for par in dele[n])
        cedo = {s: p for i, x in (antes or {}).items() for s, p in strs(invs[i], esperadas[i], x)}
        quartos = [q for q in (f"{h:02d}:{m:02d}" for h in range(7, 19) for m in (0, 15, 30, 45)) if q <= hora]

        def le(sid, uuids, tz):                  # como a de verdade: a última potência de cada string, e a série do dia à parte
            app._se_serie_ultima[sid] = {s: [(q, cedo.get(s, p) if q <= "08:00" else p) for q in quartos]
                                         for s, p in pot.items() if p is not None}
            return pot, lida, 0
        lida = (datetime.fromisoformat(f"2026-12-28 {hora}") + timedelta(hours=3, minutes=-15)).strftime("%Y-%m-%dT%H:%M:%SZ")
        sala.mp.setattr(app, "se_devices", lambda sid: devs)
        sala.mp.setattr(app, "se_string_power", le)
        sala.mp.setitem(app.USINA_DISPLAY, nome, usina)
        sala.mp.setitem(app.ESPERADO_INV, nome, dict(zip(invs, esperadas)))
        sala.mp.setitem(app.EQUIP_NAMES, nome, {n: f"Inversor {(i - 1) // 10 + 1}.{(i - 1) % 10 + 1}" for i, n in enumerate(invs, 1)})
        linha = app.process_site_solaredge({"id": 777012, "nome": nome, "timezone": "America/Cuiaba", "inv": len(invs)})
        sala.linhas("_se_cache", linha)
        return linha, sala.agora()[usina]
    return monta


@pytest.mark.parametrize("parado", [0.0, None, 70.0], ids=["a zero", "sem potência nenhuma no dia", "a 0,4 kW"])
def test_renogrid_inversor_parado_fica_vermelha(renogrid, parado):
    """A Xavantina 1 em 28/12: o 2.4 fora da conta com as 6 strings, e a usina "ok · Normal". A SolarEdge não dá a potência do
    inversor, mas dá a das strings dele: a soma é a que já o tirava da conta. Os 0,4 kW são os de cinco inversores da Xavantina
    2 em 27/12, das 14:30 às 17:30, com os vizinhos a 43 kW: a string dele ainda mostra potência, e o inversor parou."""
    w = [7000.0] * 25
    w[13] = parado
    linha, u = renogrid(w)
    assert linha["inv_desligados_nomes"] == ["Inversor 2.4"] and linha["strings_fora"] == 6
    assert _diz(u) == ("critico", "1 inversor(es) parado(s)"), 'era "ok · Normal"'
    assert app._sala.cor_porque(u, app.MACRO_STR_CRITICO) == "Vermelho (crítico): 1 inversor parado de 25, com a usina gerando."


@pytest.mark.parametrize("strings", [[60.0] * 6 + [None] * 2, [60.0] * 4], ids=["duas a mais, mudas", "duas a menos"])
def test_renogrid_cadastro_que_nao_bate_com_a_solaredge_nao_esconde_o_parado(renogrid, strings):
    """O 2.10 da Colider 1 tem 10 strings na SolarEdge e 8 no cadastro, e o 2.6 da Crateus, 6 e 8. As que só existem num lado
    nunca mandam valor, e não fazem a leitura das outras parecer pela metade."""
    w = [7000.0] * 25
    w[13] = strings
    _linha, u = renogrid(w)
    assert _diz(u) == ("critico", "1 inversor(es) parado(s)")


@pytest.mark.parametrize("cedo", [[13596.0, 13925.0, None, None, 14533.0, 14570.0], [900.0, 900.0, None, None, 900.0, 900.0]],
                         ids=["com sol forte", "com 0,9 kW em cada string"])
def test_renogrid_inversor_que_parou_com_strings_sem_leitura_fica_vermelha(renogrid, cedo):
    """O 1.3 da Xavantina 1 só manda 4 das 6 strings. Se gerou de manhã por elas e caiu, parou: as que faltam não o desculpam.
    Quem passa dos 2 kW é a soma delas, não cada uma."""
    w = [7000.0] * 25
    w[2] = [90.0, 40.0, None, None, 36.0, 120.0]
    _linha, u = renogrid(w, antes={2: cedo})
    assert _diz(u) == ("critico", "1 inversor(es) parado(s)")


@pytest.mark.parametrize("strings", [[None, None, 29.0, None, None, 38.0], [29.0, 38.0, 29.0, None, None, 38.0]],
                         ids=["2 das 6, o 2.6", "4 das 6"])
def test_renogrid_inversor_com_as_strings_que_geram_sem_leitura_nao_e_parado(renogrid, strings):
    """O 2.6 da Xavantina 2, desde 17/11: das 6 strings só chegam as 2 sem corrente, com 29 e 38 W o dia todo. Em 27/12 a soma
    delas deu 0,9 kWh e o medidor do inversor, 385: não prova que ele parou. É às 15:00 porque os quartos de hora do dia,
    somados, já passam dos 2 kW: o que vale é o pico."""
    w = [7000.0] * 25
    w[15] = strings
    linha, u = renogrid(w, hora="15:00")
    assert linha["inv_desligados_nomes"] == ["Inversor 2.6"], "a tabela segue como estava"
    assert _diz(u) == ("ok", "Normal")


def test_renogrid_conta_todos_os_parados_e_so_eles(renogrid):
    """A Xavantina 2 em 27/12, às 15:00: sete fora da conta e seis parados, cinco com resíduo e o 3.4 sem potência nenhuma no
    dia. O sétimo é o 2.6, que gera."""
    w = [7000.0] * 25
    w[0] = w[6] = w[12] = w[14] = w[17] = 70.0
    w[23], w[15] = None, [None, None, 29.0, None, None, 38.0]
    linha, u = renogrid(w, hora="15:00")
    assert linha["inv_desligados"] == 7
    assert _diz(u) == ("critico", "6 inversor(es) parado(s)")
    assert app._sala.cor_porque(u, app.MACRO_STR_CRITICO) == (
        "Vermelho (crítico): 6 inversores parados de 25, com a usina gerando.")


def test_renogrid_inteira_parada_segue_sem_producao(renogrid):
    """Sem ninguém gerando não há com quem comparar: ninguém sai da conta, e quem diz a parada é a usina."""
    _linha, u = renogrid([0.0] * 25)
    assert _diz(u) == ("sem_producao", "Usina sem produção")


def test_renogrid_com_pouca_luz_nao_vira_25_inversores_parados(renogrid):
    """No céu fechado, com todos os inversores abaixo de 2 kW e as strings com potência, a conta crua diria "25 inversor(es)
    parado(s)"; sem vizinho gerando não há com quem comparar, e nenhum é parado."""
    _linha, u = renogrid([200.0] * 25, hora="16:30")
    assert _diz(u) == ("ok", "Normal")


# ── a mesma usina, a mesma resposta na API PV, no banco e no SCADA da Grid ─────────────────────────────────
def _pela_api_pv(sala, kw, amps):
    return sala.api_pv(901, "Usina X", {n: (p, [a] * 12) for n, p, a in zip(_nomes(4), kw, amps)}, "2026-12-27 10:00", [12] * 4)


def _pelo_banco(sala, kw, amps):
    return sala.banco(902, "Usina X", {n: (p, [a] * 12) for n, p, a in zip(_nomes(4), kw, amps)}, "2026-12-27 10:00", [12] * 4)


@pytest.mark.parametrize("fonte", [_pela_api_pv, _pelo_banco], ids=["API PV", "banco"])
@pytest.mark.parametrize("kw,parados", [([80.0, 82.0, 0.0, 81.0], 1), ([80.0, 0.0, 0.0, 81.0], 2),
                                        ([94.17, 96.93, 4.43, 92.88], 1)], ids=["1 a zero", "2 a zero", "1 com resíduo"])
def test_o_scada_da_grid_diz_o_mesmo_que_a_api_pv_e_o_banco(sala, scada, freeze_now, fonte, kw, parados):
    """O resíduo é o do 1.4 da Segredo 1.1 às 15:30 de 27/12: 4,43 kW, acima dos 2 kW e abaixo dos 5% dos vizinhos."""
    freeze_now("2026-12-27 10:00:00")
    sala.estado("Usina X", "Piauí")
    fonte(sala, kw, [p / 1.1 / 12 for p in kw])
    outra = _diz(sala.agora()["Usina X"])
    assert outra == ("critico", f"{parados} inversor(es) parado(s)")
    _linha, u = scada("Usina SCADA", _nomes(4), kw, [12] * 4, "10:00")
    assert _diz(u) == outra


# ── entre duas montagens da lista ──────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("voltaram,mortas,diz", [
    (("2.4", "2.6"), None, "1 inversor parado de 16, com a usina gerando."),
    (("2.1", "2.4", "2.6"), {"Inversor 2.1": 6},
     "6 strings abaixo do esperado agora (com 5 ou mais fica vermelho; de 1 a 4, laranja).")],
    ids=["voltaram dois", "voltaram os três, um com 6 strings sem corrente"])
def test_a_dica_da_cor_conta_os_parados_de_agora(sala, scada, voltaram, mortas, diz):
    """A Sala monta a lista de 30 em 30 min e refaz a cor a cada leitura. Em 28/12 a montagem das 09:14 pegou a Xavantina 2 com
    3 parados e às 09:18 já eram 2: a causa dizia 2, e a dica da cor diria "3 inversores parados" até a montagem seguinte."""
    _linha, de_antes = scada("Castelo do Piauí", CASTELO, KW_CASTELO["10:00"], ESP_CASTELO, "10:00")
    campos = ("usina", "plant_id", "status", "causa", "qtd_inversores", "inv_off", "strings_faltando")
    lista = {"grupos": [{"cliente": "Thopen", "fonte": de_antes["fonte"], "fonte_id": "greenyellow",
                         "usinas": [{k: de_antes[k] for k in campos}]}]}
    app._gy_cache["payload"]["rows"].clear()
    kw = [140.0 if n.split()[1] in voltaram else p for n, p in zip(CASTELO, KW_CASTELO["10:00"])]
    scada("Castelo do Piauí", CASTELO, kw, ESP_CASTELO, "10:20", mortas=mortas)
    u = app._sala.com_cor_porque(_ao_vivo(sala, lista), app.MACRO_STR_CRITICO)["grupos"][0]["usinas"][0]
    assert u["cor_porque"] == "Vermelho (crítico): " + diz


# ── a trava ────────────────────────────────────────────────────────────────────────────────────────────────
def test_fonte_nova_nao_esquece_de_dizer_quantos_estao_parados():
    """Quem monta a linha com `inv_desligados` manda junto o `inv_off`. A falta dele não dá erro em lugar nenhum: a usina só
    fica verde, e foi assim que cinco fontes passaram despercebidas. `inv_off` fixo é o mesmo que esquecer. O `inv_desligados`
    fixo é o da linha sem leitura, que a Sala já diz "sem comunicação"."""
    faltam = []
    for arquivo in sorted(Path(app.__file__).parent.glob("*.py")):
        texto = arquivo.read_text(encoding="utf-8-sig")
        if "inv_desligados" not in texto:
            continue
        for no in ast.walk(ast.parse(texto)):
            if isinstance(no, ast.Dict):
                campos = {k.value: v for k, v in zip(no.keys, no.values) if isinstance(k, ast.Constant)}
            elif isinstance(no, ast.Call):
                campos = {k.arg: k.value for k in no.keywords}
            else:
                continue
            fora, parados = campos.get("inv_desligados"), campos.get("inv_off", ast.Constant(0))
            if fora is not None and not isinstance(fora, ast.Constant) and isinstance(parados, ast.Constant):
                faltam.append(f"{arquivo.name}:{no.lineno}")
    assert not faltam, f"linha com inv_desligados e sem a conta do inv_off: {faltam}"
