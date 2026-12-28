# -*- coding: utf-8 -*-
"""A tela do gráfico pronto em cada ocorrência (27/12/2026), com a Sala inteira no node.

Levi: "quando a pessoa fosse averiguar, já carregasse como é que ficou o gráfico". As linhas que a rota devolve saem aqui do
próprio motor (`prova_ocorrencia.py`): o que ele escreve é o que a tela tem de saber ler. Nenhum pedido sai da máquina."""
import json

import pytest

import prova_ocorrencia as P
import test_sala_ficha_ocorrencias_27_12 as F
from test_prova_ocorrencia_27_12 import SOL, curvas, dia_usina, regua, tracker
from test_sala_ficha_ocorrencias_27_12 import _ep, _pacote, _sala, _trk

_pasta = F._pasta                                                                 # a pasta de cada teste


def linha(dia, parte, x, fonte="pv"):
    return {"d": dia, "p": parte, "f": fonte, "x": x}


def strings(dia, c, fonte="pv", ontem=None, un="A"):
    return linha(dia, "s", P.strings(c, regua(c), ontem, un), fonte)


def queda(dia, sol=SOL, fonte="pv", **k):
    return linha(dia, "q", P.quedas(dia_usina(**k), sol, True), fonte)


def mural(*d, mes="2026-12", ate="2026-12-26"):
    return {f"/api/painel/falhas/mural?mes={mes}": {"pronto": True, "mes": mes, "ate": ate, "usina": "Usina A", "desligamentos": [
        dict({"eq": eq, "oque": oque, "ini": ini, "fim": fim, "aberta": not fim, "os": os, "kwh": 12.0}) for eq, oque, ini, fim, os in d]}}


def guardou(*linhas, pid="101", **outras):
    return {"/api/sala/provas": {"ok": True, "p": dict({pid: list(linhas)}, **outras)}}


def pacote(eps=(), trk=(), mes="2026-12", **k):
    return {f"/api/painel/falhas?mes={mes}": _pacote(mes, list(eps), list(trk), **k)}


APOIO = r"""
const curva = x => { const p = x.querySelector(".pvm"); return p ? p.querySelectorAll("path").length : -1; }, semCurva = x => { const s = x.querySelector(".pvm").querySelector("small"); return s ? s.texto : ""; };
const linhas = () => acha(".oc[data-oc], .oc[data-pvq]", "corpo").map(x => ({t: x.texto.replace(/\s+/g, " ").trim(), g: curva(x), m: semCurva(x)}));
const provas = () => PEDIDOS.filter(p => p[1].includes("/api/sala/provas")).map(p => decodeURIComponent(p[1].split("?")[1]));
const fora = () => PEDIDOS.filter(p => !/provas|entrada|falhas|mural|desconsid|vinculos|chamados|curva-dia|inversores|depara|raiox|idade|cos/.test(p[1])).length;
const abre = i => { const l = acha(".oc[data-oc], .oc[data-pvq]", "corpo")[i]; evento("click", l); };
const aberto = () => (acha(".ocx", "corpo")[0] || {texto: ""}).texto.replace(/\s+/g, " ").trim();
"""


def sala(roteiro, *rotas, **k):
    r = {}
    for x in rotas:
        r.update(x)
    return _sala(APOIO + roteiro, r, **k)


# ── a ficha da usina ──
def test_cada_linha_ja_vem_com_o_grafico_guardado_e_abrir_nao_vai_a_fonte():
    c = {k.upper(): v for k, v in curvas(**{"1.2/3": (550, None), "1.2/4": (555, None)}).items()}       # a fonte manda "INVERSOR 1.2"
    r = sala("""await ficha("thopen-pv", "Usina A"); const o = {l: linhas(), p: provas(), antes: PEDIDOS.length};
      abre(1); await espera(250); o.depois = PEDIDOS.length; o.x = aberto(); o.svg = acha(".ocx .pvg", "corpo").length + acha(".pvg", "corpo").length; return o;""",
             pacote([_ep("Inversor 1.2", "ST 03", "2026-12-20 09:10"), _ep("Inversor 1.2", "ST 04", "2026-12-20 09:15"), _ep("Inversor 1.1", "ST 01", "2026-12-22 10:00", "2026-12-22 12:00")]),
             guardou(strings("2026-12-20", c)))
    assert r["p"] == ["mes=2026-12&pid=101"]
    assert r["l"][0]["g"] == 0 and r["l"][0]["m"] == "sem curva guardada"         # a do dia 22, de antes do motor
    assert r["l"][1]["g"] >= 3 and "2 strings" in r["l"][1]["t"]
    assert r["depois"] == r["antes"] and r["svg"] == 1
    assert "média das 2 strings" in r["x"] and "mediana das outras 6 strings do inversor" in r["x"]
    assert "Até as 09:10, fazia" in r["x"] and "Depois, 0%." in r["x"]


def test_a_string_se_acha_pelo_nome_inteiro():
    """Na RenoGrid a "1.12" e a "11.2" têm os mesmos algarismos: uma mostrava o gráfico da outra."""
    c = {"Inversor 1": {n: s for n, s in zip(["1.12", "11.2", "3.1", "4.1", "5.1", "6.1"], curvas(6, ("Inversor 1.1",), **{"1.1/1": (600, None), "1.1/2": (780, None)})["Inversor 1.1"].values())}}
    r = sala("""await ficha("thopen-pv", "Usina A"); abre(0); await espera(200); return aberto();""",
             pacote([_ep("Inversor 1", "11.2", "2026-12-20 13:00")]), guardou(strings("2026-12-20", c, un="W")))
    assert "a string" in r and "Até as 13:00, fazia" in r and "Depois, 0%." in r


def test_o_tracker_contra_o_alvo_ou_contra_os_outros():
    c = {f"TRK{k}": tracker() for k in range(1, 9)} | {"TRK1": tracker(600)}
    r = sala("""await ficha("thopen-pv", "Usina A"); const o = {l: linhas()}; abre(0); await espera(200); o.x = aberto(); return o;""",
             pacote(trk=[_trk("TRK1", "2026-12-05 10:00", "2026-12-05 16:00")]), guardou(linha("2026-12-05", "t", P.trackers(c, {"TRK1": ["10:00"]}), "")))
    assert r["l"][0]["g"] >= 3 and "mediana dos outros trackers" in r["x"] and "Parou em -22° e ficou até" in r["x"]


def test_a_que_vem_de_antes_do_motor_usa_o_primeiro_dia_guardado():
    c = curvas(**{"1.2/3": (0, None)})
    r = sala("""await ficha("thopen-pv", "Usina A"); abre(0); await espera(200); return {l: linhas(), x: aberto()};""",
             pacote([_ep("Inversor 1.2", "ST 03", "2026-12-10 09:10"), _ep("Inversor 1.2", "ST 03", "2026-12-02 09:10", "2026-12-03 10:00")]), guardou(strings("2026-12-27", c)))
    assert "O gráfico é de 27/12, o primeiro dia guardado desta ocorrência." in r["x"] and "Já amanheceu assim: 0% do que as outras strings faziam." in r["x"]
    assert [x["g"] > 0 for x in r["l"]] == [True, False]                          # a que voltou em 03/12 não fica com o gráfico de outra queda


def test_a_que_amanheceu_parada_desde_a_vespera_usa_o_grafico_da_vespera():
    c, d = curvas(**{"1.2/3": (840, None)}), curvas(**{"1.2/3": (0, None)})
    ontem = strings("2026-12-20", c)
    r = sala("""await ficha("thopen-pv", "Usina A"); abre(0); await espera(200); return aberto();""",
             pacote([_ep("Inversor 1.2", "ST 03", "2026-12-21 06:30")]), guardou(ontem, strings("2026-12-21", d, ontem=ontem["x"]["fim"])))
    assert "O gráfico é de 20/12, o dia em que ela parou." in r and "Até as 14:0" in r


# ── as quedas ──
def test_a_queda_do_cos_ganha_o_grafico_e_a_que_so_a_curva_viu_entra_na_lista():
    r = sala("""await ficha("thopen-pv", "Usina A"); const o = {l: linhas()}; abre(0); await espera(200); o.x0 = aberto(); abre(0); abre(2); await espera(200); o.x2 = aberto(); o.xls = planilhaOc(usinas()[0]).abas[0].linhas; return o;""",
             pacote([_ep("Inversor 1.2", "ST 03", "2026-12-20 09:10")]), mural(("Inversor 1.2", "Desligamento de inversor", "2026-12-22 10:05", "2026-12-22 10:55", "23057"),
                                                                              ("Usina inteira", "Desligamento de usina", "2026-12-23 12:00", "2026-12-23 13:00", None)),
             guardou(queda("2026-12-22", zera={2: (600, 660)}), queda("2026-12-23", usina=(720, 780)), queda("2026-12-26", zera={4: (840, 900)})))
    t = [x["t"] for x in r["l"]]
    assert len(t) == 4 and "Inversor 1.4" in t[0] and "em 0 kW" in t[0] and "sem OS" not in t[0]       # ninguém procurou a OS dela
    assert "Usina inteira" in t[1] and "sem OS" in t[1] and "Inversor 1.2" in t[2] and "OS 23057" in t[2]
    assert [x["g"] > 0 for x in r["l"]] == [True, True, True, False]
    assert "o inversor 1.4" in r["x0"] and "mediana dos outros 5 inversores" in r["x0"] and "Voltou às 15:00" in r["x0"]
    assert "o inversor 1.2" in r["x2"]
    assert [x[3] for x in r["xls"]] == ["Inversor 1.4", "Usina inteira", "Inversor 1.2", r["xls"][3][3]] and r["xls"][2][10] == "23057"


def test_a_usina_inteira_se_compara_com_a_irradiancia():
    d = mural(("Usina inteira", "Desligamento de usina", "2026-12-23 12:00", "2026-12-23 13:00", None))
    rot = """await ficha("thopen-pv", "Usina A"); abre(0); await espera(200); return aberto();"""
    r = sala(rot, pacote(), d, guardou(queda("2026-12-23", usina=(720, 780))))
    assert "irradiância da estação" in r and "do que o sol permitia" in r
    assert "Sem a irradiância desse dia para comparar." in sala(rot, pacote(), d, guardou(queda("2026-12-23", None, usina=(720, 780))))


def test_a_mesma_queda_nao_sai_duas_vezes():
    # o COS diz 10:20 e a curva, 10:00; o inversor cujas strings já são uma linha; e a cabine
    r = sala("""await ficha("thopen-pv", "Usina A"); return linhas().map(x => x.t);""",
             pacote([_ep("Inversor 1.3", f"ST {k:02d}", "2026-12-24 11:00", "2026-12-24 14:00") for k in range(1, 7)]),
             mural(("Inversor 1.2", "Desligamento de inversor", "2026-12-22 10:20", "2026-12-22 11:10", None), ("Cabine 1", "Desligamento de cabine", "2026-12-25 09:00", "2026-12-25 10:00", None)),
             guardou(queda("2026-12-22", zera={2: (600, 660)}), queda("2026-12-24", zera={3: (660, 840)}), queda("2026-12-25", zera={1: (540, 600), 2: (540, 600)}), queda("2026-12-26", zera={5: (300, 1140)})))
    assert len(r) == 4 and "Cabine 1" in r[1] and "Inv. 1.3" in r[2] and "Inversor 1.2" in r[3]
    assert r[0].startswith("26/12 ou antesInversor 1.5em 0 kW") and r[0].endswith("não voltou no dia")       # a queda de antes que ninguém registrou


def test_outra_parada_no_mesmo_dia_da_do_cos_aparece():
    r = sala("""await ficha("thopen-pv", "Usina A"); return linhas();""", pacote(), mural(("Inversor 1.2", "Desligamento de inversor", "2026-12-22 08:00", "2026-12-22 08:30", None)),
             guardou(queda("2026-12-22", zera={2: (840, 1140)})))
    assert len(r) == 2 and "14:00" in r[0]["t"] and "não voltou no dia" in r[0]["t"] and "08:00" in r[1]["t"] and r[1]["g"] > 0


def test_as_quedas_de_novembro_seguem_na_aba_quando_o_mes_vira():
    r = sala("""await ficha("thopen-pv", "Usina A"); await mes("2026-11"); return {l: linhas(), p: provas(), n: texto("corpo")};""",
             mural(("Inversor 1.2", "Desligamento de inversor", "2026-11-22 10:05", "2026-11-22 10:55", None), mes="2026-11", ate="2026-11-30"),
             {"/api/sala/provas?mes=2026-11": guardou(queda("2026-11-22", zera={2: (600, 660)}))["/api/sala/provas"], "/api/sala/provas": {"ok": True, "p": {}}})
    q = [x for x in r["l"] if "Inversor 1.2" in x["t"] and "22/11" in x["t"]]
    assert len(q) == 1 and q[0]["g"] > 0 and r["p"][-1].startswith("mes=2026-11&pid=101")


def test_as_plantas_irmas_da_2c_somam_as_quedas():
    outra = queda("2026-12-26", zera={3: (600, 660)})
    for i in outra["x"]["inv"]:
        i.update(id="9" + i["id"], nome=i["nome"].replace("1.", "2."))
    r = sala("""await ficha("thopen-pv", "Usina A"); return linhas().map(x => x.t);""", pacote(), guardou(queda("2026-12-26"), **{"777": [outra]}))
    assert len(r) == 1 and "Inversor 2.3" in r[0]


def test_o_mural_da_aba_usina_conta_as_mesmas_quedas():
    r = sala("""await ficha("thopen-pv", "Usina A", "us"); const o = {us: texto("corpo"), p: provas()}; clica('.aba[data-aba="oc"]', 0, "corpo"); await espera(230); o.n = linhas().length; o.p2 = provas(); return o;""",
             pacote(), guardou(queda("2026-12-26", zera={4: (840, 900)})))
    assert "1 no mês" in r["us"] and "Ontem14:00" in r["us"].replace(" ", "") and r["n"] == 1 and r["p2"] == r["p"] == ["mes=2026-12&pid=101"]


# ── a lista de todas as usinas ──
def test_a_lista_geral_pede_so_os_dias_a_vista():
    c = curvas(**{"1.2/3": (550, None)})
    r = sala("""await sair("oc"); return {p: provas(), l: acha(".fd[data-fd]", "corpo").map(x => [x.texto.replace(/\\s+/g, " ").trim(), curva(x)])};""",
             pacote([_ep("Inversor 1.2", "ST 03", "2026-12-20 09:10"), _ep("Inversor 1.1", "ST 01", "2026-12-20 11:00", pid="102", usina="Usina B")],
                    [_trk("TK 1", "2026-12-22 07:00", "2026-12-22 12:00", pid="301", usina="Usina C", fonte="apolo", cliente="Apolo")]), guardou(strings("2026-12-20", c)))
    assert len(r["p"]) == 1 and sorted(r["p"][0].split("&")) == ["desde=101|2026-12-20", "desde=102|2026-12-20", "dia=301|2026-12-22"]
    assert [n > 0 for _t, n in r["l"]] == [False, False, True]


def test_na_lista_geral_a_linha_sem_grafico_do_dia_procura_no_mes_antes_da_fonte():
    c = curvas(**{"1.2/3": (0, None)})
    r = sala("""ROTAS["/api/sala/provas"] = url => url.includes("mes=") ? %s : {ok: true, p: {"101": []}};
      await sair("oc"); const o = {n: PEDIDOS.length}; clica(".fd[data-fd]", 0, "corpo"); o.ja = aberto(); await espera(300); o.x = aberto(); o.novos = PEDIDOS.slice(o.n).map(p => p[1]); return o;"""
             % json.dumps(guardou(strings("2026-12-27", c))["/api/sala/provas"]), pacote([_ep("Inversor 1.2", "ST 03", "2026-12-10 09:10")]))
    assert "Abrindo o gráfico guardado" in r["ja"] and "O gráfico é de 27/12" in r["x"]
    assert any("mes=2026-12&pid=101" in u for u in r["novos"])


# ── sem o que mostrar ──
def test_com_a_rota_fora_a_tela_segue_e_nao_vira_laco_de_pedido():
    r = sala("""ROTAS["/api/sala/provas"] = null; await ficha("thopen-pv", "Usina A"); for (let i = 0; i < 5; i++) { desenhar(); await espera(180); } return {p: provas().length, l: linhas()};""",
             pacote([_ep("Inversor 1.2", "ST 03", "2026-12-20 09:10")]))
    assert r["p"] == 1 and r["l"][0]["m"] == "não consegui ler agora"


def test_sem_grafico_guardado_a_linha_abre_pela_fonte_como_antes():
    r = sala("""await ficha("thopen-pv", "Usina A"); abre(0); await espera(300); return PEDIDOS.filter(p => p[1].includes("/api/spv/usina/101")).length;""",
             pacote([_ep("Inversor 1.1", "PV7", "2026-12-20 09:10")]), {"/api/sala/provas": {"ok": True, "p": {"101": []}}})
    assert r >= 1


@pytest.mark.parametrize("x", [{"un": "A", "fim": [["Inversor 1.2", "ST 03"]]}, {"un": "A", "fim": [], "inv": {}}, {"fim": [], "inv": {"Inversor 1.2": {"r": None, "n": 0, "st": {"ST 03": [None] * 168}}}}])
def test_linha_sem_curva_nao_derruba_a_tela(x):
    r = sala("""await ficha("thopen-pv", "Usina A"); abre(0); await espera(200); return linhas().length;""",
             pacote([_ep("Inversor 1.2", "ST 03", "2026-12-20 09:10")]), guardou(linha("2026-12-20", "s", x)))
    assert r == 1


# ── hoje e amanhã a mesma queda sai igual ──
SEIS = {"inversores": [{"nome": f"Inversor 1.{k}", "id": k, "active_power": 50, "strings": []} for k in range(1, 7)]}


def em_partes(quem, *faixas, d=None):
    """A curva do dia (`d`, ou um dia limpo) com `quem` em zero em cada faixa (minutos do dia)."""
    d = d or dia_usina()
    for k in quem:
        for a, z in faixas:
            for b in range((a - 300) // 5, (z - 300) // 5):
                d["inv"][str(k)]["kw"][b] = 0.0
    return d


QUEDAS = {"um inversor": em_partes([4], (840, 900)), "dois juntos": em_partes([2, 3], (600, 660)), "a usina": em_partes(range(1, 7), (720, 780)),
          "duas vezes": em_partes([5], (600, 640), (840, 900)), "quatro vezes": em_partes(range(1, 7), (535, 540), (570, 575), (605, 610), (745, 805)),
          "não voltou": em_partes([1], (930, 1140))}


@pytest.mark.parametrize("qual", list(QUEDAS))
def test_a_queda_de_hoje_continua_a_mesma_linha_amanha(qual):
    d = QUEDAS[qual]
    rot = """await ficha("thopen-pv", "Usina A"); const lin1 = s => acha(s, "corpo").map(x => x.texto.replace(/\\s+/g, " ").trim()), o = {oc: lin1(".oc[data-pvq]"), g: acha(".oc[data-pvq]", "corpo").map(curva)};
      abre(0); await espera(200); o.x = aberto(); clica('.aba[data-aba="us"]', 0, "corpo"); await espera(200); o.us = lin1(".us-oc"); return o;"""
    vivos = {"inversores": [dict(i, active_power=0 if qual == "não voltou" and i["id"] == 1 else 50) for i in SEIS["inversores"]]}
    hoje = sala(rot, pacote(), {"/api/plant/101": vivos, "/api/etm/analise": {"rows": [{"plant_id": 101, "usina": "Usina A", "ultima_leitura": "2026-12-27 19:00", "c5": SOL}]},
                                "/api/sala/curva-dia": dict(d, ok=True, lido="19:00", inv=[dict(i, id=int(k)) for k, i in d["inv"].items()])}, agora="2026-12-27T19:20:00")
    amanha = sala(rot, pacote(), {"/api/plant/101": SEIS, "/api/sala/curva-dia": {"ok": True, "vazia": True, "motivo": "ainda não começou"}},
                  guardou(linha("2026-12-27", "q", P.quedas(d, SOL))), agora="2026-12-28T09:00:00")
    igual = lambda l: [x.replace("em aberto · em 0 kW", "em 0 kW · em aberto").replace("em aberto", "não voltou no dia").replace("Hoje", "Ontem") for x in l]                    # noqa: E731
    assert len(hoje["oc"]) >= 1 and min(hoje["g"]) >= 3
    frase = lambda t: (t[:t.index("06h")].rstrip("0123456789,."), t[t.index("06h"):])                                       # noqa: E731 — sem os números do eixo: a irradiância guardada é arredondada
    assert (igual(hoje["oc"]), hoje["g"], frase(hoje["x"]), igual(hoje["us"])) == (amanha["oc"], amanha["g"], frase(amanha["x"]), amanha["us"])


def test_quem_caiu_junto_nao_serve_de_referencia():
    """Tupi Paulista, 27/12/2026: os inversores 1.x caíram às 14:20 e os 2.x, às 14:55. Os "outros" dos 2.x já estavam em zero, e a linha
    tracejada descia antes da queda, como se a usina toda devesse estar parada."""
    d = em_partes([1, 2, 3], (840, 930))
    for k in "456":
        d["inv"][k]["kw"][(870 - 300) // 5:(920 - 300) // 5] = [0.0] * 10
    um = em_partes([1], (840, 1140))
    um["inv"]["4"]["kw"][(870 - 300) // 5:(920 - 300) // 5] = [0.0] * 10
    rot = """await ficha("thopen-pv", "Usina A"); const i = linhas().findIndex(x => x.t.includes("26/12 14:30")); abre(i); await espera(200); return aberto();"""
    r = sala(rot, pacote(), guardou(linha("2026-12-26", "q", P.quedas(d, SOL))))
    assert "média dos 3 inversores" in r and "irradiância da estação" in r and "do que o sol permitia" in r, r
    # sem a estação (a da Tupi estava em alarme), os outros enquanto geravam: a referência some naquela hora, e não desce a zero junto
    r = sala("""await ficha("thopen-pv", "Usina A"); const u = usinas()[0], x = USINA.quedasDe(u, null, [], "2026-12").find(x => x.t.includes("14:30")).pv; return {ref: x.ref, r: x.r};""",
             pacote(), guardou(linha("2026-12-26", "q", P.quedas(d, None))))
    assert r["ref"] == "mediana dos outros 3 inversores, enquanto geravam"
    assert r["r"][(850 - 300) // 5:(925 - 300) // 5] == [None] * 15 and r["r"][(835 - 300) // 5] > 0 and r["r"][(935 - 300) // 5] > 0
    assert "mediana dos outros 4 inversores" in sala(rot, pacote(), guardou(linha("2026-12-26", "q", P.quedas(um, SOL))))       # o que já estava parado sai
    # e os outros que param um pouco no meio da queda dele: some só naquele pedaço
    d = em_partes([1], (840, 1000))
    for k in "23456":
        d["inv"][k]["kw"][(900 - 300) // 5:(930 - 300) // 5] = [0.0] * 6
    r = sala("""await ficha("thopen-pv", "Usina A"); const u = usinas()[0], x = USINA.quedasDe(u, null, [], "2026-12").find(x => x.t.includes("14:00")).pv; return {ref: x.ref, r: x.r, area: PROVA.mini({qd: true, pv: x}).match(/<path d="([^"]*)" fill="var\\(--critico\\)"/)[1]};""",
             pacote(), guardou(linha("2026-12-26", "q", P.quedas(d, SOL))))
    assert r["area"].count("M") == r["area"].count("Z") == 2                      # o vermelho não atravessa o buraco em diagonal
    assert r["ref"] == "mediana dos outros 5 inversores, enquanto geravam" and r["r"][(905 - 300) // 5] is None and r["r"][(870 - 300) // 5] > 0 and r["r"][(935 - 300) // 5] > 0


def dia_q(dia, d, cos=False, sol=SOL):
    """O que o servidor guarda desse dia, se guardar; `cos` = o COS registrou desligamento nele (a 2ª passada da noite)."""
    x = P.quedas(d, sol, cos)
    return [linha(dia, "q", x)] if x else []


def ate_agora(d, m):
    for i in d["inv"].values():
        i["kw"] = [v if 300 + 5 * b < m else None for b, v in enumerate(i["kw"])]
    return {"/api/sala/curva-dia": dict(d, ok=True, dia="2026-12-28", lido=f"{(m - 1) // 60:02d}:{(m - 1) % 60:02d}", inv=[dict(i, id=int(k)) for k, i in d["inv"].items()])}


@pytest.mark.parametrize("hoje, volta", [(em_partes([1], (300, 1140)), "em aberto"), (em_partes([1], (300, 540)), "28/12 09:00")])
def test_a_queda_que_atravessa_a_noite_e_uma_linha_so(hoje, volta):
    """O inversor que parou ontem às 15:30 e amanheceu parado saía em duas linhas: a de ontem e o "sem gerar hoje"."""
    vivos = {"inversores": [dict(i, active_power=0 if i["id"] == 1 and volta == "em aberto" else 50) for i in SEIS["inversores"]]}
    r = sala("""await ficha("thopen-pv", "Usina A"); return linhas().map(x => x.t);""", pacote(), {"/api/plant/101": vivos}, ate_agora(hoje, 600),
             guardou(linha("2026-12-27", "q", P.quedas(QUEDAS["não voltou"], SOL))), agora="2026-12-28T10:02:00")
    assert len(r) == 1 and r[0].startswith("27/12 15:30Inversor 1.1em 0 kW") and r[0].endswith(volta), r


def test_a_queda_de_varios_dias_se_fecha_no_dia_em_que_voltou():
    dias = {"2026-12-24": em_partes([1], (930, 1140)), "2026-12-25": em_partes([1], (300, 1140)), "2026-12-26": em_partes([1], (300, 600)), "2026-12-20": em_partes([5], (930, 1140)), "2026-12-22": em_partes([5], (300, 600))}
    r = sala("""await ficha("thopen-pv", "Usina A"); return linhas().map(x => x.t);""", pacote(), {"/api/plant/101": SEIS}, guardou(*[x for d, c in dias.items() for x in dia_q(d, c)]))
    assert "24/12 15:30Inversor 1.1em 0 kW26/12 10:00" in r and len([x for x in r if "1.1" in x]) == 1, r
    assert "20/12 15:30Inversor 1.5em 0 kWnão voltou no dia" in r                  # o dia 21 não se guardou: não se sabe se voltou nele
    assert "22/12 ou antesInversor 1.5em 0 kW, já amanheceu parado10:00" in r


# ── a lista não perde nem repete parada (a revisão de 28/12) ──
TODOS, LISTA = range(1, 7), """await ficha("thopen-pv", "Usina A"); return linhas().map(x => x.t);"""
Q = lambda eq, ini, fim=None, os=None, que="inversor": (eq, "Desligamento de " + que, "2026-12-" + ini, fim and "2026-12-" + fim, os)      # noqa: E731


@pytest.mark.parametrize("d, cos, quer", [
    (em_partes([4], (480, 900), d=em_partes(TODOS, (480, 570))), Q("Usina inteira", "26 08:00", "26 09:30", que="usina"), ["26/12 08:00Inversor 1.4em 0 kW15:00"]),
    (em_partes([4], (480, 1140), d=em_partes(TODOS, (960, 980))), Q("Usina inteira", "26 16:00", "26 16:20", que="usina"), ["26/12 08:00Inversor 1.4em 0 kWnão voltou no dia"]),
    (em_partes([2], (480, 540), (660, 720), (840, 960)), Q("Inversor 1.2", "26 08:00", "26 09:00"), ["26/12 14:00Inversor 1.2em 0 kW16:00", "26/12 11:00Inversor 1.2em 0 kW12:00"]),
    (em_partes([2], (480, 510), (560, 900)), Q("Inversor 1.2", "26 08:00", "26 08:30"), ["26/12 09:20Inversor 1.2em 0 kW15:00"]),
    (em_partes([2], (660, 720)), Q("Inversor 1.2", "20 10:00", os="23057"), ["26/12 11:00Inversor 1.2em 0 kW12:00"]),                     # esquecida em aberto no COS
    (em_partes([2], (540, 720)), Q("Inversor 1.2", "26 10:30", "26 12:00", "23400"), [])], ids=["voltou depois da usina", "outra queda no fim do dia", "três paradas", "outra logo depois", "esquecida", "a mesma"])
def test_a_parada_que_o_cos_nao_cobre_segue_na_lista(d, cos, quer):
    """O COS com um desligamento perto dela levava a linha inteira: o histórico perdia justo a falha que ele não registrou."""
    r = sala(LISTA, pacote(), {"/api/plant/101": SEIS}, mural(cos), guardou(*dia_q("2026-12-26", d, True)))
    assert [x for x in r if "Desligamento" not in x] == quer and len(r) == len(quer) + 1, r
    if not quer:
        assert "0 kW desde 09:00" in r[0] and "OS 23400" in r[0]                    # a hora da curva fica na linha do COS


@pytest.mark.parametrize("hoje, fim", [(em_partes([1], (300, 540)), "28/12 09:00"), (em_partes([1], (300, 1140)), ", 0 kW hojeem aberto")])
def test_a_parada_de_dias_que_o_cos_nao_registrou_e_uma_linha_so(hoje, fim):
    dias = {"25": em_partes([1], (930, 1140)), "26": em_partes([1], (300, 1140)), "27": em_partes([1], (300, 1140))}
    vivos = {"inversores": [dict(i, active_power=0 if i["id"] == 1 and "aberto" in fim else 50) for i in SEIS["inversores"]]}
    r = sala(LISTA, pacote(), {"/api/plant/101": vivos}, ate_agora(hoje, 600), guardou(*[x for d, c in dias.items() for x in dia_q("2026-12-" + d, c)]), agora="2026-12-28T10:02:00")
    assert r == ["25/12 15:30Inversor 1.1em 0 kW" + fim]


def test_quem_ja_amanheceu_parado_fica_no_historico():
    """O inversor que não ligou de manhã, ou a usina toda em zero, aparecia no dia e sumia à meia-noite."""
    dias = guardou(*dia_q("2026-12-25", em_partes([3], (300, 540))), *dia_q("2026-12-26", em_partes(TODOS, (300, 1140))))
    rot = """await ficha("thopen-pv", "Usina A"); const l = linhas().map(x => x.t); abre(0); await espera(200); return {l, x: aberto()};"""
    d = dia_usina()
    curva = {"/api/sala/curva-dia": dict(d, ok=True, lido="16:00", inv=[dict(i, id=int(k), kwp=120) for k, i in d["inv"].items()])}
    r = sala(rot, pacote(), {"/api/plant/101": SEIS}, curva, dias)
    assert r["l"] == ["26/12 ou antesUsina inteiraem 0 kW, já amanheceu paradonão voltou no dia", "25/12 ou antesInversor 1.3em 0 kW, já amanheceu parado09:00"]
    assert "Já amanheceu assim: 0% do que o sol permitia." in r["x"] and "na altura da potência instalada" in r["x"], r["x"]
    # quem não gerou nada no dia não diz a altura da irradiância: sem a potência instalada não há com o que comparar, e a tela diz por quê
    r = sala(rot, pacote(), {"/api/plant/101": SEIS, "/api/sala/curva-dia": {"ok": True, "vazia": True, "motivo": "x"}}, dias)
    assert "Sem a potência instalada no cadastro para comparar com o sol do dia." in r["x"], r["x"]


def test_a_queda_do_cos_que_comeca_de_noite_mostra_o_dia_em_que_ela_apareceu():
    d = mural(Q("Usina inteira", "25 23:31", "26 08:09", que="usina"))
    r = sala("""await ficha("thopen-pv", "Usina A"); const l = linhas(); abre(0); await espera(200); return {l, x: aberto()};""", pacote(), {"/api/plant/101": SEIS}, d,
             guardou(*dia_q("2026-12-25", dia_usina(), True), *dia_q("2026-12-26", em_partes(TODOS, (300, 490)), True)))
    assert len(r["l"]) == 1 and r["l"][0]["g"] >= 3
    assert "O gráfico é de 26/12" in r["x"] and "Já amanheceu assim: 0% do que o" in r["x"] and "Voltou às 08:09" in r["x"]


def test_o_nome_do_cos_que_nao_casa_nao_ganha_a_curva_de_outro():
    r = sala("""await ficha("thopen-pv", "Usina A"); return linhas();""", pacote(), {"/api/plant/101": SEIS}, mural(Q("Inversor 2.9", "26 09:00", "26 10:00")), guardou(*dia_q("2026-12-26", em_partes([4], (570, 630)), True)))
    assert [(x["t"][:24], x["m"]) for x in r] == [("26/12 09:30Inversor 1.4e", ""), ("26/12 09:00Inversor 2.9D", "sem curva guardada")]


@pytest.mark.parametrize("ate, linhas", [(640, 1), (900, 2)])
def test_a_cabine_que_volta_aos_poucos_e_uma_linha(ate, linhas):
    """Cada inversor voltou numa hora, e a mesma cabine saía em quatro linhas, com o gráfico de um inversor só."""
    d = em_partes([1], (540, 600), d=em_partes([2], (540, 620), d=em_partes([3], (540, ate))))
    r = sala("""await ficha("thopen-pv", "Usina A"); const l = linhas().map(x => x.t); abre(l.findIndex(t => t.includes("Cabine 1"))); await espera(200); return {l, x: aberto()};""", pacote(), {"/api/plant/101": SEIS},
             mural(Q("Cabine 1", "26 09:00", "26 10:00", "23409", que="cabine")), guardou(*dia_q("2026-12-26", d, True)))
    assert len(r["l"]) == linhas and "média dos 3 inversores" in r["x"], r
    assert linhas == 1 or "26/12 09:00Inversor 1.3em 0 kW15:00" in r["l"]


def test_o_grupo_que_parou_junto_e_nao_voltou_junto():
    vivos = {"inversores": [dict(i, active_power=0 if i["id"] == 4 else 50) for i in SEIS["inversores"]]}
    etm = {"/api/etm/analise": {"rows": [{"plant_id": 101, "usina": "Usina A", "ultima_leitura": "2026-12-28 10:00", "c5": SOL}]}}
    r = sala(LISTA, pacote(), etm, {"/api/plant/101": vivos}, ate_agora(em_partes([4], (300, 1140), d=em_partes(TODOS, (300, 540))), 600), guardou(*dia_q("2026-12-27", em_partes(TODOS, (930, 1140)))), agora="2026-12-28T10:02:00")
    assert sorted(r) == ["27/12 15:305 inversoresem 0 kW28/12 09:00", "27/12 15:30Inversor 1.4em 0 kW, 0 kW hojeem aberto"], r
    # e quem voltou e caiu de novo: a de ontem fecha na 1ª volta, e as outras são de hoje
    r = sala(LISTA, pacote(), {"/api/plant/101": SEIS}, ate_agora(em_partes([1], (300, 480), (600, 660), (780, 840)), 900), guardou(*dia_q("2026-12-27", em_partes([1], (930, 1140)))), agora="2026-12-28T15:02:00")
    assert r == ["28/12 13:00Inversor 1.1em 0 kW14:00", "28/12 10:00Inversor 1.1em 0 kW11:00", "27/12 15:30Inversor 1.1em 0 kW28/12 08:00"], r


def test_dois_grupos_na_mesma_hora_abrem_um_de_cada_vez():
    d = em_partes([1, 2], (540, 600), d=em_partes([3, 4], (540, 700)))
    r = sala("""await ficha("thopen-pv", "Usina A"); const n = linhas().length; abre(0); await espera(200); return [n, acha(".ocx", "corpo").length];""", pacote(), {"/api/plant/101": SEIS}, guardou(*dia_q("2026-12-26", d)))
    assert r == [2, 1]


def test_as_strings_e_o_inversor_sao_a_mesma_falha_tambem_na_volta():
    """O inversor cujas strings caíram ontem e voltaram hoje às 09:00 ganhava outra linha, "Hoje 06:20 em 0 kW, voltou 09:00"."""
    eps = pacote([_ep("Inversor 1.1", f"PV{k}", "2026-12-27 12:00", "2026-12-28 09:00") for k in range(1, 8)])
    ontem, hoje = em_partes([1], (720, 1140)), em_partes([1], (300, 540))
    assert len(sala(LISTA, eps, {"/api/plant/101": SEIS}, ate_agora(hoje, 600), agora="2026-12-28T10:02:00")) == 1
    r = sala(LISTA, eps, {"/api/plant/101": SEIS, "/api/sala/curva-dia": {"ok": True, "vazia": True, "motivo": "x"}}, guardou(*dia_q("2026-12-27", ontem), *dia_q("2026-12-28", hoje)), agora="2026-12-29T09:00:00")
    assert len(r) == 1 and "7 strings" in r[0], r
    dois = pacote([_ep(f"Inversor 1.{i}", f"PV{k}", "2026-12-26 12:00", "2026-12-26 14:00") for i in (1, 2) for k in range(1, 8)])
    r = sala(LISTA, dois, {"/api/plant/101": SEIS}, guardou(*dia_q("2026-12-26", em_partes([1, 2], (720, 840)))))
    assert len(r) == 1 and "14 strings" in r[0], r


def test_a_queda_do_cos_que_atravessa_a_noite_nao_sai_de_novo_pela_curva():
    """O caso da Piracicaba I na volta: quem lê a linha sem OS abre outra."""
    r = sala(LISTA, pacote(), {"/api/plant/101": SEIS}, ate_agora(em_partes([1], (300, 540)), 600), mural(Q("Inversor 1.1", "26 10:00", os="23340"), ate="2026-12-27"),
             guardou(*dia_q("2026-12-26", em_partes([1], (600, 1140)), True), *dia_q("2026-12-27", em_partes([1], (300, 1140)), True)), agora="2026-12-28T10:02:00")
    assert len(r) == 1 and "voltou hoje às 09:00" in r[0] and "OS 23340" in r[0], r
    # o COS só registrou de manhã: uma linha, com a OS dele e a hora da curva
    dias = guardou(*dia_q("2026-12-25", em_partes([1], (930, 1140))), *dia_q("2026-12-26", em_partes([1], (300, 540)), True))
    for ivs in SEIS, {"inversores": SEIS["inversores"][1:]}:                        # e com a leitura de agora sem o inversor
        r = sala(LISTA, pacote(), {"/api/plant/101": ivs}, mural(Q("Inversor 1.1", "26 07:30", "26 09:00", "23400")), dias)
        assert len(r) == 1 and "0 kW desde 25/12 15:30" in r[0] and "OS 23400" in r[0], r


def test_a_hora_e_a_mesma_no_mural_na_aba_e_no_excel():
    """São Bento V, 27/12/2026: cinco paradas entre 08:55 e 13:25. O mural dizia 08:55 e a aba, 12:25: 4,5 h pareciam 1 h."""
    d = em_partes(TODOS, (535, 540), (570, 575), (605, 610), (745, 805), d=em_partes([3], (300, 480)))
    r = sala("""await ficha("thopen-pv", "Usina A"); const o = {l: linhas().map(x => x.t), x: planilhaOc(usinas()[0]).abas[0].linhas.map(x => x.slice(0, 5))}; clica('.aba[data-aba="us"]', 0, "corpo"); await espera(200);
      o.us = acha(".us-oc", "corpo").map(x => x.texto.replace(/\\s+/g, " ").trim()); return o;""", pacote(), {"/api/plant/101": SEIS}, guardou(*dia_q("2026-12-26", d)))
    assert r["l"] == ["26/12 08:55Usina inteira4 paradas em 0 kW13:25", "26/12 ou antesInversor 1.3em 0 kW, já amanheceu parado08:00"], r
    assert [x[:3] for x in r["x"]] == [["26/12/2026", "08:55", None], ["26/12/2026", None, "sim"]]
    assert r["us"][0].startswith("Ontem08:55Usina inteira") and r["us"][1].startswith("OntemInversor 1.3")


def test_o_inversor_cujas_strings_seguem_em_aberto_nao_ganha_outra_linha_por_amanhecer_parado():
    """Paranaíba, 27/12/2026: o inversor 1.4 parou às 12:00 com 22 strings. No dia seguinte a mesma falha sairia de novo, em "sem gerar hoje"."""
    r = sala("""await ficha("thopen-pv", "Usina A"); const o = {l: linhas().map(x => x.t)}; clica('.aba[data-aba="us"]', 0, "corpo"); await espera(200); o.us = acha(".us-oc", "corpo").map(x => x.texto); return o;""",
             pacote([_ep("Inversor 1.1", f"PV{k}", "2026-12-27 12:00") for k in range(1, 8)]),
             {"/api/plant/101": {"inversores": [dict(i, active_power=0 if i["id"] == 1 else 50) for i in SEIS["inversores"]]}}, ate_agora(em_partes([1], (300, 1140)), 600), agora="2026-12-28T10:02:00")
    assert len(r["l"]) == 1 and "7 strings sem corrente" in r["l"][0], r["l"]
    assert len(r["us"]) == 1 and "0 kW hoje, 7 strings sem corrente" in r["us"][0], r["us"]


# ── a leitura não perde gráfico nem diz o que a curva não mostra (a revisão de 28/12) ──
def test_a_planta_irma_com_ocorrencia_de_string_tambem_soma_as_quedas():
    """Ipixuna do Pará, três plantas numa linha: com uma string do mês em cada uma o pedido já levava as irmãs, e as quedas delas sumiam."""
    outra = queda("2026-12-26", zera={3: (600, 660)})
    for i in outra["x"]["inv"]:
        i.update(id="9" + i["id"], nome=i["nome"].replace("1.", "2."))
    r = sala(LISTA, pacote([_ep("Inversor 2.1", "ST 03", "2026-12-20 09:10", "2026-12-20 12:00", pid="777")]), guardou(queda("2026-12-26"), **{"777": [outra]}))
    assert len(r) == 2 and "Inversor 2.3" in r[0], r


def em_janeiro(roteiro, pac, dia, *linhas, **rotas):
    """A tela em 05/01, com o gráfico guardado em dezembro: o mês de janeiro da usina vem sem ele."""
    prov = """ROTAS["/api/sala/provas"] = url => ({ok: true, p: {"101": decodeURIComponent(url).includes(%s) ? %s : []}});""" % (json.dumps(dia), json.dumps(list(linhas)))
    return sala(prov + roteiro, pac, rotas, agora="2027-01-05T10:02:00")


@pytest.mark.parametrize("onde", ["ficha", "geral"])
def test_a_parada_que_vem_do_mes_passado_tem_o_grafico_do_dia_em_que_parou(onde):
    """O motor guarda no dia da queda, e a ficha só pedia o mês dela. O tracker chega com o começo no dia 1º e a data real à parte."""
    rot = {"ficha": """await ficha("thopen-pv", "Usina A"); await espera(500); const o = {g: linhas()[0].g, p: provas()}; abre(0); await espera(200); o.x = aberto(); return o;""",
           "geral": """await sair("oc"); await espera(300); const o = {g: curva(acha(".fd[data-fd]", "corpo")[0]), p: provas()}; clica(".fd[data-fd]", 0, "corpo"); await espera(200); o.x = aberto(); return o;"""}[onde]
    c = curvas(**{"1.2/3": (550, None)})
    r = em_janeiro(rot, pacote([_ep("Inversor 1.2", "ST 03", "2027-01-01 06:30", ult="2027-01-04")], mes="2027-01"), "desde=101|2026-12-28", strings("2026-12-28", c),
                   **{"/api/sala/idade": {"ok": True, "strings": {"Usina A|Inversor 1.2|ST 03": {"d0": "2026-12-28", "inicio": "2026-12-28 09:10", "antes": False}}}})
    assert r["g"] >= 3 and "Até as 09:10, fazia" in r["x"], r
    assert r["p"] == (["mes=2027-01&pid=101"] if onde == "ficha" else []) + ["desde=101|2026-12-28"]
    t = {f"TRK{k}": tracker() for k in range(1, 9)} | {"TRK1": tracker(600)}
    r = em_janeiro(rot, pacote(trk=[_trk("TRK1", "2027-01-01 06:30", desde="2026-12-28 10:00", visto_ate="2027-01-04")], mes="2027-01"), "desde=101|2026-12-28",
                   linha("2026-12-28", "t", P.trackers(t, {"TRK1": ["10:00"]}), ""))
    assert r["g"] >= 3 and "O gráfico é de 28/12, o dia em que ela parou." in r["x"] and "até as 10:00" in r["x"], r


def test_na_lista_geral_a_que_vem_de_antes_do_motor_tem_o_primeiro_dia_guardado():
    """Parada desde outubro, com o gráfico do 1º dia em que o motor rodou: a ficha mostrava, e a lista de todas as usinas, "sem curva guardada"."""
    r = sala("""ROTAS["/api/sala/provas"] = url => ({ok: true, p: {"101": decodeURIComponent(url).includes("desde=101|2026-10-02") ? %s : []}});
      await sair("oc"); await espera(300); const o = {g: curva(acha(".fd[data-fd]", "corpo")[0]), p: provas()}; clica(".fd[data-fd]", 0, "corpo"); await espera(200); o.x = aberto(); return o;"""
             % json.dumps([strings("2026-12-27", curvas(**{"1.2/3": (0, None)}))]), pacote([_ep("Inversor 1.2", "ST 03", "2026-12-01 06:30")]),
             {"/api/sala/idade": {"ok": True, "strings": {"Usina A|Inversor 1.2|ST 03": {"d0": "2026-10-02", "inicio": "2026-10-02 09:00", "antes": False}}}})
    assert r["g"] >= 3 and r["p"] == ["desde=101|2026-10-02"] and "O gráfico é de 27/12, o primeiro dia guardado desta ocorrência." in r["x"], r


def test_a_que_voltou_nao_fica_com_o_grafico_da_queda_seguinte():
    """A volta sem hora é a do dia em que ela já foi vista viva: a string caiu de novo nesse dia, e a linha velha mostrava a queda nova."""
    r = sala("""await ficha("thopen-pv", "Usina A"); return linhas();""", pacote([_ep("Inversor 1.2", "ST 03", "2026-12-10 09:10", "2026-12-27"), _ep("Inversor 1.2", "ST 03", "2026-12-27 13:00")]),
             guardou(strings("2026-12-27", curvas(**{"1.2/3": (780, None)}))))
    assert [(x["t"][:5], x["g"] > 0) for x in r] == [("27/12", True), ("10/12", False)]


def test_a_queda_que_atravessa_o_mes_e_uma_linha_so():
    dias = {"2026-12-31": em_partes([1], (930, 1140)), "2027-01-01": em_partes([1], (300, 1140)), "2027-01-02": em_partes([1], (300, 600))}
    jan, dez = ([x for d, c in dias.items() if d[:7] == m for x in dia_q(d, c)] for m in ("2027-01", "2026-12"))
    r = sala("""ROTAS["/api/sala/provas"] = url => ({ok: true, p: {"101": url.includes("mes=2027-01") ? %s : url.includes("mes=2026-12") ? %s : []}});
      await ficha("thopen-pv", "Usina A"); await espera(500); const o = {jan: linhas()}; await mes("2026-12"); o.dez = linhas(); return o;""" % (json.dumps(jan), json.dumps(dez)),
             pacote(mes="2027-01"), pacote(), {"/api/plant/101": SEIS}, agora="2027-01-05T10:02:00")
    assert [x["t"] for x in r["jan"]] == ["31/12 15:30Inversor 1.1em 0 kW02/01 10:00"] and r["jan"][0]["g"] >= 3, r
    assert [x["t"] for x in r["dez"]] == ["31/12 15:30Inversor 1.1em 0 kWnão voltou no dia"], r


@pytest.mark.parametrize("falta, diz", [("provas", "os gráficos e as quedas guardadas"), ("mural", "os desligamentos do COS")])
def test_a_leitura_que_falhou_se_diz(falta, diz):
    """Com a rota fora, "3 ocorrências · 1 em aberto" virava "1 ocorrência · 1 em aberto", sem uma palavra, na tela e no Excel."""
    rot = """await ficha("thopen-pv", "Usina A"); return {l: linhas(), n: acha(".fres", "corpo")[0].texto, x: planilhaOc(usinas()[0]).abas[0].linhas};"""
    eps, m = pacote([_ep("Inversor 1.2", "ST 03", "2026-12-20 09:10")]), mural(Q("Inversor 1.1", "22 10:05"))
    bom = sala(rot, eps, m, guardou(queda("2026-12-24", zera={3: (600, 660)})))
    assert "não consegui ler" not in bom["n"] and len(bom["x"]) == 3 and bom["l"][2]["m"] == "sem curva guardada"
    r = sala(rot, eps, *([m, {"/api/sala/provas": {"ok": True, "p": {}, "falhou": ["101"]}}] if falta == "provas" else [guardou(queda("2026-12-24", zera={3: (600, 660)})), {"/api/painel/falhas/mural": None}]))
    assert "não consegui ler " + diz + " agora" in r["n"], r["n"]
    assert diz in r["x"][0][0] and r["x"][0][1:] == [None] * 11 and len(r["x"]) == 3
    assert falta == "mural" or r["l"][-1]["m"] == "não consegui ler agora"


@pytest.mark.parametrize("volta, quem, fim", [("2026-12-09 16:15", "a string 3 do Inversor 1.1", "Voltou às 12:30"), ("", "a string 5 do Inversor 1.2", "")])
def test_a_linha_de_dois_inversores_conta_a_historia_do_que_ela_desenha(volta, quem, fim):
    """Crateús, 09/12/2026: a curva era a do 1º inversor e a hora da volta, a do 2º: "Depois, 47%. Voltou às 16:15"."""
    c = curvas(**{"1.1/3": (525, 750), "1.2/5": (530, 975 if volta else None)})
    r = sala("""await ficha("thopen-pv", "Usina A"); const n = linhas().length; abre(0); await espera(200); return [n, aberto()];""",
             pacote([_ep("Inversor 1.1", "ST 03", "2026-12-09 08:45", "2026-12-09 12:30"), _ep("Inversor 1.2", "ST 05", "2026-12-09 08:50", volta)]), guardou(strings("2026-12-09", c)))
    assert r[0] == 1 and quem in r[1] and "Depois, 0%." in r[1] and "Mais 1 inversor nesta ocorrência." in r[1], r
    assert fim in r[1] if fim else "Voltou" not in r[1]


def preso(de, ang, ate=None):
    """Um tracker que para em `ang` às `de` (minutos do dia) e volta a andar às `ate`."""
    s = tracker()
    for p in s:
        m = int(p["x"][11:13]) * 60 + int(p["x"][14:16])
        if m >= de and (ate is None or m < ate):
            p["y"] = ang
    return s


def frase_dos_trackers(paradas, **curva):
    c = {f"TRK{k}": tracker() for k in range(1, 9)} | curva
    x = P.trackers(c, {t: [ini[11:]] for t, ini, _f in paradas})
    return sala("""await ficha("thopen-pv", "Usina A"); const n = linhas().length, p = PROVA.de(feedTodas(feedDados())[0].o); abre(0); await espera(200); return {n, x: aberto(), area: (PROVA.mini(feedTodas(feedDados())[0].o).match(/<path d="([^"]*)" fill="var\\(--critico\\)"/) || [])[1]};""",
                pacote(trk=[_trk(t, ini, f) for t, ini, f in paradas]), guardou(linha("2026-12-05", "t", x, "")))


@pytest.mark.parametrize("sem_curva, diz", [(["TRK9"], "Mais 1 tracker nesta ocorrência."), (["TRK9", "TRK10"], "Mais 2 trackers nesta ocorrência.")])
def test_o_tracker_sem_curva_conta_no_singular(sem_curva, diz):
    """Altair 5 e Piracicaba I, 28/12/2026: a tela dizia "Mais 1 trackers"."""
    x = frase_dos_trackers([(t, "2026-12-05 10:30", "2026-12-05 18:00") for t in ["TRK1", *sem_curva]], TRK1=preso(630, 31))["x"]
    assert diz in x, x


def test_varios_trackers_nao_viram_a_media_dos_angulos():
    """Assis 3, 01/12/2026: um parou em 31° e o outro em 0°, e a tela dizia "Parou em 16° e ficou até 41° fora"."""
    r = frase_dos_trackers([("TRK1", "2026-12-05 10:30", "2026-12-05 18:00"), ("TRK2", "2026-12-05 10:30", "2026-12-05 18:00")], TRK1=preso(630, 31), TRK2=preso(630, 0))
    assert r["n"] == 1 and "Pararam entre 0° e 31°; o TRK2 ficou até 55° fora." in r["x"], r["x"]
    r = frase_dos_trackers([("TRK1", "2026-12-05 10:30", "2026-12-05 18:00"), ("TRK2", "2026-12-05 10:30", "2026-12-05 18:00")], TRK1=preso(630, -16, 760), TRK2=preso(630, -16))
    assert "Pararam em -16°; o TRK2 ficou até 71° fora. 1 deles voltou a andar às 12:40." in r["x"], r["x"]
    r = frase_dos_trackers([("TRK1", "2026-12-05 10:30", "2026-12-05 18:00"), ("TRK2", "2026-12-05 10:30", "2026-12-05 18:00")], TRK1=preso(630, -16, 760), TRK2=preso(630, 10, 780))
    assert "Pararam entre -16° e 10° e todos voltaram a andar até as 14:" in r["x"], r["x"]


def test_o_tracker_que_voltou_a_andar_nao_diz_que_ficou_parado():
    """Altair 4, 27/12/2026: o TRK76 parou às 09:10, andou às 09:23 e acompanhou os outros até a noite; a tela dizia que ficou até 22° fora."""
    r = frase_dos_trackers([("TRK1", "2026-12-05 09:10", "")], TRK1=preso(550, -31, 690))
    assert "Parou em -31° e ficou assim até as 11:30, quando voltou a andar." in r["x"] and "fora" not in r["x"], r["x"]
    fim = max(float(x.split()[0]) for x in r["area"].replace("Z", "").replace("M", "L").split("L") if x)
    assert fim < 170 * (690 - 360) / 720 + 3                                    # o vermelho para onde ele voltou


def nas_horas(*trechos):
    """Um tracker que gira com os outros, menos nos `trechos` (de, até, ângulo) em que fica preso."""
    s = tracker()
    for p in s:
        m = int(p["x"][11:13]) * 60 + int(p["x"][14:16])
        p["y"] = next((ang for de, ate, ang in trechos if de <= m < ate), p["y"])
    return s


def test_o_tracker_que_anda_e_trava_de_novo_diz_as_duas_paradas():
    """Sarandi, 27/12/2026: em 4° a manhã toda, foi a 31° às 13:30 e lá ficou; a tela dizia só que "voltou a andar às 13:30"."""
    def um(*trechos, ini="2026-12-05 09:00", fim=""):
        return frase_dos_trackers([("TRK1", ini, fim)], TRK1=nas_horas(*trechos))["x"]
    x = um((540, 810, -28), (810, 1200, 31))
    assert "Parou em -28°, andou às 13:30 e parou de novo em 31°: até" in x and "voltou a andar" not in x, x
    # de antes do motor: neste dia ele girou com os outros até as 14:30, e a tela dizia "já amanheceu parado"
    x = um((870, 1200, 28), ini="2026-12-03 14:00")
    assert "Andou com os outros até as 14:30 e parou em 28°: até 26° fora." in x and "amanheceu" not in x, x
    # de manhã ele ia 8° atrás dos outros, mas ia (Araçoiaba 1, 27/12/2026)
    x = um(*((m, m + 5, round(-55 + (m - 420) * 55 / 300) + 8) for m in range(420, 600, 5)), (870, 1200, 28), ini="2026-12-03 14:00")
    assert "Andou com os outros até as 14:30 e parou em 28°" in x and "amanheceu" not in x, x
    x = um(ini="2026-12-03 14:00")
    assert "Neste dia ele andou com os outros." in x and "amanheceu" not in x and "Parou" not in x, x
    # sair da posição da noite não é voltar a andar (Mandaguaçu, 27/12/2026: de 87° a -42° às 06:20, e o dia todo em -42°)
    x = um((300, 380, 87), (380, 1200, -42), ini="2026-12-03 14:00")
    assert "Já amanheceu parado.Parou em -42° e ficou até" in x and "andar" not in x, x


def test_os_que_andaram_no_dia_nao_entram_na_conta_dos_parados():
    par = [(t, "2026-12-03 14:00", "") for t in ("TRK1", "TRK2", "TRK3")]
    x = frase_dos_trackers(par, TRK1=nas_horas((300, 1200, 0)), TRK2=nas_horas((300, 1200, 30)), TRK3=nas_horas())["x"]
    assert "Pararam entre 0° e 30°; o TRK2 ficou até" in x and "O TRK3 andou com os outros neste dia." in x, x
    x = frase_dos_trackers(par[:2], TRK1=nas_horas(), TRK2=nas_horas())["x"]
    assert "Neste dia eles andaram com os outros." in x and "amanhec" not in x, x


def test_os_quadros_tem_mostrar_mais_e_abrem_a_os():
    """Barretos 2, dezembro/2026: "99 ocorrências", 50 quadros e nenhum botão; e a etiqueta da OS não abria nada."""
    muitos = pacote(trk=[_trk(f"T{d}-{h}", f"2026-12-{d:02d} {h:02d}:00", f"2026-12-{d:02d} {h:02d}:30", kwh=1) for d in range(1, 13) for h in (7, 9, 11, 13, 15)])
    for abre_ in ("""await ficha("thopen-pv", "Usina A");""", """await sair("oc");"""):
        r = sala(abre_ + """const vis = SEL.u ? '[data-pvvis="quadros"]' : '[data-ffb="vis"][data-v="quadros"]', q = () => [acha(".pvp", "corpo").length, tem("[data-fdmais]")], o = {}; clica(vis, 0, "corpo"); await espera(100); o.q = q();
          clica("[data-fdos]", 1, "corpo"); o.os = tem(".ocard"); clica("[data-fdos]", 1, "corpo"); o.fecha = tem(".ocard"); clica("[data-fdmais]", 0, "corpo"); o.mais = q(); return o;""", muitos)
        assert r == {"q": [50, 1], "os": 1, "fecha": 0, "mais": [60, 0]}, abre_


def test_com_o_cursor_no_filtro_o_grafico_entra_quando_chega():
    """Quem digita o nome da usina traz linhas novas, e elas seguiam em "…" enquanto o cursor não saísse do campo."""
    c = strings("2026-12-20", curvas(**{"1.2/3": (550, None)}))
    r = sala("""ROTAS["/api/sala/provas"] = () => new Promise(ok => setTimeout(() => ok({ok: true, p: {"101": [%s]}}), 300)); await sair("oc"); const l = () => acha(".fd[data-fd]", "corpo").map(x => [curva(x), semCurva(x)]), o = {antes: l()};
      document.activeElement = {tagName: "INPUT", id: "", value: "Usina A", dataset: {ff: "u"}, selectionStart: 7, closest: () => true, matches: () => true}; await espera(700); o.depois = l(); return o;""" % json.dumps(c),
             pacote([_ep("Inversor 1.2", "ST 03", "2026-12-20 09:10")]))
    assert r["antes"] == [[0, "…"]] and r["depois"][0][0] >= 3, r


def test_o_numero_da_aba_conta_as_quedas_em_aberto():
    r = sala("""await ficha("thopen-pv", "Usina A", "str"); await espera(300); const n = () => acha('.aba[data-aba="oc"]', "corpo")[0].texto, o = [n()]; clica('.aba[data-aba="oc"]', 0, "corpo"); await espera(230); return o.concat(n(), acha(".fres", "corpo")[0].texto);""",
             pacote([_ep("Inversor 1.2", "ST 03", "2026-12-20 09:10", "2026-12-20 12:00")]), mural(Q("Inversor 1.1", "22 10:05"), Q("Inversor 1.2", "23 10:05", "23 11:00")))
    assert r[:2] == ["Ocorrências1"] * 2 and "3 ocorrências · 1 em aberto" in r[2], r


def test_ver_cada_string_vale_so_para_a_linha_aberta():
    """Ligado numa linha, o mouse parado sobre as outras voltava a ler a fonte."""
    c = strings("2026-12-20", curvas(**{"1.2/3": (550, None), "1.1/4": (700, None)}))
    pac, prov = pacote([_ep("Inversor 1.2", "ST 03", "2026-12-20 09:10"), _ep("Inversor 1.1", "ST 04", "2026-12-20 11:40")]), guardou(c)
    r = sala("""await ficha("thopen-pv", "Usina A"); const o = []; abre(0); clica("[data-pvdet]", 0, "corpo"); o.push(PROVA.estado.det); abre(1); o.push(PROVA.estado.det); clica("[data-pvdet]", 0, "corpo");
      await sair("oc"); clica(".fd[data-fd]", 0, "corpo"); o.push(PROVA.estado.det); return o;""", pac, prov)
    assert r == [True, False, False]


def test_quem_ja_amanheceu_parado_nao_tem_hora_no_grafico():
    """O gráfico marcava em vermelho o primeiro sol, "05:55", e dizia "antes das 05:55 já gerava só 0%: não começou nessa hora"."""
    r = sala("""await ficha("thopen-pv", "Usina A"); const o = []; for (const i of [0, 1]) { abre(i); await espera(150); o.push(aberto(), acha(".ocx", "corpo")[0].querySelectorAll("line").filter(l => /critico/.test(l.atrib.stroke)).length); abre(i); } return o;""",
             pacote(), {"/api/plant/101": SEIS}, mural(Q("Inversor 1.2", "25 21:40", "26 09:00", "23400")), guardou(*dia_q("2026-12-26", em_partes([1], (300, 660), d=em_partes([2], (300, 540))), True)))
    assert r[1] == r[3] == 0 and "05:" not in r[0].split("18h")[1] and "Já amanheceu assim: 0% do que os outros inversores faziam.Voltou às 11:00" in r[0], r
    assert "O gráfico é de 26/12" in r[2] and "Já amanheceu assim: 0% do que os outros inversores faziam.Voltou às 09:00" in r[2], r
