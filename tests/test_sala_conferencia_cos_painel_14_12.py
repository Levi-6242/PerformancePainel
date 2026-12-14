# -*- coding: utf-8 -*-
"""A aba "COS × fonte" da Sala de controle: o que bate e o que não bate, na frota inteira (Levi, 14/12/2026).

Com o print do inversor 4.2 da Guatambu 4 ("Não consegui ler a curva: API PV: ReadTimeout [...]; COS: o logger não tem
um inversor com o nome deste"), e depois de ouvir que a curva só vai à API PV no inversor em que as strings do logger
não batem com as da fonte: "Faz uma tela só para acompanhar o que tá batendo, o que não tá batendo. E aí direcionar
melhor, sabe? Porque se for por aí, é tudo às escuras. Todo dia eu vou achar uns 10 que não estão batendo, até ficar
tudo certo."

Lido nesse dia (só leitura; o logger às 16:11, a tabela da API PV das 15:12): dos 13 inversores da Guatambu 4, o 4.1, o
4.2 e o 4.4 divergem em 6, 6 e 4 strings (a numeração do logger não é a da API PV), o 4.7, o 4.10, o 4.11 e o 4.12 em
uma só, e o INV05 do logger não traz as strings. O servidor só guardava as datas (`ok_em`, `zer_em`, `falhou_em`): não
dava para saber QUAIS strings, nem com qual inversor do logger, nem quem ficou sem par.

O que roda de verdade aqui:
- o servidor guarda o que a tela viu de cada par (o inversor do logger, as strings que não batem, a pista do de-para) e
  o resumo da usina (quem ficou sem par), SEM mexer na regra da prova, e devolve tudo numa leitura (`?painel=1`);
- na tela (no node): o `confereCos` diz quais strings não batem; o `vistoCos` monta o que vai ao servidor; o
  `cosPainelModelo` conta a frota por situação.
"""
import json
import os
import shutil
import subprocess

import pytest

import app
import sala_cos

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SALA = open(os.path.join(RAIZ, "plataforma", "templates", "sala_controle.html"), encoding="utf-8").read()
NODE = shutil.which("node")
sem_node = pytest.mark.skipif(not NODE, reason="node não instalado")
PID = 18747511          # a Guatambu 4 na API PV
T1, T2, T3 = "2026-12-14T14:30:00", "2026-12-14T15:32:00", "2026-12-14T21:00:00"

# o inversor 4.2 como a tela o viu em 14/12: 6 de 13 strings não batem com as do INV02 do logger
VISTO_42 = {"ch": "4.2", "n": "inversor 4.2", "log": "INV02", "ok": False, "comp": 13, "bate": 7, "zer": 0,
            "motivo": "6 de 13 strings não batem", "idade_s": 1200, "cand": [],
            "dif": [["1", 2.77, 0], ["3", 2.87, 0], ["6", 2.54, 0], ["7", 2.68, 0], ["13", 0, 1.21], ["18", 0, 1.13]]}
VISTO_49 = {"ch": "4.9", "n": "inversor 4.9", "log": "INV09", "ok": True, "comp": 16, "bate": 16, "zer": 0,
            "motivo": "", "idade_s": 1200, "dif": [], "cand": []}
VISTO_45 = {"ch": "4.5", "n": "inversor 4.5", "log": "INV05", "ok": None, "comp": 0, "bate": 0, "zer": 0,
            "motivo": "o logger não trouxe as strings deste inversor", "idade_s": 1200, "dif": [], "cand": []}
RESUMO = {"usina": "Guatambu 4", "fonte": "Thopen · API PV", "idade_s": 1200, "inversores": 13,
          "sem_par": [{"n": "Inversor 9.9", "cand": ["INV77"]}], "sobra": ["INV77"]}


@pytest.fixture
def conf(tmp_path):
    return sala_cos.Conferencias(str(tmp_path / "c.json"), os.replace)


@pytest.fixture
def sala(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "_SALA_COS_CONF", sala_cos.Conferencias(str(tmp_path / "conf.json"), os.replace))
    app.app.config["TESTING"] = True
    with app.app.test_client() as c:
        yield c


def _par(painel, ch):
    return next(p for p in painel[0]["pares"] if p["ch"] == ch)


# ── o servidor guarda o que a tela viu ────────────────────────────────────────────────────────────────────────────
def test_o_detalhe_da_comparacao_fica_guardado_e_sai_no_painel(conf):
    conf.gravar(PID, [{"ch": "4.2", "ok": False, "comp": 13, "motivo": "6 de 13 strings não batem"},
                      {"ch": "4.9", "ok": True, "comp": 16}], T2, visto=[VISTO_42, VISTO_49, VISTO_45], resumo=RESUMO)
    p = conf.painel()
    assert [u["plant_id"] for u in p] == [str(PID)]
    assert (p[0]["usina"], p[0]["fonte"], p[0]["inversores"], p[0]["em"]) == ("Guatambu 4", "Thopen · API PV", 13, T2)
    assert p[0]["sem_par"] == [{"n": "Inversor 9.9", "cand": ["INV77"]}] and p[0]["sobra"] == ["INV77"]
    a = _par(p, "4.2")
    assert (a["estado"], a["n"], a["log"]) == ("contradita", "inversor 4.2", "INV02")
    assert a["ult"]["em"] == T2 and a["ult"]["ok"] is False and (a["ult"]["comp"], a["ult"]["bate"]) == (13, 7)
    assert a["ult"]["dif"][0] == ["1", 2.77, 0.0] and len(a["ult"]["dif"]) == 6 and a["ult"]["idade_s"] == 1200
    assert _par(p, "4.9")["estado"] == "inversor" and _par(p, "4.9")["ult"]["ok"] is True
    b = _par(p, "4.5")                       # o que não concluiu não vira comparação: fica o motivo
    assert b["estado"] == "" and "ult" not in b and b["inc"] == {"em": T2, "motivo": VISTO_45["motivo"]}


def test_o_visto_nao_mexe_na_regra_da_prova(conf):
    """Só os `pares` (o conclusivo que a tela filtrou, como sempre) mudam a prova: o `visto` é o retrato."""
    assert conf.gravar(PID, [], T2, visto=[VISTO_42, VISTO_49], resumo=RESUMO) == 0
    assert conf.ler(PID)["4.2"].get("falhou_em") is None and conf.ler(PID)["4.9"].get("ok_em") is None
    assert conf.estados() == {str(PID): {"4.2": "", "4.9": ""}}          # o resumo da usina não vira "usina" aqui


def test_a_inconclusiva_de_noite_nao_apaga_a_ultima_comparacao(conf):
    conf.gravar(PID, [{"ch": "4.2", "ok": False, "comp": 13, "motivo": "x"}], T2, visto=[VISTO_42])
    noite = dict(VISTO_42, ok=None, comp=13, bate=13, motivo="sem corrente numa das leituras (de noite não dá para conferir)", dif=[])
    conf.gravar(PID, [], T3, visto=[noite])
    a = _par(conf.painel(), "4.2")
    assert a["ult"]["em"] == T2 and len(a["ult"]["dif"]) == 6 and a["inc"]["em"] == T3
    conf.gravar(PID, [], "2026-12-15T10:00:00", visto=[dict(VISTO_42, ok=True, bate=13, dif=[], motivo="")])
    a = _par(conf.painel(), "4.2")                                        # a conclusiva seguinte toma o lugar
    assert a["ult"]["ok"] is True and "inc" not in a


def test_desde_quando_nao_bate(conf):
    """`falhou_em` é a ÚLTIMA vez que não bateu; a tela de acompanhamento precisa de desde quando."""
    conf.gravar(PID, [{"ch": "4.2", "ok": False, "comp": 13, "motivo": "x"}], T1)
    conf.gravar(PID, [{"ch": "4.2", "ok": False, "comp": 13, "motivo": "x"}], T2)
    e = conf.ler(PID)["4.2"]
    assert (e["falha_desde"], e["falhou_em"]) == (T1, T2)
    conf.gravar(PID, [{"ch": "4.2", "ok": True, "comp": 13}], T3)          # bateu: a próxima falha começa de novo
    conf.gravar(PID, [{"ch": "4.2", "ok": False, "comp": 13, "motivo": "x"}], "2026-12-15T10:00:00")
    assert conf.ler(PID)["4.2"]["falha_desde"] == "2026-12-15T10:00:00"


def test_o_que_vem_torto_nao_entra(conf):
    conf.gravar(PID, [], T2, visto=[{"ch": "4.2", "n": "x" * 300, "log": 7, "ok": False, "comp": 13, "bate": "a",
                                     "dif": [["1", "muito", 0], "torto", ["2", 1, 2, 3]] + [[str(i), 0, 1] for i in range(90)],
                                     "cand": ["INV01"] * 40}, "torto", {"sem": "chave"}],
                resumo={"usina": "G", "sem_par": "torto", "sobra": [1, {"a": 1}] + ["I"] * 500})
    a = _par(conf.painel(), "4.2")
    assert len(a["n"]) == 80 and a["log"] == "7" and a["ult"]["bate"] == 0
    assert a["ult"]["dif"][0] == ["1", None, 0.0] and len(a["ult"]["dif"]) == sala_cos.DIF_MAX
    assert len(a["ult"]["cand"]) == sala_cos.CAND_MAX
    u = conf.painel()[0]
    assert u["sem_par"] == [] and len(u["sobra"]) == sala_cos.NOMES_MAX


def test_a_rota_guarda_e_devolve_o_painel(sala):
    r = sala.post("/api/sala/cos/conferencia", json={"plant_id": PID, "pares": [
        {"ch": "4.2", "ok": False, "comp": 13, "motivo": "6 de 13 strings não batem"}], "visto": [VISTO_42], "resumo": RESUMO})
    assert r.status_code == 200 and r.get_json()["mudou"] == 1
    j = sala.get("/api/sala/cos/conferencia?painel=1").get_json()
    assert j["ok"] is True and j["usinas"][0]["usina"] == "Guatambu 4"
    assert _par(j["usinas"], "4.2")["ult"]["dif"][4] == ["13", 0.0, 1.21]
    # a leitura de sempre da usina segue como era (a curva e a reserva leem daqui)
    assert sala.get(f"/api/sala/cos/conferencia?plant_id={PID}").get_json()["conferencia"]["4.2"]["falhou_em"]
    assert sala.post("/api/sala/cos/conferencia", json={"plant_id": PID, "pares": [], "visto": {}}).status_code == 400
    assert sala.post("/api/sala/cos/conferencia", json={"plant_id": PID, "pares": [], "resumo": []}).status_code == 400


# ── a tela (o JS de verdade, no node) ─────────────────────────────────────────────────────────────────────────────
def _trecho(ini, fim):
    a = SALA.index(ini)
    return SALA[a:SALA.index(fim, a)]


def _node(script, tmp_path):
    arq = tmp_path / "t.js"
    arq.write_text(script, encoding="utf-8")
    r = subprocess.run([NODE, str(arq)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


# a Guatambu 4 em pequeno: o 4.1 bate com o INV01 e tem uma string parada igual (numeração); o 4.2 não bate com o INV02 e
# tem o desenho do INV03 (a string 3 parada nas duas); o 4.4 não tem inversor de mesmo nome; o INV09 sobra no logger
INV = [{"n": "Inversor 4.1", "s": [["Ipv1", 8.1, "ativa"], ["Ipv2", 0, "sem_corrente"], ["Ipv3", 8.0, "ativa"], ["Ipv4", 8.2, "ativa"], ["Ipv5", 8.3, "ativa"]]},
       {"n": "inversor 4.2", "s": [["Ipv1", 8.1, "ativa"], ["Ipv2", 8.2, "ativa"], ["Ipv3", 0, "sem_corrente"], ["Ipv4", 8.2, "ativa"], ["Ipv5", 8.3, "ativa"]]},
       {"n": "inversor 4.4", "s": [["Ipv1", 8.1, "ativa"], ["Ipv2", 8.2, "ativa"], ["Ipv3", 8.0, "ativa"], ["Ipv4", 8.2, "ativa"]]}]
LOGGER = [{"id": "GUUSD:1", "nome": "INV01", "ch": "4.1", "ss": [[1, 8.0], [2, 0], [3, 8.1], [4, 8.0], [5, 8.2]]},
          {"id": "GUUSD:2", "nome": "INV02", "ch": "4.2", "ss": [[1, 0], [2, 8.0], [3, 8.1], [4, 8.0], [5, 8.2]]},
          {"id": "GUUSD:3", "nome": "INV03", "ch": "4.3", "ss": [[1, 8.0], [2, 8.1], [3, 0], [4, 8.0], [5, 8.2]]},
          {"id": "GUUSD:9", "nome": "INV09", "ch": "4.9", "ss": [[1, 8.0], [2, 8.1], [3, 8.2], [4, 8.0]]}]


def _visto(tmp_path, idade=600, cos=None, logs=None, hora=12):
    js = (_trecho("const chaveInv = n =>", "const chaveCos = ") + _trecho("const COS_VIVA_A = 1;", "function invsCos(u, nomes)")
          + _trecho("function paresCos(u, dr) {", "\n}\n") + "\n}\n" + _trecho("const cosVelho = u =>", "// O RETRATO DE CADA COMPARAÇÃO")
          + _trecho("function vistoCos(u, dr, idadeS) {", "\n}\n") + "\n}\n")
    return _node("const natural = (a, b) => String(a).localeCompare(String(b), 'pt-BR', {numeric: true}), NOME = {g: 'Thopen · API PV'};\n"
                 "const COS = %s, cosDe = () => %s, HORA_DO_TESTE = %d;\n"
                 "const invsCos = () => %s;\n%s\nconsole.log(JSON.stringify(vistoCos({u: 'Guatambu 4', g: 'g'}, {inv: %s}, %d)));"
                 % (json.dumps(cos or {"usinas": []}), json.dumps(logs or [{"fonte": "SCADA Grid", "fresca": True, "minutos_atras": 0}]), hora,
                    json.dumps(LOGGER), js.replace("const HORA = () => new Date().getHours();", "const HORA = () => HORA_DO_TESTE;"), json.dumps(INV), idade), tmp_path)


@sem_node
def test_a_tela_diz_quais_strings_nao_batem_e_a_pista_do_de_para(tmp_path):
    v = _visto(tmp_path)
    a, b = v["visto"]
    assert (a["ch"], a["n"], a["log"], a["ok"], a["zer"], a["dif"], a["cand"]) == ("4.1", "Inversor 4.1", "INV01", True, 1, [], [])
    assert (b["ch"], b["log"], b["ok"], b["comp"], b["bate"]) == ("4.2", "INV02", False, 5, 3)
    assert b["dif"] == [["1", 8.1, 0], ["3", 0, 8.1]]                    # [a string, a corrente na fonte, a do logger]
    assert b["cand"] == ["INV03"]                # o do logger com a MESMA string parada: pista, nunca a ligação
    assert b["idade_s"] == 600
    r = v["resumo"]
    assert (r["usina"], r["fonte"], r["inversores"], r["sobra"]) == ("Guatambu 4", "Thopen · API PV", 3, ["INV03", "INV09"])
    assert r["sem_par"] == [{"n": "inversor 4.4", "cand": []}]            # todas com corrente não apontam inversor nenhum


@sem_node
def test_o_logger_sem_leitura_nova_nao_vira_nao_bate(tmp_path):
    """14/12/2026, 16:41: a API da Ronda COS parou de responder ao Andamento (a lista veio `velha`), e com o COS de pé 10
    dos 156 loggers estavam sem leitura nova, um há 90 min. A corrente velha do logger contra a fonte de agora dá "não
    bate" em string que parou ou voltou no meio: o retrato sai sem veredito e sem pista, com o motivo."""
    v = _visto(tmp_path, logs=[{"fonte": "SCADA Grid", "fresca": False, "minutos_atras": 90}])
    assert [(x["ch"], x["ok"], x["comp"], x["dif"], x["cand"]) for x in v["visto"]] == [("4.1", None, 0, [], []), ("4.2", None, 0, [], [])]
    assert {x["motivo"] for x in v["visto"]} == {"o logger do COS está sem leitura nova (a última tem 90 min)"}
    assert v["resumo"]["sem_par"] == [{"n": "inversor 4.4", "cand": []}] and v["resumo"]["sobra"] == ["INV03", "INV09"]   # quem não tem par segue dito
    v = _visto(tmp_path, cos={"usinas": [], "velha": True, "erro_da_ultima": "a API da Ronda COS não respondeu ao Andamento"})
    assert {x["motivo"] for x in v["visto"]} == {"o COS está sem leitura nova (a API da Ronda COS não respondeu ao Andamento)"}
    assert all(x["ok"] is None for x in v["visto"])
    v = _visto(tmp_path, logs=[{"fonte": "SunOP", "fresca": False, "minutos_atras": 90}, {"fonte": "SCADA Grid", "fresca": True}])
    assert [x["ok"] for x in v["visto"]] == [True, False]                 # só o logger do SCADA da Grid conta: é dele a leitura


@sem_node
def test_fora_das_9h_as_16h_e_com_a_fonte_velha_nao_ha_veredito(tmp_path):
    """14/12/2026, 17:32: a São Bento do Una (PE, sol se pondo) "não bateu" em 9 dos 10 inversores, com a fonte lida 17 min
    antes a 1,0 a 1,4 A e o logger de agora a 0,0 a 0,1 A. É o sol caindo entre as duas leituras, não de-para."""
    for hora in (8, 16, 17):
        v = _visto(tmp_path, hora=hora)
        assert all(x["ok"] is None and x["dif"] == [] for x in v["visto"]), hora
        assert {x["motivo"] for x in v["visto"]} == {"fora das 9h às 16h: com o sol baixo a comparação não conclui"}
    assert [x["ok"] for x in _visto(tmp_path, hora=9)["visto"]] == [True, False] == [x["ok"] for x in _visto(tmp_path, hora=15)["visto"]]
    v = _visto(tmp_path, idade=1500)
    assert {x["motivo"] for x in v["visto"]} == {"a fonte está sem leitura nova (a última tem 25 min)"} and all(x["ok"] is None for x in v["visto"])
    assert [x["ok"] for x in _visto(tmp_path, idade=1200)["visto"]] == [True, False]
    env = _trecho("function enviaConfCos(u, dr) {", "\n}\n")               # a usina aberta segue a mesma regra de quem guarda
    assert "const pares = cosSemVeredito(u, idade) ? [] : paresConclusivos(u, dr, est), v = vistoCos(u, dr, idade);" in env
    var = _trecho("async function conferirPendentes(tudo) {", "\n}\n")     # e o botão da aba não roda fora da janela
    assert 'else if (h < 9 || h >= 16) { VARRE.erro = "só das 9h às 16h: com o sol baixo a comparação não conclui"; pintaVarre(); return; }' in var


@sem_node
def test_com_pouca_luz_a_comparacao_nao_diz_que_bate(tmp_path):
    """14/12/2026, 17:22, a primeira conferência da frota pela aba: a Guatambu 4 a 0,6 A por string. Abaixo de 1 A toda
    discordância é fraca e sai da conta, então só sobrava o que concordava: os oito inversores que tinham discordado com
    sol "bateram" (4 a 14 strings), o que apagaria a discordância guardada. A concordância fraca também fica fora."""
    js = _trecho("const COS_VIVA_A = 1;", "function invsCos(u, nomes)")
    fraco = {"iv": {"n": "inversor 4.2", "s": [["Ipv%d" % n, a, "ativa" if a else "sem_corrente"] for n, a in ((1, 0.62), (2, 0.51), (3, 0), (4, 0.61), (5, 0.53), (6, 0.77))]},
             "s": {"ss": [[1, 0], [2, 0.6], [3, 0.55], [4, 0.6], [5, 0.5], [6, 0.7]]}}          # a 1 e a 3 trocadas, tudo abaixo de 1 A
    sol = {"iv": {"n": "inversor 4.2", "s": [["Ipv%d" % n, a, "ativa" if a else "sem_corrente"] for n, a in ((1, 8.1), (2, 8.2), (3, 0), (4, 8.0), (5, 8.3), (6, 8.1))]},
           "s": {"ss": [[1, 0], [2, 8.0], [3, 8.1], [4, 8.0], [5, 8.2], [6, 8.0]]}}             # o mesmo desenho, com sol
    limiar = {"iv": {"n": "inversor 4.2", "s": [["Ipv%d" % n, a, "ativa"] for n, a in ((1, 1.2), (2, 0.9), (3, 0.8), (4, 1.1), (5, 0.7), (6, 1.0))]},
              "s": {"ss": [[1, 0.9], [2, 1.3], [3, 0.7], [4, 0.9], [5, 1.0], [6, 0.8]]}}        # basta um dos lados a 1 A: a 3 fica fora
    a, b, c = _node(js + "console.log(JSON.stringify(" + json.dumps([fraco, sol, limiar]) + ".map(confereCos)));", tmp_path)
    assert a["ok"] is False and not a.get("discorda") and a["motivo"] == "pouca corrente para conferir (as strings estão abaixo de 1 A)"
    assert b["discorda"] is True and b["dif"] == [["1", 8.1, 0], ["3", 0, 8.1]]
    assert (c["ok"], c["comp"], c["bate"]) == (True, 5, 5)


MODELO_JS = """
const natural = (a, b) => String(a).localeCompare(String(b), 'pt-BR', {numeric: true});
const chaveInv = n => { const m = /(\\d+)\\s*\\.\\s*(\\d+)\\s*$/.exec(String(n || "")); return m ? (+m[1]) + "." + (+m[2]) : null; };
const rotN = n => n;
%s
console.log(JSON.stringify(cosPainelModelo(%s, %s)));
"""


@sem_node
def test_o_modelo_conta_a_frota_por_situacao(tmp_path):
    guard = [{"plant_id": "1", "usina": "Guatambu 4", "em": T2, "idade_s": 1200, "inversores": 6,
              "sem_par": [{"n": "inversor 4.6", "cand": []}], "sobra": ["INV77"],
              "pares": [{"ch": "4.2", "estado": "contradita", "n": "inversor 4.2", "log": "INV02", "falhou_em": T2, "falha_desde": T1,
                         "ult": {"em": T2, "ok": False, "comp": 13, "bate": 7, "dif": [["1", 2.77, 0]], "cand": ["INV03"]}},
                        {"ch": "4.3", "estado": "numeracao", "n": "inversor 4.3", "log": "INV03", "zer_em": T1},
                        {"ch": "4.9", "estado": "inversor", "n": "inversor 4.9", "log": "INV09", "ok_em": T1},
                        {"ch": "4.5", "estado": "", "n": "inversor 4.5", "log": "INV05", "inc": {"em": T2, "motivo": "o logger não trouxe as strings deste inversor"}},
                        {"ch": "4.10", "estado": "", "n": "inversor 4.10", "log": "INV10", "inc": {"em": T2, "motivo": "poucas strings para comparar"}}]},
             {"plant_id": "9", "usina": "Saiu do Tempo real", "pares": [{"ch": "1.1", "estado": "contradita"}]}]
    us = [{"u": "Guatambu 4", "g": "g", "pid": 1}, {"u": "Nunca vista", "g": "g", "pid": 2}]
    m = _node(MODELO_JS % (_trecho("function cosPainelModelo(us, guard) {", "\n}\n") + "\n}", json.dumps(us), json.dumps(guard)), tmp_path)
    assert m["tot"] == {"usinas": 2, "inv": 6, "nao": 1, "num": 1, "inv_ok": 1, "spar": 1, "sstr": 1, "nunca": 1, "vistas": 1}
    g = m["linhas"][0]                           # a que tem o que não bate vem primeiro
    assert g["u"]["u"] == "Guatambu 4" and g["n"] == {"nao": 1, "num": 1, "inv_ok": 1, "spar": 1, "sstr": 1, "nunca": 1}
    assert [i["sit"] for i in g["invs"]] == ["nao", "spar", "nunca", "sstr", "inv_ok", "num"]      # o que pede ação primeiro
    assert g["invs"][0]["n"] == "inversor 4.2" and g["invs"][0]["desde"] == T1 and g["sobra"] == ["INV77"]
    assert m["linhas"][1]["u"]["u"] == "Nunca vista" and m["linhas"][1]["invs"] == [] and m["linhas"][1]["em"] == ""


@sem_node
def test_a_lista_do_logger_que_nao_veio_nao_vira_sem_inversor_com_este_nome(tmp_path):
    """O texto do print do Levi ("COS: o logger não tem um inversor com o nome deste") com o INV02 existindo: logo depois
    de um reinício o Nexus responde 503 na /cos/inversores ("o Andamento ainda não tem leitura deste cliente", visto às
    16:52 de 14/12). Sem a lista não há par, e a tela culpava o nome."""
    js = (_trecho("const CONFG = {};", "\nasync function curvaCos(") + "\n"
          + _trecho("async function curvaCos(u, dr, invNome, dia) {", "\n}\n") + "\n}\n")
    stubs = """
let COS = {usinas: []}, COSI = {erro: "o Andamento ainda não tem leitura deste cliente"}, LISTA = false;
const lerCos = async () => {}, lerCosInv = async () => { if (LISTA) COSI = {cartoes: []}; };
const cosDe = u => [{fonte: "SCADA Grid"}], chaveInv = n => "4.2", paresCos = () => null, confereCos = () => ({}), pega = async () => ({conferencia: {}});
"""
    corpo = """
(async () => { const a = await curvaCos({u: "Guatambu 4", g: "thopen-pv", pid: 1}, {inv: []}, "inversor 4.2", "2026-12-14");
  LISTA = true; const b = await curvaCos({u: "Guatambu 4", g: "thopen-pv", pid: 1}, {inv: []}, "inversor 4.2", "2026-12-14");
  console.log(JSON.stringify([a.porque, b.porque])); })();
"""
    a, b = _node(stubs + js + corpo, tmp_path)
    assert a == "COS: a lista de inversores do logger não respondeu agora (o Andamento ainda não tem leitura deste cliente)"
    assert b == "COS: o logger não tem um inversor com o nome deste"          # com a lista lida e sem par, o texto de sempre


def test_a_sala_traz_a_aba_e_o_pedido_do_painel():
    for x in ('data-vg="cos"', "/api/sala/cos/conferencia?painel=1", "function cosPainelHtml(", "data-cpvarrer", "data-cpq"):
        assert x in SALA, x
