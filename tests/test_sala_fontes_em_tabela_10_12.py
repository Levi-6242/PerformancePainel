# -*- coding: utf-8 -*-
"""A lista "Fontes do tempo real" da Sala de controle em TABELA (Levi, 10/12/2026).

"tira esse pulsar escroto e faz em formato de tabela essa parte de fontes do tempo real. Veja se tem como melhorar o
design, algo está me incomodando, acho que é esses número em laranja maiores". Do mockup em
docs/mockups/sala-fontes-tabela ele escolheu a versão "B, número neutro".

Antes cada fonte era um cartão com três números grandes em laranja (33 na tela, todos do mesmo peso). Agora a fonte e a
usina são linhas da MESMA tabela, com as mesmas quatro colunas (Str., Ac., Trk., ETM); a fonte é a soma das usinas dela.
O número é dado, em letra clara: o laranja fica só nas strings em que o acompanhamento NÃO é igual às sem corrente, que
é o que pede alguém. Os testes rodam a função REAL da tela (`arvore`) no node, com usinas de exemplo."""
import json
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pytest

TPL = (Path(__file__).resolve().parent.parent / "plataforma" / "templates" / "sala_controle.html").read_text(encoding="utf-8")


def _linha(prefixo):
    i = TPL.index("\n" + prefixo) + 1
    return TPL[i:TPL.index("\n", i)]


def _ate(prefixo, fim):
    i = TPL.index("\n" + prefixo) + 1
    return TPL[i:TPL.index(fim, i) + len(fim)]


def U(u, st="ok", sf=0, sa=0, sd=0, tp=0, to=0, ea=0, gr=""):
    return {"u": u, "rot": u, "fis": u, "pid": u, "gr": gr, "st": st, "causa": "", "sf": sf, "sa": sa, "sd": sd, "tp": tp, "to": to, "ea": ea}


DADOS = {"falhas_em": "2026-12-10 16:15:00", "novas": {"s": [{"u": "CPP100", "i": "1.1", "k": "a"}, {"u": "CPP100", "i": "1.2", "k": "b"}], "t": []},
         "grupos": [
             {"id": "athon", "usinas": [U("CPP100", "critico", sf=30, sa=30, tp=5, to=3), U("SMP100", "atencao", sf=3, sa=1, tp=8, to=5),
                                        U("MAB200", "critico", tp=10, to=10), U("MTS100", ea=1), U("NOITE1", sd=4, sa=4), U("NOITE2", sd=2)]},
             {"id": "thopen-db", "usinas": [U("Usina Alfa", sf=2, sa=2), U("Usina Beta")]}]}


def _arvore(busca="", abertos=("athon",), sel=None, pode=True):
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    js = "\n".join([
        "const DOM = {q: {value: %s}, arvore: {innerHTML: ''}}; const $ = id => DOM[id]; const document = {activeElement: null};" % json.dumps(busca),
        "let D = %s, SEL = %s, ABERTOS = new Set(%s);" % (json.dumps(DADOS), json.dumps(sel or {"g": None, "u": None}), json.dumps(list(abertos))),
        "const VISTO = new Set(), COSU = {}, SKEY = {}, DVG = {}, PODE = %s;" % ("true" if pode else "false"),
        _linha("const natural = "), _linha("const esc = "), _linha("const nf = "), _linha("const soma = "), _linha("const todas = "),
        _linha("const novasS = "), _linha("const novasT = "), _linha("const nNovas = "), _linha("const pill = "),
        _ate("const NOME = {", "};"), _linha("const CRIT = "), _linha("const pausada = "), _linha("const pesoSit = "), _linha("const SIT = "), _linha("const corDica = "), _linha("const ehApiPv = "), _linha("const divergeCos = "),
        _ate("function arvore() {", "\n}"),
        "arvore(); console.log(JSON.stringify({h: DOM.arvore.innerHTML}));"])
    p = subprocess.run([node, "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)["h"]


class _Arv(HTMLParser):
    def __init__(self):
        super().__init__()
        self.raiz = {"tag": "", "a": {}, "f": [], "t": ""}
        self.pilha = [self.raiz]

    def handle_starttag(self, tag, attrs):
        n = {"tag": tag, "a": dict(attrs), "f": [], "t": ""}
        self.pilha[-1]["f"].append(n)
        self.pilha.append(n)

    def handle_endtag(self, tag):
        self.pilha.pop()

    def handle_data(self, data):
        for n in self.pilha:
            n["t"] += data


def _nos(h, classe):
    p = _Arv()
    p.feed(h)
    achados = []

    def anda(n):
        if classe in (n["a"].get("class") or "").split():
            achados.append(n)
        for f in n["f"]:
            anda(f)
    anda(p.raiz)
    return achados


def _cls(n):
    return (n["a"].get("class") or "").split()


def _fonte(h, gid):
    return next(n for n in _nos(h, "g") if n["a"].get("data-g") == gid)


def _usina(h, u):
    return next(n for n in _nos(h, "u") if n["a"].get("data-u") == u)


def _cel(linha):
    """As quatro células de número da linha (a 1ª é o nome)."""
    assert "n" in _cls(linha["f"][0]), "a 1ª célula é o nome"
    assert len(linha["f"]) == 5, "nome + Str. + Ac. + Trk. + ETM"
    return [c["t"].strip() for c in linha["f"][1:]]


# ── a fonte e a usina são linhas da mesma tabela ─────────────────────────────────────────────────────────────
def test_a_fonte_e_a_soma_das_usinas_nas_mesmas_quatro_colunas():
    h = _arvore()
    assert 'class="tri"' not in h and 'class="l1"' not in h and 'class="uc"' not in h      # sem o cartão de três números
    assert _cel(_fonte(h, "athon")) == ["33", "35", "5/23", "1"]            # fora 30+3 · acomp. 30+1+4 · sem OS 2+3+0 de 5+8+10
    assert _cel(_usina(h, "CPP100")) == ["30", "30", "2/5", "—"]
    assert _cel(_usina(h, "SMP100")) == ["3", "1", "3/8", "—"]
    assert _cel(_usina(h, "MTS100")) == ["—", "—", "—", "1"]


def test_o_acompanhamento_da_fonte_soma_o_das_usinas():
    # 30 (CPP100) + 1 (SMP100) + 4 (NOITE1) = 35; a célula da fonte não é editável, a da usina é
    h = _arvore(abertos=("athon", "thopen-db"))
    assert _cel(_fonte(h, "thopen-db")) == ["2", "2", "—", "—"]
    ac_f, ac_u = _fonte(h, "thopen-db")["f"][2], _usina(h, "Usina Alfa")["f"][2]
    assert "ac" in _cls(ac_f) and "ed" not in _cls(ac_f) and "data-ac" not in ac_f["a"]
    assert _cls(ac_u) == ["ac", "ed"] and ac_u["a"].get("data-ac") == "1" and "Clique para mudar" in ac_u["a"]["title"]
    assert "ed" not in _cls(_usina(h, "Usina Beta")["f"][2])                 # sem string fora não há o que acompanhar
    assert "ed" not in _cls(_usina(_arvore(pode=False), "CPP100")["f"][2])   # quem só lê não edita


def test_todas_as_fontes_e_a_primeira_linha_com_a_soma_de_tudo():
    h = _arvore()
    f = _nos(h, "f")
    assert _cls(f[0]) == ["f", "todas"] and [n["a"].get("data-g") for n in _nos(h, "g")] == ["", "athon", "thopen-db"]
    todas = _fonte(h, "")
    assert "on" in _cls(todas)                                               # nada escolhido = Todas as fontes
    assert todas["f"][0]["t"].startswith("Todas as fontes") and "2 fontes · 8 usinas" in todas["f"][0]["t"]
    assert _cel(todas) == ["35", "37", "5/23", "1"]


# ── a cor: o número é dado; laranja só no que não bate ───────────────────────────────────────────────────────
def _b(celula):
    return next(x for x in celula["f"] if x["tag"] == "b")


def test_laranja_so_nas_strings_em_que_o_acompanhamento_nao_bate():
    h = _arvore(abertos=("athon", "thopen-db"))
    assert _cls(_b(_usina(h, "CPP100")["f"][1])) == []                       # 30 fora, 30 em acompanhamento: bate, sem cor
    assert _cls(_b(_usina(h, "SMP100")["f"][1])) == ["nb"]                   # 3 fora, 1 em acompanhamento
    assert _cls(_b(_fonte(h, "athon")["f"][1])) == ["nb"]                    # basta uma usina não bater
    assert _cls(_b(_fonte(h, "thopen-db")["f"][1])) == []
    assert "(não batem em " in _fonte(h, "athon")["f"][1]["a"]["title"] and "(não batem)" in _usina(h, "SMP100")["f"][1]["a"]["title"]
    # trackers e ETM não levam cor: o número é a contagem
    assert _cls(_b(_usina(h, "CPP100")["f"][3])) == [] and _cls(_b(_usina(h, "MTS100")["f"][4])) == []
    assert 'class="az"' not in h and '"az"' not in _ate("function arvore() {", "\n}")      # o azul de "bate" saiu


def test_o_estilo_da_tabela_e_o_do_mockup_aprovado():
    # as MESMAS colunas para o cabeçalho, a fonte e a usina
    assert ".lado .cab,.lado .f .g,.lado .f .u{display:grid;grid-template-columns:minmax(0,1fr) 40px 34px 62px 28px;" in TPL
    assert ".lado .f span:not(.n)>b{display:inline;font-weight:500;color:var(--tinta)" in TPL
    assert ".lado .f span:not(.n)>b.nb{color:var(--severo);font-weight:600}" in TPL
    for velho in (".lado .tri", ".lado .l1", ".lado .uc", "b.az", ".lado .f .u b{color:var(--severo)", ".lado .f:has(>.g.on)"):
        assert velho not in TPL, velho
    # um nível de superfície: a fonte não é mais um cartão
    assert ".lado .f{background:transparent;border:0;border-radius:0;margin:0;overflow:visible}" in TPL
    assert ".tela .lado .f .g{font-size:12.5px}.tela .lado .f .u{font-size:12px}" in TPL


# ── sem string fora agora, vale o número do dia, com a marca ─────────────────────────────────────────────────
def test_sem_string_fora_agora_o_numero_e_o_do_dia_com_a_marca_2h():
    h = _arvore()
    c = _usina(h, "NOITE1")["f"][1]
    assert c["t"].strip() == "42h" and [x["t"] for x in c["f"]] == ["4", "2h"] and _cls(c["f"][1]) == ["h2"]
    assert "mais de 2 h sem corrente no período solar de hoje, pelas falhas lidas às 16:15" in c["a"]["title"]
    assert _cls(_b(c)) == []                                                 # 4 no dia, 4 em acompanhamento: bate
    assert _cls(_b(_usina(h, "NOITE2")["f"][1])) == ["nb"]                   # 2 no dia, nenhuma em acompanhamento
    # a usina com string fora AGORA não leva a marca, mesmo com falha de mais de 2 h no dia
    assert "2h" not in _usina(h, "CPP100")["f"][1]["t"]


def test_trackers_mostram_os_sem_os_e_o_total_de_parados():
    h = _arvore()
    c = _usina(h, "MAB200")["f"][3]
    assert c["t"].strip() == "0/10" and "0 trackers parados sem OS, de 10 parados" in c["a"]["title"]
    assert _usina(h, "MTS100")["f"][3]["t"].strip() == "—"                   # sem tracker parado, traço


# ── o que não mudou ──────────────────────────────────────────────────────────────────────────────────────────
def test_a_novidade_fica_na_contagem_e_nada_pulsa():
    h = _arvore()
    assert "pulsa" not in h
    assert [n["t"] for n in _nos(h, "nv")] == ["2", "2"]                     # a fonte e a usina com as 2 strings novas
    assert _nos(h, "nv")[0] in _fonte(h, "athon")["f"][0]["f"] and "nv" in [c for x in _usina(h, "CPP100")["f"][0]["f"] for c in _cls(x)]
    assert ".lado .nv{background:transparent;color:var(--critico);" in TPL and '.lado .nv::before{content:"";' in TPL
    assert 'html[data-tema="claro"] .lado .nv{color:var(--critico)}' in TPL   # no tema claro a etiqueta geral é branca


def test_a_fonte_fechada_guarda_as_usinas_e_a_busca_abre_a_que_casa():
    h = _arvore()
    f = {n["f"][0]["a"].get("data-g"): n for n in _nos(h, "f")}
    assert "aberto" in _cls(f["athon"]) and "aberto" not in _cls(f["thopen-db"])
    assert _nos(h, "seta") and _nos(h, "gn") and [n["t"] for n in _nos(h, "cli")] == ["Athon", "Thopen"]
    b = _arvore(busca="alfa", abertos=())
    assert [n["a"]["data-u"] for n in _nos(b, "u")] == ["Usina Alfa"]
    assert [n["a"].get("data-g") for n in _nos(b, "g")] == ["", "thopen-db"] and "aberto" in _cls(_nos(b, "f")[1])


def test_a_ordem_das_usinas_e_a_escolhida_seguem():
    h = _arvore(sel={"g": "athon", "u": "SMP100"})
    # as que não batem em cima (da que tem mais para a que tem menos), depois as que batem, depois as sem string fora
    assert [n["a"]["data-u"] for n in _nos(h, "u")][:4] == ["SMP100", "NOITE2", "CPP100", "NOITE1"]
    assert "on" in _cls(_usina(h, "SMP100")) and "on" not in _cls(_fonte(h, "athon")) and "on" not in _cls(_fonte(h, ""))
    assert ".lado .f .g.on,.lado .f .u.on{background:rgba(163,217,0,.06);box-shadow:inset 3px 0 0 var(--verde)}" in TPL


def test_o_cabecalho_da_tabela_e_um_so_e_fica_preso_no_alto():
    cab = _ate('    <div class="cab">', "</div>")
    assert TPL.count('<div class="cab">') == 1 and TPL.index(cab) < TPL.index('<div id="arvore"></div>') < TPL.index(cab) + len(cab) + 40
    assert [x.split(">")[-1] for x in cab.split("</span>")[:5]] == ["Fonte · usina", "Str.", "Ac.", "Trk.", "ETM"]
    assert "Em laranja quando o acompanhamento não é igual" in cab and "sem OS" in cab
    assert ".lado .cab{position:sticky;top:0;z-index:3;background:var(--fundo);" in TPL


def test_todas_as_fontes_segue_preta_e_mais_alta():
    assert ".lado .f.todas{background:#000;border-color:#000;" in TPL
    assert ".lado .f .g{height:34px;" in TPL and ".lado .f.todas .g{height:42px;" in TPL       # uns 20% mais alta que a fonte


def test_as_marcas_de_clicado_do_pulso_sairam():
    assert 'CLICADAS.add("g|' not in TPL and 'CLICADAS.add("u|' not in TPL
    assert 'if (ABA === "etm") CLICADAS.add("e|" + SEL.u);' in TPL            # a da aba ETM é a única que alguém lê
