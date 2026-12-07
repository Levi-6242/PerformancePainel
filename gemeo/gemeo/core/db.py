# gemeo/gemeo/core/db.py
"""Acesso ao banco do gemeo: SQLite EMBUTIDO — um arquivo, sem servidor, sem DBA (decisao do Levi em 03/09/2026, para
nao depender de ninguem criar schema). Migracoes em SQL puro e os poucos upserts que valem regra.

Convencoes que o resto do codigo assume:
- todo instante e texto ISO 8601 em UTC ('2026-09-01T12:00:00+00:00'); datetime AWARE entra e sai sozinho (adapters e
  converters); naive e erro em voz alta; colunas de expressao pedem alias '"x [TIMESTAMP]"' para voltar como datetime;
- dict/list entram como JSON e colunas declaradas JSON voltam como dict; BOOLEAN volta como bool; DATE como date;
- os '%s' do estilo psycopg2 sao traduzidos para '?' no cursor, entao o SQL do projeto continua o mesmo de antes;
- WAL + busy_timeout: ingest, modelar e app abrem conexoes PROPRIAS ao mesmo arquivo (uma por thread)."""
from __future__ import annotations
import datetime as dt
import json
import os
import sqlite3
import time
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd

PASTA_MIGRACOES = Path(__file__).resolve().parents[2] / "migrations"
UTC = dt.timezone.utc
_AGORA_SQL = "strftime('%Y-%m-%dT%H:%M:%S+00:00','now')"
# "database is locked" na subida de 11/09/2026: pg, sunop, cadastro e apipv disputando o arquivo na largada. WAL + busy_timeout de
# 30 s nao bastam — a fila do SQLite nao e justa e quem perde nao espera de novo. Quem escreve leva grande desfaz, espera e repete.
TENTATIVAS_LOCK, PAUSA_LOCK_S = 6, 10.0


def caminho_padrao() -> Path:
    """Fora de pasta sincronizada: OneDrive + SQLite = arquivo subido pela metade e lock preso (ja nos machucou)."""
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "GridCo" / "gemeo" / "gemeo.sqlite"


# ── tipos: o que entra e o que sai ───────────────────────────────────────────
def _adapta_datetime(v: dt.datetime) -> str:
    if v.tzinfo is None or v.utcoffset() is None:
        raise ValueError(f"datetime sem fuso nao entra no banco: {v!r} — tudo no gemeo e aware em UTC")
    return v.astimezone(UTC).isoformat()


def _converte_timestamp(b: bytes) -> dt.datetime:
    s = b.decode()
    d = dt.datetime.fromisoformat(s.replace(" ", "T"))
    return d if d.tzinfo else d.replace(tzinfo=UTC)


sqlite3.register_adapter(dt.datetime, _adapta_datetime)
sqlite3.register_adapter(pd.Timestamp, _adapta_datetime)
sqlite3.register_adapter(dt.date, lambda d: d.isoformat())
sqlite3.register_adapter(dict, lambda d: json.dumps(d, ensure_ascii=False, default=str))
sqlite3.register_adapter(list, lambda d: json.dumps(d, ensure_ascii=False, default=str))
for _t in (np.float16, np.float32, np.float64):
    sqlite3.register_adapter(_t, float)
for _t in (np.int8, np.int16, np.int32, np.int64, np.uint8, np.uint16, np.uint32, np.uint64):
    sqlite3.register_adapter(_t, int)
sqlite3.register_adapter(np.bool_, int)
sqlite3.register_converter("TIMESTAMP", _converte_timestamp)
sqlite3.register_converter("DATE", lambda b: dt.date.fromisoformat(b.decode()))
sqlite3.register_converter("BOOLEAN", lambda b: b.decode().strip().lower() in ("1", "true", "t", "sim"))
sqlite3.register_converter("JSON", lambda b: json.loads(b.decode()) if b else {})


def _traduz(sql: str) -> str:
    """'%s' do psycopg2 -> '?', e '%%' -> '%'. So mexe quando ha '%s'/'%%'; SQL sem parametros passa intacto."""
    if "%s" in sql or "%%" in sql:
        return sql.replace("%%", "\x00").replace("%s", "?").replace("\x00", "%")
    return sql


class Cursor(sqlite3.Cursor):
    """Cursor com `with` (o sqlite3 nao tem) e com a traducao dos placeholders."""
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def execute(self, sql, params=None):                      # noqa: D102
        return super().execute(_traduz(sql)) if params is None else super().execute(_traduz(sql), params)

    def executemany(self, sql, seq):                          # noqa: D102
        return super().executemany(_traduz(sql), seq)


class Conexao(sqlite3.Connection):
    def cursor(self, factory=Cursor):                         # noqa: D102
        return super().cursor(factory)


def conectar(caminho: str | os.PathLike):
    p = Path(caminho)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p), factory=Conexao, detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES, timeout=30)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def status(conn) -> dict:
    """O que `gemeo migrate` imprime: onde esta o arquivo, tamanho e tabelas."""
    with conn.cursor() as cur:
        cur.execute("PRAGMA database_list")
        arq = next((r[2] for r in cur.fetchall() if r[1] == "main"), "?")
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")
        tabelas = [r[0] for r in cur.fetchall()]
    tam = os.path.getsize(arq) / 1e6 if arq and os.path.exists(arq) else 0.0
    return {"arquivo": arq, "tamanho_mb": round(tam, 1), "tabelas": tabelas, "sqlite": sqlite3.sqlite_version}


def migrar(conn, pasta: Path | None = None) -> list[str]:
    """Aplica em ordem os .sql ainda nao registrados em schema_migrations. Idempotente."""
    pasta = pasta or PASTA_MIGRACOES
    with conn.cursor() as cur:
        cur.execute(f"CREATE TABLE IF NOT EXISTS schema_migrations (nome TEXT PRIMARY KEY, aplicada_em TIMESTAMP NOT NULL DEFAULT ({_AGORA_SQL}))")
        cur.execute("SELECT nome FROM schema_migrations")
        feitas = {r[0] for r in cur.fetchall()}
        aplicadas = []
        for arq in sorted(pasta.glob("*.sql")):
            if arq.name in feitas:
                continue
            cur.executescript(arq.read_text(encoding="utf-8"))
            cur.execute("INSERT INTO schema_migrations (nome) VALUES (?)", (arq.name,))
            aplicadas.append(arq.name)
    conn.commit()
    return aplicadas


# O espaço do gêmeo (07/12/2026, Levi: "Queria uma revisão geral no gêmeo, pq caralhos ocupa tanto espaço?"). Um mês das
# 25 usinas eram 3,3 GB de `leitura` (31 milhões de linhas, 61% corrente de string a cada 15 min), e 37,5% delas da noite:
# corrente zero, tracker parado. O modelo, os eventos e a calibração só olham o sol (gate, eventos, calibrar), e o modelar
# refaz só os últimos `job.DIAS_CONTEXTO` (3) dias. Então a noite das medidas de equipamento sai depois de NOITE_APOS_DIAS,
# e o bruto inteiro depois de `[retencao] leitura_dias` (60: a calibração usa 45). As estações ficam 24 h: a POA congelada
# a noite inteira (a Ibaté 2 em 302 W/m²) é o que denuncia o sensor. Apagar não diminui o arquivo (o SQLite reaproveita as
# páginas): para devolver o disco, o VACUUM do runbook.
MEDIDAS_NOITE = ("i_string", "p_ac", "e_dia", "angulo", "angulo_alvo", "estado")
NOITE_DE_MIN, NOITE_ATE_MIN = 20 * 60, 4 * 60 + 30     # das 20:00 às 04:30 na hora da usina: folga para o sol do Sul
NOITE_APOS_DIAS = 4                                    # os 3 dias que o modelar refaz e mais um de folga


def _como_dt(v) -> dt.datetime | None:
    if v is None:
        return None
    if isinstance(v, dt.datetime):
        return v if v.tzinfo else v.replace(tzinfo=UTC)
    return dt.datetime.fromisoformat(str(v).replace(" ", "T")).astimezone(UTC)


def _ts_mais_antigo(conn) -> dt.datetime | None:
    with conn.cursor() as cur:
        cur.execute("SELECT min(ts) FROM leitura")
        return _como_dt(cur.fetchone()[0])


def retencao(conn, dias: int = 60) -> int:
    """Bruto por `dias`; cascata, perdas, eventos e modelo ficam para sempre. Devolve linhas apagadas. Apaga UM DIA por
    transação: de uma vez, a primeira passada depois de baixar de 90 para 60 dias seguraria o banco por minutos e as
    outras fontes cairiam em 'database is locked'."""
    limite = dt.datetime.now(UTC) - dt.timedelta(days=dias)
    d = _ts_mais_antigo(conn)
    total = 0
    while d is not None and d < limite:
        fim = min(d.replace(hour=0, minute=0, second=0, microsecond=0) + dt.timedelta(days=1), limite)

        def _apaga(a=d, b=fim):
            with conn.cursor() as cur:
                cur.execute("DELETE FROM leitura WHERE ts >= %s AND ts < %s", (a, b))
                n = cur.rowcount
            conn.commit()
            return int(n)
        total += com_retentativa_de_lock(conn, _apaga)
        d = fim
    return total


def limpar_noite(conn, apos_dias: int = NOITE_APOS_DIAS, agora: dt.datetime | None = None) -> int:
    """Apaga as leituras da noite (MEDIDAS_NOITE, das 20:00 às 04:30 na hora de cada usina) dos dias UTC mais velhos que
    `apos_dias`, um dia e uma usina por transação. O `estado` "noite.limpa_ate" guarda até onde foi: cada passada só faz
    os dias novos. Devolve linhas apagadas."""
    from zoneinfo import ZoneInfo
    agora = agora or dt.datetime.now(UTC)
    ate = (agora - dt.timedelta(days=apos_dias)).replace(hour=0, minute=0, second=0, microsecond=0)
    marca = ler_estado(conn, "noite.limpa_ate")
    d = _como_dt(marca) if marca else _ts_mais_antigo(conn)
    if d is None:
        return 0
    d = d.replace(hour=0, minute=0, second=0, microsecond=0)
    with conn.cursor() as cur:
        cur.execute("SELECT id, tz FROM usina")
        usinas = [(int(i), tz or "America/Sao_Paulo") for i, tz in cur.fetchall()]
    meds = ",".join(["%s"] * len(MEDIDAS_NOITE))
    # o minuto do dia na hora da usina, do texto ISO em UTC ("2026-09-01T23:15:00+00:00"): hora * 60 + minuto + fuso
    local = "(((CAST(substr(ts,12,2) AS INTEGER) * 60 + CAST(substr(ts,15,2) AS INTEGER) + %s) %% 1440) + 1440) %% 1440"
    sql = (f"DELETE FROM leitura WHERE equipamento_id IN (SELECT id FROM equipamento WHERE usina_id=%s) "
           f"AND medida IN ({meds}) AND ts >= %s AND ts < %s AND ({local} >= %s OR {local} < %s)")
    total = 0
    while d < ate:
        prox = d + dt.timedelta(days=1)
        for uid, tz in usinas:
            try:
                off = int(d.astimezone(ZoneInfo(tz)).utcoffset().total_seconds() // 60)
            except Exception:                               # noqa: BLE001 — fuso desconhecido: o de Brasília
                off = -180

            def _apaga(u=uid, o=off, a=d, b=prox):
                with conn.cursor() as cur:
                    cur.execute(sql, (u, *MEDIDAS_NOITE, a, b, o, NOITE_DE_MIN, o, NOITE_ATE_MIN))
                    n = cur.rowcount
                conn.commit()
                return int(n)
            total += com_retentativa_de_lock(conn, _apaga)
        gravar_estado(conn, "noite.limpa_ate", prox.isoformat())
        d = prox
    return total


# As medidas do CHECK da tabela `leitura`, na mesma ordem do schema. Existem aqui porque a PK e
# (equipamento_id, medida, ts): consulta que fixa as TRES usa busca, consulta que fixa so o
# equipamento varre todas as medidas daquele equipamento. Ver SQL_ULTIMA_LEITURA em app/consultas.py.
# Um teste garante que esta lista e o CHECK do schema nao se separem (medida nova esquecida aqui
# faria a ultima leitura devolver carimbo velho sem erro nenhum).
MEDIDAS = ("poa", "ghi", "temp_modulo", "temp_ar", "vento", "p_ac", "e_dia",
           "i_string", "angulo", "angulo_alvo", "estado")


def analisar(conn) -> bool:
    """Reescreve `sqlite_stat1` (ANALYZE). Roda junto da retencao, uma vez por dia.

    17/09/2026: o banco de producao viveu tres meses SEM estatistica nenhuma. Com 17,3 M linhas em
    `leitura` o otimizador escolhia plano no escuro e a Frota levava 50,1 s — o proxy da plataforma
    (timeout=30) devolvia ReadTimeout e parecia servico fora do ar. Depois do ANALYZE: 2,5 s. O
    EXPLAIN QUERY PLAN e o MESMO antes e depois; o que muda e o custo estimado, entao ler so o plano
    nao denuncia o problema.

    Nao se mantem sozinho: a migracao 0003/0004 recriou tabelas e derrubou tudo de novo (37 s ->
    2,7 s depois de reanalisar). Por isso e rotina diaria, nao socorro manual. Leva ~70 s no banco
    cheio e nao muda schema nem dado, so estatistica."""
    try:
        with conn.cursor() as cur:
            cur.execute("ANALYZE")
        conn.commit()
        return True
    except Exception:                                   # noqa: BLE001 — manutencao nunca derruba o laco
        try:
            conn.rollback()
        except Exception:                               # noqa: BLE001
            pass
        return False


def manutencao_diaria(conn, dias: int = 60) -> str:
    """Retencao + noite + ANALYZE na mesma passada, uma vez por dia. Devolve a linha do log.

    Andam juntos de proposito: apagar milhoes de linhas e exatamente o que envelhece a estatistica
    que o `analisar` reescreve."""
    n = retencao(conn, dias)
    m = limpar_noite(conn)
    ok = analisar(conn)
    return (f"retencao: {n} leituras com mais de {dias} dias apagadas; noite: {m} leituras da noite apagadas; "
            f"ANALYZE {'ok' if ok else 'FALHOU'}")


def reivindicar_manutencao(conn, dia: dt.date) -> bool:
    """A manutenção roda uma vez por dia, na PRIMEIRA thread de coleta que chegar às 03 UTC. Até 07/12/2026 cada thread
    (pg, sunop, apipv, plat, cadastro) rodava a sua, a mesma retenção e o mesmo ANALYZE até seis vezes, disputando o banco.
    O INSERT que só troca quando o dia é outro é atômico no SQLite: uma thread ganha, as outras seguem."""
    def _tenta():
        with conn.cursor() as cur:
            cur.execute(f"INSERT INTO estado (chave, valor) VALUES ('manutencao.dia', %s) ON CONFLICT (chave) DO UPDATE "
                        f"SET valor=excluded.valor, atualizado_em={_AGORA_SQL} WHERE estado.valor <> excluded.valor",
                        (dia.isoformat(),))
            n = cur.rowcount
        conn.commit()
        return n == 1
    return com_retentativa_de_lock(conn, _tenta)


def com_retentativa_de_lock(conn, fn, tentativas: int | None = None, pausa_s: float | None = None):
    """Roda `fn()`; em 'database is locked' desfaz a transacao, espera e tenta de novo; qualquer outro erro sobe na hora e o
    lock tambem sobe depois da ultima tentativa. O ingestor da API PV perdeu o primeiro INSERT da vida assim (11/09/2026);
    o cadastro, o UPDATE de pai_id enquanto a fonte plat gravava 17 mil angulos (12/09). Os padroes sao lidos na chamada
    (nao na definicao) para os testes poderem zerar a pausa."""
    tentativas = TENTATIVAS_LOCK if tentativas is None else tentativas
    pausa_s = PAUSA_LOCK_S if pausa_s is None else pausa_s
    for i in range(1, tentativas + 1):
        try:
            return fn()
        except sqlite3.OperationalError as e:
            if "locked" not in str(e).lower() or i == tentativas:
                raise
            conn.rollback()
            time.sleep(pausa_s)


def upsert_leituras(conn, linhas: Iterable[tuple[int, str, dt.datetime, float | None]]) -> int:
    """Grava (equipamento, medida, ts, valor). Valor None e DESCARTADO antes de chegar ao banco — e a
    propriedade 'vazio nunca sobrescreve'. Na colisao, o valor novo vence (correcao tardia da fonte)."""
    validas = [(e, m, ts, float(v)) for e, m, ts, v in linhas if v is not None]
    if not validas:
        return 0

    def _grava():
        with conn.cursor() as cur:
            cur.executemany("INSERT INTO leitura (equipamento_id, medida, ts, valor) VALUES (%s,%s,%s,%s) "
                            "ON CONFLICT (equipamento_id, medida, ts) DO UPDATE SET valor = excluded.valor", validas)
        conn.commit()
        return len(validas)
    return com_retentativa_de_lock(conn, _grava)


def registrar_ingest_run(conn, fonte: str, usina_id: int | None, ini: dt.datetime, fim: dt.datetime, status: str,
                         n_linhas: int = 0, n_requisicoes: int = 0, duracao_s: float = 0.0,
                         cobertura: float = 0.0, erro: str | None = None) -> int:
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO ingest_run (fonte, usina_id, ini, fim, status, n_linhas, n_requisicoes, duracao_s, cobertura, erro) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
            (fonte, usina_id, ini, fim, status, n_linhas, n_requisicoes, duracao_s, cobertura, erro))
        rid = cur.fetchone()[0]
    conn.commit()
    return rid


def marca_dagua(conn, usina_id: int, tipos: tuple[str, ...] | None = None) -> dt.datetime | None:
    """Maior ts da usina — ou so dos equipamentos de `tipos`. Duas fontes na mesma usina (12/09/2026: inversores pela API PV,
    trackers pela PV Plataforma) precisam cada uma da marca dos SEUS equipamentos, senao uma empurra a marca da outra."""
    sql = 'SELECT max(l.ts) AS "ts [TIMESTAMP]" FROM leitura l JOIN equipamento e ON e.id = l.equipamento_id WHERE e.usina_id = %s'
    params: list = [usina_id]
    if tipos:
        sql += " AND e.tipo IN (" + ",".join(["%s"] * len(tipos)) + ")"
        params += list(tipos)
    with conn.cursor() as cur:
        cur.execute(sql, tuple(params))
        return cur.fetchone()[0]


def requisicoes_hoje(conn, fonte: str, dia_utc: dt.date) -> int:
    ini = dt.datetime.combine(dia_utc, dt.time.min, tzinfo=UTC)
    with conn.cursor() as cur:
        cur.execute("SELECT coalesce(sum(n_requisicoes),0) FROM ingest_run WHERE fonte=%s AND criado_em >= %s AND criado_em < %s",
                    (fonte, ini, ini + dt.timedelta(days=1)))
        return int(cur.fetchone()[0])


def ler_estado(conn, chave: str) -> str | None:
    with conn.cursor() as cur:
        cur.execute("SELECT valor FROM estado WHERE chave=%s", (chave,))
        r = cur.fetchone()
        return r[0] if r else None


def gravar_estado(conn, chave: str, valor: str) -> None:
    with conn.cursor() as cur:
        cur.execute(f"INSERT INTO estado (chave, valor) VALUES (%s,%s) ON CONFLICT (chave) DO UPDATE SET valor=excluded.valor, atualizado_em={_AGORA_SQL}",
                    (chave, valor))
    conn.commit()
