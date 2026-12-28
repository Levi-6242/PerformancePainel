# -*- coding: utf-8 -*-
"""A ficha da usina na Sala de controle: a aba Ocorrências completa, sem a "Falhas do mês", e os botões no título (27/12/2026).

Levi: "Eu acho que as abas Falhas do mês é basicamente a mesma coisa de ocorrências. Eu acho que essa falhas do mês está
até defasado em relação a ocorrências"; "Os botões criar OS e prontuário da usina tem que ficar em cima, em paralelo com o
título, não ocupando espaço das abas, certo?".

As duas abas saem do mesmo pacote, mas a Ocorrências da ficha era mais pobre que o feed da visão geral: só o mês corrente,
80 linhas no máximo, sem a OS, sem Desconsiderar e sem Excel. Ela ganhou tudo isso com as peças do feed, então o que se
prova aqui é a LIGAÇÃO: a tela inteira roda no node (tests/ferramentas/sala_no_node.js) e o teste clica no que ela
desenhou. Nenhum pedido sai da máquina."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from jinja2 import Environment, FileSystemLoader

import sala_controle as S

RAIZ = Path(__file__).resolve().parents[1]
MODELOS = RAIZ / "plataforma" / "templates"
TPL = (MODELOS / "sala_controle.html").read_text(encoding="utf-8")
AGORA = "2026-12-27T16:00:00"


# ── o tempo real e os pacotes de falhas de mentira ──────────────────────────────────────────────────────────────────
def _usina(nome, pid):
    return {"usina": nome, "plant_id": pid, "status": "ok", "strings_faltando": 0, "strings_acomp": 0, "strings_nao_rec": 0, "trk_parados": 0,
            "trk_com_os": 0, "etm": [], "etm_alarmes": [], "qtd_inversores": 2, "inv_off": 0, "carteira": "Thopen"}


ENTRADA = {"ttl_s": 300, "cache_ts": "15:55", "grupos": [
    {"fonte_id": "thopen-pv", "cliente": "Thopen", "fonte": "API PV", "usinas": [_usina("Usina A", 101), _usina("Usina B", 102)]},
    {"fonte_id": "apolo", "cliente": "Apolo", "fonte": "Apolo", "usinas": [_usina("Usina C", 301)]}]}


def _ep(inv, s, ini, fim="", kwh=10, pid="101", usina="Usina A", ult="2026-12-27", **k):
    d0 = ini[:10]
    return dict({"chave": f"pv|{pid}|{inv}|{s}|{d0}", "fonte": "pv", "plant_id": pid, "cliente": "Thopen", "usina": usina, "inversor": inv,
                 "string": s, "inicio": ini, "fim": fim, "d0": d0, "d1": fim[:10] or ult, "dias": 1, "h_sol": 5.5, "perda_kwh": kwh,
                 "flags": [], "estado": "voltou" if fim else "em_aberto"}, **k)


def _trk(t, ini, fim="", kwh=12.3, pid="101", usina="Usina A", fonte="pv", cliente="Thopen", **k):
    d0 = ini[:10]
    return dict({"chave": f"{fonte}|{pid}|{t}|{d0}", "fonte": fonte, "plant_id": pid, "cliente": cliente, "usina": usina, "tracker": t, "inicio": ini,
                 "fim": fim, "h_sol": 10.5, "desvio_pico": 31.2, "perda_kwh": kwh, "cronico": False, "visto_ate": d0, "sem_com_desde": None,
                 "estado": "voltou" if fim else "em_aberto", "flags": [], "dias": [[d0, "07:00", "18:00", 10.5, kwh, "sim"]]}, **k)


def _pacote(mes, episodios, paradas, mudos=(), **k):
    fim = "2026-12-27" if mes == "2026-12" else mes + "-30"
    dias = sorted({mes + "-01", fim} | {e["d0"] for e in episodios})
    return dict({"mes": mes, "meses": ["2026-09", "2026-10", "2026-11", "2026-12"], "gerado_em": "2026-12-27 15:30", "regua_ocorr": "nova",
                 "periodo": [mes + "-01", fim],
                 "strings": {"episodios": episodios, "rows": [{"dia": d, "fonte": "pv", "cliente": "Thopen", "usina": "Usina A", "plant_id": "101",
                                                               "inversor": "Inversor 1.2", "qtd": 0, "strings": "", "perda_kwh": 0} for d in dias]},
                 "trackers": {"rows": paradas, "sem_comunicacao": list(mudos), "frota_parada": []}, "strings_os": [], "trackers_os": []}, **k)


FATOR = "sem ângulo (fator 25%)"
DEZ = _pacote("2026-12", [
    _ep("Inversor 1.1", "PV2", "2026-12-01", "2026-12-02 10:00", kwh=7),                     # já vinha de antes do mês
    _ep("Inversor 1.1", "PV7", "2026-12-10 08:00", "2026-12-10 15:00", flags=["kWp: string típica (18 kWp)", "volta curta ignorada", "em aberto"]),
    _ep("Inversor 1.2", "PV3", "2026-12-20 09:10", kwh=60), _ep("Inversor 1.2", "PV4", "2026-12-20 09:15", kwh=40.4)],
    [_trk("TRK1", "2026-12-05 07:00", "2026-12-06", flags=[FATOR])]
    # 120 linhas na Usina B: cinco paradas por dia, longe umas das outras (a tolerância é de 10 min) e cada uma de um tracker
    # (o que para em muitos dias do mês o feed põe em Recorrentes, fora da lista)
    + [_trk(f"T{d}-{h}", f"2026-12-{d:02d} {h:02d}:00", f"2026-12-{d:02d} {h:02d}:30", kwh=1, pid="102", usina="Usina B") for d in range(1, 25) for h in (7, 9, 11, 13, 15)]
    + [_trk("TK 1", "2026-12-22 07:00", "2026-12-22 12:00", pid="301", usina="Usina C", fonte="apolo", cliente="Apolo")],
    [{"fonte": "pv", "plant_id": "101", "usina": "Usina A", "tracker": "TRK9", "dias": 4, "de": "2026-12-24", "ate": "2026-12-27", "segue": True}],
    strings_os=[{"data_evento": "2026-12-21", "os": "9001", "status": "Em andamento", "cliente": "Thopen", "usina": "Usina A", "plant_id": "101",
                 "inversor": "Inversor 1.2", "strings": "PV3", "qtd": 1, "origem": "citadas"}])
NOV = _pacote("2026-11", [_ep("Inversor 1.1", "PV1", "2026-11-28 10:00", ult="2026-11-30")],
              [_trk("TRK2", "2026-11-12 08:00", "2026-11-13"), _trk("T7", "2026-11-20 07:00", "2026-11-21", pid="102", usina="Usina B")])
FORA = {"ok": True, "strings": {"pv|101|Inversor 1.1|PV9|2026-12-03": {"usina": "Usina A", "inversor": "Inversor 1.1", "string": "PV9", "perda_kwh": 4,
                                                                       "por": "Fulana", "em": "2026-12-04T10:00"}},
        "trackers": {"pv|102|T99|2026-12-02": {"usina": "Usina B", "tracker": "T99", "por": "Fulana", "em": "2026-12-04T10:00"},
                     "pv|101|TRK5|2026-12-04": {},                                           # gravada antes do resumo: só a chave diz de quem é
                     "pv|101|TRK6|2026-11-04": {"usina": "Usina A", "tracker": "TRK6"}}}
PLANTA = {"inversores": [{"nome": n, "id": i, "active_power": 10, "strings": [{"id": s, "corrente": c, "status": st} for s, c, st in l]} for i, n, l in (
    (1, "Inversor 1.1", [("PV1", 8, "ativa"), ("PV2", 8, "ativa"), ("PV7", 8, "ativa")]),
    (2, "Inversor 1.2", [("PV3", 0, "sem_corrente"), ("PV4", 0, "sem_corrente")]))]}
ROTAS = {"/api/entrada/tempo-real": ENTRADA, "/api/painel/falhas?mes=2026-12": DEZ, "/api/painel/falhas?mes=2026-11": NOV,
         "/api/painel/falhas/desconsideradas": FORA, "/api/painel/falhas/vinculos": {"ok": True, "vinculos": [], "desligados": []},
         "/api/sala/chamados-trk/todas": {"ok": True, "chamados_ok": True, "chamados": {}, "por_usina": {}}, "/api/plant/101": PLANTA, "/api/plant/102": PLANTA,
         "/api/pv/trackers/101": {"tem_trackers": True, "total": 2, "parados": 1, "trackers": [{"id": "TRK1", "atual": 10, "alvo": 20, "disparidade": 10, "status": "parado"}]},
         "/api/painel/falhas/desconsiderar": {"ok": True}, "/api/sala/exportar": {"ok": True},
         # sem elas a aba diz, no recado e no Excel, que não conseguiu ler (28/12/2026)
         "/api/painel/falhas/mural": {"pronto": True, "ate": "2026-12-26", "desligamentos": []}, "/api/sala/provas": {"ok": True, "p": {}},
         "/t/performance/sala-de-controle/abaixo": {"fim": "2026-12-26", "linhas": [
             {"usina": "Usina A", "inversor": "Inversor 1.1", "n": 3, "n_sem": 3, "pior": 0.5, "media": 0.6, "ultimo": "2026-12-26", "dias": []}]}}

# o caminho de quem usa: a lateral abre a usina, a barra troca de aba, "Todas as fontes" sai
APOIO = r"""
const naLista = (g, u) => { ABERTOS.add(g); ABERTOS.add(g + "|Thopen"); arvore(); clica(`.u[data-g="${g}"][data-u="${u}"]`); };
const ficha = async (g, u, aba) => { naLista(g, u); await espera(30); clica(`.aba[data-aba="${aba || "oc"}"]`, 0, "corpo"); await espera(230); };
const sair = async vg => { clica('.g[data-g=""]'); if (vg) clica(`.aba[data-vg="${vg}"]`, 0, "corpo"); await espera(230); };
const mes = async m => { clica(`[data-ffb="mes"][data-v="${m}"]`, 0, "corpo"); await espera(230); };
const lin = () => acha(".oc[data-oc]", "corpo").map(x => x.filhos.filter(f => typeof f !== "string").map(f => f.texto.replace(/\s+/g, " ").trim()));
const tem = s => acha(s, "corpo").length, pediu = s => PEDIDOS.filter(p => p[1].includes(s));
"""


def _sala(roteiro, rotas=None, grava=True, agora=AGORA):
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    _sala.n = getattr(_sala, "n", 0) + 1
    entrada = {"pagina": Environment(loader=FileSystemLoader(str(MODELOS))).get_template("sala_controle.html").render(), "agora": agora,
               "grava": grava, "rotas": dict(ROTAS, **(rotas or {})), "roteiro": APOIO + roteiro}
    arq = _sala.pasta / f"sala{_sala.n}.json"
    arq.write_text(json.dumps(entrada, ensure_ascii=False), encoding="utf-8")
    p = subprocess.run([node, str(RAIZ / "tests" / "ferramentas" / "sala_no_node.js"), str(arq)], capture_output=True, text=True,
                       encoding="utf-8", timeout=60, stdin=subprocess.DEVNULL)
    assert p.returncode == 0, p.stderr[:3000]
    return json.loads(p.stdout)


@pytest.fixture(autouse=True)
def _pasta(tmp_path):
    _sala.pasta = tmp_path


# ── 1. a "Falhas do mês" sai só da ficha ────────────────────────────────────────────────────────────────────────────
def test_a_falhas_do_mes_sai_da_ficha_e_fica_na_visao_geral():
    r = _sala("""clica('.aba[data-vg="fal"]', 0, "corpo"); const o = {geral: !ELS.falmes.hidden, src: ELS.falmesq.src};
      await ficha("thopen-pv", "Usina A"); o.abas = acha(".aba[data-aba]", "corpo").map(x => x.dataset.aba); o.quadro = [];
      for (const a of o.abas) { clica(`.aba[data-aba="${a}"]`, 0, "corpo"); o.quadro.push(ELS.falmes.hidden); }
      await sair(); o.volta = !ELS.falmes.hidden; return o;""")
    assert r["geral"] is True and "/painel/falhas?embed=1" in r["src"]
    assert "oc" in r["abas"] and "fal" not in r["abas"] and "Falhas do mês" not in TPL[TPL.index('let h = `<div class="abas">'):].split("\n")[0]
    assert set(r["quadro"]) == {True}                                     # o quadro não aparece embaixo de nenhuma aba da ficha
    assert r["volta"] is True                                             # e volta com a visão geral


# ── 2. os botões ao lado do título ──────────────────────────────────────────────────────────────────────────────────
def test_criar_os_e_prontuario_ficam_a_direita_do_titulo():
    r = _sala("""const alto = () => acha("button, a", "acoesU").map(x => x.texto), o = {fora: $("acoesU").innerHTML};
      await ficha("thopen-pv", "Usina A", "str"); o.str = alto(); o.barra = acha(".abas", "corpo")[0].filhos.filter(x => typeof x !== "string").map(x => x.classes.includes("aba"));
      o.href = acha("a", "acoesU")[0].atrib.href; clica(".selinv", 0, "corpo"); o.marcado = alto();
      clica('.aba[data-aba="oc"]', 0, "corpo"); clica("[data-criaros-topo]", 0, "acoesU"); o.recado = ELS.toast.textContent;
      await sair(); o.saiu = $("acoesU").innerHTML; return o;""")
    assert r["fora"] == "" and r["saiu"] == ""                            # só com a usina aberta
    assert r["str"] == ["Criar OS", "Prontuário da usina"] and r["marcado"] == ["Criar OS (1)", "Prontuário da usina"]
    assert r["href"] == "/t/comando/usinas/abrir?nome=Usina%20A"
    assert r["barra"] and all(r["barra"])                                 # na barra ficaram só as abas
    assert "A OS sai do que estiver separado" in r["recado"]              # o botão do alto segue agindo pela aba aberta
    # à direita do título, na linha dele (a div que existia vazia)
    topo = TPL[TPL.index('<div class="topo">'):TPL.index('<div class="toast" id="toast"')]
    assert topo.index("</h1>") < topo.index('<div id="acoesU"></div>')


def test_quem_so_le_ve_o_prontuario_e_nao_o_criar_os():
    r = _sala("""await ficha("thopen-pv", "Usina A"); const o = {alto: acha("button, a", "acoesU").map(x => x.texto), linhas: lin().length,
        acoes: tem("[data-ocos]") + tem("[data-fddesc]"), os: tem("[data-fdos]"), excel: tem('[data-exp="oc"]')};
      clica("[data-fdos]", 1, "corpo"); o.cartao = tem(".ocard"); o.ligar = tem("[data-osdig]") + tem("[data-osdesl]"); return o;""", grava=False)
    assert r == {"alto": ["Prontuário da usina"], "linhas": 5, "acoes": 0, "os": 5, "excel": 1, "cartao": 1, "ligar": 0}


def test_com_item_separado_o_criar_os_acompanha_o_limpar():
    """O do título some ao rolar. Nas Strings a faixa do rodapé já tem o Criar OS; em Trackers e em Abaixo dos demais ele se
    repete ao lado do Limpar, na faixa que gruda embaixo das abas. Sem nada separado, só a dica."""
    r = _sala("""const faixa = () => acha(".dica", "corpo").map(x => [x.classes.includes("barrafix"), x.querySelectorAll("button").map(b => b.texto)]);
      const o = {}; for (const [a, conj, id] of [["trk", MARCT, "TRK1"], ["bx", MARCB, "Inversor 1.1"]]) {
        if (SEL.u) clica(`.aba[data-aba="${a}"]`, 0, "corpo"); else await ficha("thopen-pv", "Usina A", a);
        await espera(50); o[a] = [faixa()]; conj.add(id); desenhar(); o[a].push(faixa()); clica("[data-limpam]", 0, "corpo"); o[a].push(conj.size, faixa()); }
      return o;""")
    for aba in ("trk", "bx"):
        sem, com, sobrou, limpo = r[aba]
        assert sem == limpo == [[False, []]] and sobrou == 0, aba
        assert com == [[True, ["Limpar", "Criar OS (1)"]]], aba


def test_o_estilo_novo_nao_mexe_nas_regras_gerais():
    """A folha da Sala vai junto para a Strings e trackers e para o mural da ronda (`_sala_css`): `.topo` e `.oc` ficam como
    estavam, e o que é da ficha entra por nome próprio."""
    assert ".topo{display:flex;justify-content:space-between;align-items:flex-start;gap:12px}" in TPL
    assert ".oc{display:grid;grid-template-columns:118px minmax(0,1.5fr) minmax(0,1.2fr) 150px 96px auto;" in TPL
    css = TPL[:TPL.index("</style>")]
    assert "#acoesU{" in css and ".ocu .oc{" in css
    # a única regra nova com `.topo` só vale onde os botões existem
    assert [m for m in re.findall(r"\.topo[^{,}]*", css) if m not in (".topo",)] == [".topo:has(#acoesU:not(:empty))"]


# ── 3. a lista da ficha ─────────────────────────────────────────────────────────────────────────────────────────────
def test_a_lista_do_mes_com_a_os_e_as_acoes_na_linha():
    r = _sala("""await ficha("thopen-pv", "Usina A"); const o = {lin: lin(), n: acha('.aba[data-aba="oc"]', "corpo")[0].texto, avisos: acha(".ocn", "corpo").map(x => x.texto),
        meses: acha('[data-ffb="mes"]', "corpo").map(x => [x.texto, x.classes.includes("on")]), cab: acha(".oc", "corpo")[0].filhos.filter(f => typeof f !== "string").map(f => f.texto)};
      clica("[data-ocab]", 0, "corpo"); o.ab = lin().length; clica("[data-ocab]", 0, "corpo");
      clica(".oc[data-oc]", 0, "corpo"); o.aberta = acha(".ocx", "corpo").map(x => x.texto.replace(/\\s+/g, " ").trim()); return o;""")
    assert r["cab"] == ["Quando", "Equipamento", "O que foi", "Até quando", "Perda · OS", "OS", "Como ficou", ""]
    # a coluna "Como ficou" é o gráfico guardado (27/12/2026, `test_sala_prova_27_12.py`); aqui não há nenhum
    assert [l.pop(6) for l in r["lin"]] == ["sem leitura"] + ["sem curva guardada"] * 4
    assert r["lin"] == [
        ["24/12", "TRK9", "1 tracker sem comunicação", "em aberto há 3 dias", "—", "sem OS", "Criar OS"],                     # sem comunicação não está na conta
        ["20/12 09:10", "Inv. 1.2 (st. 3, 4)", "2 strings sem corrente", "em aberto há 7 dias", "100 kWh", "OS 9001", "Criar OSDesconsiderar"],
        ["10/12 08:00", "Inv. 1.1 (st. 7)", "1 string sem corrente", "10/12 15:00", "10 kWh", "sem OS", "Criar OSDesconsiderar"],
        ["05/12 07:00", "TRK1", "1 tracker parado", "06/12 hora na curva", "≈ 12 kWh", "sem OS", "Criar OSDesconsiderar"],
        ["01/12 ou antes", "Inv. 1.1 (st. 2)", "1 string sem corrente", "02/12 10:00", "7 kWh", "sem OS", "Criar OSDesconsiderar"]]
    assert r["n"] == "Ocorrências2" and r["ab"] == 2
    assert r["meses"] == [["dez/2026", True], ["nov/2026", False], ["out/2026", False], ["set/2026", False]]
    assert any("OS 9001" in a and "a string 4 está parada sem estar em nenhuma OS" in a.replace("Inv. 1.2: ", "") for a in r["avisos"])      # o aviso da OS de string segue
    assert len(r["aberta"]) == 1 and "TRK9" in r["aberta"][0]             # o clique na linha segue abrindo o gráfico (aqui, a tabela dos mudos)


def test_o_recado_e_uma_linha_curta_e_o_resto_vai_na_dica():
    """Levi: "menos é mais"; o recado nunca em cima do filtro. A contagem e a hora do pacote ficam à vista, embaixo dele."""
    r = _sala("""await ficha("thopen-pv", "Usina A"); const f = acha(".fres", "corpo"), c = $("corpo").innerHTML;
      return {t: f.map(x => x.texto.trim()), dica: f[0].atrib.title, ordem: c.indexOf('class="ffil"') < c.indexOf('class="fres"'), mais: tem(".mais")};""")
    assert r["t"] == ["5 ocorrências · 2 em aberto · falhas do mês de 27/12 às 15:30"] and r["ordem"] and r["mais"] == 0
    for parte in ("10 min", "≈", "sem comunicação", "gráfico"):
        assert parte in r["dica"], parte
    # o pacote que parou de sair diz isso também aqui
    r = _sala("""await ficha("thopen-pv", "Usina A"); return acha(".fres", "corpo")[0].texto;""", agora="2026-12-27T18:00:00")
    assert r.strip().endswith("falhas do mês de 27/12 às 15:30 (atrasadas)")


def test_escolher_o_mes_na_ficha():
    """Os mesmos até 4 meses do feed. No mês fechado não há Criar OS, Desconsiderar nem o aviso da OS de string (eles leem o
    mês corrente), a OS segue à vista, e o que se escolheu na ficha não fica escolhido no feed."""
    r = _sala("""await ficha("thopen-pv", "Usina A"); const o = {};
      ROTAS["/api/painel/falhas?mes=2026-11"] = (p => () => new Promise(ok => setTimeout(() => ok(p), 200)))(ROTAS["/api/painel/falhas?mes=2026-11"]);
      clica('[data-ffb="mes"][data-v="2026-11"]', 0, "corpo"); o.lendo = texto("corpo").includes("Lendo as ocorrências de nov/2026"); await espera(500);
      o.lin = lin(); o.fres = acha(".fres", "corpo")[0].texto.trim(); o.acoes = tem("[data-ocos]") + tem("[data-fddesc]") + tem(".ocn") + tem("[data-descdev]");
      o.n = acha('.aba[data-aba="oc"]', "corpo")[0].texto; o.soab = acha("[data-ocab]", "corpo")[0].texto; clica("[data-ocab]", 0, "corpo"); o.ab = lin().length; clica("[data-ocab]", 0, "corpo");
      clica(".aba[data-aba=\\"trk\\"]", 0, "corpo"); clica(".aba[data-aba=\\"oc\\"]", 0, "corpo"); o.fica = lin().length; o.pedidos = pediu("falhas?mes=2026-11").length;
      clica("[data-fdos]", 0, "corpo"); o.cartao = tem(".ocard"); await sair("oc"); o.feed = [FEED.mes, tem(".ocard"), tem(".fd[data-fd]")];
      await ficha("thopen-pv", "Usina A"); await mes("2026-11"); naLista("apolo", "Usina C"); clica('.aba[data-aba="oc"]', 0, "corpo"); o.outra = [OC.mes, lin().length];
      return o;""")
    assert r["lendo"] is True
    assert [l.pop(6) for l in r["lin"]] == ["sem curva guardada"] * 2
    assert r["lin"] == [["28/11 10:00", "Inv. 1.1 (st. 1)", "1 string sem corrente", "seguia no fim do mês", "10 kWh", "sem OS"],
                        ["12/11 08:00", "TRK2", "1 tracker parado", "13/11 hora na curva", "12 kWh", "sem OS"]]
    assert r["fres"] == "2 ocorrências · 1 seguia no fim do mês" and r["soab"] == "Seguiam no fim do mês" and r["ab"] == 1
    assert r["acoes"] == 0 and r["n"] == "Ocorrências2"                   # o número da aba é sempre o de agora
    assert r["fica"] == 2 and r["pedidos"] == 1 and r["cartao"] == 1      # trocar de aba mantém o mês, e o pacote é lido uma vez só
    assert r["feed"][:2] == ["", 0] and r["feed"][2] > 0
    assert r["outra"] == ["", 1]                                          # a usina seguinte abre no mês corrente


def test_a_ocorrencia_clicada_na_aba_usina_abre_no_mes_corrente():
    """O mural da aba Usina é do mês corrente. Com a Ocorrências deixada em novembro, o clique nele abria a lista de novembro,
    sem a linha clicada."""
    r = _sala("""await ficha("thopen-pv", "Usina A"); await mes("2026-11"); clica('.aba[data-aba="us"]', 0, "corpo"); await espera(230);
      const o = {n: tem("[data-usoc]")}; clica("[data-usoc]", 0, "corpo"); await espera(230); o.mes = OC.mes; o.aberta = acha(".oc.on", "corpo").length; o.lin = lin().length;
      await mes("2026-11"); clica('.aba[data-aba="us"]', 0, "corpo"); await espera(230); clica('.btnl[data-kpi="oc"]', 0, "corpo"); await espera(230); o.todas = OC.mes; return o;""")
    assert r["n"] >= 2 and r["mes"] == "" and r["aberta"] == 1 and r["lin"] == 5
    assert r["todas"] == ""


def test_sem_o_pacote_de_falhas_o_abaixo_dos_demais_nao_para_a_volta():
    """Sem o pacote do mês não há de quem é cada usina (`D.donoDe`): a leitura do Abaixo dos demais quebrava no meio e a tela
    deixava de se redesenhar naquela volta."""
    r = _sala("""await espera(260); const o = {}; try { await lerAbaixo(); } catch (e) { o.erro = String(e); } o.baixos = (D.baixos || []).length;
      await ficha("thopen-pv", "Usina A", "us"); o.mural = texto("corpo"); o.oc = tem('.d-kpi[data-kpi="oc"]'); return o;""", rotas={"/api/painel/falhas?mes=2026-12": None})
    assert r["baixos"] == 1 and "erro" not in r
    # e o mural da aba Usina não diz "nenhuma ocorrência" do que ninguém leu
    assert "Não consegui ler as falhas do mês agora" in r["mural"] and "Nenhuma" not in r["mural"] and r["oc"] == 0


def test_o_mes_que_nao_leu_se_tenta_de_novo_no_clique():
    """O erro da leitura ficava guardado: o mês só voltava recarregando a página. Vale para o feed, que usa a mesma peça."""
    r = _sala("""const url = "/api/painel/falhas?mes=2026-11", p = ROTAS[url], o = {}; delete ROTAS[url]; await ficha("thopen-pv", "Usina A"); await mes("2026-11");
      o.erro = acha(".aviso", "corpo").map(x => x.texto); o.sobra = tem(".fres") + tem('[data-exp="oc"]'); desenhar(); await espera(230); o.sozinho = pediu(url).length;
      ROTAS[url] = p; await mes("2026-11"); o.lin = lin().length; o.pedidos = pediu(url).length;
      delete FEEDM["2026-11"]; delete ROTAS[url]; await sair("oc"); await mes("2026-11"); o.feed = tem(".fd[data-fd]"); ROTAS[url] = p; await mes("2026-11"); o.feed2 = tem(".fd[data-fd]"); return o;""")
    assert len(r["erro"]) == 1 and r["erro"][0].startswith("Não consegui ler nov/2026: ") and r["erro"][0].endswith("Clique no mês para tentar de novo.")
    assert r["sobra"] == 0 and r["sozinho"] == 1                          # sem contagem inventada, e sem pedir de novo sozinho
    assert r["lin"] == 2 and r["pedidos"] == 2 and r["feed"] == 0 and r["feed2"] == 3


def test_sem_ler_o_pacote_nao_se_diz_nenhuma():
    """Sem dado não se inventa: o pacote do mês que não foi lido não é "0 ocorrências" nem "nenhuma string sem corrente"."""
    r = _sala("""await ficha("thopen-pv", "Usina A"); return {t: texto("corpo"), sobra: tem(".fres") + tem('[data-exp="oc"]') + tem(".oc")};""",
              rotas={"/api/painel/falhas?mes=2026-12": None, "/t/performance/sala-de-controle/abaixo": {"linhas": []}})
    assert "Não consegui ler as falhas do mês agora" in r["t"] and "Nenhuma" not in r["t"] and r["sobra"] == 0


def test_a_lista_vazia_diz_por_que():
    r = _sala("""const o = [], ve = () => o.push([acha(".fres", "corpo")[0].texto.trim(), acha(".aviso", "corpo").map(x => x.texto), tem('[data-exp="oc"]')]);
      naLista("apolo", "Usina C"); clica('.aba[data-aba="oc"]', 0, "corpo"); await espera(230); clica("[data-ocab]", 0, "corpo"); ve(); clica("[data-ocab]", 0, "corpo"); await mes("2026-11"); ve(); return o;""")
    assert r == [["1 ocorrência · 0 em aberto · falhas do mês de 27/12 às 15:30", ["Nenhuma ocorrência em aberto."], 0],
                 ["0 ocorrências · 0 seguiam no fim do mês", ["Nenhuma string sem corrente nem tracker parado registrado nesta usina em nov/2026."], 0]]


def test_o_cadastro_incompleto_segue_a_vista_na_ficha():
    """Aparecida do Taboado, 27/12/2026: 16 entradas sem corrente em 2 inversores fora do cadastro e nenhuma ocorrência. Na
    ficha só a Falhas do mês as mostrava; sem ela, a aba diria "nenhuma string sem corrente". Entra a mesma linha do feed."""
    sem_kwp = [_ep("Inversor 2", f"Ipv{i}", "2026-12-12", pid="301", usina="Usina C", fonte="apolo", cliente="Apolo", flags=["sem kWp"]) for i in (1, 2, 3)]
    r = _sala("""const nota = () => acha("[data-cadver]", "corpo").map(x => x.texto), o = {}; naLista("apolo", "Usina C"); clica('.aba[data-aba="oc"]', 0, "corpo"); await espera(230);
      o.nota = nota(); o.aviso = acha(".aviso", "corpo").map(x => x.texto); clica("[data-cadver]", 0, "corpo"); o.cab = acha("th", "corpo").map(x => x.texto); o.lin = acha("tr[data-pu]", "corpo")[0].querySelectorAll("td").map(x => x.texto);
      clica("tr[data-pu]", 0, "corpo"); o.aba = [SEL.u, ABA]; await ficha("thopen-pv", "Usina A"); o.outra = nota(); await sair("oc"); o.geral = nota(); return o;""",
              rotas={"/api/painel/falhas?mes=2026-12": _pacote("2026-12", sem_kwp + [_ep("Inversor 1.1", "PV7", "2026-12-10 08:00", "2026-12-10 15:00")], [])})
    assert r["nota"] == ["Cadastro incompleto: 3 entradas sem corrente em 1 inversor, fora das ocorrências"]
    assert r["aviso"] == ["Nenhuma outra string sem corrente nem tracker parado registrado nesta usina neste mês."]
    assert r["cab"] == ["Inversor", "Entradas sem corrente", "O que falta no cadastro", "Desde"] and r["lin"] == ["2", "3", "Usina e inversor fora do cadastro (sem kWp)", "12/12"]
    assert r["aba"] == ["Usina C", "dp"] and r["outra"] == []              # a linha leva ao De-para; a usina sem o problema não ganha nada
    assert r["geral"] == ["Cadastro incompleto: 3 entradas sem corrente em 1 inversor de 1 usina, fora das ocorrências"]      # o feed segue como era


def test_a_etiqueta_abre_o_cartao_da_os_e_liga_pelo_numero():
    r = _sala("""ROTAS["/api/painel/falhas/vinculos"] = (u, c) => c ? {ok: true, desligados: [], vinculos: c.itens.map(x => Object.assign({origem: "forcado"}, x))} : {ok: true, vinculos: [], desligados: []};
      await ficha("thopen-pv", "Usina A"); clica("[data-fdos]", 1, "corpo"); const o = {n: tem(".ocard"), cartao: acha(".ocard", "corpo")[0].texto, fechadas: tem(".ocx")};
      const no = acha("[data-osdig]", "corpo")[0]; no.value = "12345"; evento("input", no); clica("[data-osliga]", 0, "corpo"); await espera(250);
      o.env = pediu("falhas/vinculos").filter(p => p[0] === "POST").map(p => p[2].itens); o.os = lin()[1][5]; clica("[data-fdos]", 1, "corpo"); o.fechou = tem(".ocard"); return o;""")
    assert r["n"] == 1 and "OS 9001" in r["cartao"] and "Em andamento" in r["cartao"] and r["fechadas"] == 0     # a etiqueta não abre o gráfico
    assert r["env"] == [[{"tipo": "strings", "fonte": "pv", "plant_id": "101", "equipamento": "Inversor 1.2", "dia_inicio": "2026-12-20", "os": 12345, "decisao": "vincular"}]]
    assert r["os"] == "OS 9001 +1" and r["fechou"] == 0


def test_desconsiderar_e_devolver_so_as_desta_usina():
    r = _sala("""ROTAS["/api/painel/falhas/desconsiderar"] = (u, c) => { const l = ROTAS["/api/painel/falhas/desconsideradas"][c.tipo];
        c.chaves.forEach(k => { if (c.desconsiderar) l[k] = c.resumos[k]; else delete l[k]; }); return {ok: true}; };
      await ficha("thopen-pv", "Usina A"); const o = {nota: acha("[data-descver]", "corpo").map(x => x.texto)};
      clica("[data-fddesc]", 0, "corpo"); o.env = pediu("falhas/desconsiderar").filter(p => p[0] === "POST").map(p => p[2]); o.some = lin().map(l => l[0]); await espera(250);
      o.nota2 = acha("[data-descver]", "corpo")[0].texto; clica("[data-descver]", 0, "corpo");
      const t = acha("table", "corpo")[0]; o.cab = t.querySelectorAll("th").map(x => x.texto); o.tab = t.querySelectorAll("tbody")[0].querySelectorAll("tr").map(x => x.querySelectorAll("td").slice(0, 2).map(y => y.texto));
      clica("[data-descdev]", acha("[data-descdev]", "corpo").findIndex(x => x.dataset.descdev.includes("PV3")), "corpo"); await espera(250); o.volta = lin().map(l => l[1]);
      await mes("2026-11"); o.nov = [acha("[data-descver]", "corpo").map(x => x.texto), tem("[data-descdev]")];
      await sair("oc"); o.geral = acha("[data-descver]", "corpo").map(x => x.texto); return o;""")
    assert r["nota"] == ["Desconsideradas: 2 paradas fora da conta de dez/2026"]           # a da Usina B fica de fora
    assert [(e["tipo"], e["chaves"], e["desconsiderar"]) for e in r["env"]] == [
        ("strings", ["pv|101|Inversor 1.2|PV3|2026-12-20", "pv|101|Inversor 1.2|PV4|2026-12-20"], True)]
    assert r["some"] == ["24/12", "10/12 08:00", "05/12 07:00", "01/12 ou antes"]          # some na hora, sem esperar o pacote
    assert r["nota2"] == "Desconsideradas: 4 paradas fora da conta de dez/2026"
    assert "Usina" not in r["cab"] and sorted(l[0] for l in r["tab"]) == ["Inv. 1.1 · PV9", "Inv. 1.2 · PV3", "Inv. 1.2 · PV4", "TRK5"]
    assert "Inv. 1.2 (st. 3)" in r["volta"]
    assert r["nov"] == [["Desconsideradas: 1 parada fora da conta de nov/2026"], 0]        # o mês fechado não é remontado: só mostra
    assert r["geral"] == ["Desconsideradas: 4 paradas fora da conta de dez/2026"]          # o feed segue com as de todas as usinas


def test_mostrar_mais_no_lugar_do_corte_de_80():
    r = _sala("""await ficha("thopen-pv", "Usina B"); const o = {n: [lin().length], pe: [acha(".fmais", "corpo")[0].texto.trim()]};
      for (let i = 0; i < 2; i++) { clica("[data-fdmais]", 0, "corpo"); o.n.push(lin().length); } o.fim = tem(".fmais");
      // a ocorrência aberta por outra tela (a última do mês) aparece mesmo fora do corte
      OC.n = 50; OC.aberta = ocorrenciasDe(usinas()[0]).pop().k; desenhar(); o.aberta = [tem(".oc.on"), lin().length]; return o;""")
    assert r["n"] == [50, 100, 120] and r["pe"] == ["Mostrar mais 5050 de 120"] and r["fim"] == 0
    assert r["aberta"] == [1, 120]


# ── 4. o Excel ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _planilha(corpo):
    wb, arquivo = S.planilha(corpo)
    return arquivo, {ws.title: [list(l) for l in ws.iter_rows(values_only=True)] for ws in wb.worksheets}


def test_baixar_excel_leva_a_lista_inteira_do_mes_e_do_filtro():
    r = _sala("""const baixa = async () => { clica('[data-exp="oc"]', 0, "corpo"); await espera(20); return pediu("sala/exportar").pop()[2]; }, o = {};
      await ficha("thopen-pv", "Usina A"); o.dez = await baixa(); clica("[data-ocab]", 0, "corpo"); o.ab = await baixa(); clica("[data-ocab]", 0, "corpo");
      await mes("2026-11"); o.nov = await baixa(); await sair(); await ficha("thopen-pv", "Usina B"); o.b = await baixa(); return o;""")
    arq, ab = _planilha(r["dez"])
    assert arq == "Ocorrências Usina A 2026-12.xlsx" and list(ab) == ["Ocorrências", "Equipamentos"]
    cab, *linhas = ab["Ocorrências"]
    d = [dict(zip(cab, l)) for l in linhas]
    assert [x["Data"] for x in d] == ["24/12/2026", "20/12/2026", "10/12/2026", "05/12/2026", "01/12/2026"]
    assert d[1] == {"Data": "20/12/2026", "Hora": "09:10", "Já vinha de antes": None, "Equipamento": "Inv. 1.2 (st. 3, 4)", "O que foi": "2 strings sem corrente",
                    "Situação": "em aberto", "Voltou em": None, "Hora da volta": None, "Perda (kWh)": 100.4, "Estimada (kWh)": None, "OS": "9001", "Situação da OS": "Em andamento"}
    assert (d[2]["Situação"], d[2]["Voltou em"], d[2]["Hora da volta"], d[2]["OS"]) == ("voltou", "10/12/2026", "15:00", "sem OS")
    assert (d[3]["Voltou em"], d[3]["Hora da volta"], d[3]["Estimada (kWh)"]) == ("06/12/2026", None, 12.3)      # sem hora lida não se inventa hora
    assert d[4]["Já vinha de antes"] == "sim" and d[4]["Hora"] is None
    assert d[0]["Perda (kWh)"] is None and d[0]["Situação"] == "em aberto"                 # sem leitura não há perda: vazio, nunca 0
    cab, *linhas = ab["Equipamentos"]
    e = {x["Equipamento"]: x for x in (dict(zip(cab, l)) for l in linhas)}
    assert set(e) == {"TRK9", "Inversor 1.2 PV3", "Inversor 1.2 PV4", "Inversor 1.1 PV7", "TRK1", "Inversor 1.1 PV2"}
    assert (e["TRK1"]["Sol parado (h)"], e["TRK1"]["Desvio de pico (°)"], e["TRK1"]["Perda (kWh)"]) == (10.5, 31.2, 12.3)
    assert e["TRK1"]["Avisos da conta"] == FATOR and e["TRK9"]["Perda (kWh)"] is None and e["TRK9"]["Sol parado (h)"] is None
    assert (e["Inversor 1.2 PV3"]["Sol parado (h)"], e["Inversor 1.2 PV3"]["Desvio de pico (°)"], e["Inversor 1.2 PV3"]["Inversor"]) == (5.5, None, "Inversor 1.2")
    assert e["Inversor 1.1 PV7"]["Avisos da conta"] == "volta curta ignorada" and [x["Tipo"] for x in e.values()].count("Tracker sem comunicação") == 1
    assert not any("<" in str(c) for t in ab.values() for l in t for c in l if c)           # texto, nunca a marcação da tela
    assert len(_planilha(r["ab"])[1]["Ocorrências"]) == 1 + 2                              # o filtro da tela vale na planilha
    arq, ab = _planilha(r["nov"])
    assert arq == "Ocorrências Usina A 2026-11.xlsx" and [l[5] for l in ab["Ocorrências"][1:]] == ["seguia no fim do mês", "voltou"]
    assert len(_planilha(r["b"])[1]["Ocorrências"]) == 1 + 120                             # todas, não só as 50 à vista


def test_a_os_que_nao_foi_lida_nao_sai_como_sem_os():
    """A OS do tracker vem do livro de chamados do Nexus: sem ele (ou ainda lendo), "sem OS" seria chute."""
    r = _sala("""const planilha = async () => { clica('[data-exp="oc"]', 0, "corpo"); await espera(20); const a = pediu("sala/exportar").pop()[2].abas[0], i = a.cabecalho.indexOf("OS"); return [lin().map(l => l[5]), a.linhas.map(l => l[i])]; };
      await ficha("thopen-pv", "Usina A"); const o = {fora: await planilha()};
      FEEDCH = {mes: null, d: null, lendo: false, erro: "", velho: false}; ROTAS["/api/sala/chamados-trk/todas"] = () => new Promise(() => {}); OSVER++; desenhar(); o.lendo = await planilha(); return o;""",
              rotas={"/api/sala/chamados-trk/todas": {"ok": True, "chamados_ok": False, "motivo": "o Nexus não respondeu"}})
    assert r["fora"] == [["OS ?", "OS 9001", "sem OS", "OS ?", "sem OS"], ["não lida", "9001", "sem OS", "não lida", "sem OS"]]
    assert r["lendo"] == [["…", "OS 9001", "sem OS", "…", "sem OS"], ["não lida", "9001", "sem OS", "não lida", "sem OS"]]


def test_a_os_que_o_pacote_nao_traz_tambem_nao():
    """Os pacotes de outubro e de novembro/2026 são de antes do `trackers_os` (14/12/2026): 2.547 das 2.548 linhas de tracker de
    novembro saíam "sem OS", e ninguém tinha procurado. O livro de vínculos fora do ar dava o mesmo, em toda linha."""
    pede = """const planilha = async () => { clica('[data-exp="oc"]', 0, "corpo"); await espera(20); const a = pediu("sala/exportar").pop()[2].abas[0], i = a.cabecalho.indexOf("OS"); return [lin().map(l => l[5]), a.linhas.map(l => l[i])]; };
      await ficha("thopen-pv", "Usina A"); """
    antigo = {k: v for k, v in NOV.items() if k != "trackers_os"}
    r = _sala(pede + """await mes("2026-11"); return await planilha();""", rotas={"/api/painel/falhas?mes=2026-11": antigo})
    assert r == [["sem OS", "OS ?"], ["sem OS", "não lida"]]                 # a string segue: as OS dela o pacote traz
    r = _sala(pede + "return await planilha();", rotas={"/api/painel/falhas/vinculos": None})
    assert r == [["OS ?", "OS 9001", "OS ?", "OS ?", "OS ?"], ["não lida", "9001", "não lida", "não lida", "não lida"]]


def test_a_volta_sem_hora_do_pacote_antigo_nao_ganha_hora():
    """Até novembro/2026 o pacote gravava o nascer do sol no fim da string que amanhecia com corrente: 276 das 509 linhas do Excel
    de novembro levavam em "Hora da volta" uma hora que ninguém leu."""
    velho = lambda s, ini, fim, motivo: _ep("Inversor 1.1", s, ini, fim, estado=None, fim_motivo=motivo)      # noqa: E731
    pac = _pacote("2026-11", [velho("PV1", "2026-11-05 10:00", "2026-11-06 06:00", "voltou de madrugada"), velho("PV2", "2026-11-10 10:00", "2026-11-14 06:00", "voltou entre varreduras"),
                              velho("PV3", "2026-11-20 10:00", "2026-11-20 14:35", "voltou")], [], regua_ocorr=None)
    r = _sala("""await ficha("thopen-pv", "Usina A"); await mes("2026-11"); clica('[data-exp="oc"]', 0, "corpo"); await espera(20);
      const c = pediu("sala/exportar").pop()[2]; return {tela: lin().map(l => l[3]), corpo: c};""", rotas={"/api/painel/falhas?mes=2026-11": pac})
    assert r["tela"] == ["20/11 14:35", "14/11 sem hora", "06/11 antes do sol"]
    ab = _planilha(r["corpo"])[1]
    assert [l[6:8] for l in ab["Ocorrências"][1:]] == [["20/11/2026", "14:35"], ["14/11/2026", None], ["06/11/2026", None]]
    assert [l[6:8] for l in ab["Equipamentos"][1:]] == [["20/11/2026", "14:35"], ["14/11/2026", None], ["06/11/2026", None]]


# ── 5. a leitura da usina não segura a lista ────────────────────────────────────────────────────────────────────────
def test_a_lista_abre_sem_esperar_a_fonte_e_a_os_de_string_espera_a_leitura():
    """A Falhas do mês abria na hora, com a usina ainda sendo lida ou com a fonte fora; a Ocorrências ficava em "Lendo esta
    usina…" (10 a 60 s na API PV) embora saia do pacote. O texto da OS de string sai da leitura: ela abre quando chegar."""
    r = _sala("""const p = ROTAS["/api/plant/101"]; let solta; ROTAS["/api/plant/101"] = () => new Promise(ok => { solta = () => ok(p); });
      await ficha("thopen-pv", "Usina A"); const o = {n: lin().length, lendo: !D.drill["Usina A"]};
      clica('[data-ocos="s"]', 0, "corpo"); o.recado = ELS.toast.textContent; o.antes = $("modal").innerHTML; solta(); await espera(700);
      o.modal = texto("modal"); o.marcados = [...MARC]; return o;""")
    assert r["n"] == 5 and r["lendo"] is True and r["antes"] == "" and "a OS abre em seguida" in r["recado"]
    assert "Criar OS" in r["modal"] and r["marcados"] == ["Inversor 1.2"]


def test_a_fonte_fora_mostra_a_lista_e_nao_vira_laco_de_pedido():
    """Com a fonte fora, abrir a linha pedia a usina de novo a cada falha, sem parar (a API PV tem cota), e o mouse que passava
    pelas linhas pedia outra vez em cada uma. Quem tenta de novo é o botão da aba Strings."""
    r = _sala("""delete ROTAS["/api/plant/101"]; await ficha("thopen-pv", "Usina A"); const o = {n: lin().length};
      const p0 = pediu("/api/plant/101").length; clica(".oc[data-oc]", 1, "corpo"); await espera(1600); o.graf = acha(".ocx", "corpo")[0].texto.trim(); o.pedidos = pediu("/api/plant/101").length - p0;
      for (const i of [1, 2, 4]) { evento("mouseover", acha(".oc[data-oc]", "corpo")[i]); await espera(450); } o.mouse = pediu("/api/plant/101").length - p0 - o.pedidos;
      clica('[data-ocos="s"]', 0, "corpo"); o.recado = ELS.toast.textContent; o.modal = $("modal").innerHTML; return o;""")
    assert r["n"] == 5 and "Não consegui ler a usina agora" in r["graf"]
    assert r["pedidos"] == 0 and r["mouse"] == 0 and r["modal"] == "" and "Tentar de novo" in r["recado"]


# ── 6. a ficha não contamina o feed, nem o contrário ────────────────────────────────────────────────────────────────
def test_o_feed_da_visao_geral_e_o_mesmo_depois_de_passar_pela_ficha():
    r = _sala("""clica('.aba[data-vg="oc"]', 0, "corpo"); await espera(250); clica("[data-fdmais]", 0, "corpo"); const foto = () => acha(".fd[data-fd]", "corpo").map(x => x.texto.replace(/\\s+/g, " ").trim()), o = {};
      clica("[data-fdos]", 0, "corpo"); clica(".fd[data-fd]", 2, "corpo"); await espera(250); o.antes = foto(); await ficha("thopen-pv", "Usina A"); o.cartao = tem(".ocard"); clica("[data-fdos]", 1, "corpo");
      await sair("oc"); o.depois = foto(); o.sobra = tem(".ocard") + tem(".ocx"); o.us = [...new Set(feedTodas(D).map(i => i.u.u))].sort(); return o;""")
    assert len(r["antes"]) == 100 and r["antes"] == r["depois"]            # as linhas e o "Mostrar mais" de antes
    assert r["cartao"] == 0 and r["sobra"] == 0 and r["us"] == ["Usina A", "Usina B", "Usina C"]


def test_o_filtro_do_feed_nao_se_perde_nem_se_mistura_com_o_mes_da_ficha():
    """A ficha usava o mês do feed: passar por uma usina devolvia o feed em dezembro com as datas de novembro ("0 ocorrências de
    2.325"), e escolher o mês na ficha apagava o período digitado no feed."""
    r = _sala("""const foto = () => ({mes: acha('.on[data-ffb="mes"]', "corpo").map(x => x.dataset.v), de: acha('[data-ff="de"]', "corpo").map(x => x.value), n: tem(".fd[data-fd]")}), o = {};
      clica('.aba[data-vg="oc"]', 0, "corpo"); await espera(250); await mes("2026-11"); feedFiltro({dataset: {ff: "de"}, value: "2026-11-15"}); await espera(100);
      o.antes = foto(); await ficha("thopen-pv", "Usina A"); o.ficha = lin().length; o.mes = acha('.on[data-ffb="mes"]', "corpo").map(x => x.dataset.v); await sair("oc"); o.volta = foto();
      await mes("2026-12"); feedFiltro({dataset: {ff: "de"}, value: "2026-12-02"}); clica("[data-fdmais]", 0, "corpo"); o.dez = foto();
      await ficha("thopen-pv", "Usina B"); clica("[data-fdmais]", 0, "corpo"); o.mais = lin().length; await mes("2026-11"); await sair("oc"); o.dez2 = foto(); return o;""")
    assert r["antes"] == {"mes": ["2026-11"], "de": ["2026-11-15"], "n": 2} == r["volta"]
    assert r["ficha"] == 5 and r["mes"] == ["2026-12"]                       # a ficha abre no mês corrente
    assert r["dez"] == {"mes": ["2026-12"], "de": ["2026-12-02"], "n": 100} == r["dez2"] and r["mais"] == 100


def test_cada_usina_mostra_a_sua_lista_mesmo_antes_da_leitura():
    """A lista tem memória: de uma usina para outra da mesma fonte, com as duas ainda sendo lidas, a segunda não herda a da primeira."""
    r = _sala("""ROTAS["/api/plant/101"] = ROTAS["/api/plant/102"] = () => new Promise(() => {}); const o = [];
      for (const u of ["Usina A", "Usina B", "Usina A"]) { await ficha("thopen-pv", u); o.push([lin().length, [...new Set(feedTodas(D).map(i => i.u.u))]]); } return o;""")
    assert r == [[5, ["Usina A"]], [50, ["Usina B"]], [5, ["Usina A"]]]


def test_a_string_trancada_some_e_volta_na_hora():
    # 17/11/2026: "em ocorrências não aparecer strings trancadas, e quando eu trancar já atualiza"; a lista agora tem memória
    r = _sala("""await ficha("thopen-pv", "Usina A"); const eq = () => lin().map(l => l[1])[1], k = "Usina A|Inversor 1.2|PV3", o = [eq()];
      TRANCA[k] = true; desenhar(); o.push(eq()); TRANCA[k] = false; desenhar(); o.push(eq());
      delete TRANCA[k]; desenhar(); const dr = D.drill["Usina A"]; D.drill["Usina A"] = Object.assign({}, dr, {inv: dr.inv.map(i => Object.assign({}, i, {s: i.s.map(s => s[0] === "PV4" ? [s[0], 0, "trancada"] : s)}))});
      desenhar(); o.push(eq()); return o;""")
    assert r == ["Inv. 1.2 (st. 3, 4)", "Inv. 1.2 (st. 4)", "Inv. 1.2 (st. 3, 4)", "Inv. 1.2 (st. 3)"]


def test_o_mouse_prepara_a_curva_do_mes_escolhido():
    r = _sala("""await ficha("thopen-pv", "Usina A"); await mes("2026-11"); evento("mouseover", acha(".oc[data-oc]", "corpo")[1]); await espera(500);
      return pediu("/api/pv/trackers/101/chart").map(p => /ini=([\\d-]+)/.exec(p[1])[1]);""")
    assert r == ["2026-11-12", "2026-11-13"]                              # o dia da parada e o da volta
def test_o_mural_da_usina_diz_o_mesmo_estado_que_a_aba_ocorrencias():
    """Nova Londrina 1 e Fernandópolis 3, 27/12/2026: o tracker sem comunicação desde 11/12 e os que estão sem notícia desde 17/12
    saíam "encerrada" no mural da ficha (33 linhas em 20 usinas). Não se sabe se seguem parados, e a aba Ocorrências diz isso."""
    pac = _pacote("2026-12", [], [_trk("TRK1", "2026-12-17 09:00", estado="sem_noticia", visto_ate="2026-12-17"), _trk("TRK2", "2026-12-10 09:00", estado="sem_comunicacao", sem_com_desde="2026-12-11"),
                                  _trk("TRK3", "2026-12-05 09:00", "2026-12-05 12:00")])
    r = _sala("""await ficha("thopen-pv", "Usina A", "us"); return acha(".us-oc", "corpo").map(x => x.texto.replace(/\\s+/g, " ").trim());""", {"/api/painel/falhas?mes=2026-12": pac})
    assert len(r) == 3 and "sem notícia desde 17/12" in r[0] and "sem comunicação desde 11/12" in r[1] and "voltou 12:00" in r[2], r
    assert not any("encerrada" in x for x in r)
