# -*- coding: utf-8 -*-
"""Operação no Mês (Dashboard Thopen, 08/10/2026): strings com saída, trackers parados e a zeladoria da usina.

Pedido do Levi: "quantas strings tiveram saída naquele mês para aquela usina e quantos trackers pararam (trackers
distintos)" + "o nível de zeladoria" das rondas do Nexus. Mockup aprovado em 08/10: card no Diário, só de 10/2026 em
diante, com a frase de cada nível da régua. Tudo aqui é puro (sem rede, sem Flask): a leitura mora em `fonte_operacao`
e a rota em `dashboard_thopen`.
"""
import datetime as dt
import re
import threading
import unicodedata
from collections import defaultdict

import conta_propria         # 02/12/2026: a conta do próprio dashboard, sem depender do cadastro de equipamentos
import disp_comentarios     # 09/12/2026: as UGs citadas no escopo (ugs_citadas), puro
import comentarios_pv       # 26/11/2026: os textos escritos à mão para os dias de outubro sem comentário (puro)

DESDE = (2026, 10)          # Levi, 08/10: "somente a partir de outubro"
FUSO_H = -3                 # Brasília (sem horário de verão desde 2019); as rondas chegam em UTC
CLIENTE = "Thopen"          # as 4 carteiras do 5080 são do cliente Thopen nas falhas; a Ipixuna do Pará é da 2C

# A régua das rondas: 5 níveis e a frase de cada um (cartão "A régua: cinco níveis", Levi, 08/10/2026).
# As frases moram SÓ aqui: a rota manda para a tela, que não as repete (duas cópias divergem).
REGUA = {
    "sujidade": {1: "Vidro limpo, escuro e com reflexo",
                 2: "Sujeira leve ou pontual: manchas, escorrido, dejeto",
                 3: "Película visível, mas o módulo ainda aparece escuro",
                 4: "Camada densa e uniforme, módulo fosco e acinzentado",
                 5: "Camada grossa de poeira/terra, cor da célula some"},
    "vegetacao": {1: "Área roçada, grama rente, corredor limpo",
                  2: "Vegetação baixa, com poucos pontos mais altos",
                  3: "Mato médio e uniforme, ainda abaixo da borda dos módulos",
                  4: "Mato alto e denso, encostando na borda inferior dos módulos",
                  5: "Mato na altura ou acima dos módulos, sombreando e fechando o corredor"},
}

# Nome nas falhas (o canônico da plataforma) → nome do 5080 (a coluna Usina do BD_Thopen). Medido em 08/10 contra o
# workbook falhas_performance: só estes não casavam pelo nome sem acento (o "Corrego do Sapucaia" casa pela chave sem
# acento). A Ouro Branco (um nome nas falhas, I a V no 5080) fica de fora até haver de-para por plant_id; a
# disponibilidade e as OS dela vão pelas PARTES, abaixo.
ALIAS_FALHAS = {"Marajoara I": "Marajoara 1", "Piracicaba I": "Piracicaba 1",
                "Nova Londrina 1": "Nova Londrina", "Nova Londrina 2": "Nova Londrina",
                "Primavera 1": "Primavera", "Primavera 2": "Primavera",
                "Santo Antonio do Platina": "Santo Antonio da Platina",
                # 09/12/2026: a Areia Branca virou Pacaembu no BD_Thopen (fonte_api.NOMES_NOVOS); a plataforma e o
                # de-para do Nexus podem seguir com o nome velho
                "Areia Branca": "Pacaembu"}

# As usinas do 5080 que são PARTES de uma usina do Gerencial (Levi, 04/11/2026: "Sim, liga"). A Ouro Branco é UMA usina
# na régua (o site "Thopen - Ouro Branco 1 - AL", 4.450,6 kWp) e cinco no 5080; a aba Equipamentos tem as cinco como
# UG 01 a 05 ("Ouro Branco 4 (773)" é a UG 04), e a Ronda COS leva o número no equipamento (QGBT4, SKID4, CABN4,
# INVR4.x). Sem a ligação, a Ouro Branco IV não tinha ocorrência nem comentário: em 11, 13 e 27/10 a QGBT 4, o SKID 4 e a
# cabine 4 pararam e só ela perdeu geração (62%, 94% e 85% da possível; as outras quatro, ~100%). Cada parte pega do
# site a parada da usina inteira e o que leva o número dela (`parte`, `_da_parte`)
PARTES = {"Ouro Branco I": ("Ouro Branco", 1), "Ouro Branco II": ("Ouro Branco", 2),
          "Ouro Branco III": ("Ouro Branco", 3), "Ouro Branco IV": ("Ouro Branco", 4),
          "Ouro Branco V": ("Ouro Branco", 5)}
# O período solar da Thopen: 07:30 às 17:30, 10 h por dia (Levi, 05/11/2026: "para o cliente Thopen, a disponibilidade
# será calculada com o período solar de 7 as 17 para melhor confiabilidade"; "na verdade será das 07:30 as 17:30"). As
# horas perdidas que a plataforma publica já
# são dessa janela (plataforma/disponibilidade.JANELA_POR_CLIENTE; o teste confere que as duas batem); todas as usinas do
# 5080 são do cliente Thopen
HORAS_SOL = 10.0
SOL_INI, SOL_FIM = dt.time(7, 30), dt.time(17, 30)
# A parada que conta (a régua da plataforma, disponibilidade.veredito_normalizacao): todo desligamento, a atuação de
# proteção, o inversor offline e a falha da concessionária. Só elas viram a linha "fora do período solar"
ROTULO_PARADA = {"DESLIGAMENTO_USINA": "Desligamento de usina", "DESLIGAMENTO_CABINE": "Desligamento de cabine",
                 "DESLIGAMENTO_SKID": "Desligamento de SKID", "DESLIGAMENTO_QGBT": "Desligamento de QGBT",
                 "DESLIGAMENTO_INVERSOR": "Desligamento de inversor", "ATUACAO_PROTECAO": "Atuação de proteção",
                 "INVERSOR_OFFLINE": "Inversor offline", "FALHA_CONCESSIONARIA": "Falha da concessionária"}
_NUM_ESCOPO = re.compile(r"(cabine|ug|skid|qgbt|inversor)\s*0*(\d+)")

# O que a rota devolve — e NADA além disto (o 5080 é público, sem senha). Rodada 2 (08/10, tarde): `por_dia` (a
# tabela do Diário, uma linha por dia) e `avisos` (textos curtos para a nota do card) — nunca número de OS nem texto
# da OS: o número da OS só serve, na memória do servidor, para não contar a mesma OS duas vezes.
CHAVES = ("disponivel", "motivo", "usina", "ano", "mes", "strings", "trackers", "zeladoria", "regua",
          "parcial_ate", "atualizado_em", "por_dia", "avisos",
          # rodada 4 (09/10/2026): a disponibilidade do mês pela régua do Gerencial e para onde a contestação vai
          "disponibilidade", "contestar",
          # 23/10/2026: o trip das OS ainda chegando do Fracttal (trip_os): a tela relê em alguns segundos
          "trip_pendente",
          # 30/10/2026: de onde vêm a disponibilidade e o comentário do dia ("os" ou "bd_comentarios": as usinas que a
          # Ronda COS não cobre, pelos comentários do BD_Thopen, disp_comentarios.py)
          "fonte_disp",
          # 16/11/2026: o mês da usina tem a planilha da Thopen (a exceção): a janela mostra as duas colunas com número
          "planilha_thopen",
          # 13/11/2026: o mês fechado ou em apuração (disp_fechamento.situacao): o selo da janela da disponibilidade
          "apuracao",
          # 09/12/2026: a disponibilidade de cada UG (UGS, a Segredo), Grid e Thopen: só números, nada da OS
          "ugs")

# Outubro de 2026 (Levi, 08/10: "adapte todas desse mês, do nosso lado, sem tocar no Fracttal"): OS de string sem
# quantidade nem citação foi completada pela plataforma com as strings que a régua viu sem corrente naquele inversor no
# dia do evento (`origem = estimado`). O cliente fica sabendo que parte do número é estimativa nossa.
AVISO_ESTIMADO = "parte das strings estimada pela Grid (OS sem quantidade)"
# `comunicou` da aba trackers_dia: "sim" = a usina comunicou no dia; "sem prova" = o dia corrente sem a geração fechada
# (conta: não é falha de comunicação comprovada — decisão do orquestrador, 08/10). Vazio conta, como o dias_comunicou
# vazio dos episódios; qualquer outro valor (um "não" que escape da plataforma) fica fora.
COMUNICOU_CONTA = ("sim", "sem prova", "")

# Zeladoria de usina sem ligação no de-para do cadastro do Nexus. Não é "sem leitura no mês" (revisão de 08/10: 13
# usinas do 5080 vêm sem usina_id no de-para — Ouro Branco I a V, AP. do Taboado, Lyon... — e a Ouro Branco 1 teve 3
# rondas em 09/2026): a tela mostra "—", o estado de "não sabemos", e não um "não houve ronda" falso.
SEM_CADASTRO = {"sem_cadastro": True}

_ROT = (("sujidade dos modulos", "sujidade"), ("altura da vegetacao", "vegetacao"))
_INTEIRO_TXT = re.compile(r"\d+(?:\.0+)?")


def chave(nome):
    """Nome para comparar: sem acento, minúsculo, espaços simples ('Córrego' = 'Corrego')."""
    s = unicodedata.normalize("NFKD", str(nome or "")).encode("ascii", "ignore").decode()
    return " ".join(s.lower().split())


def _int(v):
    try:
        return int(float(v))
    except (TypeError, ValueError, OverflowError):
        return None


def _data(v):
    """'AAAA-MM-DD' (ou com hora depois) → date; o resto → None (sem data não dá para pôr a OS num dia)."""
    try:
        return dt.date.fromisoformat(str(v or "")[:10])
    except ValueError:
        return None


def _qtd(v):
    """Quantidade de strings de uma OS: inteiro ≥ 0, ou None (vazio, quebrado ou negativo — nunca vira 0)."""
    if v is None or isinstance(v, bool) or str(v).strip() == "":
        return None
    try:
        f = float(str(v).strip().replace(",", "."))
    except ValueError:
        return None
    return int(f) if f.is_integer() and f >= 0 else None


def _lista(v):
    """'Ipv3, Ipv7' → ['ipv3', 'ipv7']: sem espaço e minúsculo, porque a mesma string vem 'IPV 3' numa OS e 'Ipv3'
    noutra (o texto é digitado no campo). Vírgula ou ponto e vírgula separam."""
    return [x for x in (re.sub(r"\s+", "", chave(p)) for p in re.split(r"[,;]", str(v or ""))) if x]


def nivel(v):
    """1 a 5, ou None ("Não se aplica", vazio, quebrado ou fora da escala nunca vira 0 nem vira outro nível).

    Só aceita número inteiro: "1.05" não pode virar 1 nem "2,5" virar 2 — o nível vai para o cliente com a frase."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        f = float(v)
    else:
        s = str(v).strip()
        if not _INTEIRO_TXT.fullmatch(s):
            return None
        f = float(s)
    if not f.is_integer() or not 1 <= f <= 5:
        return None
    return int(f)


def ler_respostas(texto):
    """{sujidade, vegetacao} do texto de respostas da ronda com OS, como o App escreve: "Sujidade dos módulos: 4;
    Altura da vegetação: 2; ...". O resto do texto (vala, sensores, portaria) não interessa ao card."""
    out = {"sujidade": None, "vegetacao": None}
    for parte in str(texto or "").split(";"):
        rot, sep, val = parte.rpartition(":")
        if not sep:
            continue
        k = next((k for p, k in _ROT if chave(rot).startswith(p)), None)
        if k:
            out[k] = nivel(val.strip())
    return out


def _brt(utc):
    return utc + dt.timedelta(hours=FUSO_H)


def rondas_com_os(linhas):
    """As rondas já lidas (livro do App, rondas_cliente.da_app; até 09/10 era o campo_nexus · rondas) → [{usina_id,
    quando (Brasília), sujidade, vegetacao}]. Uma por usina + dia + início + fim (no campo_nexus a mesma ronda vinha em
    2–3 OS). dia e hora_inicio são UTC (o Início do App é ISO em UTC; conferido em 08/10: +180 min em 594 de 594)."""
    vistas, out = set(), []
    for r in linhas or []:
        uid, dia, hi = _int(r.get("usina_id")), str(r.get("dia") or "")[:10], str(r.get("hora_inicio") or "")[:5]
        k = (uid, dia, hi, str(r.get("hora_fim") or "")[:5])
        if uid is None or k in vistas:
            continue
        vistas.add(k)
        try:
            utc = dt.datetime.strptime(f"{dia} {hi}", "%Y-%m-%d %H:%M")
        except ValueError:
            continue                          # sem hora não dá para saber o dia em Brasília: não chuta
        out.append({"usina_id": uid, "quando": _brt(utc), "sujidade": nivel(r.get("sujidade")),
                    "vegetacao": nivel(r.get("vegetacao"))})
    return out


def rondas_sem_os(linhas):
    """nexus_rondas_checklist · fato_checklist_ronda → o mesmo formato. `inicio` é ISO em UTC ("...Z")."""
    out = []
    for r in linhas or []:
        uid = _int(r.get("usina_id"))
        try:
            utc = dt.datetime.strptime(str(r.get("inicio") or "").replace(" ", "T")[:19], "%Y-%m-%dT%H:%M:%S")
        except ValueError:
            continue
        if uid is not None:
            out.append({"usina_id": uid, "quando": _brt(utc), "sujidade": nivel(r.get("sujidade")),
                        "vegetacao": nivel(r.get("vegetacao"))})
    return out


def _nomes(nome):
    """O nome do 5080 e os nomes que viram ele (os aliases), todos como chave."""
    alvo = chave(nome)
    return {alvo} | {chave(a) for a, b in ALIAS_FALHAS.items() if chave(b) == alvo}


def parte(nome):
    """(nomes da usina do Gerencial, número da parte) da usina do 5080 que é parte de outra (PARTES), ou None."""
    p = next((v for k, v in PARTES.items() if chave(k) == chave(nome)), None)
    return (_nomes(p[0]), p[1]) if p else None


def _itens_da_parte(o, n):
    """(inteira, inversores da parte, itens de outras partes) da linha da OS do site: inteira = a usina inteira ou a
    cabine (UG, SKID, QGBT) n; o "Inversor ?" e a "Cabine ?" (sem a tag) não são de parte nenhuma."""
    if _usina_inteira(o):
        return True, 0, 0
    inv = outros = 0
    for e in (x.strip() for x in str(o.get("escopo") or "").split(";") if x.strip()):
        m = _NUM_ESCOPO.match(chave(e))
        if not m or int(m.group(2)) != n:
            outros += 1
        elif m.group(1) == "inversor":
            inv += 1
        else:
            return True, 0, 0
    return False, inv, outros


def _da_parte(o, n):
    inteira, inv, _ = _itens_da_parte(o, n)
    return inteira or inv > 0


def _fracao_da_parte(o, n, pot_parte):
    """Quanto da parte n a linha parou: 1 inteira; o inversor dela pela potência dele (a da linha, repartida entre os
    itens) sobre a da parte; 0 o que é de outra parte, ou o inversor sem a potência da parte."""
    inteira, inv, outros = _itens_da_parte(o, n)
    if inteira:
        return 1.0
    try:
        kwp = float(o.get("kwp")) * inv / (inv + outros) if inv else 0.0
    except (TypeError, ValueError):
        return 0.0
    return min(1.0, kwp / pot_parte) if kwp and pot_parte else 0.0


def _horas_fora(intervalos, cobertos):
    """Horas dos intervalos fora dos cobertos (os cobertos já unidos)."""
    h = 0.0
    for a, b in intervalos:
        dentro = sum(max(0.0, (min(b, y) - max(a, x)).total_seconds()) for x, y in cobertos)
        h += max(0.0, (b - a).total_seconds() - dentro) / 3600
    return h


def _unir(intervalos):
    out = []
    for a, b in sorted(intervalos):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def _disp_da_parte(dados, nome, ano, mes, pot_parte):
    """{dia: disponibilidade %} da parte: os dias que o Gerencial publicou para a usina do site, menos as horas da parte
    (a parada inteira pelos trechos, sem contar duas vezes a hora em que duas OS se cruzam; o inversor dela pela fração,
    fora das horas em que ela já estava inteira parada), nas HORAS_SOL do dia, como a régua."""
    nomes, n = parte(nome)
    m = f"{ano}-{mes:02d}"
    dias = {d for d in (_no_mes(r.get("dia"), ano, mes) for r in dados.get("disponibilidade_dia") or []
                        if chave(r.get("usina")) in nomes) if d}
    inteiras, parciais = defaultdict(list), defaultdict(list)
    for o in dados.get("disponibilidade_os_dia") or []:
        d = _data(o.get("dia"))
        if str(o.get("mes")) != m or not d or d not in dias or chave(o.get("usina")) not in nomes:
            continue
        f = _fracao_da_parte(o, n, pot_parte)
        if f >= 1.0:
            inteiras[d] += _trechos(o.get("trechos"), d)
        elif f > 0:
            parciais[d].append((f, _trechos(o.get("trechos"), d)))
    out = {}
    for d in dias:
        cob = _unir(inteiras[d])
        h = sum((b - a).total_seconds() for a, b in cob) / 3600
        h += sum(f * _horas_fora(t, cob) for f, t in parciais[d])
        out[d] = 100.0 * (1 - min(HORAS_SOL, h) / HORAS_SOL)
    return out


def ids_da_usina(de_para, nome):
    """usina_id(s) do nome do 5080 pelo de-para do cadastro do Nexus (sistema "BD_Thopen · Dados Gerais Usinas").
    N:N: Primavera e Nova Londrina têm dois ids; Coração 1 e 2 dividem um. Sem ligação = vazio (nunca chutar ID)."""
    nomes = _nomes(nome)
    return {u for u, ext in ((_int(r.get("usina_id")), r.get("chave_externa")) for r in de_para or [])
            if u is not None and chave(ext) in nomes}


def zeladoria(rondas, ids, ano, mes):
    """A última ronda do mês com nível lido nas usinas dos ids (a mesma régua do Relatório Semanal e do Nexus)."""
    melhor = None
    for r in rondas:
        q = r["quando"]
        if r["usina_id"] not in ids or (q.year, q.month) != (ano, mes):
            continue
        if r["sujidade"] is None and r["vegetacao"] is None:
            continue
        if melhor is None or q > melhor["quando"]:
            melhor = r
    if melhor is None:
        return None

    def item(k):
        n = melhor[k]
        return {"nivel": n, "frase": REGUA[k][n]} if n else None
    return {"data": melhor["quando"].strftime("%d/%m"), "sujidade": item("sujidade"), "vegetacao": item("vegetacao")}


def _e_da_usina(nome):
    """A linha é desta usina do 5080 (pelo nome, com os aliases) e do cliente Thopen? Sem olhar o mês."""
    nomes = _nomes(nome)

    def f(r):
        u = str(r.get("usina") or "").strip()
        return str(r.get("cliente") or "") == CLIENTE and chave(ALIAS_FALHAS.get(u, u)) in nomes
    return f


def _da_usina(nome, m):
    e_da = _e_da_usina(nome)
    return lambda r: str(r.get("mes")) == m and e_da(r)


def _atualizacao(dados, m):
    return next((x for x in dados["atualizacao"] if str(x.get("mes")) == m), None)


def _publicada(a, aba):
    """A plataforma publicou a aba no mês? A contagem na `atualizacao` (mesmo 0) diz que sim; coluna vazia (o mês
    publicado antes de a aba existir) diz que não — e aí o número é "—", nunca um 0 que é "sem dado"."""
    return a is not None and _int(a.get(aba)) is not None


def _no_mes(v, ano, mes):
    d = _data(v)
    return d if d and (d.year, d.month) == (ano, mes) else None


def os_do_mes(dados, nome, ano, mes):
    """[(dia do evento, linha)] das OS de string da usina com o EVENTO no mês — a data do evento da OS no Fracttal é o
    dia da string (Levi, 08/10), e não o mês em que a linha foi publicada. Cancelada fica fora (a mesma regra do
    histórico de OS da plataforma, Levi 26/08: pelo texto do status). A mesma OS lida duas vezes (o mesmo número, a
    mesma usina e o mesmo inversor) é uma só: "soma a quantidade uma vez por OS"."""
    e_da, vistas, out = _e_da_usina(nome), set(), []
    for r in dados.get("strings_os") or []:
        dia = _no_mes(r.get("data_evento"), ano, mes)
        if not dia or not e_da(r) or "cancelad" in chave(r.get("status")):
            continue
        num = str(r.get("os") or "").strip()
        if num:
            k = (num, chave(r.get("usina")), chave(r.get("inversor")))
            if k in vistas:
                continue
            vistas.add(k)
        out.append((dia, r))
    return out


def _conta_strings(oss):
    """Strings de um conjunto de OS: as citadas por nome são DISTINTAS por (usina das falhas, inversor, string) — a
    mesma string em duas OS conta uma vez; a usina entra na chave porque Primavera 1 e 2 (uma Primavera no 5080) têm
    cada uma o seu "Inversor 1.1". OS sem lista soma a quantidade dela. Nenhuma OS com lista ou quantidade → None:
    houve OS e não se sabe quantas strings (um 0 ali seria o zero falso)."""
    distintas, soma, alguma = set(), 0, False
    for _dia, o in oss:
        lst = _lista(o.get("strings"))
        if lst:
            distintas |= {(chave(o.get("usina")), chave(o.get("inversor")), x) for x in lst}
            alguma = True
        elif _qtd(o.get("qtd")) is not None:
            soma += _qtd(o.get("qtd"))
            alguma = True
    return len(distintas) + soma if alguma else None


# As linhas da disponibilidade_dia por mês, indexadas uma vez por leitura (25/11/2026: o dashboard do servidor parava de
# responder, até o login, por minutos; a Visão Geral do Portfólio levava 12,7 s no PC com tudo em memória, 8 deles aqui:
# cada usina varria as ~10 mil linhas de todos os meses, e a mesma conta rodava duas vezes por usina). A leitura nova do
# `fonte_operacao` é outro objeto: o índice é refeito para ela
_IDX_TRAVA = threading.Lock()
_IDX = {"dados": None, "meses": {}}


def _disp_mes(dados, ano, mes):
    """([(linha, dia, chave do nome, usina_ids)], {chaves dos nomes}) da disponibilidade_dia no mês."""
    with _IDX_TRAVA:
        if _IDX["dados"] is not dados:
            _IDX.update(dados=dados, meses={})
        m = _IDX["meses"].get((ano, mes))
        if m is None:
            linhas = []
            for r in dados.get("disponibilidade_dia") or []:
                d = _no_mes(r.get("dia"), ano, mes)
                if d:
                    linhas.append((r, d, chave(r.get("usina")), {_int(u) for u in r.get("usina_ids") or []}))
            m = (linhas, {x[2] for x in linhas})
            _IDX["meses"][(ano, mes)] = m
        return m


def disp_por_dia(dados, nome, ano, mes, pot_kwp=None):
    """{dia: disponibilidade %} da usina no mês (rodada 4, Levi 09/10/2026: "calculada pelo Fracttal, da mesma forma
    que calculamos pelo gerencial da plataforma") — a aba disponibilidade_dia que a plataforma publica, um valor por dia
    fechado (o 100 do dia sem OS vem escrito). Liga pelos usina_ids que a leitura achou pelo nome do Fracttal no de-para
    do Nexus; a linha sem ligação casa pelo nome (com os aliases), nunca por parecido. Usina do 5080 com mais de um
    cadastro no Gerencial (Primavera 1 e 2): média do dia ponderada pela potência.

    O NOME vence o site: Aparecida do Taboado 1 e 2, Santarém 1 e 2 e Rodrigues 1 e 2 dividem um site no Fracttal, e
    pelo id as duas recebiam a média das duas (Taboado: 87,53% cada, com o Gerencial dizendo 100% e 78,84%). O valor do
    dia vem das horas perdidas (3 casas), não do % arredondado em 1 casa: a média de dias arredondados errava o mês do
    Gerencial em 0,01–0,02 p.p. Devolve sem arredondar — quem mostra arredonda. A PARTE de uma usina do Gerencial (a
    Ouro Branco IV, 04/11/2026) pela conta dela, com a potência dela (`pot_kwp`, a do registro do 5080)."""
    if conta_propria.pela_ronda(nome, ano, mes):
        # a AP. do Taboado (02/12/2026): a conta do próprio dashboard, pela Ronda COS (conta_propria.py)
        return conta_propria.por_dia(dados, nome, ano, mes)
    if parte(nome):
        return _disp_da_parte(dados, nome, ano, mes, pot_kwp)
    ids, nomes = ids_da_usina(dados.get("de_para"), nome), _nomes(nome)
    linhas, nomes_mes = _disp_mes(dados, ano, mes)
    por_nome = bool(set(nomes) & nomes_mes)
    escolha = [(r, d) for r, d, k, u in linhas if (k in nomes if por_nome else bool(u & set(ids)))]
    soma = defaultdict(lambda: [0.0, 0.0])
    for r, dia in escolha:
        try:
            pot = float(r.get("pot_kwp") or 1.0)
            h = r.get("h_perdidas")
            v = 100.0 * (1 - float(h) / HORAS_SOL) if h not in (None, "") else float(r.get("disp"))
        except (TypeError, ValueError):
            continue
        soma[dia][0] += v * pot
        soma[dia][1] += pot
    return {d: a / b for d, (a, b) in soma.items() if b > 0}


def disp_por_cadastro(dados, nome, ano, mes):
    """{cadastro do Gerencial: {dia: disponibilidade %}} da usina do 5080 com MAIS DE UM cadastro no Gerencial (a
    Primavera 1 e 2, a Nova Londrina 1 e 2), a mesma escolha de linhas de `disp_por_dia`; {} com um cadastro só. Nelas
    cada cadastro é uma cabine (o kWp do cadastro é o da parte da PV Operation) e as linhas das OS são do cadastro: as
    horas perdidas pela potência DELE e "Inversor 1.1" do cadastro 2 é o 1º inversor da cabine 2 (14/12/2026)."""
    if conta_propria.pela_ronda(nome, ano, mes) or parte(nome):
        return {}
    ids, nomes = ids_da_usina(dados.get("de_para"), nome), _nomes(nome)
    linhas, nomes_mes = _disp_mes(dados, ano, mes)
    por_nome = bool(set(nomes) & nomes_mes)
    out = defaultdict(dict)
    for r, dia, k, u in linhas:
        if not (k in nomes if por_nome else bool(u & set(ids))):
            continue
        try:
            h = r.get("h_perdidas")
            out[str(r.get("usina") or "").strip()][dia] = (100.0 * (1 - float(h) / HORAS_SOL) if h not in (None, "")
                                                         else float(r.get("disp")))
        except (TypeError, ValueError):
            continue
    return dict(out) if len(out) > 1 else {}


def _gerencial_por_nome(dados, nome, ano, mes):
    """A usina do 5080 tem linha com o MESMO nome na disponibilidade do Gerencial no mês? Então liga só pelo nome (a
    disponibilidade e as OS); senão, pelos usina_ids que a leitura achou pelo nome do Fracttal."""
    return bool(set(_nomes(nome)) & _disp_mes(dados, ano, mes)[1])


def _e_da_usina_gerencial(r, por_nome, ids, nomes):
    if por_nome:
        return chave(r.get("usina")) in nomes
    return bool({_int(u) for u in r.get("usina_ids") or []} & ids)


def _quando(v):
    try:
        return dt.datetime.fromisoformat(str(v)[:19])
    except (TypeError, ValueError):
        return None


def _pct(v):
    """20 → "20%"; 1,5 → "1,5%"; abaixo de 1 → "menos de 1%"."""
    if v >= 10:
        return "%d%%" % round(v)
    if v >= 1:
        return ("%.1f%%" % v).replace(".", ",")
    return "menos de 1%"


_TRECHO = re.compile(r"\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*")


def _trechos(txt, dia):
    """"06:00-08:06; 10:55-12:05" (a coluna `trechos` da disponibilidade_os_dia: onde a OS foi dona da perda nas 07:30–17:30
    daquele dia, na conta do Gerencial) → [(de, até)]. Pedaço que não lê fica fora."""
    out = []
    for p in str(txt or "").split(";"):
        m = _TRECHO.fullmatch(p)
        if not m:
            continue
        a = dt.datetime(dia.year, dia.month, dia.day, int(m[1]), int(m[2]))
        b = dt.datetime(dia.year, dia.month, dia.day, int(m[3]), int(m[4]))
        if b > a:
            out.append((a, b))
    return out


def _dentro(t1, t2):
    """Todo trecho de t1 cabe num trecho de t2?"""
    return bool(t1) and all(any(x <= a and b <= y for x, y in t2) for a, b in t1)


def _usina_inteira(o):
    esc = [e.strip() for e in str(o.get("escopo") or "").split(";") if e.strip()]
    return not esc or esc == ["Usina inteira"]


# a proteção sempre no comentário (Levi, 30/10/2026: "tem que ter a proteção que ativou no comentário, caso não tenha
# tem que ter Proteção: Sem proteção ativa")
SEM_PROTECAO = "Sem proteção ativa"
# o motivo, quando o COS registra a causa (Levi, 03/11/2026: "aqui não está aparecendo o motivo e a proteção"; a escolha
# dele: "só quando há causa"). Em outubro, 805 das 882 linhas do COS eram só o evento ("desligamento de usina", "de
# inversor", "de cabine"): sem causa, o campo não sai, e fica a proteção. A comunicação já diz a causa na abertura
MOTIVOS = ("falha da concessionária", "atuação de proteção", "inversor offline")
SEM_IDENTIFICACAO = {"Inversor ?": "Inversor não identificado", "Cabine ?": "Cabine não identificada"}


def _frase_cos(o, alvo, quando):
    """A OS do COS (29/10/2026): o que a Ronda COS registrou, com o motivo quando ela diz a causa e a proteção sempre, em
    campo próprio (30/10/2026: "tem que ter a proteção que ativou no comentário, caso não tenha tem que ter Proteção: Sem
    proteção ativa"; liberado ao cliente em 03/11/2026). Ex.: "Desligamento Usina de 09/10 às 15:58h a 13/10 às 09:47h;
    Motivo: falha da concessionária; Proteção: Sem proteção ativa; OS 15997" e "Desligamento Usina de ...; Proteção:
    27ABC/86; OS 17001"."""
    prot = "/".join(p.strip() for p in str(o.get("protecoes") or "").split(";") if p.strip())
    n = str(o.get("os") or "").strip()
    motivo = [m for m in (t.strip().lower() for t in str(o.get("tipo") or "").split(";")) if m in MOTIVOS]
    fim = "; Proteção: %s; %s" % (prot or SEM_PROTECAO, "OS " + n if n else "sem OS")
    if motivo:
        fim = "; Motivo: %s%s" % (", ".join(dict.fromkeys(motivo)), fim)
    if "comunica" in str(o.get("tipo") or "").lower():
        return "Falha de comunicação com a geração parada, %s%s%s" % (alvo, quando, fim)
    return "Desligamento %s%s%s" % (alvo, quando, fim)


def _frase_os(o, dia, pot_usina, trip=None):
    """O que a OS tirou NAQUELE dia, na conta do Gerencial (Levi, 14/10/2026: "Como assim continua? preciso de um motivo
    que faça sentido esse valor de 80%"; e, à noite: "A partir de outubro quero os comentários 100% OS Fracttal"). Desde
    15/10/2026 à tarde o texto é curto e leva o nº da OS (o Levi pediu), nunca o texto da OS. Ex.: "Desligamento Cabine 2
    de 09/10 às 16:29h a 13/10 às 18:21h; religamento, OS 15123". A linha só sai no dia em que a OS tirou hora na conta
    (os trechos da disponibilidade_os_dia, onde ela foi dona da perda): o dia em que não tirou (fora da conta, ou coberta
    por outra OS de usina inteira) não tem linha. Nada aqui lê geração: desde 15/10/2026 a disponibilidade é "full
    Fracttal, isolada da geração" (Levi). None = a linha não tem trecho que se leia."""
    # 15/10/2026, tarde (Levi: "Nos comentários podemos diminuir esse texto (...) pode ficar só como: Desligamento
    # Cabine 2 de 09/10 às 16:29h a 13/10 às 18:21h; religamento, OS do Fracttal / invés de OS do fracttal quero o número
    # desse OS"): o que parou, o desligamento inteiro da OS, o tipo e o nº da OS. A linha do dia segue saindo só onde a
    # OS tirou hora na conta (os trechos); o trecho do dia e a parte da potência saíram do texto
    if not _trechos(o.get("trechos"), dia):
        return None
    ini, fim, aberta = _quando(o.get("inicio")), _quando(o.get("fim")), chave(o.get("aberta")) == "sim"
    esc = [e.strip() for e in str(o.get("escopo") or "").split(";") if e.strip()]
    # a parte que a régua contou pelo tipo, sem saber qual ("Inversor ?", "Cabine ?": a ocorrência aberta sem a tag do
    # equipamento, 30/10/2026) não vai ao cliente com o ponto de interrogação
    esc = [SEM_IDENTIFICACAO.get(e, e) for e in esc]
    partes = ["Usina"] if not esc or esc == ["Usina inteira"] else esc
    alvo = partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + " e " + partes[-1]
    tipo = ", ".join(x.strip().lower() for x in str(o.get("tipo") or "").split(";") if x.strip())
    hm = lambda d: d.strftime("%d/%m às %H:%Mh")                      # noqa: E731
    if aberta and ini:
        # a parada que segue é o caso comum, sem aviso (Levi, 03/11/2026: "não precisa desse disclaimer de 'Em aberto'
        # trate como algo padrão"): o "desde" já diz que não voltou
        quando = " desde %s" % hm(ini)
    elif ini and fim:
        quando = " de %s a %s" % (hm(ini), hm(fim))
    else:
        quando = ""
    if chave(o.get("fonte")) == "cos":
        return _frase_cos(o, alvo, quando)
    n = str(o.get("os") or "").strip()
    # 23/10/2026 (Levi: "Desligamento Usina Trip X de 13/10 às 17:02h a 14/10 às 07:29h; religamento, OS 16249"): a
    # proteção que atuou, lida da OS no Fracttal (trip_os), logo depois do que parou. Sem proteção, a frase de sempre
    alvo += (" Trip %s" % trip) if trip else ""
    return "Desligamento %s%s; %sOS %s" % (alvo, quando, tipo + ", " if tipo else "", n or "do Fracttal")


def _os_da_usina(dados, nome, ano, mes, pot_kwp=None):
    """({dia: [linha da disponibilidade_os_dia]}, potência da usina) das OS da usina no mês, ou None antes de a aba
    ser publicada no mês. A mesma ligação da disponibilidade (o nome vence o site compartilhado); a PARTE (a Ouro Branco
    IV) com as linhas do site que são dela e a potência dela."""
    m = f"{ano}-{mes:02d}"
    a = next((x for x in dados.get("atualizacao") or [] if str(x.get("mes")) == m), None)
    if not a or _int(a.get("disponibilidade_os_dia")) is None:
        return None
    da_parte = parte(nome)
    if da_parte:
        nomes, n = da_parte
        dias = defaultdict(list)
        for o in dados.get("disponibilidade_os_dia") or []:
            d = _data(o.get("dia"))
            if (str(o.get("mes")) == m and d and (d.year, d.month) == (ano, mes) and chave(o.get("usina")) in nomes
                    and _da_parte(o, n)):
                dias[d].append(o)
        return dias, pot_kwp
    ids, nomes = ids_da_usina(dados.get("de_para"), nome), _nomes(nome)
    por_nome = _gerencial_por_nome(dados, nome, ano, mes)
    pot = {}
    for r in dados.get("disponibilidade_dia") or []:
        if _no_mes(r.get("dia"), ano, mes) and _e_da_usina_gerencial(r, por_nome, ids, nomes):
            try:
                pot[r.get("usina")] = float(r.get("pot_kwp"))
            except (TypeError, ValueError):
                pass
    dias = defaultdict(list)
    for o in dados.get("disponibilidade_os_dia") or []:
        d = _data(o.get("dia"))
        if str(o.get("mes")) == m and d and (d.year, d.month) == (ano, mes) and _e_da_usina_gerencial(o, por_nome, ids,
                                                                                                         nomes):
            dias[d].append(o)
    return dias, sum(pot.values()) or None


# As UGs (cabines) de uma usina debaixo do número da disponibilidade (09/12/2026, Levi: "abaixo do número da
# disponibilidade separe direitinho as [cabines] ... mostre a disponibilidade dessas cabines (...) ao expandir, ver o dia
# a dia por cabine, pela conta da Grid e da Thopen, caso tenha"; "troca por UG 1, UG 2"). Por ora só a Segredo: 5 UGs,
# e na PV Operation as partes "Segredo 1.1" a "1.5" são as UGs 1 a 5 (a geração bate kWh a kWh com os SKIDs do BD_Thopen).
UGS = {"Segredo": {"n": 5, "pvop": r"^segredo 1\.(\d)\b"}}
UG_DESDE = (2026, 11)
# 14/12/2026 (Levi: "Aquela separação por cabine, eu quero em todas as usinas a partir de dezembro"): toda usina com duas
# cabines ou mais no BD_Thopen (as colunas "Inversor N.M"), pelo de-para da PV Operation que confere (`pvop_relatorio.
# partes_por_ug`). A Segredo segue com o dela (UGS), desde novembro
UG_TODAS_DESDE = (2026, 12)
# A usina cujas cabines o BD_Thopen numera diferente do Registro mestre do Nexus: do mês dado em diante, as cabines
# são as do Nexus e as colunas do BD vão para a cabine certa (`dashboard_thopen._bd_para_ug`). 16/12/2026, a
# Fernandópolis (Levi: "A cabine 1 vai do inversor 1.1 ao 1.8. Cabine 2 vai do inversor 2.1 ao 2.4. E cabine 3 vai do
# inversor 3.1 ao 3.8 (...) a gente aplica a partir de dezembro mesmo, mas só para considerar a cabine certa"): o BD tinha
# 2.1 a 2.8 e 3.1 a 3.4, a 2 e a 3 trocadas (a parte "Fernandópolis 2" da PV Operation, 730,8 kWp, bate kWh a kWh com
# o SKID 3 do BD em dezembro). Com o BD corrigido, a conta é a mesma.
CABINES_DO_NEXUS = {"Fernandópolis": (2026, 12)}


def ug_do_escopo(escopo, n, por_ug=None):
    """As UGs que a parada atinge pelo escopo da linha: {ug: peso}, a parte da linha em cada uma (somam 1; "Cabine 5" →
    {5: 1}, "Cabine 1 e Cabine 2" → {1: 0,5, 2: 0,5}, "Inversores 1.7 a 2.2" → pelos inversores de cada UG,
    `disp_comentarios.ugs_citadas`); 0 = a usina inteira; None = não diz qual (a perda vai a todas por igual, e a média
    das UGs segue a da usina)."""
    s = chave(escopo)
    if not s:
        return None
    if "usina inteira" in s:
        return 0
    c = disp_comentarios.ugs_citadas(s, n, por_ug)
    if not c:
        return None
    if all(q is not None for q in c.values()):
        tot = float(sum(c.values()))
        return {k: q / tot for k, q in c.items()}
    return {k: 1.0 / len(c) for k in c}


def disp_por_ug(dados, nome, ano, mes, n, pot_kwp=None, n_inversores=None, inv_por_ug=None):
    """{ug: {dia: disponibilidade %}} da usina no mês pela conta da Grid (as linhas da disponibilidade_os_dia, a mesma
    régua da usina), ou None sem a aba das OS no mês. As horas perdidas da linha estão pela potência da USINA
    (`h_perdidas` = horas × kWp atingido ÷ kWp da usina): as horas da parada são `h_perdidas` × kWp da usina ÷ kWp
    atingido. A UG citada inteira perde essas horas; a de inversores citados, a parte deles nos inversores da UG
    (`disp_comentarios.fracoes_citadas`, a mesma régua do BD). Não depende do tamanho de cada UG (14/12/2026: com a 1ª
    conta, a UG como 1/n da usina, a cabine 1 da Guatambu, 3 dos 26 inversores, parada o dia todo saía a 58%). A usina
    inteira tira as horas de todas. Na usina de cabines iguais (a Segredo) a média das UGs é o número da usina no dia (o
    teste prova). Os dias: os que a usina tem número (os fechados); dia sem linha = 100."""
    ok = _os_da_usina(dados, nome, ano, mes, pot_kwp) if dados else None
    if not ok or not ok[1]:
        return None
    por_dia, pot = ok
    dias = sorted(disp_por_dia(dados, nome, ano, mes, pot_kwp) or {}) or sorted(por_dia)
    out = {k: {} for k in range(1, n + 1)}
    cad = disp_por_cadastro(dados, nome, ano, mes)
    if cad:
        # a usina de um cadastro por cabine: a UG é o cadastro do mesmo número ("Nova Londrina 2" = UG 2), o número que
        # o Gerencial já dá; sem um cadastro para cada UG, não se separa (as linhas são de cada cadastro e somar as
        # horas pela potência da usina dobrava a perda: a Primavera em 13/12/2026 saía a 76,7% nas duas UGs com a
        # usina a 94,17%)
        num = {int(m.group(1)): c for c in cad for m in [re.search(r"(\d+)$", chave(c))] if m}
        if sorted(num) != list(range(1, n + 1)):
            return None
        for k, c in num.items():
            out[k] = {d: cad[c][d] for d in dias if d in cad[c]}
        return out
    por_ug = inv_por_ug or ((n_inversores / n) if n_inversores else None)
    for d in dias:
        perda = dict.fromkeys(out, 0.0)
        for o in por_dia.get(d, []):
            try:
                h, kr = float(o.get("h_perdidas") or 0), float(o.get("kwp") or 0)
            except (TypeError, ValueError):
                continue
            if h <= 0:
                continue
            ug = ug_do_escopo(o.get("escopo"), n, por_ug)
            if ug == 0 and kr > 0:
                for k in perda:
                    perda[k] += h * pot / kr
            elif ug:
                # a UG citada inteira perde as horas da parada; a de inversores citados, a parte deles nos inversores
                # da UG. Sem saber quantos inversores a UG tem (ou sem o kWp atingido), a conta de antes: as horas pela
                # potência da UG como 1/n da usina
                citadas = disp_comentarios.ugs_citadas(chave(o.get("escopo")), n, por_ug)
                tam = (lambda k: por_ug.get(k)) if isinstance(por_ug, dict) else (lambda k: por_ug)  # noqa: E731
                for k, w in ug.items():
                    q = citadas.get(k)
                    if kr > 0 and q is None:
                        perda[k] += h * pot / kr
                    elif kr > 0 and tam(k):
                        perda[k] += h * pot / kr * min(1.0, q / tam(k))
                    else:
                        perda[k] += h * n * w
            else:
                for k in perda:
                    perda[k] += h
        for k, p in perda.items():
            out[k][d] = 100.0 * (1 - min(p, HORAS_SOL) / HORAS_SOL)
    return out


def os_desligamento_do_mes(dados, nome, ano, mes):
    """Os números das OS que explicam os dias da usina no mês (as que o trip_os vai buscar), sem repetir. A OS do COS
    (29/10/2026) já traz as proteções: não vai ao Fracttal."""
    ok = _os_da_usina(dados, nome, ano, mes) if dados else None
    out = []
    for lst in (ok[0].values() if ok else []):
        for o in lst:
            if chave(o.get("fonte")) == "cos":
                continue
            n = str(o.get("os") or "").strip()
            if n and n not in out:
                out.append(n)
    return out


def os_por_dia(dados, nome, ano, mes, trips=None, pot_kwp=None):
    """{dia: [frase da OS]} — o comentário de cada dia, só das OS do Fracttal que formaram a disponibilidade dele (Levi,
    14/10/2026: "A partir de outubro quero os comentários 100% OS Fracttal. Comentários e disponibilidade!"). Vem da
    aba disponibilidade_os_dia, a parcela de cada OS no dia na MESMA conta da disponibilidade_dia: o texto e o número
    contam a mesma história por construção. Em 14/10, no índice real: 1.203 dias-usina com perda (setembro e outubro),
    a soma das parcelas igual à perda do dia em todos, nenhum dia com perda sem OS. A mesma ligação da disponibilidade
    (o nome vence o site compartilhado); a parte da potência é o kWp da OS sobre a das usinas do Gerencial que a usina
    do 5080 junta (Primavera 1 e 2 somam). None = a aba ainda não foi publicada no mês (a tela diz isso; nunca um dia
    "sem OS" que só não chegou). `trips`: {nº da OS: "27/86"} do trip_os (23/10/2026)."""
    ok = _os_da_usina(dados, nome, ano, mes, pot_kwp)
    if ok is None:
        return None
    dias, pot_usina = ok
    out, trips = defaultdict(list), trips or {}
    for d in sorted(dias):
        lst = sorted(dias[d], key=lambda o: (str(o.get("trechos") or ""), str(o.get("inicio") or "")))
        tr = [_trechos(o.get("trechos"), d) for o in lst]
        # duas OS de usina inteira para a mesma parada dividem a parcela (Mandaguaçu 11/10/2026: OS abertas uma por cima
        # da outra) e diriam a mesma coisa: a que cabe nos trechos de outra de usina inteira não vira outra linha.
        # Empate: fica a 1ª
        for i, o in enumerate(lst):
            if _usina_inteira(o) and any(j != i and _usina_inteira(y) and _dentro(tr[i], tr[j]) and (j < i or tr[i] != tr[j])
                                         for j, y in enumerate(lst)):
                continue
            frase = _frase_os(o, d, pot_usina, trips.get(str(o.get("os") or "").strip()))
            if frase and frase not in out[d]:
                out[d].append(frase)
    return dict(out)


# A PARTE DA LINHA DO RELATO (25/11/2026, Willian, COS). O Levi conferiu o dashboard às 14:30 de 25/11: em 27/10 só a
# Ouro Branco IV tinha comentário (a frase da OS da cabine 4 pelo site, `_itens_da_parte`; nenhuma parte tem usina_id no
# de-para, então o relato do COS não chegava a nenhuma), e a I, a II, a III e a V ficavam sem ele (27/10:
# a cabine 4, OS 17603, é só da IV; o inversor 3.2, OS 17537, é da III; a estação, de todas). Na Ronda COS o primeiro
# número do equipamento é o da parte (INVR3.2 → III, CABN4/SKID4/QGBT4 → IV), conferido no catálogo (1.x e 2.x com 9
# inversores, 3.x a 5.x com 4) e no histórico de alarmes da PV Operation ("Ouro Branco 3 (774)" INVERSOR 2 = INVR3.2).
# Pela tag do equipamento da ocorrência (fato_normalizacao, `registro`); sem a ocorrência (a aberta, que não está lá),
# pelo equipamento citado no começo da linha. Sem número (a usina inteira, a estação, o relé geral): todas as partes
_NUM_TAG = re.compile(r"-(?:INVR|DINV|CABN|SKID|QGBT|PECN|DTRF)(\d+)(?:\.\d+)?(?=-|$)")
_NUM_TEXTO = re.compile(r"\b(?:cabines?|skids?|qgbts?|inversor(?:es)?|pontos? de entrega|transformador(?:es)?)\s+"
                        r"(\d+(?:\.\d+)?(?:\s*(?:,|e)\s*\d+(?:\.\d+)?)*)", re.I)
_INV_TEXTO = re.compile(r"\b(\d+)\.\d+\b")
_FIM_SUJEITO = re.compile(r"\s+(?:desligad|offline|sem |parad|n[aã]o |voltou|ficou|desde |de \d|das \d)", re.I)


# O código da usina inteira na Ronda COS, por usina do Gerencial que tem PARTES (25/11/2026, 16:20, o Levi: as cinco Ouro
# Branco estão sem usina_id no de-para; o ORB100 é o usina_id 105 do Nexus e nenhuma parte é ligada a ele, então pelo id
# a parte não achava o relato). A parte acha o relato e as ocorrências pelo código, que vem em `usina_codigo` das duas
# abas do Nexus, sem mexer no de-para (ligar as cinco ao 105 levaria a disponibilidade e as rondas do complexo inteiro
# para cada parte)
CODIGO_COS = {"Ouro Branco": "THPN-ORB100"}


def _partes_irmas(nome):
    """As partes do 5080 da mesma usina do Gerencial que `nome` (as cinco Ouro Branco), ou [] se não é parte."""
    k = next((k for k in PARTES if chave(k) == chave(nome)), None)
    return [x for x, v in PARTES.items() if v[0] == PARTES[k][0]] if k else []


def _linhas_do_cos(dados, nome):
    """(parte, casa): a parte (`parte(nome)`, ou None) e o filtro das linhas do Nexus da usina — pelo usina_id do de-para
    (o de qualquer irmã, na parte) e, na parte, também pelo código da usina inteira (`CODIGO_COS`)."""
    de_para = (dados or {}).get("de_para") or []
    irmas = _partes_irmas(nome)
    if not irmas:
        ids = ids_da_usina(de_para, nome)
        return None, lambda r: _int(r.get("usina_id")) in ids
    ids = set().union(*(ids_da_usina(de_para, x) for x in irmas))
    cods = {CODIGO_COS[PARTES[irmas[0]][0]]} if PARTES[irmas[0]][0] in CODIGO_COS else set()
    return parte(nome), lambda r: (_int(r.get("usina_id")) in ids
                                   or str(r.get("usina_codigo") or "").strip().upper() in cods)


def partes_da_tag(codigos):
    """{números de parte} pelas tags do equipamento ("...-INVR3.2" → 3, "...-CABN4" e "...-PECN4" → 4; várias, ";");
    vazio = sem número (a usina inteira, a estação, o módulo): vale para todas as partes."""
    out = set()
    for c in str(codigos or "").split(";"):
        m = _NUM_TAG.search(c.strip().upper())
        if m:
            out.add(int(m.group(1)))
    return out


def partes_do_texto(linha):
    """{números de parte} pelo equipamento citado no começo da linha, como a Ronda COS escreve ("Inversor 3.2 desligado"
    → 3; "Cabine 1, Cabine 2 e Ponto de Entrega 5 desligadas" → 1, 2 e 5; "Perda de comunicação com a Cabine 4" → 4);
    a usina, a estação e o que não cita número: vazio (todas)."""
    t = re.sub(r"^continua[çc][ãa]o:\s*", "", str(linha or "").strip(), flags=re.I)
    t = re.sub(r"^perda de comunica[çc][ãa]o com (?:[ao]s? )?", "", t, flags=re.I)
    if re.match(r"(?i)usina\b", t):
        return set()
    sujeito = _FIM_SUJEITO.split(t, maxsplit=1)[0]
    nums = {int(x) for m in _NUM_TEXTO.finditer(sujeito) for x in re.findall(r"(\d+)(?:\.\d+)?", m.group(1))}
    return nums | {int(m.group(1)) for m in _INV_TEXTO.finditer(sujeito)}


def cos_por_dia(dados, nome, ano, mes):
    """{dia: [linhas do relato]} do comentário que o COS escreveu para o cliente (fato_comentario_dia do Nexus, 09/11/2026:
    "Eu só preciso que os comentários cheguem ao cliente pra explicar corretamente porque a disponibilidade está baixa
    naquele dia"). Pelo usina_id do de-para (Primavera junta as duas; várias paradas no dia, uma por linha, na ordem do
    COS). {} sem relato. A PARTE de uma usina (Ouro Branco I a V, 25/11/2026) lê o relato da usina inteira pelo código
    dela na Ronda COS (`CODIGO_COS`) e fica só com a linha do equipamento dela e a da usina inteira
    (`partes_da_tag`/`partes_do_texto`)."""
    p, casa = _linhas_do_cos(dados, nome)
    tags = ({str(o.get("registro") or ""): o.get("equipamentos_codigos") for o in (dados or {}).get("ocorrencia_cos") or []
             if o.get("registro")} if p else {})
    out = defaultdict(list)
    for r in (dados or {}).get("comentario_cos_dia") or []:
        d = _no_mes(r.get("dia"), ano, mes)
        if not d or not casa(r):
            continue
        linhas = str(r.get("relato_do_dia") or "").splitlines()
        regs = [x.strip() for x in str(r.get("registros") or "").split(";")]
        for i, linha in enumerate(linhas):
            linha = linha.strip()
            if not linha:
                continue
            if p:
                reg = regs[i] if len(regs) == len(linhas) else ""
                nums = partes_da_tag(tags[reg]) if reg in tags else partes_do_texto(linha)
                if nums and p[1] not in nums:
                    continue
            if linha not in out[d]:
                out[d].append(linha)
    return dict(out)


def _sim(v):
    return str(v).strip().lower() in ("1", "1.0", "true", "sim")


def fora_do_sol_por_dia(dados, nome, ano, mes):
    """{dia: [linhas]} das paradas do COS que tocaram o dia só FORA do período solar (07:30 às 17:30) e por isso não
    tiraram hora da disponibilidade (16/11/2026, a Ana: "essa ocorrência não está aparecendo na plataforma... Colorado 1
    aparece como disponibilidade 100%, mesmo havendo esta ocorrência"; a OS 18809, desligamento de 01:30 a 06:46 de 07/11;
    Levi: "Mostrar a parada a 100%"). Pelas ocorrências normalizadas e com hora real (`ocorrencia_cos`), pelo usina_id do
    de-para, como o relato do COS (cos_por_dia); a parte (Ouro Branco I a V, 25/11/2026) só com a do equipamento dela e a
    da usina inteira (pelo código da usina inteira, como em cos_por_dia)."""
    p, casa = _linhas_do_cos(dados, nome)
    out = defaultdict(list)
    for r in (dados or {}).get("ocorrencia_cos") or []:
        tipo = str(r.get("tipo_falha") or "").strip().upper()
        if not casa(r) or not (tipo in ROTULO_PARADA or tipo.startswith("DESLIG")):
            continue
        if p and (nums := partes_da_tag(r.get("equipamentos_codigos"))) and p[1] not in nums:
            continue
        if not _sim(r.get("normalizada")) or not _sim(r.get("hora_real")):
            continue
        ini, fim = _quando(r.get("inicio")), _quando(r.get("normalizado_em"))
        if ini is None or fim is None or fim <= ini:
            continue
        rot = ROTULO_PARADA.get(tipo) or tipo.replace("_", " ").capitalize()
        eq = [c.strip() for c in str(r.get("equipamentos_codigos") or "").split(";") if c.strip()]
        os_ = str(r.get("os") or "").strip()
        if ini.date() == fim.date():
            quando = f"de {ini:%H:%M} a {fim:%H:%M}"
        else:
            quando = f"de {ini:%d/%m} às {ini:%H:%M} a {fim:%d/%m} às {fim:%H:%M}"
        linha = (f"{rot}{' (' + ', '.join(eq) + ')' if eq else ''} {quando}"
                 f"{' (OS ' + os_ + ')' if os_.isdigit() else ''}: fora do período solar (07h30 às 17h30), "
                 f"não afeta a disponibilidade.")
        d = ini.date()
        while d <= fim.date():
            w0, w1 = dt.datetime.combine(d, SOL_INI), dt.datetime.combine(d, SOL_FIM)
            toca = min(fim, dt.datetime.combine(d + dt.timedelta(days=1), dt.time())) > max(ini, dt.datetime.combine(d, dt.time()))
            if (d.year, d.month) == (ano, mes) and toca and min(fim, w1) <= max(ini, w0) and (ini, linha) not in out[d]:
                out[d].append((ini, linha))
            d += dt.timedelta(days=1)
    return {d: [l for _i, l in sorted(v)] for d, v in out.items()}       # na ordem da hora em que começou


def ronda_por_dia(rondas, ids, ano, mes):
    """{dia: {sujidade, vegetacao}} — a última ronda de cada dia (Brasília) com algum nível lido, para o comentário do
    dia ("Ronda realizada: vegetação nível 3 e sujidade nível 4", Levi 09/10/2026)."""
    out = {}
    for r in sorted(rondas, key=lambda x: x["quando"]):
        q = r["quando"]
        if r["usina_id"] in ids and (q.year, q.month) == (ano, mes) and (r["sujidade"] or r["vegetacao"]):
            out[q.date()] = {"sujidade": r["sujidade"], "vegetacao": r["vegetacao"]}
    return out


def _junta_dias(por_dia, dsp, rnd, strings, trackers, osd=None):
    """O por_dia das OS e dos trackers + os dias com disponibilidade ou ronda. Dia novo vem com 0 de string/tracker
    quando o mês tem número (None quando não tem — nunca um zero de "sem medição"). `os`: o comentário do dia que ficou
    abaixo de 100% — as OS do Fracttal que o formaram; None = a parcela das OS ainda não publicada no mês (`osd` None)."""
    out = {p["dia"]: dict(p, disp=None, ronda=None, os=[]) for p in por_dia}
    for d in set(dsp) | set(rnd):
        k = d.strftime("%d/%m")
        p = out.setdefault(k, {"dia": k, "strings": 0 if strings is not None else None,
                               "trackers": 0 if trackers is not None else None, "disp": None, "ronda": None,
                               "os": []})
        p["disp"], p["ronda"] = dsp.get(d), rnd.get(d)
        if p["disp"] is not None and p["disp"] < 100:
            p["os"] = None if osd is None else list(osd.get(d) or [])
        else:
            p["os"] = []
    return sorted(out.values(), key=lambda p: (p["dia"][3:5], p["dia"][:2]))


def _trackers_por_dia(dados, nome, ano, mes):
    """{dia: trackers distintos parados no dia} da aba trackers_dia (a plataforma só publica o dia em que a usina
    comunicou). Chave (fonte, plant_id, tracker), como nos episódios: Brodowski são dois cadastros com TRK1..52 cada."""
    e_da, nomes, soma = _e_da_usina(nome), defaultdict(set), defaultdict(int)
    for r in dados.get("trackers_dia") or []:
        dia = _no_mes(r.get("dia"), ano, mes)
        if not dia or not e_da(r) or chave(r.get("comunicou")) not in COMUNICOU_CONTA:
            continue
        lst = [x.strip() for x in re.split(r"[,;]", str(r.get("trackers") or "")) if x.strip()]
        if lst:
            nomes[dia] |= {(r.get("fonte"), str(r.get("plant_id")), x) for x in lst}
        elif _qtd(r.get("qtd")):
            soma[dia] += _qtd(r.get("qtd"))
    return {d: len(nomes[d]) + soma[d] for d in set(nomes) | set(soma) if len(nomes[d]) + soma[d] > 0}


def _conta_tracker(r):
    """Episódio que conta: a usina comunicou em algum dia dele, ou o dia ainda não tem prova (o dia corrente sem a
    geração fechada — decisão do orquestrador, 08/10). dias_comunicou vazio (coluna ainda não publicada) conta."""
    dc = _int(r.get("dias_comunicou"))
    return dc is None or dc > 0 or (_int(r.get("dias_sem_prova")) or 0) > 0


def contar(dados, nome, ano, mes):
    """O card e a tabela do Diário: strings, trackers, por_dia e avisos da usina no mês.

    - Strings (rodada 2, Levi 08/10: "Strings é OS"): das OS de recomposição de string do Fracttal com o evento no mês.
      Sem OS: 0 se a plataforma mede as strings da usina (cobertura) e publicou as OS do mês; senão None ("—").
    - Trackers: DISTINTOS (fonte, plant_id, tracker) dos episódios com a usina comunicando — nunca menos que o de um
      dia da tabela. None sem medição ou sem o detalhe por dia publicado (a tabela diria "0" no dia de uma parada).
    - por_dia: um item por dia com OS (data do evento) ou tracker parado; dia sem ocorrência daquela coisa é 0 quando
      o mês tem número, e None quando não tem."""
    m = f"{ano}-{mes:02d}"
    da, a = _da_usina(nome, m), _atualizacao(dados, m)
    cob = [c for c in dados["cobertura"] if da(c)]

    oss = os_do_mes(dados, nome, ano, mes)
    if oss:
        strings = _conta_strings(oss)
    elif _publicada(a, "strings_os") and any((_int(c.get("dias_strings")) or 0) > 0 for c in cob):
        strings = 0
    else:
        strings = None

    t = {(r.get("fonte"), str(r.get("plant_id")), str(r.get("tracker")).strip())
         for r in dados["trackers_episodios"] if da(r) and _conta_tracker(r)}
    t_dia = _trackers_por_dia(dados, nome, ano, mes)
    med_t = bool(t) or bool(t_dia) or any((_int(c.get("dias_trackers")) or 0) > 0 for c in cob)
    trackers = max(len(t), max(t_dia.values(), default=0)) if med_t and _publicada(a, "trackers_dia") else None

    s_dia = defaultdict(list)
    for dia, o in oss:
        s_dia[dia].append((dia, o))
    por_dia = [{"dia": d.strftime("%d/%m"),
                "strings": _conta_strings(s_dia[d]) if d in s_dia else (0 if strings is not None else None),
                "trackers": (t_dia.get(d, 0) if trackers is not None else None)}
               for d in sorted(set(s_dia) | set(t_dia))]

    avisos = []
    if any(chave(o.get("origem")) == "estimado" for _d, o in oss):
        avisos.append(AVISO_ESTIMADO)
    sem_q = [d for d, o in oss if not _lista(o.get("strings")) and _qtd(o.get("qtd")) is None]
    if sem_q:
        avisos.append("%d OS de string sem quantidade (%s), fora da soma"
                      % (len(sem_q), ", ".join(d.strftime("%d/%m") for d in sorted(set(sem_q)))))
    return {"strings": strings, "trackers": trackers, "por_dia": por_dia, "avisos": avisos}


# Abas conferidas contra a contagem da `atualizacao` (a coluna da contagem tem o nome da aba).
ABAS_CONFERIDAS = ("strings_episodios", "trackers_episodios", "cobertura", "strings_os", "trackers_dia",
                   "disponibilidade_dia", "disponibilidade_os_dia")


def conferir(dados):
    """A leitura bate com a aba `atualizacao`? O sync troca linhas no lugar: lida no meio dele, um episódio pode vir
    duas vezes ou faltar. Diferença = ler de novo — nunca deduplicar (duas linhas iguais podem ser dois trackers de
    cadastros diferentes: Assis, out/2026).

    Mês com linha nas abas e sem linha na `atualizacao` também reprova (revisão de 08/10): aba renomeada, ainda não
    sincronizada ou lida vazia no meio do sync deixava a conferência passar por vacuidade, e a leitura parcial ia para
    o disco como boa. Rodada 2: as OS de string e os trackers por dia entram na mesma conferência (coluna vazia na
    `atualizacao` = aba ainda não publicada naquele mês, nada a conferir)."""
    publicados = {str(a.get("mes")) for a in dados["atualizacao"]}
    for aba in ABAS_CONFERIDAS:
        if any(str(r.get("mes")) not in publicados for r in dados.get(aba) or []):
            return False
    for a in dados["atualizacao"]:
        m = str(a.get("mes"))
        for aba in ABAS_CONFERIDAS:
            esperado = _int(a.get(aba))
            if esperado is None:
                continue                      # coluna que ainda não existia quando o mês foi publicado
            if sum(1 for r in dados.get(aba) or [] if str(r.get("mes")) == m) != esperado:
                return False
    return True


def _mes_info(dados, ano, mes, hoje):
    """(parcial_ate, atualizado_em). O aviso de mês parcial sai do FIM do período publicado, não do relógio: no dia 1º,
    com o fechamento do mês anterior ainda por sair, o mês não pode aparecer como fechado (revisão de 08/10).
    `hoje` fica na assinatura porque a rota o passa; a conta não depende mais dele."""
    a = next((x for x in dados["atualizacao"] if str(x.get("mes")) == f"{ano}-{mes:02d}"), None)
    if not a:
        return None, None
    try:
        fim = dt.date.fromisoformat(str(a.get("periodo_fim") or "")[:10])
    except ValueError:
        fim = None
    ultimo = dt.date(ano + mes // 12, mes % 12 + 1, 1) - dt.timedelta(days=1)
    parcial = fim.strftime("%d/%m") if fim and (fim.year, fim.month) == (ano, mes) and fim < ultimo else None
    return parcial, a.get("atualizado_em")


def resposta(dados, nome, ano, mes, hoje, trips=None, bd=None, pot_kwp=None, disp=None, grid=None, com_bd=None,
             grid_bd=False, cos_no_bd=False):
    """A resposta da rota /api/t/operacao — sempre com as chaves de CHAVES, nem uma a mais. `bd` = ({dia: disp %},
    {dia: [linhas]}) dos comentários do BD_Thopen (disp_comentarios.por_dia), no lugar das OS (30/10/2026). `pot_kwp`: a
    potência da usina no registro do 5080, para a PARTE de uma usina do Gerencial (04/11/2026). `disp` = {dia: disp %}
    por exceção (disp_excecao, 06/11/2026): troca só o número do dia; o comentário segue o das OS ou o do BD. Sem o
    `bd`, o comentário do dia é o relato do COS (cos_por_dia, 09/11/2026) e, no dia sem relato, a frase das OS.
    `cos_no_bd` (a assistida em outubro, `disp_comentarios.cos_no_comentario`, 25/11/2026): com o `bd`, o relato do COS
    vence o comentário do BD_Thopen no dia em que existe; o dia sem relato fica com o do BD, e o número não muda."""
    r = dict.fromkeys(CHAVES)
    r.update(usina=nome, ano=ano, mes=mes, disponivel=False, por_dia=[], avisos=[], trip_pendente=False,
             regua={k: {str(n): f for n, f in v.items()} for k, v in REGUA.items()})
    if (ano, mes) < DESDE:
        r["motivo"] = "antes de 10/2026"
        return r
    if dados is None:
        r["motivo"] = "carregando"
        return r
    # Antes de a plataforma publicar o plant_id, contar tracker "distinto" juntaria os dois cadastros da Brodowski (52
    # em vez de 103): melhor nenhum número do que um número pela metade na tela do cliente. Só as linhas DESTA usina
    # contam (revisão de 08/10: uma linha da Athon, da Renogrid ou da 2C sem plant_id travava todas as usinas da
    # Thopen). Rodada 2: vale para os trackers (episódios e por dia); as strings vêm das OS, contadas por usina +
    # inversor + string, e os episódios da régua de 2 h não dão mais número ao card.
    da, e_da = _da_usina(nome, f"{ano}-{mes:02d}"), _e_da_usina(nome)
    sem_pid = (any(x.get("plant_id") in (None, "") for x in dados["trackers_episodios"] if da(x))
               or any(x.get("plant_id") in (None, "") for x in dados.get("trackers_dia") or []
                      if e_da(x) and _no_mes(x.get("dia"), ano, mes)))
    if sem_pid:
        r["motivo"] = "aguardando a plataforma publicar o plant_id"
        return r
    r.update(contar(dados, nome, ano, mes))
    ids = ids_da_usina(dados["de_para"], nome)
    rnd = {}
    if ids:
        # desde 09/10 as rondas sem OS vêm no mesmo livro do App (rondas_com_os, os=None); a chave antiga só existe
        # em dado de teste
        rondas = rondas_com_os(dados["rondas_com_os"]) + rondas_sem_os(dados.get("rondas_sem_os") or [])
        r["zeladoria"] = zeladoria(rondas, ids, ano, mes)
        rnd = ronda_por_dia(rondas, ids, ano, mes)
    else:
        r["zeladoria"] = dict(SEM_CADASTRO)
    # rodada 4: Disp (%) e a ronda do dia na tabela; a disponibilidade do mês é a média dos dias — a mesma conta do
    # Gerencial (HORAS_SOL por dia, 10 h desde 05/11/2026: 100·(1 − Σh/10n) é a média dos dias)
    dsp = disp if disp is not None else (disp_por_dia(dados, nome, ano, mes, pot_kwp) if bd is None else bd[0])
    cos_osd = None
    if bd is None or grid is not None:
        # o relato do COS vence a frase seca das OS no mesmo dia (09/11/2026); no mês da planilha ele vai também ao
        # "Comentário Grid" da usina pelo BD (16/11/2026)
        cos_osd, cos = os_por_dia(dados, nome, ano, mes, trips, pot_kwp), cos_por_dia(dados, nome, ano, mes)
        if cos:
            cos_osd = {**(cos_osd or {}), **cos}
    osd = cos_osd if bd is None else bd[1]
    if bd is not None and cos_no_bd:
        # 25/11/2026: na assistida de outubro o relato do COS vence o comentário do BD_Thopen no mesmo dia (o COS
        # cadastrou os desligamentos que o BD não trazia); o dia sem relato segue com o do BD
        cos_do_dia = cos_por_dia(dados, nome, ano, mes)
        if cos_do_dia:
            osd = {**bd[1], **cos_do_dia}
    manual = comentarios_pv.por_dia(nome, ano, mes)
    if manual and osd is not None:
        # 26/11/2026: o dia de outubro abaixo de 100% que ficou sem comentário leva o texto escrito pela PV Operation
        # (Fernando, Thopen: "coloca um comentário [...] só pra não deixar em branco"); qualquer comentário do dia vence
        osd = {**manual, **{d: v for d, v in osd.items() if v}}
    subst = comentarios_pv.substituicoes(nome, ano, mes)
    if subst and osd is not None:
        # 01/12/2026 (Santo Anastácio): o dia em que a "parada" era leitura da PV leva só o texto escrito, no lugar do que
        # viesse (o relato do COS desses dias saía dos cadastros feitos pela PV, já descartados)
        osd = {**osd, **subst}
    troca = comentarios_pv.trocas(nome, ano, mes)
    if troca and osd is not None:
        # 30/11/2026 (furtos de novembro): a linha fixa do Nexus para a aberta ("Inversor 1.2 desligado desde ..., em
        # atendimento pelo COS") dá lugar à que diz o que houve; só a linha IGUAL é trocada
        osd = dict(osd)
        for d, pares in troca.items():
            if osd.get(d):
                de_para = dict(pares)
                osd[d] = [de_para.get(x, x) for x in osd[d]]
    extra = comentarios_pv.complementos(nome, ano, mes)
    if extra and osd is not None:
        # 26/11/2026 (conferência comentário × disponibilidade): no dia em que o comentário não explica a perda, o texto
        # escrito vai DEPOIS dele, sem tirar nada (Nova Londrina: a perda vem da leitura da PV; o inversor gerou)
        osd = dict(osd)
        for d, ls in extra.items():
            base = list(osd.get(d) or [])
            osd[d] = base + [x for x in ls if x not in base]
    r["por_dia"] = _junta_dias(r["por_dia"], {d: round(v, 1) for d, v in dsp.items()}, rnd, r["strings"],
                               r["trackers"], osd)
    r["fonte_disp"] = "os" if bd is None else "bd_comentarios"
    # a "Disponibilidade Grid" da janela (16/11/2026, Levi: a coluna da planilha da Thopen, os comentários e "a
    # disponibilidade grid, com as regras da grid... 7h30 às 17h30, porém mais baseados nas ocorrências do COS"; todos
    # veem). `grid` = {dia: disp %} pela nossa conta quando o número do mês é o da planilha (a exceção); sem a planilha, a
    # coluna Grid é o próprio número do dia. E cada número com o seu comentário (Levi: "tem algum jeito da disponibilidade
    # Thopen e a Grid terem comentários diferentes? Se sim, bota uma coluna de comentários para disponibilidade Grid
    # também"): no mês da planilha, `com_thopen` = o comentário do BD_Thopen do dia (`com_bd`, o que a equipe escreve) e
    # `com_grid` = o que formou a conta da Grid (as ocorrências do COS no dia com perda, a parada fora do período solar
    # no dia a 100%; na usina que a Grid conta pelo BD, `grid_bd`, o comentário do BD)
    r["planilha_thopen"] = grid is not None
    gr = {d.strftime("%d/%m"): round(v, 1) for d, v in (grid or {}).items()}
    fs = ({d.strftime("%d/%m"): v for d, v in fora_do_sol_por_dia(dados, nome, ano, mes).items()}
          if bd is None or (grid is not None and not grid_bd) else {})
    bdd = {d.strftime("%d/%m"): v for d, v in (com_bd or {}).items()}
    cos_subst = {**cos_osd, **subst} if subst and cos_osd is not None else cos_osd
    cosd = {d.strftime("%d/%m"): v for d, v in (cos_subst or {}).items()}
    bdg = {d.strftime("%d/%m"): v for d, v in (bd[1] if (grid_bd and bd is not None) else {}).items()}
    for p in r["por_dia"]:
        p["disp_grid"] = gr.get(p["dia"]) if grid is not None else p.get("disp")
        if grid is not None:
            g = p["disp_grid"]
            p["com_thopen"] = list(bdd.get(p["dia"]) or [])
            if grid_bd:
                p["com_grid"] = list(bdg.get(p["dia"]) or [])
            elif g is not None and g < 100:
                p["com_grid"] = list(cosd.get(p["dia"]) or [])
            else:
                p["com_grid"] = list(fs.get(p["dia"]) or [])
    if bd is None:
        # o dia a 100% com parada fora do período solar leva a parada assim mesmo (16/11/2026, fora_do_sol_por_dia)
        for p in r["por_dia"]:
            if p.get("disp") is not None and p["disp"] >= 100 and fs.get(p["dia"]):
                p["fora_sol"] = list(fs[p["dia"]])
    if bd is not None:
        # o comentário da equipe vai também no dia que ficou em 100% (a falha de comunicação, que não conta)
        com = {d.strftime("%d/%m"): v for d, v in osd.items()}
        for p in r["por_dia"]:
            if com.get(p["dia"]):
                p["os"] = list(com[p["dia"]])
    r["disponibilidade"] = round(sum(dsp.values()) / len(dsp), 2) if dsp else None
    r["parcial_ate"], r["atualizado_em"] = _mes_info(dados, ano, mes, hoje)
    r["disponivel"] = True
    return r
