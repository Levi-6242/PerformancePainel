# -*- coding: utf-8 -*-
"""Análise de inversores (16/12/2026): o painel de desvio de inversores da Gabriela (Performance), na plataforma.

Levi, 16/12/2026: "a Gabriela fez essa visão aí, eu quero que você coloque [...] como análise de inversores logo abaixo de
análise das usinas, e aí eu vou olhar como está no Nexus, e uma parte eu vou trazer para análise das usinas". O painel
dela era um artefato do Claude que lia os .xlsx da pasta de backups no navegador; aqui ele lê os BDs do banco (bd_api,
os mesmos da Análise das usinas), as strings e o kWp por inversor do cadastro (Equipamentos + a estrutura do Nexus) e as
metas do mês. As regras e os números são os do guia dela (docs/analise-de-inversores.md): cada constante cita a seção.

Regra sem Flask: o app.py abre o livro e acha o cadastro; este módulo lê as abas e faz as contas. O Notion do painel dela
(o ✎ do inversor com registro aberto) virou a observação do inversor da Análise das usinas, que a equipe já escreve.
"""
from __future__ import annotations

import math
import re
import statistics
import unicodedata
from array import array
from datetime import date, datetime, timedelta
from datas import ler_data

# ── parâmetros (guia, seção 7) ─────────────────────────────────────────────────────────────────────────────────────────
POA_MIN, POA_MAX = 0.5, 10.0          # POA válido, kWh/m² no dia (6.1): fora disso o PR do dia não entra no do período
OFF = -0.995                          # desvio ≤ −99,5% = desligado (5.3)
LIMITE_PADRAO = -0.05                 # limite de alerta (5.3), ajustável na tela
CONGELADO_DIAS = 3                    # POA igual em 3 dias seguidos ou mais (6.3)
PR_MIN, PR_MAX = 0.5, 1.0             # geração × POA coerente (6.3)
ETM_DIFF = 0.20                       # ETM 1 × ETM 2 (6.3)
MEDIDOR_DIFF = 0.05                   # inversores × medidor (6.3)
FAIXAS_PR = (-3.0, -8.0, -15.0)       # p.p. contra o PR previsto do mês, na visão da carteira (4.2)
MAX_DIAS = 400                        # período mais longo que a tela pede (um ano e pouco)
REFS = ("mediana", "max_usina", "max_skid")
NORMS = ("strings", "kwp", "bruta")
CARTEIRAS = ("geral", "thopen")

# a aba do BD_Thopen → a usina do cadastro (guia, 2.2)
DEPARA_THOPEN = {"Bernardino": "Bernardino de Campos", "Córrego": "Córrego do Sapucaia", "Poconé": "Poconé 1",
                 "Saturnino": "Saturnino 1", "Santana": "Santana do Ipanema", "Bento da Una": "São Bento do Una",
                 "Marajoara 1": "Marajoara I", "Piracicaba 1": "Piracicaba I"}

# as regras de ETM suspeito (guia, 6.3): código → nível, nome, critério, causa provável e o que verificar
REGRAS = {
    "poa_zero": ("critico", "POA zerado ou vazio", "POA vazio ou 0 com geração no dia",
                 "ETM sem comunicação; dia não importado", "comunicação da ETM; importação no BD"),
    "poa_faixa": ("critico", "POA fora da faixa", "POA diferente de 0 e fora de 0,5 a 10 kWh/m²",
                  "unidade ou escala (W/m², Wh/m²); fórmula; digitação", "escala do datalogger; fórmula da coluna"),
    "poa_congelado": ("critico", "POA congelado", "POA igual em 3 dias seguidos ou mais (marca a sequência toda)",
                      "sensor travado; supervisório repetindo o último valor; valor copiado",
                      "curva intradiária; comunicação"),
    "ger_poa": ("critico", "Geração × POA incoerente", "POA válido, com geração, e PR do dia abaixo de 50% ou acima de 100%",
                "piranômetro sujo, sombreado, desnivelado ou de outro bloco; geração incompleta",
                "GHI e usinas vizinhas; limpeza e nivelamento; inversores faltando"),
    "poa_ghi": ("atencao", "POA menor que GHI", "POA válido, GHI maior que 0 e POA menor que o GHI",
                "normal em fixa pouco inclinada; em tracker, o sensor ou o tracker", "posição do sensor e dos trackers"),
    "etm_diff": ("atencao", "ETM 1 × ETM 2", "duas ou mais colunas de IPOA (sem a DEF) e a diferença passa de 20%",
                 "sujidade, sombra, falha, calibração", "qual ETM destoa do GHI e das vizinhas"),
    "medidor": ("atencao", "Inversores × medidor", "soma dos inversores e o medidor diferem mais de 5%",
                "inversor sem dado; medidor; perdas; fórmula", "inversores vazios; leitura do medidor"),
}
POA_ANOMALO = ("poa_zero", "poa_faixa", "poa_congelado")     # o PR do dia não é confiável (4.2, o quadrado hachurado)
NAN = float("nan")


def nrm(s) -> str:
    """Nome para casar usinas: sem acento, sem espaço nem pontuação, minúsculo."""
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", s)


def _num(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        f = float(v)
        return f if math.isfinite(f) else None
    if isinstance(v, str):
        t = v.strip()
        if not t:
            return None
        if "," in t:
            t = t.replace(".", "").replace(",", ".")
        try:
            f = float(t)
        except ValueError:
            return None
        return f if math.isfinite(f) else None
    return None


def _dia(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, str):
        t = v.strip()[:10]
        for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
            try:
                return ler_data(t, fmt).date()
            except ValueError:
                pass
    return None


def chave_inv(nome) -> tuple:
    """A ordem dos inversores pelo número (guia, 2.1): 1.1, 1.2 … 1.10, e não a do texto (1.1, 1.10, 1.2)."""
    t = tuple(int(x) for x in re.findall(r"\d+", str(nome or "")))
    return t or (10 ** 6,)


def skid(nome) -> str:
    """O SKID é o número antes do ponto (guia, 5.2): 3.2 → "3". Inversor sem ponto ("Inversor 5") fica sem SKID."""
    m = re.search(r"(\d+)\s*\.\s*\d+", str(nome or ""))
    return m.group(1) if m else ""


def aba_ignorada(nome) -> bool:
    n = str(nome or "").lower()
    return "backup" in n or "hist" in n


def _cabecalho(linhas, exigidas, ate=4):
    """(cabeçalho em minúsculas, cabeçalho como está, o resto das linhas) pela 1ª linha das `ate` primeiras que tem todas
    as `exigidas`; None sem ela."""
    for _ in range(ate):
        r = next(linhas, None)
        if r is None:
            return None
        h = [str(c).strip() if isinstance(c, str) else "" for c in r]
        lo = [x.lower() for x in h]
        if all(e in lo for e in exigidas):
            return lo, h, linhas
    return None


def ler_aba(nome, linhas) -> dict | None:
    """A aba de uma usina (guia, 2.1) → {aba, usina_col, invs, dates, gen, poa, ghi, med, met} ou None (sem o cabeçalho
    `Usina` e `Data` nas 3 primeiras linhas, ou sem coluna de inversor). `gen` = uma array por dia, NaN onde a célula
    está vazia (0 é desligado; vazio é sem dado); o dia entra se pelo menos um inversor tem valor."""
    c = _cabecalho(iter(linhas), ("usina", "data"), ate=3)
    if not c:
        return None
    lo, h, linhas = c
    i_usina, i_data = lo.index("usina"), lo.index("data")
    invs = sorted([(i, h[i]) for i in range(len(h)) if lo[i].startswith("inversor")], key=lambda t: chave_inv(t[1]))
    if not invs:
        return None
    ipoa = [(i, h[i]) for i in range(len(h)) if lo[i].startswith("ipoa") and "previsto" not in lo[i]]
    i_def = next((i for i, n in ipoa if "def" in n.lower()), None)
    i_poa = i_def if i_def is not None else (ipoa[0][0] if ipoa else None)
    poa_cols = [(i, n) for i, n in ipoa if i != i_def]
    ghi = [(i, h[i]) for i in range(len(h)) if "ghi" in lo[i] and "previsto" not in lo[i]]
    med = [(i, h[i]) for i in range(len(h)) if lo[i].startswith("multimedidor") or lo[i].startswith("energia produzida")]
    por_dia, usina_col = {}, ""
    for r in linhas:
        n = len(r)
        d = _dia(r[i_data]) if i_data < n else None
        if d is None:
            continue
        g = [_num(r[i]) if i < n else None for i, _ in invs]
        if all(x is None for x in g):
            continue
        if not usina_col and i_usina < n and r[i_usina] not in (None, ""):
            usina_col = str(r[i_usina]).strip()

        def pega(i, r=r, n=n):
            return _num(r[i]) if i is not None and i < n else None
        mv = [x for x in (pega(i) for i, _ in med) if x is not None]
        gv = [pega(i) for i, _ in ghi]
        por_dia[d] = (array("d", [NAN if x is None else x for x in g]), pega(i_poa),
                      next((x for x in gv if x is not None), None), [pega(i) for i, _ in poa_cols], gv,
                      round(sum(mv), 3) if mv else None)
    dias = sorted(por_dia)
    return {"aba": str(nome), "usina_col": usina_col, "invs": [n for _, n in invs],
            "dates": [d.isoformat() for d in dias], "gen": [por_dia[d][0] for d in dias],
            "poa": [por_dia[d][1] for d in dias], "ghi": [por_dia[d][2] for d in dias],
            "med": [por_dia[d][5] for d in dias],
            "met": {"poaUsado": dict(ipoa).get(i_poa, "") if i_poa is not None else "",
                    "poaCols": [n for _, n in poa_cols], "poaV": [por_dia[d][3] for d in dias],
                    "ghiCols": [n for _, n in ghi], "ghiV": [por_dia[d][4] for d in dias],
                    "medNome": " + ".join(n for _, n in med)}}


def _tabela(linhas, exigidas):
    """As linhas de uma aba de cadastro como dicionários pelo cabeçalho em minúsculas (o cabeçalho nas 4 primeiras)."""
    c = _cabecalho(iter(linhas), exigidas)
    if not c:
        return []
    lo, _h, linhas = c
    out = []
    for r in linhas:
        d = {lo[i]: r[i] for i in range(min(len(lo), len(r))) if lo[i]}
        if any(v not in (None, "") for v in d.values()):
            out.append(d)
    return out


def _col(d, *comecos):
    """O valor da 1ª coluna do dicionário cujo nome começa com um dos `comecos` (os nomes têm °/º e acento variando)."""
    for c in comecos:
        for k, v in d.items():
            if nrm(k).startswith(nrm(c)) and v not in (None, ""):
                return v
    return None


def _fracao(v):
    """PR previsto: a planilha tem 0,768 ou 76,8."""
    f = _num(v)
    if f is None or f <= 0:
        return None
    return f / 100 if f > 1.5 else f


def _mes(v):
    d = _dia(v)
    return d.strftime("%Y-%m") if d else None


def ler_livro(wb, carteira: str) -> dict:
    """O livro inteiro → {"plantas": {aba: planta}, "kwp": {nrm: kWp}, "mensal": {nrm: {"AAAA-MM": {alvo, pr}}},
    "falhas": [...]}. Geral = BD_Performance (Info Geral, Info Mensal, Falhas); Thopen = BD_Thopen (Dados Gerais Usinas,
    Dados Mensais e Dados Mensais 2026). Guia, seção 2."""
    plantas, kwp, mensal, falhas = {}, {}, {}, []
    cadastro = {"info geral", "info mensal", "falhas", "equipamentos", "dados gerais usinas", "dados mensais",
                "dados mensais 2026"}
    for nome in wb.sheetnames:
        lo = nome.strip().lower()
        ws = wb[nome]
        if lo in cadastro:
            linhas = ws.iter_rows(values_only=True)
            if lo == "info geral":
                for d in _tabela(linhas, ("usina",)):
                    p = _num(_col(d, "potência (kwp)", "potencia (kwp)"))
                    if d.get("usina") and p:
                        kwp.setdefault(nrm(d["usina"]), p)
            elif lo == "dados gerais usinas":
                for d in _tabela(linhas, ("usina",)):
                    p = _num(_col(d, "potência (mwp)", "potencia (mwp)"))
                    for u in (d.get("usina"), d.get("nome")):
                        if u and p:
                            kwp.setdefault(nrm(u), round(p * 1000, 3))
            elif lo == "info mensal":
                for d in _tabela(linhas, ("usina",)):
                    m = _mes(_col(d, "mês", "mes"))
                    if d.get("usina") and m:
                        mensal.setdefault(nrm(d["usina"]), {})[m] = {
                            "alvo": _num(_col(d, "p50 (mwh)")), "pr": _fracao(_col(d, "pr previsto"))}
            elif lo == "dados mensais 2026":
                # o ano corrente da Thopen: a meta em kWh e o PR do ano; vale sobre o "Dados Mensais"
                for d in _tabela(linhas, ("usina",)):
                    m = _mes(_col(d, "mês", "mes"))
                    if d.get("usina") and m:
                        meta = _num(_col(d, "meta (2026)"))
                        mensal.setdefault(nrm(d["usina"]), {})[m] = {
                            "alvo": round(meta / 1000, 3) if meta else None, "pr": _fracao(_col(d, "pr (2026)"))}
            elif lo == "dados mensais":
                for d in _tabela(linhas, ("usina",)):
                    m = _mes(_col(d, "mês", "mes"))
                    if not (d.get("usina") and m):
                        continue
                    u = mensal.setdefault(nrm(d["usina"]), {})
                    if m in u and (u[m].get("alvo") or u[m].get("pr")):
                        continue                                    # o "Dados Mensais 2026" já disse
                    u[m] = {"alvo": _num(_col(d, "meta (mwh)")) or _num(_col(d, "p50 (mwh)")),
                            "pr": _fracao(_col(d, "pr previsto"))}
            elif lo == "falhas":
                for d in _tabela(linhas, ("usina", "equipamento")):
                    ini = d.get("data da ocorrência") or d.get("data da ocorrencia")
                    if not (d.get("usina") and isinstance(ini, (datetime, date))):
                        continue
                    ret = d.get("data de retorno")
                    falhas.append({"u": str(d["usina"]).strip(), "e": str(d.get("equipamento") or "").strip(),
                                   "t": str(d.get("tipo de perda") or "").strip(),
                                   "i": ini.isoformat(sep=" ", timespec="minutes") if isinstance(ini, datetime) else ini.isoformat(),
                                   "r": (ret.isoformat(sep=" ", timespec="minutes") if isinstance(ret, datetime)
                                         else ret.isoformat() if isinstance(ret, date) else ""),
                                   "o": str(d.get("observações") or d.get("observacoes") or "").strip()[:300]})
            continue
        if aba_ignorada(nome):
            continue
        p = ler_aba(nome, ws.iter_rows(values_only=True))
        if p and p["dates"]:
            plantas[p["aba"]] = p
    return {"carteira": carteira, "plantas": plantas, "kwp": kwp, "mensal": mensal, "falhas": falhas}


def resumo(livro) -> list:
    """A lista das usinas da carteira, com até que dia cada uma tem dado (guia, 3)."""
    return sorted(({"aba": p["aba"], "usina": p["usina_col"] or p["aba"], "dados_ate": p["dates"][-1],
                    "primeiro": p["dates"][0], "n_inv": len(p["invs"])} for p in livro["plantas"].values()),
                  key=lambda x: nrm(x["aba"]))


def casar(invs, mapa) -> dict:
    """O valor do cadastro de cada inversor da aba (guia, 2.2): pelo nome; pelo número (1.1 = Inversor 1.1); e quando a
    aba diz "Inversor 5" e o cadastro "Inversor 1.5" (um SKID só), pelo número depois do ponto."""
    if not mapa:
        return {}
    por_nome = {re.sub(r"\s+", "", str(k).lower()): v for k, v in mapa.items()}
    por_num = {}
    for k, v in mapa.items():
        por_num.setdefault(chave_inv(k), v)
    skids = {t[0] for t in por_num if len(t) == 2}
    out = {}
    for inv in invs:
        k = re.sub(r"\s+", "", str(inv).lower())
        t = chave_inv(inv)
        if k in por_nome:
            out[inv] = por_nome[k]
        elif t in por_num:
            out[inv] = por_num[t]
        elif len(skids) == 1 and len(t) == 1 and (next(iter(skids)), t[0]) in por_num:
            out[inv] = por_num[(next(iter(skids)), t[0])]
    return out


def flags_etm(planta, kwp) -> list:
    """As regras de ETM suspeito de cada dia da série inteira (guia, 6.3): lista de códigos por dia. O congelado olha a
    série toda, para a sequência que começa antes do período também marcar os dias dele."""
    poa, n = planta["poa"], len(planta["dates"])
    out = [[] for _ in range(n)]
    i = 0
    while i < n:
        p = poa[i]
        if p is not None and p > 0:
            j = i
            while j + 1 < n and poa[j + 1] is not None and round(poa[j + 1], 6) == round(p, 6):
                j += 1
            if j - i + 1 >= CONGELADO_DIAS:
                for k in range(i, j + 1):
                    out[k].append("poa_congelado")
            i = j + 1
        else:
            i += 1
    for i in range(n):
        g = [x for x in planta["gen"][i] if not math.isnan(x)]
        soma = sum(g) if g else 0.0
        p = poa[i]
        if (p is None or p == 0) and soma > 0:
            out[i].append("poa_zero")
        if p is not None and p != 0 and (p < POA_MIN or p > POA_MAX):
            out[i].append("poa_faixa")
        valido = p is not None and POA_MIN <= p <= POA_MAX
        if valido and soma > 0 and kwp:
            pr = soma / (kwp * p)
            if pr < PR_MIN or pr > PR_MAX:
                out[i].append("ger_poa")
        gh = planta["ghi"][i]
        if valido and gh is not None and gh > 0 and p < gh:
            out[i].append("poa_ghi")
        etms = [x for x in planta["met"]["poaV"][i] if x is not None and x > 0]
        if len(etms) >= 2 and (max(etms) - min(etms)) / max(etms) > ETM_DIFF:
            out[i].append("etm_diff")
        m = planta["med"][i]
        if m is not None and m > 0 and soma > 0 and abs(soma - m) / m > MEDIDOR_DIFF:
            out[i].append("medidor")
    ordem = list(REGRAS)
    return [sorted(set(f), key=ordem.index) for f in out]


def pr_do_dia(soma, kwp, poa):
    if soma is None or not kwp or poa is None or not (POA_MIN <= poa <= POA_MAX):
        return None
    return soma / (kwp * poa)


def _r(v, n=4):
    return None if v is None else round(v, n)


def _mesmo_equip(falha_e, inv, sk, nomes_usina) -> bool:
    """A falha é do inversor, da usina inteira ("UFV" ou o nome da usina) ou do SKID ("UG 03" = SKID 3)? Guia, 5.6."""
    e = str(falha_e or "").strip()
    if not e:
        return False
    ne = nrm(e)
    if ne in ("ufv", "usina") or ne in nomes_usina:
        return True
    if ne.startswith("inversor") and chave_inv(e) == chave_inv(inv):
        return True
    m = re.match(r"^\s*ug\s*0*(\d+)\s*$", e, re.I)
    return bool(m and sk and int(m.group(1)) == int(sk))


def falhas_da_usina(falhas, nomes) -> list:
    ks = {nrm(n) for n in nomes if n}
    return [f for f in falhas if nrm(f["u"]) in ks]


def _cruza(f, de, ate) -> bool:
    ini = f["i"][:10]
    fim = (f["r"] or f["i"])[:10]
    return ini <= ate and fim >= de


def analisar_usina(planta, cad, de, ate, ref="mediana", norm="strings", limite=LIMITE_PADRAO) -> dict:
    """O desvio de cada inversor dia a dia no período, os indicadores, o ranking, os SKIDs, as ocorrências e o dado da
    ETM (guia, seções 5 e 6). `cad` = {"strings", "kwpInv" (pelo nome do cadastro), "kwp", "kwp_fonte", "mensal",
    "falhas" (as da usina), "obs" ({inversor: {txt, quem, ts}}), "nomes" (os nomes da usina)}."""
    ref = ref if ref in REFS else "mediana"
    norm = norm if norm in NORMS else "strings"
    invs, todas = planta["invs"], planta["dates"]
    idx = [i for i, d in enumerate(todas) if de <= d <= ate]
    dias = [todas[i] for i in idx]
    ni = len(invs)
    strings = casar(invs, cad.get("strings") or {})
    kwpinv = casar(invs, cad.get("kwpInv") or {})
    obs = casar(invs, cad.get("obs") or {})
    base = strings if norm == "strings" else kwpinv if norm == "kwp" else None
    sem_cad = [] if base is None else [v for v in invs if not (_num(base.get(v)) or 0) > 0]
    bruta = base is None or bool(sem_cad)
    div = [1.0 if bruta else float(_num(base[v])) for v in invs]
    sks = [skid(v) for v in invs]
    kwp = cad.get("kwp")
    nomes_nrm = {nrm(n) for n in cad.get("nomes") or [] if n}
    flags_todas = flags_etm(planta, kwp)

    gen = [[None] * len(idx) for _ in range(ni)]
    nor = [[None] * len(idx) for _ in range(ni)]
    des = [[None] * len(idx) for _ in range(ni)]
    rf = [[None] * len(idx) for _ in range(ni)]
    per = [[0.0] * len(idx) for _ in range(ni)]
    soma_d, pr_d, poa_d, ghi_d, med_d, flags = [], [], [], [], [], []
    for j, i in enumerate(idx):
        g = planta["gen"][i]
        for k in range(ni):
            if not math.isnan(g[k]):
                gen[k][j] = g[k]
                nor[k][j] = g[k] / div[k]
        if ref == "max_skid":
            mx = {}
            for k in range(ni):
                x = nor[k][j]
                if x is not None and x > 0:
                    mx[sks[k]] = max(mx.get(sks[k], 0.0), x)
            refk = [mx.get(sks[k]) for k in range(ni)]
        else:
            pos = [nor[k][j] for k in range(ni) if nor[k][j] is not None and nor[k][j] > 0]
            r = (statistics.median(pos) if ref == "mediana" else max(pos)) if pos else None
            refk = [r] * ni
        for k in range(ni):
            x, r = nor[k][j], refk[k]
            rf[k][j] = r
            if x is not None and r:
                des[k][j] = (x - r) / r
                per[k][j] = max(0.0, r - x) * div[k]
        vals = [x for x in (gen[k][j] for k in range(ni)) if x is not None]
        soma = sum(vals) if vals else None
        soma_d.append(soma)
        poa_d.append(planta["poa"][i])
        ghi_d.append(planta["ghi"][i])
        med_d.append(planta["med"][i])
        pr_d.append(pr_do_dia(soma, kwp, planta["poa"][i]))
        flags.append(flags_todas[i])

    # indicadores (guia, 5.4)
    validos = [j for j in range(len(idx)) if poa_d[j] is not None and POA_MIN <= poa_d[j] <= POA_MAX and soma_d[j] is not None]
    s_ger_v = sum(soma_d[j] for j in validos)
    s_poa_v = sum(poa_d[j] for j in validos)
    pr_periodo = s_ger_v / (kwp * s_poa_v) if kwp and s_poa_v else None
    todos = [d for k in range(ni) for d in des[k] if d is not None]
    geracao = sum(s for s in soma_d if s is not None)
    abaixo = sum(sum(per[k]) for k in range(ni))
    por_inv = []
    for k, v in enumerate(invs):
        ds = [d for d in des[k] if d is not None]
        sem_off = [d for d in ds if d > OFF]
        dias_f = [dias[j] for j in range(len(idx)) if des[k][j] is not None]
        fs = [f for f in cad.get("falhas") or [] if _mesmo_equip(f["e"], v, sks[k], nomes_nrm)
              and dias and _cruza(f, dias[0], dias[-1])] if dias_f else []
        por_inv.append({"inv": v, "skid": sks[k], "div": div[k], "strings": _num(strings.get(v)),
                        "kwp": _num(kwpinv.get(v)), "media": _r(sum(ds) / len(ds)) if ds else None,
                        "media_sem_off": _r(sum(sem_off) / len(sem_off)) if sem_off else None,
                        "dias_abaixo": sum(1 for d in ds if d < limite), "dias_off": sum(1 for d in ds if d <= OFF),
                        "perda": round(sum(per[k]), 1), "geracao": round(sum(x for x in gen[k] if x is not None), 1),
                        "falhas": len(fs), "obs": obs.get(v)})
    pior = min((x for x in por_inv if x["media_sem_off"] is not None), key=lambda x: x["media_sem_off"], default=None)

    # médias do SKID e da usina dia a dia (com OFF), e os cartões por SKID (guia, 5.5 e 5.6)
    grupos = {}
    for k, s in enumerate(sks):
        grupos.setdefault(s, []).append(k)
    ordem_sk = sorted(grupos, key=lambda s: (s == "", int(s) if s.isdigit() else 0))

    def media_dia(ks):
        out = []
        for j in range(len(idx)):
            xs = [des[k][j] for k in ks if des[k][j] is not None]
            out.append(_r(sum(xs) / len(xs)) if xs else None)
        return out
    por_skid = []
    for s in ordem_sk:
        ks = grupos[s]
        xs = [d for k in ks for d in des[k] if d is not None]
        por_skid.append({"skid": s, "invs": [invs[k] for k in ks], "media": _r(sum(xs) / len(xs)) if xs else None,
                         "perda": round(sum(sum(per[k]) for k in ks), 1),
                         "em_alerta": [invs[k] for k in ks if por_inv[k]["media_sem_off"] is not None
                                       and por_inv[k]["media_sem_off"] < limite],
                         "dia": media_dia(ks)})

    # ocorrências: os dias seguidos de um inversor abaixo do limite; o dia sem dado não interrompe (guia, 5.6)
    ocorr = []
    for k, v in enumerate(invs):
        atual = None
        for j in range(len(idx) + 1):
            d = des[k][j] if j < len(idx) else 0.0
            if j < len(idx) and d is None:
                continue
            if d < limite:
                if atual is None:
                    atual = {"inv": v, "skid": sks[k], "de": dias[j], "ate": dias[j], "dias": 0, "off": 0,
                             "perda": 0.0, "pior": 0.0}
                atual["ate"] = dias[j]
                atual["dias"] += 1
                atual["off"] += d <= OFF
                atual["perda"] += per[k][j]
                atual["pior"] = min(atual["pior"], d)
            elif atual is not None:
                fs = [f for f in cad.get("falhas") or [] if _mesmo_equip(f["e"], v, sks[k], nomes_nrm)
                      and _cruza(f, atual["de"], atual["ate"])]
                atual.update(perda=round(atual["perda"], 1), pior=_r(atual["pior"]), falhas=fs[:6],
                             obs=obs.get(v))
                ocorr.append(atual)
                atual = None
    ocorr.sort(key=lambda o: -o["perda"])

    # o dado da ETM no período (guia, 6.3 e 6.4)
    por_regra = {c: [] for c in REGRAS}
    criticos, atencao = [], []
    for j, d in enumerate(dias):
        for c in flags[j]:
            por_regra[c].append(d)
        niveis = {REGRAS[c][0] for c in flags[j]}
        if "critico" in niveis:
            criticos.append(d)
        elif "atencao" in niveis:
            atencao.append(d)

    meses = sorted({d[:7] for d in dias})
    mensal = cad.get("mensal") or {}
    return {
        "aba": planta["aba"], "usina": planta["usina_col"] or planta["aba"], "de": de, "ate": ate,
        "dados_ate": todas[-1] if todas else None, "dias": dias, "invs": invs, "skids": sks, "div": div,
        "bruta": bruta, "sem_cadastro": sem_cad, "norm": norm, "ref_tipo": ref, "limite": limite,
        "kwp": kwp, "kwp_fonte": cad.get("kwp_fonte") or "",
        "gen": [[_r(x, 1) for x in row] for row in gen], "norm_v": [[_r(x, 3) for x in row] for row in nor],
        "desvio": [[_r(x) for x in row] for row in des], "ref": [[_r(x, 3) for x in row] for row in rf],
        "perda": [[round(x, 1) for x in row] for row in per],
        "soma": [_r(x, 1) for x in soma_d], "poa": [_r(x, 3) for x in poa_d], "ghi": [_r(x, 3) for x in ghi_d],
        "med": [_r(x, 1) for x in med_d], "pr": [_r(x) for x in pr_d], "flags": flags,
        "met": {"poaUsado": planta["met"]["poaUsado"], "poaCols": planta["met"]["poaCols"],
                "poaV": [[_r(x, 3) for x in planta["met"]["poaV"][i]] for i in idx],
                "ghiCols": planta["met"]["ghiCols"], "ghiV": [[_r(x, 3) for x in planta["met"]["ghiV"][i]] for i in idx],
                "medNome": planta["met"]["medNome"]},
        "mensal": {m: mensal[m] for m in meses if m in mensal},
        "ind": {"pr_periodo": _r(pr_periodo), "desvio_medio": _r(sum(todos) / len(todos)) if todos else None,
                "pior": {"inv": pior["inv"], "media": pior["media_sem_off"]} if pior else None,
                "inv_dias_off": sum(x["dias_off"] for x in por_inv), "energia_abaixo": round(abaixo, 1),
                "pct_potencial": _r(abaixo / (geracao + abaixo)) if (geracao + abaixo) > 0 else None,
                "geracao": round(geracao, 1), "dias_poa_valido": len(validos)},
        "por_inv": por_inv, "por_skid": por_skid, "usina_dia": media_dia(range(ni)),
        "ocorrencias": ocorr,
        "falhas": [f for f in cad.get("falhas") or [] if dias and _cruza(f, dias[0], dias[-1])][:200],
        "etm": {"criticos": criticos, "atencao": atencao, "por_regra": por_regra},
        "regras": {c: {"nivel": r[0], "nome": r[1], "criterio": r[2], "causa": r[3], "verificar": r[4]}
                   for c, r in REGRAS.items()},
        "regras_ordem": list(REGRAS),           # o jsonify ordena as chaves; a ordem do guia (críticas primeiro) vai aqui
    }


def dias_do_periodo(de, ate) -> list:
    d0, d1 = date.fromisoformat(de), date.fromisoformat(ate)
    return [(d0 + timedelta(days=i)).isoformat() for i in range((d1 - d0).days + 1)]


def cor_delta(delta_pp):
    """A cor do quadrado do PR diário da carteira (guia, 4.2): Δ em p.p. contra o PR previsto do mês."""
    if delta_pp is None:
        return ""
    a, b, c = FAIXAS_PR
    return "ok" if delta_pp >= a else "amarelo" if delta_pp >= b else "salmao" if delta_pp >= c else "vermelho"


def visao_carteira(plantas_cad, de, ate) -> dict:
    """O PR diário de cada usina × dia contra o previsto do mês e a qualidade do dado da ETM (guia, seção 4). `plantas_cad`
    = [(planta, cad)]. Linhas da maior queda média contra o previsto para a menor; sem previsto, no fim."""
    dias = dias_do_periodo(de, ate)
    linhas = []
    for planta, cad in plantas_cad:
        kwp = cad.get("kwp")
        fl = flags_etm(planta, kwp)
        mensal = cad.get("mensal") or {}
        pos = {d: i for i, d in enumerate(planta["dates"])}
        cel, s_ger, s_poa, deltas = [], 0.0, 0.0, []
        crit = aten = 0
        regra = {c: 0 for c in REGRAS}
        for d in dias:
            i = pos.get(d)
            if i is None:
                cel.append(None)
                continue
            g = [x for x in planta["gen"][i] if not math.isnan(x)]
            soma = sum(g) if g else None
            poa = planta["poa"][i]
            pr = pr_do_dia(soma, kwp, poa)
            prev = (mensal.get(d[:7]) or {}).get("pr")
            delta = (pr - prev) * 100 if pr is not None and prev else None
            anom = any(c in POA_ANOMALO for c in fl[i])
            if pr is not None:
                s_ger += soma
                s_poa += poa
                if delta is not None and not anom:
                    deltas.append(delta)
            for c in fl[i]:
                regra[c] += 1
            niveis = {REGRAS[c][0] for c in fl[i]}
            crit += "critico" in niveis
            aten += "critico" not in niveis and "atencao" in niveis
            cel.append({"pr": _r(pr), "delta": _r(delta, 2), "anom": anom, "cor": "" if anom else cor_delta(delta),
                        "flags": fl[i]})
        if all(c is None for c in cel):
            continue
        linhas.append({"aba": planta["aba"], "usina": planta["usina_col"] or planta["aba"],
                       "pr": _r(s_ger / (kwp * s_poa)) if kwp and s_poa else None,
                       "delta_medio": _r(sum(deltas) / len(deltas), 2) if deltas else None,
                       "sem_kwp": not kwp, "dias": cel, "criticos": crit, "atencao": aten, "por_regra": regra})
    linhas.sort(key=lambda x: (x["delta_medio"] is None, x["delta_medio"] if x["delta_medio"] is not None else 0,
                               nrm(x["aba"])))
    etm = sorted([x for x in linhas if x["criticos"] or x["atencao"]], key=lambda x: (-x["criticos"], -x["atencao"]))
    return {"de": de, "ate": ate, "dias": dias, "usinas": linhas,
            "etm": [{"aba": x["aba"], "criticos": x["criticos"], "atencao": x["atencao"],
                     "por_regra": {c: n for c, n in x["por_regra"].items() if n}} for x in etm],
            "n_etm_suspeito": sum(1 for x in linhas if x["criticos"]),
            "regras": {c: {"nivel": r[0], "nome": r[1]} for c, r in REGRAS.items()}, "regras_ordem": list(REGRAS)}
