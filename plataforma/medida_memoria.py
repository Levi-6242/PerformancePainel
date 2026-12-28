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
import gc
import heapq
import itertools
import os
import sys
import threading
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


# ── Quem prende a memória já solta (27/12/2026) ──────────────────────────────────────────────────────────────────────
# O worker guardava ~1,9 GB já soltos pelo programa com ele parado ou não, e seis curvas num bloco só não mudaram isso. O
# Linux só recolhe página inteira (4 KB): basta um objeto vivo nela. O tamanho de uma variável não diz quanto ela prende:
# 70 MB em objetos espalhados podem prender mais que 300 MB seguidos. Aqui se conta em quantas páginas cada variável toca.
# O endereço é o `id()` do objeto, então só vale no processo com PYTHONMALLOC=malloc (o worker e o web, no servidor).
PAGINA = 4096
_PULA_DIC = {id(sys.modules)}
_CURTOS = frozenset(_SIMPLES) | {tuple}


def _blocos_de(o):
    """[(endereço, bytes)] do que o objeto ocupa: ele e, na lista, no dicionário, no conjunto e na tabela do numpy, a área
    à parte. O ponteiro dela é lido de dentro do próprio objeto (posição do CPython de 64 bits); fora dele, só o objeto."""
    t, n = type(o), sys.getsizeof(o)
    if t in _AREA:
        pos, cab = _AREA[t]
        resto = n - cab
        ini = ctypes.c_void_p.from_address(id(o) + pos).value if resto > 0 else None
        return [(id(o) - 16, cab), (ini, resto)] if ini else [(id(o) - 16, cab)]
    if t.__module__ == "numpy" and hasattr(o, "nbytes") and hasattr(o, "ctypes"):
        return [(id(o), 112)] + ([(o.ctypes.data, o.nbytes)] if o.nbytes else [])
    return [(id(o), n)]


# tipo → (posição do ponteiro da área à parte, tamanho do objeto sem ela, com os 16 bytes do coletor)
_AREA = ({list: (24, 56), dict: (32, 64), set: (40, 216), frozenset: (40, 216)}
         if sys.implementation.name == "cpython" and sys.maxsize > 2**32 else {})


def _filhos_de(o):
    t = type(o)
    if t in _SIMPLES:
        return ()
    if isinstance(o, dict):
        return list(dict.keys(o)) + list(dict.values(o))
    if isinstance(o, _CONTEINER):
        return list(o)
    if t.__module__ == "numpy":
        return o.ravel().tolist() if getattr(getattr(o, "dtype", None), "hasobject", False) else ()
    if t.__module__.startswith("pandas"):
        mgr = getattr(o, "_mgr", None)                  # a tabela e a coluna; o resto é índice ou tipo próprio do pandas
        if mgr is not None:
            return list(mgr.arrays) + list(mgr.axes)
        return [x for x in (getattr(o, "_ndarray", None), getattr(o, "_data", None)) if x is not None]
    # O que o próprio objeto diz ao coletor que segura: atributos, `__slots__`, o cache do lru_cache, o que a função guardou no
    # fecho, as variáveis do gerador. Pelo `__dict__` seria preciso criar o dicionário de cada objeto que ainda não tem um (do
    # Python 3.13 em diante os atributos moram no objeto), e a medida gastaria a memória que veio medir. O tipo só entra
    # quando se seguem as classes (`paginas_presas`, `resto`).
    return gc.get_referents(o)


def _marca(mapa, ende, n):
    """As páginas de [ende, ende+n) em `mapa`: {pedaço de 1 MB: máscara das 256 páginas dele}."""
    p, fim = ende >> 12, (ende + n - 1) >> 12
    while p <= fim:
        c, i = p >> 8, p & 255
        q = min(fim - p + 1, 256 - i)
        mapa[c] = mapa.get(c, 0) | (((1 << q) - 1) << i)
        p += q


def _variaveis_da_funcao(quadro):
    """[(nome, valor)] de uma função em execução. Até o Python 3.12 o `f_locals` deixa uma CÓPIA das variáveis presa ao
    quadro até a função acabar: num laço que nunca acaba, a própria medida seguraria a memória. A cópia é esvaziada aqui.
    No módulo o `f_locals` são as variáveis dele de verdade (já medidas), então só função entra."""
    if not quadro.f_code.co_flags & 1:                      # CO_OPTIMIZED: função
        return []
    copia = quadro.f_locals
    itens = list(copia.items())
    if type(copia) is dict:                                 # do 3.13 em diante é uma vista, sem cópia
        copia.clear()
    return itens


def _mb_paginas(mapa) -> float:
    return sum(m.bit_count() for m in mapa.values()) * PAGINA / 2**20


def _pacote(nome: str) -> str:
    return nome.partition(".")[0].lstrip("_") or nome


def resto_do_processo(pasta: str) -> list:
    """[(nome, valores)] do que mora fora das variáveis da plataforma: as funções e as classes dela (cache de decorador, valor
    padrão, fecho) e as variáveis de cada biblioteca, uma linha por pacote. `pasta`: a raiz da plataforma."""
    raiz, casa, libs = os.path.normcase(pasta), [], {}
    for nome, m in list(sys.modules.items()):
        try:
            valores = list(vars(m).values())
        except TypeError:
            continue
        arq = getattr(m, "__file__", None) if type(m) is types.ModuleType else None
        arq = os.path.normcase(os.path.abspath(arq)) if arq else ""
        if arq.startswith(raiz) and "site-packages" not in arq:  # o ambiente do Python pode morar dentro da pasta
            casa.extend(valores)
        else:
            libs.setdefault(_pacote(nome), []).extend(valores)
    return ([("Funções e classes da plataforma", casa)] if casa else []) + [(f"Biblioteca {n}", v) for n, v in libs.items()]


def paginas_presas(candidatos, cpu_s: float = 90.0, relogio_s: float = 900.0, fora: bool = True, resto=(),
                   teto: int = 40, marcas: dict | None = None) -> dict:
    """Quanto cada variável `[(nome, valor)]` segura em páginas, da primeira para a última (o objeto de duas fica com a
    primeira). {"variaveis": [{"nome", "objetos", "dado_mb", "paginas_mb", "so_dela_mb"}], "tocadas_mb": as páginas com
    algo vivo achado, "fora": o que as funções em execução nas outras threads seguram, com as que mais pesam,
    "parcial", "cpu_s"}. Passando de `teto` linhas, ficam as que mais prendem e uma só com todas as outras juntas. `resto`:
    mais candidatos, seguindo também funções e classes (`resto_do_processo`). `marcas` recebe o que foi visto e as páginas
    tocadas, para a leitura do alocador (`medida_heap`, na plataforma) dizer o que ficou de fora. `so_dela_mb` menos o dado é o que voltaria ao
    sistema se ela coubesse num bloco só. Percorre tudo, sem amostra: é para rodar poucas vezes por dia."""
    c0, t0 = time.thread_time(), time.monotonic()
    # o que já foi visto, um bit a cada 16 bytes: um conjunto com o id() de milhões de objetos ocuparia centenas de MB
    visto: dict = {}
    estado = {"parou": False}
    mapas, linhas, bytes_de = [], [], []
    # as variáveis de um módulo só entram pelo módulo: toda função aponta para elas, e sem isto a primeira função levaria tudo
    pula = set(_PULA_DIC)
    for m in list(sys.modules.values()):
        try:
            pula.add(id(vars(m)))
        except TypeError:
            pass

    def acabou():
        if time.thread_time() - c0 >= cpu_s or time.monotonic() - t0 >= relogio_s:
            estado["parou"] = True
        time.sleep(0.001)                                   # deixa os outros laços passarem
        return estado["parou"]

    def percorre(raiz, mapa, fica_de_fora=PULAR):
        # o caminho curto (texto, número, tupla: quase tudo) vai por extenso: são milhões de objetos
        n, b, pilha, ja, tam_de, faltam = 0, 0, [raiz], visto, sys.getsizeof, VOLTA
        while pilha:
            faltam -= 1
            if not faltam:
                faltam = VOLTA
                if acabou():
                    break
            o = pilha.pop()
            t, e = type(o), id(o)
            c = ja.get(e >> 20)
            if c is None:
                c = ja[e >> 20] = bytearray(8192)
            i, bit = (e >> 7) & 8191, 1 << ((e >> 4) & 7)
            if c[i] & bit:
                continue
            c[i] |= bit
            if t in _CURTOS:
                tam = tam_de(o)
                fim = e + tam - 1
                if e >> 12 == fim >> 12:
                    k, m = e >> 20, 1 << ((e >> 12) & 255)
                    velho = mapa.get(k, 0)
                    if not velho & m:
                        mapa[k] = velho | m
                else:
                    _marca(mapa, e, tam)
                bloco = (tam + 23) // 16 * 16 if tam > 24 else 32   # o que o malloc do Linux gasta para guardar `tam`
                b, n = b + bloco, n + 1
                if t is tuple:
                    pilha.extend(o)
                continue
            if issubclass(t, fica_de_fora) or e in pula:
                continue
            try:
                for ende, tam in _blocos_de(o):
                    _marca(mapa, ende, tam)
                    c = ja.get(ende >> 20)                  # a área à parte também fica marcada, para a `medida_heap`
                    if c is None:
                        c = ja[ende >> 20] = bytearray(8192)
                    c[(ende >> 7) & 8191] |= 1 << ((ende >> 4) & 7)
                    bloco = max(32, (tam + 23) // 16 * 16)
                    b += bloco
                n += 1
                pilha.extend(_filhos_de(o))
            except Exception:                               # noqa: BLE001 — mudou no meio (outra thread) ou objeto estranho
                continue
        return n, b

    for nome, valor in candidatos:
        if estado["parou"]:
            break
        mapa: dict = {}
        n, b = percorre(valor, mapa)
        mapas.append(mapa)
        bytes_de.append(b)
        linhas.append({"nome": nome, "objetos": n, "dado_mb": round(b / 2**20, 1), "paginas_mb": round(_mb_paginas(mapa), 1),
                       "ao_menos": estado["parou"]})
    # As funções em execução vêm antes do `resto`: o que elas seguram também se alcança pela biblioteca de threads, e o nome da
    # função diz mais que o dela
    # O que as funções em execução seguram nas outras threads (não é variável de módulo, e o relatório nunca via). Pelas
    # variáveis delas, e NUNCA pelo `gc.get_objects()`: ele devolve lista e tupla ainda pela metade, e ler uma delas
    # derruba o processo (aconteceu no teste, 27/12/2026)
    correndo = None
    if fora and not estado["parou"]:
        quem, mapa, n, b = [], {}, 0, 0
        eu = threading.get_ident()
        for thread, quadro in list(sys._current_frames().items()):
            while thread != eu and quadro is not None and not estado["parou"]:
                for nome, valor in _variaveis_da_funcao(quadro):
                    n1, b1 = percorre(valor, mapa)
                    n, b = n + n1, b + b1
                    if b1 >= 2**20:
                        quem.append({"nome": f"{quadro.f_code.co_name}: {nome}", "mb": round(b1 / 2**20, 1)})
                quadro = quadro.f_back
        quadro = None
        mapas.append(mapa)
        correndo = {"objetos": n, "dado_mb": round(b / 2**20, 1), "paginas_mb": round(_mb_paginas(mapa), 1),
                    "quem": sorted(quem, key=lambda q: -q["mb"])[:6]}
    mapa_correndo = mapas.pop() if correndo else None
    for nome, valores in resto:
        if estado["parou"]:
            break
        mapa, n, b = {}, 0, 0
        for v in valores:
            n1, b1 = percorre(v, mapa, types.ModuleType)
            n, b = n + n1, b + b1
        if n:
            mapas.append(mapa)
            bytes_de.append(b)
            linhas.append({"nome": nome, "objetos": n, "dado_mb": round(b / 2**20, 1), "paginas_mb": round(_mb_paginas(mapa), 1),
                           "ao_menos": estado["parou"]})
    if correndo:
        mapas.append(mapa_correndo)
    uma, mais = {}, {}
    for mapa in mapas:
        for c, m in mapa.items():
            u = uma.get(c, 0)
            mais[c] = mais.get(c, 0) | (u & m)
            uma[c] = u | m
    for linha, mapa in zip(linhas + ([correndo] if correndo else []), mapas):
        linha["so_dela_mb"] = round(_mb_paginas({c: m & ~mais[c] for c, m in mapa.items()}), 1)
    if marcas is not None:
        marcas.update(visto=visto, paginas=uma)
    if len(linhas) > teto:
        # Milhares de variáveis pequenas: cada uma prende quase nada, e juntas podem prender muito. A soma das linhas perderia a
        # página que duas pequenas dividem, então as outras se contam como uma só. As maiores também saem à parte: a grande e
        # compacta "prende" menos que zero, e somada às pequenas esconderia o que elas prendem (prova no Linux, 27/12/2026)
        prendem = sorted(range(len(linhas)), key=lambda i: linhas[i]["dado_mb"] - linhas[i]["so_dela_mb"])[:teto - teto // 2]
        maiores = sorted(set(range(len(linhas))) - set(prendem), key=lambda i: -linhas[i]["dado_mb"])
        ordem = prendem + maiores
        juntas, alheias, das_outras = {}, {}, set(ordem[teto:])
        for i, mapa in enumerate(mapas):
            alvo = juntas if i in das_outras else alheias
            for c, m in mapa.items():
                alvo[c] = alvo.get(c, 0) | m
        outras = [linhas[i] for i in ordem[teto:]]
        linhas = [linhas[i] for i in sorted(ordem[:teto])] + [{
            "nome": f"Outras {len(outras)} variáveis, juntas", "objetos": sum(v["objetos"] for v in outras),
            "dado_mb": round(sum(bytes_de[i] for i in das_outras) / 2**20, 1), "paginas_mb": round(_mb_paginas(juntas), 1),
            "so_dela_mb": round(_mb_paginas({c: m & ~alheias.get(c, 0) for c, m in juntas.items()}), 1),
            "ao_menos": any(v["ao_menos"] for v in outras)}]
    return {"quando": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), "variaveis": linhas, "fora": correndo,
            "tocadas_mb": round(_mb_paginas(uma)), "parcial": estado["parou"], "cpu_s": round(time.thread_time() - c0, 1),
            "segundos": round(time.monotonic() - t0, 1)}
