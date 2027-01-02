# -*- coding: utf-8 -*-
"""O limite de potência da usina, para a linha tracejada dos gráficos de potência (01/01/2027).

A equipe de Performance pediu no Nexus, em 16/12/2026: "Adicionar uma linha tracejada por exemplo com a potência de clipping,
tivemos alguns casos de ultrapassagem de limitação e é um pouco difícil de monitorar como está agora. Não sei se temos
mapeamento por potência de todos os inversores nas usinas mas só com o de maior potência já ia ajudar bastante!". Levi,
01/01/2027: "faça essa parte tanto na parte de usinas quanto análise das usinas".

DE ONDE VEM. Do cadastro das usinas do Nexus (`cadastro_nexus · usinas`), e não do que a usina mede: o patamar medido subiria
junto com quem passa do limite, e a linha nunca mostraria a ultrapassagem. Conferido em 01/01/2027 contra a curva do dia de 125
usinas: nas que têm a potência preenchida, a linha cai no patamar em que os inversores param.
- INVERSOR: "Potência dos inversores" (kW CA, texto livre). Com mais de uma ("75 e 100kW"), vale a maior.
- USINA: a menor entre a capacidade instalada e a soma dos inversores. A Araçoiaba tem 8 inversores de 330 kW e 2,4 MW de
  capacidade: para em 2.400. A Colorado 1 tem no campo os 3,37 MWp dos módulos, que 10 inversores de 250 kW não alcançam.
- LIMITAÇÃO REGISTRADA no Nexus (Performance › Limitações de potência, `nexus_limitacao_inversor`): baixa a linha enquanto ela
  vale. No dia em que começa ou termina, só nas horas dela: a manhã de antes não é ultrapassagem.
Sem a potência no cadastro não há linha, e a tela diz o que falta preencher: nada de potência deduzida.

Puro: sem Flask, sem `app`, sem rede. Quem lê os livros é o app (`_limite_potencia`); as telas só desenham o que vem pronto.
"""
from __future__ import annotations

import re

import depara_fracttal as _dpf

LIVRO, ABA = "nexus_limitacao_inversor", "fato_versao_limitacao"
# só as colunas em claro de que a linha precisa (a causa, os comentários e quem registrou vão cifrados)
CAB = ("limitacao_id", "evento", "registrado_em", "usina_id", "inversores", "inversores_qtd", "potencia_nominal_kw", "limite_pct",
       "data_id_inicio", "data_id_fim", "inicio", "fim")
TODOS = "*"
SISTEMA_PID = "Plataforma · plant_id"
SEM_POTENCIA = "Sem a linha do limite: falta a potência dos inversores desta usina no cadastro do Nexus."
SEM_LIGACAO = "Sem a linha do limite: esta usina não está ligada ao cadastro do Nexus."
SEM_QTD = "Sem a linha do limite da usina: o cadastro não diz quantos inversores ela tem."
VARIAS = "Sem a linha do limite da usina: os inversores têm potências diferentes e o cadastro não diz quantos de cada."


def potencias(texto) -> list:
    """As potências em kW escritas no campo, da maior para a menor: 250 → [250]; "75 e 100kW" → [100, 75]; "N/I" → []. A mesma
    leitura que o Nexus faz dele (`nexus/dados/geracao.potencia_kw`): número de corrente ou de tensão não conta."""
    out = set()
    for num, unid in re.findall(r"(\d+(?:\.\d+)?)\s*([a-z]*)", _dpf._txt(texto).lower().replace(",", ".")):
        if (unid in ("", "e") or unid.startswith(("kw", "kva"))) and float(num) > 0:
            out.add(float(num))
    return sorted(out, reverse=True)


def _num(v):
    s = _dpf._txt(v).replace(",", ".")
    return float(s) if re.fullmatch(r"\d+(\.\d+)?", s) and float(s) > 0 else None


def _br(v) -> str:
    """2400 → "2.400"; 227.5 → "227,5"."""
    return f"{v:,.1f}".replace(",", " ").replace(".", ",").replace(" ", ".").removesuffix(",0")


# ── a usina no cadastro ─────────────────────────────────────────────────────────────
def indice(usinas, de_para):
    """{"usina": {usina_id: linha}, "pid": {planta: {usina_id}}, "nome": {nome: {usina_id}}}, sem as usinas excluídas. None
    quando nenhuma usina tem a potência: é a cópia do disco de antes destas colunas, e não o cadastro vazio."""
    us, pid, nome = {}, {}, {}
    for x in usinas or ():
        d = _dpf._como_dict(x, _dpf.CAB_USINAS)
        uid = _dpf._int(d.get("usina_id"))
        if uid is not None and _dpf._txt(d.get("excluido")).lower() != "sim":
            us[uid] = d
            nome.setdefault(_dpf._nome_chave(d.get("nome")), set()).add(uid)
    if not any(potencias(d.get("potencia_inversores")) for d in us.values()):
        return None
    for x in de_para or ():
        d = _dpf._como_dict(x, _dpf.CAB_DE_PARA)
        uid, chave = _dpf._int(d.get("usina_id")), _dpf._txt(d.get("chave_externa"))
        if uid in us and chave:
            if d.get("sistema") == SISTEMA_PID:
                pid.setdefault(chave, set()).add(uid)
            else:
                nome.setdefault(_dpf._nome_chave(chave), set()).add(uid)
    return {"usina": us, "pid": pid, "nome": nome}


def acha(ix, pids=(), *nomes):
    """O usina_id pela planta da plataforma; sem ela no de-para, pelos nomes, uma lista de cada vez (o da linha e, só se nenhum
    servir, o da usina inteira). Casou com mais de uma usina, None: nunca se chuta (há duas "Linhares 1", a da Thopen e a da
    Axis, e quem as separa é a planta)."""
    for ids in (set().union(*(ix["pid"].get(str(p)) or () for p in pids)),
                *(set().union(*(ix["nome"].get(_dpf._nome_chave(n)) or () for n in lista if n)) for lista in nomes)):
        if ids:
            return next(iter(ids)) if len(ids) == 1 else None
    return None


# ── as limitações registradas ──────────────────────────────────────────────────────────
def _minuto(quando, dia):
    """O minuto do dia em que a limitação começa ou termina ("2027-01-01T14:00-03:00" → 840). None = é noutro dia, ou sem a hora."""
    m = re.match(r"(\d{4}-\d\d-\d\d)T(\d\d):(\d\d)", _dpf._txt(quando))
    return int(m[2]) * 60 + int(m[3]) if m and m[1] == str(dia)[:10] else None


def valem(linhas, uid, dia) -> list:
    """As limitações da usina em vigor no dia (AAAA-MM-DD): a última versão de cada registro, sem as excluídas. `de` e `ate` = os
    minutos em que ela começa e termina, quando é neste dia."""
    ult, out, n = {}, [], int(str(dia)[:10].replace("-", ""))
    for x in linhas or ():
        d = _dpf._como_dict(x, CAB)
        k = _dpf._txt(d.get("limitacao_id"))
        if k and (k not in ult or _dpf._txt(d.get("registrado_em")) >= _dpf._txt(ult[k].get("registrado_em"))):
            ult[k] = d
    for d in ult.values():
        if (_dpf._int(d.get("usina_id")) == uid and _dpf._txt(d.get("evento")) != "excluiu"
                and (_dpf._int(d.get("data_id_inicio")) or 0) <= n <= (_dpf._int(d.get("data_id_fim")) or 99999999)):
            ate = _minuto(d.get("fim"), dia)
            if ate != 0:                                     # a que terminou à meia-noite é da véspera
                out.append(dict(d, de=_minuto(d.get("inicio"), dia) or None, ate=ate))
    return out


_RX_INV = re.compile(r"inversor\s*(\d+(?:\.\d+)*)", re.I)


def daqui(nomes, codigo=lambda nome: None) -> dict:
    """{o inversor pelo número do CÓDIGO dele no Fracttal: o nome dele na curva}. A limitação grava o código, e a fonte só dá o nome.
    `codigo` = o que o cadastro tem gravado: na Barretos o 2.1 da fonte é o INVR1.21. Sem ele, o número do nome; o de um nível só
    ("Inversor 2") é também o 1.2 de lá. Em 01/01/2027 o número batia em 102 das 104 plantas que dividem uma usina do cadastro."""
    gravados, pelo_nome = {}, {}
    for n in nomes or ():
        certo, m = _dpf.nome_inversor(codigo(n)), _RX_INV.search(str(n))
        nome = f"Inversor {m[1]}" if m else str(n)
        if certo:
            gravados[certo] = nome
        elif m:
            x = ".".join(str(int(p)) for p in m[1].split("."))
            pelo_nome |= {f"Inversor {y}": nome for y in ((x,) if "." in x else (x, f"1.{x}"))}
    return pelo_nome | gravados


def _quem(nomes) -> str:
    """"Inversor 1.3, 1.10 e mais 2"."""
    n = [x.removeprefix("Inversor ") for x in nomes]
    return "Inversor " + ", ".join(n[:2]) + (f" e mais {len(n) - 2}" if len(n) > 2 else "")


_Q = "{q}"                                                   # no nome da linha, o lugar da hora ("a 60% desde 14:00")


def _linhas(usina, qtd, total, limitacoes, cc, meus, irmas):
    """(as linhas do inversor, a da usina ou None, por que a da usina falta) com estas limitações em vigor. `meus` = dos inversores
    de uma limitação, os desta curva. A capacidade é a da usina inteira: a planta que tem irmã (`irmas`) fica com a soma dela."""
    kws, ca = potencias(usina.get("potencia_inversores")), " CA" if cc else ""
    kw, varias = (kws[0] if kws else None), len(kws) > 1
    rotulo = f"limite{ca} do maior inversor" if varias else f"limite{ca} do inversor"
    dica = "A potência do inversor no cadastro das usinas do Nexus" + (" (a maior delas)" if varias else "")
    menor, grupos, menos = {}, {}, 0                         # {inversor: (kW, %)}: com duas limitações no mesmo, vale a menor
    for d in limitacoes:
        nominal, pct = _num(d.get("potencia_nominal_kw")) or (kws[0] if kws else None), _num(d.get("limite_pct"))
        if not nominal or not pct:
            continue
        novo = round(nominal * pct / 100, 1)
        if _dpf._txt(d.get("inversores")) != TODOS:
            for c in meus(_dpf._txt(d.get("inversores")).split(";")):
                menor[c] = min(menor.get(c, (novo, pct)), (novo, pct))
        elif kw is None or novo < kw:
            kw, rotulo = novo, f"limite{ca} do inversor, a {_br(pct)}%{_Q}"
            dica = f"Limitação de potência registrada no Nexus: {_br(pct)}% de {_br(nominal)} kW em todos os inversores"
    inv = [{"kw": kw, "rotulo": rotulo, "dica": dica}] if kw else []
    for c, k in menor.items():
        grupos.setdefault(k, []).append(c)
    for (novo, pct), quais in sorted(grupos.items(), reverse=True):
        if not kw or novo < kw:
            inv.append({"kw": novo, "rotulo": f"limitado a {_br(pct)}%{_Q}: {_quem(quais)}",
                        "dica": "Limitação de potência registrada no Nexus: " + ", ".join(quais)})
            menos += (kw - novo) * len(quais) if kw else 0
    if not kw:
        return inv, None, SEM_POTENCIA
    mw, da = _num(usina.get("capacidade_instalada")), "da usina"
    soma = round(kw * qtd - menos, 1) if qtd else None
    if soma and mw and mw * 1000 <= soma and not irmas:
        us = {"kw": round(mw * 1000, 1), "dica": f"A capacidade instalada da usina no cadastro do Nexus: {_br(mw * 1000)} kW"}
    elif soma and not varias:
        us = {"kw": soma, "dica": (f"A soma dos {qtd} inversores" if qtd > 1 else "Um inversor") + f" de {_br(kw)} kW do cadastro do Nexus"
              + (", com as limitações registradas" if menos or not kws or kw != kws[0] else "")}
        if total and qtd < total:
            da = f"dos {qtd} inversores da curva" if qtd > 1 else "do inversor da curva"
            us["dica"] += f". A usina tem {total}, e a curva só traz {qtd}"
    else:
        return inv, None, VARIAS if soma else SEM_QTD
    return inv, dict(us, rotulo=f"limite{ca} {da}{_Q}"), None


def _pronta(x, a=0, b=1440) -> dict:
    """A linha como a tela recebe: a que não vale o dia inteiro leva os minutos `de` e `ate`, e a hora no nome."""
    hm = lambda m: f"{m // 60:02d}:{m % 60:02d}"             # noqa: E731
    q = f" das {hm(a)} às {hm(b)}" if a and b < 1440 else f" desde {hm(a)}" if a else f" até {hm(b)}" if b < 1440 else ""
    return dict(x, rotulo=x["rotulo"].replace(_Q, q), **({"de": a} if a else {}), **({"ate": b} if b < 1440 else {}))


def limite(usina, qtd=None, limitacoes=(), cc=False, total=None, daqui=None, irmas=False) -> dict:
    """O que as telas desenham: {"inv": [{kw, rotulo, dica}], "usina": {kw, rotulo, dica} ou None, "motivo", "motivo_usina"}.
    `inv` = as linhas do gráfico por inversor (a 1ª é a da usina toda; as outras, as dos inversores com limitação própria);
    `qtd` = quantos inversores a curva soma, e a linha da usina é a deles: a Crateús manda 16 dos 50, e uma linha em 5.000 kW diria
    que sobra limite. `total` = quantos a planta tem (sem ele, o do cadastro); sem `qtd`, a curva é a da usina inteira (a do gêmeo).
    `daqui` = quais são (a função de mesmo nome); `irmas` = outra planta do Tempo real é parte da mesma usina do cadastro. `cc` = a
    curva é a potência CC. Os motivos só vêm quando a linha falta.
    A limitação que começa ou termina no meio do dia é uma linha a mais, só no trecho dela (`de`, `ate`): em `inv` e, a da usina,
    em `usina_mais` (só quando há)."""
    n_cad = _dpf._int(usina.get("n_inversores"))
    # a planta que é a usina inteira não tem irmã: a limitação que não casa com a curva dela é a de numeração diferente (a Nova
    # Londrina 2 tem 2.1 a 2.10 na fonte e 1.1 a 1.10 no Fracttal), e não some. Com a curva incompleta, o que não está nela é o mudo
    so_ela, total = not irmas and (max(total or 0, qtd or 0) or n_cad or 0) >= (n_cad or 0), total or n_cad
    cheia = not qtd or not total or qtd >= total

    def meus(codigos):
        nomes = [_dpf.nome_inversor(c) or c for c in codigos if c]
        na_curva = [daqui[n] for n in nomes if n in daqui] if daqui else []
        if not daqui or (so_ela and not na_curva):
            return nomes
        return [daqui.get(n, n) for n in nomes] if so_ela and cheia else na_curva

    o_dia_todo = [d for d in limitacoes if d.get("de") is None and d.get("ate") is None]
    inv, us, falta = _linhas(usina, qtd or total, total, o_dia_todo, cc, meus, irmas)
    cortes, mais = sorted({0, 1440} | {d[k] for d in limitacoes for k in ("de", "ate") if d.get(k) is not None}), ({}, {})
    for a, b in zip(cortes, cortes[1:]):
        vale = [d for d in limitacoes if (d.get("de") or 0) <= a and b <= (d.get("ate") or 1440)]
        if len(vale) == len(o_dia_todo):
            continue
        novas, nova, _f = _linhas(usina, qtd or total, total, vale, cc, meus, irmas)
        for onde, xs, ja in ((mais[0], novas, inv), (mais[1], [nova] if nova else [], [us])):
            for x in xs:
                if x not in ja:
                    t = onde.setdefault((x["kw"], x["rotulo"], x["dica"]), [[a, b]])
                    if t[-1][1] == a:                        # emenda no trecho de antes: é uma linha só
                        t[-1][1] = b
                    elif t[-1][0] != a:
                        t.append([a, b])
    # da mais alta para a mais baixa: a tela empurra o nome de cada linha para baixo do anterior
    trechos = [sorted((_pronta({"kw": k, "rotulo": r, "dica": d}, a, b) for (k, r, d), t in onde.items() for a, b in t), key=lambda x: -x["kw"])
               for onde in mais]
    prontas = sorted([_pronta(x) for x in inv] + trechos[0], key=lambda x: -x["kw"])
    return {"inv": prontas, "usina": _pronta(us) if us else None, **({"usina_mais": trechos[1]} if trechos[1] else {}),
            "motivo": None if prontas else SEM_POTENCIA, "motivo_usina": None if us or trechos[1] else falta}
