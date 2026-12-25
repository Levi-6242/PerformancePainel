# -*- coding: utf-8 -*-
"""Quanto cada variável de um processo ocupa na memória, para o Raio-X do Nexus (25/12/2026).

O MESMO arquivo mora nos dois repositórios: `plataforma/medida_memoria.py` (PerformancePainel, o worker e o web) e
`nexus/casca/medida_memoria.py` (Nexus). Mudou num, leve ao outro.

O caso (levantamento de 25/12/2026): o Raio-X deixava de 5 a 7 GB sem explicação, por três defeitos da conta antiga.
1. Do dicionário com mais de 100 itens ela media só os 10 PRIMEIROS e multiplicava pela média: `visao._LIVROS`, com
   338 MB numa cópia local, saía com 1,7 MB, porque os livros grandes não estão entre os primeiros. Agora os itens que
   parecem maiores (`_peso_raso`: olha só o `len`, três níveis) são medidos um a um, e só o resto vai por amostra,
   espalhada pelo contêiner.
2. O teto era de RELÓGIO, que conta também a espera pelas outras threads: com 12 trabalhando, a medida via 6 variáveis
   (76 MB) e parava; sem nenhuma, 20 (383 MB). Agora é de PROCESSADOR da própria thread (`time.thread_time`), com uma
   pausa curta a cada volta para não segurar os pedidos (o GIL) e um teto de relógio bem folgado.
3. O que ficava de fora numa passada ficava de fora em todas. Agora a passada seguinte começa pelo que faltou, e a
   última medida de cada variável fica guardada com a hora dela.
O relatório traz a soma de TUDO o que foi medido e o que o alocador do sistema tem em uso (`do_alocador`), para a tela
dizer quanto falta explicar. Só observa: nenhum dado é lido por conteúdo, guardado ou mudado.
"""
import collections
import ctypes
import heapq
import itertools
import sys
import time
import types
from datetime import datetime

PULAR = (types.ModuleType, types.FunctionType, types.BuiltinFunctionType, type)
_CONTEINER = (dict, list, tuple, set, frozenset, collections.deque)
_SIMPLES = (str, bytes, bytearray, int, float, complex, bool, type(None))
LIMITE = 100                    # até aqui o contêiner é medido inteiro
AMOSTRA = 10                    # do que passa: os 10 que parecem maiores, um a um, e 10 espalhados pelos outros
OLHADOS = 5000                  # contêiner até este tamanho tem todos os itens olhados pelo `len` antes de escolher
NIVEIS = 3                      # só nos primeiros níveis: numa lista de linhas iguais dentro de outra, a amostra basta
VOLTA = 2000                    # itens entre uma conferida do prazo (e uma pausa) e outra


def _peso_raso(o, fundo: int = 2) -> int:
    """Uma ideia do tamanho sem percorrer: o `len` do objeto e, sendo pequeno, o dos filhos. Serve só para escolher quais
    itens medir de verdade: {"linhas": [90 mil]} tem 1 item, e o peso dele está um nível abaixo."""
    t = type(o)
    if t in (str, bytes, bytearray):
        return len(o) // 50
    if t in _SIMPLES:
        return 0
    try:
        if not isinstance(o, _CONTEINER):
            d = getattr(o, "__dict__", None)
            if isinstance(d, dict) and d and fundo:
                return _peso_raso(d, fundo - 1)
            return int(len(o)) if hasattr(t, "__len__") else 1
        n = len(o)
        if n > 20 or not fundo:
            return n
        return n + sum(_peso_raso(v, fundo - 1) for v in list(o.values() if isinstance(o, dict) else o))
    except Exception:                                   # noqa: BLE001 — só escolhe a amostra: na dúvida, peso nenhum
        return 0


def _escolhe(o, n: int, nivel: int, limite: int, amostra: int):
    """Os itens a medir de um contêiner, em pares (item, fator). Item de dicionário é o par (chave, valor)."""
    pares = o.items() if isinstance(o, dict) else o
    if n <= limite:
        return [(p, 1.0) for p in list(pares)]
    if n > OLHADOS or nivel >= NIVEIS:                  # espalhados: um a cada n/amostra
        itens = list(itertools.islice(pares, 0, None, max(1, n // amostra)))
        return [(p, n / len(itens)) for p in itens]
    itens = list(pares)
    valor = (lambda p: p[1]) if isinstance(o, dict) else (lambda p: p)
    pesos = [_peso_raso(valor(p)) for p in itens]
    grandes = set(heapq.nlargest(amostra, range(len(itens)), key=pesos.__getitem__))
    resto = [i for i in range(len(itens)) if i not in grandes]
    alguns = resto[::max(1, len(resto) // amostra)]
    return ([(itens[i], 1.0) for i in grandes]
            + [(itens[i], len(resto) / len(alguns)) for i in alguns])


def tamanho_estimado(obj, vistos: set, lim: int = LIMITE, amostra: int = AMOSTRA, prazo: float | None = None,
                     pular=None) -> float:
    """Bytes de `obj` e do que ele guarda. `prazo` é um instante do `time.thread_time` (processador desta thread);
    `pular(o)` verdadeiro deixa o objeto de fora (o app do Flask, no Nexus)."""
    total, pilha, voltas = 0.0, [(obj, 1.0, 0)], 0
    while pilha:
        voltas += 1
        if prazo is not None and voltas % VOLTA == 0:
            if time.thread_time() >= prazo:
                break                                   # um objeto enorme não segura o processo além do teto
            time.sleep(0.001)                           # deixa os pedidos passarem
        o, peso, nivel = pilha.pop()
        # pelo type() e não pelo isinstance: o request e a session do Flask são proxies, e o isinstance neles levanta
        # fora de um pedido
        if id(o) in vistos or issubclass(type(o), PULAR) or (pular is not None and pular(o)):
            continue
        vistos.add(id(o))
        if peso > 1:
            # o que muitos itens apontam (o mesmo cadastro em 10 mil linhas, o nome da coluna) existe uma vez só, e a
            # amostra o multiplicaria por mil: divide-se pelo número de referências, quando elas são muitas
            refs = sys.getrefcount(o)
            if refs > 10:
                peso = max(1.0, peso / refs)
        try:
            total += sys.getsizeof(o) * peso
        except Exception:                               # noqa: BLE001
            continue
        try:
            if isinstance(o, _CONTEINER):
                n = len(o)
                if n:
                    dic = isinstance(o, dict)
                    for item, fator in _escolhe(o, n, nivel, lim, amostra):
                        if dic:
                            pilha.append((item[0], peso * fator, nivel + 1))
                            pilha.append((item[1], peso * fator, nivel + 1))
                        else:
                            pilha.append((item, peso * fator, nivel + 1))
            elif isinstance(o, _SIMPLES):
                pass
            elif type(o).__module__.startswith("pandas"):
                mu = o.memory_usage(index=True, deep=False)
                total += float(mu.sum() if hasattr(mu, "sum") else mu) * peso
            else:
                # objeto comum: o que ele guarda nos atributos (as células do openpyxl usam __slots__). O dicionário dos
                # atributos fica no mesmo nível: ele é o próprio objeto
                d = getattr(o, "__dict__", None)
                if isinstance(d, dict):
                    pilha.append((d, peso, nivel))
                for cls in type(o).__mro__:
                    slots = cls.__dict__.get("__slots__", ())
                    for nome in (slots,) if isinstance(slots, str) else slots or ():
                        if isinstance(nome, str) and nome not in ("__dict__", "__weakref__"):
                            v = getattr(o, nome, None)
                            if v is not None:
                                pilha.append((v, peso, nivel + 1))
        except Exception:                               # noqa: BLE001 — mudou no meio (outra thread) ou objeto estranho
            continue
    return total


def medir_variaveis(candidatos, estado: dict, tamanho=tamanho_estimado, cpu_s: float = 5.0, relogio_s: float = 180.0):
    """Mede as variáveis `[(nome, valor, ordem)]` até `cpu_s` de processador, começando pelas que ficaram de fora da
    passada anterior (`estado`, que guarda a última medida de cada uma). Devolve {"caches": as de 1 MB ou mais, da maior
    para a menor, "soma_mb": tudo o que foi medido, "variaveis", "faltam": as que nunca foram medidas, "parcial",
    "segundos", "cpu_s"}; a medida de uma passada anterior traz `medida_em`."""
    c0, t0 = time.thread_time(), time.monotonic()
    medidas = estado.setdefault("medidas", {})
    passada = estado["passada"] = estado.get("passada", 0) + 1
    agora = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    # o mesmo módulo registrado com dois nomes traz a variável duas vezes, e a 2ª medida (já vista: zero) apagaria a 1ª
    unicos: dict = {}
    for nome, valor, ordem in candidatos:
        n, k = nome, 1
        while n in unicos and unicos[n][1] is not valor:
            k += 1
            n = f"{nome} ({k})"
        unicos.setdefault(n, (n, valor, ordem))
    candidatos, nomes = list(unicos.values()), set(unicos)
    for nome in [n for n in medidas if n not in nomes]:
        del medidas[nome]
    fila = sorted(candidatos, key=lambda c: ((medidas.get(c[0]) or {}).get("passada", 0), c[2]))
    vistos: set = set()
    primeira = True
    for nome, valor, _ordem in fila:
        if time.thread_time() - c0 >= cpu_s or time.monotonic() - t0 >= relogio_s:
            break
        try:
            b = tamanho(valor, vistos, prazo=c0 + cpu_s)
        except Exception:                               # noqa: BLE001 — um objeto estranho não derruba a medida
            b = 0.0
        cortada = time.thread_time() - c0 >= cpu_s
        if cortada and not primeira:
            break                                       # pela metade: fica a anterior, e ela abre a próxima passada
        itens = len(valor) if isinstance(valor, _CONTEINER) else None
        medidas[nome] = {"mb": b / 2**20, "itens": itens, "em": agora, "passada": passada, "cortada": cortada}
        primeira = False
    caches = []
    for nome, m in medidas.items():
        if m["mb"] >= 1:
            item = {"nome": nome, "mb": round(m["mb"], 1)}
            if m["itens"] is not None:
                item["itens"] = m["itens"]
            if m["passada"] != passada:
                item["medida_em"] = m["em"]
            if m["cortada"]:
                item["ao_menos"] = True                 # sozinha passou do teto: o tamanho real é maior
            caches.append(item)
    caches.sort(key=lambda c: -c["mb"])
    faltam = len(nomes) - len(medidas)
    return {"caches": caches, "soma_mb": round(sum(m["mb"] for m in medidas.values())), "variaveis": len(medidas),
            "faltam": faltam, "parcial": bool(faltam) or any(m["cortada"] for m in medidas.values()),
            "segundos": round(time.monotonic() - t0, 2), "cpu_s": round(time.thread_time() - c0, 2)}


class _Mallinfo2(ctypes.Structure):
    _fields_ = [(n, ctypes.c_size_t) for n in ("arena", "ordblks", "smblks", "hblks", "hblkhd", "usmblks", "fsmblks",
                                               "uordblks", "fordblks", "keepcost")]


def do_alocador(libc) -> dict:
    """{"em_uso_mb": o que o processo pediu à glibc e ainda usa, "livre_mb" e "livre_pedacos": o que ela guarda livre, e em
    quantos pedaços}. Vazio sem a glibc 2.33 (ou fora do Linux). O que a memória do processo tem além do em uso já foi
    solto pelo Python e está guardado pelo alocador, ou é biblioteca (`do_sistema`). O livre conta também a página que já
    voltou ao Linux: o que importa dele é o tamanho médio do pedaço, porque o `malloc_trim` só devolve página inteira
    (4 KB) e o pedaço menor que isso fica no processo."""
    try:
        f = libc.mallinfo2
        f.restype, f.argtypes = _Mallinfo2, []
        m = f()
        return {"em_uso_mb": round((m.uordblks + m.hblkhd) / 2**20), "livre_mb": round(m.fordblks / 2**20),
                "livre_pedacos": m.ordblks + m.smblks}
    except Exception:                                   # noqa: BLE001 — sem a função, a tela não mostra a linha
        return {}


def _campos_kb(caminho: str) -> dict:
    """{campo: kB} de um arquivo do /proc ("Campo:  123 kB"). Vazio fora do Linux."""
    kb = {}
    try:
        with open(caminho, encoding="ascii", errors="replace") as f:
            for linha in f:
                campo, _, resto = linha.partition(":")
                p = resto.split()
                if len(p) == 2 and p[1] == "kB" and p[0].isdigit():
                    kb[campo] = int(p[0])
    except OSError:
        pass
    return kb


def do_sistema(ler=_campos_kb) -> dict:
    """{"biblioteca_mb": a parte da memória que vem de arquivo (programa e bibliotecas), "paginas_grandes_mb": a que o Linux
    juntou em páginas de 2 MB}. Vazio fora do Linux.

    O caso (25/12/2026): às 14:30 o worker tinha 1.990 MB que o programa já soltou, 3 h depois de subir, com o
    `malloc_trim` a cada 10 min. A tela não separava biblioteca, pedaço pequeno que o trim não devolve e página grande,
    que o Linux remonta por cima do que o trim devolveu; cada um tem uma correção diferente."""
    kb = ler("/proc/self/smaps_rollup")
    if "Rss" not in kb or "Anonymous" not in kb:
        return {}
    return {"biblioteca_mb": round(max(0, kb["Rss"] - kb["Anonymous"]) / 1024),
            "paginas_grandes_mb": round(kb.get("AnonHugePages", 0) / 1024)}


def devolver(devolve, ler=_campos_kb) -> dict:
    """Chama `devolve` (o `malloc_trim`) e diz quanto a memória do processo baixou: {"devolveu_mb", "apos_devolver_mb"}. A
    diferença entre o "após" e a memória do relatório é o que entrou durante a medida."""
    antes = ler("/proc/self/status").get("VmRSS")
    devolve()
    depois = ler("/proc/self/status").get("VmRSS")
    if antes is None or depois is None:
        return {}
    return {"devolveu_mb": round((antes - depois) / 1024), "apos_devolver_mb": round(depois / 1024)}
