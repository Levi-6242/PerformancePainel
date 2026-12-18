# -*- coding: utf-8 -*-
"""Análise das usinas: o dia a dia e a conta de energia que o Levi pediu em 17/12/2026, olhando a Alto Paraná 1.

1. "Parâmetro de cor com as linhas misturados. Bora hierarquizar [...] as opções que aparecem no gráfico sejam clicáveis
   para ocultar o que eu desejo, como disponibilidade, queda, inversor parado": a legenda em dois grupos (parâmetros e
   atenções), cada item um botão; a atenção sem dia nenhum no mês não ganha faixa vazia.
2. "essa ocorrências do COS no dia, só deve aparecer quando a pessoa clicar no dia [...] E quando a pessoa clicar no dia
   e clicar no dia de novo, aí desmarca": nenhum dia vem aberto, o clique no dia aberto fecha, e o dia sem ocorrência
   não mostra a tabela vazia.
3. "De onde que você tirou que a API-PV era uma fonte paga [...] tire essa observação feia aí, deixa só um disclaimer":
   a frase "(fonte paga); a tela não a consulta" saiu; o servidor diz ONDE a curva existe (`curva_so`) e a tela põe num
   selo. A usina sem curva e sem gêmeo não ganha bloco vazio na faixa do dia.
4. "eu quero que tenha o esperado. Esperado, real, expurgo. Aí pode ter essa operação e não explicado, ele separado [...]
   Mês a mês também" e, vendo a 1ª versão na bancada, "sobre o expurgo, deixa como estava, um do lado do outro [...] ver o
   esperado, real, os expurgos e como fica no final [...] esse à parte aqui, bota para baixo, para ficar [...] um visual
   só de barras, aí embaixo as informações. E tem muito texto [...] coloca um card lá em cima": as colunas lado a lado
   (esperado, cada expurgo, esperado final, real), os cartões embaixo e os selos ao lado do título.
5. Depois de ver os três quadros do dia a dia: "no dia a dia, não deixa separado não [...] Como tava legal, que era aqui,
   barra, linha, linha. Né? Que é a linha do IPOA e a linha do PR. Tem que estar junto": um gráfico só (a geração em
   barras, o PR em linha cheia, a irradiação tracejada), com a legenda em dois grupos e as faixas das atenções.
6. "Eu quero esse simular PR, esse botão no dia a dia [...] simular com GHI, aí vai mudar o PR [...] SARA 3 [...] INPE
   [...] ver em versão de tabela. O PR com o IPO, né, o PR original, e os outros PRs [...] tabela de valores [...] a
   diferença, tudo mais, a média": o botão, as quatro bases, o gráfico e as duas tabelas. O GHI da estação, o SARAH-3 e
   o INPE vêm da consulta de satélite do Nexus (a tela lê com o `nexus_id` do diagnóstico); nada muda o PR oficial.

Os números do teste da tela são os da Alto Paraná 1 em dezembro de 2026, lidos da produção nesse dia.
"""
import json
import os
import shutil
import subprocess

import pytest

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


def _linha(prefixo, n=1):
    """As `n` linhas do template a partir da que começa com `prefixo`."""
    i = j = TPL.index("\n" + prefixo) + 1
    for _ in range(n):
        j = TPL.index("\n", j) + 1
    return TPL[i:j]


def _node(script, tmp_path):
    arq = tmp_path / "t.js"
    arq.write_text(script, encoding="utf-8")
    r = subprocess.run([NODE, str(arq)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


# a Alto Paraná 1 em dezembro de 2026 (a usina do print): 4 quedas, nenhum inversor parado, o dia 9 sem explicação,
# a curva só na API PV e fora do gêmeo
_U = {"usina": "Alto Paraná 1", "mes": "2026-12", "meta_pr": 0.715, "p50_dia": 16.5, "poa_meta": 7.74, "ger": {"meta": 71.5},
      "curva": None, "curva_so": "API PV", "gemeo": None, "sem_expl": [9], "sem_poa": [], "invs": [], "pot": 3.257, "nexus_id": "2",
      "dias": [{"d": 5, "disp": 90.5, "ger": 5.38, "poa": 1.6, "pr": 1.03, "sem_expl": False},
               {"d": 7, "disp": 25.0, "ger": 3.91, "poa": 3.44, "pr": 0.349, "sem_expl": False},
               {"d": 8, "disp": 100.0, "ger": 10.79, "poa": 1.53, "pr": None, "sem_expl": False},
               {"d": 9, "disp": 100.0, "ger": 5.16, "poa": 5.38, "pr": 0.2946, "sem_expl": True},
               {"d": 13, "disp": 84.0, "ger": 20.0, "poa": 8.99, "pr": 0.6828, "sem_expl": False},
               {"d": 14, "disp": 90.5, "ger": 18.48, "poa": 7.37, "pr": 0.7696, "sem_expl": False}],
      "ocorr": [{"d": 5, "escopo": "Usina inteira", "os": "21468", "perda": 0, "trechos": "16:33-17:30", "tipo": "desligamento de usina", "h": 0.95, "metodo": "dia_tipico"},
                {"d": 7, "escopo": "Usina inteira", "os": "21468", "perda": 3189, "trechos": "07:30-15:00", "tipo": "desligamento de usina", "h": 7.5, "metodo": "dia_tipico"},
                {"d": 13, "escopo": "Cabine 1", "os": "22113", "perda": 4007, "trechos": "12:14-13:50", "tipo": "desligamento de QGBT", "h": 1.6, "metodo": "dia_tipico"},
                {"d": 14, "escopo": "Usina inteira", "os": "22200", "perda": 1501, "trechos": "10:15-10:55", "tipo": "desligamento de usina", "h": 0.67, "metodo": "dia_tipico"}]}
# o GHI da estação, o SARAH-3 e o INPE dos mesmos dias, lidos da consulta do Nexus em 17/12/2026 (kWh/m²); o dia 5 sem o
# GHI da estação
_SAT = {"5": {"ghi": None, "sarah": 2.24, "inpe": 1.70}, "7": {"ghi": 3.49, "sarah": 4.68, "inpe": 4.40},
        "8": {"ghi": 1.68, "sarah": 3.79, "inpe": 3.53}, "9": {"ghi": 5.29, "sarah": 1.94, "inpe": 1.50},
        "13": {"ghi": 7.51, "sarah": 8.20, "inpe": 8.57}, "14": {"ghi": 5.86, "sarah": 6.44, "inpe": 6.48}}
_CASCATA = {"ok": True, "p50": 231.0, "possivel": 133.4, "geracao": 163.4, "perda_rede": 20.6, "perda_equip": 3.6, "perda_trk": 26.7,
            "nao_explicado": -80.9, "pr_real": 0.8755, "pr_meta": 0.715}


def _js_tela():
    """As funções do dia a dia e da conta de energia, com o resto da tela dublado."""
    return ("\n".join(_linha(p) for p in (
        "const esc = ", "const n1 = ", "const pc = ", "const COR = ", "const sem3 = ", "const semDisp = ", "const SEM = ", "const MN = ",
        "const dd2 = ", "const SER = ", "const ano = ", "const diaIso = ", "const nomeDia = ", "const perdaTipo = ", "const perdaDia = ",
        "const perdaMes = ", "const ehQueda = ", "const geradoMes = ", "const metaPr = ", "const passoBom = ",
        "const SIM = ", "const SIM_ROTA = ", "const baseSim = ", "const irrDe = ", "const potDia = ", "const nrmSim = "))
        + _linha("const contaEnergia = ", 2) + _linha("const sobraConta = ", 2) + _linha("const fraseSobra = ", 3)
        + _linha("const HACH = ", 2) + _linha("const BASES = ", 9) + _linha("const vistaSim = ")
        + "".join(_func(f) for f in ("function notaPoa(", "function selosDia(", "function diaADia(", "function graficoDias(", "function tipDia(",
                                     "function faixaDia(", "function ponte(", "function selosConta(", "function barrasConta(", "function cartoesConta(",
                                     "function mesAMes(", "function prDe(", "function simResumo(", "async function lerSim(", "function botaoSim(",
                                     "function tabelaSim("))
        + """
let U = null, DIA = null, MODO_DIA = "mes", PONTE = "mes", UE = null, UEERR = "", UM = null, MES = "2026-12";
const MET = {}, COMO = m => m;
const compararInversores = () => "[comparar]", curvaInversores = () => "[curva dos inversores]", curvaGemeo = () => "[curva do gêmeo]",
      sugGemeo = () => "[sugestões]", lenteGemeo = () => "", barraSeNao = () => "[se não tivesse]", gemOk = () => false, lerMeses = () => {};
const tudo = () => {};
""")


# ── 1 e 2. a legenda em dois grupos, as faixas, e o dia que abre e fecha ────────────────────────────────�
@sem_node
def test_nenhum_dia_vem_aberto_e_a_faixa_so_aparece_com_o_dia_clicado(tmp_path):
    r = _node(_js_tela() + f"U = {json.dumps(_U)};\n" + """
const fechado = {faixa: faixaDia(), bloco: diaADia()};
DIA = 9; const d9 = faixaDia();
DIA = 13; const d13 = faixaDia();
console.log(JSON.stringify({fechado, d9, d13}));
""", tmp_path)
    # nada aberto: sem a faixa do dia (e sem as "ocorrências do COS no dia" vazias ocupando a tela)
    assert r["fechado"]["faixa"] == "" and "Ocorrências do COS no dia" not in r["fechado"]["bloco"]
    assert "clique num dia para abrir" in r["fechado"]["bloco"]
    # o dia sem ocorrência: os números e mais nada (sem tabela vazia, sem bloco de curva que a usina não tem)
    assert "sem explicação" in r["d9"] and "Ocorrências do COS no dia" not in r["d9"] and "nenhuma" in r["d9"]
    assert "[curva" not in r["d9"] and "Curva" not in r["d9"] and "Nenhuma ocorrência neste dia" not in r["d9"]
    # o dia com ocorrência: a tabela
    assert "Ocorrências do COS no dia" in r["d13"] and "22113" in r["d13"] and "em 1 ocorrência do COS" in r["d13"]


def test_o_clique_no_dia_aberto_fecha_e_a_tela_nao_abre_dia_sozinha():
    assert "DIA = DIA === dd_ ? null : dd_" in TPL and 'q("[data-diafecha]")' in TPL
    # antes, entrar na usina já abria o último dia sem explicação (ou o último com dado)
    assert "DIA = U.sem_expl.length" not in TPL and "CMP_D = diaCmp ? [diaCmp] : []" in TPL


@sem_node
def test_a_legenda_separa_parametros_de_atencoes_e_cada_item_liga_e_desliga_o_dele(tmp_path):
    r = _node(_js_tela() + f"U = {json.dumps(_U)};\n" + """
const conta = (s, t) => s.split(t).length - 1;
const cheio = graficoDias();
SER.queda = false; const semQueda = graficoDias(); SER.queda = true;
SER.pr = false; const semPr = graficoDias(); SER.pr = true;
SER.disp = false; SER.sem = false; const semDisp_ = graficoDias();
console.log(JSON.stringify({tudo: cheio, semQueda, semPr, semDisp_,
  marcas: conta(cheio, 'class="mq"'), marcasSem: conta(semQueda, 'class="mq"'), caixas: conta(cheio, 'class="pq"')}));
""", tmp_path)
    t = r["tudo"]
    # os dois grupos, na ordem, com os sete itens
    assert t.index("<em>Parâmetros</em>") < t.index('data-ser="ger"') < t.index('data-ser="pr"') < t.index('data-ser="poa"') \
        < t.index("<em>Atenções</em>") < t.index('data-ser="disp"') < t.index('data-ser="queda"') < t.index('data-ser="sem"')
    # um gráfico só, como era (Levi, 17/12, depois de ver os três quadros: "barra, linha, linha [...] Tem que estar junto"):
    # as barras da geração, a linha cheia do PR com a meta e a linha tracejada da POA, cada uma com o seu eixo
    assert t.count("<svg") == 1 and "<tspan" not in t and "P50 do dia" not in t and "prevista" not in t
    svg0 = t[t.index("<svg"):]
    for eixo in (">MWh</text>", ">PR</text>", ">kWh/m²</text>", "meta de PR 71,5%", 'class="l-pr"', 'class="l-irr"'):
        assert eixo in svg0, eixo
    assert 'stroke="var(--c-poa)" stroke-width="2" stroke-dasharray="6 4"' in t
    # as atenções em faixas: 4 dias com queda (5, 7, 13 e 14), a contagem no item, e o dia sem explicação marcado
    assert r["marcas"] == 4 and '>Queda<b class="num">4</b>' in t and '>Dia sem explicação<b class="num">1</b>' in t
    assert ">Sem explic.</text>" in t and ">Queda</text>" in t
    # nenhum inversor parado no mês: o item fica apagado (não é botão) e a faixa não aparece vazia
    assert 'class="lg nada"' in t and 'data-ser="inv"' not in t and ">Inv. parado</text>" not in t
    # a queda é só a borda laranja (como o dia sem explicação), na faixa e em cima da barra dos 3 dias com perda (7, 13 e
    # 14); a geração vai na cor neutra do dia a dia
    assert r["caixas"] == 3 and 'fill="var(--severo)"' not in t and 'fill="var(--c-ger-dia)"' in t and 'fill="var(--c-ger)"' not in t
    # desligar a queda tira a faixa, as marcas e o contorno em cima da barra; o resto fica
    q = r["semQueda"]
    assert r["marcasSem"] == 0 and ">Queda</text>" not in q and 'class="pq"' not in q and ">Disponib.</text>" in q
    assert 'class="lg off" data-ser="queda"' in q
    # desligar o PR tira a linha, o eixo e a meta dele; desligar a disponibilidade e o dia sem explicação tira as faixas
    svg = r["semPr"][r["semPr"].index("<svg"):]                       # o item da legenda segue lá (apagado), com o título dele
    assert "meta de PR" not in svg and 'class="l-pr"' not in svg and ">PR</text>" not in svg and ">MWh</text>" in svg
    assert 'class="l-irr"' in svg and 'class="lg off" data-ser="pr"' in r["semPr"]
    assert ">Disponib.</text>" not in r["semDisp_"] and ">Sem explic.</text>" not in r["semDisp_"] and ">Queda</text>" in r["semDisp_"]


# ── 3. a curva que só existe na API PV: um selo, sem "fonte paga" ──────────────────────────────────�
def test_a_tela_nao_chama_a_api_pv_de_fonte_paga():
    assert "fonte paga" not in TPL and "a tela não a consulta" not in TPL


@sem_node
def test_a_usina_sem_curva_e_sem_gemeo_ganha_dois_selos_e_nenhum_bloco_vazio(tmp_path):
    r = _node(_js_tela() + f"U = {json.dumps(_U)};\n" + """
const sem = diaADia();
U.gemeo = 33; DIA = 9; const soGemeo = faixaDia(), bSoGemeo = diaADia();
U.curva = {fonte: "pg", id: "8"}; const comCurva = faixaDia(), bComCurva = diaADia();
DIA = 13; const diaNormal = faixaDia();
U.curva = null; U.curva_so = null; U.gemeo = null; const semSaber = diaADia();
console.log(JSON.stringify({sem, soGemeo, bSoGemeo, comCurva, bComCurva, diaNormal, semSaber}));
""", tmp_path)
    # sem curva e sem gêmeo: os dois selos ao lado do título, e o Comparar inversores (que só mostraria o recado) não aparece
    assert "Curva do dia: só na API PV" in r["sem"] and "Fora do gêmeo digital" in r["sem"] and 'data-modo="cmp"' not in r["sem"]
    # com o gêmeo e sem a curva: o dia sem explicação mostra a curva do gêmeo (antes mostrava só o recado da curva)
    assert "[curva do gêmeo]" in r["soGemeo"] and "[curva dos inversores]" not in r["soGemeo"]
    assert "Fora do gêmeo digital" not in r["bSoGemeo"] and "Curva do dia: só na API PV" in r["bSoGemeo"]
    # com a curva: o dia sem explicação segue com a curva da usina e dos inversores, e o botão de comparar volta
    assert "[curva dos inversores]" in r["comCurva"] and 'data-modo="cmp"' in r["bComCurva"] and "Curva do dia" not in r["bComCurva"]
    assert "[curva do gêmeo]" in r["diaNormal"]
    # o servidor não soube dizer onde a curva está: nada se afirma
    assert "Sem curva do dia" in r["semSaber"] and "API PV" not in r["semSaber"]


def test_o_servidor_diz_onde_a_curva_existe_sem_chamar_de_paga(diag, monkeypatch):
    monkeypatch.setattr(app, "INFO_GERAL", {"usina a": {"usina": "Usina A", "cliente": "Thopen"}})
    # a usina aparece no Tempo real da API PV (a família `apipv`): é lá que a curva dela existe
    monkeypatch.setattr(app, "_pa_usinas", lambda f: [{"id": "77", "nome": "(77) Usina A"}] if f == "pv" else [])
    j = diag.get("/api/analise/curvas?usina=Usina A&dia=2026-11-02").get_json()
    assert j["sem_curva"] is True and j["curva_so"] == "API PV" and j["motivo"] == "a curva desta usina só existe na API PV"
    assert diag.get("/api/analise/usina?usina=Usina A&mes=2026-11").get_json()["curva_so"] == "API PV"
    # a Athon que só está na SunOp: a SunOp tem cota, e isso se diz
    app._AU_DIAG.clear()
    monkeypatch.setattr(app, "_pa_usinas", lambda f: [])
    monkeypatch.setattr(app, "INFO_GERAL", {"usina a": {"usina": "Usina A", "cliente": "Athon"}})
    j = diag.get("/api/analise/curvas?usina=Usina A&dia=2026-11-02").get_json()
    assert j["curva_so"] == "SunOp" and "cota" in j["motivo"] and "paga" not in j["motivo"]
    # a usina que não aparece em fonte nenhuma: nada se afirma sobre onde a curva está
    monkeypatch.setattr(app, "INFO_GERAL", {"usina a": {"usina": "Usina A", "cliente": "Thopen"}})
    j = diag.get("/api/analise/curvas?usina=Usina A&dia=2026-11-02").get_json()
    assert j["curva_so"] is None and "API PV" not in j["motivo"] and "paga" not in j["motivo"]


def test_a_usina_com_curva_no_banco_nao_leva_o_selo(diag, monkeypatch):
    monkeypatch.setattr(app, "_au_curva_fonte", lambda u: ("pg", "pg", "8"))
    j = diag.get("/api/analise/usina?usina=Usina A&mes=2026-11").get_json()
    assert j["curva"] == {"fonte": "pg", "id": "8"} and j["curva_so"] is None


# ── 6. o Simular PR: o botão, as quatro bases, o gráfico e as duas tabelas ────────────────────────────────�
def _pr_sim(d, irr, pot=3.257):
    """A conta da tela, refeita aqui: geração ÷ (irradiação × a potência do dia). A potência do dia é a do PR oficial
    (geração ÷ (PR × IPOA)); no dia sem PR oficial, a da usina."""
    k = d["ger"] / (d["pr"] * d["poa"]) if d.get("pr") else pot
    return d["ger"] / (irr * k)


@sem_node
def test_o_simular_pr_troca_o_pr_e_a_irradiacao_do_grafico_pela_base_escolhida(tmp_path):
    r = _node(_js_tela() + f"U = {json.dumps(_U)}; const SAT = {json.dumps(_SAT)};\n" + """
const fechado = diaADia();
SIM.on = true; const lendo = (SIM.lendo = true, diaADia()); SIM.lendo = false;
SIM.dias = SAT; SIM.fontes = {ghi: {erro: "", de: "BD_Thopen · Alto Paraná 1"}, sarah: {erro: ""}, inpe: {erro: ""}}; SIM.nome = "Alto Paraná 1";
const oficial = diaADia();
SIM.base = "sarah"; const sarah = diaADia(), prs = U.dias.map(d => prDe(d, "sarah")), res = simResumo("sarah"), tip = tipDia(U.dias[1]);
SIM.base = "ghi"; const ghi = diaADia(), prGhi5 = prDe(U.dias[0], "ghi");
SIM.dias = Object.fromEntries(Object.entries(SAT).map(([k, v]) => [k, {...v, ghi: null}])); SIM.base = "sarah"; const semGhi = botaoSim();
SIM.nome = "Santarem 1 e 2"; const outroNome = botaoSim();
SIM.dias = null; SIM.erro = "Para simular, abra a Análise pelo Nexus: a consulta de satélite pede a sessão de lá."; const comErro = diaADia();
console.log(JSON.stringify({fechado, lendo, oficial, sarah, prs, res, tip, ghi, prGhi5, semGhi, outroNome, comErro}));
""", tmp_path)
    # desligado: só o botão, sem a lista; ligado e lendo: o botão diz, e o gráfico segue o oficial
    assert 'data-simpr="1" aria-pressed="false"' in r["fechado"] and "sim-l" not in r["fechado"] and "PR simulado" not in r["fechado"]
    assert "data-simvista" not in r["fechado"] and "clique num dia para abrir" in r["fechado"]
    assert "Simular PR · lendo…" in r["lendo"] and "<svg" in r["lendo"] and "PR simulado" not in r["lendo"] and "sim-l" not in r["lendo"]
    # com o dado e a base no IPOA: a lista do botão com as quatro bases (aparece com o mouse em cima), as três vistas no
    # fim da linha da legenda, e nada de "simulado"
    o = r["oficial"]
    lista = o[o.index('<div class="sim-l">'):o.index("</div></div></span>", o.index('<div class="sim-l">'))]
    ks = ["ipoa", "ghi", "sarah", "inpe", "goes", "lsa"]
    assert [b for b in ks if f'data-simbase="{b}"' in lista] == ks
    assert [lista.index(f'data-simbase="{b}"') for b in ks] == sorted(lista.index(f'data-simbase="{b}"') for b in ks)
    # GOES-19 e LSA SAF na lista (17/12/2026); sem o dado deles no mês, apagados
    assert 'data-simbase="goes" aria-checked="false" disabled' in lista and "<b>GOES-19</b>" in lista and "<b>LSA SAF</b>" in lista
    leg = o[o.index('<div class="lg-l">'):o.index("<svg")]
    for v in ("graf", "pr", "val"):
        assert f'data-simvista="{v}"' in leg
    assert 'class="lg-v"' in leg and "clique num dia para abrir" not in leg                # o "ver como" no lugar do lembrete
    assert 'data-simbase="ipoa" aria-checked="true"' in o and "PR simulado" not in o and "PR do período, calculado com" in o
    assert "IPOA da estação (oficial)</b>" in o and "Simular PR · IPOA " in o and "pelo IPOA nos mesmos" not in o
    # pelo SARAH-3: SEM etiqueta ao lado do título (Levi: "não precisa da etiqueta [...] fica ocupando espaço"); o botão
    # diz a base, o item da legenda leva o nome dela e o PR de cada dia é refeito
    s = r["sarah"]
    assert "não é o oficial" not in s and "PR simulado por" not in s and 'class="sim-b"' not in s
    assert "PR simulado · SARAH-3" in s and 'data-simbase="sarah" aria-checked="true"' in s and "Simular PR · SARAH-3 " in s
    assert "pelo IPOA nos mesmos 6 dias" in s and "· 6 dias</span>" in s
    esperado = [_pr_sim(d, _SAT[str(d["d"])]["sarah"]) for d in _U["dias"]]
    for d, got, exp in zip(_U["dias"], r["prs"], esperado):
        assert got == pytest.approx(exp, rel=1e-9), d["d"]
    # o dia 7 (queda da usina): 34,9% pelo IPOA e 25,7% pelo SARAH-3; o dia 8 (PR oficial fora da faixa, IPOA de 1,53) dá
    # 87,4% pelo SARAH-3, com a potência da usina
    assert round(r["prs"][1] * 100, 1) == 25.7 and round(r["prs"][2] * 100, 1) == 87.4
    # o período: a soma dos dias com a base; e, nos mesmos dias, o do IPOA, para a diferença
    k = [d["ger"] / (d["pr"] * d["poa"]) if d.get("pr") else 3.257 for d in _U["dias"]]
    g = sum(d["ger"] for d in _U["dias"])
    assert r["res"]["pr"] == pytest.approx(g / sum(_SAT[str(d["d"])]["sarah"] * kk for d, kk in zip(_U["dias"], k)), rel=1e-9)
    assert r["res"]["pr0Mesmos"] == pytest.approx(g / sum(d["poa"] * kk for d, kk in zip(_U["dias"], k)), rel=1e-9)
    assert r["res"]["n"] == 6 and r["res"]["ncp"] == 6
    assert "PR simulado · SARAH-3" in r["tip"] and "25,7%" in r["tip"] and "34,9%" in r["tip"]
    # pelo GHI da estação: o dia 5 não tem o GHI e fica sem PR simulado (não se inventa)
    assert "Simular PR · GHI " in r["ghi"] and "· 5 dias</span>" in r["ghi"] and r["prGhi5"] is None
    # a base sem dia nenhum no mês fica apagada na lista; a usina que o Nexus chama por outro nome aparece dita
    assert 'data-simbase="ghi" aria-checked="false" disabled' in r["semGhi"] and "sem dado no mês" in r["semGhi"]
    assert 'data-simbase="inpe" aria-checked="false"  title' in r["semGhi"]
    assert "no Nexus: Santarem 1 e 2" in r["outroNome"] and "no Nexus" not in r["semGhi"]
    # o que não deixou simular vira uma linha curta em cima do gráfico (a lista só aparece com o mouse), e o gráfico segue
    assert '<div class="sim-a">Para simular, abra a Análise pelo Nexus' in r["comErro"] and "<svg" in r["comErro"] and "sim-l" not in r["comErro"]


@sem_node
def test_as_duas_tabelas_do_simular_pr_tem_o_oficial_as_bases_a_diferenca_e_a_media(tmp_path):
    r = _node(_js_tela() + f"U = {json.dumps(_U)}; SIM.on = true; SIM.dias = {json.dumps(_SAT)}; SIM.base = 'sarah';\n" + """
SIM.vista = "pr"; const pr = tabelaSim(), blocoPr = diaADia();
SIM.vista = "val"; const val = tabelaSim();
console.log(JSON.stringify({pr, val, blocoPr}));
""", tmp_path)
    # a tabela no lugar do gráfico: o botão com a lista e o "ver como" ficam
    assert 'id="sim-pr"' in r["blocoPr"] and "<svg" not in r["blocoPr"] and 'data-simvista="pr" aria-pressed="true"' in r["blocoPr"]
    assert "Simular PR · SARAH-3 " in r["blocoPr"] and r["blocoPr"].index("data-simvista") < r["blocoPr"].index('id="sim-pr"')
    p = r["pr"]
    for cab in ("PR · IPOA da estação (oficial)", "PR · GHI da estação", "PR · SARAH-3", "PR · INPE", "Período (soma dos dias)", "Média dos dias",
                "Diferença para o IPOA, nos mesmos dias (p.p.)", "Dias com dado"):
        assert cab in p, cab
    # o dia 7: 34,9% oficial, 34,4% pelo GHI, 25,7% pelo SARAH-3 e 27,3% pelo INPE (os números da tela em 17/12)
    assert '<td class="num">07/12</td><td class="num">3,91</td><td class="num">34,9%</td><td class="num">34,4%</td><td class="num at">25,7%</td><td class="num">27,3%</td>' in p
    # o dia 8 não tem PR oficial (fora da faixa) e tem o simulado
    assert '<td class="num">08/12</td><td class="num">10,79</td><td class="num">—</td>' in p and 'class="at"' in p
    v = r["val"]
    for cab in ("IPOA da estação (kWh/m²)", "GHI da estação (kWh/m²)", "SARAH-3 (kWh/m²)", "INPE (kWh/m²)", "GHI × IPOA", "SARAH-3 × IPOA", "INPE × IPOA",
                "Soma", "Média do dia", "Dias com dado"):
        assert cab in v, cab
    # o dia 7: IPOA 3,44; SARAH-3 4,68 = +36,0%; o dia 5 sem o GHI da estação fica em traço
    assert ('<td class="num">3,44</td><td class="num">3,49</td><td class="num at">4,68</td><td class="num">4,40</td><td class="num">—</td><td class="num">—</td>'
            '<td class="num">+1,5%</td><td class="num">+36,0%</td><td class="num">+27,9%</td><td class="num">—</td><td class="num">—</td>') in v
    for cab in ("GOES-19 (kWh/m²)", "LSA SAF (kWh/m²)", "GOES-19 × IPOA", "LSA SAF × IPOA"):
        assert cab in v, cab
    assert '<td class="num">05/12</td><td class="num">1,60</td><td class="num">—</td>' in v
    # a soma: o IPOA dos 6 dias, e a diferença do SARAH-3 nos mesmos dias
    ip, sa = sum(d["poa"] for d in _U["dias"]), sum(x["sarah"] for x in _SAT.values())
    assert f'<td>Soma</td><td class="num">{ip:.1f}'.replace(".", ",") in v
    assert ("+" if sa > ip else "−") + f"{abs(sa / ip - 1) * 100:.1f}%".replace(".", ",") in v


@sem_node
def test_o_simular_pr_le_a_consulta_do_nexus_e_diz_por_que_nao_leu(tmp_path):
    r = _node(_js_tela() + f"U = {json.dumps(_U)};\n" + """
const pedidos = [];
const resp = (tipo, corpo) => ({headers: {get: () => tipo}, json: async () => corpo});
(async () => {
  const o = {};
  // a resposta do Nexus: o GHI da estação, o SARAH-3 e o INPE por dia
  globalThis.fetch = async url => { pedidos.push(url); return resp("application/json", {ok: true, usina: {nome: "Alto Paraná 1"},
    fontes: {etm: {ok: true, abas: ["BD_Thopen · Alto Paraná 1"]}, sarah: {ok: true}, inpe: {ok: false, erro: "fora"}, goes: {ok: true}, lsa: {ok: false, erro: "Open-Meteo fora"}},
    linhas: [{dia: "2026-12-07", etm_ghi: 3.49, sarah: 4.68, inpe: null, goes: 4.51, lsa: null}, {dia: "2026-12-13", etm_ghi: 7.51, sarah: 8.2, inpe: null, goes: 7.9, lsa: null}]}); };
  await lerSim(); o.ok = {dias: SIM.dias, fontes: SIM.fontes, erro: SIM.erro, lendo: SIM.lendo};
  await lerSim(); o.umaVez = pedidos.length;
  // sem a sessão do Nexus volta a página de entrada (HTML)
  SIM.chave = ""; globalThis.fetch = async () => resp("text/html; charset=utf-8", {});
  await lerSim(); o.semSessao = SIM.erro; o.semDado = SIM.dias;
  // o Nexus recusa (o mês antes do histórico) e a usina sem coordenada
  SIM.chave = ""; globalThis.fetch = async () => resp("application/json", {ok: false, texto: "O histórico de satélite começa em 01/10/2026."});
  await lerSim(); o.recusa = SIM.erro;
  SIM.chave = ""; globalThis.fetch = async () => resp("application/json", {ok: false, texto: "Escolha a usina da lista (só as que têm latitude e longitude no cadastro)."});
  await lerSim(); o.semCoord = SIM.erro;
  // a usina que o Registro mestre não liga a uma só do Nexus: nem pede
  SIM.chave = ""; U.nexus_id = null; const antes = pedidos.length; globalThis.fetch = async url => { pedidos.push(url); return resp("application/json", {ok: true, linhas: []}); };
  await lerSim(); o.semId = SIM.erro; o.naoPediu = pedidos.length === antes;
  o.url = pedidos[0];
  console.log(JSON.stringify(o));
})();
""", tmp_path)
    assert r["ok"]["dias"] == {"7": {"ghi": 3.49, "sarah": 4.68, "inpe": None, "goes": 4.51, "lsa": None},
                               "13": {"ghi": 7.51, "sarah": 8.2, "inpe": None, "goes": 7.9, "lsa": None}}
    assert r["ok"]["fontes"]["goes"]["erro"] == "" and r["ok"]["fontes"]["lsa"]["erro"] == "Open-Meteo fora"
    assert r["ok"]["erro"] == "" and r["ok"]["lendo"] is False and r["umaVez"] == 1
    assert r["ok"]["fontes"]["ghi"]["de"] == "BD_Thopen · Alto Paraná 1" and r["ok"]["fontes"]["inpe"]["erro"] == "fora"
    # só o id da usina e o período vão ao Nexus, no mesmo endereço (a coordenada nunca sai do servidor dele)
    assert r["url"].startswith("/t/performance/etm/satelite/consulta.json?usina_id=2&ini=2026-12-01&fim=2026-12-")
    assert "abra a Análise pelo Nexus" in r["semSessao"] and r["semDado"] is None
    assert r["recusa"] == "O histórico de satélite começa em 01/10/2026."
    assert "sem latitude e longitude no cadastro do Nexus" in r["semCoord"]
    assert "não está ligada ao cadastro do Nexus" in r["semId"] and r["naoPediu"] is True


def test_o_simular_pr_volta_ao_oficial_ao_trocar_de_usina_e_tem_os_cliques():
    for trecho in ('q("[data-simpr]")', 'q("[data-simbase]")', 'q("[data-simvista]")',
                   'Object.assign(SIM, {on: false, base: "ipoa", vista: "graf", chave: "", dias: null, lendo: false, erro: "", fontes: null, nome: ""});'):
        assert trecho in TPL, trecho


def test_o_diagnostico_manda_o_id_da_usina_no_nexus(diag, monkeypatch):
    monkeypatch.setattr(app, "_au_uid", lambda u: "2")
    assert diag.get("/api/analise/usina?usina=Usina A&mes=2026-11").get_json()["nexus_id"] == "2"
    # casou com mais de uma (ou o Registro mestre fora): sem o id, e a tela diz que a usina não liga
    app._AU_DIAG.clear()
    monkeypatch.setattr(app, "_au_uid", lambda u: None)
    assert diag.get("/api/analise/usina?usina=Usina A&mes=2026-11").get_json()["nexus_id"] is None


# ── 4. a cascata pelo PR (o PR anômalo, pelo P50): o esperado, o expurgo, o esperado final, a operação e o real ───────
_ANOM = {"causa": "poa_baixa", "rotulo": "POA baixa", "curto": "POA baixa (31% da prevista)",
         "txt": "a POA do mês soma 40 kWh/m², 31% da prevista (129) para os mesmos dias: o sensor lê baixo ou faltou a POA de dias que geraram"}


@sem_node
def test_a_cascata_e_pelo_pr_com_o_equipamento_parado_nela_e_pelo_p50_no_pr_anomalo(tmp_path):
    """Levi, 17/12/2026, na Iramaia II: "Teve uma perda aqui de equipamento parado, mas não está na cascata. E outra, essa
    cascata aqui, é interessante que ela seja por PR, tá? Não por P50 [...] quando o PR estiver anômalo, aí vai ser P50"."""
    r = _node(_js_tela() + f"U = {json.dumps(_U)}; UE = {{cascata: {json.dumps(_CASCATA)}}}; const ANOM = {json.dumps(_ANOM)};\n" + """
const k = contaEnergia(UE.cascata), p = ponte();
const p50 = {...UE.cascata, pr_anom: ANOM}, k50 = contaEnergia(p50), semPoa = {...UE.cascata, possivel: 0, pr_real: null};
const comNe = {...UE.cascata, geracao: 60.0, nao_explicado: 22.5}, semExp = {...UE.cascata, perda_rede: 0, nao_explicado: -60.3};
const frases = [UE.cascata, {...p50, geracao: 200.0}, {...UE.cascata, geracao: 100.0, nao_explicado: -17.5}].map(fraseSobra);
console.log(JSON.stringify({k, p, k50, b50: barrasConta(p50), s50: selosConta(p50), kSemPoa: contaEnergia(semPoa), sSemPoa: selosConta(semPoa),
  bNe: barrasConta(comNe), bSem: barrasConta(semExp), frases}));
""", tmp_path)
    k, p = r["k"], r["p"]
    # pelo PR: o esperado é o PR meta × o sol que veio × a potência (o `possivel`); o sol abaixo não é mais coluna
    assert k["pr"] is True and k["esp"] == 133.4 and round(k["sem"], 1) == 112.8 and round(k["op"], 1) == 30.3 and k["ne"] == -80.9
    assert round(k["esp"] - k["exp"] - k["op"] - k["ne"], 1) == _CASCATA["geracao"]                 # fecha no real
    barras = p[p.index("<svg"):p.index("</svg>")]
    ordem = [">Esperado</text>", ">Queda de rede</text>", ">Esperado final</text>", ">Equipamento</text>", ">Trackers</text>", ">Real</text>"]
    assert [barras.index(t) for t in ordem] == sorted(barras.index(t) for t in ordem)
    for txt in (">133,4</text>", ">−20,6</text>", ">112,8</text>", ">−3,6</text>", ">−26,7</text>", ">163,4</text>", ">sem o expurgo</text>",
                ">145% do esperado final</text>", ">parado</text>", ">parados</text>", "pelo PR meta "):
        assert txt in barras, txt
    assert ">Sol abaixo</text>" not in barras and barras.count(">expurgo</text>") == 1 and "Não explicado" not in barras   # o negativo não é degrau
    # as cores: o esperado no verde Grid escuro, o esperado final no verde Grid, o real no cinza do dia a dia; a operação
    # nas cores da barra "Se não tivesse"
    cor = lambda b, tit: b[b.rindex("<rect", 0, b.index(f"<title>{tit}")):b.index(f"<title>{tit}")]
    assert 'fill="var(--c-esp)"' in cor(barras, "Esperado: 133,4") and 'fill="var(--verde)"' in cor(barras, "Esperado final: 112,8")
    assert 'fill="var(--c-ger-dia)"' in cor(barras, "Real: 163,4") and 'fill="var(--critico)"' in cor(barras, "Equipamento: −3,6")
    assert 'fill="var(--alerta)"' in cor(barras, "Trackers: −26,7") and "--c-esp:#668800" in TPL
    # a reta do esperado final atravessa a operação até o real
    assert barras.count('stroke-dasharray="5 4"><title>Esperado final: 112,8 MWh</title></line>') == 1
    # embaixo, os três cartões: o expurgo é só a queda de rede
    c = p[p.index('<div class="resumo linha">'):]
    assert p.index("[se não tivesse]") < p.index('<div class="resumo linha">')
    assert c.index(">Expurgo<") < c.index(">Operação<") < c.index(">Não explicado<")
    for txt in ("20,6 MWh", "queda de rede 20,6 (pelo COS 8,7)", "30,3 MWh", "equipamento 3,6 · trackers 26,7", "-80,9 MWh"):
        assert txt in c, txt
    assert "sol abaixo" not in c and c.count('<div class="it">') == 3 and "border-color" not in c
    assert ".resumo.linha .it{border:1px solid var(--linha2);background:var(--sup3);border-radius:10px;padding:12px 14px;text-align:center}" in TPL
    assert "--sup3:#242e49;" in TPL and "--sup3:#ffffff;" in TPL
    # a conta que não fecha, dita com os números e contra a referência da conta (o esperado pelo PR; no PR anômalo, o P50)
    assert r["frases"] == ["o real passou o esperado em 30,0 MWh e as perdas estimadas ainda somam 50,9",
                           "faltaram 31,0 MWh para o P50 e as perdas estimadas somam 50,9: 19,9 a mais",
                           "faltaram 33,4 MWh para o esperado e as perdas estimadas somam 50,9: 17,5 a mais"]
    cab = p[:p.index('<div class="ponte-g">')]
    assert f'<span class="tag crit" title="A conta não fecha: {r["frases"][0]}. O real não passou do esperado' in cab and ">Conta não fecha</span>" in cab
    assert ">PR da cascata 87,6%</span>" in cab and 'data-ponte="mm"' in cab and "Pelo P50" not in cab and "acima do P50" not in cab
    assert "perdas a mais: ${n1(-ne)} MWh" in TPL and "estourou" not in p
    # o PR anômalo: a cascata parte do P50, sem o sol, e o não explicado se refaz contra ele (231 − 20,6 − 30,3 − 163,4)
    k50 = r["k50"]
    assert k50["pr"] is False and k50["esp"] == 231.0 and round(k50["sem"], 1) == 210.4 and round(k50["ne"], 1) == 16.7
    b = r["b50"]
    assert ">P50 do BD</text>" in b and ">231,0</text>" in b and ">Sol abaixo</text>" not in b and ">78% do esperado final</text>" in b
    assert b.index(">Trackers</text>") < b.index(">Não explicado</text>") < b.index(">Real</text>") and ">−16,7</text>" in b and ">sem causa</text>" in b
    assert '<span class="tag al" title="O PR do mês não vale: a POA do mês soma 40' in r["s50"] and ">Pelo P50 · PR anômalo (POA baixa (31% da prevista))</span>" in r["s50"]
    assert "PR da cascata" not in r["s50"] and ".tag.al{" in TPL
    # sem a POA do mês (o possível zero): também pelo P50
    assert r["kSemPoa"]["pr"] is False and r["kSemPoa"]["esp"] == 231.0 and ">Pelo P50 · sem a POA</span>" in r["sSemPoa"]
    # o não explicado positivo é o último degrau antes do real
    bn = r["bNe"]
    assert bn.index(">Trackers</text>") < bn.index(">Não explicado</text>") < bn.index(">Real</text>") and ">−22,5</text>" in bn
    # sem expurgo nenhum: sem o esperado final, e o real medido contra o próprio esperado
    assert ">Esperado final</text>" not in r["bSem"] and ">expurgo</text>" not in r["bSem"] and "% do esperado</text>" in r["bSem"]
    assert 'stroke-dasharray="5 4"><title>Esperado: 133,4 MWh</title>' in r["bSem"]


@sem_node
def test_a_cascata_diz_sem_leitura_quando_o_fracttal_ou_os_trackers_nao_responderam(tmp_path):
    """18/12/2026, logo depois do reinício: a Iramaia II veio com o equipamento 0 em vez de 17,9 (o Fracttal não respondeu),
    e a tela mostrava o 0 como medida."""
    r = _node(_js_tela() + f"U = {json.dumps(_U)}; UE = {{cascata: {json.dumps(_CASCATA)}}};\n" + """
const fr = {...UE.cascata, perda_equip: 0, perda_rede: 0, fracttal_ok: false, fracttal_erro: "o Fracttal não respondeu (HTTP 429)"};
const tk = {...UE.cascata, perda_trk: 0, trk_ok: false, trk_erro: "o livro de paradas não respondeu"};
console.log(JSON.stringify({sFr: selosConta(fr), cFr: cartoesConta(fr), sTk: selosConta(tk), cTk: cartoesConta(tk), sOk: selosConta(UE.cascata)}));
""", tmp_path)
    assert ">Equipamento sem leitura</span>" in r["sFr"] and "HTTP 429" in r["sFr"] and "Trackers sem leitura" not in r["sFr"]
    assert "queda de rede sem leitura" in r["cFr"] and "equipamento sem leitura · trackers 26,7" in r["cFr"]
    assert ">Trackers sem leitura</span>" in r["sTk"] and "equipamento 3,6 · trackers sem leitura" in r["cTk"]
    assert "sem leitura" not in r["sOk"]
    assert "h.fracttal_ok === false" in TPL and "h.trk_ok === false" in TPL                         # e na tabela do mês a mês


@sem_node
def test_o_mes_a_mes_tem_o_esperado_pelo_pr_o_expurgo_e_o_real_e_o_resto_a_parte(tmp_path):
    meses = [dict(_CASCATA, m=11, p50=495.0, possivel=380.0, geracao=383.0, perda_rede=14.0, perda_equip=2.0, perda_trk=30.0, nao_explicado=-49.0, pr_anom=_ANOM),
             dict(_CASCATA, m=12), {"m": 10, "ok": False}]
    r = _node(_js_tela() + f"U = {json.dumps(_U)}; UM = {{meses: {json.dumps(meses)}}};\n" + """
const m = mesAMes();
const x = t => +m.slice(m.lastIndexOf("<rect", m.indexOf(t))).match(/x="([\\d.]+)"/)[1];
console.log(JSON.stringify({m, tracos: m.split('class="ef"').length - 1,
  xs: ["dez: esperado pelo PR", "dez: expurgo, queda de rede", "dez: real"].map(x)}));
""", tmp_path)
    m = r["m"]
    assert "Esperado, expurgos e real" in m and "À parte: operação e não explicado" in m
    assert m.count("esperado pelo PR ") == 1 and m.count(": esperado (P50") == 1                    # só os meses com cascata
    for t in ("dez: esperado pelo PR 133,4 MWh", "dez: real 163,4 MWh", "dez: expurgo, queda de rede 20,6 MWh",
              "dez: esperado final (sem o expurgo) 112,8 MWh", "dez: equipamento 3,6 MWh", "dez: trackers 26,7 MWh",
              "dez: não explicado -80,9 MWh (a conta não fecha: as perdas estimadas somam mais do que faltou)",
              "nov: esperado (P50, PR anômalo: POA baixa (31% da prevista)) 495,0 MWh", "nov: não explicado 66,0 MWh", "nov: real 383,0 MWh"):
        assert t in m, t
    assert "sol abaixo" not in m
    antes = lambda tit: m[m.rindex("<", 0, m.index(f"<title>{tit}")):m.index(f"<title>{tit}")]
    assert 'fill="var(--c-esp)"' in antes("dez: esperado pelo PR") and 'stroke="var(--alerta)"' not in antes("dez: esperado pelo PR")
    assert 'stroke="var(--alerta)"' in antes("nov: esperado (P50")                                   # o mês pelo P50, marcado
    assert 'fill="var(--c-ger-dia)"' in antes("dez: real") and 'stroke="var(--verde)"' in antes("dez: esperado final")
    assert r["xs"] == sorted(r["xs"]) and len(set(r["xs"])) == 3 and r["tracos"] == 2
    # a tabela: por qual referência cada mês foi, o expurgo (a rede) e a operação
    assert "<th>Esperado</th><th>Pelo</th><th>Real</th><th>× esp.</th><th>Expurgo (rede)</th><th>Operação</th>" in m
    assert "<td><b>20,6</b></td>" in m and "<td><b>30,3</b></td>" in m and ">P50</td>" in m and "<td>PR</td>" in m


# ── 7. o resumo que abre os Ofensores (no lugar do parecer do topo) e o bloco da equipe só com item ─────────────────────
@sem_node
def test_o_resumo_abre_os_ofensores_e_o_bloco_da_equipe_so_aparece_com_item(tmp_path):
    u = dict(_U, ger={"at": 66.0, "pr": 87.5, "meta": 71.5, "prod": 163.4, "p50": 231.0}, disp={"mes": 86.9, "h": 30.0},
             ofensores=[{"t": "Queda da usina ou da cabine", "s": "A usina caiu 4 vezes · 8,7 MWh no mês", "sev": "critico",
                         "cob": {"tom": "ok", "txt": "4 ocorrências do COS"}, "p": "Ver a proteção que atuou", "c": []},
                        {"t": "Tracker parado", "s": "3 trackers", "sev": "alerta", "cob": {"tom": "ok", "txt": "chamado aberto"}, "p": "Acompanhar", "c": []}],
             observacoes=[{"t": "Última ronda", "s": "12/12", "p": "vegetação no nível 2"}], ofensores_equipe=[])
    r = _node(_js_tela() + _linha("const ORDEM_SEM = ") + "".join(_func(f) for f in ("function prAnom(", "function resumoOf(", "function achados(", "function ofEquipe("))
              + f"U = {json.dumps(u)};\n" + """
let ACH = null, ACH_REC = false, OF_ED = null, OF_APAGA = null, PODE = true;
const OF_EST = {st: ""}, RASC = {}, EU = {identificado: true}, nomeMes = () => "dezembro de 2026", nickGuardado = () => "";
const aberto = achados();
ACH_REC = true; const recolhido = achados(); ACH_REC = false;
PODE = false; const soLe = achados(); PODE = true;
U.ofensores_equipe = [{id: "a1", nome: "Sombra da torre", comentario: "vista na ronda", quem: "Ana", ts: "2026-12-10T14:05:00", pode_mexer: true}];
const comItem = achados(); PODE = false; const comItemSoLe = achados(); PODE = true;
U.ofensores_equipe = []; OF_ED = "novo"; const incluindo = achados(); OF_ED = null;
U.ofensores = [U.ofensores[1]]; const outro = resumoOf();
U.ofensores = []; U.ger = {at: 101, pr: 80, meta: 71.5}; U.disp = {mes: 99.5}; U.ocorr = []; const bom = resumoOf(), semOf = achados();
U.ger = {at: null, motivo: "sem linha no Gerencial"}; U.disp = {mes: null}; const semDado = resumoOf();
console.log(JSON.stringify({aberto, recolhido, soLe, comItem, comItemSoLe, incluindo, outro, bom, semOf, semDado}));
""", tmp_path)
    a = r["aberto"]
    # o parecer saiu de cima dos números (Levi: "tire esse abaixo do esperado e coloca um breve resumo ali na parte de
    # ofensores, com [...] essa borda vermelha aí, explicando, o principal ofensor foi tal")
    assert "return topoUsina() + kpisUsina() + achados()" in TPL and "function parecer(" not in TPL and ".parecer" not in TPL
    assert a.index('<div class="of-res" style="border-left-color:') < a.index('<ol class="ach">') and ">Abaixo do esperado</span>" in a
    # só o que está abaixo entra na frase (o PR de 87,5% passa da meta de 71,5% e fica de fora)
    assert "Geração em <strong>66% do P50</strong> e disponibilidade de <strong>86,9%</strong>. " in a and "PR de" not in a[:a.index('<ol class="ach">')]
    assert "O principal ofensor foi <strong>queda da usina ou da cabine</strong>: A usina caiu 4 vezes · 8,7 MWh no mês. Depois, tracker parado." in a
    # o que o COS tirou não se repete quando o principal ofensor já diz o número; com outro ofensor na frente, aparece
    assert "As ocorrências do COS tiraram" not in a and "As ocorrências do COS tiraram <strong>8,7 MWh</strong>." in r["outro"]
    # o resumo fica à vista com o bloco recolhido; a lista e o resto não
    assert 'class="of-res"' in r["recolhido"] and '<ol class="ach">' not in r["recolhido"] and "of-novo" not in r["recolhido"]
    # sem ofensor da equipe no mês: nem o título nem "Nenhum neste mês"; só o botão, para quem grava
    assert "Incluídos pela equipe" not in a and "Nenhum neste mês" not in a and 'class="of-eq"' not in a
    assert '<div class="of-novo"><button class="btn" data-ofnovo="1">+ Incluir ofensor</button>' in a
    assert "data-ofnovo" not in r["soLe"] and "of-novo" not in r["soLe"] and "Incluídos pela equipe" not in r["soLe"]
    # com algum (ou incluindo): o bloco com fundo, o título e o botão
    c = r["comItem"]
    assert '<div class="of-eq">' in c and "Incluídos pela equipe" in c and "Sombra da torre" in c and "of-novo" not in c
    assert '<button class="btn" data-ofnovo="1">+ Incluir ofensor</button>' in c and "data-ofnovo" not in r["comItemSoLe"] and "Sombra da torre" in r["comItemSoLe"]
    assert '<div class="of-eq">' in r["incluindo"] and 'class="of-form"' in r["incluindo"] and "data-ofnovo" not in r["incluindo"]
    # as observações e os incluídos pela equipe com o fundo dos cartões da conta de energia ("uma cor diferente para
    # mostrar que a gente está separando a informação")
    assert '<div class="obs-l">' in a
    assert ".obs-l,.of-eq{margin-top:12px;padding:12px 14px;border:1px solid var(--linha2);border-radius:10px;background:var(--sup3)}" in TPL
    # no esperado e sem ofensor; e sem a geração do mês
    assert ">No esperado</span>" in r["bom"] and "<p>Nenhum ofensor no mês.</p>" in r["bom"]
    assert "Sem ocorrência de inversor, queda da usina ou da cabine" in r["semOf"]
    assert ">Sem dado</span>" in r["semDado"] and "<p>Sem a geração do mês no Gerencial (sem linha no Gerencial). Nenhum ofensor no mês.</p>" in r["semDado"]


@pytest.mark.skipif(not NODE, reason="sem o node")
def test_o_javascript_da_tela_segue_com_sintaxe_valida(tmp_path):
    import re
    js = max(re.findall(r"<script>(.*?)</script>", TPL, re.S), key=len).replace("{% raw %}", "").replace("{% endraw %}", "")
    f = tmp_path / "au.js"
    f.write_text(js, encoding="utf-8")
    r = subprocess.run([NODE, "--check", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


@sem_node
def test_o_simular_pr_pelo_goes_19_e_pelo_lsa_saf(tmp_path):
    """Levi, 17/12/2026: "na parte do dia a dia ali, não tá aparecendo a opção do GOES nem do LSA, não. Tem que aparecer"."""
    sat = {k: {**v, "goes": round(v["sarah"] * 0.97, 2), "lsa": round(v["sarah"] * 1.04, 2)} for k, v in _SAT.items()}
    r = _node(_js_tela() + f"U = {json.dumps(_U)}; SIM.on = true; SIM.dias = {json.dumps(sat)};\n" + """
SIM.fontes = {ghi: {erro: ""}, sarah: {erro: ""}, inpe: {erro: ""}, goes: {erro: ""}, lsa: {erro: ""}};
SIM.base = "goes"; const goes = diaADia(), prsG = U.dias.map(d => prDe(d, "goes"));
SIM.base = "lsa"; const lsa = botaoSim(), prsL = U.dias.map(d => prDe(d, "lsa"));
SIM.vista = "pr"; const pr = tabelaSim();
console.log(JSON.stringify({goes, prsG, lsa, prsL, pr}));
""", tmp_path)
    assert "Simular PR · GOES-19 " in r["goes"] and 'data-simbase="goes" aria-checked="true"' in r["goes"] and "PR simulado · GOES-19" in r["goes"]
    assert "Simular PR · LSA SAF " in r["lsa"] and 'data-simbase="lsa" aria-checked="true"' in r["lsa"]
    for b, prs in (("goes", r["prsG"]), ("lsa", r["prsL"])):
        for d, got in zip(_U["dias"], prs):
            assert got == pytest.approx(_pr_sim(d, sat[str(d["d"])][b]), rel=1e-9), (b, d["d"])
    assert "PR · GOES-19" in r["pr"] and "PR · LSA SAF" in r["pr"]
