# -*- coding: utf-8 -*-
"""O resumo da Performance para o Início do Nexus (12/12/2026).

Levi, 12/12/2026: "na visão geral ali do início, eu queria que a performance enxergasse coisas da performance [...] visão
macro", e depois: "ser uma informação compacta ali, ser um geralzão [...] KPIs com gráficos, e aí a pessoa clica e vai se
direcionando". O desenho aprovado é o esboço 3 (docs/mockups/inicio-performance): seis painéis (trackers parados, strings
sem corrente, usinas sem comunicação, PR com expurgos por cliente, dados suspeitos, furos de coleta) e uma faixa de
pendências. O Nexus desenha; os números que são DESTA plataforma saem daqui, de uma leitura só (`/api/inicio/performance`),
para o Nexus não refazer no lado dele a conta da Análise das usinas, das Ocorrências e da Sala de controle.

Aqui só as contas, puras (nada de Flask, banco ou disco): recebem o que as telas donas já têm montado.
- a lista da Análise das usinas (`analise_usinas.visao`) e o expurgo de cada usina (o do diagnóstico dela);
- o pacote do mês das Ocorrências (`/api/painel/falhas`: o que parou e não voltou);
- os chamados de tracker ligados aos trackers do pacote (`/api/sala/chamados-trk/todas`);
- o tempo real da Entrada (`/api/entrada/tempo-real`: sem comunicação e a OS de acompanhamento de tracker por usina).
A parte que não veio sai com `ok: False` e o motivo: o painel dela diz por quê, e os outros seguem.
"""
import unicodedata
from collections import Counter, OrderedDict
from datetime import date, timedelta

import analise_usinas as _au

# Dado suspeito (Levi, 12/12/2026: "PR acima de 90%, a meta [...] acima de 110%, ou meta abaixo de 65% também, que aí a
# gente classifica como dado suspeito. E aí vai para uma investigação"). A "meta" é o PR sobre a META DE PR da usina. No
# esboço ela tinha saído como a geração sobre o P50, e o Levi corrigiu no mesmo dia: "Esse PR é calculado com geração e
# IPOA real. Se tiver alguma divergência pode ser falha nos dados". Por isso a conta usa o PR medido (sem expurgo): o que
# se procura é a geração ou a irradiância gravada errada, e a usina sem PR ou sem meta de PR não é julgada por esta régua.
LIM_PR = 90.0
LIM_REL_ALTO = 110.0
LIM_REL_BAIXO = 65.0
DIAS_STRING = 3              # a string parada "há 3 dias ou mais" (a régua da tela de Ocorrências)
CHAMADO_VELHO_DIAS = 30      # o chamado de tracker "há mais de 30 dias"
LINHAS = 8                   # as linhas que a gaveta mostra; o total vai junto ("As 8 primeiras de N")
LINHAS_SUSPEITOS = 10        # o mínimo da lista dos suspeitos; as que o COS não explica vão TODAS (ver `suspeitos`)
IMPACTO = 3                  # as usinas que mais puxam o cliente para baixo, ao abrir a linha dele


def nrm(s) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", str(s or "").lower()) if ch.isalnum())


# ── o mês: PR com expurgos por usina e por cliente ───────────────────────────────────────────────────────────────
def maior_ofensor(ofensores) -> dict | None:
    """O ofensor de maior energia do diagnóstico da usina (`analise_usinas.ofensores`), só com o que a linha mostra."""
    com = [o for o in ofensores or [] if isinstance(o, dict)]
    if not com:
        return None
    o = max(com, key=lambda x: x.get("kwh") or 0)
    return {"t": str(o.get("t") or ""), "mwh": round((o.get("kwh") or 0) / 1000.0, 1),
            "txt": str((o.get("cob") or {}).get("txt") or "")[:70]}


def usinas_do_mes(linhas, expurgos, prod_pr=None) -> list[dict]:
    """As usinas da Análise (as que a equipe não ocultou) com o PR com expurgos. `expurgos` = {nrm(usina): {"mwh",
    "quedas", "of"} | None}: None é a usina cujo expurgo ainda está sendo calculado (tem queda da rede no COS e o
    diagnóstico dela não terminou); a usina fora do dicionário não tem queda a expurgar. O PR com expurgos sai SEMPRE da
    conta da Análise (`analise_usinas.pr_expurgado`) sobre o PR e a geração de AGORA: o expurgo guardado é só a energia."""
    out = []
    for u in linhas or []:
        if u.get("oculta"):
            continue
        k = nrm(u.get("u"))
        ex = (expurgos or {}).get(k, {})
        pend = ex is None
        ex = ex or {}
        gp = (prod_pr or {}).get(k, u.get("prod_pr"))
        pe = None if pend else _au.pr_expurgado(u.get("pr"), gp, ex.get("mwh") or 0.0)
        prx = pe["pr"] if pe else None
        rx = (prx / u["meta"]) if (prx is not None and u.get("meta")) else None
        falta = (u["p50"] - u["prod"]) if (u.get("p50") and u.get("prod") is not None) else None
        rel = _pr_na_meta(u.get("pr"), u.get("meta"))
        out.append({"u": u.get("u"), "c": u.get("c") or "Sem cliente", "pr": u.get("pr"), "meta": u.get("meta"), "rel": rel,
                    "at": u.get("at"), "prod": u.get("prod"), "p50": u.get("p50"), "peso": gp,
                    "prx": prx, "exp": (pe or {}).get("mwh") or 0.0, "quedas": int(ex.get("quedas") or 0),
                    "of": ex.get("of"), "pend": pend, "rx": rx, "sx": _au.sinal(rx), "falta": falta,
                    # o PR que não vale (15/12/2026): fora do PR do cliente, e nos suspeitos com a causa
                    "anom": u.get("pr_anom"), "pr_calc": u.get("pr_calc")})
    return out


def soma(us) -> dict:
    """A conta de um grupo de usinas: a geração sobre o P50 (a do topo da Análise das usinas) e o PR com expurgos e a
    meta ponderados pelo esperado a 100% de PR (geração do PR ÷ PR), só nas usinas com PR, meta e expurgo já lido."""
    com = [u for u in us if u.get("p50") and u.get("prod") is not None]
    prod, p50 = sum(u["prod"] for u in com), sum(u["p50"] for u in com)
    pr = [u for u in us if u.get("pr") is not None and u.get("meta") and u.get("prx") is not None]
    den = [(u, u["peso"] / u["pr"]) for u in pr if u.get("peso") and u["pr"]]
    sd = sum(d for _, d in den)
    prx = (sum(u["prx"] * d for u, d in den) / sd) if sd else None
    meta = (sum(u["meta"] * d for u, d in den) / sd) if sd else None
    return {"n": len(us), "at": (prod / p50 * 100) if p50 else None, "prod": prod, "p50": p50, "com_pr": len(pr),
            "abaixo": sum(1 for u in pr if u["prx"] < u["meta"]), "abaixo_sem_expurgo": sum(1 for u in pr if u["pr"] < u["meta"]),
            "prx": prx, "meta": meta, "rx": (prx / meta) if (prx is not None and meta) else None,
            "exp": sum(u["exp"] for u in us), "pend": sum(1 for u in us if u.get("pend"))}


def _r(v, c=1):
    return None if v is None else round(v, c)


def _quadrado(u) -> dict:
    return {"u": u["u"], "sx": u["sx"], "prx": _r(u["prx"]), "meta": _r(u["meta"]), "pr": _r(u["pr"]),
            "anom": (u.get("anom") or {}).get("curto"),
            "razao": _r(u["rx"] * 100, 0) if u["rx"] is not None else None, "exp": _r(u["exp"]), "quedas": u["quedas"],
            "pend": u["pend"]}


def piores_do_cliente(us) -> list[dict]:
    """As usinas que mais puxam o cliente para baixo: as de mais energia abaixo do P50 no mês."""
    return sorted([u for u in us if u["falta"] and u["falta"] > 0], key=lambda u: -u["falta"])[:IMPACTO]


def clientes(us) -> list[dict]:
    """Uma linha por cliente, do pior para o melhor PR com expurgos contra a meta (sem PR, no fim, por nome)."""
    grupos: dict[str, list] = {}
    for u in us:
        grupos.setdefault(u["c"], []).append(u)
    out = []
    for c, lst in grupos.items():
        s = soma(lst)
        out.append({"cliente": c, "n": s["n"], "prx": _r(s["prx"]), "meta": _r(s["meta"]),
                    "razao": _r(s["rx"], 4), "sinal": _au.sinal(s["rx"]), "abaixo": s["abaixo"], "com_pr": s["com_pr"],
                    "exp": _r(s["exp"]), "at": _r(s["at"], 0), "pend": s["pend"],
                    "usinas": [_quadrado(u) for u in sorted(lst, key=lambda u: (_au.ORDEM[u["sx"]], str(u["u"])))],
                    "impacto": [{"u": u["u"], "falta": _r(u["falta"]), "at": _r(u["at"], 0), "prx": _r(u["prx"]),
                                 "meta": _r(u["meta"]), "of": u["of"], "pend": u["pend"]} for u in piores_do_cliente(lst)]})
    out.sort(key=lambda x: (x["razao"] if x["razao"] is not None else 9, x["cliente"]))
    return out


def resultado(us) -> dict:
    t = soma(us)
    return {"ok": True, "n": t["n"], "com_pr": t["com_pr"], "abaixo": t["abaixo"],
            "abaixo_sem_expurgo": t["abaixo_sem_expurgo"], "at": _r(t["at"], 0), "prod": _r(t["prod"], 0),
            "p50": _r(t["p50"], 0), "exp": _r(t["exp"]), "com_expurgo": sum(1 for u in us if u["exp"] > 0),
            "pend": t["pend"], "clientes": clientes(us)}


# ── dado suspeito ────────────────────────────────────────────────────────────────────────────
def _rotulos() -> dict:
    return {"pr": f"PR acima de {LIM_PR:.0f}%", "alto": f"PR acima de {LIM_REL_ALTO:.0f}% da meta",
            "baixo": f"PR abaixo de {LIM_REL_BAIXO:.0f}% da meta", "anom": "PR anômalo (POA ou potência)"}


def _pr_na_meta(pr, meta):
    """O PR sobre a meta de PR, em %. Arredondado na 4ª casa: 88 sobre 80 dá 110,00000000000001 na conta do
    computador, e a usina exatamente na régua viraria suspeita."""
    return round(pr / meta * 100, 4) if (pr is not None and meta) else None


def _rel(u):
    return u["rel"] if u.get("rel") is not None else _pr_na_meta(u.get("pr"), u.get("meta"))


def reguas(u) -> list[str]:
    """As réguas que a usina passou: "pr" (PR acima de 90%), "alto" e "baixo" (o PR sobre a meta de PR)."""
    r, rel = [], _rel(u)
    if u.get("anom"):           # o PR que não vale (15/12/2026): é dado suspeito pela causa, não pelas réguas do PR
        return ["anom"]
    if u.get("pr") is not None and u["pr"] > LIM_PR:
        r.append("pr")
    if rel is not None and rel > LIM_REL_ALTO:
        r.append("alto")
    if rel is not None and rel < LIM_REL_BAIXO:
        r.append("baixo")
    return r


def motivos(u) -> list[str]:
    rot = _rotulos()
    return [f"PR anômalo: {u['anom']['curto']}" if k == "anom" else rot[k] for k in reguas(u)]


def _distancia(u) -> float:
    """Quanto o número passou da régua (em dezenas de pontos): quem está mais longe do possível vem primeiro."""
    g, rel = 0.0, _rel(u)
    if u.get("anom"):
        return 99.0
    if u.get("pr") is not None and u["pr"] > LIM_PR:
        g = max(g, (u["pr"] - LIM_PR) / 10)
    if rel is not None and rel > LIM_REL_ALTO:
        g = max(g, (rel - LIM_REL_ALTO) / 10)
    if rel is not None and rel < LIM_REL_BAIXO:
        g = max(g, (LIM_REL_BAIXO - rel) / 10)
    return g


def suspeitos(us) -> dict:
    """As usinas com dado suspeito, primeiro as que o COS não explica (nenhuma queda da rede no mês), depois por quanto
    passaram da régua. A usina com o expurgo ainda em cálculo não entra como "sem explicação": espera a conta. Os
    rótulos das réguas vão prontos (`barras`, `regua_txt`): o Nexus desenha sem repetir a regra do lado dele.
    As linhas levam TODAS as sem explicação (Levi, 14/12/2026: "pode fazer a gaveta listar todas"; o painel dizia
    11 e a gaveta entregava 10, a Ouro Branco V contava e não aparecia); as que o COS explica só completam a lista
    até `LINHAS_SUSPEITOS`."""
    sus = [(u, reguas(u)) for u in us]
    sus = [(u, r) for u, r in sus if r]
    sus.sort(key=lambda x: (0 if (not x[0]["quedas"] and not x[0]["pend"]) else 1, -_distancia(x[0]), str(x[0]["u"])))
    rot = _rotulos()
    tem = lambda k: sum(1 for _, r in sus if k in r)   # noqa: E731
    sem_cos = sum(1 for u, _ in sus if not u["quedas"] and not u["pend"])
    return {"ok": True, "n": len(sus), "pr_alto": tem("pr"), "rel_alto": tem("alto"), "rel_baixo": tem("baixo"),
            "anom": tem("anom"), "sem_cos": sem_cos,
            "regua": {"pr": LIM_PR, "rel_alto": LIM_REL_ALTO, "rel_baixo": LIM_REL_BAIXO},
            "barras": [[rot[k], tem(k)] for k in ("pr", "alto", "baixo", "anom")],
            "regua_txt": f"PR acima de {LIM_PR:.0f}%, PR acima de {LIM_REL_ALTO:.0f}% da meta de PR, PR abaixo de "
                         f"{LIM_REL_BAIXO:.0f}% da meta de PR ou PR anômalo (a POA negativa, baixa ou alta, ou a "
                         f"potência do cadastro)",
            "linhas": [{"u": u["u"], "c": u["c"], "motivos": motivos(u), "pr": _r(u["pr"]), "meta": _r(u["meta"]),
                        "pr_calc": _r(u.get("pr_calc")), "causa": (u.get("anom") or {}).get("causa"),
                        "causa_txt": (u.get("anom") or {}).get("txt"),
                        "rel": _r(_rel(u), 0), "at": _r(u["at"], 0), "quedas": u["quedas"], "exp": _r(u["exp"]),
                        "pend": u["pend"]} for u, r in sus[:max(LINHAS_SUSPEITOS, sem_cos)]]}


# ── parou e não voltou: o pacote do mês das Ocorrências ──────────────────────────────────────────────────────────
def _dias_do_periodo(periodo) -> list[str]:
    try:
        a, b = date.fromisoformat(str(periodo[0])[:10]), date.fromisoformat(str(periodo[1])[:10])
    except (TypeError, ValueError, IndexError):
        return []
    return [(a + timedelta(days=i)).isoformat() for i in range(max(0, (b - a).days) + 1)]


def _serie(lista, dias) -> list[list]:
    """[dia, quantos pararam, quantos não voltaram] para cada dia do período do pacote."""
    tot, ab = Counter(), Counter()
    for x in lista:
        d = str(x.get("inicio") or "")[:10]
        tot[d] += 1
        if _au.em_aberto(x):
            ab[d] += 1
    return [[d, tot[d], ab[d]] for d in dias]


def _dias_desde(inicio, hoje: str) -> int:
    try:
        return (date.fromisoformat(hoje[:10]) - date.fromisoformat(str(inicio)[:10])).days + 1
    except (TypeError, ValueError):
        return 0


def os_de_tracker_por_usina(tempo_real) -> dict[str, int]:
    """nrm(usina) → os trackers com OS de acompanhamento que o tempo real conta nela (`trk_com_os`), a usina e as partes."""
    out: dict[str, int] = {}
    for g in (tempo_real or {}).get("grupos") or []:
        for u in g.get("usinas") or []:
            out[nrm(u.get("usina"))] = int(u.get("trk_com_os") or 0)
            for p in u.get("partes") or []:
                out.setdefault(nrm(p.get("nome")), int(p.get("trk_com_os") or 0))
    return out


def _com_cliente(lista) -> tuple[list, dict]:
    """Separa as linhas da planta SEM cliente: é a planta da fonte que não tem usina no Registro mestre (em 12/12/2026,
    Caroá 1.1 e 1.2 somavam 503 das 962 strings abertas, todas desde o dia 01: é cadastro, não string). Não entra na
    conta; vai à parte, para o painel dizer quantas ficaram de fora e por quê."""
    dentro = [x for x in lista if str(x.get("cliente") or "").strip()]
    fora = [x for x in lista if not str(x.get("cliente") or "").strip() and not x.get("fim")]
    return dentro, {"plantas": len({(x.get("fonte"), str(x.get("plant_id"))) for x in fora}), "n": len(fora),
                    "usinas": sorted({str(x.get("usina") or "") for x in fora})[:6]}


def trackers(falhas, chamados, tempo_real) -> dict:
    """Os trackers que pararam e não voltaram, por usina, e os que estão em usina SEM chamado de tracker ligado e SEM OS
    de acompanhamento (Levi, 12/12/2026: "usinas que tem mais trackers parados e não tem nenhum OS de chamado ou OS de
    acompanhamento de tracker parado"). A ligação com o chamado é a da Sala de controle › Trackers (o chamado ligado ao
    tracker do supervisório); a OS de acompanhamento é a que o tempo real conta na usina."""
    if not falhas or not isinstance(falhas.get("trackers"), dict):
        return {"ok": False, "motivo": "o pacote do mês das Ocorrências ainda não foi publicado"}
    rows, fora = _com_cliente(falhas["trackers"].get("rows") or [])
    periodo = falhas.get("periodo") or []
    hoje = str(periodo[1]) if len(periodo) > 1 else date.today().isoformat()
    ch_ok = bool((chamados or {}).get("chamados_ok"))
    por_us = (chamados or {}).get("por_usina") or {}
    os_rt = os_de_tracker_por_usina(tempo_real)
    tu: "OrderedDict[str, dict]" = OrderedDict()
    for x in rows:
        if x.get("fim"):
            continue
        t = tu.setdefault(nrm(x.get("usina")), {"usina": x.get("usina"), "cliente": x.get("cliente"), "trk": {}, "cron": set()})
        tk = (x.get("fonte"), str(x.get("plant_id")), x.get("tracker"))     # a usina pode ter 2+ plantas na fonte (Sarandi)
        t["trk"][tk] = min(t["trk"].get(tk, x.get("inicio")), x.get("inicio"))
        if x.get("cronico"):
            t["cron"].add(tk)
    for t in tu.values():
        t["n"] = len(t["trk"])
        t["com_ch"] = sum(1 for (f, pid, nome) in t["trk"] if nome in (por_us.get(f"{f}|{pid}") or {}))
        t["com_os"] = os_rt.get(nrm(t["usina"]), 0)
        t["dias"] = max(_dias_desde(i, hoje) for i in t["trk"].values())
    sem = sorted([t for t in tu.values() if not t["com_ch"] and not t["com_os"]], key=lambda t: (-t["n"], str(t["usina"])))
    return {"ok": True, "total": sum(t["n"] for t in tu.values()), "usinas": len(tu),
            "sem": sum(t["n"] for t in sem), "usinas_sem": len(sem),
            "com_chamado": sum(t["com_ch"] for t in tu.values()), "chamados_lidos": ch_ok,
            "tempo_real_lido": bool((tempo_real or {}).get("grupos")),
            "mes_paradas": len(rows), "mes_abertas": sum(1 for x in rows if _au.em_aberto(x)),
            "serie": _serie(rows, _dias_do_periodo(periodo)), "ate": hoje, "fora": fora,
            "linhas": [{"usina": t["usina"], "cliente": t["cliente"], "n": t["n"], "dias": t["dias"], "cronicos": len(t["cron"])}
                       for t in sem[:LINHAS]]}


def strings(falhas) -> dict:
    """As strings sem corrente que pararam e não voltaram, por usina."""
    if not falhas or not isinstance(falhas.get("strings"), dict):
        return {"ok": False, "motivo": "o pacote do mês das Ocorrências ainda não foi publicado"}
    eps, fora = _com_cliente(falhas["strings"].get("episodios") or [])
    periodo = falhas.get("periodo") or []
    su: "OrderedDict[str, dict]" = OrderedDict()
    for x in eps:
        if x.get("fim"):
            continue
        s = su.setdefault(nrm(x.get("usina")), {"usina": x.get("usina"), "cliente": x.get("cliente"), "st": {}})
        ch = (x.get("fonte"), str(x.get("plant_id")), x.get("inversor"), x.get("string"))
        s["st"][ch] = max(s["st"].get(ch, 0), int(x.get("dias") or 0))
    for s in su.values():
        s["n"] = len(s["st"])
        s["d3"] = sum(1 for d in s["st"].values() if d >= DIAS_STRING)
        s["dias"] = max(s["st"].values())
    top = sorted(su.values(), key=lambda s: (-s["n"], str(s["usina"])))
    return {"ok": True, "total": sum(s["n"] for s in su.values()), "usinas": len(su),
            "d3": sum(s["d3"] for s in su.values()), "dias_regua": DIAS_STRING,
            "mes_paradas": len(eps), "mes_abertas": sum(1 for x in eps if _au.em_aberto(x)),
            "serie": _serie(eps, _dias_do_periodo(periodo)), "fora": fora,
            "linhas": [{"usina": s["usina"], "cliente": s["cliente"], "n": s["n"], "d3": s["d3"], "dias": s["dias"]}
                       for s in top[:LINHAS]]}


# ── agora: sem comunicação (o tempo real da Entrada) ─────────────────────────────────────────────────────────────
def comunicacao(tempo_real) -> dict:
    grupos = (tempo_real or {}).get("grupos") or []
    if not grupos:
        return {"ok": False, "motivo": "o tempo real ainda não foi montado nesta plataforma"}
    sem, por = [], Counter()
    for g in grupos:
        for u in g.get("usinas") or []:
            if u.get("status") == "sem_comm" and not u.get("fonte_pausada"):     # a pausa da SunOp é nossa, não é a usina calada
                sem.append({"usina": u.get("usina"), "cliente": g.get("cliente") or "Sem cliente",
                            "ultima": u.get("ultima_leitura") or ""})
                por[g.get("cliente") or "Sem cliente"] += 1
    sem.sort(key=lambda x: (str(x["cliente"]), str(x["usina"])))
    return {"ok": True, "n": len(sem), "total": sum(int(g.get("n_usinas") or 0) for g in grupos),
            "por_cliente": [{"cliente": c, "n": n} for c, n in sorted(por.items(), key=lambda kv: (-kv[1], kv[0]))],
            "lido": (tempo_real or {}).get("cache_ts"), "linhas": sem}


# ── pendência: os chamados de tracker em aberto ────────────────────────────────────────────────────────────────
def chamados_de_tracker(chamados) -> dict:
    if not chamados or not chamados.get("chamados_ok"):
        return {"ok": False, "motivo": (chamados or {}).get("motivo") or "o Acompanhamento de chamados não foi lido"}
    ab = [c for c in (chamados.get("chamados") or {}).values() if c.get("situacao") == "aberto"]
    return {"ok": True, "abertos": len(ab), "velhos": sum(1 for c in ab if (c.get("dias") or 0) > CHAMADO_VELHO_DIAS),
            "dias_regua": CHAMADO_VELHO_DIAS, "mais_antigo": max((int(c.get("dias") or 0) for c in ab), default=0)}


def resumo(linhas, expurgos, falhas, chamados, tempo_real, prod_pr=None) -> dict:
    """Tudo junto. `linhas` None = a Análise não respondeu (o Gerencial fora): os painéis do mês dizem, o resto segue."""
    if linhas is None:
        mes_ = {"ok": False, "motivo": "a Análise das usinas não respondeu agora"}
        sus = dict(mes_)
    else:
        us = usinas_do_mes(linhas, expurgos, prod_pr)
        mes_, sus = resultado(us), suspeitos(us)
    return {"resultado": mes_, "suspeitos": sus, "trackers": trackers(falhas, chamados, tempo_real),
            "strings": strings(falhas), "comunicacao": comunicacao(tempo_real),
            "chamados_trk": chamados_de_tracker(chamados)}
