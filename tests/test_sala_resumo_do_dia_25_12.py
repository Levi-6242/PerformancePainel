# -*- coding: utf-8 -*-
"""O Resumo do dia da Sala de controle: as carteiras da Thopen · API PV e a OS criada na linha (25/12/2026).

Levi: "a pessoa abre Thopen API PV, aí vai ter as carteiras ali, o resumo das carteiras"; "o que aconteceu no dia, o que
aconteceu antes, mas que continua acontecendo"; "A pessoa chega, aperta um botão, já cria o OS direto"; "Pode, com o
cartão". Nenhuma OS sai daqui: o OS Creator é dublado no node, e a rota do preparo lê um índice de mentira."""
import ast
import json
import shutil
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

import pytest

import carteiras_sala as C
import sala_os as O

RAIZ = Path(__file__).resolve().parents[1]
TPL = (RAIZ / "plataforma" / "templates" / "sala_controle.html").read_text(encoding="utf-8")
DIA = (RAIZ / "plataforma" / "templates" / "_sala_dia.html").read_text(encoding="utf-8")


# ── as carteiras ────────────────────────────────────────────────────────────────────────────────────────────────────
def _carteiras():
    arv = ast.parse((RAIZ / "thopen" / "dashboard_thopen.py").read_text(encoding="utf-8"))
    return next(ast.literal_eval(n.value) for n in arv.body
                if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "CARTEIRAS")


def test_a_usina_da_sala_acha_a_carteira_do_dashboard():
    ix = C.indice(_carteiras())
    for nome in ("Barretos 1", "Nova Londrina 1", "Aparecida do Taboado", "Poconé 1"):
        assert C.carteira_da_usina(nome, ix) == "Thopen", nome
    for nome in ("Vertentes", "Inhapi 1", "Belo Jardim", "Ouro Branco"):
        assert C.carteira_da_usina(nome, ix) == "Matrix", nome


def test_quem_nao_casa_fica_sem_carteira_e_ninguem_adivinha():
    ix = C.indice({"A": ["Serra 1", "Morro"], "B": ["Serra 2"]})
    assert C.carteira_da_usina("Areia Branca 1", ix) == "" and C.carteira_da_usina("", ix) == ""
    assert C.carteira_da_usina("Serra", ix) == ""               # duas donas: não se escolhe uma
    assert C.carteira_da_usina("Morro 3", ix) == "A"


def test_a_entrada_manda_a_carteira_so_na_thopen_api_pv():
    app = pytest.importorskip("app")
    us = [{"usina": "Barretos 1"}, {"usina": "Vertentes"}, {"usina": "Usina Que Não Existe"}]
    nomes = app._carteira_nas_usinas(us)
    assert [u["carteira"] for u in us] == ["Thopen", "Matrix", ""] and nomes["vargem grande ib"] == "Polaris"
    src = (RAIZ / "plataforma" / "app.py").read_text(encoding="utf-8")
    assert 'if x.get("fonte_id") == "thopen-pv":\n            x["carteiras"] = _carteira_nas_usinas(us)' in src


# ── a OS que já existe, antes de abrir outra ────────────────────────────────────────────────────────────────────────
def test_vale_a_aberta_de_qualquer_data_e_a_fechada_dos_ultimos_60_dias():
    oss = [{"os": "1", "status": "Concluída", "evento": "2026-09-01"}, {"os": "2", "status": "Em andamento", "evento": "2026-09-01"},
           {"os": "3", "status": "Cancelada", "evento": "2026-12-20"}, {"folio": "4", "status": "Concluída", "evento": "2026-12-20",
                                                                      "strings": ["5"]}, {"folio": "4", "status": "Concluída",
                                                                                          "evento": "2026-12-20", "strings": ["6", "5"]}]
    r = O.recentes(oss, "2026-10-26")
    assert [x["os"] for x in r] == ["4", "2"] and r[0]["strings"] == ["5", "6"]
    assert O.recentes([], "2026-10-26") == [] and O.recentes(None, "2026-10-26") is None      # "não sei" não é "nenhuma"


@pytest.fixture
def plat(monkeypatch):
    app = pytest.importorskip("app")
    ev = (datetime.now() - timedelta(days=3)).strftime("%Y-%m-%d")
    monkeypatch.setattr(app, "_frac_disp_dados", lambda: {
        "ts": datetime(2026, 12, 25, 2, 5).timestamp(), "os_string": [],
        "os_tracker": [{"os": "555", "code": "COR100-ETKR34.100", "evento": ev, "status": "Em andamento", "descricao": "x"}]})
    monkeypatch.setattr(app, "_falhas_os_code_tracker", lambda f, p, u, t: ("COR100-ETKR34.100", None) if t == "TRK34" else (None, "sem par"))
    monkeypatch.setattr(app, "_falhas_os_alvo_inversor", lambda u, i: ({"cb": "APR300", "n": "8", "code": "APR300-INVR8", "pref": "THPN", "dois": False}, None))
    monkeypatch.setattr(app, "_falhas_os_reserva", lambda alvo, desde: {"os": [{"folio": "777", "status": "Concluída", "evento": ev, "strings": ["1"]}]})
    monkeypatch.setattr(app, "_au_uids", lambda nomes: {"Aparecida 3": "42"})

    def nao(*a, **k):
        raise AssertionError("o preparo do cartão não pergunta ao Fracttal")
    for f in ("_frac_ativo", "_frac_wos_raw", "_frac_ativo_exato"):
        monkeypatch.setattr(app, f, nao)
    return app


def _preparo(app, corpo):
    with app.app.test_request_context("/api/sala/os/preparo", method="POST", json=corpo):
        r = app.api_sala_os_preparo()
    return (r[0].get_json(), r[1]) if isinstance(r, tuple) else (r.get_json(), 200)


def test_o_preparo_da_o_codigo_do_ativo_e_as_os_sem_perguntar_ao_fracttal(plat):
    j, st = _preparo(plat, {"usina": "Aparecida", "nome": "Aparecida 3", "itens": [
        {"tipo": "strings", "fonte": "pg", "plant_id": "3", "usina": "Aparecida 3", "equipamento": "Inversor 8"},
        {"tipo": "trackers", "fonte": "pv", "plant_id": "1", "usina": "Coração", "equipamento": "TRK34"},
        {"tipo": "trackers", "fonte": "pv", "plant_id": "1", "usina": "Coração", "equipamento": "TRK99"}]})
    assert st == 200 and j["uid"] == "42" and j["varrido_em"] == "2026-12-25 02:05"
    assert j["itens"][0]["codes"] == ["APR300-INVR8", "APR300-INVR1.8"] and [o["os"] for o in j["itens"][0]["os"]] == ["777"]
    assert j["itens"][1]["codes"] == ["COR100-ETKR34.100"] and [o["os"] for o in j["itens"][1]["os"]] == ["555"]
    assert j["itens"][2] == {"codes": [], "motivo": "sem par", "os": None}
    assert _preparo(plat, {"itens": []})[1] == 400


def test_sem_o_indice_a_resposta_e_nao_sei(plat, monkeypatch):
    monkeypatch.setattr(plat, "_frac_disp_dados", lambda: {})
    j, _ = _preparo(plat, {"usina": "A", "nome": "A", "itens": [{"tipo": "strings", "equipamento": "Inversor 8"}, {"tipo": "trackers", "equipamento": "TRK34"}]})
    assert [x["os"] for x in j["itens"]] == [None, None] and j["varrido_em"] is None


# ── o cartão, rodado no node ────────────────────────────────────────────────────────────────────────────────────────
def _entre(t, a, b):
    i = t.index(a)
    return t[i:t.index(b, i)]


APOIO = r"""
const natural = (a, b) => String(a).localeCompare(String(b), 'pt-BR', {numeric: true});
const lst = a => a.length > 1 ? a.slice(0, -1).join(', ') + ' e ' + a[a.length - 1] : (a[0] || '');
const dm = s => s.slice(8, 10) + '/' + s.slice(5, 7), esc = s => String(s == null ? '' : s), HOJE = '2026-12-25', OS_FRASE = 'recomposicao de string', VINC_LOTE = 200;
const ocN = s => String(s).replace(/^\D+/, '').replace(/^0+(?=\d)/, ''), trkRot = s => String(s), diasAte = d => Math.round((Date.parse(HOJE) - Date.parse(d)) / 864e5);
const dia10 = s => String(s || '').slice(0, 10), hor = s => String(s || '').length > 10 ? String(s).slice(11, 16) : '', desde = e => e.t;
const agora = () => '02:00', rotN = u => u, fisU = u => u.fis || u.u, VKEY = {pv: 'pv'}, EU = {nome: 'Teste'}, CRIADAS = {}, location = {origin: 'x'}, ocPinta = () => {};
let OSVER = 0, ESTADO = 1, OS_ULTIMA = null, ENTROU = 0, FEEDVIN = {d: null}; const D = {osHist: {}}, FEEDCH = {}, E = {os: null}, OSF = {}, PEDIDOS = [];
const sessaoDe = (st, j) => !(st === 401 || (j && j.login)), sessaoFracttal = async () => MODO.sessao, cartaoEntrar = () => { ENTROU++; }, usinaNoFracttal = async n => 'Thopen - ' + n + ' - PR';
const junta = (o, tp, l) => ({l}), alvosDaOc = o => [{tipo: 'x', fonte: 'pv', plant_id: '7', equipamento: String(o.l[0].id || o.l[0].inv), dia_inicio: '2026-12-24'}];
const desenhar = () => {}, document = {querySelector: () => null, activeElement: null}, window = {postMessage: () => {}}, semOS = r => r.l, abreJanela = p => PEDIDOS.push(['janela', String(p)]);
const MODO = {sessao: true, criar: 'ok'}, resp = (j, st) => ({status: st || 200, ok: (st || 200) < 400, headers: {get: () => j === null ? 'text/html' : 'application/json'}, json: async () => j});
let ALVOS = [], PREPARO = [];
const grava = async (u, c) => { PEDIDOS.push([u, c]); return u.endsWith('preparo') ? {uid: '1', varrido_em: '2026-12-25 02:05', itens: PREPARO} : {ok: true, vinculos: c.itens}; };
const pega = async u => { PEDIDOS.push(['vivo', u]); return {ativo: {}, os: []}; };
const fetch = async (u, op) => { if (op && op.method === 'POST') PEDIDOS.push([u, JSON.parse(op.body)]);
  if (u.includes('/usinas')) return resp({usinas: ['Thopen - Usina A - PR', 'Thopen - Usina B - PR']});
  if (u.includes('/api/responsaveis')) return resp({pessoas: [{id_personnel: 3, name: 'Fulana de Tal'}, {id_personnel: 4, name: 'Beltrano'}]});
  if (u.includes('analise-das-usinas')) return resp({por_uid: {1: {supervisor_campo: 'FULANA DE TAL'}}});
  if (u.includes('/alvos')) return resp({ativos: ALVOS, base: 'Base', cliente: 'Thopen'});
  if (u.endsWith('/criar')) return MODO.criar === 'ok' ? resp({ok: 1, falhas: 0, mensagem: 'OS 123 criada', folios: ['123'], comentario: {tipo: 't', criadas: [{folio: '123'}]}})
    : MODO.criar === 'cai' ? resp(null, 502) : MODO.criar === 'recusa' ? resp({erro: 'data inválida'}, 400) : resp({ok: 1, folios: [], mensagem: '1 tarefa(s) criadas, mas SEM número de OS.'});
  throw new Error('rota não prevista ' + u); };
const a = (id, label, code) => ({id, label, code, tipo: 'T', plano_id_task: 9, plano_id_item: id, linkar: true});
const U = {u: 'Usina A', g: 'pv', pid: '7'};
const strs = {k: 'S', u: U, tp: 's', l: [{inv: 'Inversor 1.3', s: 'Ipv05', t: '2026-12-24 08:15', r: {}}, {inv: 'Inversor 1.3', s: 'Ipv06', t: '2026-12-24 08:20', r: {}}]};
const trks = {k: 'T', u: U, tp: 't', l: [{id: 'TRK2', t: '2026-12-24 13:00', r: {usina: 'Usina A'}}, {id: 'TRK3', t: '2026-12-24 14:00', r: {usina: 'Usina A'}}]};
const acha = k => ({S: strs, T: trks})[k];
const nova = k => (OSF[k] = {fora: new Set(), resp: ''});
"""


def _node(js):
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    codigo = APOIO + _entre(DIA, "  const OS_MAX = 40", "  function linha(r, d) {") + "\n(async () => {" + js + "})().catch(e => { console.error(e); process.exit(1); });"
    p = subprocess.run([node, "-"], input=codigo, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


CERTO = """ALVOS = [a(1, 'Inversor 1.3', 'THPN-XXX100-INVR1.3'), a(2, 'Inversor 11.3', 'THPN-XXX100-INVR11.3')]; PREPARO = [{codes: ['XXX100-INVR1.3'], os: []}];"""


def test_o_segundo_clique_cria_uma_vez_com_o_ativo_o_supervisor_e_as_strings():
    r = _node(CERTO + """nova('S'); await preparar('S'); const f = OSF.S, est = f.p.est, resp = f.resp; criar('S'); criar('S'); await new Promise(r => setTimeout(r, 30));
      console.log(JSON.stringify({est, resp, criar: PEDIDOS.filter(p => String(p[0]).endsWith('/criar')).map(p => p[1]), feito: E.feito, outros: PEDIDOS.filter(p => /vinculos|comment/.test(p[0]))}));""")
    assert r["est"] == "ok" and r["resp"] == "Fulana de Tal" and len(r["criar"]) == 1 and r["feito"]["os"] == "123"
    c = r["criar"][0]
    assert c["frase"] == "recomposicao de string" and c["agrupar"] is False and c["evento"] == "2026-12-24T08:15" and c["gerar_ticket"] is True
    assert c["responsavel"] == {"id_personnel": 3, "name": "Fulana de Tal"}
    i = c["itens"][0]
    assert i["asset"]["id"] == 1 and i["qtd_ticket"] == 2 and i["note"].startswith("Strings 5 e 6 com corrente nula, verificar e normalizar")
    vin = next(p[1] for p in r["outros"] if "vinculos" in p[0])["itens"][0]
    assert vin["os"] == 123 and vin["decisao"] == "vincular"
    assert next(p[1] for p in r["outros"] if "comment" in p[0])["chave"] == "pv:7"


def test_dois_trackers_sao_uma_os_so_e_o_tirado_nao_vai():
    base = """ALVOS = [a(20, 'Tracker 2', 'XXX100-ETKR2.100'), a(30, 'Tracker 3', 'XXX100-ETKR3.100')]; PREPARO = [{codes: ['XXX100-ETKR2.100'], os: []}, {codes: ['XXX100-ETKR3.100'], os: []}];
      nova('T'); %s await preparar('T'); await criar('T'); console.log(JSON.stringify(PEDIDOS.find(p => String(p[0]).endsWith('/criar'))[1]));"""
    c = _node(base % "")
    assert c["agrupar"] is True and [i["asset"]["id"] for i in c["itens"]] == [20, 30] and c["evento"] == "2026-12-24T13:00"
    assert c["obs_os"] == "TRK2 e TRK3 parados, o primeiro desde 24/12 às 13:00, verificar e normalizar."
    assert c["itens"][1]["note"] == "Parado desde 24/12 às 14:00, verificar e normalizar." and c["itens"][1]["qtd_ticket"] is None
    c = _node(base % "OSF.T.fora.add('TRK2');")
    assert c["agrupar"] is False and [i["asset"]["id"] for i in c["itens"]] == [30] and c["obs_os"] == ""


def test_o_ativo_so_casa_quando_e_um_so():
    r = _node("""const l = [a(1, 'Tracker 02', 'A-ETKR2.100'), a(2, 'Tracker 2', 'B-ETKR2.200'), a(3, 'Inversor 1.3', 'X-INVR1.3'), a(4, 'Inversor 1.13', 'X-INVR1.13')];
      const id = x => x && x.id; console.log(JSON.stringify([id(casa(l, ['A-ETKR2.100'], 'TRK2', 't')), id(casa(l, ['C-ETKR2.100'], 'TRK2', 't')), id(casa(l, [], 'TRK2', 't')), id(casa(l, [], 'Inversor 01.3', 's')), id(casa(l, ['Z-INVR3', 'X-INVR1.3'], 'Inversor 3', 's'))]));""")
    # pelo código; código que não existe na usina = fora; nome repetido = fora; zero à esquerda; o "1.N" do Fracttal
    assert r == [1, None, None, 3, 3]


def test_o_que_nao_respondeu_tranca_e_o_que_foi_recusado_deixa_corrigir():
    js = CERTO + """MODO.criar = '%s'; nova('S'); await preparar('S'); await criar('S'); const f = OSF.S; await criar('S');
      console.log(JSON.stringify({trava: !!f.trava, erro: f.erro, n: PEDIDOS.filter(p => String(p[0]).endsWith('/criar')).length, feito: E.feito || null}));"""
    r = _node(js % "cai")
    assert r["trava"] and "Não sei se a OS saiu" in r["erro"] and r["n"] == 1 and r["feito"] is None      # não repete sozinho
    r = _node(js % "semnumero")
    assert r["trava"] and "SEM número" in r["erro"] and r["n"] == 1
    r = _node(js % "recusa")
    assert not r["trava"] and "data inválida" in r["erro"] and r["n"] == 2


def test_reabrir_a_linha_trancada_segue_dizendo_por_que_e_nao_fecha_o_cartao_de_outra():
    r = _node(CERTO + """MODO.criar = 'cai'; nova('S'); await preparar('S'); await criar('S'); await preparar('S');
      const x = partes(strs, OSF.S); console.log(JSON.stringify({erro: OSF.S.erro, info: x.info, preso: x.pe.includes('data-dcria="1" disabled')}));""")
    assert r["erro"] == "" and r["preso"] and "ficou sem resposta" in r["info"]
    r = _node(CERTO + """nova('S'); E.os = 'S'; await preparar('S'); const c = criar('S'); nova('T'); E.os = 'T'; await c;
      console.log(JSON.stringify({os: E.os, feito: E.feito.os, resta: Object.keys(OSF)}));""")
    assert r == {"os": "T", "feito": "123", "resta": ["T"]}


def test_sem_responsavel_sem_sessao_ou_sem_ativo_nao_cria():
    fim = """ await criar('S'); console.log(JSON.stringify({est: OSF.S.p.est, erro: OSF.S.erro || '', entrou: ENTROU, n: PEDIDOS.filter(p => String(p[0]).endsWith('/criar')).length}));"""
    r = _node(CERTO + "nova('S'); await preparar('S'); OSF.S.resp = 'Quem?';" + fim)
    assert r["n"] == 0 and "não achei" in r["erro"]
    r = _node(CERTO + "MODO.sessao = false; nova('S'); await preparar('S');" + fim)
    assert r["n"] == 0 and r["est"] == "login" and r["entrou"] == 1
    r = _node("ALVOS = [a(9, 'Inversor 7.7', 'X-INVR7.7')]; PREPARO = [{codes: ['XXX100-INVR1.3'], os: []}]; nova('S'); await preparar('S'); OSF.S.resp = 'Beltrano';" + fim)
    assert r["n"] == 0 and "pelo menos um" in r["erro"]


# ── a ligação na tela ───────────────────────────────────────────────────────────────────────────────────────────────
def test_a_carteira_recorta_todas_as_abas():
    assert "x.c === SEL.c" in TPL and "D.serieC" in TPL and "const dentro = x => noRec(x.g, x.u)" in TPL
    mural = (RAIZ / "plataforma" / "templates" / "_sala_mural.html").read_text(encoding="utf-8")
    assert mural.count("noRec(") == 3 and "SEL.g || J.grupo" not in mural
    assert 'cn[chaveC(u[0])] === "Polaris" ? "thopen-db" : "thopen-pv"' in mural      # a Vargem Grande IB não é da API PV
    assert '{gc: "st-recorte", g, pid, c, ps}' in TPL


def test_nada_do_esboco_ficou_e_o_login_volta_ao_cartao():
    assert "Esboço" not in DIA and "if (d && d.volta) d.volta();" in TPL
    assert 'VG = "dia"' in TPL and '{% include "_sala_dia.html" %}' in TPL
