# gemeo/tests/test_core_db_migracao_0005.py
"""Migracao 0005 (30/11/2026): a fonte `scada` (o SCADA da Grid pela Plataforma de Performance; Levi: "ok, começa com
Irecê 2 e CPP100, com o aviso"). `usina` e a tabela PAI de quase todas: recria-la com as chaves ligadas apagaria ou
recusaria. Aqui: banco novo e banco com usinas, equipamentos, leituras e modelo, as chaves conferidas depois."""
import datetime as dt
import shutil
import sqlite3
from pathlib import Path

import pytest

from gemeo.core import db

UTC = dt.timezone.utc


def _ate_0004(tmp_path: Path):
    pasta = tmp_path / "ate_0004"
    pasta.mkdir()
    for arq in sorted(db.PASTA_MIGRACOES.glob("*.sql")):
        if arq.name < "0005":
            shutil.copy(arq, pasta / arq.name)
    return pasta


def _fk(conn):
    with conn.cursor() as cur:
        cur.execute("PRAGMA foreign_keys")
        ligadas = cur.fetchone()[0]
        cur.execute("PRAGMA foreign_key_check")
        return ligadas, cur.fetchall()


def test_banco_novo_aceita_a_fonte_scada(conn):
    with conn.cursor() as cur:
        cur.execute("INSERT INTO usina (codigo, nome, fonte, fonte_ref, tz) VALUES ('T5','Teste 5','scada','irece_2','America/Bahia') "
                    "RETURNING id")
        assert cur.fetchone()[0]
        with pytest.raises(sqlite3.IntegrityError):
            cur.execute("INSERT INTO usina (codigo, nome, fonte, fonte_ref) VALUES ('T6','Teste 6','inventada','x')")
    conn.rollback()
    assert _fk(conn)[0] == 1


def test_banco_com_usinas_mantem_ids_filhas_e_chaves(tmp_path):
    c = db.conectar(tmp_path / "velho.sqlite")
    assert "0005_fonte_scada.sql" not in db.migrar(c, _ate_0004(tmp_path))
    with c.cursor() as cur:
        cur.execute("INSERT INTO usina (codigo, nome, fonte, fonte_ref, tz, kwp_dc) VALUES ('CPP100','CPP100','sunop','CPP100','America/Belem',4910) RETURNING id")
        cpp = cur.fetchone()[0]
        cur.execute("INSERT INTO usina (codigo, nome, fonte, fonte_ref) VALUES ('APAGADA','x','pg','99') RETURNING id")
        apagada = cur.fetchone()[0]
        cur.execute("DELETE FROM usina WHERE id=%s", (apagada,))                  # a sequencia ja passou deste id
        cur.execute("INSERT INTO equipamento (usina_id, tipo, codigo_fonte, nome_exibicao) VALUES (%s,'inversor','INV_1','Inversor 1.1') RETURNING id", (cpp,))
        inv = cur.fetchone()[0]
        cur.execute("INSERT INTO leitura (equipamento_id, medida, ts, valor) VALUES (%s,'p_ac',%s,250.0)", (inv, dt.datetime(2026, 11, 30, 15, tzinfo=UTC)))
        cur.execute("INSERT INTO modelo (usina_id, versao, parametros, ativo) VALUES (%s,'placa','{}',1)", (cpp,))
        cur.execute("INSERT INTO ingest_run (fonte, usina_id, ini, fim, status) VALUES ('sunop',%s,%s,%s,'ok')",
                    (cpp, dt.datetime(2026, 11, 30, 14, tzinfo=UTC), dt.datetime(2026, 11, 30, 15, tzinfo=UTC)))
        with pytest.raises(sqlite3.IntegrityError):                               # antes da 0005: o CHECK recusa
            cur.execute("INSERT INTO usina (codigo, nome, fonte, fonte_ref) VALUES ('Irece 2','Irece 2','scada','irece_2')")
    c.commit()

    assert db.migrar(c) == ["0005_fonte_scada.sql"]
    assert _fk(c) == (1, [])                                                     # chaves religadas e nenhuma orfa
    with c.cursor() as cur:
        cur.execute("SELECT id, codigo, fonte, kwp_dc, tz FROM usina")
        assert cur.fetchall() == [(cpp, "CPP100", "sunop", 4910.0, "America/Belem")]
        cur.execute("SELECT e.usina_id, l.valor FROM leitura l JOIN equipamento e ON e.id=l.equipamento_id")
        assert cur.fetchall() == [(cpp, 250.0)]
        cur.execute("INSERT INTO usina (codigo, nome, fonte, fonte_ref, tz) VALUES ('Irece 2','Irece 2','scada','irece_2','America/Bahia') RETURNING id")
        assert cur.fetchone()[0] > apagada                                        # o id apagado nao volta
        with pytest.raises(sqlite3.IntegrityError):                               # a chave estrangeira segue valendo
            cur.execute("INSERT INTO equipamento (usina_id, tipo, codigo_fonte) VALUES (9999,'inversor','X')")
        with pytest.raises(sqlite3.IntegrityError):                               # e a usina com filha nao sai
            cur.execute("DELETE FROM usina WHERE id=%s", (cpp,))
    c.rollback()
    assert db.migrar(c) == []                                                     # idempotente
    c.close()
