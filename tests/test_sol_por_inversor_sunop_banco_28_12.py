# -*- coding: utf-8 -*-
"""O inversor que ficou horas sem leitura não deixa laranja as próprias strings boas, na SunOp, no scadaGridco e no banco
(28/12/2026).

É o defeito de `test_sol_por_inversor_28_12.py` (API PV) nas outras fontes que comparam a soma do dia da string com a mediana da
usina: a soma tem uma parcela por leitura, e quem leu menos soma menos. A SunOp e o banco leem de 5 em 5 min (uma leitura já é 17%
da meia hora) e o scadaGridco, a cada minuto. A Sala pede um inversor por vez na SunOp, com a referência da usina guardada: o sol
que cada um leu vem com ela, sem consulta a mais.
"""
import datetime
from decimal import Decimal

import pytest

import app

HOJE = datetime.datetime.now().strftime("%Y-%m-%d")
USINA, CHAVE = "TST500", 500                              # o nome na SunOp e o id no banco
BOAS = [9.0, 9.1, 9.0, 9.2]
CALADO = [("09:00", "13:00")]
SUNOP, SCADA, BANCO = FONTES = "sunop", "scadagridco", "banco"


def _min(h):
    return int(h[:2]) * 60 + int(h[3:])


def _sol(m):
    return max(0.0, 1 - abs(m / 60 - 12) / 6)


def _dia(fonte, correntes, fora=(), parado=(), perde=(), ini="06:00", fim="18:00"):
    """[(hora, [A de cada string])] de um inversor, no passo da fonte. `fora` = os trechos (de, até) em que nenhuma leitura chegou;
    `parado` = os que chegaram com a corrente a zero; `perde` = os minutos da meia hora cuja leitura se perdeu o dia todo."""
    out = []
    for m in range(_min(ini), _min(fim) + 1, 1 if fonte == SCADA else 5):
        h = f"{m // 60:02d}:{m % 60:02d}"
        if m % 30 in perde or any(de <= h < ate for de, ate in fora):
            continue
        sol = 0.0 if any(de <= h < ate for de, ate in parado) else _sol(m)
        out.append((h, [round(c * sol, 2) for c in correntes]))
    return out


class _Banco:
    """As linhas do banco por string e, na consulta que agrupa, a soma delas: por inversor e string e, quando ela conta as leituras,
    também por meia hora."""
    def __init__(self, fonte):
        self.fonte = fonte

    def cursor(self):
        return self

    def close(self):
        pass

    def execute(self, sql, p):
        self.fonte["idas"] += 1
        dia = datetime.datetime.strptime(HOJE, "%Y-%m-%d")
        ll = [(i, f"Inversor {i}", "Usina de Prova", s + 1, dia + datetime.timedelta(minutes=_min(h)), Decimal(str(c)))
              for i, ls in sorted(self.fonte["leituras"].items()) if p.get("inv") in (None, i)
              for s in range(len(ls[0][1]) if ls else 0) for h, cc in ls for c in [cc[s]]]
        if "GROUP BY" in sql:
            meia, soma = "COUNT(" in sql.upper(), {}
            for i, _n, _u, s, ts, c in ll:
                x = soma.setdefault((i, s, ts.hour * 2 + ts.minute // 30) if meia else (i, s), [Decimal(0), 0])
                x[0] += max(c, Decimal(0))
                x[1] += 1
            ll = [k + (tuple(x) if meia else (x[0],)) for k, x in soma.items()]
        self.linhas = ll

    def fetchall(self):
        return self.linhas


@pytest.fixture
def abre(monkeypatch):
    """A rota da curva de cada fonte, com a leitura de mentira. Devolve abre(fonte, {nº do inversor: _dia(...)}, inv) → a resposta;
    `abre.idas()` = quantas vezes se foi à fonte."""
    f = {"idas": 0, "leituras": {}}
    for nome in ("_sunop_curva_cache", "_sunop_str_med_cache", "_sunop_str_hist", "_pg_str_med_cache", "_pg_curva_copia"):
        monkeypatch.setattr(app, nome, {})
    monkeypatch.setattr(app, "_trancadas", set())
    monkeypatch.setattr(app, "DASH_PASSWORD", "")
    monkeypatch.setattr(app, "ensure_sunop_meta", lambda *a, **k: None)
    monkeypatch.setattr(app, "EQUIP_NAMES", {USINA: {f"INV_{i}": f"Inversor {i}" for i in range(1, 9)}})
    monkeypatch.setattr(app, "_athon_sg_cfg", lambda p, inst="gridco": {"id": "tst_500"} if f["fonte"] == SCADA else None)
    monkeypatch.setattr(app, "_athon_sg_mapa", lambda p, cfg, meta: {i: i[4:] for i in meta["inv_strings"]})
    monkeypatch.setattr(app, "_pg_conn", lambda: _Banco(f))

    def path(i, s):
        return f"{USINA}.INV_{i}.MEDIDAS.STR.I_PV{s + 1}"

    def series(i, hora):
        ls = f["leituras"][i]
        return [[(hora(h), cc[s]) for h, cc in ls] for s in range(len(ls[0][1]) if ls else 0)]

    def da_sunop(paths, *a, **k):
        f["idas"] += 1
        return {path(i, s): x for i in f["leituras"] for s, x in enumerate(series(i, lambda h: f"{HOJE}T{h}:00")) if path(i, s) in paths}

    monkeypatch.setattr(app, "_sunop_analog_history", da_sunop)
    monkeypatch.setattr(app._sg_curvas, "curva", lambda fonte, pid, equip, dia: {
        "strings": {s + 1: x for s, x in enumerate(series(int(equip), lambda h: h))}})

    def pede(fonte, leituras, inv=None):
        f.update(fonte=fonte, leituras=leituras)
        monkeypatch.setattr(app, "_sunop_meta", {USINA: {"inv_strings": {
            f"INV_{i}": [path(i, s) for s in range(len(ls[0][1]) if ls else 4)] for i, ls in leituras.items()}}})
        url = f"/api/pg/curva/{CHAVE}?data={HOJE}" + (f"&inv={inv}" if inv else "") if fonte == BANCO else \
            f"/api/sunop/curva/{USINA}?data={HOJE}" + (f"&inv=INV_{inv}" if inv else "")
        r = app.app.test_client().get(url)
        assert r.status_code == 200, r.get_data(as_text=True)
        return r.get_json()
    pede.idas = lambda: f["idas"]
    return pede


def _laranja(d):
    return {i["nome"]: [s["nome"] for s in i["strings"] if s["sub"]] for i in d["inversores"]}


@pytest.mark.parametrize("fonte", FONTES)
def test_o_inversor_sem_leitura_das_9h_as_13h_nao_fica_laranja(abre, fonte):
    leituras = {1: _dia(fonte, BOAS), 2: _dia(fonte, BOAS, fora=CALADO), 3: _dia(fonte, BOAS)}
    d = abre(fonte, leituras)
    assert _laranja(d) == {"Inversor 1": [], "Inversor 2": [], "Inversor 3": []}
    assert not any(i["abaixo"] or i.get("inv_sub") for i in d["inversores"])


@pytest.mark.parametrize("fonte", FONTES)
def test_pedido_sozinho_ele_tambem_nao_fica_laranja(abre, fonte):
    """É como a Sala pede na SunOp: um inversor por vez, com a referência da usina ainda por ler."""
    d = abre(fonte, {1: _dia(fonte, BOAS), 2: _dia(fonte, BOAS, fora=CALADO), 3: _dia(fonte, BOAS)}, inv=2)
    assert _laranja(d) == {"Inversor 2": []}


@pytest.mark.parametrize("fonte", FONTES)
def test_a_string_fraca_do_inversor_que_calou_segue_laranja(abre, fonte):
    """Fora da comparação com os vizinhos, fica a de dentro do inversor: a string a 60% das irmãs é defeito de verdade. E a entrada
    sem corrente, que todo inversor tem, não é quem diz o sol que ele leu."""
    leituras = {1: _dia(fonte, [0.0, 9.1, 9.0, 9.2]), 2: _dia(fonte, [0.0, 5.4, 9.1, 9.0], fora=CALADO), 3: _dia(fonte, [0.0, 9.1, 9.0, 9.2])}
    assert _laranja(abre(fonte, leituras)) == {"Inversor 1": ["ST 01"], "Inversor 2": ["ST 01", "ST 02"], "Inversor 3": ["ST 01"]}
    assert _laranja(abre(fonte, leituras, inv=2)) == {"Inversor 2": ["ST 01", "ST 02"]}


@pytest.mark.parametrize("sem_uso", [3, 5])
@pytest.mark.parametrize("fonte", FONTES)
def test_a_string_fraca_de_quem_calou_aparece_com_metade_das_entradas_sem_uso(abre, fonte, sem_uso):
    """Comparado só consigo, o inversor se mede pela string do meio dele. Com metade das entradas sem uso a do meio era a própria
    fraca; com mais que isso, uma sem corrente: nos dois a fraca passava por boa."""
    vizinho = _dia(fonte, [9.1] * (sem_uso + 3))
    leituras = {1: vizinho, 2: _dia(fonte, [0.0] * sem_uso + [5.4, 9.1, 9.0], fora=CALADO), 3: vizinho}
    for inv in (None, 2):
        [x] = [i for i in abre(fonte, leituras, inv=inv)["inversores"] if i["nome"] == "Inversor 2"]
        assert [s["sub"] for s in x["strings"]] == [True] * (sem_uso + 1) + [False] * 2


@pytest.mark.parametrize("fonte", FONTES)
def test_as_entradas_sem_uso_nao_escondem_o_sol_que_a_usina_teve(abre, fonte):
    """Cinco dos oito inversores usam uma entrada só das quatro: a string do meio deles é uma entrada sem corrente, e com ela o sol da
    usina inteira dava zero."""
    d = abre(fonte, {i: _dia(fonte, [0.0, 0.0, 0.0, 9.1] if i < 6 else BOAS, fora=CALADO if i == 2 else ()) for i in range(1, 9)})
    assert "ST 04" not in _laranja(d)["Inversor 2"]


@pytest.mark.parametrize("fonte", FONTES)
def test_a_entrada_travada_em_655_amperes_nao_diz_o_sol_que_a_usina_teve(abre, fonte):
    """Caso real do banco: dez das 28 entradas de cada inversor marcam 655,35 A dia e noite. Por elas, a hora perdida ao meio-dia
    valeria o mesmo que uma da madrugada, e a soma se corrigiria pela metade."""
    d = abre(fonte, {i: [(h, cc[:3] + [655.35]) for h, cc in _dia(fonte, [9.5] * 4, fora=[("11:30", "12:00")] if i == 2 else ())]
                     for i in (1, 2, 3)})
    assert [s["pct"] for s in d["inversores"][1]["strings"][:3]] == [100, 100, 100]


@pytest.mark.parametrize("fonte", FONTES)
def test_cinco_minutos_perdidos_a_cada_meia_hora_nao_deixam_laranja(abre, fonte):
    """Na leitura de 5 em 5 min é uma por meia hora: 17% da soma, sem nenhum trecho vazio."""
    d = abre(fonte, {1: _dia(fonte, BOAS), 2: _dia(fonte, BOAS, perde=range(10, 15)), 3: _dia(fonte, BOAS)})
    assert _laranja(d) == {"Inversor 1": [], "Inversor 2": [], "Inversor 3": []}


@pytest.mark.parametrize("fonte", FONTES)
def test_quinze_minutos_perdidos_no_comeco_do_dia_nao_deixam_laranja(abre, fonte):
    """Às 8h, três leituras de 5 em 5 min já são 20% da soma: não é o minuto de cada um, que é uma leitura no dia."""
    d = abre(fonte, {1: _dia(fonte, BOAS, fim="08:00"), 2: _dia(fonte, BOAS, fora=[("07:40", "07:55")], fim="08:00"), 3: _dia(fonte, BOAS, fim="08:00")})
    assert _laranja(d) == {"Inversor 1": [], "Inversor 2": [], "Inversor 3": []}


@pytest.mark.parametrize("fonte", FONTES)
def test_ate_dez_por_cento_a_soma_se_corrige_pelo_sol_que_ele_leu(abre, fonte):
    """Calado das 11:30 às 12:00, a hora mais forte: 8% a menos. Corrigido, ele se compara como se tivesse lido tudo, e entra assim
    na mediana da usina: sem isso ela cairia de 9,5 para 9,1 A."""
    leituras = {1: _dia(fonte, [9.0] * 4), 2: _dia(fonte, [9.9, 9.9, 9.9, 8.4], fora=[("11:30", "12:00")]), 3: _dia(fonte, [9.5] * 4)}
    d = abre(fonte, leituras)
    assert d["mediana_usina"] == round(sum(cc[0] for _h, cc in leituras[3]), 1)
    assert [[(s["pct"], s["sub"]) for s in x["strings"]] for x in d["inversores"]] == [
        [(95, False)] * 4, [(104, False)] * 3 + [(88, True)], [(100, False)] * 4]


@pytest.mark.parametrize("fonte", FONTES)
def test_o_inversor_parado_que_seguiu_lendo_segue_laranja(abre, fonte):
    """A leitura que chega a zero é parada de verdade, e não falta de leitura."""
    d = abre(fonte, {1: _dia(fonte, BOAS), 2: _dia(fonte, BOAS, parado=CALADO), 3: _dia(fonte, BOAS)})
    assert _laranja(d) == {"Inversor 1": [], "Inversor 2": ["ST 01", "ST 02", "ST 03", "ST 04"], "Inversor 3": []}
    assert d["inversores"][1]["inv_sub"] is True


@pytest.mark.parametrize("fonte", FONTES)
def test_a_string_fraca_de_quem_leu_o_dia_todo_aparece_com_a_maioria_calada(abre, fonte):
    """Dois dos três calados: a mediana da usina é a deles, e a string a 60% de quem leu tudo passava por boa, a 107%."""
    leituras = {1: _dia(fonte, BOAS, fora=CALADO), 2: _dia(fonte, [9.0, 5.4, 9.1, 9.0]), 3: _dia(fonte, [7.0] * 4, fora=CALADO)}
    esperado = {"Inversor 1": [], "Inversor 2": ["ST 02"], "Inversor 3": ["ST 01", "ST 02", "ST 03", "ST 04"]}
    assert _laranja(abre(fonte, leituras)) == esperado
    assert {k: v for i in leituras for k, v in _laranja(abre(fonte, leituras, inv=i)).items()} == esperado


@pytest.mark.parametrize("fonte", FONTES)
def test_quem_voltou_depois_da_referencia_so_se_compara_consigo(abre, fonte):
    """A referência da usina fica guardada uns minutos. O inversor calado desde a noite não estava nela: quando volta, a soma dele é
    só o começo, e não se compara com a do dia dos vizinhos."""
    vizinhos = {1: _dia(fonte, BOAS, fim="10:00"), 3: _dia(fonte, BOAS, fim="10:00")}
    abre(fonte, {**vizinhos, 2: []})
    d = abre(fonte, {**vizinhos, 2: _dia(fonte, BOAS, ini="10:00", fim="10:05")}, inv=2)
    assert _laranja(d) == {"Inversor 2": []}


@pytest.mark.parametrize("fonte", FONTES)
def test_um_inversor_so_da_os_numeros_da_usina_inteira_sem_consulta_a_mais(abre, monkeypatch, fonte):
    """A referência sai igual pelos dois caminhos: a leitura do inversor e mais uma, a da referência, se ela ainda não foi lida. A
    string trancada fica fora dela nos dois."""
    leituras = {1: _dia(fonte, BOAS), 2: _dia(fonte, [8.7, 8.1, 8.9, 5.0], fora=[("11:30", "12:00")]), 3: _dia(fonte, BOAS, fora=CALADO),
                4: _dia(fonte, [8.8, 8.8, 8.8, 99.0])}
    monkeypatch.setattr(app, "_trancadas", {app._str_key(CHAVE, 4, "4"), app._str_key(USINA, "INV_4", "I_PV4")})
    inteira, idas = {i["nome"]: i for i in abre(fonte, leituras)["inversores"]}, abre.idas()
    assert idas == (0 if fonte == SCADA else 1)
    for nome in ("_sunop_str_med_cache", "_pg_str_med_cache"):
        monkeypatch.setattr(app, nome, {})
    for i in leituras:
        [um] = abre(fonte, leituras, inv=i)["inversores"]
        campos = ("strings", "mediana", "mediana_usina", "abaixo", "curva")
        assert {k: um[k] for k in campos} == {k: inteira[f"Inversor {i}"][k] for k in campos}
    assert abre.idas() == (0 if fonte == SCADA else idas + 5)          # uma por inversor e a referência, uma vez só


def test_dois_minutos_perdidos_no_dia_nao_mudam_numero_nenhum(abre):
    """Na leitura de minuto em minuto são 0,4% da soma: a parte vai em % inteiro."""
    leituras = {1: _dia(SCADA, BOAS), 2: _dia(SCADA, BOAS, fora=[("10:45", "10:47")]), 3: _dia(SCADA, BOAS)}
    d = abre(SCADA, leituras)
    assert [[s["energia"] for s in x["strings"]] for x in d["inversores"]] == [
        [round(sum(cc[s] for _h, cc in ls), 1) for s in range(4)] for ls in leituras.values()]


@pytest.mark.parametrize("fonte", FONTES)
@pytest.mark.parametrize("ate", ["08:00", "18:00"])
def test_sem_falha_de_leitura_os_numeros_sao_os_da_soma(abre, monkeypatch, fonte, ate):
    """Cada inversor lê no seu minuto, um acorda antes e, às 8h, dois estão uma leitura atrás: nada disso é falha, e a soma, a
    mediana e o % saem como sempre, valor a valor. A string trancada não entra em conta nenhuma."""
    leituras = {1: _dia(fonte, BOAS, ini="05:30", fim=ate), 2: _dia(fonte, [9.0, 5.4, 9.1, 9.0], ini="06:02", fim=ate),
                3: _dia(fonte, [7.9, 7.9, 7.9, 99.0], ini="06:04", fim=ate)}
    monkeypatch.setattr(app, "_trancadas", {app._str_key(CHAVE, 3, "4"), app._str_key(USINA, "INV_3", "I_PV4")})
    d = abre(fonte, leituras)
    soma = {i: [sum(cc[s] for _h, cc in ls) for s in range(4 if i != 3 else 3)] for i, ls in leituras.items()}
    med, meds = sorted(v for vv in soma.values() for v in vv)[5], {i: sorted(v)[len(v) // 2] for i, v in soma.items()}
    assert d["mediana_usina"] == round(med, 1)
    for i, x in enumerate(d["inversores"], 1):
        assert [(s["energia"], s["pct"], s["sub"], s["ativa"]) for s in x["strings"]] == [
            (round(v, 1), round(100 * v / med), v < med * .9, True) for v in soma[i]]
        assert (x["mediana"], x["mediana_usina"], x["med_usina"], x["inv_sub"]) == (
            round(meds[i], 1), round(med, 1), round(sorted(meds.values())[1], 1), meds[i] < app.SPV_INV_PARES_FRAC * sorted(meds.values())[1])
    assert "ST 02" in _laranja(d)["Inversor 2"] and _laranja(d)["Inversor 1"] == []
