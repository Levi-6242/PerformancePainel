# -*- coding: utf-8 -*-
"""Falhas de strings e trackers — monta o pacote da aba "Falhas" do Diagnóstico de performance (24/09/2026).

É o código do estudo de 24/09 ("Falhas de strings e trackers, com a perda em kWh"), trazido para a plataforma para
o estudo e a aba usarem a MESMA conta. O worker chama `montar()` e grava o pacote; a tela só lê.

Entradas (o chamador entrega; aqui nada vai à rede):
- quedas de string gravadas (`perdas_strings.json`) e, onde houver, a régua nova sobre a curva (`falhas_strings.json`,
  de 24/09 em diante) — por usina-dia, a régua nova vence;
- curva do 2C (API PV pelo app._2c_hist_api; até 03/10/2026, o 2C_historico do e-mail) com a régua nova para todos os dias;
- episódios de tracker (`trk_eventos.json`) e o book de paradas (crônicos);
- cadastro: Equipamentos (pelo `app._equipamentos_df`, com a estrutura do Nexus no lugar da aba, desde 20/10/2026) e
  Info Geral (kWp, strings ativas, cliente), BD_Trackers (tracker → inversor);
- travas de string (ufv_state), o de-para de inversor da API PV e a geração diária do mês (o juiz do kWh/kWp).

Réguas (pedidos do Levi, 24/09):
- strings: 06–18h, 2 h SEGUIDAS sem corrente (ver falhas.py); trancada não entra; episódio que atravessa o dia
  continua se a string amanhece zerada; sem notícia depois, segue EM ABERTO — "teremos mais informação no outro dia";
- trackers: a régua de parado da plataforma; parado que vira severo/médio/leve sai da visão; "parado" no alvo o
  episódio todo (desvio < 2°) não é falha — menos em dia com a maioria da frota parada, em que o desvio (medido contra a
  mediana da frota) não tem referência; dia que o registro não classificou não fecha nada (28/09);
- perda: kWp do equipamento × kWh/kWp real do dia × fração da energia do dia no episódio (strings, pela altura do
  sol) ou das horas solares (trackers, × 1 − cos do desvio de pico).
"""
import hashlib
import itertools
import json
import math
import os
import re
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from datas import ler_data

import falhas as _regua

YIELD_PADRAO = 4.5            # kWh/kWp de usina plena (o piso da disponibilidade.py) — só quando falta a geração
FATOR_TRK_PADRAO = 0.25       # perda de tracker sem ângulo conhecido
# OS DESVIOS DO GRÁFICO (Levi, 09/12/2026, as Ocorrências por dia em cards): o dia que a régua do gráfico NÃO deu como
# parado, com ocorrência (congelou e retomou), é desvio — "ele parou por 1-2 horas e voltou. Já se classifica como desvio,
# e aí a gente só vai para desvio severo". Uma linha por ocorrência do dia, em lista (são milhares no mês):
DESVIOS_COLS = ("fonte", "plant_id", "usina", "tracker", "inversor", "dia", "ini", "fim", "horas", "kwh", "desvio", "grau",
                "pulos", "classe_dia",
                # a classe ÚNICA do tracker-dia (CLASSE_ORDEM, 19/12/2026): o desvio de um dia que é "parado" (a parada
                # que vinha, ou outra ocorrência do mesmo dia) é sub-evento da parada e não conta no atraso severo
                "classe")
# a "volta" seguida de nova parada em até isto é o tracker parado que PULOU DE ÂNGULO, não curso (Levi, 09/12/2026:
# "ele inverte o ângulo e continua parado. E aí você diz que ele voltou e depois que ele parou de novo"). Na curva do
# banco próprio, de 01 a 08/12/2026: 283 de 291 dessas voltas eram o tracker parado em outro ângulo.
PULO_MAX_MIN = 20
# O DESVIO LONGO é parado (Levi, 10/12/2026: "Se ele continuou como parado muda para parado"): congelou 4 h ou mais e
# não retomou até o fim da janela (18:00; hoje, até agora). O gráfico o dava como severo e os cards, em desvio.
DESVIO_LONGO_MIN = 240
# frota parada junto (28/09/2026, Levi: "as ocorrências de trackers parados em aberto hoje batem com o tempo real?" — 359
# de 738). O desvio do registro é medido contra a MEDIANA DA FROTA; com metade ou mais dela parada, a mediana é a própria
# frota parada e o desvio dá ~0 — Brodowski 52 de 52 a 0,6° desde 24/09, Guatambu 4, Primavera 1 e 2, Santa Bárbara I.
# Das 1.692 paradas descartadas como "no alvo" em setembro, 1.671 eram de dia assim. Metade é onde a mediana quebra.
FRAC_FROTA_PARADA = 0.5
JAN_INI, JAN_FIM = 6 * 60, 18 * 60
STR_MIN_MIN = 120             # "mais que 2 horas" seguidas (a curva já vem assim da régua nova; nas quedas gravadas é aqui)
DESPERTAR = 7 * 60 + 30       # caiu até 07:30 = amanheceu zerada (a régua do "zerada desde" da plataforma)
# volta falsa da manhã (27/09/2026): SMP100 5.2 ST15 lia um pouco de corrente com pouca luz e a régua das quedas contava
# como volta — a OS 13297 (09/09 → 21/09, MPPT em curto) virou 11 episódios de ~10h às ~8h do dia seguinte. Volta antes
# das 9h que morre de novo antes do meio-dia, viva no máximo 2h30, é o mesmo episódio.
MANHA_VOLTA_ATE = 9 * 60
MANHA_MORRE_ATE = 12 * 60
MANHA_VIVA_MAX = 150
# e a que pisca: no dado real a ST15 voltou 50 min (08:20–09:10) e 20 min (09:40–10:00) antes de morrer de vez às 10:00 —
# volta de até 1 h que morre de novo no mesmo dia também é o mesmo episódio, a qualquer hora. Até 28/09 valia só até o
# meio-dia: a MTS100 3.7 ST11 passou o 23/09 inteiro sem uma leitura acima de 0,5 A na curva, e as quedas gravadas
# "voltavam" 30 min às 12:40 e às 14:30 — o episódio fechava às 12:40 e outro abria às 15:00. Só junta episódio que JÁ
# tem 2 h seguidas: somar pedaços curtos seria a régua que o Levi recusou ("2 h SEGUIDAS", 24/09).
PISCA_VIVA_MAX = 60
# volta só com prova (28/09/2026, Levi: "as strings 3 e 4 não voltaram e caíram de novo dia 25, estiveram sempre sem
# corrente nesse dia!"). A queda do dia seguinte que começa depois das 07:30 fechava o episódio como "voltou de
# madrugada" — e começava tarde porque a PRODUÇÃO começou tarde (MAB100 25/09, 08:30, dia fechado) ou a 1ª leitura
# chegou tarde. Em setembro, 262 voltas "sem hora" seguidas de queda nova no mesmo dia. Continua o mesmo episódio a
# string morta desde a hora em que o inversor começou a gerar (tolerância de 20 min) ou, sem essa hora (quedas gravadas
# e curvas de antes de 27/09), a que caiu até as 10:30 — antes disso não há prova de que ela gerou.
MORTA_DESDE_PRODUCAO = 20
MANHA_SEM_HORA_ATE = 10 * 60 + 30
FLAG_MANHA = "volta curta ignorada (morreu de novo no mesmo dia)"
# sombra (29/09/2026, falhas.avaliar_dia): o trecho que entrou em rampa e terminou o dia morto vira falha se a string
# amanhece morta no dia registrado seguinte — sombra de verdade não atravessa a noite. Na 1ª versão da régua (só o
# relógio) MTS100 3.7 ST11 a ST13 (22/09) e SMP100 6.1 (18/09) passavam por sombra e só esta volta os salvava; eram
# buraco de dado, e a rampa já os deixa nas mortas. Fica como rede.
FLAG_DEVAGAR = "começou devagar (a queda levou 40 min ou mais)"
FONTE_VARRE_TUDO = {"sunop", "axis", "owen"}
# Queda gravada da API PV DEPOIS do fim do dia não vale (29/09/2026, Levi, com print da Rodrigues 2.1: "As strings
# citadas estão trancadas, veja se ocorre com mais usinas da Thopen e resolva"). Não era trava: o motor de ocorrências
# avalia o dia passado da API PV pela POTÊNCIA por string da PV Plataforma (trygenerate), não pela corrente, e é ele que
# grava o dia que a plataforma não viu (_perdas_str_backfill, depois da meia-noite). Na corrente da API PV do mesmo dia
# (custom_query v2), essa potência errava a string: Rodrigues 2.1, 10/09, Ipv13/16/17/18/21/22/23 "zeradas" o dia todo
# nos 8 inversores, gerando 9 a 14 A ao meio-dia; Ouro Branco, 15/09, 432 strings acusadas e nenhuma morta; Sorocaba e
# Guatambu 4, Ipv29 a Ipv32 num inversor de 28 entradas. Das 1.151 quedas gravadas da API PV na aba em 29/09 (107 MWh),
# ~95% eram string gerando. A gravada NO dia (corrente de hoje) segue valendo onde a usina-dia não tem a régua sobre a
# curva — e o backfill da curva da API PV (app._falhas_backfill_pv) dá a curva a quem ficou sem.
FONTE_POTENCIA_DEPOIS_DO_DIA = {"pv"}
# O dia que o backfill da API PV registrou não prova nem desmente entrada vazia (29/09/2026, 14h): a curva de dia
# passado pelo custom_query nem traz a entrada fantasma (Sorocaba Ipv29-32 num inversor de 28 entradas), e o dia
# passava por "dia de curva em que ela gerou" — no servidor, as entradas vazias caíram de 656 para 377 em uma hora e
# 279 fantasmas viraram falha com dias estimados (+70 MWh). Fica fora dos dias E das vivas da prova: só os dias, e uma
# string real que gerava nos dias do backfill e morreu no dia ao vivo levaria as vivas cheias de lá e passaria por vazia.
FONTE_BACKFILL_FORA_DA_VAZIA = {"pv"}
# Fontes cujo registro do dia ao vivo diz quantas entradas cada inversor manda (`entradas`, da curva da API PV — ver
# app.PV_ENTRADA_MIN_FRAC): string de número acima disso é entrada que o inversor não tem (Fazenda Limão, 01/10/2026).
FONTE_ENTRADAS_DO_REGISTRO = {"pv"}
# OS de string sem quantidade (Dashboard Thopen, 08/10/2026): outubro foi aberto antes de o OS Creator escrever a linha
# "Strings sem corrente: N (...)", e o Levi decidiu "adapte todas desse mês, do nosso lado, sem tocar no Fracttal" — a
# OS com evento até esta data, sem a linha e sem string citada, leva as strings que a régua viu no inversor no dia do
# evento ("estimado"). Depois dela, a OS que não escreve fica sem número ("sem_quantidade"): nunca 0.
OS_STRING_ESTIMA_ATE = "2026-10-31"
# O prefixo do código do ativo diz o cliente da OS. A Ipixuna é IPX100 na Thopen e "2C-IPX100" na 2C (o cadastro chama
# a da 2C de 2CIPX100): pelo código solto, a OS da 2C cairia na usina da Thopen e no dashboard do cliente errado.
PREFIXO_CLIENTE = {"THPN": "thopen", "2C": "2c", "GY": "greenyellow"}
# A String Box é a MESMA usina da API PV, com o mesmo plant_id: a régua a guarda na chave "pvsb" só para um registro não
# apagar o outro (27/09/2026). Para dizer de que SISTEMA é o plant_id — a fonte do tracker e a linha da `cobertura` —, as
# duas são a API PV (revisão adversarial de 11/10/2026: Brodowski 297378, Mandaguaçu, Fernandópolis, Santo Antônio da
# Platina e Sarandi saíam em duas linhas na cobertura, a da String Box com 0 dia de trackers e a da API PV com 0 de strings).
FONTE_SISTEMA = {"pvsb": "pv"}
# fontes que gravam no registro de trackers (trk_eventos.json, um store só para todas, chaveado pelo plant_id). A
# GreenYellow e a Apolo (scadaGridco) desde 14/12/2026 (`app._sg_trk_registra`): sem elas aqui a fonte gravada era
# ignorada e o id em texto ("macaiba") caía na regra do formato e saía "Athon"
FONTES_TRK = ("pv", "pg", "sunop", "axis", "owen", "greenyellow", "apolo")


# ── A RÉGUA DAS OCORRÊNCIAS (auditoria de 18-19/12/2026, Levi: "garantir que a gente tenha ocorrências confiáveis e que
# possam ser validadas"). Uma decisão por ocorrência, tomada aqui e publicada no pacote; tela, sino e relatório só leem.
# A régua de antes fica atrás de REGUA_OCORR_ANTIGA: o worker roda as duas sobre o mesmo registro e publica o diff (modo
# sombra, `sombra()`), e a variável de ambiente FALHAS_REGUA_OCORR=antiga volta atrás sem deploy.
REGUA_OCORR = "2026-12-19"
REGUA_OCORR_ANTIGA = "antiga"
# o ESTADO de cada queda de string (`estado`, no episódio):
# - em_aberto: terminou o último dia lido sem corrente, e não há leitura do inversor depois que diga outra coisa;
# - voltou: com prova. `voltou_tipo` diz qual: leitura (a hora em que a régua a leu viva de novo), sem_hora (amanheceu
#   viva no dia seguinte: voltou antes do sol desse dia, hora não lida) ou entre_leituras (o inversor ficou dias fora
#   do registro e reapareceu com ela viva: `voltou_entre` = [último dia sem corrente, 1º dia viva]);
# - a_confirmar: a volta sem hora cairia no dia de HOJE, que ainda não fechou;
# - sem_noticia: o inversor não aparece no registro desde `sem_noticia_desde`, com dia fechado no meio.
# Caso que a criou: em 19/12/2026 a Sala mostrava "em aberto" 284 quedas que já tinham fim e "encerrada" 148 sem
# notícia; 813 das 1.752 voltas de dezembro levavam o nascer do sol como hora, em negrito.
FOLGA_LEITURA_MIN = 60     # depois das 2 h de sol, o tempo de a volta do worker (30 min) ler e publicar o inversor
EST_ABERTO, EST_VOLTOU, EST_CONFIRMAR, EST_SEM_NOTICIA = "em_aberto", "voltou", "a_confirmar", "sem_noticia"
EST_SEM_COM = "sem_comunicacao"   # só tracker: a parada em aberto que ficou muda (ver `sem_com_desde`)
# A CLASSE DO TRACKER-DIA É UMA SÓ (Levi, 18/12/2026: "tracker parado e atraso severo são dois KPIs, um não entra no
# outro"). Em 18/12 eram 720 tracker-dias nas duas colunas dos cards: a linha da parada fechada no dia virava "atraso
# severo" na tela (que reclassificava por conta própria) enquanto a Lista e o sino diziam "parou"; e o dia em que a parada
# terminava aparecia como parado (a linha) e como severo (o desvio do mesmo dia). Precedência: sem comunicação (o dia
# mudo não entra em mais nada), parado, severo, médio, sem referência. O worker publica `trackers.dia_classe`.
CLASSE_ORDEM = {"sem_comunicacao": 0, "parado": 1, "severo": 2, "medio": 3, "sem_ref": 4}
VOLTA_DE_MANHA_ATE = 9 * 60      # a parada lida até as 09:00 é a que vinha da véspera (a regra de sempre da continuação)
VOLTA_LIDA_ATE = 17 * 60         # o retorno lido depois das 17:00 não prova volta: o sol já não move o tracker
VOLTA_LIDA, VOLTA_SEM_HORA, VOLTA_ENTRE = "leitura", "sem_hora", "entre_leituras"


def regua_ocorr_em_vigor():
    return REGUA_OCORR_ANTIGA if os.environ.get("FALHAS_REGUA_OCORR", "").strip().lower() == "antiga" else REGUA_OCORR


def sombra(novo, antigo, exemplos=25):
    """MODO SOMBRA: as duas réguas das ocorrências sobre o MESMO registro, na mesma volta → o que mudou, por motivo, com
    exemplos. É a prova de cada mudança de régua com o dado de produção (o precedente é o `/api/trk/regua/diff`): quem
    lê confere se as 191 "voltou de madrugada" de hoje viraram a_confirmar, se nenhum tracker-dia ficou em duas classes
    e quanto mudou a perda, antes de confiar no número novo. `novo` e `antigo` = dois pacotes do `montar`."""
    def ks(e):
        return (e["fonte"], str(e["plant_id"]), e["inversor"], str(e["string"]), e["d0"])

    def kt(r):
        return (str(r["plant_id"]), str(r["tracker"]), r["inicio"])

    def soma(xs, campo):
        return round(sum(x.get(campo) or 0 for x in xs), 1)

    ns, as_ = novo["strings"]["episodios"], antigo["strings"]["episodios"]
    ia = {ks(e): e for e in as_}
    trans, ex = Counter(), defaultdict(list)
    for e in ns:
        a = ia.get(ks(e))
        if a is None:
            m = "queda só na régua nova (a antiga juntava ou partia diferente)"
        else:
            de = "voltou" if a.get("fim") else "em aberto"
            hora = " (hora inventada: o nascer do sol)" if a.get("fim") and a.get("fim_motivo") != "voltou" else ""
            m = f"{de}{hora} → {e['estado']}" + (f" ({e['voltou_tipo']})" if e.get("voltou_tipo") else "")
        trans[m] += 1
        if len(ex[m]) < exemplos:
            ex[m].append({"usina": e["usina"], "inversor": e["inversor"], "string": e["string"], "inicio": e["inicio"],
                          "fim_antes": (a or {}).get("fim"), "fim_agora": e.get("fim"), "plant_id": str(e["plant_id"])})
    so_antiga = [e for e in as_ if ks(e) not in {ks(x) for x in ns}]
    nt, at = novo["trackers"]["rows"], antigo["trackers"]["rows"]
    cols = list(DESVIOS_COLS)
    i_g, i_c = cols.index("grau"), cols.index("classe")

    def dias_parado(rows):
        return {(str(r["plant_id"]), str(r["tracker"]), d[0]) for r in rows for d in r.get("dias") or []}

    def dias_fim(rows):          # o dia do fim sem hora também aparecia como parado na linha (ia "até" ele)
        return {(str(r["plant_id"]), str(r["tracker"]), r["fim"][:10]) for r in rows if r.get("fim")}

    def dias_severo(p, so_classe):
        return {(d[1], d[3], d[5]) for d in p["trackers"].get("desvios") or []
                if d[i_g] == "severo" and (not so_classe or d[i_c] == "severo")}

    pn, pa = dias_parado(nt), dias_parado(at)
    sn, sa = dias_severo(novo, True), dias_severo(antigo, False)
    partidas = Counter(f for r in at for f in r.get("flags") or [] if "parou de novo" in f or f.startswith("saiu:"))
    return {"gerado_em": novo.get("gerado_em"), "periodo": novo.get("periodo"),
            "regua_nova": novo.get("regua_ocorr"), "regua_antiga": antigo.get("regua_ocorr"),
            "strings": {"quedas": {"nova": len(ns), "antiga": len(as_)},
                        "estados_nova": novo["strings"].get("estados"),
                        "perda_kwh": {"nova": soma(ns, "perda_kwh"), "antiga": soma(as_, "perda_kwh")},
                        "mudancas": dict(trans.most_common()), "exemplos": dict(ex),
                        "so_na_antiga": len(so_antiga)},
            "trackers": {"linhas": {"nova": len(nt), "antiga": len(at)},
                         "estados_nova": novo["trackers"].get("estados"),
                         "perda_kwh": {"nova": soma(nt, "perda_kwh"), "antiga": soma(at, "perda_kwh")},
                         "horas": {"nova": soma(nt, "h_sol"), "antiga": soma(at, "h_sol")},
                         "tracker_dias_parado": {"nova": len(pn), "antiga": len(pa), "so_na_nova": len(pn - pa),
                                                 "so_na_antiga": len(pa - pn)},
                         "tracker_dias_severo": {"nova": len(sn), "antiga": len(sa)},
                         # o que a exclusividade resolve: o mesmo tracker-dia como parado e como atraso severo
                         "nas_duas_classes": {"nova": len(pn & sn), "antiga": len((pa | dias_fim(at)) & sa)},
                         "linhas_partidas_na_antiga": sum(v for k, v in partidas.items() if "parou de novo" in k),
                         "fechadas_por_saiu_na_antiga": sum(v for k, v in partidas.items() if k.startswith("saiu:")),
                         "classes_dia_nova": novo["trackers"].get("classes_dia")}}


def _fim_do_dia(dia):
    """Epoch da meia-noite que fecha DIA, em Brasília (o servidor roda em UTC)."""
    d = ler_data(dia, "%Y-%m-%d") + timedelta(days=1)
    try:
        from zoneinfo import ZoneInfo
        return d.replace(tzinfo=ZoneInfo("America/Sao_Paulo")).timestamp()
    except Exception:                  # noqa: BLE001 — sem base de fusos, vale a hora do processo
        return d.timestamp()
FONTE_ROT = {"pv": "API PV", "pvsb": "API PV · String Box", "pg": "Banco", "sunop": "Athon", "axis": "Axis", "owen": "2C",
             "solaredge": "RenoGrid", "greenyellow": "GreenYellow", "salenergia": "Sal Energia",
             "apolo": "Apolo"}
_CACHE_2C = {}                # dia fechado → (marca das travas, [(cod, usina, strings sem corrente)])
_CACHE_2C_ARQ = {"path": None}  # de qual arquivo (app._FALHAS_2C_PATH) o _CACHE_2C foi carregado
CACHE_2C_DIAS = 70              # o mês e o anterior (remontado até o dia 2), com folga
# Quando as travas da 2C mudam, os dias fechados guardados ficam com a marca antiga. Refazer TODOS numa volta só segurava
# o pacote do mês por horas (17/11/2026: parado das 14:32 até a madrugada, com a API PV lenta). A volta refaz estes
# poucos e usa o achado de antes nos outros; em algumas voltas o mês está em dia, e o pacote sai em todas.
DIAS_2C_REFEITOS_POR_VOLTA = 3


def _marca_trancadas(tranc) -> str:
    """Marca das travas que vale entre processos: o hash() de um frozenset muda a cada processo (PYTHONHASHSEED)."""
    return hashlib.sha1("\n".join(sorted(map(str, tranc))).encode("utf-8")).hexdigest()


def _cache_2c_carrega(app):
    """O achado dos dias fechados da 2C sai do disco (04/10/2026). Desde que o e-mail saiu do código, o dia passado da 2C
    é ~25 consultas da cota histórica da API PV (1 por planta, 20 só da Tupi Paulista) e o cache vivia na memória do
    worker: cada reinício — cada deploy — pediria o mês inteiro de novo (no fim do mês, ~750, contra 800 por dia)."""
    path = getattr(app, "_FALHAS_2C_PATH", None)
    if not path or _CACHE_2C_ARQ["path"] == path:
        return
    _CACHE_2C_ARQ["path"] = path
    try:
        with open(path, encoding="utf-8") as f:
            disco = json.load(f) or {}
    except Exception:                  # noqa: BLE001 — sem arquivo: o normal na primeira vez
        disco = {}
    _CACHE_2C.clear()
    for dia, ent in disco.items():
        try:
            marca, lst = ent
            _CACHE_2C[dia] = (marca, [tuple(x) for x in lst])
        except (TypeError, ValueError):
            continue


def _cache_2c_grava(app, log=print):
    path = getattr(app, "_FALHAS_2C_PATH", None)
    if not path:
        return
    for dia in sorted(_CACHE_2C)[:-CACHE_2C_DIAS]:
        _CACHE_2C.pop(dia, None)
    try:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({d: [m, lst] for d, (m, lst) in _CACHE_2C.items()}, f, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception as e:             # noqa: BLE001 — sem gravar, o dia volta a ser pedido no próximo reinício
        log(f"[falhas] 2C: não gravei o achado dos dias fechados ({type(e).__name__}: {e})")


def _hm(s):
    try:
        h, m = str(s).split(":")[:2]
        return int(h) * 60 + int(m)
    except Exception:
        return None


def _fmt(m):
    return f"{m // 60:02d}:{m % 60:02d}"


def _prox(dia, n=1):
    return (ler_data(dia, "%Y-%m-%d") + timedelta(days=n)).strftime("%Y-%m-%d")


def _dias_entre(a, z):
    while a <= z:
        yield a
        a = _prox(a)


def _reparte(valores, casas):
    """Arredonda as parcelas de um total para que a soma delas seja o total arredondado: cada parcela é a diferença entre
    as somas acumuladas arredondadas. Cada uma fica a menos de uma casa da conta exata, e o drill diário dos trackers
    (20/10/2026) fecha com a linha — sem os 0,1 kWh que sobrariam arredondando dia a dia. Os valores vêm na ordem em que
    o total foi somado, então a última soma acumulada é o próprio total."""
    out, acc, ant = [], 0.0, 0.0
    for v in valores:
        acc += v
        cur = round(acc, casas)
        out.append(round(cur - ant, casas))
        ant = cur
    return out


def chave_str(fonte, pid, inversor, string, dia):
    """A ocorrência de string que o analista desconsidera: fonte, usina, inversor, string e o DIA em que saiu. O dia, não
    a hora: o backfill refaz o dia e a hora da saída pode andar alguns minutos (07:10 → 07:20) sem ser outra ocorrência."""
    return f"{fonte}|{pid}|{inversor}|{string}|{dia}"


def chave_trk(fonte, pid, tracker, dia):
    return f"{fonte}|{pid}|{tracker}|{dia}"


def fonte_pelo_id(pid) -> str:
    """A fonte do cadastro de tracker pelo FORMATO do plant_id — a regra única até 11/10/2026: dígitos com até 5 casas =
    Banco, mais = API PV; até 3 letras = 2C, mais = SunOp.

    Errava a API PV de 5 dígitos (Indaiatuba 1 é o 21480; ver `montar`, "a fonte de cada cadastro de tracker"), e por
    isso a fonte das linhas sai do cadastro. Fica para duas coisas: a CHAVE da ocorrência de tracker (`chave_trk`) —
    o que o analista desconsidera e a tela devolve, gravado com esta regra desde 30/09 ("pg|21480|..."); mudar a chave
    junto com a fonte devolveria à aba as ocorrências que ele já tirou — e o último recurso, sem prova nenhuma."""
    pid = str(pid)
    if pid.isdigit():
        return "pv" if len(pid) > 5 else "pg"
    return "owen" if len(pid) <= 3 else "sunop"


def _nrm_semcom(s):
    import unicodedata
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\s*\(\d+\)\s*$", "", s.strip())           # "Barretos 1 (83)": o id da API que o registro carrega
    return re.sub(r"\s+", " ", s).strip()


def chave_semcom(usina, tracker):
    """Chave do tracker na marca de sem comunicação das rondas (trackers_parados_hist.jsonl, app._falhas_trk_semcom_hist):
    a usina como a ronda escreve e o rótulo do tracker, sem acento, caixa e o "(id)" da API."""
    return f"{_nrm_semcom(usina)}|{_nrm_semcom(tracker)}"


def cadastro_da_aba(df, nrm):
    """(CAD_INV, CAD_UFV, CLIENTE_DE, CAD_INV_DISP) da aba Equipamentos (o DataFrame do `app._equipamentos_df`), pelo
    NOME DE EXIBIÇÃO, que é o que os stores guardam. A conta é a de 24/09, sem mudança: só saiu do `montar` para a prova
    de 20/10/2026 (a aba lida direto e pelo `_equipamentos_df`, valor a valor, com a visão do Nexus vazia)."""
    import pandas as pd
    CAD_INV, CAD_UFV, CLIENTE_DE, CAD_INV_DISP = {}, {}, {}, {}
    for _, r in df.iterrows():
        us, eq = r.get("Usina"), r.get("Equipamento")
        if pd.isna(us) or pd.isna(eq):
            continue
        usn, eqs = nrm(us), str(eq).strip()
        pot = r.get("Potência (kWp)")
        pot = float(pot) if pd.notna(pot) else None
        if pd.notna(r.get("Cliente")):
            CLIENTE_DE.setdefault(usn, str(r["Cliente"]).strip())
        if eqs.upper() == "UFV":
            CAD_UFV[usn] = {"kwp": pot, "n_inv": int(r["N de Inversores"]) if pd.notna(r.get("N de Inversores")) else None}
        elif eqs.lower().startswith("inversor"):
            sa = r.get("Strings Ativas")
            CAD_INV[(usn, nrm(eqs))] = {"kwp": pot, "strings": int(round(float(sa))) if pd.notna(sa) else None,
                                        "sup": str(r.get("Equipamento Supervisório") or "").strip()}
            CAD_INV_DISP[(usn, eqs)] = CAD_INV[(usn, nrm(eqs))]
    return CAD_INV, CAD_UFV, CLIENTE_DE, CAD_INV_DISP


def montar(app, sol, ini, fim, *, geracao, pv_dev=None, mortas_curva=None, str_store=None, trk_store=None,
           book=None, hist_2c=None, agora=None, abertos_antes=None, desconsideradas=None, trk_semcom=None, log=print,
           os_string=None, regua_ocorr=None):
    """Pacote {periodo, gerado_em, strings, trackers, regua} de [ini, fim] (AAAA-MM-DD, fim incluso).
    hist_2c(dia) → {"strings": {cod: {inv: {string: serie}}}} (padrão: app._2c_hist_api, a API PV com as chaves do
    antigo acervo do e-mail — o e-mail da 2C saiu do código em 03/10/2026).
    desconsideradas = {"strings": {chave_str}, "trackers": {chave_trk}}: ocorrência que o analista tirou da conta
    (Levi, 30/09/2026 — strings da MAB200 que caíram com os trackers parados): sai dos episódios, da visão por inversor
    × dia e dos totais, e vai para `desconsideradas`, para a tela poder devolver.
    trk_semcom = {dia: {chave_semcom(usina, tracker)}}: tracker sem comunicação pela ronda, para o dia cujo registro
    ainda não traz a marca `sem_comunicacao` (antes de 01/10/2026).
    os_string = [OS de recomposição de string] do índice da Disponibilidade (app._falhas_os_string), para a aba
    `strings_os` do Dashboard Thopen; None = índice ainda não publicado, e o pacote sai sem a chave (não é "0 OS").
    regua_ocorr = REGUA_OCORR (padrão) ou REGUA_OCORR_ANTIGA: a régua das ocorrências de antes de 19/12/2026, que fica
    à mão para o modo sombra (as duas sobre o mesmo registro, com o diff) e para voltar atrás sem deploy."""
    regua_ocorr = regua_ocorr or regua_ocorr_em_vigor()
    NOVA = regua_ocorr != REGUA_OCORR_ANTIGA
    desc = desconsideradas or {}
    desc_str, desc_trk = set(desc.get("strings") or ()), set(desc.get("trackers") or ())
    str_desc, trk_desc = [], []
    import pandas as pd

    t0 = time.time()
    # episódio aberto de HOJE termina em "agora", não às 18:00: às 10:21 de 25/09 os 405 trackers parados desde a manhã
    # contavam até as 18:00 (~11 h cada, em vez de ~3 h) — 45 MWh a mais só no dia corrente
    agora = agora or datetime.now()
    hoje, agora_min = agora.strftime("%Y-%m-%d"), agora.hour * 60 + agora.minute

    def fim_janela(dia):
        return min(JAN_FIM, agora_min) if dia == hoje else JAN_FIM

    pv_dev = pv_dev or {}
    mortas_curva = mortas_curva or {}
    if str_store is None:
        with open(app._PERDAS_STR_PATH, encoding="utf-8") as f:
            str_store = json.load(f)
    if trk_store is None:
        with open(os.path.join(os.path.dirname(app._PERDAS_STR_PATH), "trk_eventos.json"), encoding="utf-8") as f:
            trk_store = json.load(f)
    if book is None:
        try:
            with open(os.path.join(os.path.dirname(app._PERDAS_STR_PATH), "paradas_book.json"), encoding="utf-8") as f:
                book = json.load(f)
        except Exception:
            book = {}
    nrm = app._nrm
    SOL_MIN = sol.SOL_BAIXO_GRAUS

    # ── cadastro por NOME DE EXIBIÇÃO (é o que os stores guardam) ─────────────────────────────
    # pelo `_equipamentos_df` (Modo de-para, 20/10/2026): a aba com as chaves que o Nexus pôs no lugar dela, como os
    # outros três leitores da plataforma. Até aqui as Falhas liam a aba direto, e as strings e o kWp corrigidos no Nexus
    # não chegavam ao kWp da string (kWp do inversor ÷ strings) — a perda das Falhas seguiria a aba velha.
    CAD_INV, CAD_UFV, CLIENTE_DE, CAD_INV_DISP = cadastro_da_aba(app._equipamentos_df(), nrm)
    # Info Geral: kWp e nº de trackers — fallback de quem não está no BD_Trackers nem tem linha UFV com kWp
    IG_TRK, IG_KWP, IG_NINV = {}, {}, {}
    try:
        ig = pd.read_excel(app._bd_readable(), sheet_name="Info Geral", header=None)
        hdr = next(i for i in range(6) if any("usina" in str(v).lower() for v in ig.iloc[i].values))
        ig.columns = [str(c).strip() for c in ig.iloc[hdr].values]
        ig = ig.iloc[hdr + 1:]
        c_us = next(c for c in ig.columns if c.lower().startswith("usina"))
        c_tr = next((c for c in ig.columns if "tracker" in c.lower()), None)
        c_kw = next((c for c in ig.columns if "kwp" in c.lower()), None)
        c_ni = next((c for c in ig.columns if "inversor" in c.lower()), None)
        for _, r in ig.iterrows():
            u = nrm(r[c_us]) if pd.notna(r[c_us]) else ""
            if not u:
                continue
            for c, dst in ((c_tr, IG_TRK), (c_kw, IG_KWP), (c_ni, IG_NINV)):
                if c is not None and pd.notna(r[c]):
                    try:
                        dst[u] = float(r[c])
                    except (TypeError, ValueError):
                        pass
    except Exception as e:
        log(f"[falhas] Info Geral não lida: {e}")

    def canon(usina):
        return app._macro_usina_nome(str(usina or "")) or str(usina or "")

    def cliente(usina):
        c = canon(usina)
        ig_ = app.INFO_GERAL.get(nrm(c)) or {}
        return ig_.get("cliente") or CLIENTE_DE.get(nrm(c)) or CLIENTE_DE.get(nrm(usina)) or ""

    def inv_nome(s):
        s = str(s or "").strip()
        return f"Inversor {s}" if re.fullmatch(r"\d+\.\d+", s) else s

    def cad_inv(usina, inversor):
        """(kWp do inversor, strings esperadas, origem) — pelo nome de exibição; fallback = UFV ÷ N inversores."""
        for u in (usina, canon(usina)):
            c = CAD_INV.get((nrm(u), nrm(inversor)))
            if c:
                return c["kwp"], c["strings"], "inversor"
        for u in (usina, canon(usina)):
            ufv = CAD_UFV.get(nrm(u))
            if ufv and ufv.get("kwp") and ufv.get("n_inv"):
                return ufv["kwp"] / ufv["n_inv"], None, "ufv/n"
            k = nrm(u)
            if IG_KWP.get(k) and IG_NINV.get(k):
                return IG_KWP[k] / IG_NINV[k], None, "ufv/n"
        return None, None, "sem_kwp"

    # ── sol por estado ────────────────────────────────────────────────────────────────────────
    _jan_cache, _perfil_cache = {}, {}

    def janela_sol(usina, dia):
        est = app._estado_da_usina(usina) or app._estado_da_usina(canon(usina))
        key = (est, dia)
        if key in _jan_cache:
            return _jan_cache[key]
        if not est or sol.coordenadas(est) is None:
            _jan_cache[key] = (None, None, est)
            return _jan_cache[key]
        d0 = ler_data(dia, "%Y-%m-%d")
        a = b = None
        for m in range(4 * 60, 20 * 60, 2):
            e = sol.elevacao_estado(est, d0 + timedelta(minutes=m))
            if e is not None and e >= SOL_MIN:
                a = m if a is None else a
                b = m
        _jan_cache[key] = (a, b, est)
        return _jan_cache[key]

    def intersec(a, b, usina, dia):
        """[a,b) em minutos ∩ 06–18h ∩ sol ≥ 8° no estado. → (ini, fim, minutos, sem_estado)."""
        si, sf, est = janela_sol(usina, dia)
        lo, hi = JAN_INI, JAN_FIM
        if si is not None:
            lo, hi = max(lo, si), min(hi, sf)
        x, y = max(a, lo), min(b, hi)
        return x, y, max(0, y - x), est is None

    def h_sol_dia(usina, dia):
        return intersec(0, 24 * 60, usina, dia)[2] / 60.0

    def perfil_sol(usina, dia):
        """Peso da energia minuto a minuto = sin(elevação), o proxy de céu limpo: a perda de um episódio é a FRAÇÃO
        DA ENERGIA DO DIA que cabe nele — uma string zerada das 09:00 às 16:30 perde ~80% do dia, não 100%."""
        est = app._estado_da_usina(usina) or app._estado_da_usina(canon(usina))
        key = (est, dia)
        if key in _perfil_cache:
            return _perfil_cache[key]
        if not est or sol.coordenadas(est) is None:
            _perfil_cache[key] = None
            return None
        d0 = ler_data(dia, "%Y-%m-%d")
        acc, s = [0.0], 0.0
        for m in range(0, 24 * 60, 2):
            e = sol.elevacao_estado(est, d0 + timedelta(minutes=m))
            s += max(0.0, math.sin(math.radians(e))) if e is not None else 0.0
            acc.append(s)
        _perfil_cache[key] = acc
        return acc

    def share_energia(usina, dia, x, y):
        if y <= x:
            return 0.0
        acc = perfil_sol(usina, dia)
        if not acc or acc[-1] <= 0:
            return (y - x) / (12 * 60.0)
        i, j = min(len(acc) - 1, x // 2), min(len(acc) - 1, y // 2)
        return (acc[j] - acc[i]) / acc[-1]

    # ── geração diária por usina (juiz do kWh/kWp) ────────────────────────────────────────────
    GER_N = {nrm(u): v for u, v in (geracao or {}).items()}

    def yield_dia(usina, dia):
        for u in (canon(usina), usina, re.sub(r"\s+\d+$", "", canon(usina))):
            g = GER_N.get(nrm(u))
            if g and g.get("kwp") and dia in g["dias"] and g["dias"][dia] > 0:
                return g["dias"][dia] / g["kwp"]
        return None

    # o último dia que a geração do mês JÁ cobre: o maior em que alguma usina gerou (revisão adversarial de 11/10/2026).
    # A geração não chega no relógio — a da Disponibilidade é cortada no D-1 de quando ELA rodou (a das 23:50 vai até
    # anteontem e serve a aba por até 3 h) e o BD_Thopen grava 0 até o fechamento das 23:30 —, então o dia que acabou
    # de passar da meia-noite ainda não fechou para quem só prova pela geração (dia_sem_prova, abaixo)
    GER_ATE = max((d_ for g_ in GER_N.values() for d_, v_ in ((g_ or {}).get("dias") or {}).items()
                   if isinstance(v_, (int, float)) and v_ > 0), default=None)

    # ── a usina comunicou no dia? (Levi, 08/10/2026, para o Dashboard Thopen: "quando fica parado sem comunicação
    # essa ocorrência é ignorada; se a usina comunicou inversor ou string então aí conta"). Prova = a régua de strings
    # leu PRODUÇÃO da usina nesse dia (qualquer fonte e qualquer cadastro dela — a Brodowski 297381 não tem registro de
    # strings e a 297378, a mesma usina, tem todo dia) ou a geração do dia é > 0. Registro de madrugada sem nada gerando
    # não prova (a mesma régua do "a usina apareceu" das strings). A geração sozinha não serve: ela é D-1, e o dia
    # corrente sairia sempre "sem comunicação". A 2C entra mais abaixo, quando a curva dela é lida (dias_2c).
    com_dia = defaultdict(set)
    for dia_c, fontes_c in mortas_curva.items():
        for usinas_c in (fontes_c or {}).values():
            for pid_c, ent_c in (usinas_c or {}).items():
                if ent_c.get("vivas") or ent_c.get("mortas"):
                    com_dia[nrm(canon(ent_c.get("usina") or pid_c))].add(dia_c)

    def usina_comunicou(usina, dia):
        return dia in com_dia.get(nrm(canon(usina)), ()) or yield_dia(usina, dia) is not None

    # ── o dia que ainda não fechou não prova nem desmente (revisão de 08/10/2026). Barretos, Céu Azul, Ceilândia 1 e
    # Cidade Gaucha não têm string lida (o registro passa por elas com vivas e mortas vazias): a única prova é a
    # geração, e o BD_Thopen grava 0 no dia corrente até o fechamento das 23:30. Às 15:00 de 08/10, 72 episódios Thopen
    # do dia (69 da Barretos, 3 da Matão 2) saíam com 0 dia de comunicação, e o 5080 mostrava "0" com tracker parado.
    # Esses dias vão à parte (dias_sem_prova) e o dias_comunicou continua só com prova; contar ou avisar é decisão do
    # 5080 (Levi).
    # FECHADO É PELA GERAÇÃO, NÃO PELO RELÓGIO (revisão adversarial de 11/10/2026). Até então só o dia corrente ficava
    # sem prova: às 00:05 a geração em uso era a que a Disponibilidade buscou às 23:50 (até anteontem), e ontem, já
    # "passado", saía "não comunicou" — o tracker parado só nesse dia sumia do card do 5080 e o dia, do Diário. Toda
    # noite, até a 1ª volta da Disponibilidade depois da meia-noite (até 3 h com a varredura do Fracttal falhando); com
    # o fechamento do BD_Thopen atrasado, dias. Agora o dia só fecha quando a geração do mês chega até ele (GER_ATE).
    # Sem geração nenhuma no pacote, vale o relógio, como antes. Limite: a GER_ATE é da frota — com o banco da Thopen já
    # fresco e o fechamento do BD_Thopen atrasado, a usina do BD_Thopen sem string lida ainda sai "não comunicou" no dia
    # que o banco já cobre (o kWh do pacote não diz de qual base veio).
    def dia_fechado(dia):
        return dia < hoje and (GER_ATE is None or dia <= GER_ATE)

    def dia_sem_prova(usina, dia):
        return not dia_fechado(dia) and not usina_comunicou(usina, dia)

    # ══ STRINGS ══════════════════════════════════════════════════════════════════════════════
    # a queda da API PV gravada depois do fim do dia veio da potência da PV Plataforma (FONTE_POTENCIA_DEPOIS_DO_DIA):
    # sai do store aqui, antes de tudo — nem episódio, nem dia visto, nem "voltou" para a entrada vazia
    pot_fora, fim_dia, filtrado = Counter(), {}, {}
    for dia_s, fontes_s in str_store.items():
        for fonte_s, usinas_s in (fontes_s or {}).items():
            if fonte_s in FONTE_POTENCIA_DEPOIS_DO_DIA and usinas_s:
                fim_dia.setdefault(dia_s, _fim_do_dia(dia_s))
                ficam = {}
                for pid_s, ent_s in usinas_s.items():
                    if float((ent_s or {}).get("ts") or 0) >= fim_dia[dia_s]:
                        if ini <= dia_s <= fim:
                            pot_fora["usinas-dia"] += 1
                            pot_fora["quedas"] += len(ent_s.get("eventos") or [])
                        continue
                    ficam[pid_s] = ent_s
                usinas_s = ficam
            filtrado.setdefault(dia_s, {})[fonte_s] = usinas_s
    str_store = filtrado
    dias = [x for x in sorted(str_store) if ini <= x <= fim]
    # "em aberto" conta pelo último dia COM dado, não pela data de hoje: logo depois da meia-noite o período já vai
    # até um dia vazio, e tudo que estava aberto ontem fechava (25/09, 00:33 no servidor: 0 trackers em aberto)
    ult_str = max((x for x in dias if any((str_store[x] or {}).values())), default=fim)
    str_q = Counter()
    if pot_fora:
        str_q["API PV: queda gravada depois do dia (potência da PV Plataforma): fora"] = pot_fora["quedas"]
    parcial, massa = set(), {}
    registro = defaultdict(set)          # (fonte, pid) → dias com a usina no store (varrida e com queda)
    # O REGISTRO É POR INVERSOR (19/12/2026). A volta sem hora sai da AUSÊNCIA da string entre as mortas do dia seguinte,
    # e a pergunta "a usina foi lida nesse dia?" não basta: Caroá 1.2, 18/12/2026 — os INVERSOR01, 04, 07, 10, 11 e 12
    # inteiros faltavam no registro do dia e as 123 strings deles "voltaram de madrugada"; em 19/12 os seis apareceram
    # mortos das 06:00 às 18:00. Em dias fechados de dezembro, 55 de 65 episódios partidos (voltou em D, morta de novo ao
    # amanhecer de D+1) tinham o inversor ausente em D. A régua só lista em `vivas` o inversor que GEROU 2 h no dia
    # (falhas.avaliar_dia): é a prova de que ele foi avaliado. `registro_inv` = os dias de cada inversor assim;
    # `registro_sem_inv` = os dias em que a usina está no registro sem a conta por inversor (queda gravada, ou curva de
    # antes de 27/09/2026, sem as vivas), que seguem valendo para todos os inversores dela, como era.
    registro_inv = defaultdict(set)      # (fonte, pid, inversor normalizado) → dias em que a régua avaliou o inversor
    registro_sem_inv = defaultdict(set)  # (fonte, pid) → dias com a usina no registro sem a conta por inversor
    reg_inv_pend = []                    # (fonte, pid, usina, inversor cru, dia): resolvido depois do de-para (inv_canon)
    dias_fonte = defaultdict(set)        # fonte → dias em que ela gravou
    wake_depois = set()                  # (chave da string, dia > fim) em que ela ainda amanheceu zerada
    for dia in [x for x in sorted(str_store) if x >= ini]:
        for fonte, usinas in str_store[dia].items():
            if fonte == "owen":
                continue                 # 2C vem da curva (abaixo)
            dias_fonte[fonte].add(dia)
            for pid, ent in usinas.items():
                registro[(fonte, pid)].add(dia)
                if "vivas" not in (((mortas_curva.get(dia) or {}).get(fonte) or {}).get(pid) or {}):
                    registro_sem_inv[(fonte, str(pid))].add(dia)     # sem a curva do dia: vale a usina, como era
                if dia > fim:
                    for e in ent.get("eventos") or []:
                        a = _hm(e.get("caiu"))
                        if a is not None and a <= DESPERTAR:
                            wake_depois.add(((fonte, pid, canon(ent.get("usina") or pid), inv_nome(e.get("inversor")),
                                              str(e.get("string"))), dia))
    for dia, fontes in mortas_curva.items():             # usina varrida pela régua nova conta como registrada
        for fonte, usinas in fontes.items():
            if dia >= ini:
                for pid, ent_r in usinas.items():
                    # ...se a leitura teve produção: o worker lê a usina de madrugada também, e o registro sem nada gerando
                    # contava como "a usina apareceu e a string não estava zerada" (Assis 5.1, 28/09: fechava tudo como
                    # "voltou 28/09 06:40, de madrugada"). Registro antigo, sem as vivas, segue valendo como antes.
                    if "vivas" in ent_r and not ent_r.get("vivas") and not ent_r.get("mortas"):
                        continue
                    dias_fonte[fonte].add(dia)
                    registro[(fonte, pid)].add(dia)
                    if "vivas" not in ent_r:
                        registro_sem_inv[(fonte, str(pid))].add(dia)
                    for inv_r in set(ent_r.get("vivas") or ()) | {m_.get("inversor") for m_ in ent_r.get("mortas") or ()}:
                        reg_inv_pend.append((fonte, str(pid), ent_r.get("usina") or pid, inv_r, dia))
    for dia in dias:
        for fonte, usinas in str_store[dia].items():
            ult, n, volt = 0, 0, Counter()
            for pid, ent in usinas.items():
                for e in ent.get("eventos") or []:
                    n += 1
                    for k in ("caiu", "voltou"):
                        v = _hm(e.get(k)) if e.get(k) else None
                        if v:
                            ult = max(ult, v)
                    if e.get("voltou"):
                        volt[str(e["voltou"])] += 1
            # retorno em massa: 100+ strings "voltando" no mesmo minuto = a telemetria voltou, não a string
            if volt and max(volt.values()) >= 100:
                massa[(dia, fonte)] = max(volt.items(), key=lambda kv: kv[1])[0]
                str_q["dia-fonte com retorno em massa (buraco de telemetria)"] += 1
            # captura parcial: o dia fechou no store com o último instante visto antes das 16:00 → foto pela metade
            if n >= 20 and ult < 16 * 60:
                parcial.add((dia, fonte))
                str_q["dia-fonte com captura parcial"] += 1

    def perda_seg(usina, inv, dia, x, y, flags):
        """(kWp da string, kWh/kWp do dia, perda, perda nominal) do trecho [x, y) do dia."""
        mins = max(0, y - x)
        kwp_inv, n_str, orig = cad_inv(usina, inv)
        if kwp_inv is None:
            flags.add("sem kWp")
            if mins > 0:
                str_q["evento sem kWp"] += 1
            return None, None, 0.0, 0.0
        if mins <= 0:
            return None, None, 0.0, 0.0
        if not n_str:
            flags.add("strings esperadas ausentes (20)")
        if orig == "ufv/n":
            flags.add("kWp da UFV ÷ N inversores")
        kwp_str = kwp_inv / (n_str or 20)
        y_ = yield_dia(usina, dia)
        if y_ is None:
            y_ = YIELD_PADRAO
            flags.add("sem geração no dia (4,5 kWh/kWp)")
        return kwp_str, y_, kwp_str * y_ * share_energia(usina, dia, x, y), kwp_str * (mins / 60.0)

    # travas: marcada à mão = MPPT sem string. O detector já as tira na hora, mas o store guarda dias de antes da
    # trava; aqui a trava de HOJE vale para o mês inteiro. Chaves do ufv_state por fonte: pv plant|idefinversor|IpvN;
    # sunop/axis plant|INV_n|I_PVn; owen cod|inv|n.
    TRANC = app._trancadas
    str_q["strings trancadas no estado (ufv_state.json)"] = len(TRANC)
    # nome de inversor comparado NORMALIZADO (sem espaço, minúsculo — o _nrm da plataforma): em 25/09 o plant_devices
    # chamava o 378276 de Indaiatuba de "INVERSOR 1.10" e a queda gravada dizia "Inversor 1.10"; pelo nome exato a
    # trava 21480|378276|Ipv18 não era conferida e 16 episódios da string trancada apareciam na aba
    SUNOP_INV_KEY = {}
    TEM_TRAVA = {k.split("|")[0] for k in TRANC}
    for k in TRANC:
        p = k.split("|")
        if len(p) == 3 and "I_PV" in p[2]:
            SUNOP_INV_KEY[(p[0], nrm(app._sunop_inv_display(p[0], p[1])))] = p[1]
    PV_INV_ID, PV_INV_NOME = {}, {}
    for pid, ent in pv_dev.items():
        nome_api = ent.get("nome_api")
        usn = nrm(ent.get("usina") or "")
        for inv_id, dev_name in (ent.get("names") or {}).items():
            disp = app.EQUIP_NAMES.get(nome_api, {}).get(dev_name) if nome_api else None
            if disp is None:
                disp = next((eq for (u, eq), c in CAD_INV_DISP.items() if u == usn and nrm(c["sup"]) == nrm(dev_name)), dev_name)
            for nome in (disp, dev_name):
                PV_INV_ID.setdefault((str(pid), nrm(nome)), str(inv_id))
            PV_INV_NOME[(str(pid), str(inv_id))] = disp

    IDS = {}                          # (fonte, pid, inversor) → id do inversor na fonte, como a curva registrou
    for _dia, _fontes in mortas_curva.items():
        for _fonte, _usinas in _fontes.items():
            for _pid, _ent in _usinas.items():
                for _inv, _id in (_ent.get("ids") or {}).items():
                    IDS[(_fonte, str(_pid), nrm(_inv))] = str(_id)

    def trancada(fonte, pid, inv_raw, string):
        """True = trancada; False = livre; None = sem de-para (não dá para conferir)."""
        id_curva = IDS.get((fonte, str(pid), nrm(inv_raw)))
        if fonte == "pg":                 # Banco da Thopen: power_plant_id|tb_devices.id|N (ST 07 → 7)
            m = re.search(r"\d+", str(string))
            return bool(id_curva and m) and f"{pid}|{id_curva}|{int(m.group())}" in TRANC
        if fonte in ("pv", "pvsb"):
            m = re.fullmatch(r"(?:INV-)?(\d{4,})", str(inv_raw))       # o próprio id no lugar do nome
            inv_id = id_curva or (m.group(1) if m else PV_INV_ID.get((str(pid), nrm(inv_raw))))
            if inv_id is None:          # sem de-para: só é dúvida se a usina tem alguma trava
                return None if str(pid) in TEM_TRAVA else False
            return app._str_trancada(str(pid), inv_id, str(string))
        if fonte in ("sunop", "axis"):
            key = SUNOP_INV_KEY.get((str(pid), nrm(inv_raw)))
            m = re.search(r"\d+", str(string))
            if key is None or not m:
                # o nome da trava sai da mesma função que nomeia a queda: inversor fora do mapa não tem trava (MAB100
                # Inv 3.9, 25/09: a usina tem UMA trava, no 2.3, e toda queda dela ficava "trava não conferida")
                return False if key is None else None
            return app._str_key(pid, key, f"I_PV{int(m.group())}") in TRANC
        if fonte == "owen":
            return app._str_key(pid, inv_raw, string) in TRANC
        return False

    # 2C: a curva vem da API PV (app._2c_hist_api, as chaves do antigo e-mail) — régua nova em todos os dias. Dia
    # fechado não muda: guarda o achado (com a marca das travas, que podem mudar) e o ciclo seguinte do worker não
    # pede o mês de novo. API fora levanta: o dia não é guardado e volta no ciclo seguinte.
    _cache_2c_carrega(app)
    # A MARCA É SÓ DAS TRAVAS DA 2C (18/11/2026). Era a de todas as strings trancadas da plataforma: trancar uma string em
    # qualquer usina mandava pedir de novo o mês inteiro da 2C à API PV. As chaves da 2C começam pelo código da usina
    # (`_str_key("TUP", inversor, string)`); a trava das outras fontes não muda o achado da 2C.
    cod_2c = tuple(str(c) + "|" for c in (getattr(app, "_2C_STR_PLANTAS", None) or {}))
    marca = _marca_trancadas(k for k in TRANC if str(k).startswith(cod_2c)) if cod_2c else _marca_trancadas(TRANC)
    passo = getattr(app, "_falhas_ciclo_marca", None)        # o estado do ciclo à vista (app.py); sem ele (teste), nada
    dias_2c, refeitos, atrasados = {}, 0, []
    for dia in _dias_entre(ini, fim):
        ach = _CACHE_2C.get(dia)
        if ach is None or ach[0] != marca or dia >= hoje:
            velho = ach if (ach is not None and dia < hoje) else None      # o achado de antes da troca de travas
            if velho is not None and refeitos >= DIAS_2C_REFEITOS_POR_VOLTA:
                dias_2c[dia] = velho[1]                      # fica para as próximas voltas; o pacote não espera
                atrasados.append(dia)
                continue
            if passo:
                passo(passo=f"2C {dia}")
            try:
                data = (hist_2c or app._2c_hist_api)(dia).get("strings", {})
            except Exception as e:
                log(f"[falhas] 2C {dia}: {e}")
                if velho is not None:
                    dias_2c[dia] = velho[1]                  # a API não respondeu: o achado de antes vale mais que um buraco
                    atrasados.append(dia)
                continue
            lst = []
            for u, invs in data.items():
                usina = app._macro_usina_nome(app._owen_nome(u)) or app._owen_nome(u)
                curvas = {inv: {sid: s for sid, s in strs.items() if app._str_key(u, inv, sid) not in TRANC}
                          for inv, strs in invs.items()}
                if any(curvas.values()):
                    lst.append((u, usina, _regua.avaliar_dia(curvas, zero=app.STRING_SEM_CORRENTE_A,
                                                             piso_inv=app.STR_EV_INV_MIN_MED)))
                    # o gráfico pronto da ocorrência (27/12/2026): a 2C não passa pelo registro, que guarda o das outras
                    getattr(app, "_prova_strings", lambda *a: None)("owen", dia, u, curvas, lst[-1][2]["mortas"])
            ach = (marca, lst)
            if dia < hoje:
                _CACHE_2C[dia] = ach
                _cache_2c_grava(app, log)                    # DIA A DIA: o reinício não joga fora o que já foi pedido
                if velho is not None:
                    refeitos += 1
        dias_2c[dia] = ach[1]
    if atrasados:
        log(f"[falhas] 2C: {len(atrasados)} dia(s) fechado(s) com o achado de antes da troca de travas "
            f"({DIAS_2C_REFEITOS_POR_VOLTA} refeitos por volta): {atrasados[0]} a {atrasados[-1]}")
    if passo:
        passo(dias_2c_atrasados=len(atrasados))
    # a curva da 2C também prova que a usina comunicou (usina_comunicou, 08/10/2026): ela não passa pelo registro de
    # strings, e os trackers da 2C usam o mesmo código (ARA, IPX, STL, TUP) e o mesmo nome
    for dia_c, lst_c in dias_2c.items():
        for _u, usina_2c, res_c in lst_c:
            if res_c.get("vivas") or res_c.get("mortas"):
                com_dia[nrm(canon(usina_2c))].add(dia_c)

    # ENTRADA VAZIA (27/09/2026). O cruzamento com as OS mostrou que Ipv29 a Ipv32 eram 41% dos episódios e 55% do kWh
    # de setembro: entradas sem string ligada (0 A cravado o dia inteiro: Santana do Ipanema 1.13, Guatambu 4.6),
    # nunca citadas em OS. Entrada vazia = nenhum sinal de vida — nenhuma volta de verdade no histórico gravado, zero em
    # toda curva do dia — num inversor que já tem, vivas, as strings do cadastro. O cadastro sozinho não serve: SMP100
    # 5.2 tem 17 strings no cadastro e ST19 a ST25 são reais (a OS 13297 cita); elas voltaram em 08/09 e 17/09. Sai do
    # mês inteiro, como a trava. Queda "no meio do dia" não prova vida: aparece em 172 entradas vazias por buraco de
    # captura (a primeira foto do dia chega tarde).
    # nome de exibição do cadastro por (usina, inversor normalizado): "INVERSOR 3.3" (plant_devices), "INV-378276" (o id,
    # quando o plant_devices falha — Santana do Ipanema, 27/09 23:41) e "Inversor 3.3" (a queda gravada) são o mesmo
    # inversor; sem isso a entrada vazia não casava com o cadastro e a curva não emendava com as quedas
    CAD_NOME = {}
    for (u_, eqs_) in CAD_INV_DISP:
        CAD_NOME.setdefault((u_, nrm(eqs_)), eqs_)

    def inv_cadastro(usina, inv):
        for u in (usina, canon(usina)):
            n_ = CAD_NOME.get((nrm(u), nrm(inv)))
            if n_:
                return n_
        return inv

    def inv_canon(fonte, pid, inv_raw, usina=None):
        m_id = re.fullmatch(r"(?:INV-)?(\d{4,})", str(inv_raw)) if fonte in ("pv", "pvsb") else None
        nome = inv_nome(PV_INV_NOME.get((str(pid), m_id.group(1)), str(inv_raw)) if m_id else str(inv_raw))
        return inv_cadastro(usina, nome) if usina else nome

    def chave_ch(fonte, pid, inv, string):
        return (fonte, str(pid), nrm(inv), nrm(string))

    def inv_do_episodio(fonte, pid, inv_raw, usina):
        """O nome que o `add_seg` dá ao inversor do episódio. Ele só troca o id pelo nome do de-para na fonte "pv"; o
        `inv_canon` troca também na String Box ("pvsb"). O registro por inversor tem de ter a chave DO EPISÓDIO: com o
        nome do de-para, a queda do inversor gravado pelo id na String Box nunca acharia os dias dele e ficaria "sem
        notícia" para sempre (revisão de 19/12/2026)."""
        return inv_canon(fonte if fonte == "pv" else "", pid, inv_raw, usina)

    for f_r, p_r, u_r, i_r, d_r in reg_inv_pend:          # o registro por inversor, com o nome do cadastro (o do episódio)
        registro_inv[(f_r, p_r, nrm(inv_do_episodio(f_r, p_r, i_r, u_r)))].add(d_r)

    # ENTRADA QUE O INVERSOR NÃO MANDA (01/10/2026, Levi: "pra mim fazenda limão não aparece essas strings 29 a 32").
    # Em 30/09 o INVERSOR06 da Fazenda Limão mandou Ipv1 a Ipv28 em 1.436 registros e Ipv29 a Ipv32 = 0 num registro
    # solto das 09:00; a régua leu célula sem leitura como sem corrente e a entrada que ele nem tem "morreu" o dia
    # inteiro. A curva da API PV já não deixa o solto entrar, mas os dias gravados antes disso e as quedas do detector
    # das ocorrências têm a fantasma — e a prova da entrada vazia (abaixo) não a pegava: no dia em que o solto não vem,
    # ela nem está na curva, e esse dia contava como dia em que ela gerou (9 dos 19 inversores da Fazenda Limão ficavam
    # como falha). O registro do dia AO VIVO guarda quantas entradas cada inversor manda; string de número acima do maior
    # visto não existe e sai do mês inteiro. A curva de dia passado (backfill, custom_query) não é o pacote do inversor
    # e não ensina; na dúvida entre dias, vale o maior número (a string fica) — salvo a prova pelo dia (INEXIST_DIA,
    # abaixo), que precisa do número de CADA dia ao vivo (ENT_DIA).
    N_ENT, ENT_DIA, inexist = {}, defaultdict(dict), {}
    for dia_h, fontes_h in mortas_curva.items():
        for fonte_h in FONTE_ENTRADAS_DO_REGISTRO:
            for pid_h, ent_h in ((fontes_h or {}).get(fonte_h) or {}).items():
                if ent_h.get("origem") == "backfill":
                    continue
                for inv_h, n_h in (ent_h.get("entradas") or {}).items():
                    k_ = (fonte_h, str(pid_h), nrm(inv_canon(fonte_h, pid_h, inv_h, ent_h.get("usina") or pid_h)))
                    N_ENT[k_] = max(N_ENT.get(k_, 0), int(n_h))
                    ENT_DIA[k_][dia_h] = max(ENT_DIA[k_].get(dia_h, 0), int(n_h))

    INEXIST_DIA = {}                     # canal → entradas do dia em que o pacote não o trouxe (preenchido abaixo)

    def inexistente(fonte, pid, inv, string):
        """O número da string passa das entradas que o inversor manda (inv = o nome do cadastro)."""
        if chave_ch(fonte, pid, inv, string) in INEXIST_DIA:
            return True
        n_ = N_ENT.get((fonte, str(pid), nrm(inv)))
        m_ = re.search(r"\d+", str(string))
        return bool(n_ and m_ and int(m_.group()) > n_)

    vida, massa_hist = set(), {}
    for dia_h, fontes_h in str_store.items():
        for fonte_h, usinas_h in fontes_h.items():
            c_ = Counter(e.get("voltou") for u_ in usinas_h.values() for e in u_.get("eventos") or [] if e.get("voltou"))
            if c_ and max(c_.values()) >= 100:
                massa_hist[(dia_h, fonte_h)] = max(c_.items(), key=lambda kv: kv[1])[0]
    for dia_h, fontes_h in str_store.items():
        for fonte_h, usinas_h in fontes_h.items():
            for pid_h, ent_h in usinas_h.items():
                for e in ent_h.get("eventos") or []:
                    if e.get("voltou") and massa_hist.get((dia_h, fonte_h)) != e["voltou"]:
                        vida.add(chave_ch(fonte_h, pid_h, inv_canon(fonte_h, pid_h, e.get("inversor"), ent_h.get("usina") or pid_h),
                                          e.get("string")))
    curva_inv, zero_dias, nome_ch = {}, Counter(), {}   # (fonte, pid, inv) → {dias de curva, máx de vivas}; canal → dias zerado
    zero_em = defaultdict(set)                           # canal → os dias em que ficou zerado

    def le_curva(fonte, pid, usina, res, dia=None):
        for inv, n in (res.get("vivas") or {}).items():
            inv = inv_canon(fonte, pid, inv, usina)
            c_ = curva_inv.setdefault((fonte, str(pid), nrm(inv)), {"dias": 0, "vivas": 0, "usina": usina, "inv": inv,
                                                                     "dias_curva": set(), "vivas_dia": {}})
            c_["dias"] += 1
            c_["dias_curva"].add(dia)
            c_["vivas"] = max(c_["vivas"], n)
            c_["vivas_dia"][dia] = max(c_["vivas_dia"].get(dia, 0), n)
        for r in res.get("mortas") or []:
            k = chave_ch(fonte, pid, inv_canon(fonte, pid, r["inversor"], usina), r["string"])
            nome_ch.setdefault(k, str(r["string"]))
            if r.get("sempre_zero") is True:
                zero_dias[k] += 1
                zero_em[k].add(dia)
            elif r.get("sempre_zero") is False:
                vida.add(k)                      # leu alguma coisa: é string (morta, talvez), não entrada vazia

    dias_vivas = set()                   # dia com alguma curva avaliada com as vivas: sem isso a entrada vazia não saiu
    for dia_h, fontes_h in mortas_curva.items():
        for fonte_h, usinas_h in fontes_h.items():
            for pid_h, ent_h in usinas_h.items():
                if ent_h.get("vivas"):
                    dias_vivas.add(dia_h)
                if fonte_h in FONTE_BACKFILL_FORA_DA_VAZIA and ent_h.get("origem") == "backfill":
                    continue                     # ver FONTE_BACKFILL_FORA_DA_VAZIA
                le_curva(fonte_h, pid_h, ent_h.get("usina") or pid_h, ent_h, dia_h)
    for dia_h, lst in dias_2c.items():
        for u, usina, res in lst:
            le_curva("owen", u, usina, res)       # o 2C sempre tem as vivas (a curva do dia inteiro): não conta nos dias

    # ENTRADA QUE O PACOTE TRAZ SÓ EM ALGUNS DIAS (08/10/2026, Levi, com print da aba: "está puxando strings que não
    # existem no PV Operation"). Fazenda Limão 1, 02 a 05/10: cinco inversores de 28 entradas (o drill mostra Ipv1 a
    # Ipv28) mandaram Ipv29 a Ipv32 = 0 em mais de 25% dos registros — o registro do dia diz 32 — e nos outros dias não
    # mandaram (28). O 32 desfazia a inexistente (vale o maior) e a vazia também não fechava: o dia em que a entrada nem
    # veio contava como dia em que ela gerou, e os dias de antes do `entradas` (28 a 30/09) também. Prova pelo dia: num
    # dia ao vivo em que o inversor gerou, a entrada veio em menos de PV_ENTRADA_MIN_FRAC dos registros (o número do dia
    # fica abaixo dela), e em todo dia ao vivo em que ela veio ficou zerada; sem volta no histórico, de número acima das
    # strings do cadastro e com o inversor com as vivas do cadastro NOS DIAS COM O NÚMERO. Dia sem o número gravado não
    # decide — e por isso não entra nas vivas da guarda: a revisão de 08/10 mostrou a string real que gerou num dia de
    # antes do `entradas`, morreu de madrugada e sumiria com um dia de pacote degenerado (a Ceilândia 2 grava 1 e 24).
    # Outubro no PC, antiga × nova no mesmo dado: 44 linhas (inversor × dia) a menos — 21 da Fazenda Limão e 23 de São
    # Bento do Una, Primavera 1 e 2 e Córrego do Sapucaia, ~8,5 MWh —, só Ipv29 a Ipv32 mudam, nada entra, trackers iguais.
    for k, dias_z in zero_em.items():
        por_dia, ci = ENT_DIA.get(k[:3]), curva_inv.get(k[:3])
        m_ = re.search(r"\d+", str(nome_ch.get(k, k[3])))
        if not (por_dia and ci and m_) or k in vida:
            continue
        n_ = int(m_.group())
        esp = cad_inv(ci["usina"], ci["inv"])[1]
        gerou = [d for d in ci["dias_curva"] if d in por_dia]
        fora = Counter(por_dia[d] for d in gerou if n_ > por_dia[d])
        veio_viva = {d for d in gerou if n_ <= por_dia[d]} - dias_z
        vivas_ao_vivo = max((ci["vivas_dia"].get(d, 0) for d in gerou), default=0)
        if fora and not veio_viva and esp and n_ > esp and vivas_ao_vivo >= esp:
            INEXIST_DIA[k] = fora.most_common(1)[0][0]    # o número de entradas que mais se repete, não o pior dia

    VAZIAS, vazias_info = set(), []
    for k, n_zero in zero_dias.items():
        ci = curva_inv.get(k[:3])
        if not ci or n_zero < ci["dias"] or k in vida:
            continue
        if inexistente(k[0], k[1], ci["inv"], nome_ch.get(k, k[3])):
            continue                             # vai para as inexistentes (add_seg): uma lista só
        esp = cad_inv(ci["usina"], ci["inv"])[1]
        if esp and ci["vivas"] >= esp:
            VAZIAS.add(k)
            vazias_info.append({"fonte": k[0], "plant_id": k[1], "usina": canon(ci["usina"]), "inversor": ci["inv"],
                                "string": nome_ch.get(k, k[3]), "esperadas": esp, "vivas": ci["vivas"],
                                "dias_curva": ci["dias"]})
    vazias_info.sort(key=lambda v: (v["usina"], v["inversor"], v["string"]))

    # 1) SEGMENTOS de dia por string — da régua nova (curva) quando a usina-dia tem, senão das quedas gravadas
    segs = defaultdict(list)          # (fonte, pid, usina, inversor, string) → [segmento]

    def add_seg(fonte, pid, usina, dia, inv_raw, string, a, voltou, metodo, ini_prod=None, flag=None, zer=None):
        # `zer`: os minutos do dia em que a string leu ZERO (o `criterio` da régua sobre a curva); None = a régua não
        # separa (queda gravada, que já é <= 0,1 A; dia inferido; sombra que amanheceu morta). Ver `nulas`, na linha.
        b = voltou if voltou is not None else fim_janela(dia)
        x, y, mins, sem_estado = intersec(a, b, usina, dia)
        if sem_estado:
            str_q["usina sem estado (janela fixa)"] += 1
        m_id = re.fullmatch(r"(?:INV-)?(\d{4,})", str(inv_raw)) if fonte == "pv" else None
        inv_disp = str(inv_raw)
        if m_id:              # o detector gravou o idefinversor no lugar do nome (plant_devices falhou na hora)
            inv_disp = PV_INV_NOME.get((str(pid), m_id.group(1)), inv_disp)
            str_q["inversor gravado pelo id → nome pelo de-para" if inv_disp != str(inv_raw) else
                  "inversor gravado pelo id sem nome no de-para"] += 1
        tv = trancada(fonte, pid, inv_raw, string)
        if tv:
            str_q["trancada: fora"] += 1
            return
        inv = inv_cadastro(usina, inv_nome(inv_disp))
        if fonte in FONTE_ENTRADAS_DO_REGISTRO and inexistente(fonte, pid, inv, string):
            str_q["entrada que o inversor não manda: fora"] += 1
            inexist.setdefault(chave_ch(fonte, pid, inv, string), {
                "fonte": fonte, "plant_id": str(pid), "usina": canon(usina), "inversor": inv, "string": str(string),
                "entradas": INEXIST_DIA.get(chave_ch(fonte, pid, inv, string)) or N_ENT.get((fonte, str(pid), nrm(inv)))})
            return
        if chave_ch(fonte, pid, inv, string) in VAZIAS:
            str_q["entrada vazia: fora"] += 1
            return
        flags = {flag} if flag else set()
        if tv is None:                # a usina tem trava e o de-para não diz qual inversor é: fica, mas avisada
            str_q["trava não conferida (sem de-para)"] += 1
            flags.add("trava não conferida (sem de-para)")
        if metodo == "store" and (dia, fonte) in parcial and voltou is None:
            flags.add("captura parcial")          # a queda "aberta" pode ser só a foto que parou
        if metodo == "store" and voltou is not None and massa.get((dia, fonte)) == _fmt(voltou):
            flags.add("retorno em massa (buraco de telemetria)")
        kwp_str, y_, perda, perda_nom = perda_seg(usina, inv, dia, x, y, flags)
        segs[(fonte, str(pid), canon(usina), inv, str(string))].append(
            {"dia": dia, "a": a, "voltou": voltou, "x": x, "y": y, "mins": mins, "kwp_str": kwp_str, "yield": y_,
             "perda": perda, "perda_nom": perda_nom, "flags": flags, "metodo": metodo, "ini_prod": ini_prod,
             "zer": zer})

    for dia in dias:
        for fonte, usinas in str_store[dia].items():
            if fonte == "owen":
                continue
            curva_dia = (mortas_curva.get(dia) or {}).get(fonte) or {}
            for pid, ent in usinas.items():
                if pid in curva_dia:
                    continue              # esta usina-dia tem a régua nova sobre a curva
                usina = ent.get("usina") or pid
                for e in ent.get("eventos") or []:
                    str_q["quedas gravadas lidas"] += 1
                    a = _hm(e.get("caiu"))
                    if a is None:
                        continue
                    add_seg(fonte, pid, usina, dia, e.get("inversor"), e.get("string"), a,
                            _hm(e.get("voltou")) if e.get("voltou") else None, "store")
    def sombra_amanheceu(fonte, pid, dia, x):
        """A sombra que terminou o dia morta (voltou None) e cuja string amanhece morta no dia registrado seguinte."""
        if x.get("voltou") is not None:
            return False
        pr = min((d for d in registro[(fonte, pid)] if d > dia), default=None)
        nx = ((mortas_curva.get(pr) or {}).get(fonte) or {}).get(pid) if pr else None
        for m in (nx or {}).get("mortas") or []:
            if m.get("inversor") == x.get("inversor") and m.get("string") == x.get("string"):
                a, ip = _hm(m.get("saiu")), _hm(m.get("ini_producao"))
                if a is not None and (a <= DESPERTAR or (ip is not None and a - ip <= MORTA_DESDE_PRODUCAO)):
                    return True
        return False

    sombra_falha = set()
    for dia, fontes in mortas_curva.items():
        if not (ini <= dia <= fim):
            continue
        for fonte, usinas in fontes.items():
            for pid, ent in usinas.items():
                for r in ent.get("mortas") or []:
                    for sa, sv in r.get("trechos") or []:
                        str_q["trechos da régua nova (curva)"] += 1
                        add_seg(fonte, pid, ent.get("usina") or pid, dia, r["inversor"], r["string"], _hm(sa),
                                _hm(sv) if sv else None, "curva", ini_prod=_hm(r.get("ini_producao")),
                                zer=(r.get("criterio") or {}).get("zerada"))
                for x in ent.get("sombras") or []:
                    if sombra_amanheceu(fonte, pid, dia, x):
                        str_q["sombra que amanheceu morta: é falha"] += 1
                        sombra_falha.add((fonte, str(pid), dia, x.get("inversor"), x.get("string"), x.get("saiu")))
                        add_seg(fonte, pid, ent.get("usina") or pid, dia, x["inversor"], x["string"], _hm(x["saiu"]),
                                None, "curva", flag=FLAG_DEVAGAR)
    # 2C: a régua nova já rodou acima (dias_2c), com a curva da API PV
    for dia, lst in dias_2c.items():
        for u, usina, res in lst:
            dias_fonte["owen"].add(dia)
            registro[("owen", u)].add(dia)
            for inv_r in set(res.get("vivas") or ()) | {m_.get("inversor") for m_ in res.get("mortas") or ()}:
                registro_inv[("owen", str(u), nrm(inv_canon("owen", u, inv_r, usina)))].add(dia)
            for r in res["mortas"]:
                for sa, sv in r["trechos"]:
                    str_q["trechos da régua nova (curva)"] += 1
                    add_seg("owen", u, usina, dia, r["inversor"], r["string"], _hm(sa), _hm(sv) if sv else None, "curva",
                            ini_prod=_hm(r.get("ini_producao")), zer=(r.get("criterio") or {}).get("zerada"))

    # 2) EPISÓDIOS por string: aberto no fim do dia continua na próxima varredura da usina se a string amanhece
    #    zerada (caiu até 07:30). Na varredura seguinte sem ela zerada ao amanhecer = voltou de madrugada; com a usina
    #    dias fora do store = voltou entre as varreduras. Sem nenhuma notícia depois = EM ABERTO (pedido de 24/09: o dia
    #    acabou com a string nula, então continua aberta até vir informação). Dias sem varredura com a string zerada
    #    dos dois lados entram como zerados, estimados e avisados.
    def prox_registro(fonte, pid, d_ant, inv=None):
        """O próximo dia, depois de d_ant, em que há notícia da string: o inversor dela avaliado pela régua (ou a usina
        no registro sem a conta por inversor). Na régua antiga, e sem o inversor, o próximo dia da usina."""
        if not NOVA or inv is None:
            return min((x for x in registro[(fonte, pid)] if x > d_ant), default=None)
        dias_ = set(registro_inv.get((fonte, str(pid), nrm(inv)), ())) | registro_sem_inv.get((fonte, str(pid)), set())
        return min((x for x in dias_ if x > d_ant), default=None)

    def ja_devia_ter_lido(usina, d_ant):
        """Já passou tempo bastante depois de d_ant para a régua ter avaliado o inversor de novo? Um dia fechado inteiro
        no meio, ou hoje já com 2 h de sol (o mínimo que a régua pede ao inversor) mais a folga de uma volta do worker."""
        prox = _prox(d_ant)
        if prox != hoje:
            return prox < hoje
        si, _sf, _est = janela_sol(usina, hoje)
        return agora_min >= max(JAN_INI, si or JAN_INI) + STR_MIN_MIN + FOLGA_LEITURA_MIN

    def seg_inferido(key, g):
        fonte, pid, usina, inv, string = key
        x, y, mins, _ = intersec(JAN_INI, fim_janela(g), usina, g)
        flags = {"dias sem varredura estimados"}
        kwp_str, y_, perda, perda_nom = perda_seg(usina, inv, g, x, y, flags)
        return {"dia": g, "a": x, "voltou": None, "x": x, "y": y, "mins": mins, "kwp_str": kwp_str, "yield": y_,
                "perda": perda, "perda_nom": perda_nom, "flags": flags, "inferido": True, "metodo": "inferido"}

    str_ep, aceitos = [], []

    def fecha_str(ep, fim_txt, motivo, extra=None, estado=None, voltou_tipo=None, **mais):
        """`estado` e `voltou_tipo`: ver EST_* e VOLTA_*; sem eles saem do fim (com fim = voltou com a hora lida; sem
        fim = em aberto), que é a régua antiga. `mais` = campos do estado (voltou_entre, sem_noticia_desde)."""
        fonte, pid, usina, inv, string = ep["key"]
        mins = sum(s_["mins"] for s_ in ep["segs"])
        if mins <= 0:
            str_q["descartado: fora do período solar"] += 1
            return
        if mins < STR_MIN_MIN:
            str_q["descartado: menos de 2 h seguidas sem corrente"] += 1
            return
        str_q["episódio: " + motivo] += 1
        flags = set().union(*(s_["flags"] for s_ in ep["segs"]))
        if extra:
            flags.add(extra)
        s0 = ep["segs"][0]
        inf = [s_ for s_ in ep["segs"] if s_.get("inferido")]
        metodos = {s_["metodo"] for s_ in ep["segs"] if s_["metodo"] != "inferido"}
        chave = chave_str(fonte, pid, inv, string, s0["dia"])
        destino = str_desc if chave in desc_str else str_ep
        destino.append({"chave": chave, "fonte": fonte, "plant_id": pid, "cliente": cliente(usina), "usina": usina,
                       "inversor": inv, "string": string,
                       "inicio": f"{s0['dia']} {_fmt(s0['a'])}", "fim": fim_txt, "fim_motivo": motivo,
                       "d0": s0["dia"], "d1": ep["segs"][-1]["dia"], "dias": len(ep["segs"]), "dias_inferidos": len(inf),
                       "h_sol": round(mins / 60, 2),
                       "perda_kwh": round(sum(s_["perda"] for s_ in ep["segs"]), 1),
                       "perda_inferida_kwh": round(sum(s_["perda"] for s_ in inf), 1),
                       "perda_nominal_kwh": round(sum(s_["perda_nom"] for s_ in ep["segs"]), 1),
                       "kwp_string": round(next((s_["kwp_str"] for s_ in ep["segs"] if s_["kwp_str"]), 0) or 0, 2),
                       "metodo": "curva" if metodos == {"curva"} else ("quedas gravadas" if metodos == {"store"} else "misto"),
                       "flags": sorted(flags),
                       # o estado só sai na régua nova: os leitores confiam nele, e com a antiga (a volta atrás) têm de
                       # cair na regra de antes, não num terceiro comportamento
                       **({"estado": estado or (EST_VOLTOU if fim_txt else EST_ABERTO),
                           "voltou_tipo": voltou_tipo or ((VOLTA_LIDA if motivo == "voltou" else VOLTA_SEM_HORA)
                                                          if fim_txt else None), **mais} if NOVA else {})})
        if destino is str_desc:
            str_q["desconsiderada pelo analista"] += 1
            return                                   # fora da visão por inversor × dia e dos totais
        aceitos.append(ep)

    def encerra_str(ep):
        """Como termina um episódio aberto que não continuou no segmento seguinte (ou não tem segmento seguinte)."""
        fonte, pid, usina, inv, string = ep["key"]
        d_ant = ep["segs"][-1]["dia"]
        prox = _prox(d_ant)
        pr = prox_registro(fonte, pid, d_ant, inv)       # pode ser dia depois do período: só diz se voltou
        if pr is None:
            sem_reg = None if d_ant >= ult_str else f"sem registro desde {d_ant[8:10]}/{d_ant[5:7]}"
            # SEM NOTÍCIA (19/12/2026): o registro seguiu depois de d_ant (outras usinas foram lidas) e o inversor desta
            # string não apareceu mais. Ninguém sabe se ela segue parada: sai do "em aberto" e fica à vista, contada à
            # parte, com o dia da última leitura. Em 19/12 10:14 eram 67 (Guatambu 25, Aparecida 3 13, Colorado 2 11,
            # Tanabi 7...): 47 apareciam "em aberto" e 20 "encerrada" na Sala. O `fim_motivo` segue "em aberto" (é o que
            # a planilha e o Dashboard Thopen leem). De manhã o inversor ainda não gerou as 2 h que a régua pede para
            # avaliá-lo: até lá a parada de ontem é em aberto mesmo ("teremos mais informações no outro dia", Levi, 24/09).
            buraco = bool(NOVA and sem_reg and ja_devia_ter_lido(usina, d_ant))
            fecha_str(ep, None, "em aberto", sem_reg, estado=EST_SEM_NOTICIA if buraco else EST_ABERTO,
                      **({"sem_noticia_desde": d_ant} if buraco else {}))
            return
        if pr > fim and (ep["key"], pr) in wake_depois:
            fecha_str(ep, None, "em aberto")             # seguia zerada na varredura seguinte, já fora do período
            return
        if NOVA:
            # A VOLTA SEM HORA (19/12/2026). O inversor foi avaliado em `pr` e a string não amanheceu morta: ela voltou
            # antes do sol desse dia, em hora que ninguém leu. Não se grava o nascer do sol como hora (eram 813 das
            # 1.752 voltas de dezembro, em negrito na Sala): o `fim` leva só o DIA, como a volta do tracker sem hora.
            # Com `pr` = hoje o dia ainda não fechou: fica "a confirmar", fora do em aberto e fora do voltou.
            if pr >= hoje:
                fecha_str(ep, None, "a confirmar", f"volta a confirmar (o dia {pr[8:10]}/{pr[5:7]} ainda não fechou)",
                          estado=EST_CONFIRMAR)
            elif pr == prox:
                fecha_str(ep, pr, "voltou de madrugada", estado=EST_VOLTOU, voltou_tipo=VOLTA_SEM_HORA)
            else:
                fecha_str(ep, pr, "voltou entre varreduras",
                          f"inversor fora do registro de {prox[8:10]}/{prox[5:7]} a {_prox(pr, -1)[8:10]}/{_prox(pr, -1)[5:7]}: "
                          "voltou em algum momento nesse meio",
                          estado=EST_VOLTOU, voltou_tipo=VOLTA_ENTRE, voltou_entre=[d_ant, pr])
            return

        def nascer(dia):
            si, _sf, _est = janela_sol(usina, dia)
            return f"{dia} {_fmt(max(JAN_INI, si or JAN_INI))}"

        if pr == prox:
            fecha_str(ep, nascer(prox), "voltou de madrugada")
        elif fonte in FONTE_VARRE_TUDO and prox in dias_fonte[fonte]:
            fecha_str(ep, nascer(prox), "voltou de madrugada", "retorno inferido (usina sem queda no dia seguinte)")
        else:
            fecha_str(ep, nascer(pr), "voltou entre varreduras",
                      f"usina fora do store de {prox[8:10]}/{prox[5:7]} a {_prox(pr, -1)[8:10]}/{_prox(pr, -1)[5:7]}: "
                      "voltou em algum momento nesse meio")

    def volta_falsa(s_, nx, ep_segs):
        """Voltou e morreu de novo no mesmo dia: antes das 9h com até 2h30 viva e morta de novo antes do meio-dia (pouca
        luz), ou a qualquer hora com até 1 h viva (pisca). Só num episódio que já tem 2 h seguidas (quedas gravadas)."""
        if s_["voltou"] is None or nx is None or nx["dia"] != s_["dia"]:
            return False
        viva = nx["a"] - s_["voltou"]
        manha = s_["voltou"] < MANHA_VOLTA_ATE and viva <= MANHA_VIVA_MAX and nx["a"] <= MANHA_MORRE_ATE
        if not (manha or viva <= PISCA_VIVA_MAX):
            return False
        return max(x["mins"] for x in ep_segs) >= STR_MIN_MIN or nx.get("voltou") is None

    def continua_morta(aberto, s_, pr):
        """Amanheceu sem corrente: o episódio que terminou o dia morto continua no dia registrado seguinte — caiu até
        07:30; ou morta desde que o inversor começou a gerar; ou, sem essa hora, caiu até as 10:30."""
        if s_["dia"] != pr or aberto["segs"][-1]["voltou"] is not None:
            return False
        if s_["a"] <= DESPERTAR:
            return True
        if s_.get("ini_prod") is not None:
            return s_["a"] - s_["ini_prod"] <= MORTA_DESDE_PRODUCAO
        return s_["a"] <= MANHA_SEM_HORA_ATE

    def manha_curta(aberto, s_, pr):
        """Na régua nova a volta da manhã não tem hora: a string gerou do começo da produção até morrer de novo. Dia
        seguinte ao episódio aberto, morreu antes do meio-dia depois de no máximo 2h30 viva = mesmo episódio."""
        return (s_["metodo"] == "curva" and s_["dia"] == pr and s_.get("ini_prod") is not None
                and aberto["segs"][-1]["voltou"] is None and s_["a"] <= MANHA_MORRE_ATE
                and s_["a"] - s_["ini_prod"] <= MANHA_VIVA_MAX)

    for key, lst in segs.items():
        fonte, pid = key[0], key[1]
        lst.sort(key=lambda s_: (s_["dia"], s_["a"]))
        aberto = None
        for i, s_ in enumerate(lst):
            dia = s_["dia"]
            nx = lst[i + 1] if i + 1 < len(lst) else None
            if aberto is not None:
                d_ant = aberto["segs"][-1]["dia"]
                pr = prox_registro(fonte, pid, d_ant, key[3])
                amanheceu = dia != d_ant and continua_morta(aberto, s_, pr)
                curta = dia != d_ant and not amanheceu and manha_curta(aberto, s_, pr)
                if dia == d_ant or amanheceu or curta:
                    if dia != d_ant and dia != _prox(d_ant):
                        for g in _dias_entre(_prox(d_ant), _prox(dia, -1)):   # dias sem varredura no meio
                            sg = seg_inferido(key, g)
                            if NOVA and g in registro[(fonte, pid)]:
                                # A USINA FOI VARRIDA NESTE DIA E O INVERSOR NÃO FOI AVALIADO (não gerou 2 h, ou não veio
                                # na leitura). A régua nova não fecha a queda por isso (o inversor ausente não prova a
                                # volta), mas também não prova string sem corrente: inversor desligado é perda do
                                # inversor (Disponibilidade), não da string. Sem isto a perda do dia saía pelo rendimento
                                # da USINA: em novembro, 8.808 dias e 316 MWh a mais que na régua de antes, que fechava a
                                # queda ali (Guaratinguetá V, Inversor 1.4: 18 dos 26 dias de cada string). O dia segue
                                # no episódio, sem horas e sem perda, com a marca.
                                sg.update(mins=0, perda=0.0, perda_nom=0.0,
                                          flags={"inversor fora do registro no dia: perda não estimada"})
                                str_q["dia do meio com o inversor fora do registro: perda não estimada"] += 1
                            aberto["segs"].append(sg)
                    if curta:
                        s_["flags"].add(FLAG_MANHA)
                    aberto["segs"].append(s_)                  # amanheceu zerada: mesmo episódio
                    if s_["voltou"] is not None:
                        if volta_falsa(s_, nx, aberto["segs"]):
                            s_["flags"].add(FLAG_MANHA)        # segue aberto: o próximo trecho é do mesmo dia
                            continue
                        fecha_str(aberto, f"{dia} {_fmt(s_['voltou'])}", "voltou")
                        aberto = None
                    continue
                encerra_str(aberto)                            # o anterior terminou antes deste segmento
                aberto = None
            ep = {"key": key, "segs": [s_]}
            if s_["voltou"] is not None and volta_falsa(s_, nx, [s_]):
                s_["flags"].add(FLAG_MANHA)
                aberto = ep
            elif s_["voltou"] is not None:
                fecha_str(ep, f"{dia} {_fmt(s_['voltou'])}", "voltou")
            else:
                aberto = ep
        if aberto is not None:
            encerra_str(aberto)

    # 3) visão por INVERSOR × DIA (quantidade + strings em texto) — dos mesmos episódios: as duas somam o mesmo kWh
    # A DURAÇÃO (Levi, 05/10/2026: "em strings quando for por inversor e dia quero uma coluna para a duração") é a de cada
    # string, não o h_sol da linha, que soma todas (14 strings × 10 h = 140 h): a maior, a menor e a janela do dia. E é de
    # RELÓGIO entre 06 e 18 h ("quando strings fiquem fora o dia todo pode colocar duração 12 hrs, que é o período solar"):
    # amanheceu morta (desde a partida do inversor, ou caiu até 07:30 sem essa hora) conta das 06:00; sem volta, até as
    # 18:00 (hoje, até agora). A perda segue pesada pelo sol.
    def dur_relogio(s_):
        a, ip = s_.get("a"), s_.get("ini_prod")
        amanheceu = a is None or (a - ip <= MORTA_DESDE_PRODUCAO if ip is not None else a <= DESPERTAR)
        i_ = JAN_INI if amanheceu else min(max(a, JAN_INI), JAN_FIM)
        f_ = s_["voltou"] if s_.get("voltou") is not None else fim_janela(s_["dia"])
        f_ = min(max(f_, JAN_INI), JAN_FIM)
        return i_, f_, max(0, f_ - i_)

    def _acumula(r, s_, string):
        r["strings"].add(string)
        r["min"] += s_["mins"]
        i_, f_, d_ = dur_relogio(s_)
        r["min_str"][string] += d_
        # o `criterio` é do dia inteiro da string (os trechos do mesmo dia trazem o mesmo número): vale o maior; um
        # trecho sem ele (None) deixa a string do dia sem a conta, e aí ela vale pelo relógio (ver `nulas`)
        z = s_.get("zer")
        r["zer_str"][string] = z if string not in r["zer_str"] else (
            None if z is None or r["zer_str"][string] is None else max(z, r["zer_str"][string]))
        r["x"] = i_ if r["x"] is None else min(r["x"], i_)
        r["y"] = f_ if r["y"] is None else max(r["y"], f_)
        r["perda"] += s_["perda"]
        r["perda_nom"] += s_["perda_nom"]
        r["flags"] |= s_["flags"]
        r["kwp_str"] = r["kwp_str"] or s_["kwp_str"]
        r["yield"] = r["yield"] or s_["yield"]

    def _nova():
        return {"strings": set(), "min": 0, "perda": 0.0, "perda_nom": 0.0, "flags": set(), "kwp_str": None,
                "yield": None, "min_str": defaultdict(int), "zer_str": {}, "x": None, "y": None}

    # O CADASTRO de cada linha (o plant_id, 20/10/2026): o drill da tabela única casa o dia com a ocorrência do inversor
    # por fonte + plant_id + inversor, e cinco usinas têm mais de um cadastro (Altair 4, Guatambu 3, Indaiatuba 2,
    # Mandaguaçu 2, Santo Antonio do Platina 2). A linha segue sendo usina × inversor × dia — é o grão da
    # strings_inversor_dia do workbook (chave do catálogo do Nexus: fonte, usina, inversor, dia) e do por_cliente — e
    # ganha o `plant_id` do cadastro dela. Quando dois cadastros da usina têm o MESMO nome de inversor no mesmo dia (nos
    # stores do PC de 20/10: Itajá, 18749574 e 18749576, INVERSOR01 a 04, 24 linhas; no pacote do servidor, nenhuma), a
    # linha soma os dois como sempre somou, leva `plant_id` None e `cadastros` com a linha de cada um — senão a perda do
    # dia de um cadastro iria para a ocorrência do outro.
    por_inv, por_cad = defaultdict(_nova), defaultdict(_nova)
    for ep in aceitos:
        fonte, pid, usina, inv, string = ep["key"]
        for s_ in ep["segs"]:
            if s_["mins"] <= 0:
                continue
            _acumula(por_inv[(s_["dia"], fonte, usina, inv)], s_, string)
            _acumula(por_cad[(s_["dia"], fonte, usina, inv, pid)], s_, string)
    cadastros = defaultdict(list)
    for (dia, fonte, usina, inv, pid), r in por_cad.items():
        cadastros[(dia, fonte, usina, inv)].append((pid, r))

    def _ord(s_):
        m = re.search(r"\d+", s_)
        return (int(m.group()) if m else 0, s_)

    # AS STRINGS QUE FICARAM ZERADAS (Levi, 14/12/2026, com o print da Sala: "está mostrando uma referência de strings
    # de 4 em Brodowski. E aí eu clico e é só porque essas strings estão [com] corrente [baixa]. Eu não acho que seria
    # caso de ficar falando não"). No Inversor 2.4 de lá, Ipv6 a Ipv9 tinham o episódio de hoje (07:00 → 09:10) e,
    # às 10:30, 1,6 a 1,8 A ao lado de vizinhas com 11 A. A régua dá como "sem corrente" também a string abaixo de 10%
    # das vizinhas (o ruído da string morta, pedido de 24/09), e o "+2 h hoje" da Sala contava esse episódio como
    # string parada. `nulas` são as strings da linha que leram ZERO (<= 0,1 A, o mesmo corte do chip vermelho do Tempo
    # real) por 2 h ou mais no dia; na queda gravada, que já é esse corte, e no dia inferido, vale a duração do dia da
    # string. A ocorrência, a perda e as outras colunas não mudam: é só o que a Sala conta como "+2 h sem corrente".
    def _nulas(r, strs):
        return [s for s in strs
                if (r["zer_str"].get(s) if r["zer_str"].get(s) is not None else r["min_str"][s]) >= STR_MIN_MIN]

    def _linha(dia, fonte, usina, inv, r):
        strs = sorted(r["strings"], key=_ord)
        return {"dia": dia, "fonte": fonte, "cliente": cliente(usina), "usina": usina, "inversor": inv,
                "qtd": len(strs), "strings": ", ".join(strs), "nulas": ", ".join(_nulas(r, strs)),
                "h_sol": round(r["min"] / 60, 2),
                "dur_h": round(max(r["min_str"].values()) / 60, 2),
                "dur_min_h": round(min(r["min_str"].values()) / 60, 2),
                "janela": f"{_fmt(r['x'])}–{_fmt(r['y'])}" if r["x"] is not None else None,
                "perda_kwh": round(r["perda"], 1), "perda_nominal_kwh": round(r["perda_nom"], 1),
                "kwp_string": round(r.get("kwp_str") or 0, 2), "yield": round(r.get("yield") or 0, 2),
                "flags": sorted(r["flags"])}

    str_rows = []
    for (dia, fonte, usina, inv), r in por_inv.items():
        row = _linha(dia, fonte, usina, inv, r)
        cads = cadastros[(dia, fonte, usina, inv)]
        if len(cads) == 1:
            row["plant_id"] = cads[0][0]
        else:
            row["plant_id"] = None
            row["cadastros"] = [dict(_linha(dia, fonte, usina, inv, rc), plant_id=pid_) for pid_, rc in cads]
        str_rows.append(row)
    # virada de mês (27/09/2026): o pacote de outubro começa em 01/10, e a string zerada desde 20/09 apareceria como
    # "saiu 01/10 06:10". Quem amanhece zerado no 1º dia e estava em aberto no fim do mês anterior leva o "desde" de lá
    # (abertos_antes, do pacote anterior). A perda segue dentro do mês — o "desde" só conta a história.
    ant_s = {(f_, str(p_), nrm(i_), nrm(s_)): v for (f_, p_, i_, s_), v in ((abertos_antes or {}).get("strings") or {}).items()}
    for e in str_ep:
        a = _hm(e["inicio"][11:16])
        v = ant_s.get((e["fonte"], str(e["plant_id"]), nrm(e["inversor"]), nrm(e["string"])))
        if v and e["d0"] == ini and a is not None and a <= DESPERTAR:
            e["desde"] = v
            e["flags"] = sorted(set(e["flags"]) | {f"vem do mês anterior (desde {v[8:10]}/{v[5:7]} {v[11:16]})"})
    log(f"[falhas] strings: {len(str_ep)} episódios, {len(str_rows)} linhas inversor-dia ({time.time()-t0:.0f}s)")

    # ══ OS DE STRING DO FRACTTAL (Dashboard Thopen, revisão de 08/10/2026, tarde) ═══════════════════════════════════
    # "Strings é OS" (Levi, depois do retorno da análise de performance): o card e a tabela do Diário contam as OS de
    # recomposição de string pela DATA DO EVENTO, não a régua de 2 h. O índice vem pronto da varredura da Disponibilidade
    # (app._falhas_os_string: código do ativo, dia do evento em Brasília, o que o texto diz); aqui a OS ganha usina,
    # inversor, plant_id e a quantidade, com a origem dela:
    # - texto: a linha "Strings sem corrente: N (Ipv3, ...)" que o OS Creator vai escrever (o N vale sem a lista);
    # - citadas: as strings citadas no texto (o leitor das OS abertas, app._falhas_os_citadas);
    # - estimado: evento até OS_STRING_ESTIMA_ATE, sem a linha e sem citação — as strings que a régua da aba viu sem
    #   corrente naquele inversor no dia do evento (os episódios aceitos: trancada, entrada vazia, Ipv29–32 que o
    #   inversor não manda, sombra e desconsiderada já ficaram fora; dia estimado sem varredura não conta);
    # - sem_quantidade: o resto, com qtd vazio. Nunca 0: a OS existe, a quantidade é que não se sabe.
    strings_os = None
    if os_string is not None:
        def _cli(x):
            return re.sub(r"\s+", "", _nrm_semcom(x))

        def cod_de(u):
            for x in (u, canon(u)):
                c_ = (getattr(app, "USINA_COD", None) or {}).get(app._usina_key(x))
                if c_:
                    return c_
            return None

        # código Fractal → usina. Primeiro as usinas que a plataforma leu (o nome canônico das outras abas); a Info
        # Geral só cobre o código que nenhuma delas tem (usina sem string lida)
        vistas = {canon(ent_v.get("usina") or pid_v)
                  for fontes_v in itertools.chain(mortas_curva.values(), str_store.values())
                  for usinas_v in (fontes_v or {}).values() for pid_v, ent_v in (usinas_v or {}).items()}
        vistas |= {canon(us_) for lst_ in dias_2c.values() for _u, us_, _r in lst_}
        us_cod, ig_cod = defaultdict(set), defaultdict(set)
        # a BASE do código (30/11/2026): a Info Geral escreve a parte ("ADT100-1", "BES100-1") e a OS do Fracttal só a
        # base ("ADT100-INVR1.10"): pelo código cru, as OS 18629 e 19892 da Aparecida do Taboado ficavam sem usina, e a
        # 18934 da Boa Esperança caía na linha "1 e 2" da Info Geral (sem plant_id). A base entra DEPOIS do código cru
        # (o "2CIPX100" da 2C segue separado do "IPX100" da Thopen) e o número do inversor escolhe a parte (INV_NUM)
        us_base, ig_base = defaultdict(set), defaultdict(set)

        def base_de(c_):
            m_ = re.search(r"[A-Z]{3}\d{3}", str(c_ or "").upper())
            return m_.group() if m_ else ""
        for u_ in vistas:
            if cod_de(u_):
                us_cod[cod_de(u_)].add(u_)
                us_base[base_de(cod_de(u_))].add(u_)
        for ig_ in (getattr(app, "INFO_GERAL", None) or {}).values():
            if ig_.get("usina") and cod_de(ig_["usina"]):
                ig_cod[cod_de(ig_["usina"])].add(canon(ig_["usina"]))
                ig_base[base_de(cod_de(ig_["usina"]))].add(canon(ig_["usina"]))
        INV_NUM = defaultdict(set)              # nrm(usina) → {"1.3", ...}: o cadastro e o que a régua leu
        for (usn_, eqs_) in CAD_INV_DISP:
            m_ = re.search(r"\d+\.\d+", eqs_)
            if m_:
                INV_NUM[usn_].add(m_.group())
        PIDS_INV = defaultdict(set)             # (nrm(usina), nrm(inversor do cadastro)) → {plant_id}
        PIDS_USINA = defaultdict(set)           # nrm(usina) → {plant_id}: o que a usina tem em qualquer fonte lida
        for fontes_v in itertools.chain(mortas_curva.values(), str_store.values()):
            for usinas_v in (fontes_v or {}).values():
                for pid_v, ent_v in (usinas_v or {}).items():
                    PIDS_USINA[nrm(canon(ent_v.get("usina") or pid_v))].add(str(pid_v))
        for (f_, p_, ni_), c_ in curva_inv.items():
            PIDS_INV[(nrm(canon(c_["usina"])), ni_)].add(str(p_))
            m_ = re.search(r"\d+\.\d+", str(c_["inv"]))
            if m_:
                INV_NUM[nrm(canon(c_["usina"]))].add(m_.group())
        for (f_, p_, u_, i_, _s) in segs:
            PIDS_INV[(nrm(u_), nrm(i_))].add(str(p_))
        # o que a régua viu por usina, inversor e dia (episódios aceitos, só dia com varredura)
        EST = defaultdict(lambda: defaultdict(set))
        MODELO = defaultdict(list)              # rótulos das strings da usina ("Ipv13", "ST 03"): o formato da citação
        for ep in aceitos:
            f_, p_, u_, i_, s_ = ep["key"]
            MODELO[nrm(u_)].append(str(s_))
            m_ = re.search(r"\d+\.\d+", str(i_))
            for sg in ep["segs"] if m_ else ():
                if sg["mins"] > 0 and not sg.get("inferido"):
                    EST[(nrm(u_), m_.group(), sg["dia"])][str(p_)].add(str(s_))
        for fontes_v in mortas_curva.values():
            for usinas_v in (fontes_v or {}).values():
                for pid_v, ent_v in (usinas_v or {}).items():
                    for r_ in ent_v.get("mortas") or []:
                        MODELO[nrm(canon(ent_v.get("usina") or pid_v))].append(str(r_.get("string")))

        def rotulo(usina, n):
            """A string citada por número, no formato que a régua usa na usina (Ipv7; ST 07 na Athon e no Banco) —
            para a mesma string de duas OS do inversor ser a mesma no 5080, que conta strings distintas."""
            mods = [x for x in MODELO.get(nrm(usina or ""), ()) if re.fullmatch(r"\D*\d+\D*", x)]
            if not mods:
                return f"Ipv{n}"
            m_ = re.search(r"\d+", mods[0])
            larg = 2 if any(re.search(r"(?<!\d)0\d", x) for x in mods) else 1
            return mods[0][:m_.start()] + str(n).zfill(larg) + mods[0][m_.end():]

        def usina_da_os(o):
            cb, pre = str(o.get("cb") or ""), str(o.get("prefixo") or "").upper()
            cands = set()
            for c_ in ([pre + cb] if pre else []) + [cb]:
                cands = us_cod.get(c_) or ig_cod.get(c_) or set()
                if cands:
                    break
            partes = (us_base.get(cb) or ig_base.get(cb) or set()) if cb else set()
            if not cands:
                cands = partes                  # o código com a parte na Info Geral ("ADT100-1"): pela base
            elif any(re.search(r"\d\s+e\s+\d", u) for u in cands) and partes - cands:
                # a linha que junta as plantas ("Boa Esperança do Sul 1 e 2", BES100) perde para as partes (BES100-1 e
                # -2), que têm o plant_id: o número do inversor escolhe a parte logo abaixo
                cands = partes - {u for u in cands if re.search(r"\d\s+e\s+\d", u)} or cands
            cands = sorted(cands)
            alvo = PREFIXO_CLIENTE.get(pre)
            if alvo:
                mesmo = [u for u in cands if _cli(cliente(u)) == alvo]
                # o prefixo da Thopen não tira usina cujo cliente o cadastro grafa diferente; o de outro cliente tira
                cands = mesmo if (mesmo or alvo != "thopen") else cands
            if len(cands) > 1 and o.get("inv"):
                cands = [u for u in cands if str(o["inv"]) in INV_NUM.get(nrm(u), ())] or cands
            return cands[0] if len(cands) == 1 else None      # na dúvida, sem usina: nunca a de outro cliente

        def _num(s_):
            m_ = re.search(r"\d+", str(s_))
            return (int(m_.group()) if m_ else 0, str(s_))

        strings_os = []
        for o in os_string:
            ev_ = str(o.get("evento") or "")[:10]
            if not (ini <= ev_ <= fim):
                continue                        # o dia do evento manda: a OS de 30/09 é de setembro
            usina, inv_n = usina_da_os(o), (str(o["inv"]) if o.get("inv") else None)
            inv_d = (inv_cadastro(usina, inv_nome(inv_n)) if usina else inv_nome(inv_n)) if inv_n else None
            pids = set(PIDS_INV.get((nrm(usina), nrm(inv_d)), ())) if (usina and inv_d) else set()
            if usina and inv_n and not pids and re.fullmatch(r"1\.\d+", inv_n):
                # o inversor de UM nível da fonte ("Inversor 5" na Aparecida 3) é o "1.5" do Fracttal (30/11/2026): o
                # plant_id sai pelo nome da fonte; o rótulo da linha segue o da OS (a chave publicada não muda)
                pids = set(PIDS_INV.get((nrm(usina), nrm(inv_cadastro(usina, inv_nome(inv_n.split(".")[1])))), ()))
            if usina and not pids and len(PIDS_USINA.get(nrm(usina), ())) == 1:
                # a usina com UM plant_id em todas as fontes lidas é ele (a Cambé, 30/11/2026: sem curva por string no
                # mês, a OS 20260 ficava sem plant_id); a de mais de um segue sem (na dúvida, sem)
                pids = set(PIDS_USINA[nrm(usina)])
            qtd, strs, origem = None, [], "sem_quantidade"
            if o.get("qtd_texto") is not None:
                qtd, origem = int(o["qtd_texto"]), "texto"
                strs = [rotulo(usina, n) for n in sorted(set(o.get("strings_texto") or []))]
            elif o.get("cit"):
                cit_ = sorted(set(o["cit"]))
                qtd, origem, strs = len(cit_), "citadas", [rotulo(usina, n) for n in cit_]
            elif ev_ <= OS_STRING_ESTIMA_ATE and usina and inv_n:
                vistos_ = EST.get((nrm(usina), inv_n, ev_)) or {}
                if vistos_:
                    strs = sorted(set().union(*vistos_.values()), key=_num)
                    qtd, origem, pids = len(strs), "estimado", set(vistos_)
            strings_os.append({"data_evento": ev_, "os": str(o.get("os") or ""), "status": o.get("status"),
                               "cliente": cliente(usina) if usina else None, "usina": usina,
                               "plant_id": next(iter(pids)) if len(pids) == 1 else None, "inversor": inv_d,
                               "strings": ", ".join(strs) or None, "qtd": qtd, "origem": origem})
        # 1 linha = OS × inversor: a OS de vários inversores (Altair 13585, seis) sai uma vez por inversor
        strings_os.sort(key=lambda x: (x["data_evento"], _num(x["os"]), x["inversor"] or ""))
        log(f"[falhas] OS de string no período: {len(strings_os)} "
            f"({dict(Counter(x['origem'] for x in strings_os))}; sem usina: {sum(1 for x in strings_os if not x['usina'])})")

    # ══ TRACKERS ═════════════════════════════════════════════════════════════════════════════
    dias_t = [x for x in sorted(trk_store) if ini <= x <= fim]
    # o último dia que o registro CLASSIFICOU: às 06:40 ninguém tem leitura suficiente e o parado de ontem segue em
    # aberto sem aviso; às 10h, a usina que ainda não foi classificada hoje leva o aviso de leitura incompleta
    ult_trk = max((x for x in dias_t if any((e or {}).get("classes") is not None for e in (trk_store[x] or {}).values())),
                  default=fim)
    trk_q = Counter()
    serie, nomes = defaultdict(dict), {}
    # SEM COMUNICAÇÃO não é parado (Levi, 01/10/2026: "alguns trackers estão como 'parados' porém ficaram sem
    # comunicação, não quero esses trackers no relatório"). Desde 08/09 o tempo real conta o tracker sem comunicação
    # travado num ângulo como parado (app._trk_promove_semcom) e o registro só guardava "parado". Setembro no PC: 5.597
    # tracker-dias parados de 559 trackers eram sem comunicação (Santa Bárbara I 1.456, TIM100 901, Barretos 710) —
    # 1.065 → 738 MWh. No dia em que ele está sem comunicação o registro não sabe dele: não é parado nem
    # volta — atravessa, como a usina que não leu. A marca vem do registro (`sem_comunicacao`, de 01/10 em diante) ou,
    # antes disso, das fotos da ronda (trk_semcom; ver app._falhas_trk_semcom_hist).
    SC, sc_fora = {}, {}
    sc_dias = set()                  # (plant_id, tracker, dia) que a régua dava parado e estava sem comunicação

    def sem_com(dia, pid, ent):
        if ent.get("sem_comunicacao") is not None:
            return {str(t) for t in ent["sem_comunicacao"]}
        hist = (trk_semcom or {}).get(dia)
        if not hist:
            return set()
        us_ = {ent.get("nome") or pid, canon(ent.get("nome") or pid)}
        cand = set(ent.get("classes") or {}) | {str(e.get("tracker")) for e in ent.get("eventos") or []}
        return {t for t in cand if any(chave_semcom(u, t) in hist for u in us_)}

    for dia in dias_t:
        for pid, ent in trk_store[dia].items():
            nomes[pid] = ent.get("nome") or pid
            SC[(pid, dia)] = sem_com(dia, pid, ent)
            cls = ent.get("classes") or {}
            evs = defaultdict(list)
            for ev in ent.get("eventos") or []:
                evs[str(ev["tracker"])].append(ev)
            for trk in set(cls) | set(evs):
                serie[(pid, trk)][dia] = {"cls": (cls.get(trk) or {}).get("status"), "evs": evs.get(trk, []),
                                         "cob": ent.get("cobertura", 0)}
    # frota vista pela plataforma no store inteiro — só para saber se a usina tem trackers (o nº dela NÃO serve de
    # divisor: o store só lista tracker com anomalia; ver o kWp típico abaixo)
    frota_store = defaultdict(set)
    for _dia, _ents in trk_store.items():
        for _pid, _e in _ents.items():
            frota_store[_pid].update((_e.get("classes") or {}).keys())
            frota_store[_pid].update(str(x["tracker"]) for x in (_e.get("eventos") or []))

    # ── a fonte de cada cadastro de tracker (revisão adversarial de 11/10/2026). O registro é um store só das quatro
    # fontes, chaveado pelo plant_id, e até 11/10 não dizia de qual fonte cada usina era: a fonte saía do tamanho do id
    # (fonte_pelo_id: até 5 dígitos = Banco). A API PV tem cadastro de 5 dígitos — no PC, de 01 a 11/10, 29: Indaiatuba
    # 1 a 4 (21480–21483), Embu Guaçu, Nova Londrina, Altair, Ceilândia II e 1, Céu Azul, Tanabi, Mandaguaçu e Canarana
    # — e eles saíam "Thopen · Banco" nos episódios, no trackers_dia e na cobertura (o Banco vai de 1 a 34); o Nexus,
    # que liga o plant_id pelo de-para do sistema, procuraria o 21480 no Banco. Vale, nesta ordem: a fonte que o
    # registro gravou (os gravadores do app, desde 11/10); o de-para da API PV (falhas_pv_dev) e o registro de strings
    # (o mesmo plant_id lido em pv/pvsb é da API PV, em pg é do Banco), quando dizem uma fonte só; e só sem nada disso,
    # o tamanho do id. O id não se repete entre as fontes (o store é chaveado por ele).
    fonte_gravada, fonte_lida = {}, defaultdict(set)
    for _dia in sorted(trk_store):
        for _pid, _e in (trk_store[_dia] or {}).items():
            if (_e or {}).get("fonte") in FONTES_TRK:
                fonte_gravada[str(_pid)] = _e["fonte"]
    for _fontes in itertools.chain(mortas_curva.values(), str_store.values()):
        for _f, _us in (_fontes or {}).items():
            _f = FONTE_SISTEMA.get(_f, _f)
            if _f in FONTES_TRK:
                for _pid in (_us or {}):
                    fonte_lida[str(_pid)].add(_f)
    for _pid in pv_dev:
        fonte_lida[str(_pid)].add("pv")

    def fonte_de(pid):
        pid = str(pid)
        if pid in fonte_gravada:
            return fonte_gravada[pid]
        lidas = fonte_lida.get(pid) or ()
        return next(iter(lidas)) if len(lidas) == 1 else fonte_pelo_id(pid)

    def inversor_de(pid, trk):
        return app._bd_trk_lookup(nomes.get(pid, ""), app._trk_id_num(trk))

    def trk_cadastro(usina):
        """Trackers da usina no cadastro: BD_Trackers, senão a Info Geral (0 = não cadastrada)."""
        uc = nrm(canon(usina))
        return len(app.BD_TRK_INV.get(app._nome_base(usina)) or {}) or IG_TRK.get(uc) or IG_TRK.get(nrm(usina)) or 0

    def kwp_cadastro(pid, trk, inversor):
        usina = nomes.get(pid, "")
        usn = app._nome_base(usina)
        kwp_inv, _, _orig = cad_inv(canon(usina), inversor or "")
        n = len((app.INV_TRK.get(usn) or {}).get(nrm(inversor or ""), []) or [])
        if kwp_inv and inversor and n:
            return kwp_inv / n, "inversor ÷ trackers do inversor"
        uc = nrm(canon(usina))
        tot = trk_cadastro(usina)
        origem = "UFV ÷ trackers da usina"
        if not tot and len(frota_store.get(pid) or ()) >= 5:
            tot, origem = len(frota_store[pid]), "UFV ÷ frota vista no store"
        ufv = CAD_UFV.get(uc) or {}
        kwp_u = ufv.get("kwp") or IG_KWP.get(uc) or IG_KWP.get(nrm(usina))
        if kwp_u and tot:
            return kwp_u / tot, origem
        return None, "sem kWp"

    # kWp típico de um tracker MEDIDO no cadastro (kWp do inversor ÷ trackers do inversor). Achado de 24/09: dividir a
    # UFV pelos trackers "vistos no store" inflava ~10× (Guatambu TRK1: 678 kWp e 27 MWh num episódio). Sem contagem
    # de frota no cadastro vale o típico, e kWp acima do teto (P95 medido, no mínimo 2× o típico) também.
    med = sorted(k for k, o in (kwp_cadastro(p_, t_, inversor_de(p_, t_)) for (p_, t_) in serie)
                 if k and o == "inversor ÷ trackers do inversor")
    KWP_TIPICO = med[len(med) // 2] if med else 50.0
    KWP_TETO = max(2 * KWP_TIPICO, med[int(len(med) * 0.95)] if med else 0)

    def kwp_tracker(pid, trk, inversor):
        k, o = kwp_cadastro(pid, trk, inversor)
        if k is None:
            return None, o
        if o == "UFV ÷ frota vista no store":
            trk_q["kWp: frota vista no store → tracker típico"] += 1
            return KWP_TIPICO, f"tracker típico da carteira ({KWP_TIPICO:.0f} kWp)"
        if k > KWP_TETO:
            trk_q["kWp acima do teto → tracker típico"] += 1
            return KWP_TIPICO, f"kWp implausível ({k:.0f}) → típico ({KWP_TIPICO:.0f} kWp)"
        return k, o

    trk_desv = []

    def trechos_do_dia(evs, col):
        """Os eventos do dia, em ordem, juntos pelo pulo de ângulo (voltou e parou de novo em até PULO_MAX_MIN) →
        [[parada, retorno | None, desvio | None, [minutos dos pulos]]]. Em dia de frota parada (`col`) o desvio não vale."""
        tre = []
        for e in sorted(evs, key=lambda e_: _hm(e_.get("parada")) or 0):
            a = _hm(e.get("parada"))
            if a is None:
                continue
            b = _hm(e.get("retorno")) if e.get("retorno") else None
            dv = None if col else e.get("desvio")
            if tre and tre[-1][1] is None:
                # o anterior não tinha retorno e o registro traz outro evento no mesmo dia: é o MESMO congelamento, lido
                # de novo (revisão de 19/12/2026: os dois entravam na parada como dois pedaços do dia, e as horas e a
                # perda do segundo até o fim do sol contavam em dobro). Vale o retorno do último.
                t_ = tre[-1]
                t_[1] = b
                if dv is not None:
                    t_[2] = max(t_[2] or 0.0, dv)
            elif tre and 0 <= a - tre[-1][1] <= PULO_MAX_MIN:
                t_ = tre[-1]
                t_[3].append(t_[1])
                t_[1] = b
                if dv is not None:
                    t_[2] = max(t_[2] or 0.0, dv)
            else:
                tre.append([a, b, dv, []])
        return tre

    def desvios_do_dia(pid, trk, usina_c, fonte, dia, evs, cls, col, tre=None):
        """As ocorrências da régua num dia que o gráfico não deu como parado → `trk_desv` (ver DESVIOS_COLS). O pulo de
        ângulo (voltou e parou de novo em até PULO_MAX_MIN) junta; a perda é a conta das paradas, sem os contadores da
        qualidade delas (o kWp acima do teto e a frota vista no store valem o típico, como lá). `tre` = os trechos já
        juntos (os que sobraram do dia depois da parada que vinha de antes); sem ele, saem de `evs`."""
        if tre is None:
            tre = trechos_do_dia(evs, col)
        if not tre:
            return
        inversor = inversor_de(pid, trk)
        k_, o_ = kwp_cadastro(pid, trk, inversor)
        kwp_t = None if k_ is None else (KWP_TIPICO if o_ == "UFV ÷ frota vista no store" or k_ > KWP_TETO else k_)
        lim_medio = app.MEDIO_DEV_MAX_THOPEN if cliente(usina_c) == "Thopen" else app.MEDIO_DEV_MAX
        for a, b, dv, pls in tre:
            fim_ = b if b is not None else fim_janela(dia)
            _x, _y, mins, _ = intersec(a, fim_, usina_c, dia)
            if mins < 30:
                # o leve (congelou menos de 30 min na janela de sol) fica fora: "a gente só vai para desvio severo"
                continue
            fator = (1 - math.cos(math.radians(min(dv, 90)))) if dv is not None else FATOR_TRK_PADRAO
            kwh = None
            if kwp_t:
                y_ = yield_dia(usina_c, dia) or YIELD_PADRAO
                kwh = round(kwp_t * y_ * (mins / 60) / (h_sol_dia(usina_c, dia) or 12.0) * fator, 1)
            dur = fim_ - a
            if pls and b is None and dur >= 90:
                # congelou, pulou de ângulo e não voltou até as 18:00: a régua só o deu como severo porque o pulo parecia
                # curso (Aparecida 3, trackers 21, 24 e 25 em 08/12/2026: 06:50–18:00 com dois pulos) = parado
                grau = "parado"
            elif b is None and dur >= DESVIO_LONGO_MIN:
                grau = "parado"                          # sem pulo: congelou 4 h ou mais e não voltou (DESVIO_LONGO_MIN)
            elif dv is None:
                grau = "sem_ref"
            elif dv < lim_medio and any(j0 <= a and fim_ <= j1 for j0, j1 in app.MEDIO_JANELAS):
                grau = "medio"
            else:
                grau = "severo"
            trk_desv.append([fonte, str(pid), usina_c, str(trk), inversor or "", dia, _fmt(a),
                             _fmt(b) if b is not None else "", round(mins / 60, 2), kwh,
                             None if dv is None else round(dv, 1), grau, [_fmt(m) for m in pls], cls or ""])

    # dia em que a maioria da frota ficou parada (FRAC_FROTA_PARADA): o desvio desse dia não diz se o tracker está no
    # alvo. A frota é o cadastro ou, se maior, a vista no mês — o registro só guarda tracker com anomalia.
    # `frota_dia` guarda os parados e a frota de cada dia assim e vai no pacote (`trackers.frota_parada`, 14/12/2026): a
    # Sala junta num evento da usina os trackers que pararam NESSE dia. A marca da linha ("maioria da frota parada") só
    # diz que o episódio passou por um dia assim, não qual — em dezembro, 26 trackers parados havia dias a levavam por um
    # dia do meio (SMP100: 5 parados havia 13 dias).
    coletiva, frota_dia = set(), {}
    ult_cls = {}                      # planta → o último dia que o registro classificou (ver `segue`, no pacote)
    for dia in dias_t:
        for pid, ent in trk_store[dia].items():
            if (ent or {}).get("classes") is not None:
                ult_cls[pid] = dia
            n_par = sum(1 for t_, c in (ent.get("classes") or {}).items()
                        if (c or {}).get("status") == "parado" and t_ not in SC.get((pid, dia), ()))   # sem comunicação não
            n_frota = max(trk_cadastro(nomes.get(pid, "")), len(frota_store.get(pid) or ()))
            if n_par and n_par >= FRAC_FROTA_PARADA * n_frota:
                coletiva.add((pid, dia))
                frota_dia[(pid, dia)] = (n_par, n_frota)

    # crônico = o book da plataforma diz que o tracker já estava parado ANTES do período
    antes = set()
    for _f, _ent in (book or {}).items():
        for r in _ent.get("rows") or []:
            if str(r.get("inicio") or "") < ini and (r.get("aberta") or str(r.get("fim") or "") >= ini):
                antes.add((r.get("usina"), str(r.get("tracker"))))

    trk_rows = []
    # a ocorrência por DIA (análise de performance, 08/10/2026: "acho que eles esperam algo sobre dias também"):
    # (fonte, pid, usina, dia) → os trackers dos episódios que ficam (nem descartados nem desconsiderados) parados nesse
    # dia, só no dia em que a usina comunicou ("sim") ou no dia que a geração ainda não cobre — o corrente, ou o que
    # acabou de fechar no relógio — sem outra prova ("sem prova" — decisão do orquestrador: conta)
    trk_dia = defaultdict(lambda: {"com": None, "trk": set()})
    for (pid, trk), por_dia in serie.items():
        usina = nomes.get(pid, "")
        usina_c = canon(usina)
        fonte = fonte_de(pid)
        aberto = None

        def fecha(ep, fim_dia, fim_min, motivo, fim_txt=None, extra=None, pid=pid, trk=trk, usina_c=usina_c, fonte=fonte):
            """fim_txt = só a DATA da volta, quando o registro não guarda a hora (voltou num dia que a régua não viu)."""
            inversor = inversor_de(pid, trk)
            kwp_t, orig = kwp_tracker(pid, trk, inversor)
            desv = max([v for v in ep["desvios"] if v is not None], default=None)   # dia de frota parada entra como None
            if desv is not None and desv < 2.0 and not ep.get("coletiva"):
                # "parado" na posição certa o episódio todo, com a frota girando: não é falha e não perde energia.
                # A regra nasceu da Santa Bárbara I (24/09 16:50, 52 trackers com desvio 0,0°) lida como "não se moveram
                # no fim da tarde" — e estava errada: ela tem os 52 parados em 0,0° todo dia desde pelo menos 19/09 (sem
                # comunicação no tempo real); o desvio era 0 porque a frota inteira parou junto. Dia assim não descarta.
                trk_q["descartado: no alvo o episódio todo (desvio < 2°)"] += 1
                return
            fator = (1 - math.cos(math.radians(min(desv, 90)))) if desv is not None else FATOR_TRK_PADRAO
            perda, hs = 0.0, 0.0
            flags = {motivo} if motivo else set()
            if extra:
                flags.add(extra)
            flags |= ep.get("extras") or set()
            if kwp_t is None:
                flags.add("sem kWp")
            elif orig != "inversor ÷ trackers do inversor":
                flags.add("kWp: " + orig)
            if desv is None:
                flags.add("sem ângulo (fator 25%)")
            if not inversor:
                flags.add("sem inversor no BD_Trackers")
            if ep.get("coletiva"):
                flags.add("maioria da frota parada (sem referência de ângulo)")
            if ep.get("sc_meio") or ep.get("sc_desde"):
                flags.add("sem comunicação em parte do episódio")       # esses dias não contam perda
            por_dia = []                         # (dia, de, até, horas, kWh) de cada dia: o drill diário da tela
            # O FATOR É O DO DIA (régua das ocorrências, 19/12/2026). O fator saía do maior desvio do EPISÓDIO e valia
            # para todos os dias dele. Com a parada que não se parte mais sem a volta lida, o episódio ficou longo, e um
            # dia de desvio alto multiplicava a perda do mês inteiro: CPP100, Tracker 41, novembro, 10,9 h por dia, de
            # 100 para 401 kWh em cada um dos dias (+21% na perda de trackers do mês, com 3% a mais de horas). Cada dia
            # perde pelo desvio que teve; o dia sem ângulo lido (frota parada junto) fica com o do episódio.
            dv_dia = {}
            if NOVA:
                for (dd, _x, _y), dv_ in zip(ep["dias"], ep["desvios"]):
                    if dv_ is not None and dv_ > dv_dia.get(dd, -1.0):
                        dv_dia[dd] = dv_
            for dd, x, y in ep["dias"]:
                mins = max(0, y - x)
                hs += mins / 60
                p_dia = 0.0
                if kwp_t:
                    y_ = yield_dia(usina_c, dd)
                    if y_ is None:
                        y_ = YIELD_PADRAO
                        flags.add("sem geração no dia (4,5 kWh/kWp)")
                    f_dia = (1 - math.cos(math.radians(min(dv_dia[dd], 90)))) if dd in dv_dia else fator
                    p_dia = kwp_t * y_ * (mins / 60) / (h_sol_dia(usina_c, dd) or 12.0) * f_dia
                    perda += p_dia
                por_dia.append((dd, x, y, mins / 60, p_dia))
            if hs * 60 < 30:
                trk_q["descartado: < 30 min na janela solar"] += 1
                return
            # dias do episódio em que a USINA comunicou (o Dashboard Thopen só conta o tracker parado com ela lendo)
            dias_com = sum(1 for dd, _x, _y in ep["dias"] if usina_comunicou(usina_c, dd))
            dias_sp = sum(1 for dd, _x, _y in ep["dias"] if dia_sem_prova(usina_c, dd))
            # a chave segue a fonte pelo tamanho do id (fonte_pelo_id): é o identificador que o analista desconsiderou
            # ("pg|21480|..." para a Indaiatuba 1) e que a tela devolve — não a fonte da linha
            chave = chave_trk(fonte_pelo_id(pid), pid, trk, ep["ini_dia"])
            for dd, _x, _y in ep["dias"] if chave not in desc_trk else ():
                com_ = "sim" if usina_comunicou(usina_c, dd) else ("sem prova" if dia_sem_prova(usina_c, dd) else None)
                if com_:                         # a usina muda nesse dia: "essa ocorrência é ignorada" (Levi)
                    td_ = trk_dia[(fonte, str(pid), usina_c, dd)]
                    td_["com"] = com_
                    td_["trk"].add(str(trk))
            if chave in desc_trk:
                trk_q["desconsiderado pelo analista"] += 1
            # O dia a dia da parada, para o drill da tela (Levi, 20/10/2026: "para ocorrências com mais de um dia quero que
            # ao clicar na linha abra um drill mostrando o acompanhamento diário e a duração (...) faça algo parecido com
            # os trackers!"). É o que esta conta já fazia e jogava fora: [dia, de, até, horas de sol paradas, kWh, a usina
            # comunicou no dia]. Horas e kWh repartidos pelas somas acumuladas arredondadas (_reparte): os dias somam o
            # h_sol e o perda_kwh da linha, sem sobra de arredondamento. O dia em que o TRACKER ficou sem comunicação não
            # está aqui (atravessa, como na perda); "sem comunicação" é a USINA sem prova de que leu ou gerou no dia
            # fechado (a régua do dias_comunicou e do trackers_dia). Fica fora do workbook: falhas_publicar escreve
            # colunas explícitas.
            h_rep, p_rep = _reparte([d_[3] for d_ in por_dia], 2), _reparte([d_[4] for d_ in por_dia], 1)
            dias_ep = [[dd, _fmt(x), _fmt(y), h_rep[i], p_rep[i],
                        "sim" if usina_comunicou(usina_c, dd) else ("sem prova" if dia_sem_prova(usina_c, dd)
                                                                    else "sem comunicação")]
                       for i, (dd, x, y, _h, _p) in enumerate(por_dia)]
            (trk_desc if chave in desc_trk else trk_rows).append({
                             "chave": chave, "fonte": fonte, "plant_id": pid, "cliente": cliente(usina_c), "usina": usina_c,
                             "tracker": trk,
                             "inversor": inversor or "", "inicio": f"{ep['ini_dia']} {_fmt(ep['ini_min'])}",
                             "fim": fim_txt or (f"{fim_dia} {_fmt(fim_min)}" if fim_min is not None else None),
                             "h_sol": round(hs, 2), "desvio_pico": desv, "fator": round(fator, 3),
                             "kwp_tracker": round(kwp_t or 0, 2), "perda_kwh": round(perda, 1),
                             "cronico": (usina_c, trk) in antes and ep["ini_dia"] <= ini,
                             "visto_ate": ep["dias"][-1][0], "sem_com_desde": ep.get("sc_fim"),
                             # O ESTADO, decidido aqui (19/12/2026; ver EST_*): tela e sino só leem. A parada que ficou
                             # muda (sem_comunicacao) e a da usina que não foi mais lida (sem_noticia) não são "parado em
                             # aberto": em 18/12 11:12 eram 51 trackers com a parada E o sem comunicação abertos
                             **({"estado": (EST_VOLTOU if (fim_txt or fim_min is not None) else EST_SEM_COM
                                            if ep.get("sc_fim") else EST_SEM_NOTICIA if ep.get("sem_noticia") else EST_ABERTO),
                                 # a perda de cada dia sai do desvio DAQUELE dia; o `fator` da linha é o do pico
                                 "fator_por_dia": True} if NOVA else {}),
                             "dias_comunicou": dias_com, "dias_sem_prova": dias_sp,
                             "flags": sorted(flags), "dias": dias_ep})

        def ddmm(d):
            return f"{d[8:10]}/{d[5:7]}"

        for dia in dias_t:
            if ((trk_store.get(dia) or {}).get(pid) or {"classes": {}}).get("classes") is None:
                # o registro leu a usina mas não a classificou (cobertura < 0,5 da janela, ou a régua falhou): não diz
                # nada sobre o tracker — atravessa. MAB100, 28/09, cobertura 0,43: fechava tudo "voltou (hora não
                # registrada)" com 9 parados no tempo real
                continue
            info = por_dia.get(dia)
            if trk in SC.get((pid, dia), ()):
                if info is not None and info["cls"] == "parado":
                    sc_dias.add((str(pid), str(trk), dia))
                    trk_q["sem comunicação no dia: fora"] += 1
                    a_ = sc_fora.setdefault((fonte, pid, trk), {"fonte": fonte, "plant_id": pid, "usina": usina_c,
                                                                 "tracker": trk, "dias": 0, "de": dia, "ate": dia})
                    a_["dias"] += 1
                    a_["ate"] = dia
                if aberto is not None and not aberto.get("sc_desde"):
                    aberto["sc_desde"] = dia
                continue
            col = (pid, dia) in coletiva
            if info is None:
                # a usina tem leitura no dia e o tracker não entrou em classe nenhuma: a régua não o viu parado — ele
                # voltou nesse dia, numa hora que o registro não guarda (MAB200 Tracker 103, 25/09: parado de 05 a
                # 08/09, a tela dizia "voltou 08/09 17:38"; na curva ele voltou em 09/09, entre 16:45 e 17:00)
                u = (trk_store.get(dia) or {}).get(pid) or {}
                if aberto is not None and (u.get("cobertura") or 0) > 0:
                    trk_q["fechado: voltou num dia sem parada (hora não registrada)"] += 1
                    fecha(aberto, None, None, f"voltou em {ddmm(dia)} (hora não registrada)", fim_txt=dia)
                    aberto = None
                continue
            if info["cob"] == 0:
                continue                                  # a usina não leu nada no dia: atravessa (regra da base)
            if NOVA:
                # ── A RÉGUA DAS OCORRÊNCIAS (19/12/2026): a parada só fecha com volta LIDA ─────────────────────────────
                # O que saía: (1) "voltou em DD e parou de novo às HH:MM" quando a parada do dia era lida depois das
                # 09:00 (2.466 linhas de dezembro partidas assim): o registro acha o congelamento quando a frota se
                # afasta do ângulo travado, e isso pode ser às 10:30 sem o tracker ter se mexido; sem prova de volta é a
                # MESMA parada, com a marca "volta não comprovada". (2) "saiu: severo" no dia em que a régua do gráfico
                # não deu parado: em 648 das 1.818 paradas fechadas assim o trecho desse dia começava até as 09:00
                # (mediana 08:10), a manhã da mesma parada; esse dia aparecia como parado (a linha ia até ele) e como
                # atraso severo (o desvio). Agora o trecho que começa até as 09:00 é da parada: com retorno lido antes
                # das 17:00 ela fecha nessa hora; sem retorno, segue. (3) o pulo de ângulo (nova parada até 20 min
                # depois da volta) partia a linha aqui e a tela juntava só nos cards: Tupi Paulista, Tracker 3.40, 18/12,
                # eram 4 linhas na Lista, 2 nos cards e 1 no sino.
                parado = info["cls"] == "parado"
                tre = trechos_do_dia(info["evs"], col)
                if parado:
                    if not tre:
                        _ir = _hm(((trk_store.get(dia) or {}).get(pid) or {}).get("inicio_rastreio") or "")
                        tre = [[max(JAN_INI, _ir) if _ir is not None else JAN_INI, None, None, []]]
                    if tre[-1][1] is not None:
                        # a classe do DIA é "parado": a "volta" do último trecho não é volta (Barretos 2, 28/09)
                        trk_q["volta do último evento ignorada: a classe do dia é parado"] += 1
                        tre[-1][1] = None
                    for a, b, dv, pls in tre:
                        x, y, _m, _ = intersec(a, b if b is not None else fim_janela(dia), usina_c, dia)
                        if aberto is not None:
                            if a > VOLTA_DE_MANHA_ATE:
                                trk_q["mesma parada: volta não comprovada (parada lida depois das 09:00)"] += 1
                                aberto.setdefault("extras", set()).add("volta não comprovada")
                            aberto["dias"].append((dia, x, y))
                            aberto["desvios"].append(dv)
                            aberto["coletiva"] = aberto.get("coletiva") or col
                            if aberto.pop("sc_desde", None):     # voltou a comunicar parado: o meio não conta
                                aberto["sc_meio"] = True
                            if b is not None:
                                trk_q["fechado: voltou a girar"] += 1
                                fecha(aberto, dia, y, None)
                                aberto = None
                            continue
                        ep = {"ini_dia": dia, "ini_min": x, "dias": [(dia, x, y)], "desvios": [dv], "coletiva": col}
                        if b is None:
                            aberto = ep
                        else:
                            trk_q["fechado: voltou a girar"] += 1
                            fecha(ep, dia, y, None)
                    continue
                cls_dia = str(info["cls"] or "normal")
                if aberto is not None:
                    tr0 = tre[0] if tre else None
                    if tr0 is not None and tr0[0] <= VOLTA_DE_MANHA_ATE:
                        a, b, dv, _pls = tr0
                        tre = tre[1:]
                        segue = b is None or b >= VOLTA_LIDA_ATE
                        x, y, _m, _ = intersec(a, fim_janela(dia) if segue else b, usina_c, dia)
                        aberto["dias"].append((dia, x, y))
                        aberto["desvios"].append(dv)
                        aberto["coletiva"] = aberto.get("coletiva") or col
                        if aberto.pop("sc_desde", None):
                            aberto["sc_meio"] = True
                        if segue:
                            trk_q["segue parado: dia de outra classe com a parada desde cedo até o fim"] += 1
                        else:
                            trk_q["fechado: voltou a girar (no dia em que a classe mudou)"] += 1
                            fecha(aberto, dia, y, None, extra=f"a classe do dia {ddmm(dia)} foi {cls_dia}")
                            aberto = None
                    else:
                        # andou de manhã, em hora que o registro não guarda: a parada acaba neste dia, sem hora
                        trk_q["fechado: virou " + cls_dia] += 1
                        fecha(aberto, None, None, "saiu: " + cls_dia, fim_txt=dia)
                        aberto = None
                if tre:
                    desvios_do_dia(pid, trk, usina_c, fonte, dia, (), info["cls"], col, tre=tre)
                continue
            parado = info["cls"] == "parado"
            evs = sorted(info["evs"], key=lambda e: _hm(e.get("parada")) or 0)
            if not parado and evs:
                desvios_do_dia(pid, trk, usina_c, fonte, dia, evs, info["cls"], col)
            if aberto is not None and not parado:
                # A RÉGUA DO LEVI: começou parado e no dia seguinte a plataforma o classifica como severo/médio/leve
                # (ou normal) → saiu da visão de parados, nesse dia, em hora que o registro não guarda
                trk_q["fechado: virou " + str(info["cls"] or "normal")] += 1
                fecha(aberto, None, None, "saiu: " + str(info["cls"] or "normal"), fim_txt=dia)
                aberto = None
            if not parado:
                continue
            if not evs:
                # classe "parado" sem evento no dia (amplitude baixa, sem onset achado): conta parado desde o início do
                # rastreio da frota, que o registro guarda (27/11/2026: a Sete Lagoas abria às 06:00, com a frota ainda
                # no batente da manhã); registro de antes, sem ele: 06:00, como era
                _ir = _hm(((trk_store.get(dia) or {}).get(pid) or {}).get("inicio_rastreio") or "")
                evs = [{"parada": _fmt(max(JAN_INI, _ir) if _ir is not None else JAN_INI), "retorno": None,
                        "desvio": None}]
            evs = [e for e in evs if _hm(e.get("parada")) is not None]
            for i_ev, ev in enumerate(evs):
                a = _hm(ev.get("parada"))
                b = _hm(ev.get("retorno")) if ev.get("retorno") else None
                if b is not None and i_ev == len(evs) - 1:
                    # a classe do DIA é "parado" — a régua do tempo real — e ela só fica assim se o tracker não retomou o
                    # curso: a "volta" do último evento não é volta. Barretos 2, 28/09: leitura que teleporta (172°,
                    # 8·10¹¹°) fechava 21 trackers "voltou a girar 09:10", parados no tempo real
                    trk_q["volta do último evento ignorada: a classe do dia é parado"] += 1
                    b = None
                dv = None if col else ev.get("desvio")
                if aberto is not None:
                    # episódio vindo de trás: a parada da manhã (≤ 09:00) é continuação; se voltou hoje, fecha no retorno
                    if a <= 9 * 60 and b is None:
                        x, y, _m, _ = intersec(a, fim_janela(dia), usina_c, dia)
                        aberto["dias"].append((dia, x, y))
                        aberto["desvios"].append(dv)
                        aberto["coletiva"] = aberto.get("coletiva") or col
                        if aberto.pop("sc_desde", None):         # voltou a comunicar parado: o meio não conta
                            aberto["sc_meio"] = True
                        continue
                    if a <= 9 * 60 and b is not None:
                        x, y, _m, _ = intersec(a, b, usina_c, dia)
                        aberto["dias"].append((dia, x, y))
                        aberto["desvios"].append(dv)
                        aberto["coletiva"] = aberto.get("coletiva") or col
                        if aberto.pop("sc_desde", None):         # voltou a comunicar parado: o meio não conta
                            aberto["sc_meio"] = True
                        trk_q["fechado: voltou a girar"] += 1
                        fecha(aberto, dia, y, None)
                        aberto = None
                        continue
                    # parada nova depois das 09:00: ele se mexeu de manhã (hora não registrada) e parou de novo
                    trk_q["fechado: voltou e parou de novo no mesmo dia"] += 1
                    fecha(aberto, None, None, f"voltou em {ddmm(dia)} e parou de novo às {_fmt(a)}", fim_txt=dia)
                    aberto = None
                x, y, _m, _ = intersec(a, b if b is not None else fim_janela(dia), usina_c, dia)
                ep = {"ini_dia": dia, "ini_min": x, "dias": [(dia, x, y)], "desvios": [dv], "coletiva": col}
                if b is None:
                    aberto = ep
                else:
                    trk_q["fechado: voltou a girar"] += 1
                    fecha(ep, dia, y, None)
        if aberto is not None:
            sc_d = aberto.pop("sc_desde", None)
            if sc_d:
                # parado de verdade até ficar sem comunicação: não voltou (não há notícia) e também não "segue parado" —
                # ninguém sabe; a perda é só a dos dias em que ele comunicava. Sai das contas de em aberto (aba e
                # semanal) pelo `sem_com_desde`; o `visto_ate` é o último dia em que o viram parado (Santa Bárbara I,
                # 21–27/09: 52 trackers sem comunicação a semana toda contavam como parados no relatório semanal)
                trk_q["em aberto: sem comunicação do tracker depois"] += 1
                aberto["sc_fim"] = sc_d
                fecha(aberto, None, None, "em aberto", extra=f"sem comunicação do tracker desde {ddmm(sc_d)}")
            elif NOVA:
                # SEM NOTÍCIA pela leitura da PRÓPRIA planta (19/12/2026). O "último dia classificado" era um só para as
                # quatro fontes: às 11:12 de 18/12, com a API PV já classificada no dia, a Salto Pirapora 3 (20 trackers),
                # a Ipixuna 1 (15) e as Araçoiaba 1 e 2 (10), que estavam lendo, levaram "sem dado da usina desde 17/12".
                # Agora: a planta com leitura depois do último dia parado e ainda sem classe só é "leitura incompleta" se
                # o dia sem classe já fechou; hoje sem classe ainda é a manhã normal. Sem leitura nenhuma depois, com o
                # registro seguindo para as outras, é "sem dado da usina". Os dois saem do "parado em aberto".
                d_ult = aberto["dias"][-1][0]
                leu = [d for d in dias_t if d > d_ult and (((trk_store.get(d) or {}).get(pid) or {}).get("cobertura") or 0) > 0]
                if d_ult >= ult_trk:
                    txt = None                 # ninguém foi classificado depois: é o registro que está atrás, sem aviso
                elif any(d < hoje for d in leu):
                    txt = "leitura incompleta da usina"
                elif not leu and _prox(d_ult) < hoje:
                    txt = "sem dado da usina"
                else:
                    txt = None
                if txt:
                    trk_q[f"em aberto: {txt} depois"] += 1
                    aberto["sem_noticia"] = d_ult
                    fecha(aberto, None, None, "em aberto", extra=f"{txt} desde {ddmm(d_ult)}")
                else:
                    trk_q["em aberto no fim do período"] += 1
                    fecha(aberto, None, None, "em aberto")
            elif aberto["dias"][-1][0] >= ult_trk:
                trk_q["em aberto no fim do período"] += 1
                fecha(aberto, None, None, "em aberto")
            else:
                # a usina não foi classificada depois do último dia parado: sem notícia, segue em aberto (a regra das
                # strings). Leu e não deu para classificar = leitura incompleta; não leu nada = sem dado
                d_ult = aberto["dias"][-1][0]
                leu = any(((trk_store.get(d) or {}).get(pid) or {}).get("cobertura") for d in dias_t if d > d_ult)
                txt = "leitura incompleta da usina" if leu else "sem dado da usina"
                trk_q[f"em aberto: {txt} depois"] += 1
                fecha(aberto, None, None, "em aberto", extra=f"{txt} desde {ddmm(d_ult)}")
    # o "desde" casa pelo plant_id e o tracker, sem a fonte: o id não se repete entre as fontes (o registro é um store
    # só, chaveado por ele) e o mês anterior pode ter sido montado com a fonte pelo tamanho do id — setembro, montado em
    # 02/10 e não mais remontado, tem o 21480 da API PV como Banco
    ant_t = {(str(p_), str(t_)): v for (f_, p_, t_), v in ((abertos_antes or {}).get("trackers") or {}).items()}
    for r in trk_rows:
        a = _hm(r["inicio"][11:16])
        v = ant_t.get((str(r["plant_id"]), str(r["tracker"])))
        # a parada da manhã é continuação. Na régua nova, a lida depois das 09:00 também (a mesma regra do meio do mês:
        # sem volta lida é a MESMA parada), com a marca "volta não comprovada"
        if v and r["inicio"][:10] == ini and a is not None and (a <= 9 * 60 or NOVA):
            if a > 9 * 60:
                r["flags"] = sorted(set(r["flags"]) | {"volta não comprovada"})
            r["desde"] = v
            r["flags"] = sorted(set(r["flags"]) | {f"vem do mês anterior (desde {v[8:10]}/{v[5:7]} {v[11:16]})"})
    # ── A CLASSE ÚNICA DO TRACKER-DIA (CLASSE_ORDEM) ────────────────────────────────────────────────────────────────
    # Sai dos episódios que ficaram (cada dia da linha é "parado"), dos desvios do dia (o grau; o "parado" deles é o que
    # congelou e não voltou até as 18:00) e dos dias mudos. O desvio de um tracker-dia que é parado ganha a classe
    # "parado" na última coluna: a tela o mostra dentro da parada e não o conta no atraso severo.
    cls_td = {}
    for k_ in sc_dias:
        cls_td[k_] = "sem_comunicacao"
    for r in trk_rows:
        for d_ in r["dias"]:
            k_ = (str(r["plant_id"]), str(r["tracker"]), d_[0])
            if CLASSE_ORDEM["parado"] < CLASSE_ORDEM.get(cls_td.get(k_), 9):
                cls_td[k_] = "parado"
    for dv_ in trk_desv:
        k_ = (dv_[1], dv_[3], dv_[5])
        if CLASSE_ORDEM.get(dv_[11], 9) < CLASSE_ORDEM.get(cls_td.get(k_), 9):
            cls_td[k_] = dv_[11]
    for dv_ in trk_desv:
        dv_.append(cls_td.get((dv_[1], dv_[3], dv_[5])) if NOVA else dv_[11])
    fonte_td = {}
    for r in trk_rows:
        fonte_td[str(r["plant_id"])] = r["fonte"]
    for dv_ in trk_desv:
        fonte_td.setdefault(dv_[1], dv_[0])
    dia_classe = sorted(([fonte_td.get(p_) or fonte_de(p_), p_, t_, d_, c_] for (p_, t_, d_), c_ in cls_td.items()),
                        key=lambda x: (x[3], x[0], x[1], _ord(x[2])))
    classes_dia = defaultdict(Counter)       # dia → {classe: trackers}: os KPIs do dia, disjuntos por construção
    for _f, _p, _t, d_, c_ in dia_classe:
        classes_dia[d_][c_] += 1
    trackers_dia = sorted(({"dia": k[3], "fonte": k[0], "plant_id": k[1], "usina": k[2], "cliente": cliente(k[2]),
                            "trackers": ", ".join(sorted(v["trk"], key=_ord)), "qtd": len(v["trk"]), "comunicou": v["com"]}
                           for k, v in trk_dia.items()), key=lambda r: (r["dia"], r["usina"], r["fonte"], r["plant_id"]))
    log(f"[falhas] trackers: {len(trk_rows)} episódios ({time.time()-t0:.0f}s)")

    def resumo(rows, chave):
        agg = defaultdict(lambda: {"n": 0, "kwh": 0.0, "h": 0.0})
        for r in rows:
            a = agg[r[chave] or "—"]
            a["n"] += 1
            a["kwh"] += r["perda_kwh"]
            a["h"] += r["h_sol"]
        return sorted(({"k": k, **v} for k, v in agg.items()), key=lambda x: -x["kwh"])

    # SOMBRA (29/09/2026): o trecho que entrou ou saiu em rampa não é falha (falhas.avaliar_dia, MAB100 ST07 em 02 e
    # 12/09, o Fusion mostrava a string boa) — fica listado para quem quiser conferir, fora dos episódios e do kWh
    sombras_info = []
    # um dia aberto por vez (`dias_em_bloco`): o sorted() dos itens abriria o registro inteiro de uma vez
    for dia_s in sorted(mortas_curva):
        if ini <= dia_s <= fim:
            for fonte_s, usinas_s in mortas_curva[dia_s].items():
                for pid_s, ent_s in usinas_s.items():
                    for x in ent_s.get("sombras") or []:
                        if (fonte_s, str(pid_s), dia_s, x.get("inversor"), x.get("string"), x.get("saiu")) in sombra_falha:
                            continue
                        sombras_info.append({"fonte": fonte_s, "plant_id": pid_s, "usina": canon(ent_s.get("usina") or pid_s),
                                             "dia": dia_s, **x})
    for dia_s, lst_s in sorted(dias_2c.items()):
        for u_s, usina_s, res_s in lst_s:
            for x in res_s.get("sombras") or []:
                sombras_info.append({"fonte": "owen", "plant_id": u_s, "usina": canon(usina_s), "dia": dia_s, **x})
    if sombras_info:
        str_q["sombra (entrou ou saiu em rampa): fora"] = len(sombras_info)

    # ── cobertura do mês (08/10/2026): quem a plataforma MEDIU, com ou sem falha. Sem ela, a usina sem linha nos
    # episódios sairia "0 falhas" no dashboard do cliente — e pode ser usina que a plataforma nem monitora.
    # 1 linha = SISTEMA × plant_id (revisão adversarial de 11/10/2026): a String Box entra na linha da API PV
    # (FONTE_SISTEMA) e o tracker vai pela fonte do cadastro (fonte_de). Em outubro, no PC, 32 plant_ids saíam em duas
    # linhas, cada uma com um 0 falso (21480: Banco com 0 dia de strings e 3 de trackers, API PV com 10 e 0). E o 0 é
    # "olhou e não houve leitura": a régua que nem registrou o cadastro no mês (a de trackers na usina sem tracker
    # monitorado, a de strings na que só tem tracker) fica VAZIA — não medido —, nunca 0
    cob, olhou = {}, defaultdict(set)            # olhou: (sistema, plant_id) → as réguas que o registraram no mês

    def _cob(fonte, pid, usina):
        fonte = FONTE_SISTEMA.get(fonte, fonte)
        return cob.setdefault((fonte, str(pid)), {"fonte": fonte, "plant_id": str(pid), "usina": canon(usina),
                                                  "s": set(), "t": set()})

    def _olhou(fonte, pid, regua):
        olhou[(FONTE_SISTEMA.get(fonte, fonte), str(pid))].add(regua)
    for dia_c in [x for x in sorted(mortas_curva) if ini <= x <= fim]:
        for fonte_c, usinas_c in (mortas_curva[dia_c] or {}).items():
            for pid_c, ent_c in (usinas_c or {}).items():
                _olhou(fonte_c, pid_c, "s")              # registro sem produção (madrugada, Céu Azul) = olhou, 0 dia
                if ent_c.get("vivas") or ent_c.get("mortas"):
                    _cob(fonte_c, pid_c, ent_c.get("usina") or pid_c)["s"].add(dia_c)
    for dia_c in [x for x in sorted(str_store) if ini <= x <= fim]:     # o store das quedas também é medição
        for fonte_c, usinas_c in (str_store[dia_c] or {}).items():
            if fonte_c == "owen":
                continue                                                 # a 2C vem da curva (dias_2c, abaixo)
            for pid_c, ent_c in (usinas_c or {}).items():
                _olhou(fonte_c, pid_c, "s")
                _cob(fonte_c, pid_c, ent_c.get("usina") or pid_c)["s"].add(dia_c)
    for dia_c, lst_c in dias_2c.items():
        for u_c, usina_2c, res_c in lst_c:
            _olhou("owen", u_c, "s")
            if res_c.get("vivas") or res_c.get("mortas"):
                _cob("owen", u_c, usina_2c)["s"].add(dia_c)
    for dia_c in dias_t:
        for pid_c, ent_c in (trk_store.get(dia_c) or {}).items():
            _olhou(fonte_de(pid_c), pid_c, "t")          # lido sem classificar, ou sem cobertura = olhou, 0 dia
            if ent_c.get("classes") is not None and (ent_c.get("cobertura") or 0) > 0:
                _cob(fonte_de(pid_c), pid_c, nomes.get(pid_c) or pid_c)["t"].add(dia_c)
    _d0 = ler_data(ini, "%Y-%m-%d")
    todos_dias = [(_d0 + timedelta(days=i)).strftime("%Y-%m-%d")
                  for i in range((ler_data(fim, "%Y-%m-%d") - _d0).days + 1)]
    # primeiro_dia não vai para a planilha: é a ordem da aba `cobertura` (falhas_publicar), para o cadastro que aparece
    # no meio do mês entrar no fim, como os episódios pela data de início
    cobertura = sorted(({"fonte": c["fonte"], "plant_id": c["plant_id"], "usina": c["usina"],
                         "cliente": cliente(c["usina"]),
                         "dias_strings": len(c["s"]) if "s" in olhou[k] else None,
                         "dias_trackers": len(c["t"]) if "t" in olhou[k] else None,
                         "dias_comunicou": sum(1 for d_ in todos_dias if usina_comunicou(c["usina"], d_)),
                         "primeiro_dia": min(c["s"] | c["t"])}
                        for k, c in cob.items()), key=lambda c: (c["usina"], c["fonte"], c["plant_id"]))
    return {"periodo": [ini, fim], "gerado_em": agora.strftime("%Y-%m-%d %H:%M"),
            # a régua das ocorrências deste pacote (REGUA_OCORR ou "antiga"): tela e sino só confiam no `estado` com ela
            "regua_ocorr": regua_ocorr,
            "strings": {"rows": str_rows, "episodios": str_ep, "desconsideradas": str_desc, "qualidade": dict(str_q),
                        # quantas quedas em cada estado: o número que a Sala, o sino e o relatório têm de repetir
                        "estados": dict(Counter(e_["estado"] for e_ in str_ep if e_.get("estado"))),
                        "entradas_vazias": vazias_info,
                        "entradas_inexistentes": sorted(inexist.values(),
                                                        key=lambda v: (v["usina"], v["inversor"], v["string"])),
                        "pv_potencia_fora": pot_fora["usinas-dia"],
                        "sombras": sombras_info,
                        "por_cliente": resumo(str_rows, "cliente")[:12], "por_usina": resumo(str_rows, "usina")[:25],
                        "parcial": sorted(list(x) for x in parcial), "massa": {f"{d_}|{f_}": v for (d_, f_), v in massa.items()},
                        "dias_registrados": sorted(d_ for d_ in set().union(*dias_fonte.values()) if ini <= d_ <= fim)
                        if dias_fonte else [],
                        "dias_com_vivas": sorted(d_ for d_ in dias_vivas if ini <= d_ <= fim)},
            "trackers": {"rows": trk_rows, "desconsideradas": trk_desc, "qualidade": dict(trk_q),
                         # o app tira daqui e publica à parte (falhas_desvios_AAAA-MM.json): só a visão em cards lê
                         "desvios": sorted(trk_desv, key=lambda d_: (d_[5], d_[6], d_[2], d_[3])),
                         # `segue` (14/12/2026, as Ocorrências da Sala): ainda mudo no último dia em que o registro
                         # CLASSIFICOU a planta. Comparar com hoje dava "voltou" para a frota inteira toda manhã,
                         # antes de o registro do dia ter leitura para classificar
                         "sem_comunicacao": sorted((dict(v, segue=v["ate"] == ult_cls.get(v["plant_id"]))
                                                    for v in sc_fora.values()),
                                                   key=lambda v: (v["usina"], str(v["tracker"]))),
                         # os dias em que a régua deu metade ou mais da frota como parada, por planta (ver `frota_dia`)
                         "frota_parada": sorted(({"dia": d_, "fonte": fonte_de(p_), "plant_id": p_,
                                                  "usina": canon(nomes.get(p_, "")), "cliente": cliente(canon(nomes.get(p_, ""))),
                                                  "parados": n_, "frota": f_}
                                                 for (p_, d_), (n_, f_) in frota_dia.items()),
                                                key=lambda v: (v["dia"], v["usina"], str(v["plant_id"]))),
                         "por_cliente": resumo(trk_rows, "cliente")[:12],
                         "por_usina": resumo(trk_rows, "usina")[:25],
                         # a classe única de cada tracker-dia não normal e a soma por dia (ver CLASSE_ORDEM)
                         "dia_classe": {"cols": ["fonte", "plant_id", "tracker", "dia", "classe"], "rows": dia_classe},
                         "classes_dia": {d_: dict(c_) for d_, c_ in sorted(classes_dia.items())},
                         "estados": dict(Counter(r_["estado"] for r_ in trk_rows if r_.get("estado")))},
            "cobertura": cobertura, "trackers_dia": trackers_dia,
            # sem o índice do Fracttal, sem a chave: a `atualizacao` diz "não publicado", não "0 OS"
            **({"strings_os": strings_os} if strings_os is not None else {}),
            "regua": {"sol_min_graus": SOL_MIN, "janela": "06–18h ∩ sol ≥ 8° no estado",
                      "janela_strings": "06–18h, 2 h seguidas sem corrente com o inversor gerando (≥ 12% do pico); "
                                        "perda ponderada pela altura do sol",
                      "min_minutos": STR_MIN_MIN, "kwp_trk_tipico": round(KWP_TIPICO, 1), "yield_padrao": YIELD_PADRAO,
                      "fator_tracker": "1 − cos(desvio de pico ao alvo); 25% sem ângulo"}}
