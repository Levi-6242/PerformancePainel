"""O Mural da Sala de controle (22/12/2026, Levi: "quero um mural de ocorrências na parte de Sala de controle para eu
poder analisar todas as perdas. Começa com gráficos e vai aprofundando"; e, com o esboço na mão: "pega os desligamentos
das ocorrências mesmo", "quero poder filtrar os tipos de perda").

Junta numa conta só, em kWh que deixaram de ser gerados, o que hoje mora em quatro lugares: os desligamentos (as
ocorrências da Ronda COS, normalizadas e abertas), os trackers parados, os trackers em desvio e as strings sem corrente.
Módulo puro: recebe os pacotes prontos e devolve o que a tela desenha. Quem lê e grava é o worker (app.py, `_mural_*`).

Três regras, e por que cada uma existe:
1. **Desligamento em energia, não em potência x horas.** A Disponibilidade mede a parada em kWp x horas do período solar
   (uma usina de 1 MWp parada o dia inteiro = 12 MWh), e a perda de string e de tracker já sai pelo rendimento do dia
   (~4 kWh/kWp). Somar as duas dava 8,2 GWh onde a energia era 2,7. Aqui: kWp x rendimento do dia x parte da usina
   que parou x parte do sol do dia que a parada cobriu (o sol das 06 às 18 h, um cosseno: meio-dia pesa mais que 07 h).
2. **Nada conta duas vezes.** Com a usina parada, o tracker e a string dela também não geram: a perda deles no dia desce
   na proporção do que já estava desligado.
3. **O rendimento é o da própria usina** (a mediana dela nos dias sem parada, com 5 dias ou mais); sem isso, a mediana da
   frota naquele dia. O rendimento do dia da parada não serve: ele já é menor por causa dela.

O que é um problema só é uma ocorrência só (22/12/2026, Levi: "faz tudo"; as mesmas réguas da lista da Sala): a frota
parada junta (metade ou mais dos trackers da planta no dia, `trackers.frota_parada`) é uma por usina e dia, e o
equipamento que para em REC_DIAS ou mais dias do mês é uma recorrente, com todos os dias dela. A soma em kWh não muda.
"""
import math
import re
import unicodedata
from calendar import monthrange
from collections import Counter, defaultdict
from statistics import median

# o tipo de perda, na ordem em que a tela numera (a cor segue o tipo, nunca a posição)
DESLIGAMENTO, TRACKER, DESVIO, STRING = 0, 1, 2, 3
SUB_TRACKER, SUB_STRING, SUB_FROTA = "Tracker parado", "String sem corrente", "Frota parada"
REC_DIAS = 5                        # o corte dos Recorrentes da Sala (Levi, 13/12/2026: "A, corte de 5 dias")
SUB_DESVIO = {"severo": "Desvio severo", "medio": "Desvio médio"}
# fora do mural como já é fora da Sala (sala_controle.html, FORA_DA_SALA)
FORA = ("Sal Energia",)
DIAS_PARA_RENDIMENTO_PROPRIO = 5
REND_MIN, REND_MAX = 0.3, 9.0       # kWh/kWp do dia fora disso é medição quebrada ou usina parada
H_SEM_PARADA = 0.5                  # h equivalentes de parada até as quais o dia ainda diz o rendimento da usina
MINIMO_KWH = 0.05


def _hora(s):
    """"07:30" → 7.5; o que não é hora → None."""
    m = re.match(r"\s*(\d{1,2}):(\d{2})", str(s or ""))
    return int(m.group(1)) + int(m.group(2)) / 60 if m else None


def sol(a, b):
    """A parte da energia do dia entre as horas `a` e `b`, com o sol das 06 às 18 h (o dia inteiro = 1)."""
    if a is None or b is None:
        return 0.0
    a, b = max(6.0, min(18.0, a)), max(6.0, min(18.0, b))
    return (math.cos(math.pi * (a - 6) / 12) - math.cos(math.pi * (b - 6) / 12)) / 2 if b > a else 0.0


def recorrentes(pacote):
    """({(planta, tracker): dias}, {(usina, inversor): dias}) dos que começaram a parar em REC_DIAS ou mais dias do mês,
    como nos Recorrentes da Sala: o dia de frota parada não conta para o tracker, e no inversor valem os dias da string que
    mais repete."""
    trk, stg = pacote.get("trackers") or {}, pacote.get("strings") or {}
    frota = {(str(f.get("plant_id")), f.get("dia")) for f in trk.get("frota_parada") or ()}
    dt, ds = defaultdict(set), defaultdict(set)
    for r in trk.get("rows") or ():
        d, p = str(r.get("inicio") or "")[:10], str(r.get("plant_id"))
        if d and (p, d) not in frota:
            dt[p, str(r["tracker"])].add(d)
    for e in stg.get("episodios") or ():
        if e.get("d0") and not cadastro_incompleto(e.get("flags")):
            ds[e["usina"], e["inversor"], str(e.get("string"))].add(e["d0"])
    inv = defaultdict(int)
    for (u, i, _s), d in ds.items():
        inv[u, i] = max(inv[u, i], len(d))
    return ({k: len(d) for k, d in dt.items() if len(d) >= REC_DIAS}, {k: n for k, n in inv.items() if n >= REC_DIAS})


def cadastro_incompleto(flags):
    """A string que "falta" por cadastro (sem kWp, strings esperadas ausentes) não é perda: a Sala também a separa."""
    return any(x == "sem kWp" or str(x).startswith("strings esperadas ausentes") for x in flags or ())


def rendimentos(geracao):
    """{usina: {dia: kWh/kWp}} da geração diária do worker ({usina: {"dias": {dia: kWh}, "kwp": kWp}})."""
    out = {}
    for u, g in (geracao or {}).items():
        kwp = (g or {}).get("kwp") or 0
        if kwp <= 0:
            continue
        d = {dia: round(v / kwp, 3) for dia, v in (g.get("dias") or {}).items()
             if isinstance(v, (int, float)) and REND_MIN <= v / kwp <= REND_MAX}
        if d:
            out[u] = d
    return out


def dias_do_cos(calc, sem_ocorrencia=()):
    """Só o que o mural usa da conta da Disponibilidade com todas as usinas pelo COS (`calcular(..., cos_todos=True)`):
    vira um arquivo por mês, e o mural se refaz sem recalcular. `sem_ocorrencia` = as OS de desligamento que não têm
    ocorrência no COS: não contam (Levi, 22/12/2026), mas a tela diz quais são."""
    oss = calc.get("oss") or []
    fora = [{"motivo": "OS sem ocorrência no COS", "os": o.get("folio"), "usina": ", ".join(o.get("usinas") or []),
             "ini": (o.get("ini") or "")[:16], "fim": (o.get("fim") or "")[:16]} for o in sem_ocorrencia]
    for o in oss:
        if str(o.get("excl") or "").startswith("COS sem de-para"):
            fora.append({"motivo": "ocorrência de usina fora do cadastro", "os": max(0, o.get("folio") or 0),
                         "usina": o.get("g1") or "", "ini": (o.get("ini") or "")[:16], "fim": (o.get("fim") or "")[:16]})
    return {"periodo": calc.get("periodo"),
            "usinas": {u["usina"]: [u.get("cliente") or "", u.get("pot_kwp") or 0, u.get("janela_h") or [6, 18]]
                       for u in calc.get("usinas") or []},
            "diario": {u: {d: {"h_eq": v.get("h_eq") or 0, "os": v.get("os") or []} for d, v in dias.items()}
                       for u, dias in (calc.get("diario") or {}).items()},
            "oss": [{"folio": o["folio"], "tipos": o.get("tipos") or [], "ini": o.get("ini"), "fim": o.get("fim"),
                     "aberta": bool(o.get("aberta")), "cos": [c.get("registro") for c in o.get("cos") or []],
                     "escopo": [[e.get("usina"), e.get("rotulo")] for e in o.get("escopo") or []]}
                    for o in oss if not o.get("excl")],
            "fora": fora}


def _natural(s):
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", s)]


def _maiuscula(s):
    s = str(s or "").strip()
    return s[:1].upper() + s[1:]


def _nome_do_equipamento(s):
    """"inversor 4.2" (a ocorrência) e "Inversor 4.2" (a string) são o mesmo equipamento na tela."""
    s = re.sub(r"\s+", " ", str(s or "").strip())
    return re.sub(r"^inversor\b", "Inversor", s, flags=re.I)


def _chave_do_nome(s):
    """O mesmo nome com ou sem acento, em qualquer caixa e com o espaço dobrado."""
    s = "".join(c for c in unicodedata.normalize("NFKD", str(s or "")) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip().lower()


def quedas(pacote):
    """Os desligamentos do pacote do mês, por usina: {"mes", "ate", "por": {chave: (nome, [queda, …])}}, a mais nova em
    cima. É o índice da ficha da usina (27/12/2026, Levi: "em vez de alarmes a gente pode colocar as ocorrências [...] ser
    tipo o mural da usina"): as strings e os trackers a Sala já tem, e a queda de inversor, cabine e usina só está aqui.
    O pacote inteiro pesa 1,9 MB; as quedas de uma usina, uns 2 KB."""
    us, sub, kwh = pacote.get("us") or [], pacote.get("sub") or [], Counter()
    for f in pacote.get("f") or ():
        kwh[f[0]] += f[2]
    por = {}
    for n, o in enumerate(pacote.get("occ") or ()):
        if o[0] == DESLIGAMENTO:
            nome = us[o[1]][0]
            por.setdefault(_chave_do_nome(nome), (nome, []))[1].append(
                {"eq": o[2], "oque": sub[o[11]][1], "ini": o[3], "fim": o[4], "aberta": bool(o[5]), "os": o[6] or None,
                 "kwh": round(kwh[n], 1)})
    for _nome, lst in por.values():
        lst.sort(key=lambda x: x["ini"], reverse=True)
    dias = pacote.get("dias") or []
    return {"mes": pacote.get("mes"), "ate": dias[-1] if dias else "", "por": por}


def quedas_da_usina(indice, nomes):
    """As quedas de uma usina. `nomes`, na ordem: o da usina aberta e o da usina física, porque a parte (a Santo Antônio
    da Platina 1) não tem linha com o nome dela; `usina` diz de quem são, para a tela não atribuir à parte."""
    nome, lst = next((indice["por"][k] for k in map(_chave_do_nome, nomes) if k in indice["por"]), ("", []))
    return {"pronto": True, "mes": indice["mes"], "ate": indice["ate"], "usina": nome, "desligamentos": lst}


def montar(pacote, desvios, cos, rend_medido=None):
    """→ {"dias", "yd", "us", "sub", "occ", "f", "fora", ...}, ou None sem o pacote ou sem as ocorrências do COS (sem uma
    das fontes a perda sairia menor sem aviso: melhor a tela dizer que ainda não tem o mês).

    `pacote` = o do mês da aba Falhas; `desvios` = {"cols", "rows"} (None no mês sem eles); `cos` = `dias_do_cos`;
    `rend_medido` = `rendimentos(geracao)`. Os dias são os do período das ocorrências (até ontem: hoje entra quando o dia
    fechar). `occ` = uma linha por ocorrência e `f` = [índice da occ, índice do dia, kWh, das, às]: todo número da tela é
    uma soma de `f`. O último campo da `occ` = 0, ou {"rec": em quantos dias parou, "trk": os trackers da frota parada}."""
    if not pacote or not cos or not cos.get("periodo"):
        return None
    mes = pacote.get("mes") or str(cos["periodo"]["ini"])[:7]
    fim = str(cos["periodo"]["fim"])[:10]                                                # exclusivo
    dias = [d for d in (f"{mes}-{i:02d}" for i in range(1, monthrange(int(mes[:4]), int(mes[5:7]))[1] + 1)) if d < fim]
    ix = {d: i for i, d in enumerate(dias)}
    diario, cad = cos.get("diario") or {}, cos.get("usinas") or {}
    trk, stg = pacote.get("trackers") or {}, pacote.get("strings") or {}

    cliente = {u: v[0] for u, v in cad.items() if v[0]}
    for r in (trk.get("rows") or []) + (stg.get("rows") or []):
        if r.get("cliente"):
            cliente.setdefault(r["usina"], r["cliente"])
    # o cliente escrito de dois jeitos (RenoGrid/Renogrid) é um só: fica a grafia do cadastro
    grafia = {}
    for v in list(cad.values()) + [[c] for c in cliente.values()]:
        if v[0]:
            grafia.setdefault(v[0].lower(), v[0])
    cl = lambda u: grafia.get(cliente.get(u, "").lower(), "") or "Sem cliente no cadastro"          # noqa: E731

    # ── o rendimento ──
    rend = defaultdict(dict)
    for u, d in (rend_medido or {}).items():
        rend[u].update({k: v for k, v in d.items() if k in ix})
    for r in stg.get("rows") or []:
        y = r.get("yield")
        if y and r.get("dia") in ix and r["dia"] not in rend[r["usina"]] and REND_MIN <= y <= REND_MAX \
                and not any("sem geração" in str(f) for f in r.get("flags") or ()):
            rend[r["usina"]][r["dia"]] = y
    bons = {u: {d: y for d, y in v.items() if ((diario.get(u) or {}).get(d) or {}).get("h_eq", 0) < H_SEM_PARADA}
            for u, v in rend.items()}
    todos = [y for v in bons.values() for y in v.values()]
    geral = median(todos) if todos else 4.5
    yd = []
    for d in dias:
        v = [b[d] for b in bons.values() if d in b]
        yd.append(median(v) if len(v) >= 3 else geral)
    yu = {u: median(v.values()) for u, v in bons.items() if len(v) >= DIAS_PARA_RENDIMENTO_PROPRIO}

    sub, sub_ix = [], {}
    occ, fatos = [], []

    def subtipo(cat, nome):
        k = (cat, nome)
        if k not in sub_ix:
            sub_ix[k] = len(sub)
            sub.append([cat, nome])
        return sub_ix[k]

    def nova(cat, usina, equip, tipo, **k):
        occ.append({"c": cat, "u": usina, "e": _nome_do_equipamento(equip) or "Usina inteira", "s": subtipo(cat, tipo),
                    "i": k.get("ini") or "", "f": k.get("fim") or "", "a": int(bool(k.get("aberta"))),
                    "os": k.get("os") or 0, "t": k.get("texto") or "", "q": k.get("qtd") or 1,
                    "x": int(bool(k.get("estimada"))), "st": k.get("estado") or "", "ref": k.get("ref") or [],
                    "m": {c: k[c] for c in ("rec", "trk") if k.get(c)} or 0})
        return len(occ) - 1

    # ── 1. desligamentos: as ocorrências do COS ──
    por_folio, onde = {o["folio"]: o for o in cos.get("oss") or []}, {}
    parado, cobre = defaultdict(float), []
    for u, x in diario.items():
        if cl(u) in FORA or u not in cad:
            continue
        kwp, jan = cad[u][1], cad[u][2]
        jan = [_hora(j) if isinstance(j, str) else float(j) for j in jan]
        cheio = sol(*jan) or 1.0                       # o período solar do cliente (a Thopen 07:30-17:30) = o dia inteiro
        for d, v in x.items():
            if d not in ix:
                continue
            for p in v.get("os") or ():
                tr = [(_hora(a), _hora(b)) for a, b in re.findall(r"(\d\d:\d\d)-(\d\d:\d\d)", p.get("trechos") or "")]
                horas = sum(b - a for a, b in tr)
                if horas <= 0 or not p.get("h"):
                    continue
                # a parte da usina que parou = as horas equivalentes / as horas corridas dos trechos
                f = min(1.0, p["h"] / horas) * sum(sol(a, b) for a, b in tr) / cheio
                k = (p["folio"], u)
                if k not in onde:
                    o = por_folio.get(p["folio"]) or {}
                    es = [r for (us, r) in o.get("escopo") or () if us == u]
                    onde[k] = nova(DESLIGAMENTO, u, es[0] if len(es) == 1 else f"{len(es)} equipamentos" if es else "",
                                   _maiuscula((o.get("tipos") or ["desligamento"])[0]), ini=(o.get("ini") or "")[:16],
                                   fim=(o.get("fim") or "")[:16], aberta=o.get("aberta"), os=max(0, p["folio"]),
                                   estimada=u not in yu, ref=[c for c in o.get("cos") or () if c])
                parado[u, d] += f
                cobre.append([onde[k], u, d, kwp * (yu.get(u) or yd[ix[d]]) * f,
                              re.findall(r"\d\d:\d\d", p["trechos"])])
    for n, u, d, kwh, hs in cobre:
        fatos.append([n, ix[d], kwh / max(1.0, parado[u, d]), hs[0], hs[-1]])           # a usina não perde mais que o dia

    tirado = Counter()

    def sem_o_desligado(u, d, kwh, cat):
        f = min(1.0, parado.get((u, d), 0.0))
        tirado[cat] += kwh * f
        return kwh * (1 - f)

    # ── 2. trackers parados ──
    os_trk, os_str = defaultdict(list), defaultdict(list)
    for o in pacote.get("trackers_os") or ():
        os_trk[o.get("fonte"), str(o.get("plant_id")), str(o.get("tracker"))].append(o.get("os"))
    for o in pacote.get("strings_os") or ():
        os_str[o.get("usina"), o.get("inversor")].append(o.get("os"))

    def ultima(lst):
        n = [int(x) for x in lst if str(x or "").isdigit()]
        return max(n) if n else 0

    rec_trk, rec_inv = recorrentes(pacote)
    frota = {(str(f.get("plant_id")), f.get("dia")): f for f in trk.get("frota_parada") or ()}
    casos = {}
    for i, r in enumerate(trk.get("rows") or ()):
        if cl(r["usina"]) in FORA or not any(x[0] in ix for x in r.get("dias") or ()):
            continue
        p, t, d0 = str(r.get("plant_id") or ""), str(r["tracker"]), str(r.get("inicio") or "")[:10]
        k = ("f", r["usina"], p, d0) if (p, d0) in frota else ("r", r["usina"], p, t) if (p, t) in rec_trk else ("t", i)
        casos.setdefault(k, []).append(r)
    for k, rs in casos.items():
        rs.sort(key=lambda r: str(r.get("inicio") or ""))
        r, u, p = rs[-1], rs[0]["usina"], str(rs[0].get("plant_id") or "")
        quem = sorted({str(x["tracker"]) for x in rs}, key=_natural)
        abertos = [x for x in rs if x.get("estado") == "em_aberto"]
        fins = [str(x.get("fim") or "") for x in rs]
        mais = {"trk": quem, "texto": f"{frota[p, k[3]]['parados']} de {frota[p, k[3]]['frota']} trackers no dia"} \
            if k[0] == "f" else {"rec": rec_trk[p, k[3]]} if k[0] == "r" else {}
        n = nova(TRACKER, u, "Frota da usina" if k[0] == "f" else r["tracker"], SUB_FROTA if k[0] == "f" else SUB_TRACKER,
                 ini=rs[0].get("inicio"), fim=max(fins) if k[0] == "f" and all(fins) else "" if k[0] == "f" else r.get("fim"),
                 aberta=bool(abertos), estado="em_aberto" if abertos else r.get("estado"), qtd=len(quem),
                 os=ultima([o for t in quem for o in os_trk[r.get("fonte"), p, t]]),
                 estimada=any("25%" in f or "4,5" in f for x in rs for f in x.get("flags") or ()), ref=[r.get("fonte"), p], **mais)
        por_dia = {}                              # a frota é um fato por dia (60 trackers, uma barra); o recorrente, um por parada
        for j, x in enumerate(rs):
            for (d, a, b, _h, kwh, *_r) in x.get("dias") or ():
                if d in ix:
                    q = por_dia.setdefault((d, 0 if k[0] == "f" else j), [0.0, a or "", b or ""])
                    q[0] += kwh or 0
                    q[1], q[2] = min(q[1], a or ""), max(q[2], b) if q[2] and b else ""     # sem hora = a ponta do dia
        for (d, _j), (kwh, a, b) in por_dia.items():
            fatos.append([n, ix[d], sem_o_desligado(u, d, kwh, TRACKER), a, b])

    # ── 3. strings: um caso por inversor, juntando os dias seguidos; o inversor recorrente é um caso só no mês ──
    abertas = defaultdict(set)
    for e in stg.get("episodios") or ():
        if e.get("estado") == "em_aberto" and not cadastro_incompleto(e.get("flags")):
            abertas[e["usina"], e["inversor"]].add(e.get("string"))
    por_inv = defaultdict(list)
    for r in stg.get("rows") or ():
        if r.get("dia") in ix and cl(r["usina"]) not in FORA and not cadastro_incompleto(r.get("flags")):
            por_inv[r["usina"], r["inversor"]].append(r)
    for (u, inv), lst in por_inv.items():
        lst.sort(key=lambda r: r["dia"])
        grupos = []
        for r in lst:
            if not grupos or (ix[r["dia"]] - ix[grupos[-1][-1]["dia"]] > 1 and (u, inv) not in rec_inv):
                grupos.append([])
            grupos[-1].append(r)
        for g in grupos:
            hs = [re.findall(r"\d\d:\d\d", r.get("janela") or "") for r in g]
            aberto = g is grupos[-1] and bool(abertas.get((u, inv))) and ix[g[-1]["dia"]] >= len(dias) - 2
            quais = sorted({s.strip() for r in g for s in str(r.get("strings") or "").split(",") if s.strip()})
            n = nova(STRING, u, inv, SUB_STRING, ini=g[0]["dia"] + (" " + hs[0][0] if hs[0] else ""),
                     fim="" if aberto else g[-1]["dia"], aberta=aberto, estado="em_aberto" if aberto else "voltou",
                     os=ultima(os_str[u, inv]), texto=", ".join(quais[:12]) + ("…" if len(quais) > 12 else ""),
                     qtd=max(r.get("qtd") or 1 for r in g), ref=[g[0].get("fonte"), str(g[0].get("plant_id") or "")],
                     rec=rec_inv.get((u, inv), 0),
                     estimada=any("4,5" in str(f) for r in g for f in r.get("flags") or ()))
            for r, h in zip(g, hs):
                fatos.append([n, ix[r["dia"]], sem_o_desligado(u, r["dia"], r.get("perda_kwh") or 0, STRING),
                              h[0] if h else "", h[-1] if h else ""])

    # ── 4. trackers em desvio: um caso por tracker no mês e por grau ──
    if desvios and desvios.get("rows"):
        c = {k: i for i, k in enumerate(desvios["cols"])}
        por_trk = defaultdict(lambda: defaultdict(list))
        for r in desvios["rows"]:
            if r[c["classe"]] in SUB_DESVIO and r[c["dia"]] in ix and cl(r[c["usina"]]) not in FORA:
                por_trk[r[c["usina"]], r[c["fonte"]], str(r[c["plant_id"]]), r[c["tracker"]],
                        r[c["classe"]]][r[c["dia"]]].append(r)
        for (u, fonte, pid, t, classe), ds in por_trk.items():
            dd = sorted(ds)
            n = nova(DESVIO, u, t, SUB_DESVIO[classe], ini=dd[0], fim=dd[-1], estado="desvio", ref=[fonte, pid],
                     os=ultima(os_trk[fonte, pid, str(t)]))
            for d in dd:
                L = ds[d]
                fatos.append([n, ix[d], sem_o_desligado(u, d, sum(r[c["kwh"]] or 0 for r in L), DESVIO),
                              min(r[c["ini"]] or "" for r in L), max(r[c["fim"]] or r[c["ini"]] or "" for r in L)])

    fatos = [[a, b, round(k, 1), h1 or "", h2 or ""] for a, b, k, h1, h2 in fatos if k >= MINIMO_KWH]
    # a ocorrência sem perda no período não entra na tela, salvo a que está em aberto (a de hoje cedo, por exemplo)
    com = {f[0] for f in fatos}
    fica = [i for i, o in enumerate(occ) if i in com or o["a"]]
    novo = {i: n for n, i in enumerate(fica)}
    occ = [occ[i] for i in fica]
    us = sorted({o["u"] for o in occ})
    uix = {u: i for i, u in enumerate(us)}
    return {"mes": mes, "dias": dias, "yd": [round(y, 2) for y in yd],
            "us": [[u, cl(u), round((cad.get(u) or ["", 0])[1] or 0, 1), round(yu.get(u, 0), 2)] for u in us],
            "sub": sub,
            "occ": [[o["c"], uix[o["u"]], o["e"], o["i"].replace("T", " "), o["f"].replace("T", " "), o["a"], o["os"],
                     o["t"], o["q"], o["x"], o["st"], o["s"], o["ref"], o["m"]] for o in occ],
            "f": [[novo[f[0]]] + f[1:] for f in fatos],
            "fora": cos.get("fora") or [], "tirado": {str(k): round(v) for k, v in tirado.items()},
            "desvios": bool(desvios and desvios.get("rows"))}
