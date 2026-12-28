# -*- coding: utf-8 -*-
"""A tabela pronta do PR do mês por inversor, e o leitor do mês de uma aba do BD_Performance (27/12/2026).

Levi, 27/12/2026: "Esse PR está demorando muito para calcular. Ele está calculando em tempo real, é isso? Poderia ter uma
tabela que reiniciasse todo dia, já calculando esse PR, os dados que chegam."

A TABELA. Cada resposta de `/api/<fonte>/inversores/historico/<pid>` fica num arquivo por usina e mês
(`cache_pr_dia/AAAA-MM/<fonte>_<pid>_<nome>.json.gz`). A 1ª linha é a FICHA dela (de que versão dos BDs saiu, em que dia
foi montada, até que dia vai) e a 2ª, a resposta: quem só quer saber se a tabela ainda vale lê a primeira linha e para (a
passada do worker confere ~480 delas de uma vez). Não é uma base nova: a decisão de 08/09/2026 (nada de acumulador próprio,
ver "Energia por INVERSOR" no app.py) segue de pé. Apagada a pasta, tudo se refaz dos BDs.

O LEITOR. `mes_da_aba` tira de uma aba diária, numa passada só pelas linhas, o que as duas contas do histórico pedem: os
dias por inversor e o IPOA da base. Antes cada uma abria o Excel inteiro por sua conta, a cada pedido.

Sem rede e sem Flask: o que calcular, quando e com que BD é decisão do app.py."""
import gzip
import hashlib
import json
import os
import re
import shutil
import threading
import unicodedata
import zlib
from datetime import date, datetime

MES = re.compile(r"^\d{4}-(?:0[1-9]|1[0-2])$")


def mes_menos(mes, n) -> str:
    """O mês "AAAA-MM" de `n` meses antes."""
    x = int(mes[:4]) * 12 + int(mes[5:7]) - 1 - n
    return f"{x // 12:04d}-{x % 12 + 1:02d}"


# ── o nome do arquivo ───────────────────────────────────────────────────────────────────────────────────────────────
def slug(texto, limite=80) -> str:
    """O pedaço do nome de arquivo de um texto que veio da URL: só letra minúscula sem acento, número e "-". Nada que a
    pessoa digite vira caminho. O texto comprido é cortado e leva a impressão dele, para dois compridos não caírem no mesmo
    arquivo."""
    s = "".join(c for c in unicodedata.normalize("NFKD", str(texto or "")) if not unicodedata.combining(c)).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    if len(s) > limite:
        s = s[:limite].rstrip("-") + "-" + hashlib.sha1(str(texto).encode("utf-8")).hexdigest()[:8]
    return s or "x"


def caminho(pasta, mes, fonte, pid, usina) -> str:
    if not MES.match(str(mes or "")):
        raise ValueError(f"mês inválido: {mes!r} (AAAA-MM)")
    return os.path.join(pasta, mes, f"{slug(fonte).replace('-', '')}_{slug(pid)}_{slug(usina)}.json.gz")


# ── a tabela em disco ───────────────────────────────────────────────────────────────────────────────────────────────
_ILEGIVEL = (OSError, EOFError, ValueError, zlib.error)          # ausente, cortado no meio ou de outro formato


def ler_ficha(arq):
    """A ficha da tabela, sem ler a resposta; None quando não há tabela."""
    try:
        with gzip.open(arq, "rt", encoding="utf-8") as fh:
            f = json.loads(fh.readline())
        return f if isinstance(f, dict) else None
    except _ILEGIVEL:
        return None


def ler(arq):
    """(ficha, texto JSON da resposta), ou None quando não há tabela que se leia."""
    try:
        with gzip.open(arq, "rt", encoding="utf-8") as fh:
            ficha, texto = json.loads(fh.readline()), fh.readline().strip()
        return (ficha, texto) if isinstance(ficha, dict) and texto.startswith("{") and texto.endswith("}") else None
    except _ILEGIVEL:
        return None


def gravar(arq, ficha, texto, troca=os.replace) -> bool:
    """Grava a tabela num arquivo ao lado e troca de uma vez: quem lê nunca pega pela metade. Não grava por cima de uma
    tabela mais nova (o web com o BD de 10 min atrás desfaria a que o worker acabou de montar) e devolve False."""
    atual = ler_ficha(arq)
    if atual and mais_nova(atual, ficha):
        return False
    os.makedirs(os.path.dirname(arq), exist_ok=True)
    tmp = f"{arq}.{os.getpid()}-{threading.get_ident()}.tmp"
    try:
        with gzip.open(tmp, "wt", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(ficha, ensure_ascii=False, separators=(",", ":")) + "\n" + texto + "\n")
        troca(tmp, arq)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return True


def poda(pasta, mes_atual, meses=13) -> list:
    """Tira as pastas de mês com mais de `meses` meses e devolve os meses tirados. Quem abrir um mês desses o recalcula. O
    que não tem nome de mês fica."""
    limite = mes_menos(mes_atual, meses)
    try:
        velhas = sorted(x for x in os.listdir(pasta) if MES.match(x) and x < limite and os.path.isdir(os.path.join(pasta, x)))
    except OSError:
        return []
    for x in velhas:
        shutil.rmtree(os.path.join(pasta, x), ignore_errors=True)
    return velhas


# ── a tabela ainda vale? ────────────────────────────────────────────────────────────────────────────────────────────
def ordem(versao) -> float:
    """A hora de uma versão de BD ("2026-12-27T01:10:55.531241-03:00", com ou sem o "|g2" que o bd_api põe), para saber qual
    de duas é a mais nova; menos infinito quando não se sabe."""
    try:
        return datetime.fromisoformat(str(versao).split("|", 1)[0]).timestamp()
    except ValueError:
        return float("-inf")


def versao_mais_nova(a, b):
    return b if ordem(b) > ordem(a) else (a or b or None)


def mais_nova(a, b) -> bool:
    """A tabela da ficha `a` tem alguma parte mais nova que a da `b` (o dia ou um dos BDs): é o que impede gravar `b` por
    cima. Na dúvida (cada uma mais nova num BD) fica a que está. A regra da conta manda em tudo: a tabela da regra antiga está
    errada mesmo com o BD mais novo. O BD_Thopen None em `b` é "não se aplica", e não "mais velho". O cadastro só desempata: um
    processo com a meta de antes (a do BD_Thopen só se lê na subida) não pode ficar sem gravar o dia que chegou."""
    ra, rb = a.get("regra") or 0, b.get("regra") or 0
    if ra != rb:
        return ra > rb
    pares = [(a.get("dia") or "", b.get("dia") or ""), (ordem(a.get("perf")), ordem(b.get("perf")))]
    if b.get("thopen") is not None:
        pares.append((ordem(a.get("thopen")), ordem(b.get("thopen"))))
    if any(x != y for x, y in pares):
        return any(x > y for x, y in pares)
    ca, cb = a.get("cad") or {}, b.get("cad") or {}
    return ca.get("ass") != cb.get("ass") and (ca.get("em") or 0) > (cb.get("em") or 0)


def _para_tras(tem, agora) -> bool:
    """O BD `agora` é mais novo que o que a tabela leu. A versão de agora que não se sabe não envelhece nada."""
    if not agora:
        return False
    return ordem(tem) < ordem(agora) or (ordem(tem) == ordem(agora) and tem != agora)


def velha(ficha, mes, hoje, perf=None, thopen=None, cad=None, regra=0) -> bool:
    """A tabela pode ter ficado para trás: um BD mudou depois dela; o cadastro mudou (kWp, metas e nomes entram na conta, e
    este processo o releu depois de ela sair); outro dia fechou; ou a conta mudou de regra. O mês fechado não se refaz por
    dia: só a tabela montada antes de ele acabar, que ficou sem os últimos dias."""
    if (ficha.get("regra") or 0) < regra or _para_tras(ficha.get("perf"), perf) or _para_tras(ficha.get("thopen"), thopen):
        return True
    antes = ficha.get("cad") or {}
    if cad and cad.get("ass") and cad["ass"] != antes.get("ass") and (cad.get("em") or 0) > (antes.get("em") or 0):
        return True
    dia = ficha.get("dia") or ""
    return dia < hoje if mes == hoje[:7] else dia[:7] <= mes < hoje[:7]


# ── o mês de uma aba do BD_Performance ──────────────────────────────────────────────────────────────────────────────
def _numero(v):
    """O `_num` da plataforma: float, ou None para o que não é número e para NaN."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f else None


def mes_da_aba(linhas, meses) -> dict:
    """{(ano, mês): {"dias", "pontos"}} de uma aba diária do BD_Performance, para os meses pedidos, numa passada só.

    `dias` = {dia ISO: {"ipoa", "inv": {coluna: kWh}}}, a régua do `_bdperf_inv_dias`: a data na 2ª coluna, o IPOA_DEF
    acima de 0,5 e, sem ele, a melhor ETM do dia. `pontos` = [{"dia", "poa"}], a da cascata (`_g_build` e /api/g/diario): a
    coluna de data pelo nome, o IPOA da DEF (sem a coluna, o da ETM; sem as duas, o que houver), qualquer valor, e só na aba
    que tem coluna de inversor. São duas réguas porque são duas perguntas ("a que o analista aceitou" e "o que está na base");
    aqui só saem da mesma leitura. O dia em curso e os futuros vêm juntos: quem corta é quem chama."""
    out = {(a, m): {"dias": {}, "pontos": []} for a, m in meses}
    it = iter(linhas)
    cab = next(it, None) or ()
    nomes = [str(h).strip() if h is not None else "" for h in cab]
    # a régua do _bdperf_inv_dias
    invc = [(i, str(h).strip()) for i, h in enumerate(cab) if h and str(h).startswith("Inversor")]
    defi = next((i for i, h in enumerate(cab) if h and "IPOA" in str(h) and "DEF" in str(h)), None)
    etmc = [i for i, h in enumerate(cab) if h and "IPOA" in str(h).upper() and "ETM" in str(h).upper()]
    # a régua da cascata
    baixos = [n.lower() for n in nomes]
    c_data = next((i for i, n in enumerate(baixos) if "data" in n), None)
    c_ipoa = next((i for quer in (("ipoa", "def"), ("ipoa", "etm"), ("ipoa",))
                   for i, n in enumerate(baixos) if all(q in n for q in quer)), None)
    cascata = c_data is not None and any(n.startswith("inversor") for n in baixos)
    if not (invc or etmc or defi is not None or cascata):
        return out                                               # aba que não é diária (uma lista, um cadastro)
    for r in it:
        d = r[1] if len(r) > 1 else None
        if isinstance(d, datetime) and (d.year, d.month) in out:
            ipd = r[defi] if (defi is not None and defi < len(r)) else None
            ip = ipd if (isinstance(ipd, (int, float)) and ipd > 0.5) else None
            if ip is None:                                       # DEF em branco ou rejeitada: a melhor IPOA medida do dia
                cand = [r[i] for i in etmc if i < len(r) and isinstance(r[i], (int, float)) and r[i] > 0.5]
                ip = max(cand) if cand else None
            inv = {nm: round(float(r[i]), 1) for i, nm in invc if i < len(r) and isinstance(r[i], (int, float))}
            if inv or ip is not None:
                out[(d.year, d.month)]["dias"][d.strftime("%Y-%m-%d")] = {
                    "ipoa": round(float(ip), 2) if ip is not None else None, "inv": inv}
        if cascata:
            d = r[c_data] if c_data < len(r) else None
            if isinstance(d, str):
                try:
                    d = date.fromisoformat(d.strip()[:10])
                except ValueError:
                    d = None
            if isinstance(d, date) and (d.year, d.month) in out:
                v = _numero(r[c_ipoa]) if (c_ipoa is not None and c_ipoa < len(r)) else None
                out[(d.year, d.month)]["pontos"].append({"dia": d.day, "poa": round(v, 2) if v is not None else None})
    for e in out.values():
        e["pontos"].sort(key=lambda p: p["dia"])
    return out
