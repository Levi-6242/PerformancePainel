# -*- coding: utf-8 -*-
"""A disponibilidade pelos comentários do BD_Thopen (30/10/2026), para as usinas que a Ronda COS não cobre.

Levi, 30/10/2026, com a lista das usinas: "A disponibilidade dessas UFVs devem ser calculados de acordo com os
comentários do BD_Thopen e os comentários também". São as que não têm normalização do COS nem conta na plataforma (só a
Cambé tem). A coluna de disponibilidade do BD não serve em outubro: vazia em quase todas, 100% na Nova Iguaçu com a usina
desligada de 30/09 a 09/10 pelo comentário, e 0% na Segredo o mês inteiro. O que vale é o período escrito no comentário
da equipe, que segue um molde: "<tipo> - <detalhe> - 04/10 às 09:35h ao 09/10 às 07:14h" (ou "08/10 08:38 às 09:55" no
mesmo dia), uma linha por evento.

Decisões dele no mesmo dia: falha de comunicação NÃO conta (a regra de sempre: falta de comunicação não é parada);
desligamento de cabine conta a potência média de uma cabine (1 ÷ nº de cabines); desligamento de usina (ou usina
parada), a usina inteira. O de-para da usina, das cabines e dos inversores é a própria aba do BD_Thopen (decisão dele,
30/10/2026: cinco dessas usinas nem estão no Registro mestre do Nexus): as colunas "Inversor N.M" dizem as cabines (N) e
os inversores; sem elas, as cabines do cadastro do Nexus; sem nada, a usina inteira. Desligamento de inversor conta os
inversores citados na linha ("Inversor 1.3 e 1.4") ÷ os da usina (um, se não citar). A conta é a mesma do Gerencial:
janela de sol 07:30–17:30, 10 h por dia (a da Thopen desde 05/11/2026; antes 06–18 h), perda = fração da potência ×
horas.
Módulo puro: sem rede.
"""
import re
import unicodedata
from datetime import date, datetime, timedelta

# as usinas do Dashboard Thopen (o nome da aba do BD_Thopen) que seguem os comentários; a lista do Levi trazia os
# nomes de lá: "Aparecida do Taboado" = AP. do Taboado, "Pacaembu - Sítio Areia Branca 1.1 e 1.2" = Pacaembu (a Areia Branca até 09/12/2026),
# "Nova Iguaçu 2.1 e 2.2" = Nova Iguaçu, "Segredo 1.1 a 1.5" = Segredo. As Sol Maior GD I a V não estão no dashboard
# Aruanã, Sapopema e Segredo saíram no mesmo dia (Levi: "Passam para o COS"): o COS registrou os desligamentos delas, e
# elas seguem a régua do COS na plataforma
USINAS = frozenset({"Rondonópolis", "AP. do Taboado", "Pacaembu", "Monte Aprazível", "Nova Iguaçu", "Cambé"})
# as usinas ASSISTIDAS: o comentário do dia é o do BD_Thopen, qualquer que seja a conta da disponibilidade (Levi,
# 09/11/2026: "Para as usinas assistidas tem que puxar os comentários conforme BD_Thopen, os comentários a parte são só
# para o resto", com a lista de 06/11: as Sol Maior GD I a V são a Lyon, as Segredo 1.1 a 1.5 a Segredo). As outras
# seguem o relato do COS e as OS. Contém as USINAS (que seguem o BD também no número)
ASSISTIDAS = USINAS | frozenset({"Aruanã", "Lyon", "Sapopema", "Segredo"})
# as que saem do BD_Thopen de 11/2026 em diante, no número e no comentário, e seguem o relato do COS e a disponibilidade
# da plataforma como as outras (Willian, COS, 25/11/2026): a operação assistida passou a ser registrada na Ronda COS em
# 21/11, com o retroativo de 01 a 20/11 pelo grupo dela, e a Cambé, a Sapopema e a Segredo voltaram ao O&M em 14/11. O
# caso que motivou: a Areia Branca saía a 100% e sem comentário em 04/11, desligada das 02:22 às 12:00 (trip 81), porque
# o BD_Thopen não tinha a linha; a plataforma já dava 55%. Outubro fica como estava (a exceção de 06/11 e o mês fechado
# em 13/11). Rondonópolis e AP. do Taboado seguem no BD: a plataforma ainda não tem a disponibilidade_dia delas (sem ela
# o card cairia no Histórico Carteira); entram aqui quando tiverem. As duas listas de cima não mudam: outubro depende delas
SEGUEM_O_COS = frozenset({"Pacaembu", "Monte Aprazível", "Nova Iguaçu", "Lyon", "Aruanã", "Cambé", "Sapopema",
                          "Segredo", "AP. do Taboado"})
COS_DESDE = (2026, 11)
# O CORTE NO DIA 21 (30/11/2026, Levi: "como a gente combinou: do dia 1 ao 20 segue o modelo antigo, do dia 21 para frente
# é o modelo novo"; a assistida entrou na Ronda COS em 21/11). No mês do corte o dashboard calcula os dois modelos e junta
# pelo dia (`dashboard_thopen._pelo_corte`); dali em diante, o mês inteiro no novo. A AP. do Taboado (no Fracttal,
# Aparecida do Taboado 3; o cliente segue vendo AP. do Taboado) entrou na lista no mesmo dia: o inversor 1.3 está parado
# desde 19/10 na Ronda COS, e o BD_Thopen dava 100%. Enquanto a plataforma não tiver a conta dela (a usina fora da aba
# Equipamentos do BD_Performance), ela fica no modelo antigo: número pela metade não vai para a tela
COS_DIA = 21
# o dia do corte da usina, quando não é o COS_DIA (02/12/2026, Levi: "tem um inversor o período inteiro desligado, sendo
# que a disponibilidade lá está 100%. Faça esse cálculo do jeito certo. Considere que tem 3 inversores"): a AP. do Taboado
# segue a Ronda COS o mês inteiro de novembro. O BD_Thopen tem a parada do inversor 3 escrita sem a volta ("19/10 ás
# 10:20h", repetida de 01 a 05/11 e em branco depois), e a conta pelo BD só conta período com início e fim: o modelo
# antigo dava 100% em todo dia, com 1 dos 3 inversores parado desde 19/10 (a ocorrência aberta da Ronda COS)
COS_DIA_DA_USINA = {"AP. do Taboado": 1}
# OUTUBRO, SÓ NO COMENTÁRIO (25/11/2026, Willian, COS: "Segredo e Cambé, nós podemos fazer isso, certo?" e "Sim, faça
# agora"). O Levi conferiu o dashboard às 14:30 de 25/11: 16 dias de outubro de Segredo e Cambé abaixo de 100% sem
# comentário, porque nas assistidas "o comentário do dashboard vem do BD_Thopen, e o BD não tem esses dias". O COS
# cadastrou esses desligamentos na Ronda COS com prova (o histórico de alarmes da PV Operation e o próprio BD_Thopen), e
# o Nexus manda o relato desde 01/10. Nas ASSISTIDAS, de outubro em diante, o comentário do dia passa a ser o relato do
# COS quando ele existe; no dia sem relato fica o do BD_Thopen (nada que a equipe escreveu some). O número não muda: a
# exceção de 06/11 e o fechamento de 13/11 seguem valendo. De 11/2026 em diante as de SEGUEM_O_COS já seguem o COS
# inteiro; a regra vale ainda para Rondonópolis e AP. do Taboado, que seguem no BD
COS_NO_COMENTARIO_DESDE = (2026, 10)
# o período solar da Thopen, em horas decimais (Levi, 05/11/2026: "na verdade será das 07:30 as 17:30"), o mesmo da
# plataforma (disponibilidade.JANELA_POR_CLIENTE) e do operacao_mes.HORAS_SOL
SOL_INI_H, SOL_FIM_H = 7.5, 17.5


def corte_cos(usina, ano, mes):
    """O dia do mês em que a usina passa ao modelo novo (o relato do COS e a disponibilidade da plataforma): None = o mês
    inteiro no antigo, 1 = o mês inteiro no novo, COS_DIA no mês de COS_DESDE."""
    if usina not in SEGUEM_O_COS or (ano, mes) < COS_DESDE:
        return None
    return COS_DIA_DA_USINA.get(usina, COS_DIA) if (ano, mes) == COS_DESDE else 1


def segue_o_cos(usina, ano, mes, novo=None):
    """A usina de SEGUEM_O_COS no modelo novo: sai do BD_Thopen (número e comentário) e segue o relato do COS e a
    disponibilidade da plataforma. `novo`, no mês do corte: qual dos dois modelos (o dashboard calcula os dois e junta pelo
    dia); sem ele, só o mês inteiro no novo. Fora da lista e antes de COS_DESDE, False (vale o que já valia)."""
    c = corte_cos(usina, ano, mes)
    if c is None:
        return False
    return bool(novo) if novo is not None else c == 1


def cos_no_comentario(usina, ano, mes, novo=None):
    """A assistida que ainda puxa o comentário do BD_Thopen (outubro, ou Rondonópolis e AP. do Taboado depois): o relato
    do COS vence o do BD no dia em que existe; o dia sem relato fica com o do BD (25/11/2026). Fora das ASSISTIDAS, antes
    de COS_NO_COMENTARIO_DESDE e na que já segue o COS inteiro (`segue_o_cos`), False."""
    return (usina in ASSISTIDAS and (ano, mes) >= COS_NO_COMENTARIO_DESDE
            and not segue_o_cos(usina, ano, mes, novo))


def _na_hora(d, h):
    return datetime(d.year, d.month, d.day) + timedelta(hours=h)

_PERIODO = re.compile(
    r"(\d{1,2})/(\d{1,2})(?:/\d{2,4})?\s*(?:as|a)?\s*(\d{1,2})[:h](\d{2})\s*h?\s*"
    r"(?:as|ao|a|ate|-)\s*(?:(\d{1,2})/(\d{1,2})(?:/\d{2,4})?\s*(?:as|a)?\s*)?(\d{1,2})[:h](\d{2})")


def _norm(s):
    return unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()


def tipo_da_linha(linha):
    """'comunicacao' (não conta), 'cabine', 'inversor', 'usina' ou None (não é parada). A cabine vence o inversor ("a
    cabine caiu e os inversores dela junto")."""
    t = _norm(linha)
    if "comunic" in t:
        return "comunicacao"
    if "deslig" in t or "parad" in t:
        if any(k in t for k in ("cabine", "skid", "qgbt")):
            return "cabine"
        return "inversor" if "inversor" in t else "usina"
    return None


def inversores_citados(linha):
    """Quantos inversores a linha cita ("Inversor 1.3 e 1.4" = 2); pelo menos um."""
    return max(1, len(set(re.findall(r"(?<![\d/:])\d{1,2}\.\d{1,2}(?![\d/:])", str(linha or "")))))


def _ano(mes_lido, ref):
    """O ano da data do comentário: o do dia em que ele foi escrito, virando o ano quando o mês está do outro lado."""
    if mes_lido - ref.month > 6:
        return ref.year - 1
    if ref.month - mes_lido > 6:
        return ref.year + 1
    return ref.year


def periodos(texto, ref):
    """[(tipo, início, fim, linha)] das linhas do comentário escrito no dia `ref` (date). Linha sem período ou com o
    fim antes do início não entra."""
    out = []
    for linha in str(texto or "").splitlines():
        linha = linha.strip()
        tipo = tipo_da_linha(linha)
        m = _PERIODO.search(_norm(linha))
        if not linha or tipo is None or not m:
            continue
        d1, m1, h1, n1, d2, m2, h2, n2 = m.groups()
        try:
            ini = datetime(_ano(int(m1), ref), int(m1), int(d1), int(h1), int(n1))
            fd, fm = (int(d2), int(m2)) if d2 else (int(d1), int(m1))
            fim = datetime(_ano(fm, ref), fm, fd, int(h2), int(n2))
        except ValueError:
            continue
        if fim > ini:
            out.append((tipo, ini, fim, linha))
    return out


def _perda_do_dia(dia, eventos):
    """Horas equivalentes perdidas no dia: a maior fração ativa em cada trecho da janela de sol (a usina inteira cobre a
    cabine; duas cabines ao mesmo tempo somam, até a usina)."""
    js, jf = _na_hora(dia, SOL_INI_H), _na_hora(dia, SOL_FIM_H)
    evs = [(max(a, js), min(b, jf), f) for a, b, f in eventos if b > js and a < jf]
    bordas = sorted({x for a, b, _f in evs for x in (a, b)})
    h = 0.0
    for a, b in zip(bordas, bordas[1:]):
        ativos = [(ini, fim, f) for ini, fim, f in evs if ini <= a and fim >= b]
        if ativos:
            h += min(1.0, sum(f for *_x, f in ativos)) * (b - a).total_seconds() / 3600
    return h


def fracao(tipo, linha, n_cabines=None, n_inversores=None):
    """A fração da potência que o evento tira: a usina inteira, uma cabine (1 ÷ cabines) ou os inversores citados
    (÷ inversores). Sem o número, a fração do nível de cima (a cabine, e sem ela a usina inteira)."""
    if tipo == "inversor" and n_inversores:
        return min(1.0, inversores_citados(linha) / n_inversores)
    if tipo in ("cabine", "inversor") and n_cabines:
        return 1.0 / n_cabines
    return 1.0


def por_dia(registros, ano, mes, ate, n_cabines=None, n_inversores=None):
    """({dia: disponibilidade %}, {dia: [linhas do comentário]}) da usina no mês, dos dias até `ate` (inclusive).
    `registros`: os do BD_Thopen ({data, com}), do mês e de antes (o comentário de 30/09 diz o desligamento que entra em
    outubro). O mesmo evento escrito em vários dias conta uma vez. Dia sem evento = 100."""
    eventos, linhas, comentarios = set(), {}, {}
    for r in registros:
        d = r.get("data")
        if not d or not r.get("com"):
            continue
        for tipo, ini, fim, linha in periodos(r["com"], d):
            if tipo in ("usina", "cabine", "inversor"):
                eventos.add((ini, fim, fracao(tipo, linha, n_cabines, n_inversores)))
            linhas.setdefault((ini, fim), linha)
        if (d.year, d.month) == (ano, mes) and d <= ate:
            comentarios[d] = [x.strip() for x in str(r["com"]).splitlines() if x.strip()]
    disp, d = {}, date(ano, mes, 1)
    while d.month == mes and d <= ate:
        disp[d] = round(100.0 * (1 - _perda_do_dia(d, eventos) / (SOL_FIM_H - SOL_INI_H)), 3)
        if disp[d] < 100 and d not in comentarios:      # o desligamento escrito noutro dia e que pega este
            js, jf = _na_hora(d, SOL_INI_H), _na_hora(d, SOL_FIM_H)
            comentarios[d] = sorted({linhas[(a, b)] for a, b, _f in eventos if b > js and a < jf})
        d += timedelta(days=1)
    return disp, comentarios


# AS UGs CITADAS, COM LISTA E FAIXA (09/12/2026). A 1ª linha das UGs lia só o 1º número: "Cabine 1 e Cabine 2 desligadas"
# (a Segredo em 22/11, 7 h 35 min) tirava tudo da UG 1 e nada da UG 2, e a média das UGs dava 60,00 com a usina em 49,70.
# Agora vale o plural, a lista ("1 e 2", "1, 2 e 4"), a faixa ("1 a 4", "Inversores 1.1 a 4.8") e mais de uma citação
_NUM = r"0*\d+(?![\d/:.])"            # o número da UG, não a data (22/11), a hora (08:15) nem o inversor (1.5)
_UG_PALAVRA = r"\b(?:cabines?|skids?|ugs?|eletrocentros?|qgbts?)\s*(" + _NUM + r"(?:\s*(?:,|e|a|ate|-)\s*" + _NUM + r")*)"
_INV_FAIXA = r"(?<![\d/:])(\d{1,2})\.(\d{1,2})(?:\s*(?:a|ate|-)\s*(\d{1,2})\.(\d{1,2}))?(?![\d/:])"


def ugs_citadas(texto, n_ugs, por_ug=None):
    """{ug: quantos inversores dela o texto cita, ou None = a UG inteira} das UGs de 1 a `n_ugs`; {} sem nenhuma. Os
    inversores ("Inversor 2.5", "Inversores 1.3 e 1.4", "Inversores 1.1 a 4.8": a UG é o número antes do ponto) vencem
    as cabines ("Cabine 5", "Cabines 1 a 4", "SKID 1, 2 e 4"). A faixa de inversores que cruza UGs conta pelos
    `por_ug` inversores de cada uma (um número, a média; ou {ug: inversores}, as cabines diferentes entre si: a Guatambu
    tem 3, 5, 5 e 13); sem ele, cada UG da faixa inteira."""
    t = _norm(texto)
    inv, inteira = set(), set()
    if "inversor" in t:
        for a, b, c, d in re.findall(_INV_FAIXA, t):
            a, b = int(a), int(b)
            c, d = (int(c), int(d)) if c else (a, b)
            if (c, d) < (a, b):
                (a, b), (c, d) = (c, d), (a, b)
            if a == c:
                inv.update((a, i) for i in range(b, d + 1))
            elif por_ug:
                for k in range(a, c + 1):
                    ult = d if k == c else int(por_ug.get(k) or 0) if isinstance(por_ug, dict) else int(por_ug)
                    inv.update((k, i) for i in range(b if k == a else 1, ult + 1))
            else:
                inteira.update(range(a, c + 1))
    if not inv and not inteira:
        for m in re.finditer(_UG_PALAVRA, t):
            for x, y in re.findall(r"(\d+)(?:\s*(?:a|ate|-)\s*(\d+))?", m.group(1)):
                x, y = int(x), int(y or x)
                inteira.update(range(min(x, y), max(x, y) + 1) if max(x, y) <= n_ugs else {x})
    out = {k: None for k in inteira}
    for k, _i in inv:
        if k not in inteira:
            out[k] = (out.get(k) or 0) + 1
    return {k: v for k, v in out.items() if 1 <= k <= n_ugs}


def fracoes_citadas(texto, n_ugs, por_ug=None):
    """{ug: fração da UG que o texto tira} das UGs citadas (`ugs_citadas`), {} sem nenhuma: a cabine citada inteira
    (1,0), os inversores citados a parte deles nos inversores da UG. `por_ug`: a média de inversores por UG ou
    {ug: inversores} (14/12/2026, as cabines de todas as usinas: "Inversor 4.6" é 1/13 da cabine 4 da Guatambu, não 1/6,5)."""
    c = ugs_citadas(texto, n_ugs, por_ug)
    tam = (lambda k: por_ug.get(k)) if isinstance(por_ug, dict) else (lambda k: por_ug)    # noqa: E731
    return {k: 1.0 if (q is None or not tam(k)) else min(1.0, q / tam(k)) for k, q in c.items()}


def _fracoes_por_ug(tipo, linha, n_ugs, n_inversores=None, inv_por_ug=None):
    """{ug: fração da UG que a linha tira} (09/12/2026, a linha das UGs da Segredo). A usina inteira tira todas; as
    cabines citadas, as UGs delas; os inversores citados, a parte deles nos inversores de cada UG (`fracoes_citadas`). A
    linha que não diz qual UG tira de todas a fração dela na usina (`fracao`): a média das UGs segue a usina."""
    todas = range(1, n_ugs + 1)
    if tipo == "usina":
        return dict.fromkeys(todas, 1.0)
    if tipo in ("cabine", "inversor"):
        c = fracoes_citadas(linha, n_ugs, inv_por_ug or ((n_inversores / n_ugs) if n_inversores else None))
        if c:
            return c
    f = fracao(tipo, linha, n_ugs, n_inversores)
    return dict.fromkeys(todas, f)


def por_dia_ug(registros, ano, mes, ate, n_ugs, n_inversores=None, inv_por_ug=None):
    """{ug: {dia: disponibilidade %}} pelos comentários do BD_Thopen, a mesma leitura de `por_dia` (o mesmo evento
    escrito em vários dias conta uma vez; dia sem evento = 100), com a fração de cada linha em cada UG. `inv_por_ug`:
    {ug: inversores} da usina de cabines diferentes; sem ele, a média (`n_inversores` ÷ `n_ugs`)."""
    eventos = {k: set() for k in range(1, n_ugs + 1)}
    for r in registros:
        d = r.get("data")
        if not d or not r.get("com"):
            continue
        for tipo, ini, fim, linha in periodos(r["com"], d):
            if tipo in ("usina", "cabine", "inversor"):
                for k, f in _fracoes_por_ug(tipo, linha, n_ugs, n_inversores, inv_por_ug).items():
                    eventos[k].add((ini, fim, f))
    out = {k: {} for k in eventos}
    d = date(ano, mes, 1)
    while d.month == mes and d <= ate:
        for k, evs in eventos.items():
            out[k][d] = round(100.0 * (1 - _perda_do_dia(d, evs) / (SOL_FIM_H - SOL_INI_H)), 3)
        d += timedelta(days=1)
    return out
