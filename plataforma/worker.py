# worker.py — o processo que faz o trabalho pesado da plataforma.
#
# POR QUE ELE EXISTE
# Até 25/07/2026 o reaquecimento dos caches (APIs, PostgreSQL, planilhas) rodava dentro do
# mesmo processo do servidor web. Como pandas e openpyxl são Python puro, eles seguram o GIL
# quase o tempo todo: enquanto um ciclo rodava, as 16 threads do waitress ficavam famintas.
# Medido: com um rebuild em curso, endpoints que respondem em 2–7 ms passavam de 2.900 ms —
# até 1085x mais lentos. E o ciclo completo (>4 min) é MAIS LONGO que o TTL de 5 min do cache,
# então o servidor vivia reconstruindo: quase todo usuário caía na janela ruim.
#
# A divisão: este processo reconstrói e PUBLICA o resultado no cache_snapshot.json; o app.py
# apenas lê esse arquivo e serve. Nenhum trabalho pesado no caminho de uma requisição.
#
# COMO RODAR (os dois precisam estar de pé)
#   pythonw worker.py     ← este, o que reconstrói
#   pythonw app.py        ← o servidor, porta 5050
# O guardião (ronda_guardian.py) mantém ambos vivos.
#
# ATENÇÃO: os laços de fundo (coleta, fechamento do dia, backfills) rodam AQUI, e só podem existir em um
# processo. Nunca suba dois workers, e nunca rode o app.py com GRIDCO_SOLO=1 ao mesmo tempo que um worker —
# seriam dois laços de cada (até 02/12/2026 o caso que doía era a ronda do WhatsApp, com a mensagem duplicada
# no grupo; ela saiu com o WhatsApp).
import os
import sys
import time
from datetime import datetime


def _alocador_do_sistema(environ=os.environ, plataforma=sys.platform, executar=os.execv) -> None:
    """No Linux, o worker se reinicia (o mesmo processo, pelo exec) com PYTHONMALLOC=malloc, antes do `import app`.

    Auditoria do worker, 02/11/2026, achado 8: o limite de 2 arenas e o `malloc_trim` a cada passada do faxineiro só
    valem para a glibc, e objeto de até 512 B (quase todo ponto de curva) vem do pymalloc, cujos blocos de 1 MiB só
    voltam ao sistema 100% vazios. No PC, em 20/10, ~1,3 GB dos 4,4 GB do worker eram essa sobra. A volta, sem deploy
    de código: GRIDCO_PYMALLOC=1 no ambiente do serviço. Fora do Linux (o PC) nada muda."""
    if not plataforma.startswith("linux") or "PYTHONMALLOC" in environ or environ.get("GRIDCO_PYMALLOC") == "1":
        return
    environ["PYTHONMALLOC"] = "malloc"
    if sys.stdout:
        sys.stdout.flush()
    executar(sys.executable, getattr(sys, "orig_argv", None) or [sys.executable] + sys.argv)


if __name__ == "__main__":
    _alocador_do_sistema()

import app  # noqa: E402 — depois do exec do alocador: o import pesado não roda duas vezes


# Válvula de segurança: o residente do worker cresce ao longo do dia (medido 281 MB -> 4,1 GB
# em 15 min de backfill). Quem cresce já foi medido dentro do worker (11/10 e 20/10/2026, ver
# plataforma/CLAUDE.md, "Teto de memória do worker"): sobretudo o dia de HOJE dos trackers da API PV,
# fora do teto de propósito. Por isso o processo ainda se encerra numa janela silenciosa e o
# guardião o traz de volta em até 5 min. Reiniciar é barato: o estado está todo em disco e o
# snapshot é recarregado no boot. A janela é de madrugada de propósito, longe da ronda (08:25/13:00).
RECICLA_APOS_H = 12
RECICLA_HORA = 3          # só recicla entre 03:00 e 03:59

# A válvula pela memória (02/12/2026). O Raio-X do Nexus nesse dia: o worker de 3,1 GB às 16:20 para 4,5 GB e 0,8 GB no
# swap às 17:13, e 5,1 GB e 1,2 GB às 17:40, com a máquina de 14,9 GB trocando com o disco e o banco (na mesma máquina)
# e o Nexus lentos juntos; a reciclagem das 03h saía por `return`, que espera as threads de fundo (auditoria de 02/11,
# achado 10). Memória própria + swap no TETO_MB ou acima, há pelo menos TETO_NO_AR_MIN_H no ar (o backfill depois de
# subir também enche; sem o mínimo ele se reciclaria em laço), e o worker sai com o código 75 e o serviço o sobe de volta.
# SÓ NA HORA QUIETA (03/12/2026): às 14:20 desse dia a válvula reciclou no meio do expediente, e a subida do worker (o BD
# inteiro baixado do banco e ~35 caches reaquecidos juntos) pôs o disco da máquina em 64% de espera; o banco, na mesma
# máquina, ficou lento, e o Nexus inteiro esperou por ele (o inventário do PCM, a PT, o login) por 6 min. Agora: no
# TETO_MB, só no almoço, de noite e no fim de semana (`_hora_quieta`); no meio do expediente, só no CRITICO_MB, quando
# esperar a hora quieta faria a máquina trocar com o disco de qualquer jeito. GRIDCO_WORKER_TETO_MB=0 desliga.
TETO_MB = int(os.environ.get("GRIDCO_WORKER_TETO_MB", "4500") or 0)
CRITICO_MB = int(os.environ.get("GRIDCO_WORKER_CRITICO_MB", "6500") or 0)
TETO_NO_AR_MIN_H = 2
EXPEDIENTE = ((7, 0), (19, 0))             # segunda a sexta
ALMOCO = ((12, 0), (13, 30))
SAIDA_PARA_RECICLAR = 75


def _memoria_mb(ler=None) -> int:
    """VmRSS + VmSwap deste processo, em MB (0 fora do Linux)."""
    try:
        texto = ler() if ler else open("/proc/self/status", encoding="ascii", errors="replace").read()
    except OSError:
        return 0
    kb = 0
    for linha in texto.splitlines():
        campo, _, resto = linha.partition(":")
        if campo in ("VmRSS", "VmSwap") and resto.split():
            kb += int(resto.split()[0])
    return kb // 1024


def _hora_quieta(agora) -> bool:
    """Fim de semana, fora do expediente (07:00 às 19:00) ou no almoço (12:00 às 13:30)."""
    if agora.weekday() >= 5:
        return True
    hm = (agora.hour, agora.minute)
    return not (EXPEDIENTE[0] <= hm < EXPEDIENTE[1]) or ALMOCO[0] <= hm < ALMOCO[1]


def motivo_para_reciclar(horas: float, agora, memoria_mb: int, teto_mb: int = None, critico_mb: int = None):
    """O porquê de reciclar agora, ou None."""
    teto_mb = TETO_MB if teto_mb is None else teto_mb
    critico_mb = CRITICO_MB if critico_mb is None else critico_mb
    if horas >= RECICLA_APOS_H and agora.hour == RECICLA_HORA:
        return f"no ar há {horas:.0f}h"
    if not teto_mb or horas < TETO_NO_AR_MIN_H:
        return None
    if critico_mb and memoria_mb >= critico_mb:
        return f"memória em {memoria_mb} MB (crítico {critico_mb} MB)"
    if memoria_mb >= teto_mb and _hora_quieta(agora):
        return f"memória em {memoria_mb} MB (teto {teto_mb} MB, hora quieta)"
    return None


def _sair_para_reciclar(motivo: str, sair=os._exit) -> None:
    """Sai já, sem esperar as threads de fundo (o `return` esperava os executores e o processo não saía), com um código
    de falha: o serviço o sobe de volta (Restart=always ou on-failure)."""
    print(f"[worker] {motivo} — encerrando para reciclar memória; o serviço sobe de volta.", flush=True)
    if sys.stderr:
        sys.stderr.flush()
    sair(SAIDA_PARA_RECICLAR)


def main():
    # antes de tudo: o limite de arenas do malloc vale para as que as threads abrirem (só no Linux; app._limita_arenas)
    if app._limita_arenas():
        print("[worker] malloc: no máximo 2 arenas; a memória solta volta ao sistema a cada passada do faxineiro")
    print("[worker] carregando estado do disco...")
    app._carregar_estado_do_disco()

    print("[worker] iniciando os laços de fundo (prewarm, ronda, persistência, backfills)")
    app._iniciar_loops_de_fundo()

    print("[worker] no ar. Publica em:", app._PERSIST_PATH)
    inicio = time.time()
    while True:
        time.sleep(300)
        motivo = motivo_para_reciclar((time.time() - inicio) / 3600, datetime.now(), _memoria_mb())
        if motivo:
            _sair_para_reciclar(motivo)


if __name__ == "__main__":
    _f = app._conferir_fuso()          # o worker roda a ronda e o fechamento do dia: fuso errado
    print(f"[worker] fuso do processo: UTC{_f['fuso_h']:+g}"                 # dispara tudo na hora errada
          + ("" if _f["ok"] else "  <<< " + _f["msg"]), flush=True)
    if os.environ.get("GRIDCO_SOLO", "") == "1":
        print("[worker] GRIDCO_SOLO=1 está ligado: o app.py já faz tudo sozinho. "
              "Subir este worker junto duplicaria os laços de fundo. Saindo.")
        sys.exit(1)
    main()
