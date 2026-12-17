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
      "curva": None, "curva_so": "API PV", "gemeo": None, "sem_expl": [9], "sem_poa": [], "invs": [],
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
_CASCATA = {"ok": True, "p50": 231.0, "possivel": 133.4, "geracao": 163.4, "perda_rede": 20.6, "perda_equip": 3.6, "perda_trk": 26.7,
            "nao_explicado": -80.9, "pr_real": 0.8755, "pr_meta": 0.715}


def _js_tela():
    """As funções do dia a dia e da conta de energia, com o resto da tela dublado."""
    return ("\n".join(_linha(p) for p in (
        "const esc = ", "const n1 = ", "const pc = ", "const COR = ", "const sem3 = ", "const semDisp = ", "const SEM = ", "const MN = ",
        "const dd2 = ", "const SER = ", "const ano = ", "const diaIso = ", "const nomeDia = ", "const perdaTipo = ", "const perdaDia = ",
        "const perdaMes = ", "const ehQueda = ", "const geradoMes = ", "const metaPr = ", "const passoBom = "))
        + _linha("const contaEnergia = ", 2) + _linha("const HACH = ", 2)
        + "".join(_func(f) for f in ("function notaPoa(", "function selosDia(", "function diaADia(", "function graficoDias(", "function tipDia(",
                                     "function faixaDia(", "function ponte(", "function selosConta(", "function barrasConta(", "function cartoesConta(",
                                     "function mesAMes("))
        + """
let U = null, DIA = null, MODO_DIA = "mes", PONTE = "mes", UE = null, UEERR = "", UM = null, MES = "2026-12";
const MET = {}, COMO = m => m;
const compararInversores = () => "[comparar]", curvaInversores = () => "[curva dos inversores]", curvaGemeo = () => "[curva do gêmeo]",
      sugGemeo = () => "[sugestões]", lenteGemeo = () => "", barraSeNao = () => "[se não tivesse]", gemOk = () => false, lerMeses = () => {};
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
const tudo = graficoDias();
SER.queda = false; const semQueda = graficoDias(); SER.queda = true;
SER.pr = false; const semPr = graficoDias(); SER.pr = true;
SER.disp = false; SER.sem = false; const semDisp_ = graficoDias();
console.log(JSON.stringify({tudo, semQueda, semPr, semDisp_,
  marcas: conta(tudo, 'class="mq"'), marcasSem: conta(semQueda, 'class="mq"'), caixas: conta(tudo, 'class="pq"')}));
""", tmp_path)
    t = r["tudo"]
    # os dois grupos, na ordem, com os sete itens
    assert t.index("<em>Parâmetros</em>") < t.index('data-ser="ger"') < t.index('data-ser="pr"') < t.index('data-ser="poa"') \
        < t.index("<em>Atenções</em>") < t.index('data-ser="disp"') < t.index('data-ser="queda"') < t.index('data-ser="sem"')
    # cada parâmetro no seu quadro, com a referência dele; a POA em linha tracejada (Levi, 17/12, vendo a bancada)
    for nome in ("Geração <tspan", "PR <tspan", "POA <tspan", "P50 do dia", "meta de PR", "prevista"):
        assert nome in t, nome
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
    # desligar o PR tira o quadro e a meta dele; desligar a disponibilidade e o dia sem explicação tira as faixas
    svg = r["semPr"][r["semPr"].index("<svg"):]                       # o item da legenda segue lá (apagado), com o título dele
    assert "meta de PR" not in svg and "PR <tspan" not in svg and "Geração <tspan" in svg and 'class="lg off" data-ser="pr"' in r["semPr"]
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


# ── 4. o esperado, cada expurgo, o esperado final e o real; os cartões embaixo e os selos em cima ──────────────────────
@sem_node
def test_a_conta_de_energia_tem_as_colunas_lado_a_lado_os_cartoes_embaixo_e_os_selos_em_cima(tmp_path):
    r = _node(_js_tela() + f"U = {json.dumps(_U)}; UE = {{cascata: {json.dumps(_CASCATA)}}};\n" + """
const k = contaEnergia(UE.cascata), p = ponte();
const solAcima = {...UE.cascata, possivel: 240, nao_explicado: 25.7};
const semExp = {...UE.cascata, possivel: 231, perda_rede: 0, nao_explicado: 37.3};
console.log(JSON.stringify({k, p, bSol: barrasConta(solAcima), sSol: selosConta(solAcima), bSem: barrasConta(semExp)}));
""", tmp_path)
    k, p = r["k"], r["p"]
    # a mesma conta da cascata, só agrupada: expurgo = sol abaixo + queda de rede; operação = equipamento + trackers
    assert round(k["solab"], 1) == 97.6 and round(k["exp"], 1) == 118.2 and round(k["sem"], 1) == 112.8 and round(k["op"], 1) == 30.3
    assert round(_CASCATA["p50"] - k["exp"] - k["op"] - k["ne"], 1) == _CASCATA["geracao"]          # fecha no real
    # só barras, lado a lado: o esperado, cada expurgo na SUA coluna (não juntos), o esperado final e o real
    barras = p[p.index("<svg"):p.index("</svg>")]
    assert barras.index(">Esperado</text>") < barras.index(">Sol abaixo</text>") < barras.index(">Queda de rede</text>") \
        < barras.index(">Esperado final</text>") < barras.index(">Real</text>")
    for txt in (">231,0</text>", ">−97,6</text>", ">−20,6</text>", ">112,8</text>", ">163,4</text>", ">sem o expurgo</text>", ">145% do esperado final</text>"):
        assert txt in barras, txt
    assert barras.count(">expurgo</text>") == 2 and ">Expurgo</text>" not in barras
    # a operação e o não explicado saíram das colunas (eram cinco perdas em escada)
    assert ">Trackers</text>" not in barras and ">Equipamento</text>" not in barras and "Não explicado" not in barras
    # embaixo das barras, as informações: os três cartões, depois do gráfico e da barra "se não tivesse"
    c = p[p.index('<div class="resumo linha">'):]
    assert p.index("[se não tivesse]") < p.index('<div class="resumo linha">')
    assert c.index(">Expurgo<") < c.index(">Operação<") < c.index(">Não explicado<")
    for txt in ("118,2 MWh", "sol abaixo 97,6 · queda de rede 20,6 (pelo COS 8,7)", "30,3 MWh", "equipamento 3,6 · trackers 26,7", "-80,9 MWh",
                "negativo: a conta estourou"):
        assert txt in c, txt
    # o que era frase virou selo ao lado do título, com o porquê no mouse
    cab = p[:p.index('<div class="ponte-g">')]
    assert '<span class="tag crit" title="A cascata pôs mais perda do que a usina perdeu' in cab and ">Conta estourou</span>" in cab
    assert ">PR da cascata 87,6%</span>" in cab and 'data-ponte="mm"' in cab
    assert "alerta-l" not in p and "en-frase" not in p and "A cascata tem a régua dela (PR" not in p
    # o sol acima do P50 não é expurgo: sem a coluna do sol, o selo diz, e o esperado final só tira a queda de rede
    assert ">Sol abaixo</text>" not in r["bSol"] and ">Queda de rede</text>" in r["bSol"] and ">210,4</text>" in r["bSol"]
    assert ">Sol 9,0 MWh acima do P50</span>" in r["sSol"] and "Conta estourou" not in r["sSol"]
    # sem expurgo nenhum: só o esperado e o real, medido contra o próprio esperado
    assert ">Esperado final</text>" not in r["bSem"] and ">expurgo</text>" not in r["bSem"] and ">71% do esperado</text>" in r["bSem"]


@sem_node
def test_o_mes_a_mes_tem_o_esperado_cada_expurgo_e_o_real_e_o_resto_a_parte(tmp_path):
    meses = [dict(_CASCATA, m=11, p50=495.0, possivel=380.0, geracao=383.0, perda_rede=14.0, perda_equip=2.0, perda_trk=30.0, nao_explicado=-49.0),
             dict(_CASCATA, m=12), {"m": 10, "ok": False}]
    r = _node(_js_tela() + f"U = {json.dumps(_U)}; UM = {{meses: {json.dumps(meses)}}};\n" + """
const m = mesAMes();
const x = t => +m.slice(m.lastIndexOf("<rect", m.indexOf(t))).match(/x="([\\d.]+)"/)[1];
console.log(JSON.stringify({m, n: m.split("esperado (P50) ").length - 1, tracos: m.split('class="ef"').length - 1,
  xs: ["dez: esperado (P50)", "dez: expurgo, sol abaixo", "dez: expurgo, queda de rede", "dez: real"].map(x)}));
""", tmp_path)
    m = r["m"]
    assert "Esperado, expurgos e real" in m and "À parte: operação e não explicado" in m and r["n"] == 2       # só os meses com cascata
    for t in ("dez: esperado (P50) 231,0 MWh", "dez: real 163,4 MWh", "dez: expurgo, sol abaixo 97,6 MWh", "dez: expurgo, queda de rede 20,6 MWh",
              "dez: esperado final (sem o expurgo) 112,8 MWh", "dez: equipamento 3,6 MWh", "dez: trackers 26,7 MWh",
              "dez: não explicado -80,9 MWh (a conta estourou)", "nov: real 383,0 MWh"):
        assert t in m, t
    # cada expurgo na sua barra, lado a lado (não empilhados), na ordem das colunas do mês; o esperado final num traço no real
    assert r["xs"] == sorted(r["xs"]) and len(set(r["xs"])) == 4 and r["tracos"] == 2
    # a tabela dos números leva os totais do expurgo e da operação
    assert "<th>Esperado</th><th>Real</th><th>× esp.</th><th>Expurgo</th>" in m and "<td><b>118,2</b></td>" in m and "<td><b>30,3</b></td>" in m


@pytest.mark.skipif(not NODE, reason="sem o node")
def test_o_javascript_da_tela_segue_com_sintaxe_valida(tmp_path):
    import re
    js = max(re.findall(r"<script>(.*?)</script>", TPL, re.S), key=len).replace("{% raw %}", "").replace("{% endraw %}", "")
    f = tmp_path / "au.js"
    f.write_text(js, encoding="utf-8")
    r = subprocess.run([NODE, "--check", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
