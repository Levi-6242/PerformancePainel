# -*- coding: utf-8 -*-
"""A curva de potência de HOJE de cada usina, guardada das voltas que o servidor já faz (27/12/2026).

POR QUE EXISTE. A ficha da usina na Sala de controle abre numa aba com a curva do dia por inversor. Essa curva saía da
fonte (`/api/relatorio/potencia-ativa`): medido em produção em 27/12/2026, a 1ª leitura leva de 9,5 a 22,8 s na API PV, de
5,7 a 14,2 s na 2C e de 19 a 25 s na GreenYellow e na Apolo, e na Athon gasta a cota paga da SunOp. Aba que abre em todo
clique não pode custar isso. Levi, no mesmo dia: "Poderia ter uma tabela que reiniciasse todo dia, já calculando [...], os
dados que chegam". A potência de cada inversor já passa pelo servidor a cada volta do tempo real e era jogada fora: guardar
esse ponto dá a curva do dia de todas as fontes, na hora, sem pedido a mais.

COMO. Um arquivo por usina, com 168 blocos de 5 min (05:00 às 19:00) por inversor. O ponto é da hora da LEITURA, não da
volta; o bloco preenchido fica com o primeiro valor, e o arquivo só é regravado quando entra ponto novo. Virou o dia, começa
de novo no mesmo arquivo: nunca vira histórico (decisão de 08/09/2026, "sem acumulador próprio de histórico").

Puro: sem Flask, sem `app`, sem rede. Só a pasta que quem chama manda. Nada fica na memória entre as voltas (a memória do
worker é o que a API PV disputa): lê o arquivo, junta e grava.
"""
import hashlib
import json
import math
import os
import re
import threading
import time
from datetime import datetime

INI, PASSO, N = 300, 5, 168                    # minuto em que o dia começa, minutos por bloco e quantos blocos
# consumo da noite (o inversor puxa alguns watts da rede) vira 0; abaixo disto é registrador sem valor, não leitura. O
# mesmo tamanho do piso de potência da plataforma (`MACRO_POT_INV_MIN`): ±2 kW não é geração
NEGATIVO_MAX_KW = 2.0
DIAS_GUARDADOS = 7                             # arquivo parado há mais que isto é de usina que saiu do tempo real
ABRE_ESPERAS_S = (0.03, 0.1, 0.3, None)        # o arquivo que não abriu: quanto esperar até tentar de novo (None = desiste)

_BLOCO = {f"{m // 60:02d}:{m % 60:02d}": (m - INI) // PASSO for m in range(INI, INI + PASSO * N)}
_ARQUIVO = re.compile(r"[A-Za-z0-9_-]+\.json(\.tmp)?")
_PAC = re.compile(r'"Pac"\s*:\s*(-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)\s*[,}]')
_travas: dict = {}                             # caminho → trava: a mesma usina não é lida e gravada por duas threads


def _limpo(texto) -> str:
    """O texto que pode ir num nome de arquivo. O que a limpeza mudou (ou cortou) leva um resumo do original no fim: "a b" e
    "a/b" são usinas diferentes."""
    t = str(texto)
    s = re.sub(r"[^A-Za-z0-9_-]", "_", t)[:60]
    return s if s and s == t else f"{s}-{hashlib.sha1(t.encode('utf-8', 'replace')).hexdigest()[:8]}"


def arquivo(fonte, pid, pasta) -> str:
    return os.path.join(pasta, f"{_limpo(fonte)}_{_limpo(pid)}.json")


def _vale(v) -> bool:
    """É uma leitura de potência? Texto, NaN, infinito e registrador sem valor não são (o NaN não passa em comparação)."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and -NEGATIVO_MAX_KW <= v < math.inf


def _kw(v):
    """O kW que entra na curva, com 1 casa, ou None. Falta de leitura nunca vira 0; 0 é leitura."""
    if not _vale(v):
        return None
    return round(float(v), 1) if v > 0 else 0.0


def _hora(quando):
    """"AAAA-MM-DD HH:MM:SS" da leitura, que chega como texto (com espaço ou T, com ou sem segundos) ou datetime."""
    if isinstance(quando, datetime):
        quando = quando.isoformat(" ")
    return quando[:19].replace("T", " ") if isinstance(quando, str) else ""


def _texto(caminho):
    """O conteúdo do arquivo; None quando ele não existe. O que não abre por um instante (o antivírus ou o OneDrive no Windows,
    o processo sem descritor) se tenta de novo e, se seguir assim, sobe: tomado por "não há arquivo", a volta recomeçava a
    curva do zero e gravava por cima da manhã inteira (revisão de 27/12/2026)."""
    for espera in ABRE_ESPERAS_S:
        try:
            with open(caminho, encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError:
            return None
        except OSError:
            if espera is None:
                raise
            time.sleep(espera)


def _abre(caminho, fonte, pid, dia):
    """O arquivo, se é desta usina, deste dia e neste formato; senão None."""
    try:
        d = json.loads(_texto(caminho) or "")
        certo = (d["dia"], d["fonte"], d["pid"], d["ini"], d["passo"], d["n"]) == (dia, str(fonte), str(pid), INI, PASSO, N)
        return d if certo and all("nome" in e and len(e["kw"]) == N for e in d["inv"].values()) else None
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def le(fonte, pid, hoje, *, pasta):
    """A curva de hoje da usina, ou None: ausente, de outro dia, corrompida ou de outra usina. `hoje` = data ou texto. OSError
    quando o arquivo existe e não abre."""
    return _abre(arquivo(fonte, pid, pasta), fonte, pid, str(hoje)[:10])


def soma(fonte, pid, pontos, agora, *, pasta, troca=os.replace, relogio_h=0, refaz=False) -> bool:
    """Põe os pontos da volta na curva de hoje da usina → True se o arquivo mudou.

    `pontos` = [(id do inversor, nome, hora da LEITURA, kW)]; `troca` = a troca atômica (a plataforma manda a
    `_replace_atomico`, que insiste no Windows); `relogio_h` = horas que o registrador da usina está atrás de Brasília, para
    a tela poder somar (o ponto fica na hora crua, a do drill). Leitura de outro dia, fora das 05h às 19h, sem hora ou sem
    valor não entra. No mesmo lote vale a leitura mais antiga do bloco: o dia inteiro lido de uma vez tem de dar a mesma
    curva que as voltas de 5 em 5 min. `refaz` = o valor desta volta troca o do bloco já preenchido (a RenoGrid, que manda o
    dia inteiro a cada volta e corrige o quarto de hora recém-fechado)."""
    dia, novos, nomes = agora.strftime("%Y-%m-%d"), {}, {}
    for inv, nome, quando, kw in pontos:
        t = _hora(quando)
        b, v = _BLOCO.get(t[11:16]) if t[:10] == dia else None, _kw(kw)
        if b is None or v is None:
            continue
        inv = str(inv)
        a = novos.setdefault(inv, {}).get(b)
        if a is None or t < a[0]:
            novos[inv][b] = (t, v)
        if nome:
            nomes[inv] = str(nome)
    if not novos:
        return False
    caminho = arquivo(fonte, pid, pasta)
    with _travas.setdefault(caminho, threading.Lock()):
        d = _abre(caminho, fonte, pid, dia) or {"dia": dia, "fonte": str(fonte), "pid": str(pid), "ini": INI,
                                                "passo": PASSO, "n": N, "lido": None, "inv": {}}
        mudou = False
        for inv, blocos in novos.items():
            e = d["inv"].setdefault(inv, {"nome": inv, "kw": [None] * N})
            for b, (_t, v) in blocos.items():
                if e["kw"][b] is None or (refaz and e["kw"][b] != v):
                    e["kw"][b], mudou = v, True
            if nomes.get(inv, e["nome"]) != e["nome"]:
                e["nome"], mudou = nomes[inv], True
        if not mudou:
            return False
        d["lido"] = agora.strftime("%H:%M")
        d.pop("relogio_h", None)
        if relogio_h:
            d["relogio_h"] = relogio_h
        if not os.path.isdir(pasta):
            os.makedirs(pasta, exist_ok=True)
        with open(caminho + ".tmp", "w", encoding="utf-8") as f:
            f.write(json.dumps(d, ensure_ascii=False, separators=(",", ":")))
        troca(caminho + ".tmp", caminho)
    return True


def faxina(agora, *, pasta, dias=DIAS_GUARDADOS) -> int:
    """Apaga os arquivos da curva parados há mais de `dias` (a usina que saiu do tempo real) → quantos."""
    n, limite = 0, agora.timestamp() - dias * 86400
    try:
        with os.scandir(pasta) as itens:
            velhos = [i.path for i in itens if _ARQUIVO.fullmatch(i.name) and i.stat().st_mtime < limite]
    except OSError:                            # a pasta ainda não existe
        return 0
    for caminho in velhos:
        try:
            os.remove(caminho)
            n += 1
        except OSError:                        # outro processo já apagou, ou o Windows segura: fica para a próxima
            pass
    return n


class Coletor:
    """Os pontos do dia tirados do day_inverter ENQUANTO a leitura passa (`pv_trecho.le(..., ve=coletor.ve)`).

    A tabela da API PV fica com no máximo dois registros por inversor, mas a leitura traz uns 15 min deles, de minuto em
    minuto (e o dia inteiro, uma vez por hora): é ali que a curva se completa sozinha depois de um reinício ou de um tempo
    com a API fora. Guardar os registros para olhar depois custaria uns 15 MB por usina (5,8 KB cada, um por inversor e
    bloco), com 8 usinas ao mesmo tempo: aqui fica só um número por inversor e bloco, o da leitura mais antiga.

    `curva` = a que o arquivo já tem (`le`). Bloco preenchido não muda, então o registro dele nem é aberto: é o que deixa
    barata a leitura do dia inteiro, de uns 12 mil registros por usina, quase todos de blocos já guardados."""

    def __init__(self, dia, curva=None):
        self.dia, self.falhas, self._de = dia, 0, {}
        self._tem = {int(i) if i.isdecimal() else i: e["kw"] for i, e in (curva["inv"] if curva else {}).items()}

    def ve(self, rec, ts):
        """Um registro do inversor, com a hora dele. Nunca levanta: a leitura da tabela não pode cair por causa da curva."""
        try:
            b = _BLOCO.get(ts[11:16])
            if b is None or ts[:10] != self.dia:
                return
            inv = rec["idefinversor"]
            tem = self._tem.get(inv)
            if tem is not None and tem[b] is not None:
                return
            k = (inv, b)
            a = self._de.get(k)
            if a is not None and a[0] <= ts:
                return
            cj = rec.get("conteudojson")
            if isinstance(cj, str):            # o conteúdo vem como texto ou como objeto: do texto, só o que interessa
                i = cj.find('"Pac"')           # achar antes custa bem menos que a expressão varrer o registro
                m = _PAC.match(cj, i) if i >= 0 else None
                v = float(m.group(1)) if m else None
            else:
                v = (cj or {}).get("Pac")
            if _vale(v):                       # o arredondamento fica para os que sobram (`pontos`): 1 em cada 5
                self._de[k] = (ts, v)
        except Exception:                      # noqa: BLE001 — registro torto é um buraco, e a conta fica em `falhas`
            self.falhas += 1

    def pontos(self) -> list:
        """[(id do inversor, hora da leitura, kW)]."""
        return [(inv, ts, _kw(v)) for (inv, _b), (ts, v) in self._de.items()]
