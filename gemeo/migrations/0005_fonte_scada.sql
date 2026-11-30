-- 0005 (30/11/2026): a fonte `scada` — o SCADA da Grid (scadaGridco), lido pela Plataforma de Performance
-- (Levi, 30/11/2026: "ok, começa com Irecê 2 e CPP100, com o aviso"). A Irecê 2 entra inteira por ela; a CPP100 segue
-- `sunop` (só os inversores vêm do SCADA, pelo `scada_ref` do config.toml) e nao precisa disto.
-- O CHECK do SQLite nao se altera em lugar: recria `usina` com a lista ampliada, preservando ids, UNIQUE e a sequencia.
-- Diferente da 0002/0004, aqui a tabela e PAI de quase todas (equipamento, alias, ingest_run, modelo, cascata_dia,
-- evento, meta_mes): com foreign_keys=ON (o db.conectar liga) o DROP faria o DELETE implicito e recusaria. O roteiro e o
-- da doc do SQLite ("Making Other Kinds Of Table Schema Changes"): desliga as chaves FORA da transacao (o executescript
-- fecha a pendente antes de rodar), troca a tabela, confere e religa. A tabela nova se chama usina_novo e ninguem a
-- referencia: o RENAME nao reescreve as chaves das filhas, que seguem apontando para `usina` pelo nome.
PRAGMA foreign_keys=OFF;
BEGIN;
CREATE TABLE usina_novo (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  codigo        TEXT NOT NULL UNIQUE,            -- 'MRO100', 'Santarem 1'
  nome          TEXT NOT NULL,
  fonte         TEXT NOT NULL CHECK (fonte IN ('pg','sunop','axis','apipv','solaredge','owen','scada')),
  fonte_ref     TEXT NOT NULL,                   -- pid no PG, nome na SunOp, id na API PV, chave no SCADA da Grid
  cliente       TEXT,
  lat           REAL, lon REAL,
  tz            TEXT NOT NULL DEFAULT 'America/Sao_Paulo',
  kwp_dc        REAL, kw_ac REAL,
  n_inversores  INTEGER,
  full_om       BOOLEAN NOT NULL DEFAULT 0,
  ativo         BOOLEAN NOT NULL DEFAULT 1,
  criado_em     TIMESTAMP NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S+00:00','now')),
  UNIQUE (fonte, fonte_ref)
);
INSERT INTO usina_novo (id, codigo, nome, fonte, fonte_ref, cliente, lat, lon, tz, kwp_dc, kw_ac, n_inversores, full_om, ativo, criado_em)
  SELECT id, codigo, nome, fonte, fonte_ref, cliente, lat, lon, tz, kwp_dc, kw_ac, n_inversores, full_om, ativo, criado_em FROM usina;
-- a sequencia da antiga vale para a nova: usina apagada nao devolve o id a ninguem
UPDATE sqlite_sequence SET seq = (SELECT max(seq) FROM sqlite_sequence WHERE name IN ('usina', 'usina_novo'))
  WHERE name = 'usina_novo';
DROP TABLE usina;
ALTER TABLE usina_novo RENAME TO usina;
COMMIT;
PRAGMA foreign_key_check;
PRAGMA foreign_keys=ON;
