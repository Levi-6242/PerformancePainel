# -*- coding: utf-8 -*-
"""O vínculo ocorrência ↔ OS da aba Strings e trackers (Levi, 20/10/2026, Nexus > Performance > Strings e trackers:
"1.5 Opção de vincular OS, eu clico no botão e buscas as OSs de recomposição de string desse inversor (...) 1.7 A OS só
carrega se eu clicar em vincular, caso eu não clique não deve carregar nem fazer requisição alguma do fractal (...) 1.8
faça algo parecido com os trackers!"). A regra pura; a leitura e a gravação no banco são as da `cobertura.Decisoes`,
como no de-para de equipamentos (`depara.py`).

Por que gravar: a OS existe no Fracttal, mas nada ligava a ocorrência que a aba mede à OS que a resolve, e o Fracttal
sozinho não diz qual é. Guatambu 1.2, parada de 01 a 20/10, tem a OS 16561 em andamento (evento 01/10); a Mandaguaçu 4.4
(01 a 15/10) só tem a 9915, de 23/07, ANTERIOR à parada — não é a que resolve esta; a Sete Lagoas Tracker 1.49 (01 a
17/10) tem a 15481, que é de dois trackers. Quem decide é o analista, na tela. O que aparece sem clique vem daqui (do
banco do Nexus), nunca do Fracttal: é o 1.7.

O dado (governança do Nexus, `nexus/dados/CLAUDE.md`): livro `nexus_falhas`, aba `fato_decisao_vinculo_os`, registrado no
catálogo do Nexus antes da 1ª gravação (regra 10). Grão: 1 linha = 1 decisão de ligar (ou desligar) 1 OS do Fracttal a 1
ocorrência de string (o inversor) ou a 1 parada de tracker. Tipo: sem medida. Só acrescenta: o vigente é a última decisão
de cada (tipo, fonte, plant_id, equipamento, dia_inicio, os). Sem pessoa nem texto livre (regra 8: a API do banco é de
leitura aberta): quem vinculou vai só ao log da máquina (`logs/falhas_vinculos.log`); a descrição da OS não vai — o
número basta.

A ocorrência entra pela chave de negócio: fonte + plant_id + equipamento (o inversor nas strings, o tracker nos trackers,
como a tela os nomeia) + o DIA do início. O dia, não a hora: o backfill refaz o dia e a hora do início anda alguns
minutos — a mesma razão da chave do "Tirar da conta" (`falhas_job.chave_str`). A tela cola o vínculo na ocorrência do
mesmo equipamento cujo intervalo de dias contém o `dia_inicio`, para ele não desgrudar quando o início anda.

No livro, o dia do início é a 2ª data do fato e vai como PAPEL, em inteiro AAAAMMDD (`data_id_inicio`, regra 7 do Nexus,
como o `data_id` da decisão); a API da tela segue com `dia_inicio` "AAAA-MM-DD" — a conversão mora aqui, na gravação
(`linha`) e na leitura (`vigentes`).
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

LIVRO = "nexus_falhas"
NOME_LIVRO = "Nexus · Falhas de strings e trackers (vínculo com OS)"
ABA = "fato_decisao_vinculo_os"
CAB = ["decidida_em", "data_id", "tipo", "fonte", "plant_id", "equipamento", "data_id_inicio", "os", "decisao", "origem"]
TIPOS = ("strings", "trackers")
DECISOES = ("vincular", "desvincular")
# "forcado" (22/10/2026, Levi: "ao vincular OS e não achar nada, pode ter um 'forçar vínculo' eu digito a OS e fica
# registrado uma OS, mesmo que não seja daquele ativo específico"): o número digitado à mão, sem vir da busca no ativo
# "auto" (30/11/2026, Levi: "faz o vínculo automático OS × ocorrência"): o vínculo que a plataforma grava sozinha quando a
# OS de recomposição de string cita a string parada no mesmo inversor (`automaticos`)
ORIGENS = ("tela", "forcado", "auto")
# As fontes do pacote da aba (falhas_job): as das strings e as dos trackers — a mesma lista do rótulo do workbook
# (falhas_publicar.FONTE_ROT), conferida no teste. Fonte fora dela é linha que nenhuma ocorrência da tela tem.
FONTES = ("pv", "pvsb", "pg", "sunop", "axis", "owen", "solaredge", "greenyellow", "salenergia", "apolo")
TEXTO_MAX = 120

_BRT = timezone(timedelta(hours=-3))
_RX_DIA = re.compile(r"\d{4}-\d{2}-\d{2}")
_RX_PID = re.compile(r"[A-Za-z0-9_.:-]{1,40}")
_RX_EQ = re.compile(r"[\w .,#/()+-]{1,40}")
OS_MAX = 10 ** 9                                         # a OS do Fracttal está na casa dos 17 mil (outubro de 2026)


def agora_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _dia_brasilia(quando: str) -> int:
    """`data_id` = o dia de Brasília da decisão (regra 7 do Nexus), como no de-para."""
    d = datetime.strptime(quando, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).astimezone(_BRT)
    return int(d.strftime("%Y%m%d"))


def _txt(v) -> str:
    """Texto da chave. O número que o banco devolve como 297378.0 volta a ser "297378": o plant_id é sempre texto
    (falhas_publicar._pid — "297378" e 297378 seriam duas ocorrências)."""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return "" if v is None else str(v).strip()


def _dia(v) -> str:
    """AAAA-MM-DD que existe no calendário; o resto é erro."""
    s = _txt(v)[:10]
    if not _RX_DIA.fullmatch(s):
        raise ValueError(f"dia_inicio inválido: {v!r} (AAAA-MM-DD)")
    datetime.strptime(s, "%Y-%m-%d")                     # 2026-02-30 levanta ValueError
    return s


def data_id(dia_iso) -> int:
    """"2026-10-01" → 20261001: o papel da data no livro (regra 7 do Nexus)."""
    return int(_dia(dia_iso).replace("-", ""))


def dia_de_data_id(v) -> str:
    """20261001 (ou 20261001.0, ou "20261001", como o banco devolver) → "2026-10-01"; fora disso, ValueError."""
    s = _txt(v)
    if not re.fullmatch(r"\d{8}", s):
        raise ValueError(f"data_id_inicio inválido: {v!r} (AAAAMMDD)")
    return _dia(f"{s[:4]}-{s[4:6]}-{s[6:]}")


def _os(v) -> int:
    """Nº da OS: inteiro positivo, em número ou em texto só de dígitos ("16561"). Booleano não é número."""
    if isinstance(v, bool):
        raise ValueError(f"os inválida: {v!r}")
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if isinstance(v, int):
        n = v
    elif isinstance(v, str) and v.strip().isdigit():
        n = int(v.strip())
    else:
        raise ValueError(f"os inválida: {v!r} (o número da OS)")
    if n <= 0 or n > OS_MAX:                             # sem teto, 99999999999999999999 voltava do banco como 1e+20
        raise ValueError(f"os inválida: {v!r} (o número da OS)")
    return n


def linha(tipo: str, fonte: str, plant_id, equipamento, dia_inicio, os, decisao: str, origem: str = "tela",
          quando: str | None = None) -> list:
    """Uma decisão, na ordem do CAB. Confere tudo antes: o que chega aqui vai para um banco de leitura aberta.
    `dia_inicio` chega "AAAA-MM-DD" (a API da tela) e vai ao livro como `data_id_inicio` AAAAMMDD."""
    if tipo not in TIPOS:
        raise ValueError(f"tipo inválido: {tipo!r} (strings ou trackers)")
    if decisao not in DECISOES:
        raise ValueError(f"decisão inválida: {decisao!r} (vincular ou desvincular)")
    if origem not in ORIGENS:
        raise ValueError(f"origem inválida: {origem!r}")
    f = _txt(fonte)
    if f not in FONTES:
        raise ValueError(f"fonte desconhecida: {fonte!r}")
    pid, eq = _txt(plant_id), _txt(equipamento)
    # Só a FORMA de um id e de um nome de equipamento (revisão de 20/10/2026: o livro é de leitura aberta e nunca se
    # apaga, e aceitava "Fulano da Silva" no plant_id e telefone com quebra de linha no equipamento — regra 8 do Nexus,
    # nada de texto livre). Medido nos pacotes de setembro e outubro: todo plant_id é [A-Za-z0-9_.:-] (o id da API PV,
    # do banco, o código da SunOp) e todo equipamento tem um número ("Inversor 1.2", "INV-402513", "TRK67", "Tracker
    # 95"), com no máximo 13 caracteres.
    if not _RX_PID.fullmatch(pid):
        raise ValueError(f"plant_id inválido: {plant_id!r} (o id da usina na fonte)")
    if not _RX_EQ.fullmatch(eq) or not re.search(r"\d", eq):
        raise ValueError(f"equipamento inválido: {equipamento!r} (o nome do inversor ou do tracker)")
    dia, n = data_id(dia_inicio), _os(os)
    quando = quando or agora_utc()
    return [quando, _dia_brasilia(quando), tipo, f, pid, eq, dia, n, decisao, origem]


def _como_dict(lin) -> dict:
    return dict(zip(CAB, lin)) if isinstance(lin, (list, tuple)) else dict(lin)


def _estado(linhas) -> dict:
    """A última decisão de cada (tipo, fonte, plant_id, equipamento, dia_inicio, os): {chave: (decisao, quando, origem)} —
    a mais recente; no empate, a que veio depois. Linha que não se lê (tipo, fonte, data ou OS fora do formato) não
    conta."""
    marcadas = []
    for i, lin in enumerate(linhas or []):
        d = _como_dict(lin)
        try:
            tipo, f, dec = _txt(d.get("tipo")), _txt(d.get("fonte")), _txt(d.get("decisao"))
            pid, eq = _txt(d.get("plant_id")), _txt(d.get("equipamento"))
            if tipo not in TIPOS or f not in FONTES or dec not in DECISOES or not pid or not eq:
                continue
            if _txt(d.get("origem")) not in ORIGENS:
                continue
            chave = (tipo, f, pid, eq, dia_de_data_id(d.get("data_id_inicio")), _os(d.get("os")))
        except ValueError:
            continue
        marcadas.append((_txt(d.get("decidida_em")), i, chave, dec, _txt(d.get("origem"))))
    estado = {}
    for quando, _i, chave, dec, origem in sorted(marcadas):
        estado[chave] = (dec, quando, origem)
    return estado


def _lista(linhas, decisao) -> list:
    return [{"tipo": k[0], "fonte": k[1], "plant_id": k[2], "equipamento": k[3], "dia_inicio": k[4], "os": k[5],
             "decidida_em": quando, "origem": origem}
            for k, (dec, quando, origem) in sorted(_estado(linhas).items()) if dec == decisao]


def vigentes(linhas) -> list:
    """Os vínculos que valem: a última decisão de cada (tipo, fonte, plant_id, equipamento, data_id_inicio, os) quando
    ela é `vincular`. → [{tipo, fonte, plant_id, equipamento, dia_inicio "AAAA-MM-DD", os, decidida_em, origem}], em
    ordem de chave (o dia volta ao formato da API da tela)."""
    return _lista(linhas, "vincular")


def desligados(linhas) -> list:
    """Os vínculos que a pessoa DESLIGOU (a última decisão da chave é `desvincular`), no formato dos vigentes. A Sala
    mostra, sem gravar nada, a OS que o índice do Fracttal aponta para o equipamento (14/12/2026); sem esta lista a OS
    desligada ali voltava a aparecer, porque o que a tela mostrava não vinha do livro."""
    return _lista(linhas, "desvincular")


# ── O VÍNCULO AUTOMÁTICO (30/11/2026) ──────────────────────────────────────────────────────────────────────────────────
# Levi, 30/11/2026: "faz o vínculo automático OS × ocorrência". No cruzamento de novembro, 13 OS abertas citavam
# exatamente as strings paradas do inversor (Guatambu 4.1 a 4.5 com a 20493, Tanabi 1.14 com a 20180...) e nenhuma
# aparecia ligada na tela: o vínculo só existia à mão. Agora, a cada montagem do mês, a OS de recomposição de string do
# `strings_os` do pacote (uma linha por OS × inversor, com as strings que a TAREFA daquele inversor cita) liga à
# ocorrência quando: (1) é a mesma usina (o plant_id da OS ou, sem ele, o nome) e o mesmo inversor (o inversor de dois
# níveis do Fracttal, "1.3", casa com o de um nível da fonte, "3": a Aparecida 3); (2) a OS cita a string da ocorrência;
# (3) o evento da OS não é de mais de DIAS_ANTES_OS antes do início da parada (a Mandaguaçu 4.4 de outubro só tinha a
# 9915, de 23/07: a OS de antes não é a que resolve esta); (4) a ocorrência que já voltou só liga à OS cujo evento é
# até o dia em que ela voltou (a Tanabi 1.14 caiu e voltou em 09, 10 e 12/11; a 20180 é de 20/11 e não é delas); (5) a OS
# não está cancelada. A decisão da pessoa vence: a
# ocorrência × OS que já tem qualquer decisão (vincular ou desvincular, de qualquer origem) não ganha o automático, e a
# ocorrência que alguém já vinculou à mão também não. A concluída entra: é ela que diz "concluída e a string segue
# parada" (o backlog).
DIAS_ANTES_OS = 7


def _num_inv(s) -> str:
    """O número do inversor no fim do nome: "Inversor 1.15" → "1.15", "INVERSOR03" → "03" → "3"."""
    m = re.search(r"(\d+(?:\.\d+)?)\s*$", _txt(s))
    return ".".join(str(int(p)) for p in m.group(1).split(".")) if m else ""


def mesmo_inversor(da_fonte, do_fracttal) -> bool:
    """O inversor da ocorrência (o nome da fonte) é o da OS (o do Fracttal)? Mesmo número; ou a fonte com UM nível e o
    Fracttal com "1." na frente (a Aparecida 3: "Inversor 3" na plataforma, "Inversor 1.3" no Fracttal)."""
    a, b = _num_inv(da_fonte), _num_inv(do_fracttal)
    if not a or not b:
        return False
    return a == b or ("." not in a and b.split(".") == ["1", a])


def _num_str(s):
    m = re.search(r"(\d+)\s*$", _txt(s))
    return int(m.group(1)) if m else None


def automaticos(episodios, strings_os, linhas, quando: str | None = None) -> list:
    """As decisões "vincular" de origem "auto" que faltam no livro (`linhas`, como o banco devolve), na ordem do CAB.
    `episodios` = o `strings.episodios` do pacote do mês; `strings_os` = o `strings_os` dele."""
    decididas, com_mao = set(), set()
    for lin in linhas or []:
        d = _como_dict(lin)
        try:
            k = (_txt(d.get("tipo")), _txt(d.get("fonte")), _txt(d.get("plant_id")), _txt(d.get("equipamento")),
                 dia_de_data_id(d.get("data_id_inicio")), _os(d.get("os")))
        except ValueError:
            continue
        decididas.add(k)
        if _txt(d.get("origem")) in ("tela", "forcado") and _txt(d.get("decisao")) == "vincular":
            com_mao.add(k[:5])
    oss = []
    for o in strings_os or []:
        if _txt(o.get("status")).lower().startswith("cancel"):
            continue
        try:
            n_os, ev = _os(o.get("os")), _dia(o.get("data_evento"))
        except ValueError:
            continue
        cit = {int(x) for x in re.findall(r"\d{1,2}", _txt(o.get("strings")))}
        if cit:
            oss.append((n_os, ev, cit, _txt(o.get("plant_id")), _txt(o.get("usina")), o.get("inversor")))
    quando = quando or agora_utc()
    out, vistos = [], set()
    for e in episodios or []:
        f, pid, inv = _txt(e.get("fonte")), _txt(e.get("plant_id")), _txt(e.get("inversor"))
        if f not in FONTES:
            continue
        try:
            d0 = _dia(e.get("d0") or e.get("inicio"))
        except ValueError:
            continue
        ns = _num_str(e.get("string"))
        fim = _txt(e.get("fim"))[:10]
        limite = (datetime.strptime(d0, "%Y-%m-%d") - timedelta(days=DIAS_ANTES_OS)).strftime("%Y-%m-%d")
        for n_os, ev, cit, o_pid, o_usina, o_inv in oss:
            if (o_pid and o_pid != pid) or (not o_pid and o_usina != _txt(e.get("usina"))):
                continue
            if ns not in cit or ev < limite or (fim and ev > fim) or not mesmo_inversor(inv, o_inv):
                continue
            k = ("strings", f, pid, inv, d0, n_os)
            if k in decididas or k[:5] in com_mao or k in vistos:
                continue
            try:
                lin = linha("strings", f, pid, inv, d0, n_os, "vincular", origem="auto", quando=quando)
            except ValueError:
                continue
            vistos.add(k)
            out.append(lin)
    return out


# ── O VÍNCULO AUTOMÁTICO DO TRACKER (14/12/2026) ───────────────────────────────────────────────────────────────────────
# Levi, 14/12/2026: "ter essas ligações de OS também automático. Então, tá tendo uma ocorrência, eu criei um OS de
# recomposição de string, de tracker parado, já vai ligar direto". No pacote de 14/12 10:02, das 781 paradas de tracker
# em aberto só 32 tinham OS (os chamados do Acompanhamento do Nexus). A OS do ativo do tracker (o `trackers_os` do
# pacote: a OS da varredura do Fracttal ligada ao tracker pelo "Code Fracttal" do de-para) liga à parada pela regra das
# strings: não cancelada, com o evento de até DIAS_ANTES_OS antes do início, e, na parada que já voltou, até o dia da
# volta. O INÍCIO é o de verdade: a linha do mês que "vem do mês anterior" começa no dia 1º e traz o início em `desde`
# (Sete Lagoas 1.51: a linha de dezembro em 01/12, o tracker parado desde 07/11). A decisão da pessoa vence, como nas
# strings.
def automaticos_trk(rows, trackers_os, linhas, quando: str | None = None) -> list:
    """As decisões "vincular" de origem "auto" que faltam no livro para as paradas de tracker, na ordem do CAB.
    `rows` = o `trackers.rows` do pacote do mês; `trackers_os` = o `trackers_os` dele."""
    decididas, com_mao = set(), set()
    for lin in linhas or []:
        d = _como_dict(lin)
        try:
            k = (_txt(d.get("tipo")), _txt(d.get("fonte")), _txt(d.get("plant_id")), _txt(d.get("equipamento")),
                 dia_de_data_id(d.get("data_id_inicio")), _os(d.get("os")))
        except ValueError:
            continue
        decididas.add(k)
        if _txt(d.get("origem")) in ("tela", "forcado") and _txt(d.get("decisao")) == "vincular":
            com_mao.add(k[:5])
    oss = {}
    for o in trackers_os or []:
        if _txt(o.get("status")).lower().startswith("cancel"):
            continue
        try:
            n_os, ev = _os(o.get("os")), _dia(o.get("data_evento"))
        except ValueError:
            continue
        aberta = not _txt(o.get("status")).lower().startswith("conclu")
        oss.setdefault((_txt(o.get("fonte")), _txt(o.get("plant_id")), _txt(o.get("tracker"))), []).append((n_os, ev, aberta))
    quando = quando or agora_utc()
    out, vistos = [], set()
    for r in rows or []:
        f, pid, trk = _txt(r.get("fonte")), _txt(r.get("plant_id")), _txt(r.get("tracker"))
        cand = oss.get((f, pid, trk))
        if not cand or f not in FONTES:
            continue
        try:
            d0 = _dia(r.get("inicio"))
            real = _dia(r.get("desde")) if r.get("desde") else d0
        except ValueError:
            continue
        fim = _txt(r.get("fim"))[:10]
        limite = (datetime.strptime(min(real, d0), "%Y-%m-%d") - timedelta(days=DIAS_ANTES_OS)).strftime("%Y-%m-%d")
        for n_os, ev, os_aberta in cand:
            # na janela (de DIAS_ANTES_OS dias antes do início de verdade até a volta), ou a OS AINDA ABERTA no ativo de
            # um tracker que segue parado: a OS de tracker vive semanas (Verificação de Tracker Parado → Inspeção para
            # chamado → Acompanhamento de chamado). Sete Lagoas Tracker 1.58, 14/12/2026: parado desde 07/11 com a OS
            # 17480 em andamento desde 25/10; só pela janela ela ficava de fora e a parada aparecia "sem OS"
            na_janela = ev >= limite and not (fim and ev > fim)
            if not (na_janela or (os_aberta and not fim)):
                continue
            k = ("trackers", f, pid, trk, d0, n_os)
            if k in decididas or k[:5] in com_mao or k in vistos:
                continue
            try:
                lin = linha("trackers", f, pid, trk, d0, n_os, "vincular", origem="auto", quando=quando)
            except ValueError:
                continue
            vistos.add(k)
            out.append(lin)
    return out
