"""O espaço do gêmeo (07/12/2026, Levi: "Queria uma revisão geral no gêmeo, pq caralhos ocupa tanto espaço?").

Medido na cópia de setembro: um mês das 25 usinas = 3,3 GB de `leitura` (31 milhões de linhas), 37,5% delas da noite. E o
banco da API, que encheu o disco em 05/12, ainda recebia a `perda_dia` inteira (~68 mil linhas) de hora em hora. Decidido
com o Levi: parar a noite das medidas de equipamento, bruto por 60 dias, e o workbook só com o cadastro ("eu nem uso")."""
import datetime as dt
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from gemeo.core import config, db  # noqa: E402
from gemeo.modelar import publicar as pub  # noqa: E402

UTC = dt.timezone.utc


def _usina(conn, codigo, tz):
    with conn.cursor() as cur:
        cur.execute("INSERT INTO usina (codigo, nome, fonte, fonte_ref, tz) VALUES (%s,%s,'pg',%s,%s) RETURNING id", (codigo, codigo, codigo, tz))
        uid = cur.fetchone()[0]
        ids = {}
        for tipo, cod in (("string", "S1"), ("estacao", "E1"), ("tracker", "T1")):
            cur.execute("INSERT INTO equipamento (usina_id, tipo, codigo_fonte, ativo) VALUES (%s,%s,%s,1) RETURNING id", (uid, tipo, cod))
            ids[tipo] = cur.fetchone()[0]
    conn.commit()
    return uid, ids


def _le(conn, eid, medida):
    with conn.cursor() as cur:
        cur.execute("SELECT ts FROM leitura WHERE equipamento_id=%s AND medida=%s ORDER BY ts", (eid, medida))
        return [str(r[0])[:16].replace(" ", "T") for r in cur.fetchall()]


def test_a_noite_sai_dos_equipamentos_depois_de_4_dias_e_a_estacao_fica(conn):
    from semear import limpar_tudo
    limpar_tudo(conn)
    try:
        _, sp = _usina(conn, "SP1", "America/Sao_Paulo")        # UTC-3
        _, mt = _usina(conn, "MT1", "America/Cuiaba")           # UTC-4: a noite dela começa 1 h depois em UTC
        agora = dt.datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
        velho = dt.datetime(2026, 12, 1, tzinfo=UTC)            # 6 dias: a noite sai
        novo = dt.datetime(2026, 12, 5, tzinfo=UTC)             # 2 dias: o modelar ainda refaz, fica tudo
        linhas = []
        for base in (velho, novo):
            for h, m in ((22, 0), (23, 15), (7, 30), (8, 0), (15, 0)):
                ts = base.replace(hour=h, minute=m)
                for ids in (sp, mt):
                    linhas += [(ids["string"], "i_string", ts, 0.0), (ids["tracker"], "angulo", ts, 0.0), (ids["estacao"], "poa", ts, 0.0)]
        db.upsert_leituras(conn, linhas)

        n = db.limpar_noite(conn, agora=agora)

        # SP (UTC-3): 22:00 UTC = 19:00 (fica), 23:15 = 20:15 (sai), 07:30 = 04:30 (fica: a noite vai até 04:30), 08:00 = 05:00
        assert _le(conn, sp["string"], "i_string")[:4] == ["2026-12-01T07:30", "2026-12-01T08:00", "2026-12-01T15:00",
                                                           "2026-12-01T22:00"]
        # MT (UTC-4): 23:15 UTC = 19:15 (fica), 07:30 = 03:30 (sai), 08:00 = 04:00 (sai)
        assert _le(conn, mt["tracker"], "angulo")[:3] == ["2026-12-01T15:00", "2026-12-01T22:00", "2026-12-01T23:15"]
        assert len(_le(conn, sp["estacao"], "poa")) == 10                        # a estação fica 24 h (o sensor congelado)
        assert len(_le(conn, sp["string"], "i_string")) == 4 + 5                 # os 2 dias recentes ficam inteiros
        assert n == 2 + 2 * 2                                                    # SP: string e tracker às 23:15; MT: os 2 x 2 da madrugada
        assert db.ler_estado(conn, "noite.limpa_ate").startswith("2026-12-03")
        assert db.limpar_noite(conn, agora=agora) == 0                           # a marca: a segunda passada não refaz nada
    finally:
        limpar_tudo(conn)


def test_a_retencao_apaga_o_velho_um_dia_por_vez(conn):
    from semear import limpar_tudo
    limpar_tudo(conn)
    try:
        _, ids = _usina(conn, "RET", "America/Sao_Paulo")
        hoje = dt.datetime.now(UTC).replace(hour=15, minute=0, second=0, microsecond=0)
        db.upsert_leituras(conn, [(ids["estacao"], "poa", hoje - dt.timedelta(days=d), 1.0) for d in (90, 75, 61, 59, 1)])
        assert db.retencao(conn, 60) == 3
        assert len(_le(conn, ids["estacao"], "poa")) == 2
    finally:
        limpar_tudo(conn)


def test_a_manutencao_roda_uma_vez_por_dia_numa_thread_so(conn):
    from semear import limpar_tudo
    limpar_tudo(conn)
    try:
        assert db.reivindicar_manutencao(conn, dt.date(2026, 12, 7)) is True
        assert db.reivindicar_manutencao(conn, dt.date(2026, 12, 7)) is False    # a segunda thread do dia segue
        assert db.reivindicar_manutencao(conn, dt.date(2026, 12, 8)) is True
    finally:
        limpar_tudo(conn)


def test_o_workbook_leva_so_o_cadastro(tmp_path):
    # o config.toml de verdade; os segredos, de mentira (o carregar exige os quatro)
    (tmp_path / "gemeo.env").write_text("\n".join(("POWERPLANTS_DSN=postgresql://l:l@h/p", "SUNOP_API_TOKEN=a",
                                                   "GRIDCO_SQL_TOKEN=b", "GEMEO_SENHA=c")) + "\n",
                                        encoding="utf-8")
    cfg = config.carregar(Path(__file__).resolve().parents[1] / "config.toml", secrets_dir=tmp_path)
    assert cfg.publicar_abas == ("usina", "equipamento", "alias", "modelo") and cfg.retencao_dias == 60
    tabs = {"usina": [["U"]], "modelo": [["M"]]}
    assert pub.abas_a_enviar(tabs, {}, dt.datetime(2026, 12, 7, tzinfo=UTC), 60) == ["usina", "modelo"]


def test_tabelas_nem_le_as_diarias_fora_das_abas(conn):
    from semear import limpar_tudo
    limpar_tudo(conn)
    t = pub.tabelas(conn, 90, ("usina", "equipamento", "alias", "modelo"))
    assert set(t) == {"usina", "equipamento", "alias", "modelo"}
    assert set(pub.tabelas(conn, 90)) == set(pub.CABECALHOS)                     # sem abas, todas (como antes)
