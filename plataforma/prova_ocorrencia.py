# -*- coding: utf-8 -*-
"""O gráfico pronto de cada ocorrência: o que caiu contra a referência dele (27/12/2026).

POR QUE EXISTE. Levi, 27/12/2026: "poderia ser que quando a ocorrência fosse registrada, tivesse um motor ali processando
esses dados, para que quando a pessoa fosse averiguar, já carregasse como é que ficou o gráfico". Abrir uma ocorrência
buscava o dia inteiro da usina na fonte: de 5 a 48 s, medido em produção no mesmo dia. A curva daquele dia já passa pelo
servidor quando a régua registra a ocorrência: aqui se tira dela só o que o gráfico mostra, e a tela lê pronto.

O QUE SE GUARDA, em 168 blocos de 5 min (05:00 às 19:00):
- string (`strings`): cada string que caiu e a mediana das outras vivas do mesmo inversor. Com menos de 3 vivas, ou menos de
  um quarto das strings dele, a mediana das strings dos outros inversores: na Paranaíba, 20 das 24 strings do 1.4 caem juntas
  ao meio-dia, e as 4 que sobram não dizem o que o inversor deveria fazer;
- tracker (`trackers`): o ângulo de cada parado e o alvo que a fonte manda; sem alvo, a mediana dos que giraram;
- queda de inversor ou de usina (`quedas`): a potência de todos os inversores da usina naquele dia e a irradiância. Quem diz
  o que caiu, quando e contra o quê é a tela, com as MESMAS contas da ficha de hoje (`USINA`, em `_sala_usina.html`): uma
  regra só. Aqui só se decide se o dia vale ser guardado, com folga para mais.

SÓ O DIA EM QUE CAIU. A string parada há dez dias é uma ocorrência só, com o gráfico do dia em que caiu: quem terminou ontem
parado e amanheceu parado não se guarda de novo (em dezembro/2026: 769 inversores-dia em vez de 2.989, 4.905 trackers em vez
de 17.936). `fim` diz quem terminou o dia parado, para o dia seguinte saber.

ONDE. `provas_ocorrencias/AAAA-MM/<usina>.jsonl.gz`, uma linha por dia, parte ("s", "t", "q") e fonte; perto de 2 MB por mês, 13
meses. É só o gráfico das ocorrências, e não um histórico: o resto da curva segue sem se guardar (a decisão de 08/09/2026,
"sem acumulador próprio de histórico").

Puro: sem Flask, sem `app`, sem rede. Quem lê a curva, quando e com que limite é decisão do `app.py`."""
import functools
import gzip
import json
import math
import os
import re
import threading
import time
import zlib
from datetime import date, timedelta
from statistics import median

from curva_dia import ABRE_ESPERAS_S, INI, N, PASSO, _limpo
from pr_do_mes import MES, mes_menos, poda                            # noqa: F401 — `poda` é a mesma regra dos 13 meses

BURACO = 3                          # blocos sem leitura que ainda seguem reto: as fontes leem de 5 a 15 min
VIVAS_MIN, VIVAS_FRAC = 3, .25      # com menos strings vivas que isto, a referência vem dos outros inversores
FORTE = .5                          # a string viva que rende menos que isto das melhores (sombra, módulo a menos) não é régua
AMOSTRA = 40                        # a mediana de 40 séries bem espalhadas é a de 500, e custa 12 vezes menos
ALVO_MIN = 20                       # pontos do alvo do tracker no dia para ele servir de referência
GIROU = 30.0                        # graus que o tracker andou no dia para contar entre os que giraram
AMANHECEU, AMANHECEU_FOLGA = 450, 20    # a emenda do mês (`falhas_job.DESPERTAR` e `MORTA_DESDE_PRODUCAO`)
TRK_MANHA = 540                     # parada até as 09:00 com o tracker parado ontem é a mesma parada (`falhas_job`)
SOL_W, DE_DIA = 100, (36, 132)      # há sol: a estação com 100 W/m² ou mais; sem ela, das 08 às 16 h
ESTACAO_VALE = 6                    # blocos em que a última leitura da estação ainda diz se há sol (a tela usa os mesmos 30 min)

_HORA = re.compile(r"(\d{1,2}):(\d{2})")


@functools.lru_cache(maxsize=4096)
def _minuto_txt(t):
    m = _HORA.search(t)
    return int(m[1]) * 60 + int(m[2]) if m else None


def _minuto(t):
    """O minuto do dia de uma hora da fonte: "HH:MM", o carimbo inteiro, datetime ou o próprio minuto."""
    if isinstance(t, str):
        return _minuto_txt(t)
    if hasattr(t, "hour"):
        return t.hour * 60 + t.minute
    return int(t) if isinstance(t, (int, float)) and not isinstance(t, bool) else None


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def blocos(pontos, vale=_num) -> list:
    """[(hora, valor)] → a média de cada bloco de 5 min. Sem leitura = None, nunca 0; o buraco de até 15 min segue reto."""
    soma, n = [0.0] * N, [0] * N
    for t, v in pontos or ():
        if not vale(v):
            continue
        m = _minuto(t)
        b = -1 if m is None else (m - INI) // PASSO
        if 0 <= b < N:
            soma[b] += v
            n[b] += 1
    return tapa([round(s / k, 2) if k else None for s, k in zip(soma, n)])


def tapa(serie) -> list:
    s, ult = list(serie), None
    for i, v in enumerate(serie):
        if v is None:
            continue
        if ult is not None and 1 < i - ult <= BURACO + 1:
            for k in range(ult + 1, i):
                s[k] = round(s[ult] + (v - s[ult]) * (k - ult) / (i - ult), 2)
        ult = i
    return s


def _mediana(series):
    """A mediana de cada bloco, ou None quando não há série (ou nenhuma tem leitura)."""
    m = [median(v) if v else None for v in ([s[b] for s in series if s[b] is not None] for b in range(N))]
    return m if any(v is not None for v in m) else None


def _curto(s, casas):
    """Os números com as casas que o gráfico usa: é o que mantém o arquivo pequeno."""
    return None if s is None else [None if v is None else (round(v, casas) if casas else round(v)) for v in s]


def _amostra(l) -> list:
    return l if len(l) <= AMOSTRA else [l[int(k * len(l) / AMOSTRA)] for k in range(AMOSTRA)]


# ── as strings ──
def _amanheceu(m) -> bool:
    """Morta desde que o inversor começou a gerar (ou até as 07:30): com ela morta no fim de ontem, é a mesma ocorrência."""
    saiu, ini = _minuto(m.get("saiu") or ""), _minuto(m.get("ini_producao") or "")
    return saiu is not None and (saiu <= AMANHECEU or (ini is not None and saiu - ini <= AMANHECEU_FOLGA))


def strings(curvas, mortas, ontem=None, un="A"):
    """As strings que caíram no dia e a referência de cada inversor; None quando não há string morta.

    `curvas` = {inversor: {string: [(hora, valor)]}} e `mortas` = as da régua (`falhas.avaliar_dia`) sobre elas; `ontem` = o
    `fim` do dia anterior (None = ninguém sabe, e aí se guarda). → {"un", "fim": [[inversor, string]], "inv": {inversor:
    {"r": a referência, "n": quantas strings nela, "o": 1 quando são as dos outros inversores, "st": {string: a curva}}}}"""
    mortas = [m for m in mortas or () if str(m["string"]) in {str(k) for k in (curvas.get(m["inversor"]) or {})}]
    if not mortas:
        return None
    fim, antes = [[m["inversor"], str(m["string"])] for m in mortas if not m.get("voltou")], {tuple(x) for x in ontem or ()}
    out = {"un": un, "fim": fim}
    novas = {}
    for m in mortas:
        # a que voltou e caiu de novo no mesmo dia é outra ocorrência, com a hora e a curva de hoje (Rodrigues 1, dezembro/2026)
        if not ((m["inversor"], str(m["string"])) in antes and _amanheceu(m) and len(m.get("trechos") or ()) < 2):
            novas.setdefault(m["inversor"], []).append(str(m["string"]))
    if not novas:
        return out
    morta = {(m["inversor"], str(m["string"])) for m in mortas}
    forca = {(i, str(k)): sum(v for _t, v in s if _num(v) and v > 0) / len(s) for i, st in curvas.items() for k, s in st.items() if s}
    boas = sorted((v for k, v in forca.items() if k not in morta), reverse=True)
    piso = FORTE * median(boas[:max(1, (len(boas) + 1) // 2)]) if boas else 0
    vivas = {i: [s for k, s in st.items() if (i, str(k)) not in morta and forca.get((i, str(k)), 0) >= piso > 0] for i, st in curvas.items()}
    casas, out["inv"] = 0 if un == "W" else 1, {}
    for inv, quais in novas.items():
        st, minhas = {str(k): s for k, s in curvas[inv].items()}, vivas[inv]
        outras = [] if len(minhas) >= max(VIVAS_MIN, VIVAS_FRAC * len(st)) else [s for i, l in vivas.items() if i != inv for s in l]
        ref = outras or minhas
        out["inv"][inv] = {"r": _curto(_mediana([blocos(s) for s in _amostra(ref)]), casas), "n": len(ref), **({"o": 1} if outras else {}),
                           "st": {k: _curto(blocos(st[k]), casas) for k in quais}}
    return out


# ── os trackers ──
def _angulo(v) -> bool:
    return _num(v) and abs(v) <= 90                                    # leitura que teleporta (172°, 8·10¹¹°) não é ângulo


def _pontos(serie):
    return [(p.get("x"), p.get("y")) if isinstance(p, dict) else p for p in serie or ()]


def trackers(curvas, parados, alvos=None, ontem=None):
    """Os trackers que pararam no dia e a referência; None quando não há parado.

    `curvas` = {tracker: [{x, y}]}; `parados` = {tracker: [as horas em que parou]} (sem hora = parado desde cedo); `alvos` = as
    curvas de alvo que a fonte manda (uma por tracker, ou a da usina); `ontem` = o `fim` do dia anterior. → {"fim": [tracker],
    "r", "n", "alvo": 1, "tr": {tracker: a curva}}, em graus inteiros."""
    if not parados:
        return None
    out, antes = {"fim": sorted(parados)}, set(ontem or ())
    tr = {}
    for t, horas in parados.items():
        if t in curvas and not (t in antes and all((_minuto(h) or 0) <= TRK_MANHA for h in horas)):
            s = blocos(_pontos(curvas[t]), _angulo)
            if any(v is not None for v in s):
                tr[t] = _curto(s, 0)
    if not tr:
        return out
    r, n, do_alvo = _mediana([blocos(_pontos(a), _angulo) for a in _amostra([a for a in alvos or () if a])]), 0, True
    lidos = [v for v in r or () if v is not None]
    if len(lidos) < ALVO_MIN or max(lidos) - min(lidos) <= GIROU:      # sem alvo, com meia dúzia de pontos ou preso no zero
        do_alvo, giraram = False, []
        for t, s in curvas.items():
            ys = [y for _x, y in _pontos(s) if _angulo(y)] if t not in parados else ()
            if ys and max(ys) - min(ys) > GIROU:
                giraram.append(s)
        # meia dúzia girando não diz onde a frota devia estar (a Tanabi 1, 27/12/2026: 5 de 65, que saltaram a 31° e ficaram)
        n = len(giraram) if len(giraram) >= VIVAS_FRAC * len(curvas) else 0
        r = _mediana([blocos(_pontos(s), _angulo) for s in _amostra(giraram)]) if n else None
    return {**out, "r": _curto(r, 0), "n": n, **({"alvo": 1} if do_alvo else {}), "tr": tr}


# ── as quedas de inversor e de usina ──
def _caiu(inv, sol) -> bool:
    """Algum inversor ficou 15 min em zero com os outros gerando, ou a usina quase toda zerou com sol? Com folga para mais: quem diz o
    que é queda é a régua da tela (`faixas`, em `_sala_usina.html`); aqui só se evita guardar o dia normal. Com mais da metade em zero a
    mediana dos outros também é zero: vale haver sol e alguém gerando (uma cabine fora, 4 de 6). Quem passou o dia todo em zero também
    conta: é por esses dias que a tela sabe que a parada de vários dias é uma só (Castelo do Piauí, 27/12/2026, sem queda no COS)."""
    mx = [max((v for v in kw if v is not None), default=0) for kw in inv]
    w = [max((x[b] for x in (sol or {}).values() if isinstance(x, list) and b < len(x) and x[b] is not None), default=None) for b in range(N)]
    zeros = [0] * len(inv)
    abriu = [next((b for b, v in enumerate(kw) if v is not None and v > .01 * m), N) if m > 0 else N for kw, m in zip(inv, mx)]
    for b in range(N):
        lidos = [(i, kw[b] / mx[i] if mx[i] > 0 else 0.0) for i, kw in enumerate(inv) if kw[b] is not None]
        if not lidos:
            continue
        zerados = [i for i, v in lidos if v <= .01]
        de_dia = DE_DIA[0] <= b < DE_DIA[1]
        # a estação de 30 em 30 min vale até a leitura seguinte. Fora das 08 às 16 h, só quem já tinha aberto hoje: amanhecer não é queda
        claro = de_dia or next((x for x in w[max(0, b - ESTACAO_VALE):b + 1][::-1] if x is not None), 0) >= SOL_W
        if len(zerados) >= .8 * len(lidos) and claro and (de_dia or any(abriu[i] < b for i in zerados)):
            return True
        for i in zerados:
            o = [v for k, v in lidos if k != i]
            if o and (median(o) >= .1 or (claro and (de_dia or abriu[i] < b) and max(o) > .01)):
                zeros[i] += 1
                if zeros[i] >= 3:
                    return True
    return False


def quedas(dia, sol, sempre=False):
    """O dia da usina que teve queda: a potência de cada inversor e a irradiância; None quando nada caiu.

    `dia` = o arquivo da curva do dia (`curva_dia.le`) e `sol` = o `c5` da estação. `sempre` = o COS registrou desligamento
    dela no dia: guarda mesmo sem achar a queda na curva."""
    inv = [(i, e["nome"], e["kw"]) for i, e in ((dia or {}).get("inv") or {}).items() if any(v is not None for v in e["kw"])]
    if not inv or not (sempre or _caiu([tapa(kw) for _i, _n, kw in inv], sol)):
        return None
    # a leitura crua, com o buraco que ela tem: a tela passa a mesma régua amanhã, e tem de achar o mesmo que achou hoje. Perto do zero a
    # casa decimal decide se é queda ou nuvem; longe dele só pesa
    mx = max(max(v for v in kw if v is not None) for _i, _n, kw in inv)
    return {"inv": [{"id": i, "nome": n, "kw": [v if v is None else round(v, 1) if mx < 100 or 0 < v < 10 else round(v) for v in kw]} for i, n, kw in inv], "c5": sol or None,
            **({"relogio_h": dia["relogio_h"]} if dia.get("relogio_h") else {})}


# ── o arquivo da usina no mês ──
_travas: dict = {}                   # arquivo → trava: strings, trackers e quedas da mesma usina saem de threads diferentes
_ESTRAGADO = (EOFError, zlib.error, UnicodeDecodeError, gzip.BadGzipFile)


def arquivo(pasta, pid, mes) -> str:
    if not MES.match(str(mes or "")):
        raise ValueError(f"mês inválido: {mes!r} (AAAA-MM)")
    return os.path.join(pasta, mes, _limpo(pid) + ".jsonl.gz")


def _chave(dia, parte, fonte) -> str:
    """O começo da linha. É por ele que se acha a linha sem abrir o JSON das outras (e a ordem do texto é a dos dias)."""
    return f'{{"d":"{dia}","p":"{parte}","f":{json.dumps(str(fonte), ensure_ascii=False)},'


def _le(arq) -> list:
    """As linhas do arquivo. Ausente ou estragado = nenhuma. O que existe e não abre (o antivírus no Windows) se tenta de novo e,
    se seguir assim, sobe: tomado por vazio, a gravação trocaria o mês inteiro por um dia."""
    for espera in ABRE_ESPERAS_S:
        try:
            with gzip.open(arq, "rt", encoding="utf-8") as f:
                return [x for x in f.read().split("\n") if x.startswith('{"d":"') and x.endswith("}")]
        except (FileNotFoundError, *_ESTRAGADO):
            return []
        except OSError:
            if espera is None:
                raise
            time.sleep(espera)


def linhas(pasta, pid, mes, dias=None, partes=None) -> list:
    """As linhas (texto JSON) da usina no mês, por dia; `dias` e `partes` escolhem quais."""
    return [x for x in _le(arquivo(pasta, pid, mes)) if (dias is None or x[6:16] in dias) and (partes is None or x[23] in partes)]


def desde(pasta, pid, dia, hoje, partes="st") -> list:
    """As linhas do 1º dia guardado de cada parte, de `dia` até `hoje`: a ocorrência que já vinha parada quando o motor começou (ou que
    seguia parada na virada do mês) tem o gráfico desse dia, e não o do dia em que caiu."""
    out, mes = [], max(dia[:7], mes_menos(hoje[:7], 13))
    while partes and mes <= hoje[:7]:
        ls = [x for x in linhas(pasta, pid, mes, None, partes) if x[6:16] >= dia]
        for p in partes:
            d = next((x[6:16] for x in ls if x[23] == p), None)
            if d:
                out += [x for x in ls if x[6:16] == d and x[23] == p]
                partes = partes.replace(p, "")
        mes = mes_menos(mes, -1)
    return out


def guarda(pasta, pid, dia, parte, fonte, x, troca=os.replace) -> bool:
    """Põe (ou troca) a linha do dia, parte e fonte; `x` None a tira. Grava ao lado e troca de uma vez → True se mudou."""
    arq, chave = arquivo(pasta, pid, dia[:7]), _chave(dia, parte, fonte)
    nova = None if x is None else chave + '"x":' + json.dumps(x, ensure_ascii=False, separators=(",", ":")) + "}"
    with _travas.setdefault(arq, threading.Lock()):
        tem = _le(arq)
        ficam = [y for y in tem if not y.startswith(chave)]
        if (nova is None and len(ficam) == len(tem)) or (nova is not None and nova in tem):
            return False
        if nova is None and not ficam:
            os.remove(arq)
            return True
        os.makedirs(os.path.dirname(arq), exist_ok=True)
        tmp = arq + ".tmp"
        try:
            with gzip.open(tmp, "wt", encoding="utf-8", newline="\n") as f:
                f.write("\n".join(sorted(ficam + ([nova] if nova else []))) + "\n")
            troca(tmp, arq)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
    return True


def fim_de_ontem(pasta, pid, dia, parte, fonte):
    """Quem terminou parado no dia anterior a `dia`; None quando ninguém registrou esse dia."""
    ontem = (date.fromisoformat(dia) - timedelta(days=1)).isoformat()
    chave = _chave(ontem, parte, fonte)
    l = next((x for x in _le(arquivo(pasta, pid, ontem[:7])) if x.startswith(chave)), None)
    try:
        return None if l is None else json.loads(l)["x"].get("fim")
    except (ValueError, KeyError, AttributeError):
        return None
