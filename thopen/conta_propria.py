"""A conta do próprio dashboard, para não depender do cadastro de equipamentos (02/12/2026, Levi: "resolva no dashboard,
não podemos ficar tão dependentes assim").

A disponibilidade do dia vem da plataforma (`falhas_performance · disponibilidade_dia`), que conta a Ronda COS sobre o
cadastro de equipamentos do Nexus. Quando o cadastro está errado, o número sai errado, e o conserto do cadastro depende
do banco da T.I. (em 02/12/2026 ele recusou as gravações a tarde inteira, com 502). Os dois casos da conferência de
novembro (a planilha do COS de 02/12, aba Pendente) ficam aqui, puros e testáveis:

- **A usina que o dashboard conta pela Ronda COS** (`PELA_RONDA`): a AP. do Taboado (no Fracttal, Aparecida do Taboado 3,
  THPN-ADT300) tem 3 inversores e o 1.3 está parado desde 19/10, ocorrência aberta na Ronda COS. A plataforma não a
  calcula (o cadastro liga a chave dela à Aparecida do Taboado 1 e 2), e o BD_Thopen tem a parada sem a volta: as duas
  contas davam 100%. Aqui: as normalizações e as abertas da Ronda COS (as mesmas regras da plataforma: desligamento conta,
  falha de comunicação só com a geração parada), cada uma com a fração da usina que tira (os inversores citados ÷ os da
  usina; o 1.4 do Fracttal não é inversor dela, Levi: "Considere que tem 3 inversores, tá? Ignore esse 1.4"), na janela
  de sol. Com o 1.3 parado, 66,667% por dia.
- **A cabine que a plataforma contou como a usina inteira** (`CABINES`): a Barretos tem duas cabines de 3.069,5 kWp (o
  SKID 2 são os inversores 2.1 a 2.20), e o cadastro ficou com uma UG só (06/11): a OS 19937 de 19/11 (o QGBT 2 desarmou,
  das 06:37 às 08:45) saiu "Cabine 2" com os 6.139 kWp da usina, 87,5% no dia. Aqui a linha da OS de cabine com o kWp da
  usina inteira passa a valer 1 ÷ cabines (o kWp e as horas), e o dia é refeito: 93,75%.

Quando o cadastro do Nexus for acertado, a plataforma passa a dar o mesmo número e estas tabelas podem sair.
"""
import datetime as dt
import re
from calendar import monthrange

import disp_comentarios

# {usina do 5080: {"codigo": a usina na Ronda COS, "inversores": os inversores dela, "cabines": quantas}}
PELA_RONDA = {"AP. do Taboado": {"codigo": "THPN-ADT300", "inversores": frozenset({"1.1", "1.2", "1.3"}), "cabines": 1}}
DESDE = (2026, 11)          # outubro está fechado (a reabertura é só com o OK do Levi)
# {usina do Gerencial: quantas cabines de mesma potência ela tem}
CABINES = {"barretos": 2}

# as regras da plataforma (plataforma/disponibilidade.py: veredito_normalizacao, COS_TIPOS_*, SUF_CABINE)
TIPOS_PARADA = ("ATUACAO_PROTECAO", "INVERSOR_OFFLINE", "FALHA_CONCESSIONARIA")
TIPOS_USINA = ("DESLIGAMENTO_USINA", "FALHA_CONCESSIONARIA")
SUF_CABINE = ("CABN", "SKID", "QGBT", "PECN", "DTRF")
HORAS_SOL = disp_comentarios.SOL_FIM_H - disp_comentarios.SOL_INI_H
_BRT = dt.timezone(dt.timedelta(hours=-3))
_INV = re.compile(r"-(?:INVR|DINV)(\d+\.\d+)$")
_CAB = re.compile(r"-(?:%s)(\d+)$" % "|".join(SUF_CABINE))
_ESCOPO_CABINE = re.compile(r"(?i)^\s*cabine\s*\d+")


def _um(v):
    return str(v).strip().lower() in ("1", "1.0", "true", "sim")


def _txt(v):
    return "" if v is None else str(v).strip()


def _hora(v):
    """O horário da Ronda COS ("2026-10-19T10:20:00-03:00") em Brasília, sem fuso; None se não der."""
    try:
        t = dt.datetime.fromisoformat(_txt(v))
    except ValueError:
        return None
    return t.astimezone(_BRT).replace(tzinfo=None) if t.tzinfo else t


def pela_ronda(nome, ano, mes):
    """A usina é contada aqui, pela Ronda COS, neste mês?"""
    return nome in PELA_RONDA and (ano, mes) >= DESDE


def _conta(r):
    """A ocorrência tira disponibilidade? (a regra da plataforma: desligamento e parada contam; falha de comunicação só
    com a geração parada)."""
    tipo = _txt(r.get("tipo_falha")).upper()
    if "COMUNIC" in tipo:
        return _um(r.get("geracao_parou"))
    return "DESLIG" in tipo or tipo in TIPOS_PARADA


def fracao(r, cfg):
    """A fração da usina que a ocorrência tira: a usina inteira pelo tipo ou sem equipamento; as cabines citadas ÷ as da
    usina; os inversores citados que são da usina ÷ os da usina (o inversor de fora não tira nada); o código que não é
    nem cabine nem inversor, a usina inteira."""
    if _txt(r.get("tipo_falha")).upper() in TIPOS_USINA:
        return 1.0
    cods = [c for c in (_txt(x).upper() for x in _txt(r.get("equipamentos_codigos")).split(";")) if c]
    if not cods:
        return 1.0
    cabs = {m.group(1) for m in (_CAB.search(c) for c in cods) if m}
    invs = {m.group(1) for m in (_INV.search(c) for c in cods) if m}
    if cabs:
        return min(1.0, len(cabs) / (cfg.get("cabines") or 1))
    if len(invs) < len(cods):
        return 1.0
    lista = cfg.get("inversores") or frozenset()
    return min(1.0, len(invs & lista) / len(lista)) if lista else 1.0


def eventos(dados, nome, agora=None):
    """{(início, fim, fração)} das ocorrências da Ronda COS da usina: as normalizadas, até a volta, e as ainda abertas,
    até `agora` (a que já foi normalizada conta uma vez, pela volta)."""
    cfg = PELA_RONDA[nome]
    cod = cfg["codigo"].upper()
    agora = agora or dt.datetime.now()
    da_usina = [r for r in dados.get("ocorrencia_cos") or [] if _txt(r.get("usina_codigo")).upper() == cod]
    fechadas = {_txt(r.get("registro")) for r in da_usina if _um(r.get("normalizada"))}
    out = set()
    for r in da_usina:
        if not (_um(r.get("normalizada")) and _um(r.get("hora_real")) and _conta(r)):
            continue
        ini, fim = _hora(r.get("inicio")), _hora(r.get("normalizado_em"))
        if ini and fim and fim > ini:
            out.add((ini, fim, fracao(r, cfg)))
    for r in dados.get("ocorrencia_aberta_cos") or []:
        if _txt(r.get("usina_codigo")).upper() != cod or _txt(r.get("registro")) in fechadas or not _conta(r):
            continue
        ini = _hora(r.get("inicio"))
        if ini and agora > ini:
            out.add((ini, agora, fracao(r, cfg)))
    return {e for e in out if e[2] > 0}


def por_dia(dados, nome, ano, mes, hoje=None, agora=None):
    """{dia: disponibilidade %} da usina no mês, dos dias fechados (até ontem), pela Ronda COS; dia sem ocorrência = 100."""
    if not dados.get("ocorrencia_cos") or "ocorrencia_aberta_cos" not in dados:
        return {}       # sem a leitura da Ronda COS, nada de 100% de mentira: o mês fica no BD, como antes
    hoje = hoje or dt.date.today()
    ate = min(dt.date(ano, mes, monthrange(ano, mes)[1]), hoje - dt.timedelta(days=1))
    evs = eventos(dados, nome, agora)
    out, d = {}, dt.date(ano, mes, 1)
    while d <= ate:
        out[d] = 100.0 * (1 - disp_comentarios._perda_do_dia(d, evs) / HORAS_SOL)
        d += dt.timedelta(days=1)
    return out


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def corrigir_cabines(dados):
    """A OS de cabine que a plataforma contou com o kWp da usina inteira, nas usinas de `CABINES`, passa a valer uma
    cabine: o kWp e as horas da linha da OS ÷ cabines, e o dia (h_perdidas e disp) refeito com a diferença. Marca a linha
    (`cabine_pelo_dashboard`): rodar de novo não corrige duas vezes. -> quantas linhas corrigiu."""
    dias = {}
    for r in dados.get("disponibilidade_dia") or []:
        dias[(disp_comentarios._norm(r.get("usina")).strip(), _txt(r.get("dia"))[:10])] = r
    n = 0
    for o in dados.get("disponibilidade_os_dia") or []:
        u = disp_comentarios._norm(o.get("usina")).strip()
        nc = CABINES.get(u)
        if not nc or o.get("cabine_pelo_dashboard") or not _ESCOPO_CABINE.match(_txt(o.get("escopo"))):
            continue
        dia = dias.get((u, _txt(o.get("dia"))[:10]))
        pot, kwp, h = _f((dia or {}).get("pot_kwp")), _f(o.get("kwp")), _f(o.get("h_perdidas"))
        if not pot or kwp is None or h is None or kwp < pot * 0.99:
            continue                    # a plataforma já deu a cabine (ou a linha não tem com o que comparar)
        o.update(kwp=round(pot / nc, 3), h_perdidas=round(h / nc, 6), cabine_pelo_dashboard=nc)
        hd = _f(dia.get("h_perdidas"))
        if hd is not None:
            hd = max(0.0, hd - (h - h / nc))
            dia.update(h_perdidas=round(hd, 6), disp=round(100.0 * (1 - hd / HORAS_SOL), 3))
        n += 1
    return n
