# -*- coding: utf-8 -*-
"""Strings em furto na Sala de controle e a Sal Energia fora dela (Levi, 10/12/2026).

"Na sala de controle, nos cards de usina, gostaria que ao clicar com o botão direito em cima da string, ficasse com uma
borda tracejada em laranja. E aí vai ser para contar as strings em furto, tá certo? Que aí eu vou ter uma noção desse
acompanhamento desses furtos." e "Pode remover as usinas da Sal Energia da sala de controle".

O furto é uma MARCA do analista (não muda a conta de strings fora nem a trava): fica no estado compartilhado, com quem
marcou e quando, e a visão geral soma por usina. A Sal Energia sai só da Sala: o Tempo real e a coleta seguem com ela."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import app
import sala_controle as S

TPL = (Path(__file__).resolve().parent.parent / "plataforma" / "templates" / "sala_controle.html").read_text(encoding="utf-8")


def _bloco(ini, fim):
    i = TPL.index(ini)
    return TPL[i:TPL.index(fim, i) + len(fim)]


def _node(js):
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    p = subprocess.run([node, "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


# ── a marca de furto: a regra pura ───────────────────────────────────────────────────────────────────────────────────
def test_marcar_guarda_quem_e_quando_e_desmarcar_tira():
    est = {}
    S.furto_marcar(est, "33", "195", ["Ipv6", "Ipv8"], True, quem="Analista", quando="2026-12-10T13:00:00",
                   usina="Usina  de Teste", fonte="thopen-pv", inversor="Inversor 2.13")
    assert sorted(est) == ["33|195|Ipv6", "33|195|Ipv8"]
    assert est["33|195|Ipv6"] == {"usina": "Usina de Teste", "fonte": "thopen-pv", "inversor": "Inversor 2.13",
                                  "string": "Ipv6", "por": "Analista", "em": "2026-12-10T13:00:00"}
    # marcar de novo não troca a data nem quem marcou: o acompanhamento conta desde a 1ª marca
    S.furto_marcar(est, "33", "195", ["Ipv6"], True, quem="Outra pessoa", quando="2026-12-11T08:00:00")
    assert (est["33|195|Ipv6"]["por"], est["33|195|Ipv6"]["em"]) == ("Analista", "2026-12-10T13:00:00")
    S.furto_marcar(est, "33", "195", ["Ipv6"], False, quem="Outra pessoa", quando="2026-12-11T08:01:00")
    assert sorted(est) == ["33|195|Ipv8"]


def test_chave_com_barra_ou_vazia_nao_entra():
    est = {}
    with pytest.raises(ValueError):
        S.furto_marcar(est, "33", "", ["Ipv6"], True, quem="x", quando="2026-12-10T13:00:00")
    with pytest.raises(ValueError):
        S.furto_marcar(est, "33", "195", ["Ipv6|x"], True, quem="x", quando="2026-12-10T13:00:00")
    with pytest.raises(ValueError):
        S.furto_marcar(est, "33", "195", [], True, quem="x", quando="2026-12-10T13:00:00")
    assert est == {}


# ── a rota ───────────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def cli(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "STATE_PATH", str(tmp_path / "ufv_state.json"))
    monkeypatch.setattr(app, "_FURTO_LOG", str(tmp_path / "logs" / "strings_furto.log"))
    app.app.config["TESTING"] = True
    with app.app.test_client() as c:
        yield c


def test_a_rota_grava_no_estado_e_o_estado_devolve(cli, tmp_path):
    corpo = {"plant_id": "33", "inv_id": "195", "string": "Ipv6", "furto": True, "usina": "Usina de Teste",
             "fonte": "thopen-pv", "inversor": "Inversor 2.13", "origem": "sala-de-controle"}
    r = cli.post("/api/state/string-furto", json=corpo)
    assert r.status_code == 200 and r.get_json() == {"ok": True, "furto": 1}
    st = cli.get("/api/state").get_json()
    assert list(st["strings_furto"]) == ["33|195|Ipv6"]
    assert st["strings_furto"]["33|195|Ipv6"]["usina"] == "Usina de Teste"
    # a trava e o acompanhamento não mudam: o furto é só a marca
    assert st["strings_trancadas"] == [] and st["tracking"] == {}
    assert "marcou furto  33|195|Ipv6  Usina de Teste · Inversor 2.13" in (tmp_path / "logs" / "strings_furto.log").read_text(encoding="utf-8")
    r = cli.post("/api/state/string-furto", json=dict(corpo, furto=False))
    assert r.get_json() == {"ok": True, "furto": 0}
    assert cli.get("/api/state").get_json()["strings_furto"] == {}


def test_a_tela_nao_recebe_quem_marcou_e_a_sala_le_pela_rota_leve(cli, tmp_path):
    cli.post("/api/state/string-furto", json={"plant_id": "33", "inv_id": "195", "string": "Ipv6", "furto": True,
                                             "usina": "Usina de Teste", "fonte": "thopen-pv", "inversor": "Inversor 2.13"})
    guardado = json.loads((tmp_path / "ufv_state.json").read_text(encoding="utf-8"))["strings_furto"]["33|195|Ipv6"]
    assert guardado["por"] == "senha compartilhada" and len(guardado["em"]) == 19      # quem e quando ficam no estado
    leve = cli.get("/api/state/string-furto").get_json()
    assert list(leve) == ["furto"] and leve["furto"] == cli.get("/api/state").get_json()["strings_furto"]
    assert leve["furto"]["33|195|Ipv6"] == {"usina": "Usina de Teste", "fonte": "thopen-pv", "inversor": "Inversor 2.13",
                                            "string": "Ipv6", "em": guardado["em"]}
    # a Sala lê a rota leve a cada volta (o /api/state inteiro tinha 516 KB em produção em 10/12/2026)
    assert 'pega("/api/state/string-furto", 20000).catch(() => null)' in TPL and "if (fur && fur.furto) FURTO = fur.furto;" in TPL


def test_a_rota_recusa_o_pedido_sem_a_string(cli):
    assert cli.post("/api/state/string-furto", json={"plant_id": "33", "inv_id": "195"}).status_code == 400
    assert cli.get("/api/state").get_json()["strings_furto"] == {}


def test_o_gestor_e_a_chave_de_leitura_nao_marcam_furto():
    import leitura_nexus
    assert not leitura_nexus.permitido_gestor("POST", "/api/state/string-furto")
    assert not leitura_nexus.permitido("POST", "/api/state/string-furto")
    assert leitura_nexus.permitido_gestor("GET", "/api/state/string-furto")          # ver a marca, o gestor vê


# ── a tela ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_borda_tracejada_laranja_e_o_botao_direito_na_string():
    assert ".st.furto{outline:2px dashed var(--severo)" in TPL
    botao = _bloco('document.addEventListener("contextmenu"', "desenhar(); });")
    assert '.st[data-st]' in botao and "/api/state/string-furto" in botao
    # a string vem antes da linha do inversor: o botão direito na string marca o furto, não separa o inversor para a OS
    assert botao.index(".st[data-st]") < botao.index(".il[data-inv]")
    assert '<i class="st furto"></i>' in TPL          # a legenda diz o que é
    # o chip marcado ganha a classe, e a conta aparece na linha do inversor e na visão geral (fechada, com o total)
    # a chave leva a planta do inversor (`pidInv`): a Ipixuna do Pará junta três plantas da 2C, e o mesmo id se repete nelas
    assert '${FURTO[furtoChave(pidInv(u, i), i.id, s[0])] ? " furto" : ""}" data-st=' in TPL
    assert 'data-rec="furto"' in TPL and "${furtoSec()}" in TPL


def test_o_botao_direito_marca_desmarca_e_volta_atras_se_o_servidor_recusar():
    js = r"""
let H; const document = {addEventListener: (t, f) => { H = f; }};
let PODE = true, SEL = {u: "Altair"}, ABA = "str", FURTO = {}, N = 0, FALHA = false;
const MARC = new Set(), MARCT = new Set(), MARCB = new Set(), T = [], P = [];
const usinas = () => [{u: "Altair", g: "thopen-pv", pid: 33}];
const D = {drill: {Altair: {inv: [{n: "Inversor 2.13", id: 195}, {n: "Inversor 9.9", id: null}]}}};
const desenhar = () => { N++; }, toast = m => T.push(m), isoDe = () => "2026-12-10";
const grava = (url, corpo) => { P.push([url, corpo]); return FALHA ? Promise.reject(new Error("recusado")) : Promise.resolve({ok: true}); };
const furtoChave = (pid, inv, s) => pid + "|" + inv + "|" + s;
""" + re.search(r"const pidInv = .*;", TPL).group(0) + "\n" + _bloco('document.addEventListener("contextmenu"', "desenhar(); });") + r"""
const ev = (sel, ds) => { const e = {n: 0, target: {closest: s => s === sel ? {dataset: ds} : null}, preventDefault: () => { e.n++; }}; return e; };
const vez = () => new Promise(r => setTimeout(r, 0));
(async () => { const o = {};
  const e1 = ev(".st[data-st]", {st: "Ipv6", sinv: "Inversor 2.13"}); H(e1); await vez();
  o.marcou = Object.keys(FURTO); o.marca = FURTO["33|195|Ipv6"]; o.post = P[0]; o.semMenu = e1.n; o.naoSeparou = [...MARC]; o.aviso = T[0];
  H(ev(".st[data-st]", {st: "Ipv6", sinv: "Inversor 2.13"})); await vez();
  o.desmarcou = Object.keys(FURTO); o.post2 = P[1][1].furto; o.aviso2 = T[1];
  FALHA = true; H(ev(".st[data-st]", {st: "Ipv8", sinv: "Inversor 2.13"})); o.naHora = Object.keys(FURTO); await vez();
  o.voltou = Object.keys(FURTO); o.avisoFalha = T[T.length - 1];
  const antes = P.length; H(ev(".st[data-st]", {st: "Ipv1", sinv: "Inversor 9.9"})); o.semId = [P.length - antes, T[T.length - 1]];
  H(ev(".il[data-inv]", {inv: "Inversor 2.13"})); o.linha = [...MARC];
  PODE = false; const e5 = ev(".st[data-st]", {st: "Ipv6", sinv: "Inversor 2.13"}); H(e5); o.soLe = [e5.n, P.length - antes];
  console.log(JSON.stringify(o)); })();
"""
    o = _node(js)
    assert o["marcou"] == ["33|195|Ipv6"] and o["semMenu"] == 1 and o["naoSeparou"] == []
    assert {k: o["marca"][k] for k in ("usina", "fonte", "inversor", "string")} == {
        "usina": "Altair", "fonte": "thopen-pv", "inversor": "Inversor 2.13", "string": "Ipv6"}
    assert o["post"] == ["/api/state/string-furto", {"plant_id": "33", "inv_id": "195", "string": "Ipv6", "furto": True, "usina": "Altair",
                                                    "fonte": "thopen-pv", "inversor": "Inversor 2.13", "origem": "sala-de-controle"}]
    assert o["aviso"] == "String 6 do Inversor 2.13: marcada como furto"
    assert o["desmarcou"] == [] and o["post2"] is False and o["aviso2"] == "String 6 do Inversor 2.13: marca de furto retirada"
    # o servidor recusou: a marca aparece na hora e volta atrás, com o motivo
    assert o["naHora"] == ["33|195|Ipv8"] and o["voltou"] == [] and o["avisoFalha"].endswith("recusado")
    # inversor que a fonte não identifica não grava; o resto da linha segue separando o inversor para a OS; quem só lê não marca
    assert o["semId"][0] == 0 and "não foi gravada" in o["semId"][1]
    assert o["linha"] == ["Inversor 2.13"] and o["soLe"] == [0, 0]


def test_o_script_da_sala_passa_na_sintaxe_do_node(tmp_path):
    import re
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    app.app.config["TESTING"] = True
    with app.app.test_client() as c:
        html = c.get("/painel/sala-de-controle").get_data(as_text=True)
    blocos = [m.group(1) for m in re.finditer(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", html, re.S) if m.group(1).strip()]
    assert blocos
    for i, js in enumerate(blocos):
        f = tmp_path / f"sala_{i}.js"
        f.write_text(js, encoding="utf-8")
        p = subprocess.run([node, "--check", str(f)], capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert p.returncode == 0, p.stderr[:600]


def test_o_resumo_soma_por_usina_e_respeita_a_fonte_escolhida():
    furto = {
        "33|195|Ipv6": {"usina": "Altair", "fonte": "thopen-pv", "inversor": "Inversor 2.13", "string": "Ipv6", "em": "2026-12-10T13:00:00"},
        "33|195|Ipv10": {"usina": "Altair", "fonte": "thopen-pv", "inversor": "Inversor 2.13", "string": "Ipv10", "em": "2026-12-08T09:00:00"},
        "33|201|Ipv2": {"usina": "Altair", "fonte": "thopen-pv", "inversor": "Inversor 2.2", "string": "Ipv2", "em": "2026-12-09T09:00:00"},
        "CPP100|7|S3": {"usina": "CPP100", "fonte": "athon", "inversor": "Inversor 7.1", "string": "S3", "em": "2026-12-10T10:00:00"}}
    js = (_bloco("const natural = ", "{numeric: true});") + "\n"
          + _bloco("const furtoChave = ", "\n// fim das strings em furto")
          + f"\nconst F = {json.dumps(furto)};"
          + "\nconsole.log(JSON.stringify({todas: furtoResumo(F, null), athon: furtoResumo(F, 'athon'), vazio: furtoResumo({}, null),"
            " chave: furtoChave(33, 195, 'Ipv6')}));")
    r = _node(js)
    assert r["chave"] == "33|195|Ipv6"
    assert r["todas"]["n"] == 4
    assert [(u["usina"], u["fonte"], u["n"]) for u in r["todas"]["usinas"]] == [("Altair", "thopen-pv", 3), ("CPP100", "athon", 1)]
    altair = r["todas"]["usinas"][0]
    assert altair["desde"] == "2026-12-08T09:00:00"
    # o inversor e as strings em ordem natural (2.2 antes de 2.13; 6 antes de 10), só com o número da string
    assert [(i["inversor"], i["strings"]) for i in altair["inv"]] == [("Inversor 2.2", ["2"]), ("Inversor 2.13", ["6", "10"])]
    assert r["athon"]["n"] == 1 and r["vazio"] == {"n": 0, "usinas": []}


# ── a Sal Energia fora da Sala ───────────────────────────────────────────────────────────────────────────────────────
def test_a_sal_energia_nao_entra_na_sala_e_as_outras_do_scada_seguem():
    js = ("const NOME = {greenyellow: 'GreenYellow', salenergia: 'Sal Energia', apolo: 'Apolo'};\n"
          + _bloco("const FORA_DA_SALA = ", "!FORA_DA_SALA.has(id);")
          + "\nconsole.log(JSON.stringify(['salenergia', 'greenyellow', 'apolo', 'desconhecida'].map(naSala)));")
    assert _node(js) == [False, True, True, False]
    # a lista de fontes da tela passa por ela, e as linhas do pacote de falhas do cliente também saem
    assert ".filter(g => naSala(g.id))" in TPL
    assert "FORA_DA_SALA.has(CLI[x.cliente])" in TPL


def test_a_sal_energia_segue_no_tempo_real():
    import scadagridco
    assert "salenergia" in scadagridco.FONTES           # só a Sala a esconde; a fonte e as rotas dela ficam
