# -*- coding: utf-8 -*-
"""Fonte de dados do dashboard Thopen: a Gridco Performance API (PostgreSQL).

OBJETIVO (Levi, 28/08/2026): o BD_Thopen.xlsx continua sendo onde a COLETA ESCREVE; o
dashboard passa a LER tudo do PostgreSQL. Um `sync_gridco_api.py` leva o arquivo para o
banco; daqui para a frente o 5080 só conversa com o banco.

COMO, SEM REESCREVER O DASHBOARD: em vez de trocar os ~20 pontos de leitura, monta-se um
LIVRO LEVE EM MEMORIA (`Livro`/`Aba`, abaixo) com as linhas que a API devolve, com a cara do
workbook que os leitores esperam (`sheetnames`, `worksheets`, `wb[aba]`, `iter_rows`,
`max_row`, `max_column`, `ws[linha]`, `ws["A2"]`). `_range_rows`, `_header`, `_cols` e
`_ref_da_aba` continuam operando igual — nenhuma regra de negocio muda de lugar. Nao ha arquivo
intermediario NEM PLANILHA: ate' 09/12/2026 o livro era um `openpyxl.Workbook`, 187 MB medidos
para 106 abas e 844 mil celulas com valor, em CADA processo (web, worker e o 5080), contra 35 MB
das mesmas linhas em tuplas. Levi, 09/12/2026: "BD Thopen inteiro montado em planilha, em
openpyxl. Qual o sentido disso? Se a gente ja tem todos esses dados no PG (...) pode tirar".

A POSICAO DA LINHA E' SAGRADA: a API devolve `row_number`, a posicao ORIGINAL no Excel, e a
celula e' escrita nela. E' isso que mantem cabecalho na linha 2 ou 3 (Historico, Clientes,
Info Mensal tem a linha 1 vazia) e o `_ref_da_aba` achando a linha certa. Escrever "da linha 1
em diante" quebraria os leitores em silencio.

DATA VOLTA A SER DATA: o banco guarda a data como TEXTO ISO ("2026-08-26") desde a migracao de
25/08. O dashboard compara `dt.date`, entao o texto e' reconvertido aqui. Sem isso, todo
filtro de periodo passa a nao casar — e sem erro nenhum.

DESEMPENHO: 99 abas / 41 mil linhas em ~4 s com 16 threads (contra 67 s em serie). Fica em
cache por TTL; o `/api/t/reload` derruba o cache, como sempre fez com o arquivo. Vencido o TTL,
a recarga primeiro PERGUNTA se o banco mudou (`_marca`: 2 pedidos pequenos) e so' baixa as 106
abas quando mudou, ou de `INTEIRO_S` em `INTEIRO_S` por seguranca (09/12/2026; ate' ali baixava
tudo a cada 10 min, em cada processo, para descobrir que era igual).

SE A API CAIR: (1) o workbook que ja' esta' na memoria; (2) o CACHE EM DISCO da ultima leitura
boa (gzip, 1,7 MB). Nao ha' terceiro degrau — o dashboard nao abre arquivo nenhum. A tela mostra
a idade REAL do dado nos dois casos: mentir sobre frescor e' pior do que ficar sem dado.
"""
import datetime as dt
import gzip
import hashlib
import io
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

_AQUI = os.path.dirname(os.path.abspath(__file__))

BASE = os.environ.get("GRIDCO_API_BASE", "https://app.gridco.com.br/db_performace").rstrip("/")
WORKBOOK = os.environ.get("GRIDCO_API_WORKBOOK", "bd_thopen")
TTL = int(os.environ.get("GRIDCO_API_TTL", "600"))          # s
# De quanto em quanto tempo a recarga baixa TUDO mesmo com a marca do banco igual (`_marca`). A marca nao enxerga a linha
# editada por PUT (a API nao mexe no `updated_at` do livro nem na contagem da aba; plataforma/bd_api.py, SEMPRE_REFAZ):
# o BD_Thopen sobe por sync-xlsx, que mexe, mas o banco e' compartilhado. O Atualizar (`forcar`) baixa na hora.
INTEIRO_S = int(os.environ.get("GRIDCO_API_INTEIRO", "7200"))
THREADS = 16
# timeout CURTO + retry, e nao um timeout longo: com 116 requisicoes em paralelo, uma conexao
# que trava sozinha (ja' aconteceu na primeira carga) segurava a carga inteira por 3 min. Melhor
# desistir em 30 s e tentar de novo — as 116 juntas levam ~5 s quando esta' tudo bem.
TIMEOUT = 30
TENTATIVAS = 3
# Ultima leitura boa em disco. Em container efemero some no re-deploy (e tudo bem: o proximo
# boot busca a API). Aponte GRIDCO_API_CACHE para um volume persistente se quiser que sobreviva.
CACHE = os.environ.get("GRIDCO_API_CACHE") or os.path.join(_AQUI, "cache_bd_thopen.json.gz")

_ISO = re.compile(r"^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2})(?::(\d{2}))?)?$")
_lock = threading.Lock()
COOLDOWN = 60      # s sem bater na API depois de uma falha
_cache = {"ts": 0.0, "wb": None, "erro": None, "origem": None, "proxima": 0.0, "recarregando": False,
          "assinatura": None}
# `_cache["marca"]` e `_cache["inteiro"]` (postos pelo `_baixa`): a marca do banco na ultima vez que veio tudo, e quando.
# Sem eles (o processo que acabou de subir, o `_cache` trocado num teste) a recarga baixa tudo, como sempre fez.


def _token():
    """Bearer do ambiente, do tokens.txt da raiz ou, por último, do .env da raiz. Sem ele a API recusa a escrita; a
    leitura ainda é aberta, mas mandamos assim mesmo — se um dia fechar, o dashboard não para.
    O .env entrou em 19/10/2026: o clone do cliente tinha só o .env (como os outros segredos, `segredo`), e no 5080 com
    login a senha definida pelo link e a contestação não gravavam no banco, caladas, de 16 a 19/10."""
    v = os.environ.get("GRIDCO_SQL_TOKEN")
    if v:
        return v.strip()
    for cand in (os.path.join(_AQUI, "..", "tokens.txt"),
                 os.path.join(_AQUI, "tokens.txt")):
        try:
            for l in io.open(cand, encoding="utf-8", errors="surrogateescape"):
                m = re.match(r"\s*GRIDCO_SQL_TOKEN\s*=\s*(.+)", l)
                if m:
                    return m.group(1).strip()
        except OSError:
            continue
    return segredo("GRIDCO_SQL_TOKEN")


def segredo(nome):
    """Um segredo de configuração (FRACTTAL_CLIENT_ID, THOPEN_DUVIDA_TEAMS...): o ambiente do processo e, sem ele, o
    `.env` e o `tokens.txt` da raiz do repositório (linhas NOME=valor). O clone do cliente
    (C:\\GridcoAuto\\PerformancePainel) não tem .env: quem instala põe lá as linhas que o README do pacote lista.
    Vazio = não configurado. Nunca imprime o valor."""
    v = os.environ.get(nome)
    if v and v.strip():
        return v.strip()
    padrao = re.compile(r"\s*%s\s*=\s*(.*)$" % re.escape(nome))
    for arq in (".env", "tokens.txt"):
        try:
            for linha in io.open(os.path.join(_AQUI, "..", arq), encoding="utf-8", errors="surrogateescape"):
                m = padrao.match(linha)
                if m:
                    return m.group(1).strip().strip('"').strip("'")
        except OSError:
            continue
    return ""


def _get(caminho, tok, tentativas=TENTATIVAS):
    erro = None
    for i in range(tentativas):
        req = urllib.request.Request(BASE + caminho,
                                     headers={"Authorization": "Bearer " + tok} if tok else {})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code < 500:                 # 401/404 nao melhora tentando de novo
                raise
            erro = e
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
            erro = e
        time.sleep(0.5 * (i + 1))
    raise erro


def _valor(v):
    """Texto ISO volta a ser date/datetime; o resto passa como veio."""
    if isinstance(v, str):
        m = _ISO.match(v.strip())
        if m:
            a, mes, d, hh, mm, ss = m.groups()
            try:
                if hh is None:
                    return dt.date(int(a), int(mes), int(d))
                return dt.datetime(int(a), int(mes), int(d), int(hh), int(mm), int(ss or 0))
            except ValueError:
                return v
    return v


def _ignorar(nome):
    """Aba APOSENTADA: existe no banco mas nao existe mais no BD_Thopen.xlsx.

    A API nao tem DELETE de aba (so' de linha) e o sync so' escreve — entao aba removida do
    arquivo ficaria orfa' no banco para sempre, e sem este filtro a migracao para o PostgreSQL
    faria NASCER usina no seletor do CLIENTE. Aconteceu com duas: "Rodrigues" (contador travado
    em 12.298,3 kWh desde nov/2025, substituida por Rodrigues 1 e 2) e "Caroa - Cliente"
    (absorvida pelo "Historico Carteira").

    A convencao e' RENOMEAR com o prefixo "zz", nunca apagar: o dado fica guardado e volta com
    outro rename. As duas ja' foram renomeadas no banco em 28/08 — por isso aqui nao ha' mais
    lista de nomes, so' a regra. GRIDCO_API_IGNORA acrescenta nomes avulsos, se um dia precisar.
    """
    n = nome.strip().lower()
    return n.startswith("zz") or n in _IGNORA


_IGNORA = {s.strip().lower() for s in
           os.environ.get("GRIDCO_API_IGNORA", "").split(";") if s.strip()}


def _abas_da_api(tok):
    return [s for s in _get("/api/sheets", tok)
            if s["workbook_key"] == WORKBOOK and not _ignorar(s["sheet_name"])]


def _marca(tok, sheets=None):
    """O que o banco diz do livro SEM baixar as linhas: a hora da ultima subida (`updated_at` do /api/workbooks) e, de
    cada aba, id, contagem de linhas e de colunas e a linha do cabecalho (/api/sheets). 2 pedidos, ~200 KB, contra as
    ~120 paginas de linhas do `_baixa`. Igual a da ultima baixa = o BD nao subiu de novo. None se a API nao disser a
    hora do livro (sem ela nao ha' como afirmar que e' o mesmo)."""
    sheets = _abas_da_api(tok) if sheets is None else sheets
    livro = next((w for w in _get("/api/workbooks", tok) if w.get("key") == WORKBOOK), None)
    if not livro or not livro.get("updated_at"):
        return None
    return (livro["updated_at"],
            tuple(sorted((s["id"], s.get("row_count"), s.get("column_count"), s.get("header_row")) for s in sheets)))


def _mesmo_banco(tok):
    """True quando da' para pular a baixa: ha' marca da ultima baixa inteira, ela tem menos de INTEIRO_S e a do banco
    agora e' igual. Qualquer duvida (sem marca, pergunta que falhou) = False, e a recarga baixa tudo como antes."""
    visto = _cache.get("marca")
    if visto is None or (time.time() - (_cache.get("inteiro") or 0.0)) >= INTEIRO_S:
        return False
    try:
        return _marca(tok) == visto
    except Exception:      # noqa: BLE001 — na duvida, baixa
        return False


def _baixa(tok):
    """Pacote cru da API: [{aba, header_row, headers, linhas: [[row_number, valores...]]}].

    Separado da montagem do livro porque e' ele que vai para o cache em disco — JSON puro."""
    sheets = _abas_da_api(tok)
    if not sheets:
        raise RuntimeError("workbook %r sem abas na API" % WORKBOOK)
    try:
        # a marca ANTES das linhas: se o BD subir no meio da baixa, a marca guardada e' a velha e a proxima recarga baixa
        marca = _marca(tok, sheets)
    except Exception:      # noqa: BLE001 — sem marca, a proxima recarga baixa tudo
        marca = None
    tarefas = []
    for s in sheets:
        off = 0
        while off < max(s["row_count"], 1):
            tarefas.append((s["id"], off))
            off += 1000

    def baixa(t):
        return t[0], _get("/api/sheets/%d/rows?offset=%d&limit=1000" % t, tok)

    blocos = {}
    with ThreadPoolExecutor(max_workers=THREADS) as ex:
        for sid, d in ex.map(baixa, tarefas):
            blocos.setdefault(sid, []).extend(d.get("rows") or [])

    pacote = []
    for s in sheets:
        linhas, hdr = [], None
        for r in blocos.get(s["id"]) or []:
            n = r.get("row_number")
            if not isinstance(n, int) or n < 1:
                continue
            hdr = hdr or r.get("headers")
            linhas.append([n] + list(r.get("values") or []))
        pacote.append({"aba": s["sheet_name"], "header_row": s.get("header_row") or 1,
                       "headers": hdr, "linhas": linhas})
    _cache["marca"], _cache["inteiro"] = marca, time.time()
    return pacote


# Usina que mudou de nome no BD_Thopen (09/12/2026, Levi: "Mudei areia branca para Pacaembu na BD Thopen (...) Em vez
# de areia branca vai virar Pacaembu"). O nome velho vira o novo em tudo que o dashboard lê: o título da aba, a célula
# com o nome (a coluna "Usina" da aba, do Histórico, dos Dados Mensais e dos Dados Gerais Usinas), a disponibilidade da
# plataforma (operacao_mes.ALIAS_FALHAS) e os livros gravados com o nome velho (o mês fechado, a exceção, a PV
# Operation). Vale antes e depois da troca no arquivo. Depois dela o banco fica com as DUAS abas (a API não apaga aba;
# a velha fica órfã, ver _ignorar) e a nova vence.
NOMES_NOVOS = {"Areia Branca": "Pacaembu"}


def nome_novo(nome):
    """O nome de hoje da usina (o velho, de NOMES_NOVOS, vira o novo; o resto passa igual)."""
    return NOMES_NOVOS.get(nome.strip(), nome) if isinstance(nome, str) else nome


def com_nome_novo(linhas, campo="usina"):
    """As linhas de um livro com o nome da usina de hoje (a linha gravada com o nome velho segue valendo)."""
    return [dict(l, **{campo: nome_novo(l.get(campo))}) if isinstance(l.get(campo), str) and
            l[campo].strip() in NOMES_NOVOS else l for l in linhas or []]


def _assinatura(pacote):
    """O conteúdo do pacote numa linha (sha1): a recarga que trouxe o MESMO BD não troca o workbook (_recarrega_em_fundo)."""
    return hashlib.sha1(json.dumps(pacote, ensure_ascii=False, separators=(",", ":"), default=str)
                        .encode("utf-8")).hexdigest()


class _Celula:
    """So' o `.value`: e' o que os leitores pedem de uma celula."""
    __slots__ = ("value",)

    def __init__(self, value):
        self.value = value


_A1 = re.compile(r"^([A-Za-z]{1,3})(\d+)$")


def _coluna(letras):
    n = 0
    for ch in letras.upper():
        n = n * 26 + (ord(ch) - 64)
    return n


class Aba:
    """Uma aba do BD como {linha do Excel: tupla de valores}, com o pedaco do worksheet do openpyxl que os leitores usam.
    `max_row` e `max_column` sao os do openpyxl com as mesmas celulas: a ultima linha e a ultima coluna COM valor (e o
    cabecalho inteiro, quando ele foi materializado). Linha que nao existe e' uma linha de None."""
    __slots__ = ("title", "_linhas", "max_row", "max_column", "tables")

    def __init__(self, title, linhas, max_row, max_column):
        self.title, self._linhas = title, linhas
        self.max_row, self.max_column = max(1, max_row), max(1, max_column)
        self.tables = {}                 # a API nao tem tabela nomeada: o `_indexa` sintetiza pela propria aba

    def iter_rows(self, min_row=None, max_row=None, min_col=None, max_col=None, values_only=False):
        if not self._linhas and not any((min_row, max_row, min_col, max_col)):
            return                       # aba vazia sem intervalo pedido: nada, como o openpyxl
        r1, r2 = min_row or 1, max_row or self.max_row
        c1, c2 = min_col or 1, max_col or self.max_column
        largura, vazia = c2 - c1 + 1, (None,) * max(0, c2 - c1 + 1)
        for r in range(r1, r2 + 1):
            linha = self._linhas.get(r)
            if linha is None:
                vals = vazia
            else:
                vals = linha[c1 - 1:c2]
                if len(vals) < largura:
                    vals = vals + (None,) * (largura - len(vals))
            yield vals if values_only else tuple(_Celula(v) for v in vals)

    def cell(self, row, column):
        linha = self._linhas.get(row) or ()
        return _Celula(linha[column - 1] if 0 < column <= len(linha) else None)

    def __getitem__(self, chave):
        """`ws[3]` = as celulas da linha 3 (ate' max_column); `ws["C2"]` = a celula."""
        if isinstance(chave, int):
            return next(self.iter_rows(min_row=chave, max_row=chave, min_col=1, max_col=self.max_column))
        m = _A1.match(str(chave))
        if not m:
            raise KeyError(chave)
        return self.cell(int(m.group(2)), _coluna(m.group(1)))


class Livro:
    """O BD lido do banco: as abas na ordem em que vieram. Um objeto NOVO a cada BD novo — o dashboard sabe que o dado
    mudou pela identidade dele (`dashboard_thopen._wb`)."""
    __slots__ = ("_abas",)

    def __init__(self, abas):
        self._abas = {a.title: a for a in abas}

    @property
    def sheetnames(self):
        return list(self._abas)

    @property
    def worksheets(self):
        return list(self._abas.values())

    def __getitem__(self, nome):
        return self._abas[nome]

    def __contains__(self, nome):
        return nome in self._abas


def _workbook_de(pacote):
    abas, nomes = [], {s["aba"] for s in pacote}
    for s in pacote:
        if NOMES_NOVOS.get(s["aba"]) in nomes:
            continue                    # a aba do nome velho, órfã no banco depois da troca: a nova vence
        linhas, max_row, max_col = {}, 0, 0
        for linha in s["linhas"]:
            n = linha[0]
            vals = [None if v is None or v == "" else nome_novo(_valor(v)) for v in linha[1:]]
            while vals and vals[-1] is None:
                vals.pop()              # o rabo vazio nao e' celula (e nao ocupa memoria)
            if not vals:
                continue                # linha sem valor nenhum nao existe, como no openpyxl
            ant = linhas.get(n)
            if ant:                     # a mesma linha em dois pedacos: o valor de cada coluna que veio vence
                junta = list(ant) + [None] * (len(vals) - len(ant))
                for i, v in enumerate(vals):
                    if v is not None:
                        junta[i] = v
                vals = junta
            linhas[n] = tuple(vals)
            max_row, max_col = max(max_row, n), max(max_col, len(vals))
        # A API guarda o cabecalho A' PARTE (campo `headers`), fora das linhas de dado — entao
        # ele precisa ser materializado, e NA LINHA CERTA: `header_row`, nao a 1. Sete abas do
        # BD_Thopen tem uma linha de titulo acima do cabecalho (Historico, Clientes, Dados
        # Gerais Usinas, Dados Mensais 2026, Santana, Sapopema, Saturnino, header_row=2).
        # Escrever na linha 1 fazia o `_ref_da_aba` fechar o intervalo uma linha acima e a
        # primeira linha de dado virava cabecalho — 119 celulas fora do lugar na conferencia.
        hdr, hr = s.get("headers"), s.get("header_row") or 1
        if hdr and not any((linhas.get(hr) or ())[:len(hdr)]):
            ant = linhas.get(hr) or ()
            ant = ant + (None,) * (len(hdr) - len(ant))
            # so' a coluna com nome de cabecalho e' escrita; a outra fica com o que a linha tinha (um 0, por exemplo)
            linhas[hr] = tuple(ant[i] if h in (None, "") else h for i, h in enumerate(hdr)) + ant[len(hdr):]
            # como no openpyxl de antes, a aba vai ate' o cabecalho inteiro (a conferencia da linha criava as celulas)
            max_row, max_col = max(max_row, hr), max(max_col, len(hdr))
        abas.append(Aba(nome_novo(s["aba"])[:31], linhas, max_row, max_col))
    return Livro(abas)


def _grava_cache(pacote, ts):
    """Ultima leitura boa, em disco. E' o UNICO plano B: o dashboard nao abre planilha nenhuma,
    entao sem isto API fora do ar + processo reiniciado = tela muda. Com o cache, sobe com o dado
    da ultima leitura e DIZ a idade dele."""
    try:
        tmp = CACHE + ".tmp"
        with gzip.open(tmp, "wt", encoding="utf-8") as f:
            json.dump({"ts": ts, "workbook": WORKBOOK, "pacote": pacote}, f)
        os.replace(tmp, CACHE)                       # troca atomica: nunca um cache pela metade
    except OSError as e:
        print("[fonte_api] nao consegui gravar o cache (%s)" % e, flush=True)


def _le_cache():
    try:
        with gzip.open(CACHE, "rt", encoding="utf-8") as f:
            d = json.load(f)
        if d.get("workbook") != WORKBOOK:
            return None
        return d
    except (OSError, ValueError, EOFError):
        return None


def _recarrega_em_fundo():
    """A recarga vencida do TTL fora da requisicao (Levi, 11/11/2026: "quando fica muito tempo aberto para de ler os
    dados, fica tudo branco"). Ate ali a 1a requisicao depois dos 10 min baixava as 106 abas DENTRO dela e sob o
    `_lock` (~15 s medidos no PC em 11/11; ~130 s em 08/10), e todas as outras da tela esperavam na fila: os quadros
    ficavam em branco e, atras do proxy, o pedido podia cair em 502/504. Agora a tela segue com a leitura de antes e
    a nova entra quando fica pronta. Falha = a carencia de sempre (COOLDOWN), sem tocar no que esta em memoria."""
    t0 = time.time()
    try:
        tok = _token()
        if _mesmo_banco(tok):           # o banco nao subiu de novo: nem baixa (09/12/2026)
            with _lock:
                _cache.update(ts=t0, erro=None, origem="api", proxima=0.0)
            return
        pacote = _baixa(tok)
        # O MESMO BD de antes não troca o workbook (09/12/2026, Levi: "Por que o dashboard tá demorando tanto para carregar
        # os dados?"). O BD_Thopen muda poucas vezes por dia (a subida da noite, uma edição), mas a recarga vem a cada
        # 10 min, e o workbook novo, mesmo igual, refazia o índice dentro do pedido e esfriava toda conta guardada sobre
        # ele (`_wb`, `_state["mtime"]`). Medido no PC com o mesmo dado: a tela quente abria em 0,09 s, logo depois da
        # recarga igual em 4,07 s, mais 6 s de processador para montar o workbook. Igual: só a hora da leitura anda.
        ass = _assinatura(pacote)
        with _lock:
            igual = _cache["wb"] is not None and ass == _cache["assinatura"]
            if igual:
                _cache.update(ts=t0, erro=None, origem="api", proxima=0.0)
        if igual:
            print("[fonte_api] %s igual ao de antes (%.1fs, em segundo plano): segue o mesmo workbook"
                  % (WORKBOOK, time.time() - t0), flush=True)
            return
        wb = _workbook_de(pacote)
        with _lock:
            _cache.update(ts=t0, wb=wb, erro=None, origem="api", proxima=0.0, assinatura=ass)
        print("[fonte_api] %s: %d aba(s) em %.1fs (em segundo plano)"
              % (WORKBOOK, len(wb.sheetnames), time.time() - t0), flush=True)
        _grava_cache(pacote, t0)
    except Exception as e:      # noqa: BLE001 — a tela segue com o que ja tinha
        with _lock:
            _cache["erro"] = "%s: %s" % (type(e).__name__, e)
            _cache["proxima"] = time.time() + COOLDOWN
        print("[fonte_api] FALHOU em segundo plano (%s)" % _cache["erro"], flush=True)
    finally:
        with _lock:
            _cache["recarregando"] = False


def workbook(forcar=False):
    """Workbook em memoria vindo da API. Se ela nao responder, devolve a ultima leitura boa —
    da memoria, ou do cache em disco quando o processo acabou de subir. None so' quando nao ha'
    nem uma coisa nem outra — e ai' o dashboard nao tem o que servir, e diz isso na cara.

    Vencido o TTL com um workbook em memoria, a recarga vai para segundo plano e a requisicao leva o de antes
    (`_recarrega_em_fundo`, 11/11/2026). So espera a rede quem nao tem nada (a subida) e o Atualizar (`forcar`)."""
    with _lock:
        agora = time.time()
        if not forcar and _cache["wb"] is not None and (agora - _cache["ts"]) < TTL:
            return _cache["wb"]
        if not forcar and _cache["wb"] is not None:
            if not _cache["recarregando"] and agora >= _cache["proxima"]:
                _cache["recarregando"] = True
                threading.Thread(target=_recarrega_em_fundo, name="bd_thopen_recarga", daemon=True).start()
            return _cache["wb"]
        # CARENCIA depois de uma falha: sem ela, com a API PENDURADA (nao recusando, pendurada)
        # cada acesso do usuario pagaria 3 tentativas x 30 s = 90 s antes de mostrar a tela. Com
        # a carencia, a primeira falha custa isso e as seguintes sao instantaneas pelo cache.
        if not forcar and _cache["wb"] is not None and agora < _cache["proxima"]:
            return _cache["wb"]
        tok = _token()
        try:
            t0 = time.time()
            pacote = _baixa(tok)
            ass = _assinatura(pacote)
            if _cache["wb"] is not None and ass == _cache["assinatura"]:     # o Atualizar com o mesmo BD
                _cache.update(ts=agora, erro=None, origem="api", proxima=0.0)
                return _cache["wb"]
            wb = _workbook_de(pacote)
            _cache.update(ts=agora, wb=wb, erro=None, origem="api", proxima=0.0, assinatura=ass)
            print("[fonte_api] %s: %d aba(s) em %.1fs"
                  % (WORKBOOK, len(wb.sheetnames), time.time() - t0), flush=True)
            _grava_cache(pacote, agora)
            return wb
        except Exception as e:
            _cache["erro"] = "%s: %s" % (type(e).__name__, e)
            _cache["proxima"] = time.time() + COOLDOWN
            print("[fonte_api] FALHOU (%s)" % _cache["erro"], flush=True)
            if _cache["wb"] is not None:
                return _cache["wb"]      # segue com o que ja' estava carregado
            d = _le_cache()
            if d:
                wb = _workbook_de(d["pacote"])
                _cache["assinatura"] = _assinatura(d["pacote"])
                # ts do CACHE, nao de agora: a tela mostra a idade real do dado. Mentir sobre
                # frescor e' pior do que ficar sem dado.
                _cache.update(ts=d["ts"], wb=wb, origem="cache")
                print("[fonte_api] subiu pelo CACHE EM DISCO de %s"
                      % time.strftime("%d/%m %H:%M", time.localtime(d["ts"])), flush=True)
                return wb
            return None


def invalidar():
    with _lock:
        _cache.update(ts=0.0, proxima=0.0)   # o botao Atualizar ignora a carencia


def estado():
    return {"ttl": TTL, "carregado_em": _cache["ts"], "origem": _cache["origem"],
            "idade": (time.time() - _cache["ts"]) if _cache["ts"] else None,
            "abas": len(_cache["wb"].sheetnames) if _cache["wb"] is not None else 0,
            "erro": _cache["erro"], "base": BASE, "workbook": WORKBOOK,
            "cache": CACHE if os.path.exists(CACHE) else None}
