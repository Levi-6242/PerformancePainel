# -*- coding: utf-8 -*-
"""O que o alocador do Linux tem vivo, pedaço a pedaço, tenha dono achado ou não (27/12/2026). Só no worker.

O caso: em 27/12 a medida das variáveis (`medida_memoria.paginas_presas`) achou dado vivo em 1.605 dos 3.432 MB do worker, e
1.827 MB ficaram "sem dono". Ela só vê o que se alcança por uma variável; memória de biblioteca em C, área de um objeto que
ninguém alcança e página já vazia caíam todas ali. Aqui se percorre a própria glibc: cada pedaço traz o tamanho no cabeçalho, e
o seguinte diz se ele está em uso. Do que está em uso e a medida das variáveis não viu, o tipo do Python sai do próprio pedaço
(o objeto guarda o endereço do tipo dele).

Só lê, e lê por `/proc/self/mem`: endereço que sumiu no meio devolve erro em vez de derrubar o processo. As outras threads seguem
mexendo na memória; o pedaço que mudou no meio aparece como tamanho impossível, e a leitura recomeça adiante
(`perdidos_mb` conta o que se pulou). Vale com PYTHONMALLOC=malloc e a glibc de 64 bits, que é o servidor.
"""
import ctypes
import os
import re
import sys
import time

import medida_memoria

PAGINA = 4096
ARENA = 64 * 2**20                      # cada pedaço das arenas de thread começa num múltiplo de 64 MB
JANELA = 4 * 2**20                      # lido de uma vez, com as outras threads do Python paradas (1 a 2 ms)
PROVA = 40                              # pedaços seguidos que precisam fazer sentido para se dizer "começa aqui"
_FAIXAS = ((128, "sem tipo, até 128 B"), (1024, "sem tipo, até 1 KB"), (65536, "sem tipo, até 64 KB"))


class _Fim(Exception):
    """Acabou o tempo da medida."""


def _tamanho_ok(s: int, p: int, fim: int) -> bool:
    return s >= 32 and not s & 15 and p + s <= fim


def acha_inicio(ler, ini: int, fim: int, ate: int, prova: int = PROVA):
    """O primeiro endereço de [ini, ate) de onde `prova` pedaços seguidos fazem sentido (ou chegam ao fim). None sem nenhum."""
    p = ini
    while p < min(ate, fim - 32):
        q, k = p, 0
        while k < prova:
            cab = ler(q, 16)
            if cab is None:
                break
            s = int.from_bytes(cab[8:16], "little") & ~7
            if not _tamanho_ok(s, q, fim):
                # as arenas de thread que encheram terminam em pedaços de guarda, menores que o mínimo
                k = prova if k and fim - q <= 64 else k
                break
            q, k = q + s, k + 1
            if q >= fim:
                k = prova
        if k >= prova:
            return p
        p += 16
    return None


def _marca(mapa, ende, n):
    p, fim = ende >> 12, (ende + n - 1) >> 12
    while p <= fim:
        c, i = p >> 8, p & 255
        q = min(fim - p + 1, 256 - i)
        mapa[c] = mapa.get(c, 0) | (((1 << q) - 1) << i)
        p += q


def _mb(mapa) -> float:
    return round(sum(m.bit_count() for m in mapa.values()) * PAGINA / 2**20, 1)


def _tabela_de_dicionario(q, i) -> bool:
    """A tabela de um dicionário: 1 dono, log2 do tamanho, log2 dos índices em bytes e o tipo de chave (0 a 2)."""
    if q[i + 2] != 1:
        return False
    w = q[i + 3]
    log2, bytes2, tipo = w & 255, (w >> 8) & 255, (w >> 16) & 255
    return 3 <= log2 <= 40 and log2 <= bytes2 <= log2 + 3 and tipo <= 2


def percorre(ler, regioes, visto, tipos, cpu_s: float = 90.0, relogio_s: float = 900.0) -> dict:
    """Os pedaços de `regioes` [(início, fim)]. `ler(endereço, n)` devolve os bytes ou None. `visto`: o que a medida das variáveis
    já marcou (um bit a cada 16 bytes, em blocos de 1 MB). `tipos`: {endereço do tipo: nome}."""
    c0, t0 = time.thread_time(), time.monotonic()
    dono, grupos = {}, {}                       # páginas com dado de dono conhecido; por grupo, [pedaços, bytes, páginas]
    n_dono = b_dono = b_livre = n_livre = perdidos = andou = 0
    topos = []                                  # o fim livre de cada região: o malloc_trim não leva o das arenas de thread
    parou = False

    def pausa():
        time.sleep(0.001)
        if time.thread_time() - c0 >= cpu_s or time.monotonic() - t0 >= relogio_s:
            raise _Fim

    try:
        for ini, fim in regioes:
            p = acha_inicio(ler, ini, fim, ini + 8192)
            if p is None:
                perdidos += fim - ini
                continue
            while p < fim:
                n = min(JANELA, fim - p)
                bruto = ler(p, n)
                if bruto is None:
                    perdidos += fim - p
                    break
                q, base, i, total = memoryview(bruto).cast("Q"), p, 0, n >> 3
                tropecou = False
                while True:
                    s = q[i + 1] & ~7
                    if not _tamanho_ok(s, p, fim):
                        tropecou = fim - p > 64
                        break
                    j = i + (s >> 3)
                    if p + s >= fim:                        # o topo: o que ainda não foi dado a ninguém
                        topos.append((p, fim))
                        b_livre, n_livre, p = b_livre + s, n_livre + 1, fim
                        break
                    if j + 8 > total:
                        if i:                               # cortado pela janela: a próxima começa nele
                            break
                        cab = ler(p + s, 16)                # maior que a janela: só falta saber se está em uso
                        if cab is None:
                            tropecou = True
                            break
                        usado = cab[8] & 1
                    else:
                        usado = q[j + 1] & 1
                    if not usado:
                        b_livre, n_livre = b_livre + s, n_livre + 1
                    else:
                        u, achado = p + 16, False
                        for e in (u, u + 16, u + 32) if s >= 64 else (u, u + 16) if s >= 48 else (u,):
                            c = visto.get(e >> 20)
                            if c is not None and c[(e >> 7) & 8191] & (1 << ((e >> 4) & 7)):
                                achado = True
                                break
                        if achado:
                            n_dono, b_dono, mapa = n_dono + 1, b_dono + s, dono
                        else:
                            # o tipo está no 2º campo do objeto: sem o coletor, com ele, e com o dicionário por fora
                            nome = (tipos.get(q[i + 3]) or (tipos.get(q[i + 5]) if s >= 48 else None)
                                    or (tipos.get(q[i + 7]) if s >= 64 else None))
                            if nome is None:
                                nome = ("tabela de dicionário" if s >= 48 and _tabela_de_dicionario(q, i) else
                                        next((f for teto, f in _FAIXAS if s <= teto), "sem tipo, acima de 64 KB"))
                            g = grupos.get(nome)
                            if g is None:
                                g = grupos[nome] = [0, 0, {}]
                            g[0] += 1
                            g[1] += s
                            mapa = g[2]
                        pg = p >> 12
                        if pg == (p + s - 1) >> 12:
                            k, m = pg >> 8, 1 << (pg & 255)
                            velho = mapa.get(k, 0)
                            if not velho & m:
                                mapa[k] = velho | m
                        else:
                            _marca(mapa, p, s)
                    p, i = p + s, j
                    if i + 8 > total:
                        break
                andou += p - base
                pausa()
                if tropecou:
                    novo = acha_inicio(ler, p + 16, fim, p + JANELA)
                    if novo is None:                        # nada faz sentido nos 4 MB seguintes: larga a região
                        perdidos += fim - p
                        break
                    perdidos += novo - p
                    p = novo
                elif fim - p <= 64:
                    break
    except _Fim:
        parou = True
    return {"dono": dono, "grupos": grupos, "n_dono": n_dono, "b_dono": b_dono, "b_livre": b_livre, "n_livre": n_livre,
            "topos": topos, "perdidos": perdidos, "andou": andou, "parcial": parou, "cpu_s": round(time.thread_time() - c0, 1),
            "segundos": round(time.monotonic() - t0, 1)}


def resumo(p: dict, residentes: dict, com_dono: dict | None = None, teto: int = 12, ficaram: dict | None = None) -> dict:
    """O que a tela mostra. `residentes`: as páginas das regiões que ocupam memória ou swap (os mesmos mapas por MB). As páginas
    se dividem em três: com dado de dono conhecido, só com dado sem dono achado, e sem nada vivo. `ficaram` (28/12/2026): as que
    ainda ocupam depois de percorrer e de outra devolução. A vazia que sumiu delas foi solta enquanto a medida lia: vai para
    `solto_lendo_mb` e sai da conta. As `vazias_mb` são, no máximo, as que não voltam: a que outro laço ocupou de novo durante a
    leitura também conta."""
    dono = dict(p["dono"])
    for c, m in (com_dono or {}).items():
        if c in residentes:
            dono[c] = dono.get(c, 0) | m
    uma, mais = {}, {}
    for _n, _b, mapa in p["grupos"].values():
        for c, m in mapa.items():
            u = uma.get(c, 0)
            mais[c] = mais.get(c, 0) | (u & m)
            uma[c] = u | m
    linhas = [{"nome": nome, "pedacos": n, "dado_mb": round(b / 2**20, 1),
               "prende_mb": _mb({c: m & ~mais[c] & ~dono.get(c, 0) for c, m in mapa.items()})}
              for nome, (n, b, mapa) in p["grupos"].items()]
    linhas.sort(key=lambda v: (-v["prende_mb"], -v["dado_mb"]))
    vazias, a_mais = {c: m & ~uma.get(c, 0) & ~dono.get(c, 0) for c, m in residentes.items()}, {}
    if ficaram is not None:
        soltas, topo = {c: m & ~ficaram.get(c, 0) for c, m in vazias.items()}, {}
        vazias = {c: m & ~soltas[c] for c, m in vazias.items()}
        residentes = {c: m & ~soltas[c] for c, m in residentes.items()}
        for a, b in p["topos"]:
            _marca(topo, a, b - a)
        a_mais = {"solto_lendo_mb": _mb(soltas), "vazias_topo_mb": _mb({c: m & topo.get(c, 0) for c, m in vazias.items()})}
    mb = 2**20
    return {"residente_mb": _mb(residentes),
            "com_dono_mb": _mb({c: m & dono.get(c, 0) for c, m in residentes.items()}),
            "sem_dono_mb": _mb({c: m & uma.get(c, 0) & ~dono.get(c, 0) for c, m in residentes.items()}),
            "vazias_mb": _mb(vazias), **a_mais,
            "dado_com_dono_mb": round(p["b_dono"] / mb, 1),
            "dado_sem_dono_mb": round(sum(g[1] for g in p["grupos"].values()) / mb, 1),
            "pedacos_sem_dono": sum(g[0] for g in p["grupos"].values()),
            "grupos": linhas[:teto], "outros_grupos": max(0, len(linhas) - teto),
            "percorrido_mb": round(p["andou"] / mb), "perdidos_mb": round(p["perdidos"] / mb, 1),
            "parcial": p["parcial"], "cpu_s": p["cpu_s"], "segundos": p["segundos"]}


# ── O processo de verdade (Linux) ─────────────────────────────────────────────────────────────────────────────────────
_LINHA_MAPS = re.compile(r"^([0-9a-f]+)-([0-9a-f]+) (\S+) \S+ \S+ (\d+)\s*(.*)$")


def regioes_do_maps(linhas, ler) -> list:
    """[(início, fim)] das arenas da glibc. A principal é o `[heap]`; as de thread começam num múltiplo de 64 MB, com o tamanho em
    uso escrito no 3º campo do cabeçalho. O Linux junta duas vizinhas cheias numa linha só do maps: por isso se olha cada
    múltiplo de 64 MB dentro da linha, e não só o começo dela."""
    faixas, saida = [], []
    for li in linhas:
        m = _LINHA_MAPS.match(li.strip())
        if not m or not m[3].startswith("rw") or m[4] != "0":
            continue
        ini, fim, nome = int(m[1], 16), int(m[2], 16), m[5]
        if nome == "[heap]":
            saida.append((ini, fim))
        elif not nome or nome.startswith("[anon"):
            faixas.append((ini, fim))
    for ini, fim in faixas:
        a = (ini + ARENA - 1) // ARENA * ARENA
        while a < fim:
            cab = ler(a, 32)
            if cab is not None:
                arena, _antes, tam, _prot = (int.from_bytes(cab[k:k + 8], "little") for k in (0, 8, 16, 24))
                raiz = arena // ARENA * ARENA
                if (0x20 <= arena - raiz <= 0x100 and any(x <= raiz < y for x, y in faixas)
                        and tam and not tam & (PAGINA - 1) and tam <= ARENA and a + tam <= fim):
                    saida.append((a, a + tam))
            a += ARENA
    return saida


def _leitor(fd):
    """`ler(endereço, n)` pelo pread com a trava do Python na mão (PyDLL): o os.pread a soltaria, e a janela sairia rasgada."""
    pread = ctypes.PyDLL(None, use_errno=True).pread
    pread.restype, pread.argtypes = ctypes.c_ssize_t, [ctypes.c_int, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_longlong]
    grande = ctypes.create_string_buffer(JANELA)
    pequeno = ctypes.create_string_buffer(64)

    def ler(ende, n):
        buf = pequeno if n <= 64 else grande
        if pread(fd, buf, n, ende) != n:
            return None
        return buf.raw[:n] if n <= 64 else memoryview(buf)[:n].cast("B")
    return ler


def _residentes(regioes) -> dict:
    """{MB: páginas} das regiões que estão na memória ou no swap (`/proc/self/pagemap`, bits 63 e 62)."""
    mapas: dict = {}
    with open("/proc/self/pagemap", "rb", buffering=0) as f:
        for ini, fim in regioes:
            pg, ultima = ini >> 12, (fim + PAGINA - 1) >> 12
            while pg < ultima:
                n = min(32768, ultima - pg)
                f.seek(pg * 8)
                bruto = f.read(n * 8)
                if len(bruto) < 8:
                    break
                for k, v in enumerate(memoryview(bruto).cast("Q")):
                    if v >> 62:
                        a = pg + k
                        mapas[a >> 8] = mapas.get(a >> 8, 0) | (1 << (a & 255))
                pg += len(bruto) // 8
    return mapas


def tipos_do_python() -> dict:
    """{endereço: nome} de todos os tipos do processo."""
    nomes, pilha = {}, [object]
    while pilha:
        t = pilha.pop()
        if id(t) in nomes:
            continue
        mod = getattr(t, "__module__", "")
        nome = getattr(t, "__qualname__", "?")
        nomes[id(t)] = nome if mod == "builtins" else f"{mod}.{nome}"
        try:
            pilha.extend(type.__subclasses__(t))
        except Exception:                               # noqa: BLE001
            continue
    return nomes


def _ocupa_mb() -> float:
    """A memória deste processo agora, com o swap, em MB (0 fora do Linux)."""
    kb = medida_memoria._campos_kb("/proc/self/status")
    return (kb.get("VmRSS", 0) + kb.get("VmSwap", 0)) / 1024


def medir(visto: dict, com_dono: dict, cpu_s: float = 90.0, devolve=None) -> dict | None:
    """A medida no processo. None fora do Linux ou sem o PYTHONMALLOC=malloc (aí o objeto mora no alocador do Python).

    `devolve` (28/12/2026): o malloc_trim do processo, chamado logo ANTES de ler o que ocupa memória e outra vez DEPOIS de
    percorrer. O caso: a medida deu 498 MB de páginas vazias "que não voltaram" às 07:36 de 28/12 e 1.866 às 12:59, mas a última
    devolução tinha sido minutos antes, com os outros laços soltando memória o tempo todo. O que se soltou nesse meio agora sai
    à parte: `solto_antes_mb`, desde a última devolução; `solto_lendo_mb`, enquanto a medida lia. `total_mb` é do instante das
    páginas e sem o `solto_lendo_mb`: menos o `residente_mb`, dá o que mora fora do alocador."""
    if not sys.platform.startswith("linux") or sys.maxsize <= 2**32 or os.environ.get("PYTHONMALLOC") != "malloc":
        return None
    fd = os.open("/proc/self/mem", os.O_RDONLY)
    try:
        ler, antes, total, ficaram = _leitor(fd), 0, 0, None
        if devolve is not None:
            antes = _ocupa_mb()
            devolve()
            total = _ocupa_mb()
        with open("/proc/self/maps", encoding="ascii", errors="replace") as f:
            regioes = regioes_do_maps(f.read().splitlines(), ler)
        # ANTES de percorrer: ler por /proc/self/mem uma página que já voltou ao Linux faz ele mostrá-la como presente (a página de
        # zeros, que não ocupa nada). Na 1ª medida do servidor (27/12, 22:59) deu 4.808 MB vazios num processo de 2.960
        ocupam = _residentes(regioes)
        p = percorre(ler, regioes, visto, tipos_do_python(), cpu_s=cpu_s)
        if devolve is not None:
            devolve()
            ficaram = _residentes(regioes)
        r = dict(resumo(p, ocupam, com_dono, ficaram=ficaram), regioes=len(regioes),
                 regioes_mb=round(sum(b - a for a, b in regioes) / 2**20))
        if devolve is not None:
            r.update(solto_antes_mb=round(antes - total), total_mb=round(total - r["solto_lendo_mb"]))
        return r
    finally:
        os.close(fd)
