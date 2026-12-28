# -*- coding: utf-8 -*-
"""O de-para da Sala por PARTE da usina física (27/12/2026).

Levi, na aba De-para da Santo Antônio da Platina 1: "mostrou que está sendo uma parte sem leitura, uma parte que está lendo. Aí
está lendo só o 2. O 1 parece que não tem ligação, é isso? Porque eu estou olhando Santo Antônio da Platina 1, entendeu?". As
duas partes estavam ligadas e gerando. A aba pergunta pela usina FÍSICA (duas chaves do cadastro, 40 inversores, com os mesmos
nomes INVERSOR01 a INVERSOR20 na fonte) e cruzava com a leitura só da planta aberta: metade dizia "sem leitura agora" sempre.

Agora a rota diz a que planta cada chave está ligada (`plantas`, a mesma regra do editor do de-para), e a tela mostra a tabela só da
parte aberta, as outras partes numa linha cada, e "Falta ligar" só quando falta. O JavaScript é o da tela, recortado do template e
rodado no node, com o drill no formato do `/api/plant/18749703` de 27/12/2026 (16:01). Nada vai à rede."""
import json
import re
import shutil
import subprocess
from types import SimpleNamespace

import pytest

import app

FIS = "Santo Antonio do Platina"                                   # o nome da usina física no cadastro, como está lá
P1, P2 = "Santo Antônio da Platina 1 (641)", "Santo Antônio da Platina 2 (641)"          # as chaves (Usina Supervisório)
N1, N2 = "Santo Antônio da Platina 1", "Santo Antônio da Platina 2"                      # as linhas da Sala
PID1, PID2 = 18749703, 18749704
CAMPOS = {"esup", "nome", "esp", "kwp", "ug", "cod_fracttal", "nome_fracttal", "cabine"}


# ── o servidor: a que planta cada chave está ligada ──────────────────────────────────────────────────────────────

@pytest.fixture
def cli():
    app.app.config["TESTING"] = True
    with app.app.test_client() as c:
        yield c


@pytest.fixture
def platina(monkeypatch):
    """O cadastro da Platina como a visão do Nexus o dá, e as tabelas das fontes que o servidor tem na memória."""
    nomes = {P1: {f"INVERSOR{i:02d}": f"Inversor 1.{i}" for i in range(1, 21)},
             P2: {f"INVERSOR{i:02d}": f"Inversor 2.{i}" for i in range(1, 21)}}
    monkeypatch.setattr(app, "EQUIP_NAMES", nomes)
    monkeypatch.setattr(app, "ESPERADO_INV", {k: {e: 9 for e in v} for k, v in nomes.items()})
    monkeypatch.setattr(app, "ESPERADO", {k: {"inv_esp": 20, "str_esp": 180} for k in nomes})
    monkeypatch.setattr(app, "POWER_INV", {k: {app._nrm(e): 166.45 for e in v} for k, v in nomes.items()})
    monkeypatch.setattr(app, "EQUIP_PARENTE", {P1: {e: "UG 01" for e in nomes[P1]}, P2: {e: "UG 02" for e in nomes[P2]}})
    monkeypatch.setattr(app, "FRAC_COD_INV", {})
    monkeypatch.setattr(app, "USINA_DISPLAY", {})                  # o nome repetido (as duas são a mesma física) sai do mapa
    monkeypatch.setattr(app, "USINA_GRUPO", {P1: FIS, P2: FIS})
    monkeypatch.setattr(app, "ESPERADO_INV_DISP", {})
    monkeypatch.setattr(app, "_dp_aliases", lambda: {})
    monkeypatch.setitem(app._plants_cache, "data", [{"id": PID2, "nome": P2}, {"id": PID1, "nome": P1}])
    monkeypatch.setitem(app._axs_cache, "payload", {"rows": []})
    tabelas = {"pv": [{"plant_id": PID2, "usina": P2}, {"plant_id": PID1, "usina": P1}], "pg": [{"plant_id": 8, "usina": "Aparecida 3"}], "axis": []}
    monkeypatch.setattr(app, "_depara_tabelas", lambda: tabelas)
    return tabelas


def _rota(cli, usina=FIS):
    r = cli.get("/api/sala/depara", query_string={"usina": usina})
    assert r.status_code == 200, r.get_data(as_text=True)
    return r.get_json()


def test_a_rota_diz_a_planta_de_cada_parte_e_nao_muda_o_inversor(cli, platina):
    d = _rota(cli)
    assert [(c["chave"], c["plantas"]) for c in d["chaves"]] == [
        (P1, [{"fonte": "pv", "id": PID1, "usina": P1}]), (P2, [{"fonte": "pv", "id": PID2, "usina": P2}])]
    assert d["fontes_lidas"] == ["pg", "pv"]                          # a Axis, sem linha nenhuma, não conta como lida
    for c in d["chaves"]:                                          # o que já se consumia segue igual
        assert set(c) == {"chave", "exibicao", "inversores", "plantas"} and c["exibicao"] == FIS
        assert len(c["inversores"]) == 20 and set(c["inversores"][0]) == CAMPOS
    assert d["chaves"][0]["inversores"][0] == {"esup": "INVERSOR01", "nome": "Inversor 1.1", "esp": 9, "kwp": 166.45, "ug": "UG 01",
                                               "cod_fracttal": None, "nome_fracttal": None, "cabine": None}


def test_a_chave_que_nenhuma_planta_alcanca_vem_sem_planta(cli, platina):
    """A API PV renomeou a planta da Platina 2 e ninguém a ligou de novo: a chave fica sem planta (e a tela diz "falta ligar")."""
    platina["pv"][0]["usina"] = "UFV Nova"
    app._plants_cache["data"][0]["nome"] = "UFV Nova"
    d = _rota(cli)
    assert [c["plantas"] for c in d["chaves"]] == [[{"fonte": "pv", "id": PID1, "usina": P1}], []]
    # e a ponte por id (o nome por dentro da lista de usinas) vale, mesmo com a linha mostrando outro nome
    app._plants_cache["data"][0]["nome"] = P2
    assert _rota(cli)["chaves"][1]["plantas"] == [{"fonte": "pv", "id": PID2, "usina": "UFV Nova"}]


def test_a_fonte_sem_tabela_montada_fica_fora_de_fontes_lidas(cli, platina):
    """Servidor que acabou de subir: sem a tabela da API PV não dá para afirmar que falta ligar. A tabela vazia é o mesmo que
    nenhuma (a do banco da Thopen quando o servidor perde o caminho até ele)."""
    for falta in (lambda: platina["pv"].clear(), lambda: platina.pop("pv")):
        falta()
        d = _rota(cli)
        assert d["fontes_lidas"] == ["pg"] and [c["plantas"] for c in d["chaves"]] == [[], []]


def test_quem_ja_liga_no_editor_continua_com_o_texto_de_antes(platina, monkeypatch):
    """`_dp_ligacoes` (o "já ligada a" do editor do de-para) passou a formatar a saída do `_dp_plantas_das_chaves`: a regra num
    lugar só. O texto é o de antes, com a usina que está no editor de fora e a linha sem nome saindo pelo id."""
    platina["pv"].append({"plant_id": 77, "usina": None})
    app._plants_cache["data"].append({"id": 77, "nome": P2})
    assert app._dp_plantas_das_chaves() == {
        P2: [{"fonte": "pv", "id": PID2, "usina": P2}, {"fonte": "pv", "id": 77, "usina": None}],
        P1: [{"fonte": "pv", "id": PID1, "usina": P1}]}
    rot = app._cob.FONTES["pv"]
    assert app._dp_ligacoes() == {P2: [f"{rot} · {P2}", f"{rot} · 77"], P1: [f"{rot} · {P1}"]}
    assert app._dp_ligacoes(("pv", PID1)) == {P2: [f"{rot} · {P2}", f"{rot} · 77"]}
    assert app._dp_ligacoes(("pv", str(PID2))) == {P2: [f"{rot} · 77"], P1: [f"{rot} · {P1}"]}


def test_a_usina_guardada_pelo_nome_de_exibicao_acha_a_planta_pelo_nome(cli, platina, monkeypatch):
    """A GreenYellow não tem "Equipamento Supervisório" no cadastro: nenhuma chave a alcança, e sem isto as 17 usinas assim (as
    da GreenYellow, da Sal, da Apolo e três da Axis, em 27/12) sairiam todas com "falta ligar"."""
    monkeypatch.setattr(app, "ESPERADO_INV_DISP", {app._nrm("Castelo do Piauí"): {"Inversor 1.1": 14}})
    monkeypatch.setattr(app, "POWER_INV_DISP", {})
    monkeypatch.setattr(app, "FRAC_COD_INV_DISP", {})
    platina["greenyellow"] = [{"plant_id": "cedro_1", "usina": "Cedro 1"}, {"plant_id": "castelo_do_piaui", "usina": "Castelo do Piauí"}]
    c = _rota(cli, "Castelo do Piauí")["chaves"][0]
    assert c["por_exibicao"] is True and c["plantas"] == [{"fonte": "greenyellow", "id": "castelo_do_piaui", "usina": "Castelo do Piauí"}]


def test_a_axis_do_scadagridco_tambem_e_tabela_da_axis(cli, platina, monkeypatch):
    """As cinco usinas da Axis vêm pelo scadaGridco (`_axs_cache`), que não está no `_depara_tabelas`: a PEIII, ligada e lendo,
    sairia com "falta ligar". Sem essa tabela montada, a Axis fica fora das lidas, mesmo com a da SunOp (vazia) no ar."""
    monkeypatch.setitem(app.EQUIP_NAMES, "PEIII", {"INV 1": "Inversor 1.1"})
    monkeypatch.setitem(app._axs_cache, "payload", {"rows": [{"plant_id": "pe_iii", "usina": "PEIII"}]})
    d = _rota(cli, "PEIII")
    assert d["chaves"][0]["plantas"] == [{"fonte": "axis", "id": "pe_iii", "usina": "PEIII"}] and "axis" in d["fontes_lidas"]
    monkeypatch.setitem(app._axs_cache, "payload", None)
    d = _rota(cli, "PEIII")
    assert d["chaves"][0]["plantas"] == [] and "axis" not in d["fontes_lidas"]
    assert "axis" in platina and platina["axis"] == []              # a tabela em memória não é mexida por esta rota


def test_quando_o_cadastro_foi_conferido(cli, platina, monkeypatch):
    """`carregado_em` é a hora da última RECARGA (só anda quando o cadastro muda): velha, parecia defasada com tudo em dia. A
    conferência com o Nexus é de minuto em minuto; quando o cadastro é o da aba, não há o que dizer."""
    monkeypatch.setitem(app._EN_ESTADO, "carregado_em", "27/12 09:00:00")
    monkeypatch.setitem(app._EN_ESTADO, "fonte", "nexus")
    monkeypatch.setitem(app._EN_ESTADO, "leitor_total", SimpleNamespace(lido_em="2026-12-27T19:33:50Z"))
    d = _rota(cli)
    assert d["conferido_em"] == "27/12 16:33:50" and d["carregado_em"] == "27/12 09:00:00"           # a hora do Brasil
    for leitor, fonte in ((None, "nexus"), (SimpleNamespace(lido_em=None), "nexus"), (SimpleNamespace(lido_em="lixo"), "nexus"),
                          (SimpleNamespace(lido_em="2026-12-27T19:33:50Z"), "aba")):
        monkeypatch.setitem(app._EN_ESTADO, "leitor_total", leitor)
        monkeypatch.setitem(app._EN_ESTADO, "fonte", fonte)
        assert _rota(cli)["conferido_em"] is None


# ── a tela, no node ──────────────────────────────────────────────────────────────────────────────────────────────

HTML = None


def _html():
    global HTML
    if HTML is None:
        app.app.config["TESTING"] = True
        with app.app.test_client() as c:
            HTML = c.get("/painel/sala-de-controle").get_data(as_text=True)
    return HTML


def _bloco():
    """O trecho do de-para, inteiro: das fontes que o editor de ligação atende até a ficha da usina."""
    html = _html()
    return html[html.index("const DP_FONTES = ["):html.index("function detalhe(u, bx) {")]


def _de_verdade():
    """As funções da própria tela que o trecho usa (não são cópias: mudou lá, muda aqui)."""
    html = _html()
    linha = lambda ini: html[html.index(ini):html.index("\n", html.index(ini))]  # noqa: E731
    return "\n".join([linha(x) for x in ("const SKEY = {", "const PLANT = {", "const ehApiPv = ", "const plu = ", "const fisU = ", "const normN = ",
                                         "const natural = ", "const esc = ", "const nf = ", "const Z = ", "const lst = ",
                                         "const todas = ", "const usinas = () => ", "const mm = ", "const isoDe = ", "let HOJE = ", "const pausada = ",
                                         "const deOutroDia = ", "const naoVeioTxt = ")]
                     + [html[html.index("const invDoDrill = "):html.index("const COSDR = {}")],
                        html[html.index("const NOME = {"):html.index("// FORA DA SALA")]])


# o navegador de mentira: o relógio e os temporizadores andam à mão, a rota e o Nexus respondem o que o teste mandar
PRELUDIO = r"""
const OUV = {}, PEDIDOS = [], ENVIOS = [], LIDAS = [], TELAS = [], TIMERS = [];
let AGORA = Date.parse("2026-12-27T19:04:46Z");      // o relógio inteiro: só com o Date.now, o "hoje" da tela era o da máquina, e em 28/12 a leitura virava a de ontem
globalThis.Date = class extends Date { constructor(...a) { if (a.length) super(...a); else super(AGORA); } static now() { return AGORA; } };
globalThis.setTimeout = (f, ms) => { TIMERS.push({f, em: AGORA + (ms || 0)}); return TIMERS.length; };
const assenta = () => new Promise(r => setImmediate(() => setImmediate(r)));
async function passa(ms) { const fim = AGORA + ms;
  for (;;) { const t = TIMERS.filter(x => !x.foi && x.em <= fim).sort((a, b) => a.em - b.em)[0]; if (!t) break; t.foi = true; AGORA = Math.max(AGORA, t.em); t.f(); await assenta(); }
  AGORA = fim; }
globalThis.window = {GC_NEXUS_BASE: "/nexus"};
let CAMPOS = [];
globalThis.document = {activeElement: null, addEventListener: (t, f) => (OUV[t] = OUV[t] || []).push(f), querySelectorAll: () => CAMPOS};
const LENDO = {}, FALHOU = {}, AVISOS = [];
let SEL = {g: null, u: null}, ABA = "dp", ADM = {abre_admin: true}, D = {drill: {}, rot: null, grupos: []}, ROTA = null, NEXUS = () => ({ok: true, usinas: []});
const copia = x => JSON.parse(JSON.stringify(x));
const pega = async url => { PEDIDOS.push(url); const r = typeof ROTA === "function" ? ROTA() : ROTA; if (r instanceof Error) throw r; return copia(r); };
globalThis.fetch = async (url, op) => { const corpo = op && op.body ? JSON.parse(op.body) : null; ENVIOS.push({url: decodeURIComponent(url), metodo: (op && op.method) || "GET", corpo});
  const j = copia(NEXUS(url, corpo)); return {ok: true, status: 200, headers: {get: () => "application/json"}, json: async () => j}; };
let LER = null;                       // o que a fonte responde à releitura (nada = nem responde)
const lerUsina = async (u, calada) => { LIDAS.push([u.u, !!calada]); if (!LER) return; LENDO[u.u] = true; try { await LER(u); } finally { delete LENDO[u.u]; } }, lerEu = () => {}, toast = t => { AVISOS.push(t); };
const desenhar = () => { TELAS.push(deparaHtml(usinas()[0])); }, redesenhar = desenhar;
"""

AJUDA = r"""
const tela = () => { desenhar(); return TELAS[TELAS.length - 1]; };
const limpo = h => h.replace(/<style[\s\S]*?<\/style>/g, " ").replace(/<[^>]+>/g, " ").replace(/&quot;/g, '"').replace(/&amp;/g, "&").replace(/\s+/g, " ").replace(/ ([.,:;)])/g, "$1").trim();
const vezes = (h, s) => h.split(s).length - 1;
// as linhas da tabela dos inversores: [na fonte, na plataforma, ..., agora]
const linhas = h => { const m = /<th[^>]*>Na fonte<\/th>[\s\S]*?<tbody>([\s\S]*?)<\/tbody>/.exec(h); return !m ? [] : [...m[1].matchAll(/<tr[^>]*>([\s\S]*?)<\/tr>/g)].map(r => [...r[1].matchAll(/<td[^>]*>([\s\S]*?)<\/td>/g)].map(c => limpo(c[1]))).filter(l => l.length === 7); };
// os campos em edição, como o navegador os teria
const campos = h => [...h.matchAll(/<input[^>]*data-dpe="(\w+)" data-k="(\d+)" value="([^"]*)"/g)].map(m => ({dataset: {dpe: m[1], k: m[2]}, value: m[3]}));
const comoLido = (pl, g) => ({pid: pl.plant_id, inv: pl.inversores.map(invDoDrill), em: Date.now() - (pl.idade_s || 0) * 1000, tabela: pl.da_tabela ? pl.lido_em : "", banco: "", g});
const U = nome => todas().find(x => x.u === nome);
const abre = nome => { const u = U(nome); SEL = {g: u.g, u: u.u}; return u; };
"""


def _drill(pid, parte, base_id, **muda):
    """O drill da API PV no formato de 27/12/2026 (`/api/plant/18749703`): 20 inversores já com o nome do cadastro."""
    invs = [{"id": base_id + i - 1, "nome": f"Inversor {parte}.{i}", "nome_api": f"INVERSOR{i:02d}", "active_power": 29.82, "eday": 928.9,
             "desligado": False, "falha_comunicacao": False, "fora_da_conta": False, "sem_visao": False, "str_esp": 9, "strings_ativas": 9,
             "diferenca": 0, "temp": 54.7, "total_strings": 24, "ultima_leitura": "2026-12-27 16:01:00",
             "strings": [{"id": "1", "corrente": 9.4, "status": "ativa", "ativa": True, "trancada": False}]} for i in range(1, 21)]
    return {"plant_id": pid, "da_tabela": True, "idade_s": 226, "lido_em": "16:01", "inversores": invs, **muda}


def _resposta(p1=((("pv", PID1),)), p2=((("pv", PID2),)), lidas=("pg", "pv")):
    """A resposta da rota para a Platina. `p1` e `p2`: as plantas de cada chave (fonte, id)."""
    chave = lambda nome, parte, ps: {"chave": nome, "exibicao": FIS, "plantas": [{"fonte": f, "id": i, "usina": nome} for f, i in ps],  # noqa: E731
                                     "inversores": [{"esup": f"INVERSOR{i:02d}", "nome": f"Inversor {parte}.{i}", "esp": 9, "kwp": 166.45, "ug": f"UG 0{parte}",
                                                     "cod_fracttal": None, "nome_fracttal": None, "cabine": None} for i in range(1, 21)]}
    return {"ok": True, "usina": FIS, "chaves": [chave(P1, 1, p1), chave(P2, 2, p2)], "fontes_lidas": list(lidas),
            "carregado_em": "27/12 09:00:00", "conferido_em": "27/12 16:03:50"}


def _linha_sala(nome, fis, pid, **mais):
    return {"u": nome, "fis": fis, "pid": pid, "rot": nome, "inv": 20, "st": "ok", **mais}


GRUPOS = [{"id": "cgc", "usinas": [_linha_sala(N2, FIS, PID2, st="atencao"), _linha_sala(N1, FIS, PID1)]},
          {"id": "2c", "usinas": [_linha_sala("Ipixuna do Pará", "Ipixuna do Pará", 18771915)]},
          {"id": "thopen-db", "usinas": [_linha_sala("Aparecida 3", "Aparecida 3", 8, inv=2)]},
          {"id": "greenyellow", "usinas": [_linha_sala("Castelo do Piauí", "Castelo do Piauí", "castelo_do_piaui", inv=1)]}]


def _node(passos, **dados):
    """Roda `passos` (o corpo de uma função async) com a tela de verdade e devolve o `return` dela."""
    if not shutil.which("node"):
        pytest.skip("sem o node nesta máquina")
    fixos = {"GRUPOS": GRUPOS, "R": _resposta(), "DR1": _drill(PID1, 1, 365550), "DR2": _drill(PID2, 2, 365570), "N1": N1, "N2": N2, "P1": P1, "P2": P2}
    script = (PRELUDIO + _de_verdade() + "\n" + _bloco() + AJUDA
              + "".join(f"const {k} = {json.dumps(v)};\n" for k, v in {**fixos, **dados}.items())
              + "D.grupos = GRUPOS; ROTA = R;\n(async () => {" + passos
              + "})().then(r => { process.stdout.write(JSON.stringify(r === undefined ? null : r)); process.exit(0); })"
                ".catch(e => { console.error(e && e.stack || e); process.exit(1); });")
    r = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout)


ABRIR_A_1 = "abre(N1); D.drill[N1] = comoLido(DR1, 'cgc'); tela(); await assenta(); const h = tela();"


def test_caso_1_a_platina_1_aberta_mostra_so_os_inversores_dela_e_diz_que_esta_ligada():
    """A queixa: com a 1 aberta, 20 das 40 linhas diziam "sem leitura agora" (eram as da 2)."""
    o = _node(ABRIR_A_1 + """
        return {txt: limpo(h), n: linhas(h).length, nomes: linhas(h).map(l => l[1]), agora: [...new Set(linhas(h).map(l => l[6].replace(/ id \\d+$/, "")))],
                sem: vezes(h, "sem leitura"), urls: PEDIDOS.map(decodeURIComponent),
                abrir: (/<button[^>]*data-pu="([^"]*)" data-pg="([^"]*)" data-pa="([^"]*)"[^>]*>([^<]*)</.exec(h) || []).slice(1), falta: h.includes("data-dpfalta")};""")
    assert (o["n"], o["sem"]) == (20, 0)                             # antes: 40 linhas, 20 delas "sem leitura agora"
    assert o["nomes"] == [f"Inversor 1.{i}" for i in range(1, 21)] and o["agora"] == ["com leitura"]
    # a linha que responde a pergunta dele, com os números da leitura
    assert f"{N1} está ligada à planta {PID1} da API PV · 20 de 20 inversores com leitura às 16:01" in o["txt"]
    assert f"no cadastro: {P1}" in o["txt"] and "conferido em 27/12 às 16:03" in o["txt"]
    # a outra parte: uma linha, com a planta dela e o caminho
    assert o["abrir"] == [N2, "cgc", "dp", "Abrir o de-para dela"]
    assert f"{N2} 20 ligada à planta {PID2} da API PV" in o["txt"]
    assert o["falta"] is False and "Falta ligar" not in o["txt"]
    assert o["urls"] == [f"/api/sala/depara?usina={FIS}"]            # a URL é a de antes, uma vez só


def test_caso_1_a_regra_a_2_vem_como_outra_com_a_planta_e_a_linha_dela():
    o = _node("""const p = partesDp(U(N1), R); return {f: p.f, como: p.como, esta: p.esta.length, partes: p.partes.map(x => [x.c.chave, x.sit, x.planta.id, x.linha ? [x.linha.u, x.linha.g] : null])};""")
    assert o == {"f": "pv", "como": "ligada", "esta": 1, "partes": [[P1, "esta", PID1, None], [P2, "outra", PID2, [N2, "cgc"]]]}


def test_caso_1_com_a_2_aberta_e_a_vez_dela():
    o = _node("""abre(N2); D.drill[N2] = comoLido(DR2, 'cgc'); tela(); await assenta(); const h = tela();
        return {txt: limpo(h), nomes: linhas(h).map(l => l[1]), sem: vezes(h, "sem leitura")};""")
    assert (len(o["nomes"]), o["sem"]) == (20, 0) and o["nomes"] == [f"Inversor 2.{i}" for i in range(1, 21)]
    assert f"{N2} está ligada à planta {PID2} da API PV · 20 de 20 inversores com leitura às 16:01" in o["txt"]
    assert f"{N1} 20 ligada à planta {PID1} da API PV" in o["txt"]


def test_a_resposta_da_rota_alimenta_a_tela(cli, platina):
    """O contrato dos dois lados junto: a rota de verdade, com o cadastro da Platina, na tela de verdade."""
    o = _node(ABRIR_A_1 + "return {txt: limpo(h), n: linhas(h).length, sem: vezes(h, 'sem leitura')};", R=_rota(cli))
    assert o["n"] == 20 and o["sem"] == 0 and f"{N1} está ligada à planta {PID1} da API PV · 20 de 20 inversores com leitura às 16:01" in o["txt"]


def test_caso_2_a_regra_sem_planta_e_sem_ligacao_e_sem_a_tabela_da_fonte_nao_se_afirma():
    o = _node("""const sit = r => { const p = partesDp(U(N1), r); return p.partes.map(x => x.falta ? [x.sit, x.falta] : x.sit).concat(p.como); };
        return {a: sit(R), b: sit(SEM_TABELA), c: sit(SO_PV)};""",
              R=_resposta(p2=()), SEM_TABELA=_resposta(p1=(), p2=(), lidas=("pg",)), SO_PV=_resposta(p2=(), lidas=("pv",)))
    assert o["a"] == ["esta", "sem_ligacao", "ligada"]
    # sem a tabela da API PV: nada se afirma; a parte aberta sai pelo nome
    assert o["b"] == [["esta", "nao_conferida"], "nao_conferida", "nome"]
    # a chave da Thopen pode estar na API PV ou no banco: sem ler as duas, também não
    assert o["c"] == ["esta", "nao_conferida", "ligada"]


def test_caso_2_na_tela_a_parte_sem_planta_vai_para_o_quadro_falta_ligar():
    o = _node(ABRIR_A_1 + """const falta = /data-dpfalta[\\s\\S]*?<\\/div>/.exec(h);
        return {falta: falta ? limpo("<" + falta[0]) : "", txt: limpo(h), n: linhas(h).length, abrir: h.includes("data-pu=")};""", R=_resposta(p2=()))
    assert o["n"] == 20 and P2 in o["falta"] and "20 inversores" in o["falta"] and "nenhuma planta do Tempo real chega a ela" in o["falta"] and "Ligação com a fonte" in o["falta"]
    assert o["abrir"] is False                                       # não há linha da Sala para abrir
    assert f"{N1} está ligada à planta {PID1} da API PV" in o["txt"]                                 # e a 1 segue ligada


def test_caso_2_na_tela_a_ligacao_nao_conferida_e_dita():
    o = _node(ABRIR_A_1 + "return {txt: limpo(h), n: linhas(h).length, agora: [...new Set(linhas(h).map(l => l[6].replace(/ id \\d+$/, '')))]};",
              R=_resposta(p1=(), p2=(), lidas=("pg",)))
    assert "Não deu para conferir agora" in o["txt"] and "Falta ligar" not in o["txt"] and "não está ligada" not in o["txt"]
    assert "ainda não leu a lista de usinas da API PV)" in o["txt"]
    assert o["n"] == 20 and o["agora"] == ["com leitura"]            # a tabela sai pelo nome, com o que a leitura traz
    # a tabela que falta é a do banco: é dela que se fala
    o = _node(ABRIR_A_1 + "return limpo(h);", R=_resposta(p1=(), p2=(), lidas=("pv",)))
    assert "ainda não leu a lista de usinas do banco da Thopen)" in o


def test_a_fonte_que_nao_se_liga_por_aqui_manda_para_o_cadastro():
    """A Crateús (SolarEdge) e as do banco da Thopen ligam pelo nome no cadastro: não têm o botão "Ligação com a fonte"."""
    crateus = {"ok": True, "usina": "Crateus", "fontes_lidas": ["solaredge"], "carregado_em": None, "conferido_em": None, "chaves": [
        {"chave": f"Crateus {n}", "exibicao": "Crateus", "plantas": ps, "inversores": [{"esup": "INV 1", "nome": f"Inversor {n}.1", "esp": 14, "kwp": 50.0, "ug": None, "cod_fracttal": None, "nome_fracttal": None, "cabine": None}]}
        for n, ps in ((1, [{"fonte": "solaredge", "id": 4382911, "usina": "Crateus 1"}]), (2, []))]}
    o = _node("""D.grupos = [{id: "renogrid", usinas: [{u: "Crateus 1", fis: "Crateus", pid: 4382911, rot: "Crateus 1"}]}]; abre("Crateus 1");
        D.drill["Crateus 1"] = {inv: [invDoDrill({id: 1, nome: "Inversor 1.1", active_power: 3, eday: 20, ultima_leitura: "2026-12-27 15:45"})], em: AGORA, tabela: "", banco: "", g: "renogrid"}; tela(); await assenta(); const h = tela();
        return {falta: limpo("<" + /data-dpfalta[\\s\\S]*?<\\/div>/.exec(h)[0]), txt: limpo(h), liga: h.includes("data-dpliga"), editar: h.includes('data-dped="1"')};""", R=crateus)
    assert "Crateus 1 está ligada à planta 4382911 da SolarEdge · 1 de 1 inversor com leitura às 15:45" in o["txt"] and o["editar"] and not o["liga"]
    assert "Crateus 2 (1 inversor): nenhuma planta do Tempo real chega a ela" in o["falta"] and "Base › Equipamentos das usinas" in o["falta"]
    assert "Ligação com a fonte" not in o["txt"]


def test_quem_nao_e_administrador_nao_e_mandado_para_um_botao_que_nao_ve():
    o = _node("ADM = {abre_admin: false}; " + ABRIR_A_1 + "return {txt: limpo(h), bot: h.includes('data-dpliga') || h.includes('data-dped')};", R=_resposta(p1=()))
    assert "não está ligada ao cadastro" in o["txt"] and "abaixo" not in o["txt"] and o["bot"] is False
    assert "Mudar o de-para é administração" in o["txt"]


def test_caso_3_a_planta_que_perdeu_a_ligacao_nao_marca_as_duas_partes():
    """A planta 1 perdeu a ligação pelo nome: o drill manda "INVERSOR01" cru, que está nas DUAS chaves. Antes as 40 linhas saíam
    "lendo" e a falta de ligação sumia da tela justamente quando importava."""
    cru = _drill(PID1, 1, 365550)
    for i in cru["inversores"]:
        i["nome"] = i["nome_api"]
    o = _node(ABRIR_A_1 + """
        return {txt: limpo(h), n: linhas(h).length, nomes: linhas(h).map(l => l[1]).slice(0, 2), agora: [...new Set(linhas(h).map(l => l[6].replace(/ id \\d+$/, "")))],
                falta: h.includes("data-dpfalta"), lendo: vezes(h, "com leitura</")};""", R=_resposta(p1=()), DR1=cru)
    assert f"{N1} não está ligada ao cadastro" in o["txt"] and f"a planta {PID1} da API PV" in o["txt"]
    assert o["n"] == 20 and o["nomes"] == ["Inversor 1.1", "Inversor 1.2"]                          # só a parte de mesmo nome
    assert o["agora"] == ["falta ligar"] and o["lendo"] == 0 and o["falta"] is True
    assert "manda 20 inversores (leitura das 16:01)" in o["txt"]     # esta leitura traz as esperadas: não se diz que faltam
    # sem parte de mesmo nome, nenhuma tabela é chutada: só o que falta
    o = _node("GRUPOS[0].usinas[1].u = GRUPOS[0].usinas[1].rot = 'UFV Nova'; abre('UFV Nova'); D.drill['UFV Nova'] = comoLido(DR1, 'cgc'); tela(); await assenta(); const h = tela();"
              "return {txt: limpo(h), n: linhas(h).length, editar: h.includes('data-dped')};", R=_resposta(p1=()), DR1=cru)
    assert o["n"] == 0 and "UFV Nova não está ligada ao cadastro" in o["txt"] and o["editar"] is False
    assert P1 in o["txt"] and f"{N2} 20 ligada à planta {PID2} da API PV" in o["txt"]
    # e sem a tabela da API PV nem isso se afirma
    o = _node("GRUPOS[0].usinas[1].u = GRUPOS[0].usinas[1].rot = 'UFV Nova'; abre('UFV Nova'); D.drill['UFV Nova'] = comoLido(DR1, 'cgc'); tela(); await assenta(); return limpo(tela());",
              R=_resposta(p1=(), lidas=("pg",)), DR1={**cru, "inversores": [{**i, "str_esp": None} for i in cru["inversores"]]})
    assert "Não deu para conferir agora a que parte do cadastro UFV Nova está ligada" in o and f"a planta {PID1} da API PV manda 20 inversores (leitura das 16:01)" in o
    assert "sem strings esperadas" not in o and "não está ligada" not in o and "Falta ligar" not in o


def test_caso_4_a_marca_e_o_estado_do_inversor_e_nao_um_lendo_cego():
    """O drill da API PV traz o inversor cadastrado que não leu hoje (desligado e sem comunicação): a aba o marcava "lendo"."""
    d = _drill(PID1, 1, 365550)
    muda = {0: {"falha_comunicacao": True, "desligado": True, "active_power": None, "eday": None, "ultima_leitura": None}, 1: {"falha_comunicacao": True, "ultima_leitura": f"{d['inversores'][1]['ultima_leitura'][:10]} 10:26:00"},
            2: {"desligado": True, "active_power": 0.0}, 3: {"sem_cos": True, "active_power": None, "eday": None}, 4: {"desligado": True, "active_power": None, "eday": None}}
    for k, v in muda.items():
        d["inversores"][k].update(v)
    del d["inversores"][5]                                          # o 1.6 a fonte não manda
    d["inversores"].append({**d["inversores"][-1], "id": 999, "nome": "INVERSOR21", "nome_api": "INVERSOR21"})        # e manda um que o cadastro não tem
    o = _node(ABRIR_A_1 + """return {agora: linhas(h).slice(0, 7).map(l => l[6].replace(/ id \\d+$/, "")), txt: limpo(h), falta: h.includes("data-dpfalta"), lendo: />lendo</.test(h)};""", DR1=d)
    assert o["agora"] == ["sem leitura hoje", "sem leitura desde 10:26", "desligado agora", "sem leitura do logger agora", "desligado ou sem leitura",
                          "a fonte não manda", "com leitura"]
    assert o["lendo"] is False and "15 de 20 inversores com leitura às 16:01" in o["txt"]          # o desligado que respondeu conta: ele leu
    assert o["falta"] and "1 inversor que a fonte manda e o cadastro não conhece: INVERSOR21" in o["txt"]
    assert "1 inversor do cadastro que a fonte não manda: Inversor 1.6" in o["txt"] and "Base › Equipamentos das usinas" in o["txt"]
    assert 'ligue em "Ligação com a fonte", abaixo, ou cadastre em Base › Equipamentos das usinas' in o["txt"]       # na API PV o inversor liga pelo id


def test_na_athon_o_inversor_que_falta_so_se_cadastra():
    """Na SunOp e na Axis o editor da ligação só liga a usina: o inversor se acerta no cadastro."""
    r = _resposta(p1=(("sunop", "SAP100"),), p2=(), lidas=("sunop",))
    r["chaves"] = r["chaves"][:1]
    o = _node("""D.grupos = [{id: "athon", usinas: [{u: "SAP100", fis: "X", pid: "SAP100", rot: "SAP100"}]}]; abre("SAP100"); const dr = comoLido({...DR1, da_tabela: false, idade_s: 0}, "athon"); dr.inv[0].n = "INVR9.9";
        D.drill.SAP100 = dr; tela(); await assenta(); return limpo(tela());""", R=r)
    assert "1 inversor que a fonte manda e o cadastro não conhece: INVR9.9" in o and "sem kWp: cadastre em Base › Equipamentos das usinas" in o
    assert "está ligada à planta SAP100 da SunOp · 19 de 20 inversores com leitura às " in o


IPIXUNA = {"ok": True, "usina": "Ipixuna do Pará", "fontes_lidas": ["2capi", "pg", "pv"], "carregado_em": "27/12 09:00:00", "conferido_em": None, "chaves": [
    {"chave": f"Santa Cecilia {n}", "exibicao": "Ipixuna do Pará", "plantas": [{"fonte": "2capi", "id": pid, "usina": f"Santa Cecilia {n}"}],
     "inversores": [{"esup": f"INVERSOR{i:02d}", "nome": f"Inversor {n}.{i}", "esp": 18, "kwp": 300.0, "ug": None, "cod_fracttal": None, "nome_fracttal": None, "cabine": None}
                    for i in range(1, q + 1)]} for n, pid, q in ((1, 18771915, 8), (2, 18771929, 6), (3, 18771930, 6))]}


def test_caso_5_a_2c_agrupada_sai_inteira_na_linha_dela():
    """A Ipixuna do Pará soma três plantas numa linha da Sala, sem linha própria para as outras duas: a leitura aberta é a das três
    (`inteira=1`), e o de-para mostra os 20 inversores, cada um embaixo da parte dele no cadastro."""
    d = _drill(18771915, 1, 500)
    d["inversores"] = [dict(i, nome=f"Inversor {n}.{k + 1}", id=1000 * n + k, plant_id=pid) for n, pid, q in ((1, 18771915, 8), (2, 18771929, 6), (3, 18771930, 6))
                       for k, i in enumerate(d["inversores"][:q])]
    o = _node("""abre("Ipixuna do Pará"); D.drill["Ipixuna do Pará"] = comoLido(IPX, "2c"); tela(); await assenta(); const h = tela();
        return {txt: limpo(h), n: linhas(h).length, abrir: vezes(h, "data-pu="), falta: h.includes("data-dpfalta")};""",
              R=IPIXUNA, IPX=d)
    assert o["n"] == 20 and o["abrir"] == 0 and o["falta"] is False
    assert "Ipixuna do Pará está ligada às plantas 18771915, 18771929 e 18771930 da API PV · 20 de 20 inversores com leitura às 16:01" in o["txt"]
    assert all(f"no cadastro: Santa Cecilia {n} " in o["txt"] for n in (1, 2, 3)) and "Outras partes" not in o["txt"] and "Falta ligar" not in o["txt"]
    o = _node("""return partesDp(U("Ipixuna do Pará"), R).partes.map(x => [x.sit, x.planta.id, x.linha]);""", R=IPIXUNA)
    assert o == [["esta", 18771915, None], ["esta", 18771929, None], ["esta", 18771930, None]]


ESTADO_NEXUS = """
    // o Nexus devolve só as chaves pedidas: as duas da Platina são usinas dele, com selos diferentes
    const guardado = {}; [[P1, 1, 77, "selo-1"], [P2, 2, 78, "selo-2"]].forEach(([c, n, id, selo]) => { guardado[c] = {usina_id: id, selo, chaves: [{usina_supervisorio: c}], cabines: [{cabine_id: n, codigo_fracttal: "CABN" + n}],
      inversores: Array.from({length: 20}, (_, i) => ({usina_supervisorio: c, equipamento_supervisorio: "INVERSOR" + String(i + 1).padStart(2, "0"), cabine_id: n, strings_esperadas_qtd: 9, codigo_fracttal: null, potencia_kwp: 166.45}))}; });
    NEXUS = (url, corpo) => corpo ? {ok: true, mudancas: corpo.itens.reduce((a, x) => a + x.inversores.length, 0), marcacao: [], avisos: []}
      : {ok: true, usinas: decodeURIComponent(url.split("chaves=")[1]).split("|").map(c => guardado[c]).filter(Boolean)};
    const edita = async () => { DPED = true; tela(); await assenta(); return tela(); };
"""


@pytest.mark.parametrize("nome,chave,selo,parte,drill", [(N1, P1, "selo-1", 1, "DR1"), (N2, P2, "selo-2", 2, "DR2")])
def test_editar_uma_parte_so_mexe_nos_inversores_dela(nome, chave, selo, parte, drill):
    """A linha em edição casa com o que vai gravar pelo índice. Com as duas partes na tabela e só uma na tela, o 3º inversor da
    Platina 2 era o 23º: um recorte só na tela gravaria no inversor errado. O mesmo recorte vale para ler, desenhar e gravar."""
    o = _node(ESTADO_NEXUS + f"""abre({json.dumps(nome)}); D.drill[{json.dumps(nome)}] = comoLido({drill}, "cgc"); tela(); await assenta(); const h = await edita();
        const cs = campos(h), ks = [...new Set(cs.map(c => +c.dataset.k))];
        cs.find(c => c.dataset.dpe === "s" && c.dataset.k === "2").value = "18"; CAMPOS = cs;
        await salvarDp(usinas()[0]); await assenta();
        return {{n: linhas(h).length, ks, terceiro: linhas(h)[2].slice(0, 2), envios: ENVIOS, base: DPE[usinas()[0].u] || null}};""")
    assert o["n"] == 20 and o["ks"] == list(range(20)) and o["terceiro"] == ["INVERSOR03", f"Inversor {parte}.3"]
    ler, gravar = o["envios"]
    assert ler["url"] == f"/nexus/t/base/equipamentos/depara/estado?chaves={chave}"                  # nem se lê a outra parte
    assert gravar["metodo"] == "POST" and gravar["corpo"]["itens"] == [{"usina_supervisorio": chave, "usina_id": 76 + parte, "selo": selo, "inversores": [
        {"equipamento_supervisorio": "INVERSOR03", "nome": f"Inversor {parte}.3", "strings": 18}]}]


def test_duas_chaves_na_mesma_planta_saem_juntas_e_cada_uma_grava_na_sua():
    """Não há caso assim hoje (nenhuma das 208 linhas da Sala), mas a ligação permite: as duas são a parte aberta."""
    dr = _drill(PID1, 1, 365550)
    dr["inversores"] += _drill(PID1, 2, 365570)["inversores"]
    o = _node(ESTADO_NEXUS + """abre(N1); D.drill[N1] = comoLido(DR, "cgc"); tela(); await assenta(); const a = tela(), h = await edita();
        CAMPOS = campos(h); CAMPOS.find(c => c.dataset.dpe === "s" && c.dataset.k === "22").value = "18"; await salvarDp(usinas()[0]); await assenta();
        return {n: linhas(a).length, txt: limpo(a), grupos: vezes(a, 'colspan="7"'), abrir: vezes(a, "data-pu="), itens: ENVIOS[1].corpo.itens};""", R=_resposta(p2=(("pv", PID1),)), DR=dr)
    assert o["n"] == 40 and o["grupos"] == 2 and o["abrir"] == 0 and "40 de 40 inversores com leitura" in o["txt"] and f"no cadastro: {P1}, {P2}" in o["txt"]
    assert [(i["usina_supervisorio"], i["selo"], [x["equipamento_supervisorio"] for x in i["inversores"]]) for i in o["itens"]] == [(P2, "selo-2", ["INVERSOR03"])]


SALVAR_18 = ESTADO_NEXUS + """abre(N1); D.drill[N1] = comoLido(DR1, "cgc"); tela(); await assenta(); const he = await edita();
        CAMPOS = campos(he); CAMPOS.find(c => c.dataset.dpe === "s" && c.dataset.k === "2").value = "18";
        const nova = copia(R); nova.chaves[0].inversores[2].esp = 18; nova.carregado_em = "27/12 16:06:10"; nova.conferido_em = "27/12 16:06:12";
        const strings3 = h => linhas(h)[2][4], ultima = () => TELAS[TELAS.length - 1], pedidos = () => PEDIDOS.length;
        await salvarDp(usinas()[0]); await assenta();"""


def test_caso_6_depois_de_salvar_a_tela_rele_ate_o_valor_novo_aparecer():
    """O Nexus grava na hora, e a plataforma só relê o cadastro no minuto seguinte (cópia de 60 s mais o vigia de 60 s). A tela
    pedia o de-para no mesmo segundo, recebia o valor velho e ficava com ele até recarregar a página."""
    o = _node(SALVAR_18 + """const out = {logo: [strings3(ultima()), limpo(ultima())], n0: pedidos()};
        await passa(70000); out.aos70 = [strings3(ultima()), limpo(ultima())]; out.n70 = pedidos();
        ROTA = nova; await passa(60000); out.aos130 = [strings3(ultima()), limpo(ultima())]; out.n130 = pedidos();
        await passa(600000); out.depois = pedidos(); return out;""")
    assert o["logo"][0] == "9" and "Gravado no cadastro do Nexus: 1 mudança." in o["logo"][1] and "ainda é a de antes" in o["logo"][1]
    assert o["aos70"][0] == "9" and "ainda é a de antes" in o["aos70"][1] and o["n70"] > o["n0"]
    assert o["aos130"][0] == "18" and "já é a nova" in o["aos130"][1] and "ainda é a de antes" not in o["aos130"][1]
    assert o["n130"] == o["n70"] + 1 and o["depois"] == o["n130"]                                   # chegou: não pede mais nada


def test_caso_6_o_valor_que_nao_aparece_e_dito_e_nao_vira_gravado_com_sucesso():
    o = _node(SALVAR_18 + """await passa(130000); const h = ultima(), n = pedidos(); await passa(600000);
        const depois = pedidos(); ROTA = nova; AGORA += 1000; tela(); await assenta(); return {v: strings3(h), txt: limpo(h), denovo: h.includes("data-dpdenovo"), parou: depois === n, fim: [strings3(ultima()), limpo(ultima())]};""")
    assert o["v"] == "9" and "a plataforma ainda mostra o valor de antes" in o["txt"] and o["denovo"] is True and o["parou"] is True
    assert o["fim"][0] == "18" and "já é a nova" in o["fim"][1]                                     # uma leitura posterior ainda resolve


def test_a_cabine_salva_so_vale_quando_o_cadastro_foi_recarregado():
    """A rota não devolve o código da cabine que se digita (devolve "Cabine 1", pela UG): o sinal é a recarga do cadastro. A cópia da
    tela podia ser de antes de OUTRA recarga: a comparação é com a hora lida logo depois de salvar."""
    o = _node("""const itens = [{usina_supervisorio: "Santo Antônio da Platina 1 (641)", inversores: [{equipamento_supervisorio: "INVERSOR01", nome: "Inversor 1.1", cabine_codigo_fracttal: "CABN2"}]}];
        const com = em => ({...copia(R), carregado_em: em});
        const frac = [{usina_supervisorio: "Santo Antônio da Platina 1 (641)", inversores: [{equipamento_supervisorio: "INVERSOR01", nome: "Inversor 1.1", codigo_fracttal: "invr1.1"}]}];
        const ref = v => { const r = copia(R); r.chaves[0].inversores[0].cod_fracttal = v; return r; };
        return [valeuDp(itens, null, com("27/12 09:00:00")), valeuDp(itens, "27/12 09:00:00", com("27/12 09:00:00")), valeuDp(itens, "27/12 09:00:00", com("27/12 16:06:10")),
                valeuDp(itens, "", com(null)), valeuDp(frac, "x", ref(null)), valeuDp(frac, "x", ref("SAP100-INVR1.1")), valeuDp(frac, "x", ref("INVR1.1")), valeuDp(frac, "x", ref("SAP100-INVR11.1"))];""")
    assert o == [False, False, True, False, False, True, True, False]


def test_o_que_a_pessoa_digita_sobrevive_ao_redesenho_de_5_minutos():
    """Os campos só iam para a memória no Salvar: a releitura de 5 min (com o foco fora do campo) apagava o que se digitou."""
    o = _node(ESTADO_NEXUS + """abre(N1); D.drill[N1] = comoLido(DR1, "cgc"); tela(); await assenta(); await edita();
        const digita = (qual, k, v) => (OUV.input || []).forEach(f => f({target: {dataset: {dpe: qual, k: String(k)}, value: v}}));
        digita("s", 2, "18"); digita("c", 4, "CABN2"); (OUV.input || []).forEach(f => f({target: {dataset: {}, value: "x"}})); (OUV.input || []).forEach(f => f({target: null}));
        AGORA += 300000; redesenhar(); await assenta(); const h = tela(), n = PEDIDOS.length;
        return {v: campos(h).filter(c => (c.dataset.dpe === "s" && c.dataset.k === "2") || (c.dataset.dpe === "c" && c.dataset.k === "4") || (c.dataset.dpe === "s" && c.dataset.k === "3")).map(c => c.value), n};""")
    assert o["v"] == ["18", "9", "CABN2"]
    assert o["n"] == 1                                               # em edição o cadastro não é relido por baixo de quem digita


def test_o_de_para_na_tela_vale_2_minutos_e_a_releitura_que_falha_nao_apaga_a_tabela():
    o = _node(ABRIR_A_1 + """const n = [PEDIDOS.length]; AGORA += 60000; tela(); await assenta(); n.push(PEDIDOS.length);
        ROTA = new Error("a rota respondeu 502"); AGORA += 70000; const durante = tela(); await assenta(); n.push(PEDIDOS.length); const falhou = tela(); await assenta(); n.push(PEDIDOS.length);
        const nova = copia(R); nova.chaves[0].inversores[0].esp = 12; ROTA = nova; AGORA += 130000; tela(); await assenta(); const h2 = tela(); n.push(PEDIDOS.length);
        return {n, durante: linhas(durante).length, falhou: linhas(falhou).length, erro: falhou.includes("Não consegui ler o de-para"), esp: linhas(h2)[0][4]};""")
    assert o["n"] == [1, 1, 2, 2, 3]                                 # em 1 min não relê; em 2 relê; a falha espera a vez dela
    assert o["durante"] == 20 and o["falhou"] == 20 and o["erro"] is False and o["esp"] == "12"


def test_a_leitura_velha_e_dita_e_relida_uma_vez():
    """O drill só era relido em "Ler agora": o "agora" da aba podia ser de horas atrás."""
    o = _node(ABRIR_A_1 + """const nova = LIDAS.length, sem = limpo(h);
        D.drill[N1].em = AGORA - 40 * 60000; const h2 = tela(); tela(); await assenta(); tela(); const uma = LIDAS.slice();
        AGORA += 6 * 60000; tela(); const duas = LIDAS.length;
        return {nova, sem, txt: limpo(h2), botao: h2.includes("data-aovivo"), uma, duas};""")
    assert o["nova"] == 0 and "há " not in o["sem"]                 # leitura de 4 min: nada a dizer
    assert "com leitura às 16:01, há 40 min" in o["txt"] and o["botao"] is True
    assert o["uma"] == [[N1, True]] and o["duas"] == 2               # não entra em laço; volta a tentar em 5 min
    # a fonte com cota (a RenoGrid, a Athon) relê ao ABRIR a aba, e não com a tela esquecida aberta (o ciclo a redesenha de 5 em 5 min)
    o = _node("""D.grupos = [{id: "renogrid", usinas: [{u: "Crateus", fis: "Crateus", pid: 4382911, rot: "Crateus"}]}]; ROTA = {ok: true, chaves: [], fontes_lidas: ["solaredge"]};
        abre("Crateus"); D.drill.Crateus = {inv: [], em: AGORA - 40 * 60000, tabela: "", banco: "", g: "renogrid"}; tela(); await assenta(); const h = tela();
        for (let i = 0; i < 36; i++) { AGORA += 5 * 60000; tela(); await assenta(); } const n = LIDAS.length; AGORA += 20 * 60000; tela();
        return {n, voltou: LIDAS.length, de: h.includes("data-dpler"), vivo: h.includes("data-aovivo")};""")
    assert o == {"n": 1, "voltou": 2, "de": True, "vivo": False}      # 3 h aberta: um pedido só; reaberta depois: outro
    # e em edição ela não é trocada por baixo de quem digita
    o = _node(ESTADO_NEXUS + """abre(N1); D.drill[N1] = comoLido(DR1, "cgc"); tela(); await assenta(); await edita(); D.drill[N1].em = AGORA - 40 * 60000; AGORA += 10 * 60000; const h = tela();
        return [LIDAS.length, limpo(h).includes("há 50 min")];""")
    assert o == [0, True]


def test_a_releitura_que_nao_traz_leitura_nova_nao_fica_dizendo_que_esta_relendo():
    """A releitura calada que falha, ou que volta com a mesma tabela velha, não redesenhava a aba no fim: "relendo a fonte" ficava
    até o próximo ciclo de 5 min."""
    o = _node(ABRIR_A_1 + """LER = async () => { await assenta(); }; D.drill[N1].em = AGORA - 40 * 60000; AGORA += 7 * 60000; const h1 = tela(); await assenta(); await assenta(); await assenta();
        const h2 = TELAS[TELAS.length - 1]; return {indo: limpo(h1), depois: limpo(h2), n: LIDAS.length};""")
    assert "há 47 min relendo a fonte" in o["indo"] and "Ler agora" not in o["indo"]
    assert "relendo" not in o["depois"] and "há 47 min Ler agora" in o["depois"] and o["n"] == 1


def test_a_leitura_pelo_logger_do_cos_e_dita():
    """Na usina da API PV lida pelo logger do COS, o inversor que ele não traz vem sem leitura, e a releitura da fonte é de quem pede."""
    o = _node("""abre(N1); D.drill[N1] = {...comoLido(DR1, "cgc"), cos: {lido: "15:10", fora: []}, tabela: "", em: AGORA - 50 * 60000}; D.drill[N1].inv[4].semCos = true;
        tela(); await assenta(); const h = tela(); return {txt: limpo(h), quinto: linhas(h)[4][6], lidas: LIDAS.length, falta: h.includes("data-dpfalta")};""")
    assert "19 de 20 inversores com leitura no logger do COS às 15:10, há 50 min" in o["txt"]
    assert o["quinto"].startswith("sem leitura do logger agora") and o["lidas"] == 0 and o["falta"] is False


def test_a_leitura_que_falha_ou_ainda_chega_e_dita_no_lugar_do_traco():
    o = _node("""abre(N1); tela(); await assenta(); const a = tela(); FALHOU[N1] = "a fonte não respondeu em 90 s"; const b = tela(); delete FALHOU[N1];
        D.drill[N1] = comoLido({...DR1, inversores: []}, "cgc"); const c = tela(), agora = h => [...new Set(linhas(h).map(l => l[6]))];
        return {a: [limpo(a), agora(a)], b: [limpo(b), agora(b), b.includes('data-denovo="1"')], c: [limpo(c), agora(c), c.includes("data-dpfalta")]};""")
    assert f"{N1} está ligada à planta {PID1} da API PV · lendo os inversores na fonte" in o["a"][0] and o["a"][1] == ["lendo a fonte…"]
    assert "não consegui ler os inversores na fonte agora: a fonte não respondeu em 90 s" in o["b"][0] and o["b"][1] == ["a fonte não respondeu"] and o["b"][2]
    # a leitura que veio vazia não vira "a fonte não manda" vinte vezes
    assert "a leitura das 16:01 não trouxe inversor nenhum" in o["c"][0] and o["c"][1] == ["sem leitura"] and o["c"][2] is False


def test_a_usina_fora_do_cadastro_e_dita_com_o_caminho():
    """A planta 18746543 da API PV ("Aparecida do Taboado (4)") lê todo dia e o cadastro não a tem: em 27/12 é a única das 208
    linhas da Sala assim. A tela dizia "O cadastro não tem chave para esta usina com este nome"."""
    vazio = {"ok": True, "usina": FIS, "chaves": [], "fontes_lidas": ["axis", "pg", "pv"], "carregado_em": "27/12 09:00:00", "conferido_em": "27/12 16:03:50"}
    dr = _drill(PID1, 1, 365550)
    dr["inversores"] = [{**i, "str_esp": None} for i in dr["inversores"]]                            # fora do cadastro ela vem assim
    o = _node(ABRIR_A_1 + "return {txt: limpo(h), liga: h.includes('data-dpliga=\"1\"'), editar: h.includes('data-dped=\"1\"'), n: linhas(h).length};", R=vazio, DR1=dr)
    assert f"{N1} não está no cadastro · a planta {PID1} da API PV manda 20 inversores, sem strings esperadas nem kWp aqui (leitura das 16:01)" in o["txt"]
    assert "Ela manda: Inversor 1.1, Inversor 1.2," in o["txt"] and "Inversor 1.12 e mais 8." in o["txt"]       # o que se vai cadastrar
    assert o["liga"] is True and o["editar"] is False and o["n"] == 0


def test_a_usina_pelo_nome_de_exibicao_e_a_do_banco_dizem_a_fonte_delas():
    castelo = {"ok": True, "usina": "Castelo do Piauí", "fontes_lidas": ["greenyellow"], "carregado_em": None, "conferido_em": None, "chaves": [
        {"chave": "Castelo do Piauí", "exibicao": "Castelo do Piauí", "por_exibicao": True, "plantas": [{"fonte": "greenyellow", "id": "castelo_do_piaui", "usina": "Castelo do Piauí"}],
         "inversores": [{"esup": None, "nome": "Inversor 1.1", "esp": 14, "kwp": 200.0, "ug": None, "cod_fracttal": None, "nome_fracttal": None, "cabine": None}]}]}
    o = _node("""abre("Castelo do Piauí"); D.drill["Castelo do Piauí"] = {inv: [invDoDrill({id: "1-1", nome: "Inversor 1.1", eday: 800, falha_comunicacao: false, desligado: false})], em: AGORA, tabela: "", banco: "", g: "greenyellow"};
        tela(); await assenta(); const h = tela(); return {txt: limpo(h), l: linhas(h)[0]};""", R=castelo)
    assert "Castelo do Piauí está ligada à planta castelo_do_piaui do scadaGridco · 1 de 1 inversor com leitura às " in o["txt"]
    assert o["l"][0] == "1-1" and "pelo nome de exibição" in o["txt"]                               # o nome na fonte é o da leitura
    banco = {"ok": True, "usina": "Aparecida 3", "fontes_lidas": ["pg", "pv"], "carregado_em": None, "conferido_em": None, "chaves": [
        {"chave": "Aparecida 3 (8)", "exibicao": "Aparecida 3", "plantas": [{"fonte": "pv", "id": 1, "usina": "x"}, {"fonte": "pg", "id": 8, "usina": "Aparecida 3"}],
         "inversores": [{"esup": "INV 1", "nome": "Inversor 1.1", "esp": 14, "kwp": 200.0, "ug": None, "cod_fracttal": None, "nome_fracttal": None, "cabine": None}]}]}
    o = _node("""abre("Aparecida 3"); D.drill["Aparecida 3"] = {inv: [invDoDrill({id: 5, nome: "INV 1", active_power: 10, falha_comunicacao: false, desligado: false})], em: AGORA, tabela: "", banco: "10:50:12", bancoEm: AGORA - 40 * 60000, g: "thopen-db"};
        tela(); await assenta(); return limpo(tela());""", R=banco)
    assert "Aparecida 3 está ligada à planta 8 do banco da Thopen · 1 de 1 inversor com leitura às 10:50, há 40 min" in o


def test_trocar_de_usina_sai_da_edicao_e_da_ligacao():
    """`DPED` e `DPLIGA` valem para a tela toda: a usina seguinte abria já em edição."""
    html = _html()
    linha = html[html.index("const abrirUsina = "):html.index("\n", html.index("const abrirUsina = "))]
    nomes = "ESC INV DIA TDIA TSEL BXA OSINV GI"
    script = ("const trkEsquece = () => {}; let " + ", ".join(nomes.split()) + ", SEL, DPED = true, DPLIGA = true;\nconst c = () => new Set(), ABERTOS = c(), GRAF = c(), MARC = c(), MARCT = c(), MARCB = c(), SELS = new Map(),"
              " FOCO = {}, TRK = {}, POT = {}, ETMH = {}, ETMD = {}, FEED = {}, OC = {}, GERF = {X: 'caiu'};\n" + linha + "\nabrirUsina('cgc', 'X'); process.stdout.write(JSON.stringify([DPED, DPLIGA, SEL.u, GERF]));")
    if not shutil.which("node"):
        pytest.skip("sem o node nesta máquina")
    r = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [False, False, "X", {}]            # e o mês que falhou se pede de novo ao abrir


def test_os_textos_da_aba():
    """O jargão saiu, e os botões novos têm quem os atenda."""
    html, b = _html(), re.sub(r"(?m)^\s*//.*$", "", _bloco())      # o comentário pode citar o texto de antes
    assert "chave do cadastro" not in b and "sem leitura agora" not in b and ">lendo<" not in b
    assert 'if ((x = q("[data-dpler]")))' in html                    # o "Ler de novo" das fontes que não são da API PV
    for palavra in ("Falta ligar", "Outras partes da mesma usina física", "Abrir o de-para dela"):
        assert palavra in b, palavra
