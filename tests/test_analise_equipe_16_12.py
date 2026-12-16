# -*- coding: utf-8 -*-
"""Análise das usinas: o que a Performance pediu em 16/12/2026 (Levi, conversando com a Gabriela).

1. "Na observação de inversores, o pessoal não está conseguindo salvar o comentário. Então o pessoal digita, dá um Enter e
   não salva". O porquê: desde 25/11 a tela chamava `EU.grava(...)` como função, e o `gcEu.grava` é só o sim/não de quem
   pode gravar (app.py `_eu_para_a_tela`): toda observação (e o "Ocultar usina") quebrava antes de sair do navegador, com
   o aviso lá no topo da página. E o texto em edição sumia quando a energia ou o gêmeo chegavam (a tela se redesenha).
2. "Na parte de ofensores [...] a pessoa pode ser capaz de incluir ofensores [...] acaba não entrando no cálculo, mas pelo
   menos fica no histórico de ofensores ali daquele mês [...] cada coisa adicionada dentro daquele mês vai ficar naquele
   mês": `analise_ofensores` no estado, por usina e mês, com o comentário e quem incluiu.
3. "Os mesmos comentários que estão lá na sala de controle também tem que aparecer na análise das usinas dentro da usina
   [...] depois dos gráficos de dia. E pode ser recolhível também": /api/analise/comentarios lê o mesmo `comments_thread`.
4. O filtro de supervisor de campo e gestor de contrato: a visão inicial leva o `uid` (o usina_id do Nexus) de cada usina,
   e a tela junta com o que o Nexus diz de cada uma.
"""
import json
import os
import shutil
import subprocess

import pytest

import analise_usinas as A
import app
from test_analise_usinas_rotas import DISP, DISP2, GER, VIEWS, cli, diag  # noqa: F401  (as fixtures da Análise)

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TPL = open(os.path.join(RAIZ, "plataforma", "templates", "analise_usinas.html"), encoding="utf-8").read()
NODE = shutil.which("node")
sem_node = pytest.mark.skipif(not NODE, reason="node não instalado")


def _func(cab):
    """A função do template que começa com `cab` (no começo da linha), até a chave que a fecha sozinha na linha."""
    i = TPL.index("\n" + cab) + 1
    return TPL[i:TPL.index("\n}\n", i) + 3]


def _linha(prefixo):
    i = TPL.index("\n" + prefixo) + 1
    return TPL[i:TPL.index("\n", i)]


def _node(script, tmp_path):
    arq = tmp_path / "t.js"
    arq.write_text(script, encoding="utf-8")
    r = subprocess.run([NODE, str(arq)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


# ── 1. a observação do inversor grava ──────────────────────────────────────────────────────────────────────────────
def test_nenhuma_tela_chama_o_sim_ou_nao_do_gcEu_como_funcao():
    assert "EU.grava(" not in TPL and "EU.grava ?" not in TPL


_JS_BASE = """
let AVISO = "", OBS_ED = null, V = null;
const window = {gcEu: {grava: true, identificado: true, nome: "Ana"}}, EU = window.gcEu;
const esc = s => String(s), nrm = s => String(s || "").toLowerCase().trim();
let desenhos = 0; function tudo() { desenhos++; }
const pedidos = []; let resp = null;
globalThis.fetch = async (url, o) => { pedidos.push([url, o.method, JSON.parse(o.body)]);
  return {ok: resp.ok, status: resp.status, json: async () => resp.body}; };
"""


@sem_node
def test_enter_na_observacao_grava_e_o_erro_fica_ao_lado_com_o_texto(tmp_path):
    js = _JS_BASE + _linha("const RASC = ") + "\n" + _linha("const OBS_EST = ") + "\n" + _func("function esquece(") + _func("async function grava(") \
        + _func("async function gravaObs(") + """
let U = {usina: "Usina A", invs: [{n: "Inversor 1.1", obs: null}, {n: "Inversor 1.2", obs: null}]};
(async () => {
  OBS_ED = "Inversor 1.2"; RASC["obs:Inversor 1.2"] = "Aguardando peça";
  resp = {ok: true, status: 200, body: {ok: true, obs: {"Inversor 1.2": {txt: "Aguardando peça", quem: "Ana", ts: "2026-12-16 16:40"}}}};
  await gravaObs("Inversor 1.2", "Aguardando peça");
  const ok = {pedido: pedidos[0], obs: U.invs[1].obs, ed: OBS_ED, rasc: RASC["obs:Inversor 1.2"] ?? null, est: OBS_EST["Inversor 1.2"] ?? null};
  OBS_ED = "Inversor 1.1"; RASC["obs:Inversor 1.1"] = "texto que não pode sumir";
  resp = {ok: false, status: 403, body: {}};
  await gravaObs("Inversor 1.1", "texto que não pode sumir");
  console.log(JSON.stringify({ok, erro: {ed: OBS_ED, rasc: RASC["obs:Inversor 1.1"], est: OBS_EST["Inversor 1.1"], obs: U.invs[0].obs, aviso: AVISO}}));
})();
"""
    r = _node(js, tmp_path)
    assert r["ok"]["pedido"] == ["/api/analise/observacao", "POST", {"usina": "Usina A", "inversor": "Inversor 1.2", "texto": "Aguardando peça"}]
    assert r["ok"]["obs"]["txt"] == "Aguardando peça" and r["ok"]["ed"] is None and r["ok"]["rasc"] is None and r["ok"]["est"] is None
    # recusou: o campo segue aberto com o que a pessoa escreveu, e o porquê fica AO LADO dele (não no topo da página)
    e = r["erro"]
    assert e["ed"] == "Inversor 1.1" and e["rasc"] == "texto que não pode sumir" and e["obs"] is None and e["aviso"] == ""
    assert e["est"]["st"] == "erro" and "só de leitura" in e["est"]["msg"]


@sem_node
def test_ocultar_usina_tambem_grava(tmp_path):
    js = _JS_BASE + _func("async function grava(") + _func("async function gravaOculta(") + """
V = {usinas: [{u: "Usina B", oculta: null}]};
(async () => {
  resp = {ok: true, status: 200, body: {ok: true, ocultas: {"Usina B": {quem: "Ana", ts: "16/12 16:40"}}}};
  await gravaOculta("Usina B", true);
  console.log(JSON.stringify({pedido: pedidos[0], oculta: V.usinas[0].oculta, aviso: AVISO}));
})();
"""
    r = _node(js, tmp_path)
    assert r["pedido"] == ["/api/analise/ocultas", "POST", {"usina": "Usina B", "oculta": True}]
    assert r["oculta"] == {"quem": "Ana", "ts": "16/12 16:40"} and r["aviso"] == ""


def test_o_texto_em_edicao_sobrevive_ao_redesenho():
    # a tela se redesenha inteira quando a energia, o gêmeo ou os comentários chegam: o rascunho (RASC) guarda o que
    # está escrito e o foco volta ao mesmo campo, no mesmo ponto
    tudo = _func("function tudo(")
    assert 'querySelectorAll("#pag [data-rasc]")' in tudo and "RASC[" in tudo and "setSelectionRange" in tudo
    assert 'data-rasc="obs:${esc(v.n)}"' in TPL and 'RASC["obs:" + v.n]' in TPL


# ── 2. o ofensor que a equipe inclui ─────────────────────────────────────────────────────────────────────────────────
ANA = {"nome": "Ana", "email": "ana@gridco.com.br", "admin": False}
BIA = {"nome": "Bia", "email": "bia@gridco.com.br", "admin": False}
ADM = {"nome": "Levi", "email": "levi@gridco.com.br", "admin": True}


def test_incluir_editar_e_apagar_o_ofensor_da_equipe():
    l, e = A.ofensor_da_equipe([], "incluir", {"nome": "  Sujidade   nos módulos ", "comentario": " limpeza pedida "},
                               ("Ana", ANA["email"]), ANA, "2026-12-16 16:40", "a1")
    assert e == "" and l == [{"id": "a1", "nome": "Sujidade nos módulos", "comentario": "limpeza pedida", "quem": "Ana",
                              "email": "ana@gridco.com.br", "ts": "2026-12-16 16:40"}]
    assert A.ofensor_da_equipe(l, "incluir", {"nome": "  "}, ("Ana", None), None, "x", "a2")[1] == "o nome do ofensor é obrigatório"
    assert A.ofensor_da_equipe(l, "incluir", {"nome": "x"}, ("", None), None, "x", "a2")[1] == "diga o seu nome"
    # outra pessoa não mexe no da Ana; a Ana e o admin do Nexus, sim
    assert "Só quem incluiu" in A.ofensor_da_equipe(l, "editar", {"id": "a1", "nome": "x"}, ("Bia", BIA["email"]), BIA, "y", "")[1]
    l2, e = A.ofensor_da_equipe(l, "editar", {"id": "a1", "nome": "Sujidade", "comentario": "lavagem em 18/12"},
                                ("Ana", ANA["email"]), ANA, "2026-12-16 17:00", "")
    assert e == "" and l2[0]["nome"] == "Sujidade" and l2[0]["comentario"] == "lavagem em 18/12"
    assert l2[0]["ts"] == "2026-12-16 16:40" and l2[0]["editado"] == {"quem": "Ana", "ts": "2026-12-16 17:00"}
    assert l[0]["nome"] == "Sujidade nos módulos"                       # a lista de antes não muda (cópia)
    assert A.ofensor_da_equipe(l2, "apagar", {"id": "zz"}, ("Levi", ADM["email"]), ADM, "z", "")[1] == "esse ofensor não está mais aqui"
    l3, e = A.ofensor_da_equipe(l2, "apagar", {"id": "a1"}, ("Levi", ADM["email"]), ADM, "z", "")
    assert e == "" and l3 == []
    assert A.ofensor_da_equipe(l, "trocar", {}, ("Ana", None), ANA, "z", "")[1] == "ação: incluir, editar ou apagar"
    # sem identidade (a senha compartilhada): como os comentários, a equipe se confia
    assert A.ofensor_da_equipe(l, "apagar", {"id": "a1"}, ("Zé", None), None, "z", "")[1] == ""


def test_a_tela_recebe_o_ofensor_sem_o_email_e_com_quem_pode_mexer():
    l = [{"id": "a1", "nome": "Sujidade", "comentario": "", "quem": "Ana", "email": "ana@gridco.com.br", "ts": "2026-12-16 16:40"}]
    assert A.ofensores_para_tela(l, BIA) == [{"id": "a1", "nome": "Sujidade", "comentario": "", "quem": "Ana",
                                              "ts": "2026-12-16 16:40", "pode_mexer": False}]
    assert A.ofensores_para_tela(l, ANA)[0]["pode_mexer"] and A.ofensores_para_tela(l, ADM)[0]["pode_mexer"]


def test_o_ofensor_fica_no_mes_em_que_entrou_e_volta_no_diagnostico(diag):
    r = diag.post("/api/analise/ofensor", json={"usina": "Usina A", "mes": "2026-11", "acao": "incluir",
                                                 "nome": "Sombra da torre", "comentario": "medir à tarde", "nick": "Ana"})
    j = r.get_json()
    assert r.status_code == 200 and j["ok"] and [o["nome"] for o in j["ofensores_equipe"]] == ["Sombra da torre"]
    oid = j["ofensores_equipe"][0]["id"]
    # o diagnóstico de novembro (mesmo vindo da cópia de 10 min) traz o ofensor; o de dezembro, não
    d = diag.get("/api/analise/usina?usina=usina a&mes=2026-11").get_json()
    assert [o["comentario"] for o in d["ofensores_equipe"]] == ["medir à tarde"]
    assert all(o["t"] != "Sombra da torre" for o in d["ofensores"])           # não entra na conta
    d = diag.get("/api/analise/usina?usina=Usina A&mes=2026-11").get_json()
    assert len(d["ofensores_equipe"]) == 1
    est = json.load(open(app.STATE_PATH, encoding="utf-8"))["analise_ofensores"]
    assert list(est) == ["Usina A"] and list(est["Usina A"]) == ["2026-11"]
    r = diag.post("/api/analise/ofensor", json={"usina": "Usina A", "mes": "2026-11", "acao": "apagar", "id": oid})
    assert r.get_json()["ofensores_equipe"] == [] and json.load(open(app.STATE_PATH, encoding="utf-8"))["analise_ofensores"]["Usina A"] == {}
    assert diag.post("/api/analise/ofensor", json={"usina": "Usina A", "mes": "11/2026", "acao": "incluir", "nome": "x"}).status_code == 400
    assert diag.post("/api/analise/ofensor", json={"usina": "Usina A", "mes": "2026-11", "acao": "incluir", "nome": "",
                                                   "nick": "Ana"}).status_code == 400


def test_o_gestor_nao_grava_ofensor():
    import leitura_nexus as ln
    assert "/api/analise/ofensor" in ln.GRAVACOES_GESTOR and not ln.permitido_gestor("POST", "/api/analise/ofensor")
    assert ln.permitido_gestor("GET", "/api/analise/comentarios")


# ── 3. os comentários da Sala dentro da usina ───────────────────────────────────────────────────────────────────────
def test_os_comentarios_da_usina_sao_os_da_sala(cli, monkeypatch):
    monkeypatch.setattr(app, "_comentarios_usinas_conhecidas",
                        lambda: {"pv:22854": {"usina": "Usina A", "fonte": "thopen-pv"}, "pg:7": {"usina": "Usina B", "fonte": "thopen-db"}})
    estado = {"comments_thread": {"pv:22854": [{"nick": "Herbert", "texto": "inversor 1.1 sem curva", "ts": "2026-12-14 10:00:00.0"}],
                                  "pg:7": [{"nick": "Ana", "texto": "da B", "ts": "2026-12-15 10:00:00.0"}],
                                  "os:usina-a": [{"nick": "Levi", "texto": "Levi criou a OS 9", "ts": "2026-12-16 09:00:00.0",
                                                  "usina": "Usina A", "origem": "os", "folio": "9"}]}}
    with open(app.STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(estado, f)
    j = cli.get("/api/analise/comentarios?usina=usina a").get_json()
    assert [x["texto"] for x in j["itens"]] == ["Levi criou a OS 9", "inversor 1.1 sem curva"]    # mais novo primeiro
    assert j["chave"] == "pv:22854"                       # o comentário novo vai para a conversa da Sala
    assert cli.get("/api/analise/comentarios").status_code == 400
    j = cli.get("/api/analise/comentarios?usina=Usina Sem Tela").get_json()
    assert j["itens"] == [] and j["chave"] == "os:usina-sem-tela"


def test_a_secao_de_comentarios_vem_depois_do_dia_a_dia_e_comeca_fechada():
    d = _func("function diagnostico(")
    assert d.index("diaADia()") < d.index("comentarios()") < d.index("prEInversores()")
    assert _linha("let COMS = ").startswith("let COMS = null, COM_REC = true")


# ── 4. o usina_id do Nexus na visão inicial (para o supervisor de campo e o gestor de contrato) ─────────────────────
def test_a_visao_inicial_leva_o_usina_id_do_nexus(cli, monkeypatch):
    monkeypatch.setattr(app, "_au_uids", lambda nomes: {"Usina A": "122"})
    j = cli.get("/api/analise/usinas?mes=2026-11").get_json()
    assert [u.get("uid") for u in j["usinas"]] == ["122", None]


def test_os_filtros_de_supervisor_e_gestor_estao_no_painel():
    p = _func("function painelFiltros(")
    assert 'menuSel("fsup", "Supervisor de campo"' in p and 'menuSel("fges", "Gestor de contrato"' in p
    assert "sup: [], ges: []" in _linha("const FL0 = ")
    assert '"/t/performance/analise-das-usinas/responsaveis"' in TPL
