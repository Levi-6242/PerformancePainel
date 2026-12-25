# -*- coding: utf-8 -*-
"""Dashboard Thopen — Performance da Usina (réplica do Power BI), fonte = PostgreSQL.

Desde 28/08/2026 (Levi): "vamos continuar atualizando a geração no BD_Thopen mas todos os
dados vão ser puxados pelo postgresql". A coleta segue escrevendo no BD_Thopen.xlsx, o
`sync_gridco_api.py` leva o arquivo para o banco, e daqui o dashboard só LÊ do banco — o
`fonte_api` monta o mesmo workbook em memória, então todos os leitores abaixo continuam
operando sobre worksheets, sem uma linha de regra de negócio mudando de lugar.

Este app NÃO ABRE ARQUIVO NENHUM ("não pode ter nada de excel, tem que ser 100% postgresql"):
não há caminho de planilha nem pasta de snapshot. Se a API não responder, quem segura é o cache
em disco do `fonte_api` — a última leitura boa, com a idade dela na tela.

Reproduz o relatório "Performance da Usina":

  • Página Mensal: barras Produzida × Meta + tabela (Meta, Produzida, Diferença %,
    FC Meta, FC Real).  Fonte: tabela diária da usina (soma por mês) + `Historico_2026`
    (Meta/FC/PR) + `T_Usinas` (Potência MWp para o FC Real).
  • Página Diária: barras de energia/dia + linha de irradiação + linha de meta diária,
    KPIs (acumulado mês, irradiação real/meta, disponibilidade), produção anual
    (2023→2026, via `Historico`) e tabela de comentários.

Contas idênticas ao Power BI (ver as queries M de referência):
  • Produzida (MWh)  = Σ "Energia Produzida (kWh)" do mês / 1000
  • FC Real          = Produzida_kWh / (Pot_kWp × 24 × dias)   [dias = dia de hoje no
                       mês corrente, senão dias do mês] — espelha "Historico Atual (%)"
  • Diferença (%)    = (Produzida − Meta) / Meta
  • Meta diária      = Meta_mensal / dias_do_mês  (linha plana do gráfico diário)

Foco V1: Altair (mas o seletor lista todas as usinas que têm tabela diária).
Recarrega sozinho pelo TTL do `fonte_api`; o botão Atualizar derruba o cache. Porta 5080.
"""
import io
import os
import re
import json
import secrets
import threading
import unicodedata
import zipfile
import datetime as dt
from calendar import monthrange

from openpyxl.utils import range_boundaries
from flask import Flask, Response, abort, g, jsonify, redirect, render_template, request, send_file, session

import fonte_api             # leitura pelo PostgreSQL (Gridco Performance API) — ÚNICA fonte
import fonte_operacao        # Operação no Mês (08/10/2026): leitura própria, recarga em segundo plano
import operacao_mes          # ... e as contas puras do card do Diário (nada dos dois roda no import)
import rondas_cliente        # rodada 3 (09/10/2026): as rondas do mês na janela do card (puro)
import fotos_ronda           # ... as fotos delas, dos anexos da OS no Fracttal (nada roda no import)
import contestacao           # rodada 4: a contestação do cliente sobre um dia da tabela, que avisa a Grid Co. no Teams
import contestacao_banco     # rodada 5 (13/10/2026): ... e fica no banco, cifrada, para o Nexus (Contratos e clientes)
import acessos               # login por pessoa (14/10/2026): as contas vêm do Nexus, a senha o 5080 grava (o banco)
import livro_banco           # 03/11/2026: o pedido do Atualizar das normalizações (o mesmo leitor das senhas)
import geracao_possivel      # 20/10/2026: a geração possível pelo IPOA da Visão Geral e do Diário (puro)
import trip_os               # 23/10/2026: o trip das OS no comentário do dia, lido do Fracttal (nada roda no import)
import fonte_zeladoria       # 26/10/2026: a Zeladoria que o Nexus publica no banco (nada roda no import)
import zeladoria_cliente     # ... e a tela da semana (puro)
import disp_comentarios      # 30/10/2026: a disponibilidade pelos comentários do BD_Thopen (as usinas fora da Ronda COS)
import disp_excecao          # 06/11/2026: a disponibilidade por exceção (outubro de dez usinas, da planilha do Levi)
import disp_fechamento       # 13/11/2026: o mês fechado não muda mais (o número gravado no dia 10 do mês seguinte)
import comentarios_extra    # 11/12/2026: os Comentários adicionais no banco, vários por usina, de quem escreveu (puro)
import pvop_relatorio        # 26/11/2026: o relatório diário da PV Operation, conferido com a conta da Grid (puro)

# ── Localização dos dados: não há ──────────────────────────────────────────────
# Este app NÃO ABRE ARQUIVO NENHUM (Levi, 28/08/2026: "não pode ter nada de excel, tem que ser
# 100% postgresql"). Não há caminho de planilha, pasta de snapshot nem THOPEN_DATA_DIR: o
# servidor de produção roda num link fixo, sem OneDrive, e um fallback para arquivo lá seria só
# uma forma silenciosa de servir dado velho. Se a API não responder, quem segura é o cache em
# disco do `fonte_api` — a última leitura boa, com a idade dela na tela.

ANO = 2026   # relatório do ano corrente (tabela Historico_2026 é 2026-específica)

# ── Comentários adicionais de antes (um texto por usina, num JSON ao lado do app) ───────────────
# Desde 11/12/2026 os comentários moram no banco (comentarios_extra.py); o JSON só é lido para levar o texto antigo ao
# livro uma vez (_cx_linhas). COMENTARIOS_DIR: onde o servidor guardava o arquivo.
_COMENTARIOS_DIR = os.environ.get("COMENTARIOS_DIR") or os.path.dirname(os.path.abspath(__file__))
_COMENTARIOS_PATH = os.path.join(_COMENTARIOS_DIR, "comentarios_adicionais.json")


def _load_comentarios():
    try:
        with open(_COMENTARIOS_PATH, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (FileNotFoundError, ValueError, OSError):
        return {}


def _planilha_em():
    """Data/hora do dado que está na tela, formatada (ou None).

    É QUANDO ESTE DASHBOARD LEU o banco — não a hora do boot e não a hora de um arquivo. Com o
    cache em disco em uso, é a hora da leitura ORIGINAL: a tela mostra a idade real do dado."""
    ts = fonte_api.estado()["carregado_em"]
    return dt.datetime.fromtimestamp(ts).strftime("%d/%m/%Y %H:%M") if ts else None


# ── Cache do workbook ──────────────────────────────────────────────────────────
_lock = threading.Lock()
_state = {"mtime": None, "path": None, "wb": None, "tbl": {}, "daily": {}, "df": {}}


def _ref_of(obj):
    return obj if isinstance(obj, str) else obj.ref


def _range_rows(ws, ref):
    c1, r1, c2, r2 = range_boundaries(ref)
    return list(ws.iter_rows(min_row=r1, max_row=r2, min_col=c1, max_col=c2,
                             values_only=True))


def _header(ws, ref):
    c1, r1, c2, r2 = range_boundaries(ref)
    row = next(ws.iter_rows(min_row=r1, max_row=r1, min_col=c1, max_col=c2,
                            values_only=True), ())
    return [str(h).strip() if h is not None else "" for h in row]


def _usina_da_aba(ws, ref, hdr):
    """Nome OFICIAL da usina = valor da coluna 'Usina' DENTRO da aba (o dado real, que casa
    com as tabelas de meta/cadastro). É a chave correta — o título da aba é só um rótulo e
    às vezes vem abreviado/sem acento. Cai pro título da aba se não houver coluna 'Usina'."""
    iu = next((i for i, h in enumerate(hdr) if h.lower() == "usina"), None)
    if iu is None:
        return ws.title
    c1, r1, _c2, r2 = range_boundaries(ref)
    col = c1 + iu
    for row in ws.iter_rows(min_row=r1 + 1, max_row=min(r1 + 50, r2),
                            min_col=col, max_col=col, values_only=True):
        if row[0] not in (None, ""):
            return str(row[0]).strip()
    return ws.title


def _indexa(wb):
    """(tbl, daily) de um workbook: tabelas nomeadas + as tabelas diárias (header com
    'Energia Produzida')."""
    tbl, daily = {}, {}
    for ws in wb.worksheets:
        try:
            names = list(ws.tables.keys())
        except Exception:
            names = []
        for nm in names:
            ref = _ref_of(ws.tables[nm])
            tbl[nm] = (ws.title, ref)
            hdr = _header(ws, ref)
            hl = [h.lower() for h in hdr]
            # aba diária = tem 'Energia Produzida' E 'Data' (exclui resumos como "Clientes");
            # chave = nome da coluna 'Usina' (oficial), não o rótulo da aba
            if any("energia produzida" in h for h in hl) and "data" in hl:
                daily[_usina_da_aba(ws, ref, hdr)] = (ws.title, ref)
        if names:
            continue
        # ABA SEM TABELA NOMEADA -> sintetiza a "tabela" da própria aba (migração 25/08:
        # o espelho gerado da Gridco Performance API não carrega tabelas do Excel — a API
        # não as expõe — e sem este fallback `daily` ficava VAZIO e o dashboard inteiro
        # mudo). A régua de conteúdo continua a mesma; só a DESCOBERTA muda de fonte.
        ref = _ref_da_aba(ws)
        if not ref:
            continue
        hdr = _header(ws, ref)
        hl = [h.lower() for h in hdr]
        tbl[ws.title] = (ws.title, ref)
        if any("energia produzida" in h for h in hl) and "data" in hl:
            daily[_usina_da_aba(ws, ref, hdr)] = (ws.title, ref)
    return tbl, daily


def _wb():
    """Workbook em cache, indexado. A FONTE É O POSTGRESQL, e só ele (Levi, 28/08/2026).

    `fonte_api` monta o workbook em memória a partir da Gridco Performance API, então todos os
    leitores abaixo continuam sendo código de planilha e nenhuma regra de negócio mudou de lugar
    na migração. Se a API não responder, ele mesmo segura com a última leitura boa (memória ou
    cache em disco) — aqui não há segundo caminho.

    Assinatura do cache = o instante da carga (`carregado_em`), que muda a cada refresh de TTL.
    É o que invalida `_state['sheets']` e `_state['polaris']` junto."""
    with _lock:
        wb = fonte_api.workbook()
        if wb is None:
            raise RuntimeError(
                "sem dado: a API não respondeu e não há cache em disco. "
                "Confira %s e o /api/t/fonte." % fonte_api.BASE)
        if _state["wb"] is not wb:
            tbl, daily = _indexa(wb)
            _state.update(mtime=fonte_api.estado()["carregado_em"], path="api",
                          wb=wb, tbl=tbl, daily=daily, df={})
            _preaquece()
        return _state["wb"]


def _preaquece():
    """Lê por trás as abas diárias de todas as usinas do BD que acabou de chegar (25/11/2026: no servidor, depois de
    cada recarga do BD, o 1º pedido lia as ~100 abas dentro dele e a Visão Geral do Portfólio levava muitos segundos;
    com vários assim juntos, as 8 threads ficavam presas e o dashboard parava, até o login). `THOPEN_PREAQUECE=0`
    desliga (os testes rodam assim)."""
    if os.environ.get("THOPEN_PREAQUECE", "1").strip() == "0":
        return

    def roda():
        try:
            for u in _usinas_do_5080():
                _daily_records(u)
        except Exception as e:     # noqa: BLE001 — o pedido lê na hora, como antes
            print("[preaquece] parou:", type(e).__name__, str(e)[:120], flush=True)
    threading.Thread(target=roda, name="thopen_preaquece", daemon=True).start()


def _ref_da_aba(ws):
    """Ref sintética da área útil de uma aba SEM tabela nomeada: acha a linha de cabeçalho e a
    primeira coluna com conteúdo, e fecha no fim da aba.

    A linha de cabeçalho é a primeira (entre as 4 primeiras) que contenha "Usina" ou "Data" —
    é o que separa cabeçalho de LINHA DE TÍTULO: no BD_Thopen real, "Dados Mensais 2026",
    "Historico", "Dados Gerais Usinas", "Clientes", "Santana", "Sapopema" e "Saturnino" têm
    título/linha vazia acima do cabeçalho, e 5 abas começam na coluna B. Ler "de A1 até o fim"
    nessas oito daria cabeçalho errado e a aba sumiria das telas em silêncio."""
    from openpyxl.utils import get_column_letter
    for r in range(1, min(4, ws.max_row) + 1):
        vals = [str(c.value).strip().lower() if c.value is not None else "" for c in ws[r]]
        if any(v in ("usina", "data") for v in vals):
            c1 = next((i + 1 for i, v in enumerate(vals) if v), 1)
            return (f"{get_column_letter(c1)}{r}:"
                    f"{get_column_letter(ws.max_column)}{ws.max_row}")
    return None


def _cols(rows):
    """rows[0] = header. Devolve (header_list, data_rows)."""
    if not rows:
        return [], []
    hdr = [str(h).strip() if h is not None else "" for h in rows[0]]
    return hdr, rows[1:]


def _ci(hdr, *subs):
    """Índice da 1ª coluna cujo nome (minúsculo) contém TODOS os pedaços."""
    for i, h in enumerate(hdr):
        hl = h.lower()
        if all(s in hl for s in subs):
            return i
    return None


def _num(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    if not s:
        return None
    if "," in s:                       # formato pt-BR: 1.038.500,67
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _table(name):
    """(header, data_rows) de uma tabela nomeada, em cache."""
    wb = _wb()
    if name in _state["df"]:
        return _state["df"][name]
    # ALIAS DO HISTÓRICO ANUAL — e SÓ entre nomes com ANO. Este arquivo usa DUAS tabelas cujo
    # nome começa com "Historico", e elas têm formatos incompatíveis:
    #   Historico_2026 -> Usina | Ano | Mês | FC | Meta | Meta Irradiação | PR   (largo; _meta_mes)
    #   Historico      -> Usina | Ano | Mês | Tipo | Valor                       (longo; usado em
    #                                                                            outras duas telas)
    # Um alias por prefixo faria `_table("Historico_2026")` cair na `Historico` quando o ano virasse,
    # e a página anual mostraria meta/FC/PR vazios SEM erro nenhum. Então só troca de ano por ano —
    # nunca para a tabela sem sufixo.
    if name not in _state["tbl"] and re.fullmatch(r"(?i)historico[_ ]?\d{4}", str(name) or ""):
        _alt = next((k for k in _state["tbl"]
                     if re.fullmatch(r"(?i)historico[_ ]?\d{4}", str(k) or "")), None)
        if _alt:
            print(f"[BD_Thopen] tabela '{name}' não existe; usando '{_alt}' (mesmo formato anual)")
            name = _alt
    if name not in _state["tbl"]:
        # ESPELHO DA API: as tabelas nomeadas não existem (a API não as expõe) e as entradas de
        # `tbl` são as próprias ABAS. Cada nome fixo resolve pela ASSINATURA DE COLUNAS — nunca
        # por posição ou palpite, porque tabela errada aqui devolve dado plausível e errado:
        #   Historico_2026 -> formato LARGO (Meta + Irradiação + PR)
        #   Historico      -> formato LONGO (Tipo + Valor)
        #   T_Usinas       -> cadastro (Cliente + Estado/Cidade)
        _ASSIN = {
            "historico_2026": ("meta", "irradia"),
            "historico":      ("tipo", "valor"),
            "t_usinas":       ("cliente", "estado"),
        }
        _chave = str(name).strip().lower()
        _quer = _ASSIN.get(re.sub(r"[_ ]?\d{4}$", "_2026", _chave) if _chave.startswith("historico") and _chave != "historico" else _chave)
        if _quer:
            wb2 = _state["wb"]
            for k, (aba, ref) in _state["tbl"].items():
                hl = [h.lower() for h in _header(wb2[aba], ref)]
                if (any("usina" in h for h in hl)
                        and all(any(q in h for h in hl) for q in _quer)):
                    name = k
                    break
    out = ([], [])
    if name in _state["tbl"]:
        sheet, ref = _state["tbl"][name]
        out = _cols(_range_rows(wb[sheet], ref))
    _state["df"][name] = out
    return out


# ── Polaris: a aba "Histórico Polaris" do BD_Thopen é a CAMADA DE CORREÇÃO MANUAL por cima
#    das abas diárias (que vêm do PG do OEM). O de-para abaixo existe porque o nome que a
#    Polaris usa não é o nome canônico da coleta. ─────────────────────────────────────────
# nome no Budget (coluna "UFV 1")  →  nome de coleta canônico (igual T_Usinas/CARTEIRAS).
# De-para EXPLÍCITO (em vez da cadeia frágil de substituições do Power Query).
_POLARIS_NOME = {
    "UFV Aparecida do Taboado 2 1": "Aparecida do Taboado 1",
    "UFV Aparecida do Taboado 2 2": "Aparecida do Taboado 2",
    "UFV Aparecida III 1": "Aparecida 3",
    "UFV Araçoiaba da Serra I 1": "Araçoiaba da Serra 1",
    "UFV Araçoiaba da Serra I 2": "Araçoiaba da Serra 2",
    "UFV Boa Esperança do Sul I 1": "Boa Esperança do Sul 1",
    "UFV Boa Esperança do Sul I 2": "Boa Esperança do Sul 2",
    "UFV Caxambu I 1": "Caxambu",
    "UFV Goytacazes 1 1": "Goytacazes 1",
    "UFV Guaratinguetá 5 1": "Guaratinguetá V",
    "UFV Ibaté 1 1": "Ibaté 1",
    "UFV Ibaté 2 1": "Ibaté 2",
    "UFV Ipixuna 1 1": "Ipixuna 1",
    "UFV Ipixuna 2 1": "Ipixuna 2",
    "UFV Marajoara 1 1": "Marajoara 1",
    "UFV Piracicaba 1 1": "Piracicaba 1",
    "UFV Salto Pirapora 3 1": "Salto Pirapora 3",
    "UFV Santa Bárbara 1 1": "Santa Bárbara I",
    "UFV Santarem 1 1": "Santarém 1",
    "UFV Santarem 1 2": "Santarém 2",
    "UFV Santo Inácio 12 1": "Santo Inácio XII",
    "UFV São Bento 5 1": "São Bento V",
    "UFV Vargem Grande 1 1": "Vargem Grande 1",
    "UFV Araci 1 1": "Araci 1",
    "UFV Betânia 1 1": "Betânia 1",
    "UFV Boa Viagem 2 1": "Boa Viagem 2 1",
    "UFV Boa Viagem I 1": "Boa Viagem I 1",
    "UFV Ceará Mirim I 1": "Ceará Mirim I 1",
    "UFV Ceará Mirim I 2": "Ceará Mirim I 2",
    "UFV Delmiro Gouvea 1 1": "Delmiro Gouvea 1",
    "UFV Delmiro Gouvea 1 2": "Delmiro Gouvea 2",
    "UFV Delmiro Gouvea 1 3": "Delmiro Gouvea 3",
    "UFV Delmiro Gouvea 1 4": "Delmiro Gouvea 4",
    "UFV Goytacazes 4 2": "Goytacazes 4 2",
    "UFV Marajoara 2 1": "Marajoara 2 1",
    "UFV Piancó 1 1": "Piancó 1",
    "UFV Porteiras 1 1": "Porteiras 1",
    "UFV Porto Real 2 1": "Porto Real 2 1",
    "UFV Porto Real 3 1": "Porto Real 3",
    "UFV Urupês 1 1": "Urupês 1",
}
# lookup robusto (caixa-insensível) aceitando tanto o nome do Budget ("UFV …") quanto o já
# canônico — os Comentários Polaris usam o nome canônico ("Aparecida 3"), às vezes em CAIXA ALTA.
_POLARIS_LOOKUP = {}
for _k, _v in _POLARIS_NOME.items():
    _POLARIS_LOOKUP[_k.lower()] = _v
    _POLARIS_LOOKUP[_v.lower()] = _v

# Grafias que a planilha de Comentários usa e que não são nem o nome do Budget nem o canônico.
# "Aparecida III" apareceu em 09/09/2026: ao levar os comentários de agosto para o Histórico
# Polaris, 9 deles não casavam com nada e sumiriam CALADOS — o de-para conhecia "UFV Aparecida
# III 1" e "Aparecida 3", mas não a forma que o analista digita. Confirmado pelo Levi:
# "Aparecida 3 = Aparecida III". Nome que não casa some sem erro; por isso o alias fica aqui,
# e não num script solto.
_POLARIS_APELIDO = {
    "Aparecida III": "Aparecida 3",
}
for _k, _v in _POLARIS_APELIDO.items():
    _POLARIS_LOOKUP[_k.lower()] = _v


def _polaris_records():
    """{usina_canônica: {date: {ger, ipoa, disp, com}}} — a CAMADA DE CORREÇÃO da Polaris.

    Desde 28/08/2026 a fonte é a aba "Histórico Polaris" do próprio BD_Thopen (e portanto o
    PostgreSQL), não mais o Excel de Budget. Ela não repete o automático: as 22 usinas Polaris
    têm aba diária própria, alimentada pelo PG do OEM, e esta aba SOBRESCREVE campo a campo o
    que o Levi corrigir à mão — foi para isso que ele a pediu ("quando o BD falhar ou tiver com
    informação incompleta eu preencho lá"). Valor vazio aqui não apaga nada; deixa passar o
    automático.

    O Budget continua como FALLBACK e só isso: o snapshot da nuvem (data/) pode não ter a aba
    ainda, e sem ele essas usinas sumiriam do site publicado em silêncio."""
    _wb()
    entry = _state["tbl"].get("T_Hist_Polaris") or _state["tbl"].get("Histórico Polaris")
    if entry:
        sig = ("bd", _state["mtime"])
        cache = _state.get("polaris")
        if cache and cache.get("mtime") == sig:
            return cache["recs"]
        aba, ref = entry
        hdr, rows = _cols(_range_rows(_state["wb"][aba], ref))
        iD = _ci(hdr, "data"); iU = _ci(hdr, "usina")
        iG = _ci(hdr, "gera"); iI = _ci(hdr, "irradia")
        iP = _ci(hdr, "dispon"); iC = _ci(hdr, "coment")
        recs = {}
        for r in rows:
            u = str(r[iU]).strip() if iU is not None and r[iU] else None
            d = r[iD] if iD is not None else None
            if isinstance(d, dt.datetime):
                d = d.date()
            if not u or not isinstance(d, dt.date):
                continue
            recs.setdefault(_POLARIS_LOOKUP.get(u.lower(), u), {})[d] = {
                "ger": _num(r[iG]) if iG is not None else None,
                "ipoa": _num(r[iI]) if iI is not None else None,
                "disp": _num(r[iP]) if iP is not None else None,
                "com": (str(r[iC]).strip() or None) if iC is not None and r[iC] else None,
            }
        _state["polaris"] = {"mtime": sig, "recs": recs}
        return recs

    return {}          # sem a aba, não há Polaris — e não há de onde inventar


# ── Copel, Matrix, Caroá e Piancó: os actuals diários dessas usinas moram na aba
#    "Histórico Carteira" do BD_Thopen (coluna Fonte separa as carteiras). Antes vinham de
#    planilhas soltas no OneDrive; desde 28/08/2026 é tudo banco. A régua de corte segue: para
#    usina que TAMBÉM tem aba diária, o histórico vale até 01/06 e a aba diária depois disso.
_SHEET_CORTE = dt.date(2026, 6, 1)


def _corte_da_usina(bd):
    """Data a partir da qual a aba diária manda, para ESTA usina.

    POR QUE NÃO BASTA A DATA FIXA (achado de 04/09/2026): o corte em 01/06 valia para Santo
    Antonio, Sarandi e Segredo, onde o histórico termina em 31/05 e a aba diária começa em
    01/06 — emenda perfeita. Nos Pharmas não: o histórico do cliente vai até 31/07, mas a aba
    diária só começa em 01/08 (Pharma II), 27/08 (Pharma IV) ou nunca (Pharma III). Junho e
    julho caíam no vão — o histórico já tinha sido cortado e a aba ainda não tinha nascido — e
    o cliente via o gráfico com dois meses vazios.

    A régua passa a ser a MAIS TARDIA entre a data fixa e o primeiro dia em que a aba diária
    tem geração de fato. Assim:
      - quem emenda em 01/06 continua idêntico (a data fixa vence);
      - quem tem aba começando depois usa o histórico até lá;
      - aba sem nenhuma geração no ano devolve `date.max`, ou seja, histórico o ano inteiro.
    Linha com geração nula ou zero NÃO conta como início: as abas são criadas com o mês todo em
    branco, e contar a linha vazia traria de volta exatamente o buraco que isto conserta.
    """
    prim = min((r["data"] for r in bd.values()
                if r.get("ger") not in (None, 0) and r["data"].year == ANO), default=None)
    return max(_SHEET_CORTE, prim) if prim else dt.date.max


_NOME_CANON = {"Santo Antonio do Platina": "Santo Antonio da Platina"}
_BD_ALIAS = {v: k for k, v in _NOME_CANON.items()}   # canônico -> nome da aba no BD_Thopen


def _sheet_records():
    """{usina_canônica: {date: {ger,ipoa,disp,com}}} dos actuals de Copel, Matrix, Caroá e Piancó.

    Fonte única: a aba "Histórico Carteira" do BD_Thopen (tabela T_Hist_Carteira), onde a coluna
    Fonte separa as carteiras. Antes de 28/08/2026 cada uma vinha de uma planilha solta no
    OneDrive, e o Caroá tinha aba própria; hoje a atualização mensal do cliente entra direto no
    consolidado. O nome antigo da aba fica de alternativa porque o rename é recente."""
    _wb()                                     # garante _state['tbl'] atualizado
    sig = ("bd", _state["mtime"])
    cache = _state.get("sheets")
    if cache and cache.get("sig") == sig:
        return cache["recs"]

    def _acha(*nomes):
        for n in nomes:                       # tabela nomeada OU, no espelho da API, a própria aba
            if n in _state["tbl"]:
                return _state["tbl"][n]
        return None

    def _data(v):
        if isinstance(v, dt.datetime):
            return v.date()
        if isinstance(v, dt.date):
            return v
        try:                                  # espelho da API grava a data como texto ISO
            return dt.date.fromisoformat(str(v).strip()[:10])
        except (ValueError, TypeError):
            return None

    # A aba se chamava "Histórico Copel e Matrix" até 28/08/2026, quando passou a carregar
    # também Caroá e Piancó e virou "Histórico Carteira". Os dois nomes são aceitos.
    fontes_bd = [_acha("T_Hist_Carteira", "Histórico Carteira",
                       "T_Hist_Copel_Matrix", "Histórico Copel e Matrix")]
    fontes_bd = [f for f in fontes_bd if f]
    if fontes_bd:
        out = {}
        wb = _state["wb"]
        for aba, ref in fontes_bd:
            hdr, rows = _cols(_range_rows(wb[aba], ref))
            iD = _ci(hdr, "data"); iU = _ci(hdr, "usina")
            iG = _ci(hdr, "gera"); iI = _ci(hdr, "irradia")
            iP = _ci(hdr, "disp"); iC = _ci(hdr, "coment")
            if iD is None or iU is None:
                continue
            for r in rows:
                u = str(r[iU]).strip() if r[iU] else None
                day = _data(r[iD])
                if not u or not day:
                    continue
                u = _NOME_CANON.get(u, u)
                out.setdefault(u, {})[day] = {
                    "ger": _num(r[iG]) if iG is not None else None,
                    "ipoa": _num(r[iI]) if iI is not None else None,
                    "disp": _num(r[iP]) if iP is not None else None,
                    "com": (str(r[iC]).strip() or None) if iC is not None and r[iC] else None,
                }
        _state["sheets"] = {"sig": sig, "recs": out}
        return out

    return {}          # sem as abas, essas carteiras não têm outra fonte


# ── Leitura por domínio ─────────────────────────────────────────────────────────
def _daily_bd(usina):
    """Registros diários {data, ger, ipoa, disp, com} da tabela do BD_Thopen da usina."""
    key = ("recs", usina)
    if key in _state["df"]:
        return _state["df"][key]
    wb = _wb()
    entry = _state["daily"].get(usina)
    if entry is None and usina in _BD_ALIAS:
        entry = _state["daily"].get(_BD_ALIAS[usina])   # "Santo Antonio da Platina" -> aba "do Platina"
    recs = []
    if entry:
        sheet_title, ref = entry
        hdr, rows = _cols(_range_rows(wb[sheet_title], ref))
        iD = _ci(hdr, "data")
        iG = _ci(hdr, "energia produzida")
        iI = _ci(hdr, "ipoa")
        iDp = _ci(hdr, "disponibilidade", "usina")
        iC = _ci(hdr, "coment")
        for r in rows:
            d = r[iD] if iD is not None else None
            if not isinstance(d, (dt.datetime, dt.date)):
                continue
            com = None
            if iC is not None and r[iC] not in (None, ""):
                com = str(r[iC]).strip()
            recs.append({
                "data": d.date() if isinstance(d, dt.datetime) else d,
                "ger": _num(r[iG]) if iG is not None else None,
                "ipoa": _num(r[iI]) if iI is not None else None,
                "disp": _num(r[iDp]) if iDp is not None else None,
                "com": com,
            })
    _state["df"][key] = recs
    return recs


def _ghi_das_linhas(hdr, rows):
    """{data: GHI (kWh/m²)} das linhas de uma aba diária do BD_Thopen; `{}` sem a coluna GHI."""
    iD, iGhi = _ci(hdr, "data"), _ci(hdr, "ghi")
    if iD is None or iGhi is None:
        return {}
    out = {}
    for r in rows:
        d, v = r[iD], _num(r[iGhi])
        if isinstance(d, (dt.datetime, dt.date)) and v is not None:
            out[d.date() if isinstance(d, dt.datetime) else d] = v
    return out


def _chuva_por_dia(usina):
    """{data: chuva (mm)} da coluna "Chuva (mm)" da aba diária do BD_Thopen (11/11/2026, o quadrinho da chuva do mês no
    Diário). O mesmo leitor do GHI; as fontes sem a coluna (Polaris, Copel, Matrix) dão `{}` e o Diário não mostra."""
    key = ("chuva", usina)
    if key in _state["df"]:
        return _state["df"][key]
    wb = _wb()
    entry = _state["daily"].get(usina) or _state["daily"].get(_BD_ALIAS.get(usina, ""))
    out = {}
    if entry:
        hdr, rows = _cols(_range_rows(wb[entry[0]], entry[1]))
        iD, iC = _ci(hdr, "data"), _ci(hdr, "chuva")
        if iD is not None and iC is not None:
            for r in rows:
                d, v = r[iD], _num(r[iC])
                if isinstance(d, (dt.datetime, dt.date)) and v is not None:
                    out[d.date() if isinstance(d, dt.datetime) else d] = v
    _state["df"][key] = out
    return out


def _chuva_do_mes(usina, recs):
    """{total_mm, dias_chuva, dias, maior_dia, maior_mm} da chuva nos dias JÁ coletados do mês (com geração ou IPOA): o BD
    nasce com o mês pré-criado e a chuva 0 do dia que ainda não veio não é "não choveu". None sem a coluna ou sem dia."""
    try:
        chuva = _chuva_por_dia(usina)
    except Exception:        # noqa: BLE001 — o quadrinho da chuva nunca derruba o Diário
        return None
    vals = {r["data"]: chuva[r["data"]] for r in recs
            if r["data"] in chuva and ((r.get("ger") or 0) > 0 or r.get("ipoa") is not None)}
    if not vals:
        return None
    d, mm = max(vals.items(), key=lambda kv: (kv[1], kv[0]))
    return {"total_mm": round(sum(vals.values()), 1), "dias_chuva": sum(1 for v in vals.values() if v > 0),
            "dias": len(vals), "maior_dia": d.day if mm > 0 else None, "maior_mm": round(mm, 1)}


def _ghi_por_dia(usina):
    """O GHI do dia da aba diária do BD_Thopen (20/10/2026: a reserva da ETM na geração possível, quando o IPOA falta ou
    é < 0,3). Leitor próprio de propósito: o `_daily_records` é usado pela plataforma e não muda de formato. As fontes
    da Polaris, Copel e Matrix não têm GHI: `{}` e só a ETM conta."""
    key = ("ghi", usina)
    if key in _state["df"]:
        return _state["df"][key]
    wb = _wb()
    entry = _state["daily"].get(usina)
    if entry is None and usina in _BD_ALIAS:
        entry = _state["daily"].get(_BD_ALIAS[usina])
    out = {}
    if entry:
        sheet_title, ref = entry
        out = _ghi_das_linhas(*_cols(_range_rows(wb[sheet_title], ref)))
    _state["df"][key] = out
    return out


def _daily_inversores(usina):
    """Registros diários da tabela do BD_Thopen da usina COM a geração por inversor (colunas "Inversor N.M"):
    [{data, ger, ipoa, validacao, inv: {nome da coluna: kWh}}]. Mesma tabela e mesma resolução de aba do
    `_daily_bd`; separado porque o dashboard 5080 não olha inversor e a plataforma 5050 precisa dele para o
    histórico do Diagnóstico ("para usinas Thopen as informações de histórico do diagnóstico tem que pegar do
    BD_Thopen" — Levi, 08/09/2026). Célula vazia não vira zero: é ausência (linha pré-criada do mês)."""
    key = ("recs_inv", usina)
    if key in _state["df"]:
        return _state["df"][key]
    wb = _wb()
    entry = _state["daily"].get(usina)
    if entry is None and usina in _BD_ALIAS:
        entry = _state["daily"].get(_BD_ALIAS[usina])
    recs = []
    if entry:
        sheet_title, ref = entry
        hdr, rows = _cols(_range_rows(wb[sheet_title], ref))
        iD = _ci(hdr, "data")
        iG = _ci(hdr, "energia produzida")
        iI = _ci(hdr, "ipoa")
        iV = _ci(hdr, "valida")
        inv_cols = [(i, h) for i, h in enumerate(hdr) if h.lower().startswith("inversor")]
        for r in rows:
            d = r[iD] if iD is not None else None
            if not isinstance(d, (dt.datetime, dt.date)):
                continue
            inv = {}
            for i, nome in inv_cols:
                v = _num(r[i]) if i < len(r) else None
                if v is not None:
                    inv[nome] = v
            recs.append({
                "data": d.date() if isinstance(d, dt.datetime) else d,
                "ger": _num(r[iG]) if iG is not None else None,
                "ipoa": _num(r[iI]) if iI is not None else None,
                "validacao": _num(r[iV]) if (iV is not None and iV < len(r)) else None,
                "inv": inv,
            })
    _state["df"][key] = recs
    return recs


def _daily_records(usina):
    """Idem `_daily_records_todos`, mas SEM os dias que ainda não aconteceram.

    O BD nasce com o mês inteiro pré-criado, e os dias futuros chegam com geração 0 e
    disponibilidade 0. Se entrassem na conta, o mês corrente ficaria irreconhecível: em
    17/08/2026 a frota aparecia com disponibilidade de ~42% e a produção do mês ~77% abaixo
    da meta, só porque 14 dias que nem existiam ainda entravam como zero."""
    hoje = dt.date.today()
    return [r for r in _daily_records_todos(usina) if r["data"] <= hoje]


def _daily_records_todos(usina):
    """{data, ger, ipoa, disp, com} por usina. Polaris = aba diária (PG do OEM) CORRIGIDA pela
    aba "Histórico Polaris"; Matrix/Copel = planilha externa com corte (planilha < 01/06 +
    BD_Thopen >= 01/06 se a usina existir no BD; senão planilha inteira); o resto = BD_Thopen."""
    pol = _polaris_records()
    if usina in pol:
        # correção manual SOBRESCREVE o automático campo a campo — célula vazia lá não apaga o
        # dado daqui. Usina sem aba diária (Vargem Grande 1) fica só com a correção, que é a
        # única fonte que ela tem.
        base = {r["data"]: dict(r) for r in _daily_bd(usina)}
        for d, e in pol[usina].items():
            alvo = base.setdefault(d, {"data": d, "ger": None, "ipoa": None,
                                       "disp": None, "com": None})
            for k in ("ger", "ipoa", "disp", "com"):
                if e.get(k) is not None:
                    alvo[k] = e[k]
        return sorted(base.values(), key=lambda r: r["data"])
    sheet = _sheet_records().get(usina)
    if sheet:
        bd = {r["data"]: r for r in _daily_bd(usina)}
        if bd:   # usina existe no BD_Thopen → histórico antes do corte + BD a partir do corte
            corte = _corte_da_usina(bd)
            recs = [{"data": d, "ger": e.get("ger"), "ipoa": e.get("ipoa"),
                     "disp": e.get("disp"), "com": e.get("com")}
                    for d, e in sheet.items() if d.year == ANO and d < corte]
            recs += [r for r in bd.values() if r["data"] >= corte]
        else:    # usina fora do BD_Thopen → planilha inteira (todas as datas do ano)
            recs = [{"data": d, "ger": e.get("ger"), "ipoa": e.get("ipoa"),
                     "disp": e.get("disp"), "com": e.get("com")}
                    for d, e in sheet.items() if d.year == ANO]
        recs.sort(key=lambda r: r["data"])
        return recs
    return _daily_bd(usina)


def _norm_nome(s):
    """Chave de comparação de nome: sem acento, sem caixa, sem espaço repetido.
    SÓ CASA — nunca renomeia nada na planilha (regra do Levi para todo de-para daqui)."""
    t = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t).strip().lower()


# De-para de nome usado APENAS para ACHAR a meta. Cada linha é um caso real medido em 10/09/2026:
# a usina existe no cadastro (`T_Usinas`) com um nome e a meta do cliente veio com outro, e o
# dashboard mostrava a usina "sem meta" em silêncio — o mesmo sintoma que fez a Cipó Guaçu passar
# meses invisível. Explícito de propósito, como o `_POLARIS_NOME`: uma regra automática do tipo
# "ignore o I" ou "ignore o 1 solto" casaria `Ouro Branco 1` com `Ouro Branco 2`.
_META_NOME = {
    # nome no cadastro          nome onde a meta está
    "Boa Viagem I 1":           "Boa Viagem 1",
    "Ceará Mirim I 1":          "Ceará Mirim 1",
    "Ceará Mirim I 2":          "Ceará Mirim 2",
    "Delmiro Gouvea 2":         "Delmiro Gouvea 1 2",
    "Delmiro Gouvea 3":         "Delmiro Gouvea 1 3",
    "Delmiro Gouvea 4":         "Delmiro Gouvea 1 4",
    "Porto Real 3":             "Porto Real 3 1",
    # a aba `Historico` escreve sem o "a" final; o cadastro e a tabela derivada escrevem com ele
    "Córrego do Sapucaia":      "Córrego do Sapucai",
}

_META_CAMPOS = ("meta", "fc", "metairr", "pr")


def _mes_do_valor(mv):
    """Numero do mes (1..12) a partir da coluna `Mês`, venha ela como for.

    Em 11/09/2026 a coluna `Mês` da tabela `Historico_2026` perdeu o formato de data e passou a
    chegar como o SERIAL cru do Excel (46023, 46054...). O código fazia `_num(mv)` e gravava a
    meta na chave 46023; a tela procura 1..12, não acha, e a usina aparece SEM META — em 32
    usinas de uma vez, calado. Formatação de planilha não pode derrubar dado: aqui o serial vira
    data antes de virar mês.
    """
    if isinstance(mv, (dt.datetime, dt.date)):
        return mv.month
    n = _num(mv)
    if not n:
        return None
    n = int(n)
    if 1 <= n <= 12:
        return n
    if n > 366:                      # serial do Excel (base 30/12/1899)
        try:
            return (dt.date(1899, 12, 30) + dt.timedelta(days=n)).month
        except (OverflowError, ValueError):
            return None
    return None


def _hist_pivot():
    """{(nome_normalizado, mês): {meta, fc, metairr, pr}} pivotado da tabela `Historico`.

    POR QUE NÃO BASTA A `Historico_2026`: aquela tabela é **saída de Power Query** ("Consulta -
    Historico") e só se refaz quando um humano abre o Excel e manda atualizar. Em 10/09/2026 a
    Cipó Guaçu aparecia "sem meta" por isso — os 12 meses dela estavam na `Historico` desde
    sempre e a tabela derivada nunca tinha sido refeita. Pivotando na leitura, meta colada na
    `Historico` vale na hora, sem depender de ninguém abrir a planilha.

    A `Historico` é LONGA (Usina | Ano | Mês | Tipo | Valor) e guarda vários anos; aqui entram só
    os quatro tipos do ANO corrente.
    """
    if ("hist_piv",) in _state["df"]:
        return _state["df"][("hist_piv",)]
    alvo = {"fc (%d)" % ANO: "fc", "meta (%d)" % ANO: "meta",
            "meta irradiação (%d)" % ANO: "metairr", "pr (%d)" % ANO: "pr"}
    hdr, rows = _table("Historico")
    out = {}
    iU = _ci(hdr, "usina") if hdr else None
    iMes = (_ci(hdr, "mês") if hdr and _ci(hdr, "mês") is not None else
            (_ci(hdr, "mes") if hdr else None))
    iTipo = _ci(hdr, "tipo") if hdr else None
    iVal = _ci(hdr, "valor") if hdr else None
    if None not in (iU, iMes, iTipo, iVal):
        for r in rows:
            u = r[iU]
            # o `Tipo` chega com espaço sobrando em parte das linhas (ex.: " Produzida (2023)")
            k = alvo.get(str(r[iTipo]).strip().lower()) if r[iTipo] is not None else None
            if not isinstance(u, str) or not k:
                continue
            mv = r[iMes]
            m = _mes_do_valor(mv)
            if not m:
                continue
            out.setdefault((_norm_nome(u), int(m)), {})[k] = _num(r[iVal])
    _state["df"][("hist_piv",)] = out
    return out


def _meta_tabela():
    """{(nome_normalizado, mês): {meta, fc, metairr, pr}} da tabela LARGA `Historico_2026`."""
    if ("meta_tbl",) in _state["df"]:
        return _state["df"][("meta_tbl",)]
    hdr, rows = _table("Historico_2026")
    out = {}
    if hdr:
        iU = _ci(hdr, "usina")
        iMes = _ci(hdr, "mês") if _ci(hdr, "mês") is not None else _ci(hdr, "mes")
        iFC = _ci(hdr, "fc")
        iMeta = _ci(hdr, "meta (%d)" % ANO)
        iIrr = _ci(hdr, "irradia")
        iPR = _ci(hdr, "pr")
        for r in rows:
            if iU is None or not isinstance(r[iU], str):
                continue
            mv = r[iMes]
            m = _mes_do_valor(mv)
            if not m:
                continue
            out[(_norm_nome(r[iU]), int(m))] = {
                "meta": _num(r[iMeta]) if iMeta is not None else None,
                "fc": _num(r[iFC]) if iFC is not None else None,
                "metairr": _num(r[iIrr]) if iIrr is not None else None,
                "pr": _num(r[iPR]) if iPR is not None else None,
            }
    _state["df"][("meta_tbl",)] = out
    return out


def _meta2026(usina):
    """{mes: {meta(kWh), fc, metairr, pr}} para a usina.

    Duas fontes, nesta ordem de precedência, campo a campo:
      1. `Historico` pivotada — a verdade, porque é onde a meta é COLADA (ver `_hist_pivot`);
      2. `Historico_2026`, a tabela derivada — reserva. Não é redundância: Caicó, Diamantino e
         Itajá existem SÓ nela, e cortar a reserva apagaria a meta dessas três da tela.

    Campo vazio na fonte 1 NÃO apaga o valor da fonte 2 — foi o que se viu no Lyon, cujo PR está
    preenchido na `Historico` e vazio na tabela derivada (e o inverso acontece em outras).
    """
    chaves = []
    for c in (usina, _META_NOME.get(usina)):
        k = _norm_nome(c) if c else None
        if k and k not in chaves:
            chaves.append(k)

    piv, tbl = _hist_pivot(), _meta_tabela()
    out = {}
    for fonte in (tbl, piv):                    # piv depois: sobrescreve campo a campo
        for k in chaves:
            for mes in range(1, 13):
                e = fonte.get((k, mes))
                if not e:
                    continue
                alvo = out.setdefault(mes, {c: None for c in _META_CAMPOS})
                for c in _META_CAMPOS:
                    if e.get(c) is not None:
                        alvo[c] = e[c]
    return out


def _registro():
    """{usina: {nome, cidade, estado, cliente, pot_mwp}} (tabela T_Usinas)."""
    if ("reg",) in _state["df"]:
        return _state["df"][("reg",)]
    hdr, rows = _table("T_Usinas")
    out = {}
    if hdr:
        iU = _ci(hdr, "usina")
        iNome = _ci(hdr, "nome")
        iCid = _ci(hdr, "cidade")
        iEst = _ci(hdr, "estado")
        iCli = _ci(hdr, "cliente")
        iPot = _ci(hdr, "mwp")
        for r in rows:
            u = r[iU] if iU is not None else None
            if not u:
                continue
            out[str(u).strip()] = {
                "nome": r[iNome] if iNome is not None else None,
                "cidade": r[iCid] if iCid is not None else None,
                "estado": r[iEst] if iEst is not None else None,
                "cliente": r[iCli] if iCli is not None else None,
                "pot_mwp": _num(r[iPot]) if iPot is not None else None,
            }
    # Dado inconsistente no BD_Thopen: T_Usinas chama "Vargem Grande IB", mas meta/histórico/
    # relatório usam "Vargem Grande 1" (o de-para do Power BI normaliza p/ "Vargem Grande 1").
    # Alias p/ a potência/cadastro casar com o nome canônico que usamos.
    if "Vargem Grande IB" in out:
        out.setdefault("Vargem Grande 1", out["Vargem Grande IB"])
    _state["df"][("reg",)] = out
    return out


# De-para do nome da PRODUÇÃO dos anos anteriores na aba `Historico` (Levi, 09/10/2026: "O dado de Produzida 2025
# sumiu do dash do cliente"). A aba guarda alguns anos com outro nome que o resto da usina (metas, FC, PR e os outros
# anos): a Nova Londrina tem 2025 como "Nova Londrina 1", e o 5080, que procura o nome exato, perdia o ano calado.
# Explícito de propósito, como o `_META_NOME`: uma regra automática ("ignore o 1") juntaria a Nova Londrina 2 ou a
# Primavera 1 com a usina inteira. Cada linha conferida pelos números em 09/10. Um ano lido pelo nome do 5080 VENCE o
# mesmo ano por um nome daqui — nunca soma os dois (seria o ano em dobro).
_HIST_NOME = {
    # nome no 5080            nome(s) onde a produção daquele ano está
    "Nova Londrina":          ("Nova Londrina 1",),                 # 2025 = 98% da meta 2025 da usina (jan a mai)
    "Rondonópolis":           ("Rondonopolis",),                    # 2025 = 98% da meta 2025
    "Monte Aprazível":        ("Monte Aprazivel", "Monte APrazivel"),   # 2024 e 2023
    "Poconé 1":               ("Poconé",),                          # 2025
    "Vargem Grande 1":        ("Vargem Grande",),                   # 2025
    # Levi, 09/10: A = Araçoiaba da Serra 1 (THPN-ADS100), B = 2 (THPN-ADS200) — os números não decidem sozinhos
    "Araçoiaba da Serra 1":   ("Araçoiaba da Serra A",),
    "Araçoiaba da Serra 2":   ("Araçoiaba da Serra B",),
}


def _nomes_hist(usina):
    """O nome do 5080 primeiro, depois os do `_HIST_NOME` — a ordem é a preferência."""
    return (usina,) + _HIST_NOME.get(usina, ())


def _produzida_mensal(usina, ano):
    """{mes: kWh} de 'Produzida (<ano>)' (linhas COM mês) — para o comparativo mensal. O ano vem do primeiro nome da
    usina (`_nomes_hist`) que o tem."""
    hdr, rows = _table("Historico")
    if not hdr:
        return {}
    iU = _ci(hdr, "usina")
    iMes = _ci(hdr, "mês")
    iTipo = _ci(hdr, "tipo")
    iVal = _ci(hdr, "valor")
    alvo = str(ano)
    nomes = _nomes_hist(usina)
    por_nome = {}
    for r in rows:
        nome = str(r[iU]).strip() if iU is not None else ""
        if nome not in nomes:
            continue
        tipo = str(r[iTipo]).strip().lower() if iTipo is not None else ""
        if "produzida" not in tipo or alvo not in tipo:
            continue
        mv = r[iMes] if iMes is not None else None
        if isinstance(mv, (dt.datetime, dt.date)):
            v = _num(r[iVal]) if iVal is not None else None
            if v is not None:
                out = por_nome.setdefault(nome, {})
                out[mv.month] = out.get(mv.month, 0.0) + v
    return next((por_nome[n] for n in nomes if por_nome.get(n)), {})


def _produzida_anual(usina):
    """{ano(str): kWh}. Usa o TOTAL anual explícito (linha com Mês vazio) quando existe;
    senão soma os meses. Evita contar em DOBRO quando há AMBOS (ex.: 2023/2024 ganharam
    linhas mensais mas mantiveram a linha de total anual)."""
    hdr, rows = _table("Historico")
    if not hdr:
        return {}
    iU = _ci(hdr, "usina")
    iAno = _ci(hdr, "ano")
    iMes = _ci(hdr, "mês")
    iTipo = _ci(hdr, "tipo")
    iVal = _ci(hdr, "valor")
    nomes = _nomes_hist(usina)
    total, mensal = {n: {} for n in nomes}, {n: {} for n in nomes}
    for r in rows:
        nome = str(r[iU]).strip() if iU is not None else ""
        if nome not in nomes:
            continue
        tipo = str(r[iTipo]).strip().lower() if iTipo is not None else ""
        if not tipo.startswith("produzida"):
            continue
        v = _num(r[iVal]) if iVal is not None else None
        if v is None:
            continue
        ano = str(r[iAno]).strip() if iAno is not None else ""
        mv = r[iMes] if iMes is not None else None
        if isinstance(mv, (dt.datetime, dt.date)):
            mensal[nome][ano] = mensal[nome].get(ano, 0.0) + v
        else:
            total[nome][ano] = total[nome].get(ano, 0.0) + v
    out = {}
    for n in nomes:                       # o ano fica com o primeiro nome que o tem (_HIST_NOME): nunca soma os dois
        for a in set(total[n]) | set(mensal[n]):
            if a not in out:
                out[a] = total[n][a] if a in total[n] else mensal[n].get(a)
    return out


def _prod_mensal_ano(usina, ano):
    """{mes: kWh} de um ANO. Usinas de planilha externa (Matrix/Copel) puxam o histórico da
    PRÓPRIA planilha — não do BD Historico. É por isso que 'Produzida 2025' = o que a planilha
    registra em 2025 (só dez/2025, quando essas séries começam), igual ao Power BI; o BD Historico
    dessas usinas pode ter o ano inteiro real (ex.: Sarandi 2025 no BD = 11,6M) e NÃO deve ser usado."""
    e = _sheet_records().get(usina)
    if e is not None:
        out = {}
        for day, cel in e.items():
            if day.year == ano and cel.get("ger") is not None:
                out[day.month] = out.get(day.month, 0.0) + cel["ger"]
        return out
    return _produzida_mensal(usina, ano)


def _prod_anual_por_usina(usina):
    """{ano(str): kWh} p/ o gráfico anual. Usinas de planilha → soma da planilha (anos < ANO);
    demais → BD Historico."""
    if usina in _sheet_records():
        out = {}
        for y in (ANO - 3, ANO - 2, ANO - 1):
            mm = _prod_mensal_ano(usina, y)
            if mm:
                out[str(y)] = sum(mm.values())
        return out
    return _produzida_anual(usina)


# ── Endpoints ─────────────────────────────────────────────────────────────────
app = Flask(__name__)

# ── Login por pessoa (Levi, 14/10/2026: "É possível implementarmos uma visão de login e senha para o dashboard
# thopen?"; spec docs/superpowers/specs/2026-10-14-thopen-login-por-pessoa-design.md). Contas por pessoa, ligadas a um
# cliente (as carteiras que ela vê), administradas no Nexus (Contratos e clientes → Acessos dos clientes); o dashboard
# sobe no servidor da T.I. em https://app.gridco.com.br/performance/ (entrada em /performance/login).
# THOPEN_LOGIN=1 liga; sem ela o 5080 segue público como antes (o código sobe antes das contas existirem).
# THOPEN_PREFIXO=/performance: o app funciona com o Caddy tirando ou não o prefixo, e gera os endereços com ele.
PREFIXO = (os.environ.get("THOPEN_PREFIXO") or "").strip().rstrip("/")
# a chave da sessão (assina o cookie): sem ela, uma por processo — quem estava dentro entra de novo depois de reiniciar
app.secret_key = fonte_api.segredo("THOPEN_SESSAO_CHAVE") or secrets.token_hex(32)
# cookie próprio: o mesmo domínio tem o `session` da plataforma e o `nexus_sessao` do Nexus (a porta única de 09/10
# mostrou o `session` colidindo). Secure por padrão (HTTPS no servidor); THOPEN_COOKIE_SEGURO=0 só para o http local
app.config.update(SESSION_COOKIE_NAME="thopen_sessao", SESSION_COOKIE_PATH=PREFIXO or "/", SESSION_COOKIE_HTTPONLY=True,
                  SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_SECURE=os.environ.get("THOPEN_COOKIE_SEGURO", "1").strip() != "0",
                  PERMANENT_SESSION_LIFETIME=dt.timedelta(hours=12))


class _Prefixo:
    """Serve o app debaixo de um caminho (/performance): o Caddy pode passar o caminho inteiro (handle) ou sem o prefixo
    (handle_path) — os dois funcionam, e os endereços gerados (url_for, request.script_root) levam o prefixo."""

    def __init__(self, app_wsgi, prefixo):
        self.app_wsgi, self.prefixo = app_wsgi, prefixo

    def __call__(self, environ, start_response):
        caminho = environ.get("PATH_INFO", "")
        if caminho == self.prefixo or caminho.startswith(self.prefixo + "/"):
            environ["PATH_INFO"] = caminho[len(self.prefixo):] or "/"
        environ["SCRIPT_NAME"] = self.prefixo
        return self.app_wsgi(environ, start_response)


if PREFIXO:
    app.wsgi_app = _Prefixo(app.wsgi_app, PREFIXO)

_TENTATIVAS = acessos.Limite(tentativas=5, janela=900)    # 5 erros em 15 min, por conta ou por endereço = espera
_LIVRES = {"login", "logout", "convite", "static"}       # o que abre sem sessão


def _login_ligado():
    return os.environ.get("THOPEN_LOGIN", "").strip() == "1"


def _ip():
    return request.headers.get("CF-Connecting-IP") or request.headers.get("X-Forwarded-For", "").split(",")[0].strip() \
        or request.remote_addr or "?"


def _usuario():
    """A conta da sessão, relida a cada pedido do cache de 2 min: desativada no Nexus = fora."""
    if "usuario" not in g:
        cid = session.get("conta_id")
        g.usuario = acessos.conta(cid) if cid else None
        if cid and g.usuario is None:
            session.clear()
    return g.usuario


def _pode(usina):
    """A conta vê esta usina? Login desligado ou papel grid: todas. Cliente: só as das carteiras dele."""
    if not _login_ligado():
        return True
    u = _usuario()
    if not u:
        return False
    if u["papel"] == "grid":
        return True
    return _CARTEIRA_DE.get(_NOME_CANON.get(usina, usina)) in set(u["carteiras"])


# o Portfólio (Levi, 11/11/2026: "Em capa quero um botão 'Portifólio' terá todas as usinas de todas as carteiras ordenado
# por ordem de carteira"): não é uma carteira, é a soma das carteiras que a conta vê, na ordem de CARTEIRA_ORDEM
PORTFOLIO = "Portfólio"


def _carteiras_do_pedido(carteira):
    """As carteiras de um pedido: a própria, ou as que a conta vê quando é o Portfólio."""
    if carteira == PORTFOLIO:
        return _carteiras_vistas()
    return [carteira] if carteira in CARTEIRAS else []


def _carteiras_vistas():
    if not _login_ligado():
        return list(CARTEIRA_ORDEM)
    u = _usuario() or {}
    return list(CARTEIRA_ORDEM) if u.get("papel") == "grid" else [c for c in CARTEIRA_ORDEM if c in (u.get("carteiras") or [])]


def _e_grid():
    return not _login_ligado() or (_usuario() or {}).get("papel") == "grid"


# O que o cliente já pode ver (Levi, 27/10/2026: "vamos subir as atualizações primeiro para o usuário de performance, o
# usuário thopen que é o do cliente só vê se eu liberar"). Novidade sobe com a chave aqui em False: o papel grid (a conta
# Performance) vê assim que o servidor anda; a conta de cliente só quando o Levi liberar (trocar para True e subir).
LIBERADO_AO_CLIENTE = {
    "zeladoria": False,   # a aba Zeladoria (26/10/2026); 27/10: "zeladoria pode tirar da visualização do cliente"
    # escrever, editar e excluir os próprios Comentários adicionais (11/12/2026: o pedido veio do cliente, que não
    # conseguia gravar; False volta a deixar só a Grid escrever, e o cliente só lê)
    "comentarios_extra": True,
}


def _liberado(chave):
    return _e_grid() or bool(LIBERADO_AO_CLIENTE.get(chave))


def _op_dados():
    """A operação do mês (a disponibilidade da Thopen pelas normalizações do COS desde 29/10/2026, a mesma para todas as
    contas desde a liberação de 30/10/2026: a conta de antes, só do Fracttal, saiu)."""
    return fonte_operacao.dados()


_POR_USINA = {"overview", "diario", "api_operacao", "api_rondas"}       # ?usina=
# gravar e forçar a releitura do banco. O Atualizar das normalizações saiu daqui em 12/11/2026 (pedido do time que
# usa o dashboard: "consegue liberar pra gente conseguir colocar pra atualizar"; Levi: liberar o botão): toda conta
# pede as normalizações ao Nexus, que espaça dois pedidos em 2 min (PEDIDO_INTERVALO_S do Nexus)
_SO_GRID = {"reload_bd", "pvop_conferencia", "pvop_conferencia_xlsx", "pvop_subir",
            "pvop_justificar"}


@app.before_request
def _portao():
    """Com THOPEN_LOGIN=1: tudo pede sessão (menos entrar, convite, sair e os estáticos) e cada conta só vê as usinas
    das carteiras dela. A API responde 401/403; a página vai para a entrada."""
    if not _login_ligado() or request.endpoint in _LIVRES:
        return None
    if not _usuario():
        if request.path.startswith("/api/"):
            return jsonify({"ok": False, "erro": "Sua sessão terminou. Entre de novo."}), 401
        return redirect(request.script_root + "/login")
    ep = request.endpoint
    if ep == "api_zeladoria" and not _liberado("zeladoria"):
        return jsonify({"ok": False, "erro": "Esta tela ainda não está liberada."}), 403
    fora = jsonify({"ok": False, "erro": "Esta usina não está no seu acesso."}), 403
    if ep in _POR_USINA and not _pode(request.args.get("usina", "")):
        return fora
    if ep in ("geral", "registros", "registros_xlsx", "api_zeladoria")             and request.args.get("carteira", "Thopen") not in _carteiras_vistas() + [PORTFOLIO]:
        return fora
    if ep == "api_contestar" and not _pode(str((request.get_json(silent=True) or {}).get("usina") or "").strip()):
        return fora
    if ep in _CX_ROTAS and not _liberado("comentarios_extra"):
        return jsonify({"ok": False, "erro": "Só a Grid Co. pode escrever comentários aqui."}), 403
    if ep == "cx_novo" and not _pode(str((request.get_json(silent=True) or {}).get("usina") or "").strip()):
        return fora
    if ep in ("api_ronda", "api_ronda_foto"):
        r = rondas_cliente.da_os(fonte_operacao.dados(), (request.view_args or {}).get("os_"))
        nomes = {str(x.get("chave_externa") or "") for x in (fonte_operacao.dados() or {}).get("de_para") or []
                 if r and operacao_mes._int(x.get("usina_id")) == operacao_mes._int(r.get("usina_id"))}
        if r and not any(_pode(n) for n in nomes):
            return jsonify({"ok": False, "erro": "ronda não encontrada"}), 404
    if ep in _SO_GRID and not _e_grid():
        return jsonify({"ok": False, "erro": "Só a Grid Co. pode fazer isto."}), 403
    return None


def _entrar(conta):
    session.clear()                       # sessão nova a cada entrada (nada da anterior sobra)
    session.permanent = True
    session["conta_id"] = conta["conta_id"]


@app.route("/login", methods=["GET", "POST"])
def login():
    erro = None
    if request.method == "POST":
        # o usuário de hoje do cliente ou um e-mail (15/10/2026, Levi: "Mesmo usuário e senha de hoje")
        login_ = str(request.form.get("usuario") or "").strip().lower()
        chaves = ("ip:" + _ip(), "conta:" + login_)
        if any(_TENTATIVAS.bloqueado(k) for k in chaves):
            erro = "Muitas tentativas. Espere 15 minutos e tente de novo."
        else:
            conta = acessos.verificar(login_, request.form.get("senha") or "")
            if conta:
                for k in chaves:
                    _TENTATIVAS.zerar(k)
                _entrar(conta)
                return redirect(request.script_root + "/")
            for k in chaves:
                _TENTATIVAS.erro(k)
            erro = ("O login não está disponível agora. Fale com a Grid Co." if acessos.estado()["erro"]
                    and not acessos.estado()["contas"] else "Usuário ou senha não conferem.")
    return render_template("entrar.html", modo="login", erro=erro, raiz=request.script_root,
                           usuario=request.form.get("usuario", "") if request.method == "POST" else "")


@app.route("/convite/<token>", methods=["GET", "POST"])
def convite(token):
    """O link de uso único que a Grid Co. gera no Nexus: definir a senha (a 1ª, ou uma nova) e já entrar."""
    conta, motivo = acessos.convite(token)
    # 15/10/2026: o "Salvar e entrar" clicado várias vezes mandava o formulário de novo — o 1º gravava a senha e já
    # entrava, e o 2º mostrava "Este link já foi usado" por cima. Link usado com a pessoa já conectada: vai ao painel
    if motivo == "usado" and _usuario():
        return redirect(request.script_root + "/")
    erro = None if motivo == "ok" else acessos.MOTIVOS.get(motivo, acessos.MOTIVOS["invalido"])
    if request.method == "POST" and conta:
        s1, s2 = request.form.get("senha") or "", request.form.get("senha2") or ""
        if s1 != s2:
            erro = "As duas senhas não são iguais."
        else:
            try:
                _entrar(acessos.definir_senha(token, s1))
                return redirect(request.script_root + "/")
            except acessos.Recusada as e:
                erro = str(e)
            except Exception as e:               # noqa: BLE001 — banco fora: a senha não foi gravada
                print("[acessos] não gravei a senha: %s" % type(e).__name__, flush=True)
                erro = "Não consegui gravar agora. Tente de novo em alguns minutos."
    return render_template("entrar.html", modo="convite", erro=erro, conta=conta, raiz=request.script_root,
                           minimo=acessos.SENHA_MIN)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(request.script_root + "/login")


# ── Carteiras (cliente dono do portfólio) → usinas pelo NOME DE COLETA (coluna "Usina") ──────
# De-para fixo aqui porque a coluna "Cliente" da aba "Dados Gerais Usinas" está vazia. Os nomes
# usados pelo cliente ("UFV …", "Ouro Branco X - Y", "Aparecida III"…) foram casados com a coluna
# de coleta via "Usina"/"Nome" do T_Usinas. Inclui usinas ainda NÃO coletadas (sem aba de dados):
# elas só aparecem no botão quando passarem a ter dados — o frontend filtra pela lista disponível.
CARTEIRAS = {
    "Thopen": [
        "Altair", "Alto Paraná 1", "Alto Paraná 2", "AP. do Taboado", "Pacaembu", "Aruanã",
        "Barretos", "Bernardino de Campos", "Brodowski", "Canarana 1", "Canarana 2", "Ceilândia 1",
        "Ceilândia 2", "Céu Azul", "Cidade Gaucha", "Colorado 1", "Colorado 2", "Coração 1",
        "Coração 2", "Embu Guaçu", "Fazenda Limão", "Fernandópolis", "Indaiatuba", "Junco",
        "Linhares", "Lyon", "Mandaguaçu", "Matão 1", "Matão 2", "Monte Aprazível", "Nova Iguaçu",
        "Nova Londrina", "Paranavaí", "Parelhas", "Poconé 1", "Primavera", "Ribeirão Cascalheiras",
        # "Rodrigues" foi APOSENTADA (contador travado em 12.298,3 kWh desde nov/2025) e
        # substituída por Rodrigues 1 e 2 — ver _ignorar() no fonte_api. A lista ficou com o
        # nome morto, então as duas novas ficavam com carteira None e o filtro do seletor as
        # escondia de TODAS as abas: apareciam na API e em nenhum botão. (01/09/2026)
        "Rodrigues 1", "Rodrigues 2",
        "Rondonópolis", "Sapopema", "Saturnino 1", "Senador", "Sitio Bonfim",
        "Sitio dos Nogueiras", "Sorocaba", "Tanabi",
        # Coleta iniciada em 07/2026 (dado no BD_Thopen a partir de 31/07); estavam sem carteira.
        "Cipó Guaçu", "Córrego do Sapucaia", "Guatambu", "Jucurutu",
        # Entraram em operação em 08/2026 (meta e geração começam em agosto).
        "Assis", "Caicó", "Diamantino", "Itajá",
        # Usinas novas, com histórico trazido da API PV em 11/09/2026: Álvares Machado e
        # Santo Anastácio desde junho, Taguaí desde março. "Santo Anastacio" vai SEM acento de
        # propósito: a chave daqui é o valor da coluna `Usina` DENTRO da aba (ver
        # `_usina_da_aba`), e lá está sem acento. Escrever com acento aqui deixaria as três
        # fora de toda carteira e o seletor as esconderia — mesmo caso do "Rodrigues" acima.
        "Alvares Machado", "Santo Anastacio", "Taguaí",
        # Cambé ficou de fora do lote de 11/09 e só entrou em 16/09 (Levi: "só Cambé mesmo,
        # carteira Thopen"). O dado já estava completo antes disso — 30 dias na aba e metas de
        # set a dez no `Historico` —, faltava só o nome aqui: sem constar na carteira, a usina
        # não aparece no seletor por mais cheia que a aba esteja.
        "Cambé",
        # Paranaíba (MS), operação assistida desde 18/12/2026: a aba e as metas nasceram no BD_Thopen em 25/12, com
        # dezembro inteiro (Levi: "Pode fazer"; a Thopen quer a usina já no relatório de dezembro).
        "Paranaíba",
    ],
    "Copel": [
        "Pharma II", "Pharma III", "Pharma IV", "Santo Antonio do Platina",
        "Santo Antonio da Platina", "Sarandi", "Segredo",
    ],
    "Matrix": [
        "Belo Jardim", "Caroá", "Inhapi", "Ouro Branco I", "Ouro Branco II", "Ouro Branco III",
        "Ouro Branco IV", "Ouro Branco V", "Santana do Ipanema", "São Bento do Una", "Vertentes",
    ],
    "Polaris": [
        "Aparecida do Taboado 1", "Aparecida do Taboado 2", "Aparecida 3",
        "Araçoiaba da Serra 1", "Araçoiaba da Serra 2", "Betânia 1", "Boa Esperança do Sul 1",
        "Boa Esperança do Sul 2", "Boa Viagem 2 1", "Boa Viagem I 1", "Caxambu", "Ceará Mirim I 1",
        "Ceará Mirim I 2", "Delmiro Gouvea 1", "Delmiro Gouvea 2", "Delmiro Gouvea 3",
        "Delmiro Gouvea 4", "Goytacazes 1", "Goytacazes 4 2", "Guaratinguetá V", "Ibaté 1",
        "Ibaté 2", "Ipixuna 1", "Ipixuna 2", "Marajoara 1", "Marajoara 2 1", "Piancó 1",
        "Piracicaba 1", "Porteiras 1", "Porto Real 2 1", "Porto Real 3", "Salto Pirapora 3",
        "Santa Bárbara I", "Santarém 1", "Santarém 2", "Santo Inácio XII", "São Bento V",
        "Urupês 1", "Vargem Grande 1",
    ],
}
CARTEIRA_ORDEM = ["Thopen", "Copel", "Matrix", "Polaris"]
_CARTEIRA_DE = {u: c for c in CARTEIRA_ORDEM for u in CARTEIRAS[c]}  # usina -> carteira

# Usinas que aparecem no dashboard (seletor/drill) mas NÃO entram no cálculo da Visão Geral (aba Geral).
EXCLUIR_GERAL = {"Piancó 1"}

# Usinas que existem na fonte mas NÃO são carteira nossa — ficam fora do relatório inteiro.
# Araci: vem no Budget da Polaris, mas o cliente confirmou que não é dele (31/07/2026).
FORA_DO_RELATORIO = {"Araci 1"}

# Usinas que SAÍRAM da operação do cliente: somem do mês da saída (ano, mês) em diante, no seletor, na Visão Geral, nos
# Registros, na Zeladoria, na conferência da PV Operation e no fechamento, e seguem no histórico até o mês anterior. As
# da SPE 39 saíram em 12/2026 (a Thopen avisou em 15/12/2026; Levi: "só mantém o histórico"). Nada se apaga do
# BD_Thopen: os dias 01 a 10/12 delas seguem lá, e a regra é só da tela. Nome canônico (o de `_NOME_CANON`).
SAIU_DA_OPERACAO = {u: (2026, 12) for u in (
    "Alvares Machado", "Cipó Guaçu", "Pharma II", "Pharma III", "Pharma IV", "Santo Anastacio",
    "Santo Antonio da Platina", "Sarandi", "Segredo")}


def _na_operacao(usina, ano, mes):
    """A usina ainda era do cliente no mês? A que saiu (`SAIU_DA_OPERACAO`) conta até o mês anterior ao da saída."""
    saida = SAIU_DA_OPERACAO.get(_NOME_CANON.get(usina, usina))
    return saida is None or (int(ano), int(mes)) < saida


def _usinas_disponiveis():
    """As usinas que o painel mostra (o seletor). A contestação só aceita uma delas: o 5080 é público."""
    _wb()
    return sorted({_NOME_CANON.get(u, u) for u in
                   (set(_state["daily"].keys()) | set(_polaris_records().keys()) | set(_sheet_records().keys()))}
                  - FORA_DO_RELATORIO)


@app.route("/api/t/usinas")
def usinas():
    us = [u for u in _usinas_disponiveis() if _pode(u)]     # login (14/10/2026): só as das carteiras da conta
    default = "Altair" if "Altair" in us else (us[0] if us else None)
    carteira_de = {u: _CARTEIRA_DE.get(u) for u in us}  # carteira de cada usina disponível
    today = dt.date.today()
    mes_max = today.month if today.year == ANO else 12  # p/ o filtro de mês GLOBAL do frontend
    # o mês da saída de cada usina que saiu (a tela tira do seletor do mês em diante; o histórico fica)
    saida = {u: list(SAIU_DA_OPERACAO[_NOME_CANON.get(u, u)]) for u in us if _NOME_CANON.get(u, u) in SAIU_DA_OPERACAO}
    return jsonify({"usinas": us, "default": default,
                    "carteiras": _carteiras_vistas(), "carteira_de": carteira_de,
                    "ano": ANO, "mes_max": mes_max, "saida": saida})


@app.route("/api/t/overview")
def overview():
    usina = request.args.get("usina", "Altair")
    recs = _daily_records(usina)
    reg = _registro().get(usina, {})
    pot_mwp = reg.get("pot_mwp")
    meta = _meta2026(usina)
    today = dt.date.today()

    prod = {}
    for r in recs:
        if r["data"].year == ANO and r["ger"] is not None:
            prod[r["data"].month] = prod.get(r["data"].month, 0.0) + r["ger"]
    p2023 = _prod_mensal_ano(usina, 2023)  # anos anteriores, mês a mês (planilha p/ Matrix/Copel)
    p2024 = _prod_mensal_ano(usina, 2024)
    p2025 = _prod_mensal_ano(usina, 2025)

    meses = []
    for m in range(1, 13):
        mt = meta.get(m, {})
        meta_kwh = mt.get("meta")
        pz = prod.get(m)
        pz23 = p2023.get(m)
        pz24 = p2024.get(m)
        pz25 = p2025.get(m)
        dias = today.day if (ANO == today.year and m == today.month) else monthrange(ANO, m)[1]
        fc_real = (pz / (pot_mwp * 1000 * 24 * dias)) if (pz is not None and pot_mwp) else None
        dif = ((pz - meta_kwh) / meta_kwh) if (pz is not None and meta_kwh) else None
        meses.append({
            "mes": m,
            "meta": (meta_kwh / 1000) if meta_kwh else None,
            "produzida": (pz / 1000) if pz is not None else None,
            "produzida_2023": (pz23 / 1000) if pz23 else None,
            "produzida_2024": (pz24 / 1000) if pz24 else None,
            "produzida_2025": (pz25 / 1000) if pz25 else None,
            "dif": dif,
            "fc_meta": mt.get("fc"),
            "fc_real": fc_real,
        })

    pa = _prod_anual_por_usina(usina)
    prod2026 = sum(prod.values())
    # Meta 2026 = meta acumulada (YTD) dos meses em que a usina gerou — espelha a medida DAX
    # do Power BI (SUM(meta) WHERE Date <= mês) p/ usinas contínuas (casa exato c/ Altair).
    # Acumula SÓ nos meses com produção de propósito: não cobra meta de meses em que a usina
    # ainda não existia (usinas que entraram no meio do ano). Ver nota p/ alternar p/ calendário.
    meta2026_ytd = sum((meta.get(m, {}).get("meta") or 0) for m in prod)
    anual = [
        {"label": "Produzida 2023", "valor": pa.get("2023")},
        {"label": "Produzida 2024", "valor": pa.get("2024")},
        {"label": "Produzida 2025", "valor": pa.get("2025")},
        {"label": "Meta 2026", "valor": meta2026_ytd or None},
        {"label": "Produzida 2026", "valor": prod2026 or None},
    ]

    per = sorted({(r["data"].year, r["data"].month) for r in recs if r["ger"] is not None})
    periodos = [{"ano": a, "mes": mm} for a, mm in per]

    return jsonify({
        "usina": usina, "nome": reg.get("nome") or usina, "cidade": reg.get("cidade"),
        "estado": reg.get("estado"), "cliente": reg.get("cliente"),
        "potencia_mwp": pot_mwp, "ano": ANO, "meses": meses,
        "anual": anual, "periodos": periodos, "planilha_em": _planilha_em(),
        "comentarios_extra": _cx_lista(usina),
    })


# ── Comentários adicionais (aba Diário), no banco desde 11/12/2026: vários por usina, de toda conta que vê a usina; só
# quem escreveu edita e exclui (comentarios_extra.py tem a regra e o porquê) ──────────────────────────────────────────
CX_CACHE_S = 60          # s: o livro é pequeno, mas a leitura passa pela API; quem grava relê na hora
_cx = {"ts": 0.0, "linhas": None, "erro": None}
_cx_trava = threading.Lock()
_CX_ROTAS = {"cx_novo", "cx_editar", "cx_apagar"}


def _cx_conta():
    """(conta_id, e_grid) de quem está na sessão; login desligado = sem conta, e a Grid."""
    u = _usuario() if _login_ligado() else None
    return (u or {}).get("conta_id") or "", _e_grid()


def _cx_linhas(fresco=False):
    """As linhas do livro (60 s em memória). Na 1ª leitura com os textos do JSON de antes, leva-os ao livro uma vez."""
    import time as _t
    with _cx_trava:
        if not fresco and _cx["linhas"] is not None and _t.time() - _cx["ts"] <= CX_CACHE_S:
            return _cx["linhas"]
        tok = fonte_api._token()
        linhas = livro_banco.ler(comentarios_extra.LIVRO, comentarios_extra.ABA, tok)
        antigos, priv = _load_comentarios(), acessos._privada()
        if antigos and priv:
            try:
                em = dt.datetime.fromtimestamp(os.path.getmtime(_COMENTARIOS_PATH), _BRT).isoformat(timespec="seconds")
                novas = comentarios_extra.do_json(antigos, linhas, em, acessos.publica_de(priv))
                if novas:
                    livro_banco.acrescentar(comentarios_extra.LIVRO, comentarios_extra.NOME, comentarios_extra.ABA,
                                            comentarios_extra.CAB, novas, tok)
                    linhas = livro_banco.ler(comentarios_extra.LIVRO, comentarios_extra.ABA, tok)
                    print("[comentarios] %d texto(s) do JSON antigo levados ao banco" % len(novas), flush=True)
            except Exception as e:      # noqa: BLE001 — o JSON fica onde está e a próxima leitura tenta de novo
                print("[comentarios] o JSON antigo não foi ao banco:", type(e).__name__, str(e)[:120], flush=True)
        _cx.update(ts=_t.time(), linhas=linhas, erro=None)
        return linhas


def _cx_lista(usina):
    """Os comentários da usina para a tela; banco fora = os últimos lidos (ou nenhum)."""
    priv = acessos._privada()
    if not priv:
        return []
    try:
        linhas = _cx_linhas()
    except Exception as e:              # noqa: BLE001 — o Diário abre sem os comentários, e o log diz por quê
        print("[comentarios] não li o livro:", type(e).__name__, str(e)[:120], flush=True)
        _cx["erro"] = type(e).__name__
        linhas = _cx["linhas"] or []
    conta_id, e_grid = _cx_conta()
    nome_de = acessos.nome if _login_ligado() else (lambda _c: "")
    return comentarios_extra.lista(comentarios_extra.estado(linhas), usina, priv, nome_de, conta_id, e_grid,
                                   pode_escrever=_liberado("comentarios_extra"))


def _cx_gravar(usina, id_, acao, texto):
    priv = acessos._privada()
    if not priv:
        return jsonify({"ok": False, "erro": "o servidor está sem a chave do login (THOPEN_ACESSOS_CHAVE_PRIVADA)"}), 503
    conta_id, _e = _cx_conta()
    em = _agora().isoformat(timespec="seconds")
    try:
        livro_banco.acrescentar(comentarios_extra.LIVRO, comentarios_extra.NOME, comentarios_extra.ABA,
                                comentarios_extra.CAB,
                                [comentarios_extra.linha(id_, usina, conta_id, acao, em, texto,
                                                         acessos.publica_de(priv))], fonte_api._token())
    except Exception as e:              # noqa: BLE001 — a API recusou (HTTPError) ou não conferiu: diz, não 500
        print("[comentarios] não gravou:", type(e).__name__, str(e)[:160], flush=True)
        return jsonify({"ok": False, "erro": "não gravou no banco (%s)" % type(e).__name__}), 502
    finally:
        _cx["ts"] = 0.0
    return jsonify({"ok": True, "comentarios": _cx_lista(usina)})


def _cx_texto(b):
    texto = str(b.get("texto") or "").strip()
    if not texto:
        return None, (jsonify({"ok": False, "erro": "escreva o comentário"}), 400)
    if len(texto) > comentarios_extra.TEXTO_MAX:
        return None, (jsonify({"ok": False, "erro": "o comentário passa de 2.000 caracteres"}), 400)
    return texto, None


def _cx_do_autor(id_):
    """O comentário vivo, se a conta da sessão pode mexer nele; senão a resposta de erro."""
    try:
        c = comentarios_extra.estado(_cx_linhas(fresco=True)).get(str(id_ or ""))
    except Exception as e:              # noqa: BLE001
        return None, (jsonify({"ok": False, "erro": "não li o banco: %s" % type(e).__name__}), 502)
    if c is None or not _pode(c["usina"]):
        return None, (jsonify({"ok": False, "erro": "comentário não encontrado"}), 404)
    conta_id, e_grid = _cx_conta()
    if not comentarios_extra.pode_mexer(c, conta_id, e_grid):
        return None, (jsonify({"ok": False, "erro": "Só quem escreveu o comentário pode editar ou excluir."}), 403)
    return c, None


@app.route("/api/t/comentarios_extra", methods=["POST"])
def cx_novo():
    """{usina, texto} → um comentário novo de quem está na sessão. Devolve a lista da usina."""
    b = request.get_json(silent=True) or {}
    usina = str(b.get("usina") or "").strip()
    if not usina:
        return jsonify({"ok": False, "erro": "usina não informada"}), 400
    if usina not in _usinas_do_5080():
        return jsonify({"ok": False, "erro": "usina fora do dashboard"}), 400
    texto, erro = _cx_texto(b)
    if erro:
        return erro
    return _cx_gravar(usina, comentarios_extra.novo_id(), "criou", texto)


@app.route("/api/t/comentarios_extra/<id_>", methods=["POST"])
def cx_editar(id_):
    """{texto} → o texto novo do comentário (só de quem escreveu)."""
    texto, erro = _cx_texto(request.get_json(silent=True) or {})
    if erro:
        return erro
    c, erro = _cx_do_autor(id_)
    if erro:
        return erro
    return _cx_gravar(c["usina"], c["id"], "editou", texto)


@app.route("/api/t/comentarios_extra/<id_>/apagar", methods=["POST"])
def cx_apagar(id_):
    """Tira o comentário da tela (só quem escreveu); a linha da exclusão fica no livro."""
    c, erro = _cx_do_autor(id_)
    if erro:
        return erro
    return _cx_gravar(c["usina"], c["id"], "apagou", "")


@app.route("/api/t/diario")
def diario():
    usina = request.args.get("usina", "Altair")
    ano = int(request.args.get("ano", ANO))
    mes = int(request.args.get("mes", 1))
    recs = [r for r in _daily_records(usina)
            if r["data"].year == ano and r["data"].month == mes]
    recs.sort(key=lambda r: r["data"])

    meta = _meta2026(usina).get(mes, {}) if ano == ANO else {}
    dias_mes = monthrange(ano, mes)[1]
    meta_kwh = meta.get("meta")
    meta_dia = (meta_kwh / dias_mes) if meta_kwh else None

    # de 10/2026 em diante o comentário e a disponibilidade do cliente são só os das OS do Fracttal (_so_os_fracttal):
    # o comentário da equipe e a disponibilidade do BD_Thopen nem saem daqui — a tela monta tudo pelo /api/t/operacao
    so_os = _so_os_fracttal(ano, mes)
    pontos = [{"dia": r["data"].day, "ger": r["ger"], "ipoa": r["ipoa"], "com": None if so_os else r["com"]}
              for r in recs]
    # a linha preta de 10/2026 em diante é o IPOA medido do dia (geracao_possivel.ipoa_do_dia): o da ETM (≥ 0,3) ou o GHI
    # (≥ 1,0). Mês com medição em menos da metade dos dias com geração: a tela diz quantos dias têm medição. Antes de
    # outubro, a irradiação de sempre. A possível do dia saiu do gráfico em 27/10 e da resposta em 05/11/2026
    info = None
    if so_os:
        ghi = _ghi_por_dia(usina)
        per = geracao_possivel.periodo(recs, ghi, meta_kwh, meta.get("metairr"), dias_mes, None)
        for pt, r in zip(pontos, recs):
            med, fonte = geracao_possivel.ipoa_do_dia(r["ipoa"], ghi.get(r["data"]))
            pt.update(ipoa_med=med, fonte_ipoa=fonte)        # a possível do dia saiu (05/11/2026)
        info = {"sem_etm": per["sem_etm"], "motivo": per["motivo"], "dias": per["dias"],
                "dias_medidos": per["dias_medidos"]}
    disp_vals = [] if so_os else [r["disp"] for r in recs if r["disp"] is not None]
    kpis = {
        "acum_prod": sum((r["ger"] or 0) for r in recs),
        "acum_meta": meta_kwh,
        "irr_real": round(sum((r["ipoa"] or 0) for r in recs), 2),
        "irr_meta": meta.get("metairr"),
        "disp": (sum(disp_vals) / len(disp_vals)) if disp_vals else None,
    }
    # Agrupa dias CONSECUTIVOS com o MESMO comentário num intervalo
    # (ex.: "01/05/2026 a 06/05/2026"). Dia sem comentário ou texto diferente quebra a sequência.
    grupos = []
    prev_d = None
    for r in ([] if so_os else recs):
        c, d = r["com"], r["data"]
        if c:
            if (grupos and grupos[-1]["com"] == c and prev_d is not None
                    and (d - prev_d).days == 1 and grupos[-1]["fim"] == prev_d):
                grupos[-1]["fim"] = d
            else:
                grupos.append({"ini": d, "fim": d, "com": c})
        prev_d = d

    def _drange(g):
        a = g["ini"].strftime("%d/%m/%Y")
        b = g["fim"].strftime("%d/%m/%Y")
        return a if a == b else a + " a " + b

    coment = [{"data": _drange(g), "com": g["com"]} for g in grupos]

    out = {"usina": usina, "ano": ano, "mes": mes, "pontos": pontos,
           "meta_dia": meta_dia, "kpis": kpis, "comentarios": coment, "chuva": _chuva_do_mes(usina, recs)}
    if info is not None:
        out["possivel_info"] = info
    return jsonify(out)


def _so_os_fracttal(ano, mes):
    """De 10/2026 em diante o comentário e a disponibilidade do cliente são SÓ os das OS do Fracttal (Levi, 14/10/2026:
    "A partir de outubro quero os comentários 100% OS Fracttal. Comentários e disponibilidade! Antes deixe como
    estava!"). Por quê: o comentário da equipe no BD_Thopen e a disponibilidade do Gerencial são duas contas que não se
    conversam — em 1 a 13/10, em 37 dias de 14 usinas a equipe registrava parada e o Gerencial dizia 100%, e em 90 dias
    o mesmo desligamento saía duas vezes (Ipixuna II 01/10). Antes de outubro, o BD_Thopen como sempre."""
    return (ano, mes) >= operacao_mes.DESDE


def _disp_gerencial(usina, ano, mes):
    """A disponibilidade do mês pelo Gerencial (fração 0–1), a mesma do card do Diário: a média dos dias da
    disponibilidade_dia. None sem o dado (carregando, card desligado, usina fora do Gerencial) — nunca o 0 de
    "não preenchido" do BD_Thopen (a Visão Geral de outubro mostrava a Altair com 0,0%)."""
    dsp = _disp_dias(usina, ano, mes)
    return (sum(dsp.values()) / len(dsp)) / 100.0 if dsp else None


def _pelo_bd(usina, ano, mes, novo=None):
    """A usina que a Ronda COS não cobre segue os comentários do BD_Thopen de 10/2026 em diante (Levi, 30/10/2026).
    No modelo novo as de `disp_comentarios.SEGUEM_O_COS` saem do BD e seguem o COS (25/11/2026; o corte, `_pelo_corte`)."""
    return (usina in disp_comentarios.USINAS and _so_os_fracttal(ano, mes)
            and not disp_comentarios.segue_o_cos(usina, ano, mes, novo))


def _tem_conta_nova(usina, ano, mes, dia):
    """A plataforma tem a conta da usina do `dia` em diante (a disponibilidade_dia)? Sem ela o modelo novo não tem número."""
    dados = _op_dados()
    if not dados:
        return False
    return any(d.day >= dia for d in (operacao_mes.disp_por_dia(dados, usina, ano, mes, **_da_parte(usina)) or {}))


def _modelo_do_mes(usina, ano, mes):
    """(dia do corte, novo): o dia em que o mês passa do modelo antigo ao novo, ou None quando o mês fica num modelo só, e
    o `novo` desse modelo único. Sem a conta nova nos dias do novo (a plataforma ainda não calcula a usina), o mês fica
    inteiro no antigo, também o que seria todo no novo (30/11/2026, a AP. do Taboado até o cadastro do Nexus lhe dar o
    site dela; 02/12/2026, com o mês inteiro dela no novo): número pela metade não vai para a tela."""
    c = disp_comentarios.corte_cos(usina, ano, mes)
    if c is None:
        return None, None
    if not _tem_conta_nova(usina, ano, mes, c):
        return None, False
    return (None, None) if c == 1 else (c, None)


def _junta_no_corte(c, antigo, novo, do_cos=()):
    """Até a véspera do dia `c` o antigo, do dia `c` em diante o novo ({data: ...}). Os dias de `do_cos` (antes de `c`)
    vêm do novo (`_cos_abaixo_do_bd`)."""
    novo = novo or {}
    return {**{d: (novo[d] if d in do_cos and d in novo else v) for d, v in (antigo or {}).items() if d.day < c},
            **{d: v for d, v in novo.items() if d.day >= c}}


# A PARADA DO COS NOS DIAS DO BD (04/12/2026, Levi: "Dashboard: Resolva"). Em 04/12 o COS cadastrou na Ronda COS paradas
# de antes do corte, com a prova da curva SCADA: a Nova Iguaçu desligada 11 h 05 em 03/11 e de 07/11 a 09/11, os
# inversores 1.3 a 1.5 da Segredo em 01/11. Nos dias 1 a 20 o modelo antigo é o BD_Thopen, que dava 100% nesses dias, e a
# parada não contava. Agora, antes do corte, o dia em que a conta pelo COS (a da plataforma, só as normalizações) fica
# abaixo da do BD fica com a do COS: vale o MENOR, nunca a soma (a mesma parada nos dois não conta duas vezes; o dia sem
# parada no COS, 100%, segue o BD). Diferença de arredondamento não troca o dia
COS_ABAIXO_TOL = 0.05


def _cos_abaixo_do_bd(c, antigo, novo):
    """Os dias antes de `c` em que a conta do COS (`novo`, {data: %}) fica abaixo da do BD (`antigo`)."""
    out = set()
    for d, v in (novo or {}).items():
        a = (antigo or {}).get(d)
        try:
            if d.day < c and a is not None and v is not None and float(v) < float(a) - COS_ABAIXO_TOL:
                out.add(d)
        except (TypeError, ValueError):
            continue
    return out


def _pelo_corte(usina, ano, mes, f):
    """f(novo) → {data: %} de um modelo. No mês do corte (30/11/2026, Levi: "do dia 1 ao 20 segue o modelo antigo, do
    dia 21 para frente é o modelo novo") junta os dois pelo dia, com a parada do COS que o BD não tem
    (`_cos_abaixo_do_bd`); fora dele, o modelo do mês."""
    c, novo = _modelo_do_mes(usina, ano, mes)
    if c is None:
        return f(novo)
    antigo, novo = f(False), f(True)
    return _junta_no_corte(c, antigo, novo, _cos_abaixo_do_bd(c, antigo, novo))


def _estrutura_bd(usina):
    """(cabines, inversores) pela aba do BD_Thopen da usina: as colunas "Inversor N.M" (N = a cabine). O de-para simples
    de usina, cabines e inversores das usinas que seguem os comentários (Levi, 30/10/2026: "faça um de-para simples para
    esses que faltam sem especificações de strings só usina, cabines e inversores"; cinco delas nem estão no Registro
    mestre do Nexus). (None, None) sem as colunas."""
    inv = _inv_por_cabine(usina)
    return (len(inv) or None, sum(inv.values()) or None)


def _inv_por_cabine(usina):
    """{cabine: inversores} pelas colunas "Inversor N.M" da aba do BD_Thopen da usina ({} sem elas). A Guatambu: {1: 3,
    2: 5, 3: 5, 4: 13}; a Segredo, 8 em cada uma das 5."""
    key = ("inv_por_cabine", usina)
    if key in _state["df"]:
        return _state["df"][key]
    wb = _wb()
    entry = _state["daily"].get(usina) or _state["daily"].get(_BD_ALIAS.get(usina, ""))
    inv = set()
    if entry and wb is not None:
        hdr, _rows = _cols(_range_rows(wb[entry[0]], entry[1]))
        for h in hdr:
            m = re.match(r"(?i)\s*inversor\s*(\d+)\.(\d+)", str(h or ""))
            if m:
                inv.add((int(m.group(1)), int(m.group(2))))
    out = {}
    for c, _i in inv:
        out[c] = out.get(c, 0) + 1
    out = dict(sorted(out.items()))
    _state["df"][key] = out
    return out


def _ug_cfg(usina, ano, mes):
    """As cabines da usina no mês, ou None (sem separação): {"n", "inv": {ug: inversores} ou None (cabines iguais, a
    média), "pvop": o padrão das partes na PV Operation ou None (o de-para que confere, `pvop_relatorio.partes_por_ug`)}.
    A Segredo pelo `operacao_mes.UGS`, desde novembro/2026; desde dezembro/2026 (Levi, 14/12: "em todas as usinas"),
    toda usina com duas cabines ou mais no BD_Thopen, numeradas de 1 a n."""
    fixa = operacao_mes.UGS.get(usina)
    if fixa:
        return dict(fixa, inv=None) if (ano, mes) >= operacao_mes.UG_DESDE else None
    if (ano, mes) < operacao_mes.UG_TODAS_DESDE:
        return None
    desde = operacao_mes.CABINES_DO_NEXUS.get(usina)
    if desde and (ano, mes) >= desde:
        # as cabines do Nexus (o BD numera de outro jeito, a Fernandópolis); sem o de-para confirmado, sem UG: nunca a
        # cabine errada na tela
        nx = _inv_por_cabine_nexus(usina) if _bd_para_ug(usina) else {}
        return {"n": len(nx), "inv": nx, "pvop": None} if list(nx) == list(range(1, len(nx) + 1)) and nx else None
    inv = _inv_por_cabine(usina)
    if len(inv) < 2:
        # o BD_Thopen com 1 cabine e o cadastro do Nexus com 2 ou mais, com os MESMOS inversores: valem as do Nexus (14/12/2026,
        # a Pacaembu: 1.1 a 1.6 no BD, UG 01 com 2 e UG 02 com 4 no Nexus). O total igual é o que separa a usina inteira da
        # usina que o BD divide em duas abas, uma cabine cada (Aparecida do Taboado 1 e 2, Boa Esperança do Sul 1 e 2,
        # Ipixuna 1 e 2: 14 de 28 inversores, e não 2 cabines cada)
        nx = _inv_por_cabine_nexus(usina)
        if len(nx) >= 2 and all(nx.values()) and sum(nx.values()) == sum(inv.values()):
            inv = nx
    if len(inv) < 2 or list(inv) != list(range(1, len(inv) + 1)):
        return None
    return {"n": len(inv), "inv": inv, "pvop": None}


def _bd_para_ug(usina):
    """{cabine do BD: UG do Nexus} da usina de `operacao_mes.CABINES_DO_NEXUS`, ou None (fora dela, ou o BD e o Nexus
    sem as mesmas contagens de inversores: não se chuta). A cabine com os mesmos inversores fica com o mesmo número; as
    que sobram casam pela quantidade de inversores, que tem de ser única. A Fernandópolis com o BD trocado (8, 8 e 4)
    e o Nexus (8, 4 e 8): {1: 1, 2: 3, 3: 2}; com o BD corrigido, {1: 1, 2: 2, 3: 3}."""
    if usina not in operacao_mes.CABINES_DO_NEXUS:
        return None
    bd, nx = _inv_por_cabine(usina), _inv_por_cabine_nexus(usina)
    if len(nx) < 2 or len(bd) != len(nx) or sorted(bd.values()) != sorted(nx.values()):
        return None
    par = {c: c for c in bd if nx.get(c) == bd[c]}
    livres = [k for k in nx if k not in par.values()]
    for c in [c for c in bd if c not in par]:
        cands = [k for k in livres if nx[k] == bd[c]]
        if len(cands) != 1:
            return None
        par[c] = cands[0]
        livres.remove(cands[0])
    return dict(sorted(par.items()))


def _inv_por_cabine_nexus(usina):
    """{cabine: inversores} pelo cadastro de equipamentos do Nexus (as cabines com potência e não excluídas, numeradas pelo
    fim do nome: "UG 02" = 2; os inversores não excluídos de cada uma), ou {} (fora do de-para, sem cabines ou um nome sem
    número)."""
    dados = fonte_operacao.dados() or {}
    ids = set(operacao_mes.ids_da_usina(dados.get("de_para") or [], usina))
    if not ids:
        return {}
    vivo = lambda l: str(l.get("excluido") or "").strip().lower() != "sim"     # noqa: E731
    out = {}
    for c in dados.get("dim_cabine") or []:
        if (operacao_mes._int(c.get("usina_id")) not in ids or not vivo(c) or str(c.get("nome") or "").upper() == "UFV"
                or c.get("potencia_kwp") in (None, "")):
            continue
        m = re.search(r"(\d+)\s*$", str(c.get("nome") or ""))
        if not m:
            return {}
        cid = operacao_mes._int(c.get("cabine_id"))
        out[int(m.group(1))] = sum(1 for i in dados.get("dim_inversor") or []
                                   if cid is not None and operacao_mes._int(i.get("cabine_id")) == cid and vivo(i))
    return dict(sorted(out.items()))


def _n_cabines(usina):
    """Quantas cabines a usina tem no cadastro de equipamentos do Nexus (as UG com potência), ou None (a usina fora do
    de-para ou sem cabines no cadastro: o desligamento de cabine conta a usina inteira)."""
    dados = fonte_operacao.dados() or {}
    ids = set(operacao_mes.ids_da_usina(dados.get("de_para") or [], usina))
    n = sum(1 for c in dados.get("dim_cabine") or [] if operacao_mes._int(c.get("usina_id")) in ids
            and str(c.get("excluido") or "").strip().lower() != "sim" and str(c.get("nome") or "").upper() != "UFV"
            and c.get("potencia_kwp") not in (None, ""))
    return n or None


def _bd_do_mes(usina, ano, mes):
    """(registros, até): os comentários do BD_Thopen que a conta do mês lê, até o último dia fechado (ontem no mês
    corrente). O mês anterior entra na leitura: o desligamento de 30/09 que segue em outubro."""
    ultimo = dt.date(ano, mes, monthrange(ano, mes)[1])
    ate = min(ultimo, dt.date.today() - dt.timedelta(days=1))
    ini = dt.date(ano, mes, 1) - dt.timedelta(days=31)
    return [r for r in _daily_records(usina) if ini <= r["data"] <= ultimo], ate


def _disp_bd(usina, ano, mes):
    """({dia: disp %}, {dia: [linhas]}) pelos comentários do BD_Thopen (disp_comentarios), dos dias fechados."""
    regs, ate = _bd_do_mes(usina, ano, mes)
    # o de-para é a aba do BD (as colunas "Inversor N.M"); sem ela, as cabines do cadastro do Nexus
    n_cab, n_inv = _estrutura_bd(usina)
    return disp_comentarios.por_dia(regs, ano, mes, ate, n_cab or _n_cabines(usina), n_inv)


def _disp_dias(usina, ano, mes):
    """{data: disponibilidade %} das OS do Fracttal (a disponibilidade_dia da plataforma), ou None sem o dado
    (carregando, desligado, usina fora do Gerencial): a Visão Geral fica sem o expurgo, nunca com um 0. A usina que a
    Ronda COS não cobre, pelos comentários do BD_Thopen (30/10/2026). A usina com exceção no mês, o número da exceção
    (06/11/2026, disp_excecao): vence as duas contas."""
    if os.environ.get("THOPEN_OPERACAO", "1").strip() == "0":
        return None
    fx = _disp_fechamento(usina, ano, mes)
    if fx is not None:                 # o mês fechado (13/11/2026): o número gravado, e nada mais
        return fx or None
    exc = _disp_excecao(usina, ano, mes)
    if exc:
        return exc
    return _pelo_corte(usina, ano, mes, lambda novo: _disp_dias_modelo(usina, ano, mes, novo)) or None


def _disp_dias_modelo(usina, ano, mes, novo=None):
    if _pelo_bd(usina, ano, mes, novo):
        return _disp_bd(usina, ano, mes)[0] or None
    dados = _op_dados()
    if not dados:
        return None
    # a usina sem nenhuma conta pelas OS no mês segue o Disp do Histórico Carteira (12/11/2026, _disp_hist_carteira)
    return (operacao_mes.disp_por_dia(dados, usina, ano, mes, **_da_parte(usina))
            or _disp_hist_carteira(usina, ano, mes) or None)


def _com_hist_carteira(usina, ano, mes):
    """{data: [linhas]} da coluna Comentário da aba "Histórico Carteira", dos dias fechados (Levi, 12/11/2026: "subiu
    mas sem os comentários de desligamentos... essas usinas que só tem no histórico puxa tudo de lá"). Vai ao card como
    o comentário do BD (`fonte_disp` "bd_comentarios": o dia com comentário aparece mesmo em 100%)."""
    recs = _sheet_records().get(_NOME_CANON.get(usina, usina)) or {}
    ate = dt.date.today() - dt.timedelta(days=1)
    out = {}
    for d, e in recs.items():
        if (d.year, d.month) != (ano, mes) or d > ate:
            continue
        linhas = [x.strip() for x in str(e.get("com") or "").splitlines() if x.strip()]
        if linhas:
            out[d] = linhas
    return out


def _disp_hist_carteira(usina, ano, mes):
    """{data: disp %} da coluna Disp da aba "Histórico Carteira" do BD_Thopen (Copel, Matrix, Caroá, Piancó), dos dias
    fechados. Só para a usina que não tem conta pelas OS nem pelas normalizações do COS no mês (Levi, 12/11/2026: a
    equipe "adicionou disponibilidade de Caroá na parte de histórico de carteira e não está subindo"; a Caroá não tem a
    disponibilidade da plataforma, e de 10/2026 em diante o dashboard só lia a conta das OS: o card e a Visão Geral
    ficavam vazios). O Disp vem em fração (1 = 100%); célula vazia não entra. Não vale para as abas diárias: lá a coluna
    de disponibilidade vem 0 quando não foi preenchida (a Altair de outubro saía com 0,0%)."""
    recs = _sheet_records().get(_NOME_CANON.get(usina, usina)) or {}
    ate = dt.date.today() - dt.timedelta(days=1)
    out = {}
    for d, e in recs.items():
        v = _num(e.get("disp"))
        if v is None or (d.year, d.month) != (ano, mes) or d > ate:
            continue
        out[d] = v * 100.0 if v <= 1.0 else v
    return out


def _disp_fechamento(usina, ano, mes):
    """{data: disp %} do mês FECHADO ({} quando a usina não tem número nele), ou None com o mês aberto (13/11/2026,
    disp_fechamento: o cliente validou outubro num dia e no outro os números tinham mudado). Vence todas as contas."""
    if not _so_os_fracttal(ano, mes):
        return None
    return disp_fechamento.por_dia(usina, ano, mes)


def _disp_grid(usina, ano, mes):
    """{data: disp %} pela conta da Grid (16/11/2026, a coluna "Disponibilidade Grid" da janela): a de `_disp_dias` sem o
    mês fechado e sem a exceção — os comentários do BD (as usinas fora da Ronda COS), as ocorrências do COS de 07h30 a
    17h30 ou o Disp do Histórico Carteira. No mês do corte, os dois modelos juntos pelo dia (`_pelo_corte`)."""
    return _pelo_corte(usina, ano, mes, lambda novo: _disp_grid_modelo(usina, ano, mes, novo)) or {}


def _disp_grid_modelo(usina, ano, mes, novo=None):
    if _pelo_bd(usina, ano, mes, novo):
        return _disp_bd(usina, ano, mes)[0] or {}
    dados = _op_dados()
    if not dados:
        return {}
    return (operacao_mes.disp_por_dia(dados, usina, ano, mes, **_da_parte(usina))
            or _disp_hist_carteira(usina, ano, mes) or {})


def _com_bd_mes(usina, ano, mes):
    """{data: [linhas]} do comentário do BD_Thopen de cada dia do mês (a aba diária; sem ela, o Histórico Carteira): o
    "Comentário Thopen" da janela da disponibilidade (16/11/2026)."""
    out = {}
    for r in _daily_records(usina):
        if (r["data"].year, r["data"].month) == (ano, mes):
            linhas = [x.strip() for x in str(r.get("com") or "").splitlines() if x.strip()]
            if linhas:
                out[r["data"]] = linhas
    for d, v in _com_hist_carteira(usina, ano, mes).items():
        out.setdefault(d, v)
    return out


def _usinas_do_5080(ano=None, mes=None):
    """As usinas das carteiras; com o mês, só as que estavam na operação nele (o fechamento: a que saiu não fecha)."""
    return sorted({u for us in CARTEIRAS.values() for u in us if ano is None or _na_operacao(u, ano, mes)})


def fechar_mes(ano, mes, origem, agora=None):
    """Fecha o mês com o número que o dashboard mostra agora (`_disp_dias` de cada usina das carteiras). Recusa sem a
    disponibilidade da plataforma carregada: número pela metade não fecha mês. → (linhas na aba depois, linhas do mês)."""
    if not _op_dados():
        raise livro_banco.GravacaoErro("a disponibilidade da plataforma ainda não carregou: o mês fica aberto")
    _wb()
    disp_fechamento.invalidar()
    if disp_fechamento.chave(ano, mes) in disp_fechamento.fechados():
        raise livro_banco.GravacaoErro("%s já está fechado" % disp_fechamento.chave(ano, mes))
    linhas = disp_fechamento.linhas_do_mes(ano, mes, _usinas_do_5080(ano, mes), _disp_dias,
                                           agora or dt.datetime.now().astimezone(), origem)
    return disp_fechamento.fechar(ano, mes, linhas, fonte_api._token()), linhas


_FECHAMENTO = {"iniciado": False}
_FECHAMENTO_TRAVA = threading.Lock()
FECHAMENTO_CONFERE_S = 3600


def _fechamento_laco():
    """De hora em hora: o mês que passou do dia 10 do mês seguinte e segue aberto fecha (Levi, 13/11/2026). A falha
    (o banco fora, a plataforma sem carregar) só adia para a hora seguinte."""
    import time as _t
    while True:
        try:
            for a, m in disp_fechamento.a_fechar(dt.date.today()):
                n, linhas = fechar_mes(a, m, "fechamento automático do dia %d" % disp_fechamento.DIA_DO_FECHAMENTO)
                print("[fechamento] %04d-%02d fechado: %d linhas (%d na aba)" % (a, m, len(linhas), n), flush=True)
        except Exception as e:       # noqa: BLE001
            print("[fechamento] fica para a próxima hora:", type(e).__name__, str(e)[:160], flush=True)
        _t.sleep(FECHAMENTO_CONFERE_S)


@app.before_request
def _fechamento_automatico():
    """Liga o laço do fechamento na 1ª requisição do processo (THOPEN_FECHAMENTO=0 desliga; os testes rodam assim)."""
    if _FECHAMENTO["iniciado"] or not disp_fechamento.ligado():
        return None
    with _FECHAMENTO_TRAVA:
        if not _FECHAMENTO["iniciado"]:
            _FECHAMENTO["iniciado"] = True
            threading.Thread(target=_fechamento_laco, name="thopen_fechamento", daemon=True).start()
    return None


def _disp_excecao(usina, ano, mes):
    """{data: disp %} por exceção (Levi, 06/11/2026: "pegue a disponibilidade dessas UFVs e coloque como
    disponibilidade de outubro segundo a lista, será uma exceção para outubro!"), ou None. Só de 10/2026 em diante, que
    é onde a conta das OS vale; os dias fechados (até ontem no mês corrente), como as outras contas."""
    if not _so_os_fracttal(ano, mes):
        return None
    exc = disp_excecao.por_dia(usina, ano, mes)
    if not exc:
        return None
    ate = dt.date.today() - dt.timedelta(days=1)
    return {d: v for d, v in exc.items() if d <= ate} or None


def _da_parte(usina):
    """{"pot_kwp": a potência da usina no registro do 5080} só para a PARTE de uma usina do Gerencial (a Ouro Branco IV,
    operacao_mes.PARTES, 04/11/2026: o inversor dela pesa sobre a potência dela); as outras seguem como sempre."""
    if not operacao_mes.parte(usina):
        return {}
    return {"pot_kwp": ((_registro().get(usina) or {}).get("pot_mwp") or 0) * 1000 or None}


def _resumo_usina(usina, ano, mes, ate=None):
    """Linha do resumo (Visão Geral) de uma usina num mês — espelha as medidas DAX:
    Produzida/Meta/Irradiação/Disp do mês + FC = Produzida / (Pot_kWp × 24 × dias). De 10/2026 em diante a Disp é a do
    Gerencial (OS do Fracttal, `_so_os_fracttal`)."""
    recs = [r for r in _daily_records(usina) if r["data"].year == ano and r["data"].month == mes]
    gers = [r["ger"] for r in recs if r["ger"] is not None]
    ipoas = [r["ipoa"] for r in recs if r["ipoa"] is not None]
    disps = [r["disp"] for r in recs if r["disp"] is not None]
    produzida = sum(gers) if gers else None
    irr_med = sum(ipoas) if ipoas else None
    disp = _disp_gerencial(usina, ano, mes) if _so_os_fracttal(ano, mes) else (
        (sum(disps) / len(disps)) if disps else None)
    mt = _meta2026(usina).get(mes, {}) if ano == ANO else {}
    meta, irr_esp = mt.get("meta"), mt.get("metairr")
    pot_kwp = (_registro().get(usina, {}).get("pot_mwp") or 0) * 1000 or None
    today = dt.date.today()
    dias = today.day if (ano == today.year and mes == today.month) else monthrange(ano, mes)[1]
    fc = (produzida / (pot_kwp * 24 * dias)) if (produzida is not None and pot_kwp) else None
    dif_prod = ((produzida - meta) / meta) if (produzida is not None and meta) else None
    dif_irr = ((irr_med - irr_esp) / irr_esp) if (irr_med and irr_esp) else None
    linha = {"usina": usina, "pot_kwp": pot_kwp, "meta": meta, "produzida": produzida,
             "dif_prod": dif_prod, "irr_esp": irr_esp, "irr_med": irr_med, "dif_irr": dif_irr,
             "disp": disp, "fc": fc}
    if _so_os_fracttal(ano, mes):
        linha.update(_resumo_possivel(usina, ano, mes, recs, produzida, meta, irr_esp, ate))
    linha["pr"] = _pr(linha, produzida, irr_med, pot_kwp, _so_os_fracttal(ano, mes))
    return linha


def _pr(linha, produzida, irr_med, pot_kwp, so_os):
    """O PR da Visão Geral (Levi, 11/11/2026: "Em visão geral antes de Disponibilidade Irradiação (%) quero o cálculo do
    PR"): energia ÷ (potência × irradiação medida). De 10/2026 em diante só dos dias com geração E irradiação medida (a
    régua do IPOA da geração possível); a usina "sem ETM" fica sem PR (a irradiação dela não sustenta a conta). Antes de
    outubro, a produzida e a irradiação do mês do BD_Thopen, como as outras colunas."""
    if so_os:
        if linha.get("sem_etm") or not pot_kwp or not linha.get("pr_ipoa"):
            return None
        return linha["pr_real"] / (pot_kwp * linha["pr_ipoa"])
    return (produzida / (pot_kwp * irr_med)) if (produzida is not None and pot_kwp and irr_med) else None


def _resumo_possivel(usina, ano, mes, recs, produzida, meta_mes, metairr_mes, ate=None):
    """De 10/2026 em diante a Visão Geral pela regra da geração possível (Levi, 20/10/2026; geracao_possivel.py): a meta
    e a irradiação esperada dos dias do período, do dia 1 ao último coletado da carteira (no meio do mês a meta do mês
    inteiro punha toda usina "abaixo"; desde 06/11/2026 o dia sem dado da usina não tira meta), a medida ajustada, a possível pelo IPOA e com o expurgo das OS. Meta, Irradiação Esperada e Medida
    mudam de significado em vez de ganhar colunas: a tabela vai para a folha A4."""
    p = geracao_possivel.periodo(recs, _ghi_por_dia(usina), meta_mes, metairr_mes, monthrange(ano, mes)[1],
                                 _disp_dias(usina, ano, mes), ate=ate)
    # a possível fica aqui só para o Total do portfólio (`portfolio` escolhe por ela as usinas com ETM); a rota a tira
    # antes de responder (`_sem_possivel`, 05/11/2026)
    return {"meta": p["meta"], "irr_esp": p["meta_ipoa"], "irr_med": p["ipoa_ajustado"], "dif_irr": p["dif_ipoa"],
            "dif_prod": ((produzida - p["meta"]) / p["meta"]) if (produzida is not None and p["meta"]) else None,
            "real": p["real"], "meta_ipoa": p["meta_ipoa"], "ipoa_ajustado": p["ipoa_ajustado"],
            "possivel": p["possivel"], "dif_possivel": p["dif_possivel"], "possivel_exp": p["possivel_exp"],
            "dif_possivel_exp": p["dif_possivel_exp"], "sem_etm": p["sem_etm"], "motivo": p["motivo"],
            "cobertura": p["cobertura"], "dias": p["dias"], "dias_medidos": p["dias_medidos"],
            "furos": [d.strftime("%d/%m") for d in p["furos"]], "pr_real": p["real_medido"], "pr_ipoa": p["ipoa_medido"]}


# a geração possível saiu da Visão Geral (Levi, 05/11/2026: "plataforma Thopen ainda tem os dados de geração possível,
# dif possível, possível com expurgo. Lembra de tirar"): a rota não manda os números, nem nas linhas nem no Total
TOTAL_SEM_POSSIVEL = ("possivel", "dif_possivel", "possivel_exp", "dif_possivel_exp", "real_etm", "real_exp",
                      "pr_real", "pr_ipoa")   # as duas do PR ficam por dentro (o PR vai pronto, 11/11/2026)


def _sem_possivel(d):
    return {k: v for k, v in d.items() if k not in TOTAL_SEM_POSSIVEL}


def _ultimo_coletado(usinas, ano, mes):
    """O último dia do mês que a carteira já coletou: o mais recente em que pelo menos METADE das usinas com dado no mês
    tem geração (None sem nenhum). Não o de qualquer usina: em 20/10/2026 uma usina da Thopen já tinha 19/10 e as outras
    58 paravam em 18/10 — com o máximo, as 58 saíam com "1 dia sem dado"."""
    por_usina = [{r["data"] for r in _daily_records(u)
                  if r["data"].year == ano and r["data"].month == mes and (r["ger"] or 0) > 0} for u in usinas]
    por_usina = [s for s in por_usina if s]
    for d in sorted(set().union(*por_usina), reverse=True) if por_usina else []:
        if 2 * sum(d in s for s in por_usina) >= len(por_usina):
            return d
    return None


@app.route("/api/t/geral")
def geral():
    """Resumo (Visão Geral) de uma CARTEIRA num mês de referência: 1 linha por usina em operação,
    + a data de corte (p/ a capa). Espelha o relatório 'Performance UFVs - Geração'."""
    carteira = request.args.get("carteira", "Thopen")
    ano = int(request.args.get("ano", ANO))
    mes = int(request.args.get("mes", dt.date.today().month))
    _wb()
    disponiveis = {_NOME_CANON.get(u, u) for u in
                   (set(_state["daily"].keys()) | set(_polaris_records().keys())
                    | set(_sheet_records().keys()))} - FORA_DO_RELATORIO
    linhas, fora = [], []
    # o Portfólio (11/11/2026) junta as carteiras na ordem delas; cada linha diz a sua carteira (a tela agrupa)
    for cart in _carteiras_do_pedido(carteira):
        nomes = sorted({u for u in CARTEIRAS.get(cart, []) if u in disponiveis and u not in EXCLUIR_GERAL
                        and _na_operacao(u, ano, mes)})
        # o último dia coletado da carteira: até ele, o dia sem dado de uma usina é furo (a coleta parada aparece)
        ate = _ultimo_coletado(nomes, ano, mes) if _so_os_fracttal(ano, mes) else None
        linhas += [dict(r, carteira=cart) for r in (_resumo_usina(u, ano, mes, ate) for u in nomes)
                   if r["produzida"] is not None]
        # Usinas da carteira que aparecem ABAIXO do Total (não entram no cálculo). Ex.: Piancó.
        fora_nomes = sorted({u for u in CARTEIRAS.get(cart, []) if u in disponiveis and u in EXCLUIR_GERAL
                             and _na_operacao(u, ano, mes)})
        fora += [dict(r, carteira=cart) for r in (_resumo_usina(u, ano, mes, ate) for u in fora_nomes)
                 if r["produzida"] is not None]
    today = dt.date.today()
    corte = (today if (ano == today.year and mes == today.month)
             else dt.date(ano, mes, monthrange(ano, mes)[1]))
    nome_carteira = PORTFOLIO if carteira == PORTFOLIO else next((c for c in CARTEIRA_ORDEM if c == carteira), carteira)
    out = {"carteira": nome_carteira, "ano": ano, "mes": mes,
           "corte": corte.strftime("%d/%m/%Y"), "linhas": linhas, "fora": fora,
           "apuracao": disp_fechamento.situacao(ano, mes)}
    if _so_os_fracttal(ano, mes):
        # a linha Total pelo portfólio (regra 6 do Levi, 20/10/2026): a possível só das usinas com ETM contra o real
        # delas, a meta só das usinas com meta, o IPOA ponderado pela potência; a Disponibilidade, a média simples de
        # sempre (até 20/10 o Total era somado no navegador)
        dv = [r["disp"] for r in linhas if r.get("disp") is not None]
        # o PR do Total: a geração dos dias medidos sobre a potência × o IPOA medido, das usinas com PR (11/11/2026)
        cpr = [r for r in linhas if r.get("pr") is not None]
        den = sum(r["pot_kwp"] * r["pr_ipoa"] for r in cpr)
        out.update(regra="possivel", total=dict(_sem_possivel(geracao_possivel.portfolio(linhas)),
                                                disp=(sum(dv) / len(dv)) if dv else None,
                                                pr=(sum(r["pr_real"] for r in cpr) / den) if den else None),
                   linhas=[_sem_possivel(r) for r in linhas], fora=[_sem_possivel(r) for r in fora])
    return jsonify(out)


def _registros(carteira, ano, mes):
    """A aba Registros (Levi, 23/10/2026: drill-down carteira → usinas → dias; "Geração e irradiação continua sendo da
    BD_Thopen, disponibilidade vai ser da forma nova!"): cada usina da carteira com o mês dia a dia. A geração e o IPOA
    do BD_Thopen; a disponibilidade de 10/2026 em diante a das OS do Fracttal (a mesma do card do Diário e da Visão
    Geral, `_disp_dias`, em fração como a do BD), antes a do BD_Thopen. Dia sem nenhum dos três fica fora; usina sem dia
    no mês também. As usinas fora do cálculo da Visão Geral (Piancó) entram: aqui é o registro, não o resumo."""
    _wb()
    disponiveis = {_NOME_CANON.get(u, u) for u in
                   (set(_state["daily"].keys()) | set(_polaris_records().keys())
                    | set(_sheet_records().keys()))} - FORA_DO_RELATORIO
    so_os, hoje = _so_os_fracttal(ano, mes), dt.date.today()
    usinas = []
    for u in [x for c in _carteiras_do_pedido(carteira) for x in sorted(set(CARTEIRAS.get(c, [])))
              if x in disponiveis and _na_operacao(x, ano, mes)]:
        recs = {r["data"]: r for r in _daily_records(u) if (r["data"].year, r["data"].month) == (ano, mes)}
        dsp = (_disp_dias(u, ano, mes) or {}) if so_os else {}
        # o BD nasce com o mês pré-criado: o dia ainda não coletado vem com geração 0 e nada mais (em 23/10/2026 a
        # Altair tinha 22 e 23/10 assim, com 22/10 já a 100% nas OS). Depois do último dia coletado, esse 0 é "sem
        # dado" (—), não geração zero; no meio do mês, o 0 é o que a usina gerou
        coletados = [d for d, r in recs.items() if (r.get("ger") or 0) > 0 or r.get("ipoa") is not None]
        ultimo = max(coletados) if coletados else None
        dias = []
        for d in sorted(set(recs) | {x for x in dsp if x <= hoje}):
            r = recs.get(d) or {}
            ger = None if (not r.get("ger") and r.get("ipoa") is None and (ultimo is None or d > ultimo)) else r.get("ger")
            disp = (dsp[d] / 100.0 if dsp.get(d) is not None else None) if so_os else r.get("disp")
            if ger is None and r.get("ipoa") is None and disp is None:
                continue
            dias.append({"data": d.isoformat(), "ger": ger, "ipoa": r.get("ipoa"), "disp": disp})
        if not dias:
            continue
        soma = lambda k: (sum(x[k] for x in dias if x[k] is not None)                 # noqa: E731
                          if any(x[k] is not None for x in dias) else None)
        dv = [x["disp"] for x in dias if x["disp"] is not None]
        item = {"usina": u, "ger": soma("ger"), "ipoa": soma("ipoa"), "disp": (sum(dv) / len(dv)) if dv else None,
                "dias": dias}
        ugs = _ugs_do_registro(u, ano, mes, dias) if so_os else None
        if ugs:
            item["ugs"] = ugs
        usinas.append(item)
    carregando = so_os and (os.environ.get("THOPEN_OPERACAO", "1").strip() == "0" or not fonte_operacao.dados())
    return {"carteira": carteira, "ano": ano, "mes": mes, "fonte_disp": "os" if so_os else "bd",
            "disp_carregando": bool(carregando), "usinas": usinas}


def _ger_por_ug(usina):
    """{data: {ug: kWh}} das colunas "SKID N (kWh)" da aba da usina no BD_Thopen (a Segredo tem SKID 1 a 5, as UGs da
    PV Operation "Segredo 1.1" a "1.5"), ou {} sem elas. A usina de `operacao_mes.CABINES_DO_NEXUS`, do mês dela em
    diante: o SKID N do BD vai para a UG certa (`_bd_para_ug`; sem o de-para confirmado, o dia fica sem geração por UG).
    A troca é feita a cada leitura, fora do cache: o cadastro do Nexus pode chegar depois do BD."""
    bruto = _ger_por_ug_bd(usina)
    desde = operacao_mes.CABINES_DO_NEXUS.get(usina)
    if not desde:
        return bruto
    par, ini = _bd_para_ug(usina), dt.date(desde[0], desde[1], 1)
    return {d: (v if d < ini else dict(sorted((par[k], x) for k, x in v.items() if k in par)) if par else {})
            for d, v in bruto.items()}


def _ger_por_ug_bd(usina):
    """{data: {cabine do BD: kWh}}, como as colunas "SKID N (kWh)" estão na aba."""
    key = ("ger_ug", usina)
    if key in _state["df"]:
        return _state["df"][key]
    wb = _wb()
    entry = _state["daily"].get(usina) or _state["daily"].get(_BD_ALIAS.get(usina, ""))
    out = {}
    if entry and wb is not None:
        hdr, rows = _cols(_range_rows(wb[entry[0]], entry[1]))
        iD = _ci(hdr, "data")
        cols = {}
        for i, h in enumerate(hdr):
            m = re.match(r"(?i)\s*(?:skid|cabine|ug)\s*0*(\d+)\s*\(kwh\)", str(h or ""))
            if m:
                cols[int(m.group(1))] = i
        for r in (rows if iD is not None and cols else []):
            d = r[iD]
            if isinstance(d, (dt.datetime, dt.date)):
                out[d.date() if isinstance(d, dt.datetime) else d] = {k: _num(r[i]) for k, i in cols.items()}
    _state["df"][key] = out
    return out


def _ugs_do_registro(usina, ano, mes, dias):
    """A cabine na aba Registros (Levi, 09/12/2026: "na parte de registro de disponibilidade dê para selecionar a
    cabine"): [{"ug", "ger", "disp", "thopen", "dias": [{"data", "ger", "ipoa", "disp", "thopen"}]}] da usina de
    `_ug_cfg`, ou None. Os dias são os da usina (`dias`); a geração é a do SKID no BD_Thopen (None no dia ainda
    não coletado, como a da usina), a irradiação a da usina, a disponibilidade a da linha das UGs (`_ugs`: a Grid, a
    mesma régua da usina, e a Thopen, a PV Operation), em fração como a da usina."""
    cfg = _ug_cfg(usina, ano, mes)
    if not cfg:
        return None
    u, ger = _ugs(usina, ano, mes) or {}, _ger_por_ug(usina)
    if not u and not ger:
        return None
    fr = lambda v: None if v is None else v / 100.0      # noqa: E731
    por, med = u.get("dias") or {}, {x["ug"]: x for x in u.get("ugs") or []}
    out = []
    for k in range(1, cfg["n"] + 1):
        ds = []
        for x in dias:
            d = dt.date.fromisoformat(x["data"])
            c = (por.get(d.day) or {}).get(k) or {}
            ds.append({"data": x["data"], "ger": (ger.get(d) or {}).get(k) if x["ger"] is not None else None,
                       "ipoa": x["ipoa"], "disp": fr(c.get("grid")), "thopen": fr(c.get("thopen"))})
        gs = [x["ger"] for x in ds if x["ger"] is not None]
        out.append({"ug": k, "ger": sum(gs) if gs else None, "disp": fr((med.get(k) or {}).get("grid")),
                    "thopen": fr((med.get(k) or {}).get("thopen")), "dias": ds})
    return out


def _carteira_ano_mes():
    """(carteira, ano, mes, None) ou (..., resposta 400)."""
    carteira = request.args.get("carteira", "")
    try:
        ano, mes = int(request.args.get("ano", "")), int(request.args.get("mes", ""))
    except ValueError:
        ano = mes = 0
    if (carteira not in CARTEIRAS and carteira != PORTFOLIO) or not 1 <= mes <= 12 or not 2000 <= ano <= 2100:
        return None, None, None, (jsonify({"ok": False, "erro": "carteira, ano ou mês inválido"}), 400)
    return carteira, ano, mes, None


@app.route("/api/t/registros")
def registros():
    carteira, ano, mes, erro = _carteira_ano_mes()
    return erro or jsonify(_registros(carteira, ano, mes))


@app.route("/api/t/registros.xlsx")
def registros_xlsx():
    """O Exportar da aba Registros: só Usina, Data, Geração, Irradiação e Disponibilidade, a carteira no mês (Levi,
    23/10/2026). A disponibilidade vai como fração com formato de %: soma e média funcionam no Excel."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    carteira, ano, mes, erro = _carteira_ano_mes()
    if erro:
        return erro
    d = _registros(carteira, ano, mes)
    wb = Workbook()
    ws = wb.active
    ws.title = "Registros"
    ws.append(["Usina", "Data", "Geração (kWh)", "Irradiação (kWh/m²)", "Disponibilidade (%)"])
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F2E6E")
    for u in d["usinas"]:
        for x in u["dias"]:
            ws.append([u["usina"], dt.date.fromisoformat(x["data"]), x["ger"], x["ipoa"], x["disp"]])
    for linha in ws.iter_rows(min_row=2):
        linha[1].number_format, linha[2].number_format = "dd/mm/yyyy", "#,##0.00"
        linha[3].number_format, linha[4].number_format = "0.00", "0.00%"
    for col, larg in zip("ABCDE", (28, 12, 16, 20, 20)):
        ws.column_dimensions[col].width = larg
    ws.freeze_panes, ws.auto_filter.ref = "A2", ws.dimensions
    # a cabine (09/12/2026): a usina com UGs ganha a aba "Por UG", cada UG dia a dia, a Grid e a Thopen
    com_ug = [u for u in d["usinas"] if u.get("ugs")]
    if com_ug:
        wu = wb.create_sheet("Por UG")
        wu.append(["Usina", "UG", "Data", "Geração (kWh)", "Irradiação (kWh/m²)", "Disponibilidade Grid (%)",
                   "Disponibilidade Thopen (%)"])
        for c in wu[1]:
            c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F2E6E")
        for u in com_ug:
            for g in u["ugs"]:
                for x in g["dias"]:
                    wu.append([u["usina"], "UG %d" % g["ug"], dt.date.fromisoformat(x["data"]), x["ger"], x["ipoa"],
                               x["disp"], x["thopen"]])
        for linha in wu.iter_rows(min_row=2):
            linha[2].number_format, linha[3].number_format, linha[4].number_format = "dd/mm/yyyy", "#,##0.00", "0.00"
            linha[5].number_format = linha[6].number_format = "0.00%"
        for col, larg in zip("ABCDEFG", (28, 8, 12, 16, 20, 22, 24)):
            wu.column_dimensions[col].width = larg
        wu.freeze_panes, wu.auto_filter.ref = "A2", wu.dimensions
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    nome = "Registros_%s_%d-%02d.xlsx" % (re.sub(r"[^A-Za-z0-9]+", "_", carteira), ano, mes)
    return send_file(buf, as_attachment=True, download_name=nome,
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def _segunda_da_semana(semana):
    """A segunda-feira da semana ISO "2026-W43"; None sem ela ou com texto que não é semana."""
    try:
        a, w = str(semana or "").upper().split("-W")
        return dt.date.fromisocalendar(int(a), int(w), 1)
    except ValueError:
        return None


@app.route("/api/t/zeladoria")
def api_zeladoria():
    """A aba Zeladoria (Levi, 26/10/2026: "agora faz a mesma tela no dashboard do cliente"): a visão que o Nexus publica
    (usina × semana; zeladoria_cliente) para as usinas da carteira que a conta vê, na semana escolhida (?semana=2026-W43;
    sem ela, a mais nova). O nome da usina no 5080 sai do de-para do sistema do 5080 pelo usina_id do Nexus."""
    carteira = request.args.get("carteira", "")
    if carteira not in CARTEIRAS and carteira != PORTFOLIO:
        return jsonify({"ok": False, "erro": "carteira inválida"}), 400
    vazio = {"disponivel": False, "carteira": carteira}
    if not fonte_zeladoria.ligada():
        return jsonify(dict(vazio, motivo="desligado"))
    d, op = fonte_zeladoria.dados(), fonte_operacao.dados()
    if d is None or op is None:
        return jsonify(dict(vazio, motivo="carregando"))
    carts = set(_carteiras_do_pedido(carteira))
    semana = (request.args.get("semana") or "").strip() or None
    ref = _segunda_da_semana(semana) or dt.date.today()      # a usina que saiu some da semana do mês da saída em diante
    usinas = [u for u in _usinas_disponiveis() if _CARTEIRA_DE.get(u) in carts and _pode(u)
              and _na_operacao(u, ref.year, ref.month)]
    atu = zeladoria_cliente.ultima_atualizacao(d) or {}
    r = zeladoria_cliente.montar(d.get("linhas"), zeladoria_cliente.nomes_por_id(op.get("de_para")), usinas,
                                 semana=semana,
                                 semana_corrente=str(atu.get("semana_corrente") or "").strip() or None)
    r.update(disponivel=True, motivo=None, carteira=carteira,
             atualizado_em=str(atu.get("atualizado_em") or "")[:16] or None)
    return jsonify(r)


@app.route("/api/t/fonte")
def fonte():
    """Saúde da fonte de dados — de onde veio o que está na tela e há quanto tempo.

    Existe para o servidor de produção, que não tem arquivo nenhum para inspecionar: sem isto,
    descobrir se o dashboard está servindo o banco ou um cache velho exigiria ler log. Serve
    também de healthcheck: `origem == "api"` e `idade < ttl` é o estado saudável."""
    _wb()
    e = fonte_api.estado() if fonte_api is not None else {}
    return jsonify({
        "fonte": _state.get("path"),          # sempre "api": não há outra fonte
        "origem": e.get("origem"),            # "api" | "cache" (disco) | None
        "carregado_em": (dt.datetime.fromtimestamp(e["carregado_em"]).strftime("%d/%m/%Y %H:%M:%S")
                         if e.get("carregado_em") else None),
        "idade_s": round(e["idade"]) if e.get("idade") is not None else None,
        "ttl_s": e.get("ttl"), "abas": e.get("abas"),
        "erro_ultima_tentativa": e.get("erro"),
        "cache_em_disco": e.get("cache"), "base": e.get("base"),
        "usinas": len(_state.get("daily") or {}),
    })


def _trips_da_tela(dados, usina, ano, mes):
    """({nº da OS: trip}, buscando?) das OS da usina no mês. A rota nunca espera o Fracttal: o que falta vai para a linha
    em segundo plano (trip_os) e a tela relê enquanto `buscando`."""
    if not dados or not trip_os.ligado() or (ano, mes) < operacao_mes.DESDE:
        return {}, False
    achou, falta = trip_os.guardados(operacao_mes.os_desligamento_do_mes(dados, usina, ano, mes))
    return achou, trip_os.em_segundo_plano(falta) if falta else False


@app.route("/api/t/reload")
def reload_bd():
    """Força reler a fonte (limpa o cache) — usado pelo botão Atualizar. Com ?usina=&ano=&mes= (a usina na tela), busca
    de novo no Fracttal o trip das OS dela no mês (Levi, 23/10/2026: "GOSTARIA QUE O BOTÃO ATUALIZAR PUXASSE
    DIRETAMENTE"); o que não couber em trip_os.LIMITE_ATUALIZAR segue em segundo plano."""
    if fonte_api is not None:
        fonte_api.invalidar()      # derruba o TTL: o botão tem de buscar o banco AGORA
    disp_excecao.invalidar()
    with _lock:
        _state["wb"] = None
        _state["mtime"] = None
        _state["df"] = {}
        _state["polaris"] = None   # força reler os registros da Polaris também
        _state["sheets"] = None    # e as planilhas externas (Matrix, Copel)
    _wb()  # recarrega agora (chamado FORA do lock — _wb() readquire o lock)
    usina = (request.args.get("usina") or "").strip()
    try:
        ano, mes = int(request.args.get("ano", 0)), int(request.args.get("mes", 0))
    except ValueError:
        ano = mes = 0
    if usina and 1 <= mes <= 12 and trip_os.ligado() and (ano, mes) >= operacao_mes.DESDE             and os.environ.get("THOPEN_OPERACAO", "1").strip() != "0":
        oss = operacao_mes.os_desligamento_do_mes(_op_dados(), usina, ano, mes)
        trip_os.buscar(oss, forcar=True, limite_s=trip_os.LIMITE_ATUALIZAR)
        trip_os.em_segundo_plano(oss)
    return jsonify({"ok": True, "planilha_em": _planilha_em(),
                    "atualizado_em": dt.datetime.now().strftime("%H:%M:%S")})


# O Atualizar das normalizações do COS (03/11/2026, Levi: "sinto falta do botão 'Atualizar' para puxar os dados da API
# ou do PG para a plataforma, fiz umas alterações nas normalizações e precisava trazer"). A correção feita no Andamento
# passava por quatro esperas (o Nexus de hora em hora, o índice da plataforma de 30 em 30 min, o workbook de hora em hora
# e esta leitura de 10 em 10 min): até 2 h 30 para chegar à tela. O ícone de atualizar da conta da Grid grava o pedido no
# banco; o Nexus grava as normalizações na hora (nexus/cos/normalizacoes_banco.py), a plataforma refaz a conta da Thopen
# e publica (_frac_disp_pelas_normalizacoes) e a rota de estado diz em que etapa está. Tudo pelo banco: nenhuma chave nova
PEDIDO_LIVRO, PEDIDO_NOME, PEDIDO_ABA = "thopen_pedidos", "Dashboard Thopen · pedidos do Atualizar", "atualizacao"
PEDIDO_CAB = ("pedido_em", "alvo", "origem")       # só a hora: quem pediu não vai ao banco
PEDIDO_JUNTA_S = 60                                 # dois cliques num minuto = um pedido só
PEDIDO_PRAZO_S = 15 * 60                            # sem chegar em 15 min, a tela diz onde parou
_BRT = dt.timezone(dt.timedelta(hours=-3))
_pedido = {"em": None}


def _agora():
    return dt.datetime.now(_BRT)


def _instante(v):
    try:
        d = dt.datetime.fromisoformat(str(v or "").strip())
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=_BRT)


def etapa_do_atualizar(pedido, nexus_em, publicado_em, carregado_em):
    """A etapa do Atualizar pelas horas que cada lado deixou no banco: `nexus_em` (a gravação das normalizações),
    `publicado_em` (a gravação que a disponibilidade publicada pela plataforma usou) e `carregado_em` (a da leitura deste
    processo). → "nexus" (o Nexus ainda não gravou depois do pedido), "plataforma" (gravou e a plataforma ainda refaz),
    "carregando" (publicado, esta leitura recarrega) ou "pronto"."""
    p, n = _instante(pedido), _instante(nexus_em)
    if p is None or n is None or n < p:
        return "nexus"
    c, pub = _instante(carregado_em), _instante(publicado_em)
    if c is not None and c >= n:
        return "pronto"
    return "carregando" if pub is not None and pub >= n else "plataforma"


def _ultima_hora(livro, aba, coluna):
    linhas = livro_banco.ler(livro, aba, fonte_api._token())
    return max((str(r.get(coluna) or "") for r in linhas), default="")


@app.route("/api/t/atualizar_normalizacoes", methods=["POST"])
def atualizar_normalizacoes_pedir():
    """Grava o pedido (1 linha por clique, só a hora) e devolve a hora dele, que a tela passa à rota de estado."""
    agora = _agora()
    if _pedido["em"] and (agora - _pedido["em"]).total_seconds() < PEDIDO_JUNTA_S:
        return jsonify({"ok": True, "pedido_em": _pedido["em"].isoformat(timespec="seconds"), "juntou": True})
    em = agora.isoformat(timespec="seconds")
    try:
        livro_banco.acrescentar(PEDIDO_LIVRO, PEDIDO_NOME, PEDIDO_ABA, PEDIDO_CAB,
                                [{"pedido_em": em, "alvo": "disponibilidade_thopen", "origem": "dashboard_thopen"}],
                                fonte_api._token())
    except Exception as e:                                   # noqa: BLE001 — a tela diz que não foi
        return jsonify({"ok": False, "erro": "o pedido não foi gravado no banco (%s)" % type(e).__name__}), 502
    _pedido["em"] = agora
    return jsonify({"ok": True, "pedido_em": em})


@app.route("/api/t/atualizar_normalizacoes")
def atualizar_normalizacoes_estado():
    """?desde=<pedido_em> → a etapa e as horas. Publicado e esta leitura de antes: derruba o TTL e recarrega."""
    pedido = request.args.get("desde") or ""
    try:
        nexus_em = _ultima_hora("nexus_cos_normalizacoes", "atualizacao", "atualizado_em")
        publicado_em = ""
        carregado_em = fonte_operacao.normalizacoes_em()
        n = _instante(nexus_em)
        if n is not None and (_instante(carregado_em) is None or _instante(carregado_em) < n):
            publicado_em = _ultima_hora("falhas_performance", "atualizacao", "normalizacoes_em")
    except Exception as e:                                   # noqa: BLE001 — o banco fora: a tela tenta de novo
        return jsonify({"ok": False, "erro": "o banco não respondeu (%s)" % type(e).__name__}), 502
    etapa = etapa_do_atualizar(pedido, nexus_em, publicado_em, carregado_em)
    if etapa == "carregando":
        fonte_operacao.invalidar()
        fonte_operacao.dados()                               # dispara a recarga em segundo plano agora
    p = _instante(pedido)
    demorou = etapa != "pronto" and p is not None and (_agora() - p).total_seconds() > PEDIDO_PRAZO_S
    return jsonify({"ok": True, "etapa": etapa, "demorou": demorou, "nexus_em": nexus_em, "publicado_em": publicado_em,
                    "carregado_em": carregado_em})


# A publicação sob demanda saiu em 28/08/2026 junto com o Excel: ela existia para o PC da
# Grid copiar as planilhas e republicar o snapshot da nuvem. Lendo do banco, o dado do site
# é o dado do banco — não há o que publicar, e o botão Atualizar apenas relê.


@app.route("/api/t/operacao")
def api_operacao():
    """Operação no Mês do card do Diário (Levi, 08/10/2026): strings com saída, trackers parados com a usina
    comunicando e a zeladoria da última ronda. Só agregados (operacao_mes.CHAVES — o 5080 é público, sem senha).

    A requisição nunca espera a rede: o `fonte_operacao` serve o que tem e recarrega em segundo plano, fora do
    `_lock` do `_wb()` e do /api/t/reload (a recarga do BD_Thopen já segura o 1º acesso do cliente por ~130 s).
    `THOPEN_OPERACAO=0` no ambiente do processo desliga o card sem mexer no código (a tela o esconde)."""
    usina, ano, mes, erro = _usina_ano_mes()
    if erro:
        return erro
    hoje = dt.date.today()
    if os.environ.get("THOPEN_OPERACAO", "1").strip() == "0":
        r = operacao_mes.resposta(None, usina, ano, mes, hoje)
        r["motivo"] = "desligado"
        return jsonify(r)
    dados = _op_dados()
    # o mês do corte (30/11/2026, Levi: "do dia 1 ao 20 segue o modelo antigo, do dia 21 para frente é o modelo novo"):
    # o card dos dois modelos, junto pelo dia (`_junta_cards`)
    c, novo = _modelo_do_mes(usina, ano, mes)
    if c is None:
        r, buscando = _card_modelo(usina, ano, mes, hoje, dados, novo)
    else:
        (ra, ba), (rn, bn) = (_card_modelo(usina, ano, mes, hoje, dados, False),
                              _card_modelo(usina, ano, mes, hoje, dados, True))
        r, buscando = _junta_cards(ra, rn, c, usina, ano, mes), ba or bn
    r["trip_pendente"] = bool(buscando and r["disponivel"])
    r["apuracao"] = disp_fechamento.situacao(ano, mes)       # "em apuração até 10/12" ou "fechado em 13/11"
    r["ugs"] = _ugs(usina, ano, mes, dados) if r["disponivel"] else None    # a linha das UGs (09/12/2026, a Segredo)
    # rodada 4: que canais do Teams recebem a contestação — item sem canal configurado não aparece na tela
    r["contestar"] = _canais_da_contestacao() if r["disponivel"] else None
    return jsonify(r)


def _card_modelo(usina, ano, mes, hoje, dados, novo=None):
    """(resposta do card, buscando o trip) num modelo: `novo` None = o do mês; False/True = o antigo/o novo no mês do corte."""
    pelo_bd = _pelo_bd(usina, ano, mes, novo)
    # a usina assistida (09/11/2026) tem o comentário do BD_Thopen mesmo quando o número é o das OS; de 11/2026 em diante
    # as de SEGUEM_O_COS levam o relato do COS, como as outras (25/11/2026)
    assistida = (usina in disp_comentarios.ASSISTIDAS and _so_os_fracttal(ano, mes)
                 and not disp_comentarios.segue_o_cos(usina, ano, mes, novo))
    bd = _disp_bd(usina, ano, mes) if (pelo_bd or assistida) else None
    # a usina sem conta pelas OS puxa tudo do Histórico Carteira: o número e o comentário (12/11/2026). O COMENTÁRIO vem
    # sempre do BD_Thopen, também no mês com a planilha da Thopen ou fechado (25/11/2026, Levi: "Caroá e Piancó. Tá lendo
    # do BD Thopen. A parte de geração e disponibilidade também tem que ler os comentários. Vai ser sempre assim"): em
    # outubro a exceção de 06/11 tirava esta regra, e a Caroá e a Piancó 1 de 07/10 ficavam com a tabela do card em branco,
    # o texto do BD só no Comentário Thopen da janela. Aí o comentário é o mesmo da janela (`_com_bd_mes`) e o número segue
    # o da exceção ou do fechamento (o `disp` vence o bd[0] na resposta)
    if (bd is None and dados is not None and _so_os_fracttal(ano, mes)
            and not operacao_mes.disp_por_dia(dados, usina, ano, mes, **_da_parte(usina))):
        hd = _disp_hist_carteira(usina, ano, mes)
        if _disp_excecao(usina, ano, mes) is not None or _disp_fechamento(usina, ano, mes) is not None:
            bd = (hd, _com_bd_mes(usina, ano, mes))
        elif hd:
            bd = (hd, _com_hist_carteira(usina, ano, mes))
    trips, buscando = _trips_da_tela(dados, usina, ano, mes) if bd is None else ({}, False)
    # a exceção (06/11/2026) troca só o número do dia; o comentário do dia segue o de antes (o COS, as OS ou o BD). O
    # mês fechado (13/11/2026) vence a exceção: o número é o gravado no fechamento
    fx = _disp_fechamento(usina, ano, mes)
    disp = fx if fx is not None else _disp_excecao(usina, ano, mes)
    if disp is None and assistida and not pelo_bd and dados is not None:
        disp = operacao_mes.disp_por_dia(dados, usina, ano, mes, **_da_parte(usina))   # o número segue o das OS
    # o mês com a planilha da Thopen (a exceção) mostra também a conta da Grid (16/11/2026)
    planilha = _so_os_fracttal(ano, mes) and disp_excecao.por_dia(usina, ano, mes) is not None
    r = operacao_mes.resposta(dados, usina, ano, mes, hoje, trips, bd=bd, disp=disp,
                              grid=_disp_grid_modelo(usina, ano, mes, novo) if planilha else None,
                              com_bd=_com_bd_mes(usina, ano, mes) if planilha else None, grid_bd=pelo_bd,
                              cos_no_bd=bd is not None and disp_comentarios.cos_no_comentario(usina, ano, mes, novo),
                              **_da_parte(usina))
    return r, buscando


def _junta_cards(ra, rn, c, usina, ano, mes):
    """O card do mês do corte: os dias até a véspera de `c` do modelo antigo, os de `c` em diante do novo, e a
    disponibilidade do mês pela mesma junção (`_disp_dias`), a média dos dias. O dia do antigo com comentário da equipe
    aparece também a 100% (`fonte_disp` do BD), como aparecia antes do corte."""
    def dia(p):
        try:
            return int(str(p.get("dia") or "").split("/")[0])
        except ValueError:
            return 0
    def num(p):
        try:
            return float(p.get("disp"))
        except (TypeError, ValueError):
            return None
    r = dict(rn)
    pn = {dia(p): p for p in rn.get("por_dia") or []}

    def antes(p):
        # a parada do COS que o BD não tem (_cos_abaixo_do_bd): o dia vem do novo, com o número e a frase do COS
        q = pn.get(dia(p))
        a, n = num(p), num(q) if q else None
        return q if a is not None and n is not None and n < a - COS_ABAIXO_TOL else p
    r["por_dia"] = ([antes(p) for p in ra.get("por_dia") or [] if dia(p) < c]
                    + [p for p in rn.get("por_dia") or [] if dia(p) >= c])
    r["avisos"] = list(dict.fromkeys(list(ra.get("avisos") or []) + list(rn.get("avisos") or [])))
    r["disponivel"] = bool(ra.get("disponivel") or rn.get("disponivel"))
    dd = _disp_dias(usina, ano, mes) or {}
    r["disponibilidade"] = round(sum(dd.values()) / len(dd), 2) if dd else rn.get("disponibilidade")
    if ra.get("fonte_disp") == "bd_comentarios":
        r["fonte_disp"] = "bd_comentarios"
    return r


def _usina_ano_mes():
    """(usina, ano, mes, None) ou (..., resposta 400): os limites do card valem para a janela das rondas."""
    usina = (request.args.get("usina") or "").strip()
    try:
        ano, mes = int(request.args.get("ano", "")), int(request.args.get("mes", ""))
    except ValueError:
        return usina, 0, 0, (jsonify({"erro": "ano e mes precisam ser números"}), 400)
    if not usina or not 1 <= mes <= 12 or not 2020 <= ano <= 2100:
        return usina, ano, mes, (jsonify({"erro": "usina, ano (2020 a 2100) e mes (1 a 12) são obrigatórios"}), 400)
    return usina, ano, mes, None


# ── Conferência PV Operation (26/11/2026) ─────────────────────────────────────────────────────────────────────────
# Levi: o relatório diário da PV Operation (a disponibilidade que a Thopen vê) "sempre fazendo a comparação com a
# disponibilidade das ocorrências da grid... O que não tiver tem que ter alguma justificativa"; "na nossa conta de
# performance da Thopen, dá para exportar essas diferenças. E aí já cruza automaticamente com as ocorrências do COS e já
# dá as diferenças para o COS poder analisar". Só a conta Grid (`_SO_GRID`); o cliente não vê a aba nem as rotas.
PVOP_CACHE_S = 300
PVOP_MAX_BYTES = 20 * 1024 * 1024
_pvop = {"ts": 0.0, "disp": None, "per": None, "jus": None, "relendo": False, "erro": None}
_pvop_trava = threading.Lock()
PVOP_SITUACAO = {"bate": "Bate", "diferente": "Diferente", "justificada": "Diferente, justificada",
                 "sem_dado_pvop": "PV Operation sem dado", "sem_conta_grid": "Grid sem conta"}


def _pvop_livros():
    """(disp_dia, periodo, justificativa) dos três livros, relidos no máximo a cada 5 min (subir e justificar derrubam).
    Só as rotas da conferência leem: a trava não segura nenhuma outra tela."""
    import time as _t
    with _pvop_trava:
        if _pvop["disp"] is None or _t.time() - _pvop["ts"] > PVOP_CACHE_S:
            tok = fonte_api._token()
            # com o nome de hoje (fonte_api.NOMES_NOVOS): o dia gravado como Areia Branca é da Pacaembu
            _ler = lambda livro, aba: fonte_api.com_nome_novo(livro_banco.ler(livro, aba, tok))  # noqa: E731
            _pvop.update(disp=_ler(pvop_relatorio.LIVRO_DISP, pvop_relatorio.ABA_DISP),
                         per=_ler(pvop_relatorio.LIVRO_PER, pvop_relatorio.ABA_PER),
                         jus=_ler(pvop_relatorio.LIVRO_JUS, pvop_relatorio.ABA_JUS), ts=_t.time())
        return _pvop["disp"], _pvop["per"], _pvop["jus"]


def _pvop_disp_sem_esperar():
    """As linhas da PV Operation para a linha das UGs sem segurar o card (a Operação no Mês nunca espera o banco por
    ela): o que está em memória; vencido ou vazio, relê por trás e a próxima abertura traz."""
    import time as _t
    if _pvop["disp"] is not None and _t.time() - _pvop["ts"] <= PVOP_CACHE_S:
        return _pvop["disp"]
    # a trava fica com quem lê o banco durante a leitura inteira: ocupada, o card segue com o que tem e não espera
    if not _pvop_trava.acquire(blocking=False):
        return _pvop["disp"]
    try:
        if _pvop["relendo"]:
            return _pvop["disp"]
        _pvop["relendo"] = True
    finally:
        _pvop_trava.release()

    def _rele():
        try:
            _pvop_livros()
            _pvop["erro"] = None
        except Exception as e:      # noqa: BLE001 — sem a Thopen, a linha das UGs sai só com a Grid
            _pvop["erro"] = type(e).__name__
            print("[ugs] PV Operation não leu:", type(e).__name__, str(e)[:120], flush=True)
        finally:
            _pvop["relendo"] = False
    threading.Thread(target=_rele, name="thopen_pvop_ugs", daemon=True).start()
    return _pvop["disp"]


def _ugs_grid(usina, ano, mes, n, dados, inv=None):
    """{ug: {dia: %}} pela Grid, na MESMA régua da usina no mês: o modelo antigo (os comentários do BD_Thopen) ou o novo
    (as OS da Ronda COS), e no mês do corte os dois juntos pelo dia, com os dias em que o COS fica abaixo do BD escolhidos
    pela conta da usina (`_pelo_corte`). A Segredo em novembro/2026: de 1 a 20 o BD, de 21 em diante o COS."""
    def modelo(novo):
        if _pelo_bd(usina, ano, mes, novo):
            regs, ate = _bd_do_mes(usina, ano, mes)
            return disp_comentarios.por_dia_ug(regs, ano, mes, ate, n, _estrutura_bd(usina)[1], inv)
        return (operacao_mes.disp_por_ug(dados, usina, ano, mes, n, n_inversores=_estrutura_bd(usina)[1],
                                         inv_por_ug=inv, **_da_parte(usina)) if dados else None)

    c, novo = _modelo_do_mes(usina, ano, mes)
    if c is None:
        return modelo(novo)
    pelo_dia = lambda u: {d: {k: u[k][d] for k in u if d in u[k]} for d in set().union(*u.values())} if u else {}  # noqa: E731
    do_cos = _cos_abaixo_do_bd(c, _disp_dias_modelo(usina, ano, mes, False), _disp_dias_modelo(usina, ano, mes, True))
    junto = _junta_no_corte(c, pelo_dia(modelo(False)), pelo_dia(modelo(True)), do_cos)
    return {k: {d: v[k] for d, v in junto.items() if k in v} for k in range(1, n + 1)} if junto else None


def _ugs(usina, ano, mes, dados=None, pvop=None):
    """A disponibilidade de cada UG no mês, pela Grid e pela Thopen (`_ug_cfg`: a Segredo desde novembro/2026, toda usina
    com duas cabines ou mais desde dezembro), ou None.
    {"ugs": [{"ug", "grid", "thopen", "dias_thopen"}], "dias": {dia: {ug: {"grid", "thopen"}}}}: a Grid é a média dos
    dias fechados (operacao_mes.disp_por_ug); a Thopen, a "Disponibilidade geração" de cada parte no relatório diário da
    PV Operation, a média só dos dias que vieram (dia sem relatório = "—")."""
    cfg = _ug_cfg(usina, ano, mes)
    if not cfg:
        return None
    if pvop is not None:                # as linhas dadas (os testes): a conta, sem guardar
        return _ugs_conta(usina, ano, mes, cfg, dados, pvop)
    # GUARDADA ATÉ O DADO MUDAR (09/12/2026, Levi: "deu certo, só que demorou um pouco para carregar"). Medido no ar: a
    # Segredo de novembro respondia em 1,1 a 1,3 s e a Nova Iguaçu, com o mesmo corte e sem UGs, em 0,6 a 0,8 s; a linha
    # refazia as contas dos dois modelos a cada abertura. A marca é o que a conta lê: a operação (recarga de 10 min), a PV
    # Operation e o dia (o "até ontem" do mês corrente); o BD_Thopen recarregado troca o `_state["df"]` e leva o guardado
    df = _state["df"]
    linhas = _pvop_disp_sem_esperar()
    marca = (fonte_operacao.estado()["carregado_em"], _pvop["ts"], dt.date.today())
    chave = ("ugs", usina, ano, mes)
    g = df.get(chave)
    if g is not None and g[0] == marca:
        return g[1]
    r = _ugs_conta(usina, ano, mes, cfg, dados, linhas)
    df[chave] = (marca, r)
    return r


def _ugs_conta(usina, ano, mes, cfg, dados, linhas):
    n = cfg["n"]
    dados = _op_dados() if dados is None else dados
    grid = _ugs_grid(usina, ano, mes, n, dados, cfg["inv"])
    thopen = {k: {} for k in range(1, n + 1)}
    do_mes = [(d, l) for l in linhas or [] for d in [operacao_mes._data(l.get("dia"))] if d and (d.year, d.month) == (ano, mes)]
    if cfg["pvop"]:                     # a Segredo: o padrão do nome da parte
        def ug_da(l):
            m = re.search(cfg["pvop"], pvop_relatorio.n(l.get("nome")))
            return int(m.group(1)) if m else None
        partes = True
    else:                               # as outras: o de-para que confere, ou nenhum (a Thopen de cada UG fica "—")
        nomes = {usina}
        if not any(str(l.get("usina") or "").strip() == usina for _d, l in do_mes):
            # a PV Operation com outro nome para a usina (a Pacaembu vem como "Areia Branca", o nome do Gerencial): a
            # mesma usina pelo usina_id do de-para do Nexus, só quando o nome do dashboard não aparece
            dp = (dados or {}).get("de_para") or []
            ids = operacao_mes.ids_da_usina(dp, usina)
            if ids:
                nomes |= {u for u in {str(l.get("usina") or "").strip() for _d, l in do_mes}
                          if u and operacao_mes.ids_da_usina(dp, u) == ids}
        dela = [l for _d, l in do_mes if str(l.get("usina") or "").strip() in nomes]
        partes = pvop_relatorio.partes_por_ug(dela, cfg["inv"])
        ug_da = lambda l: (partes or {}).get(pvop_relatorio.sem_id(l.get("nome"))) if (  # noqa: E731
            str(l.get("usina") or "").strip() in nomes) else None
    for d, l in do_mes:
        k = ug_da(l)
        if k not in thopen:
            continue
        g = pvop_relatorio._num(l.get("disp_geracao"))
        # a parte sem comunicação e sem geração é a PV Operation sem dado, não a cabine parada (a mesma regra da usina,
        # `pvop_relatorio.por_usina`, "sem_dado"): a Segredo 1.3 a 1.5 vieram assim todo dia em dez/2026, com a
        # Grid a 100% nas três, e a cabine saía com a Thopen a 0,00
        if g is None or (g <= 0 and (pvop_relatorio._num(l.get("disp_comunicacao")) or 0) <= 0):
            continue
        thopen[k][d] = g
    if not grid and not any(thopen.values()):
        return None
    grid = grid or {k: {} for k in range(1, n + 1)}
    med = lambda v: (sum(v.values()) / len(v)) if v else None    # noqa: E731
    dias = sorted(set().union(*grid.values(), *thopen.values()))
    # "thopen_lidas": quantas linhas da PV Operation a conta tinha (0 = ainda não leu ou não leu; "thopen_erro" diz o
    # tipo do erro), para ver no ar por que a Thopen vem vazia sem abrir o servidor (09/12/2026)
    # "thopen_por_ug": False quando a PV Operation não separa a usina como as cabines da Grid (a Ceilândia 1 e 2, a
    # Parelhas): a Thopen de cada UG fica "—" e a tela diz por quê
    return {"thopen_lidas": len(linhas or []), "thopen_erro": _pvop.get("erro"), "thopen_por_ug": bool(partes),
            "ugs": [{"ug": k, "grid": med(grid[k]), "thopen": med(thopen[k]), "dias_thopen": len(thopen[k])}
                    for k in range(1, n + 1)],
            "dias": {d.day: {k: {"grid": grid[k].get(d), "thopen": thopen[k].get(d)} for k in range(1, n + 1)}
                     for d in dias}}


def _pvop_invalidar():
    with _pvop_trava:
        _pvop["disp"] = None


def _cos_do_mes(usina, ano, mes, dados):
    """({data: [linhas]} do que formou a conta da Grid no dia, {data: [linhas]} das paradas fora do período solar): as
    frases das OS com o relato do COS por cima (o mesmo do card), ou o comentário do BD na usina que a Grid conta pelo BD.
    No mês do corte, os dois modelos juntos pelo dia."""
    c, novo = _modelo_do_mes(usina, ano, mes)
    if c is None:
        return _cos_do_mes_modelo(usina, ano, mes, dados, novo)
    (a1, a2), (n1, n2) = _cos_do_mes_modelo(usina, ano, mes, dados, False), _cos_do_mes_modelo(usina, ano, mes, dados, True)
    # o dia do BD em que a parada do COS vale (_cos_abaixo_do_bd) leva as frases do COS, as que formaram o número
    dias = _cos_abaixo_do_bd(c, _disp_grid_modelo(usina, ano, mes, False), _disp_grid_modelo(usina, ano, mes, True))
    return _junta_no_corte(c, a1, n1, dias), _junta_no_corte(c, a2, n2)


def _cos_do_mes_modelo(usina, ano, mes, dados, novo=None):
    if _pelo_bd(usina, ano, mes, novo):
        return dict(_disp_bd(usina, ano, mes)[1] or {}), {}
    if not dados:
        return {}, {}
    osd = operacao_mes.os_por_dia(dados, usina, ano, mes, None, **_da_parte(usina)) or {}
    cos = operacao_mes.cos_por_dia(dados, usina, ano, mes)
    return {**osd, **cos}, operacao_mes.fora_do_sol_por_dia(dados, usina, ano, mes)


def _pvop_viu(v, periodos):
    """As linhas do que a PV Operation viu no dia: a parte com perda (geração ou comunicação abaixo de 100%) e os trechos
    dos inversores."""
    if v["sem_dado"]:
        return ["A PV Operation não teve dado da usina no dia (comunicação e geração em 0%, sem período de problema)."]
    out = []
    for p in v["partes"]:
        g, c = pvop_relatorio._num(p.get("disp_geracao")), pvop_relatorio._num(p.get("disp_comunicacao"))
        if (g is not None and g < 100) or (c is not None and c < 100):
            out.append("%s: geração %s · comunicação %s" % (str(p.get("nome") or "").strip(), _pct_br(g), _pct_br(c)))
    return out + pvop_relatorio.resumo_periodos(periodos)


def _pct_br(v):
    return "—" if v is None else ("%.1f%%" % v).replace(".", ",")


def conferencia_pvop(ano, mes):
    """A conferência do mês: 1 linha por usina × dia que a PV Operation mandou, com o número dela (ponderado pelo kWp das
    partes), o da Grid (`_disp_grid`: as ocorrências do COS de 07h30 a 17h30, ou o BD), a diferença, a situação, o que cada
    lado registrou e a justificativa."""
    disp, per, jus = _pvop_livros()
    # a usina que saiu da operação sai da conferência do mês da saída em diante (a PV Operation ainda a mandou até 10/12)
    pu = {u: v for u, v in pvop_relatorio.por_usina(disp, ano, mes).items() if _na_operacao(u, ano, mes)}
    pers = {}
    for p in per or ():
        pers.setdefault((str(p.get("usina") or ""), str(p.get("dia") or "")[:10]), []).append(p)
    js = {}
    for j in jus or ():
        js[(str(j.get("usina") or ""), str(j.get("dia") or "")[:10])] = j        # a mais nova vence
    dados = _op_dados()
    linhas, cont = [], {k: 0 for k in PVOP_SITUACAO}
    for u in sorted(pu):
        grid = _disp_grid(u, ano, mes) or {}
        cosd, fsd = _cos_do_mes(u, ano, mes, dados)
        for d in sorted(pu[u]):
            v, g = pu[u][d], grid.get(d)
            j = js.get((u, d.isoformat())) or {}
            texto = str(j.get("texto") or "").strip()
            if v["sem_dado"]:
                sit = "sem_dado_pvop"
            elif g is None:
                sit = "sem_conta_grid"
            elif abs(v["pvop"] - g) <= pvop_relatorio.TOLERANCIA:
                sit = "bate"
            else:
                sit = "justificada" if texto else "diferente"
            cont[sit] += 1
            linhas.append({"usina": u, "dia": d.isoformat(), "pvop": round(v["pvop"], 2),
                           "grid": None if g is None else round(g, 2),
                           "diferenca": None if (g is None or v["sem_dado"]) else round(v["pvop"] - g, 2),
                           "situacao": sit, "pvop_viu": _pvop_viu(v, pers.get((u, d.isoformat()))),
                           "cos": list(cosd.get(d) or []) + ["Fora do período solar: " + x for x in fsd.get(d) or []],
                           "justificativa": texto, "justificada_em": str(j.get("em") or "")[:16]})
    recebidos = sorted({str(l.get("dia") or "")[:10] for l in disp or ()
                        if str(l.get("dia") or "")[:7] == "%04d-%02d" % (ano, mes)})
    sem_depara = sorted({str(l.get("nome") or "").strip() for l in disp or ()
                         if str(l.get("dia") or "")[:7] == "%04d-%02d" % (ano, mes) and not str(l.get("usina") or "")})
    return {"ok": True, "ano": ano, "mes": mes, "linhas": linhas, "contagem": cont, "dias_recebidos": recebidos,
            "sem_depara": sem_depara, "fora_da_pvop": sorted({u for u in CARTEIRAS["Thopen"] if _na_operacao(u, ano, mes)} - set(pu))
            if recebidos else [],
            "tolerancia": pvop_relatorio.TOLERANCIA, "situacoes": PVOP_SITUACAO,
            "carregado": dados is not None}


def _ano_mes_pvop():
    hoje = dt.date.today()
    try:
        ano, mes = int(request.args.get("ano") or hoje.year), int(request.args.get("mes") or hoje.month)
    except ValueError:
        return 0, 0, (jsonify({"ok": False, "erro": "ano e mes precisam ser números"}), 400)
    if not 1 <= mes <= 12 or not 2026 <= ano <= 2100:
        return ano, mes, (jsonify({"ok": False, "erro": "ano ou mês inválido"}), 400)
    return ano, mes, None


@app.route("/api/t/pvop/conferencia")
def pvop_conferencia():
    ano, mes, erro = _ano_mes_pvop()
    if erro:
        return erro
    try:
        return jsonify(conferencia_pvop(ano, mes))
    except livro_banco.GravacaoErro as e:
        return jsonify({"ok": False, "erro": "o banco não respondeu (%s)" % e}), 502


@app.route("/api/t/pvop/conferencia.xlsx")
def pvop_conferencia_xlsx():
    """O Exportar da conferência (?so=diferentes: só as diferentes, justificadas ou não; sem ele, todas)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    ano, mes, erro = _ano_mes_pvop()
    if erro:
        return erro
    c = conferencia_pvop(ano, mes)
    so = request.args.get("so") == "diferentes"
    wb = Workbook()
    ws = wb.active
    ws.title = "Conferência"
    ws.append(["Usina", "Dia", "PV Operation (%)", "Grid · COS (%)", "Diferença (p.p.)", "Situação",
               "O que a PV Operation viu", "O que o COS registrou", "Justificativa"])
    for cel in ws[1]:
        cel.font, cel.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F2E6E")
        cel.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for l in c["linhas"]:
        if so and l["situacao"] not in ("diferente", "justificada"):
            continue
        ws.append([l["usina"], dt.date.fromisoformat(l["dia"]), l["pvop"], l["grid"], l["diferenca"],
                   PVOP_SITUACAO[l["situacao"]], "\n".join(l["pvop_viu"]), "\n".join(l["cos"]), l["justificativa"]])
    for linha in ws.iter_rows(min_row=2):
        linha[1].number_format = "dd/mm/yyyy"
        for i in (2, 3, 4):
            linha[i].number_format = "0.00"
        for i in range(1, 6):
            linha[i].alignment = Alignment(horizontal="center", vertical="top")
        for i in (0, 6, 7, 8):
            linha[i].alignment = Alignment(vertical="top", wrap_text=True)
    for col, larg in zip("ABCDEFGHI", (24, 12, 16, 16, 16, 22, 60, 60, 40)):
        ws.column_dimensions[col].width = larg
    ws.freeze_panes, ws.auto_filter.ref = "A2", ws.dimensions
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(buf, as_attachment=True, download_name="Conferencia_PV_Operation_%d-%02d.xlsx" % (ano, mes),
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.route("/api/t/pvop/subir", methods=["POST"])
def pvop_subir():
    """Recebe o zip do e-mail (ou a planilha e o debug soltos), liga cada usina da PV Operation à do dashboard e grava o
    dia nos dois livros (o dia que já estava é trocado: o e-mail que chega de novo não duplica)."""
    arqs = {}
    for f in request.files.getlist("arquivos"):
        if f and f.filename:
            arqs[f.filename] = f.read(PVOP_MAX_BYTES + 1)
    if not arqs:
        return jsonify({"ok": False, "erro": "nenhum arquivo veio"}), 400
    if sum(len(b) for b in arqs.values()) > PVOP_MAX_BYTES:
        return jsonify({"ok": False, "erro": "os arquivos passam de 20 MB"}), 400
    try:
        dia, nome, plan, dbg, avisos = pvop_relatorio.ler_arquivos(arqs)
    except (ValueError, KeyError, zipfile.BadZipFile) as e:
        return jsonify({"ok": False, "erro": str(e) or "o arquivo não abriu"}), 400
    if dia > dt.date.today():
        return jsonify({"ok": False, "erro": "o relatório é de um dia que ainda não chegou (%s)" % dia.strftime("%d/%m/%Y")}), 400
    tok = fonte_api._token()
    try:
        su, sk = pvop_relatorio.depara(livro_banco.ler("bd_performance", "Equipamentos", tok))
        disp, per, sem = pvop_relatorio.montar(dia, nome, plan, dbg, su, sk, _agora())
        n1 = pvop_relatorio.trocar_dia(livro_banco, tok, pvop_relatorio.LIVRO_DISP, pvop_relatorio.NOME_DISP,
                                       pvop_relatorio.ABA_DISP, pvop_relatorio.CAB_DISP, dia, disp)
        n2 = pvop_relatorio.trocar_dia(livro_banco, tok, pvop_relatorio.LIVRO_PER, pvop_relatorio.NOME_PER,
                                       pvop_relatorio.ABA_PER, pvop_relatorio.CAB_PER, dia, per)
    except livro_banco.GravacaoErro as e:
        return jsonify({"ok": False, "erro": "não gravou no banco: %s" % e}), 502
    finally:
        _pvop_invalidar()
    return jsonify({"ok": True, "dia": dia.isoformat(), "linhas": len(disp), "periodos": len(per),
                    "usinas": len({l["usina"] for l in disp if l["usina"]}), "sem_depara": sem, "avisos": avisos,
                    "no_livro": {"disp_dia": n1, "periodo": n2}})


@app.route("/api/t/pvop/justificar", methods=["POST"])
def pvop_justificar():
    """{usina, dia, texto} → a justificativa da diferença do dia (a mais nova vence; texto vazio tira). Só o texto e a
    hora vão ao banco."""
    b = request.get_json(silent=True) or {}
    usina, texto = str(b.get("usina") or "").strip(), str(b.get("texto") or "").strip()
    try:
        dia = dt.date.fromisoformat(str(b.get("dia") or "")[:10])
    except ValueError:
        return jsonify({"ok": False, "erro": "dia inválido"}), 400
    if usina not in _usinas_do_5080():
        return jsonify({"ok": False, "erro": "usina fora do dashboard"}), 400
    if len(texto) > 1000:
        return jsonify({"ok": False, "erro": "a justificativa passa de 1.000 caracteres"}), 400
    em = _agora().isoformat(timespec="seconds")
    try:
        livro_banco.acrescentar(pvop_relatorio.LIVRO_JUS, pvop_relatorio.NOME_JUS, pvop_relatorio.ABA_JUS,
                                pvop_relatorio.CAB_JUS, [{"usina": usina, "dia": dia.isoformat(), "texto": texto,
                                                          "em": em}], fonte_api._token())
    except livro_banco.GravacaoErro as e:
        return jsonify({"ok": False, "erro": "não gravou no banco: %s" % e}), 502
    finally:
        _pvop_invalidar()
    return jsonify({"ok": True, "em": em[:16]})


# ── Rondas do mês e dúvida do cliente (rodada 3, Levi, 09/10/2026) ───────────────────────────────────────────────
# O ícone do card abre as rondas do mês com as fotos ("Checklist + fotos, sem nome") e um campo de dúvida que avisa a
# Grid Co. no Teams. O 5080 é público: foto e dúvida só de OS de ronda de usina do de-para do 5080, de 10/2026 em diante
# (rondas_cliente.da_os). THOPEN_RONDAS=0 desliga as quatro rotas sem mexer no código.
def _rondas_desligadas():
    return os.environ.get("THOPEN_RONDAS", "1").strip() == "0"


@app.route("/api/t/rondas")
def api_rondas():
    """As rondas do mês da usina, para a janela. Sem pedido ao Fracttal: as fotos vêm só quando a ronda é aberta."""
    usina, ano, mes, erro = _usina_ano_mes()
    if erro:
        return erro
    vazio = {"disponivel": False, "rondas": []}
    if _rondas_desligadas():
        return jsonify(dict(vazio, motivo="desligado"))
    if (ano, mes) < operacao_mes.DESDE:
        return jsonify(dict(vazio, disponivel=True, motivo="antes de 10/2026"))
    dados = fonte_operacao.dados()
    if dados is None:
        return jsonify(dict(vazio, motivo="carregando"))
    return jsonify({"disponivel": True, "motivo": None, "rondas": rondas_cliente.do_mes(dados, usina, ano, mes)})


def _ronda_ou_404(os_):
    r = None if _rondas_desligadas() else rondas_cliente.da_os(fonte_operacao.dados(), os_)
    if r is None:
        abort(404)
    return r


@app.route("/api/t/ronda/<int:os_>")
def api_ronda(os_):
    """Uma ronda montada para a janela, com as fotos casadas aos itens (1 pedido ao Fracttal por OS, guardado 20 min).
    Fracttal fora ou sem credencial: a ronda aparece do mesmo jeito, com o aviso no lugar das fotos."""
    r = _ronda_ou_404(os_)
    descs, aviso = [], None
    try:
        descs = [a["desc"] for a in fotos_ronda.anexos(os_)]
    except fotos_ronda.SemCredencial:
        aviso = "As fotos desta ronda não estão disponíveis neste painel."
    except fotos_ronda.Ocupado:
        aviso = "O sistema de fotos está ocupado agora. Tente de novo em 1 minuto."
    except Exception as e:                    # noqa: BLE001 — a ronda aparece mesmo sem as fotos
        print("[rondas] anexos da OS %s: %s" % (os_, type(e).__name__), flush=True)
        aviso = "Não consegui carregar as fotos agora. Tente de novo em 1 minuto."
    out = rondas_cliente.detalhe(r, descs)
    out["fotos_erro"] = aviso
    return jsonify(out)


@app.route("/api/t/ronda/<int:os_>/foto/<int:i>")
def api_ronda_foto(os_, i):
    """A foto (ou a miniatura, ?mini=1): o 5080 baixa do Fracttal e entrega — o link assinado não sai daqui."""
    _ronda_ou_404(os_)
    try:
        corpo, mime = (fotos_ronda.miniatura if request.args.get("mini") else fotos_ronda.foto)(os_, i)
    except fotos_ronda.SemFoto:
        abort(404)
    except Exception as e:                    # noqa: BLE001
        print("[rondas] foto %s/%s: %s" % (os_, i, type(e).__name__), flush=True)
        return Response("foto indisponível agora", status=502, mimetype="text/plain")
    return Response(corpo, mimetype=mime, headers={"Cache-Control": "private, max-age=3600"})


_LIMITE = contestacao.Limite()


def _canais_da_contestacao():
    """{setor: a tela pode oferecer}. Desde 19/10/2026 (Levi: "vai direto para contestações do Nexus e a gente resolve
    lá, esquece teams") o banco, que o Nexus mostra em Contratos e clientes → Contestações, basta: Disponibilidade e
    Desligamento (COS) não marcavam por falta do fluxo do Teams do COS. Sem o banco, só o setor com fluxo do Teams."""
    banco = contestacao_banco.configurado()
    return {k: banco or v for k, v in contestacao.canais().items()}


@app.route("/api/t/contestar", methods=["POST"])
def api_contestar():
    """A contestação do cliente sobre um dia do Diário (rodada 4, Levi 09/10/2026). Desde 19/10/2026 o destino é o
    banco (livro thopen_contestacoes), que o Nexus mostra por setor (geração, string e tracker → Performance;
    disponibilidade e desligamento → COS; ronda → Zeladoria); o Teams, onde o setor tem fluxo, é um aviso a mais. Só diz
    "enviada" quando cada setor ficou no banco ou no Teams. Só de 10/2026 em diante e só para usina do painel."""
    b = request.get_json(silent=True) or {}
    usina = str(b.get("usina") or "").strip()
    try:
        ano, mes, ini, fim = (int(b.get(k)) for k in ("ano", "mes", "dia_ini", "dia_fim"))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "erro": "Dia inválido."}), 400
    ultimo = monthrange(ano, mes)[1] if 1 <= mes <= 12 and 2020 <= ano <= 2100 else 0
    if (ano, mes) < operacao_mes.DESDE or not 1 <= ini <= fim <= ultimo:
        return jsonify({"ok": False, "erro": "Dia inválido."}), 400
    if usina not in _usinas_disponiveis():
        return jsonify({"ok": False, "erro": "Usina não encontrada."}), 404
    u = _usuario() if _login_ligado() else None
    # login (15/10/2026, Levi: "com a pessoa conectada, na contestação a pessoa não precisa preencher o e-mail, só o
    # nome!"): o nome é o que a pessoa escreveu; o contato é o da conta — o e-mail dela ou, na conta pelo usuário de hoje,
    # o usuário (a Grid Co. sabe de que conta veio)
    conta_contato = (u["email"] or "usuário %s (conta do painel)" % (u.get("usuario") or "")) if u else None
    d, erro = contestacao.validar(b, contato_da_conta=conta_contato)
    if erro == "isca":
        return jsonify({"ok": True, "destinos": []})        # robô: não avisa ninguém, e ele não fica sabendo
    if erro:
        return jsonify({"ok": False, "erro": erro}), 400
    alvo = contestacao.destinos(d["itens"])
    urls = {k: contestacao.url(k) for k in alvo}
    banco = contestacao_banco.configurado()
    if not banco and not all(urls.values()):  # setor sem banco e sem Teams: nunca dizer "enviada" sem ter registrado
        return jsonify({"ok": False, "erro": "O envio de contestações não está disponível agora."}), 503
    if not _LIMITE.tenta(request.headers.get("CF-Connecting-IP") or request.remote_addr or "?"):
        return jsonify({"ok": False, "erro": "Muitas mensagens em pouco tempo. Tente de novo mais tarde."}), 429
    data_txt = ("%02d/%02d/%d" % (ini, mes, ano)) if ini == fim else ("%02d a %02d/%02d/%d" % (ini, fim, mes, ano))
    no_teams = set()
    for k in alvo:
        if not urls[k]:
            continue                          # setor sem fluxo do Teams (o COS, 19/10/2026): só o banco
        try:
            contestacao.enviar(contestacao.cartao(d, usina, data_txt, k), urls[k])
            no_teams.add(k)
        except Exception as e:                # noqa: BLE001 — sem dado pessoal no log
            print("[contestacao] o Teams (%s) não recebeu: %s" % (k, type(e).__name__), flush=True)
    # uma linha por setor no livro thopen_contestacoes, com o setor que o Teams recebeu (rodada 5, 13/10/2026). Na hora,
    # não mais em segundo plano: é o registro que o setor vê no Nexus. O usina_id sai do de-para do Nexus; usina com dois
    # ids (Primavera) fica sem (nunca chutar)
    no_banco = False
    if banco:
        try:
            ids = operacao_mes.ids_da_usina((fonte_operacao.dados() or {}).get("de_para") or [], usina)
        except Exception:                     # noqa: BLE001 — leitura da Operação no Mês fora: grava sem o id
            ids = set()
        try:
            contestacao_banco.registrar_contestacao(d, usina, next(iter(ids)) if len(ids) == 1 else None, ano, mes,
                                                    ini, fim, {k: (k in no_teams) if urls[k] else None for k in alvo})
            no_banco = True
        except Exception as e:                # noqa: BLE001 — sem dado pessoal no log
            print("[contestacao] não gravei no banco: %s %s" % (type(e).__name__, str(e)[:120]), flush=True)
    foi = [contestacao.CANAL[k] for k in alvo if no_banco or k in no_teams]
    nao = [contestacao.CANAL[k] for k in alvo if not (no_banco or k in no_teams)]
    if nao:
        msg = ("Enviado para %s, mas não para %s." % (" e ".join(foi), " e ".join(nao)) if foi
               else "Não consegui enviar agora.") + " Tente de novo em alguns minutos."
        return jsonify({"ok": False, "erro": msg, "destinos": foi}), 502
    return jsonify({"ok": True, "destinos": foi})


@app.route("/api/t/versao")
def versao():
    """Carimbo do dado que está na tela — quando o dashboard leu o banco."""
    return jsonify({"planilha_em": _planilha_em()})


@app.route("/")
def index():
    # regua: as frases dos 5 níveis da zeladoria para a aba Metodologia (08/10/2026) — a mesma cópia que a rota da
    # Operação no Mês manda para o card (operacao_mes.REGUA); o HTML não repete frase nenhuma
    u = _usuario() if _login_ligado() else None
    return render_template("dashboard_thopen.html", regua=operacao_mes.REGUA, raiz=request.script_root,
                           libera={k: _liberado(k) for k in LIBERADO_AO_CLIENTE}, e_grid=_e_grid(),
                           usuario={"nome": u["nome"], "email": u["email"], "usuario": u.get("usuario") or u["email"],
                                    "papel": u["papel"]} if u else None)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5080, debug=False, threaded=True)
