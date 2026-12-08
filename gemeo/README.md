# Gêmeo Digital — Sombra Digital

Serviço separado da plataforma. Ver `docs/superpowers/specs/2026-09-03-gemeo-sombra-digital-design.md` (desenho) e `docs/runbook.md` (operação).

```
python -m pip install -e ".[dev]"
gemeo migrate | ingest | modelar | calibrar | app
python -m pytest -q
```

Segredos em `SECRETS_DIR/gemeo.env` (fora do OneDrive): SUNOP_API_TOKEN, GRIDCO_SQL_TOKEN, GEMEO_SENHA; opcionais GEMEO_DB_CAMINHO, POWERPLANTS_DSN (usinas pg), PV_PLAT_TOKEN_OEM (trackers das usinas apipv pela PV Plataforma, 7 dias) e PV_OEM_USERNAME/PV_OEM_PASSWORD (usinas apipv — conta oem@ da API PV Operation, as três da 2C).

Fontes: `pg` (PostgreSQL da Thopen), `sunop` (Athon), `apipv` (as três da 2C), `plat` (trackers da 2C pela plataforma) e,
desde 30/11/2026, `scada` — o SCADA da Grid **lido pela Plataforma de Performance** (`/api/gemeo/scada/<chave>`, com o
`GEMEO_SENHA`; o gêmeo nunca fala com o supervisório): a Irecê 2 inteira e os inversores e as strings da CPP100
(`scada_ref` no `config.toml`; a estação e os trackers dela seguem na SunOp). A fonte `scada` pede a migração 0005: depois do `git pull`,
`gemeo migrate` ANTES de reiniciar o ingest (roteiro em `deploy/linux/README.md`, item 7).

Banco: **SQLite embutido** (03/09/2026), um arquivo fora do OneDrive (`%LOCALAPPDATA%\GridCo\gemeo\gemeo.sqlite` por padrão). Sem servidor, sem DBA.

Deploy no servidor da T.I.: `deploy/README.md`. Operação do dia a dia: `docs/runbook.md`. Mudou lote/período/gate/fusão: `python -m tools.equivalencia` (spec §11).
