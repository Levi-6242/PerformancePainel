# gemeo/gemeo/ingest/scada.py
"""Fonte `scada`: o SCADA da Grid (scadaGridco, o supervisorio da Automacao) lido pela Plataforma de Performance
(30/11/2026, Levi: "ok, começa com Irecê 2 e CPP100, com o aviso").

POR QUE PELA PLATAFORMA, e nao direto no supervisorio: a regra da Automacao e UMA chamada por vez, no mesmo servidor
que opera as usinas (le reles e inversores em tempo real). A plataforma ja le a telemetria de cada inversor de 30 em 30
min (a varredura das falhas) e a estacao de 15 em 15 (a ETM), e passou a GUARDAR o que leu num arquivo por usina e dia;
esta fonte le esse arquivo por `/api/gemeo/scada/<ref>`, com o mesmo segredo que a fonte `plat` usa (X-Gemeo-Senha).
Nenhum pedido ao supervisorio sai por causa do gemeo. O caminho e o mesmo da fonte `plat` (trackers da 2C, 21/09/2026).

DUAS FORMAS DE USINA:
- fonte `scada` (a Irecê 2, GreenYellow): inversores E estacao. Os inversores nascem do de-para do config
  (`[usinas.detalhe.<codigo>.inversores]`: nome do equipamento no supervisorio -> nome do cadastro), como na API PV; o
  `nome_exibicao` e o do cadastro, e e por ele que o cadastro poe o kWp de cada um (a GreenYellow nao tem "Equipamento
  Supervisório" na aba);
- HIBRIDA, `scada_ref` no config (a CPP100, Athon): os inversores e as strings (estas desde 07/12/2026). A estacao (ESTM) e
  os trackers seguem pela SunOp, que deixa de pedir os inversores e as strings (`sunop._tipos`). Os inversores sao os INV_N
  e as strings os INV_N.I_PVn que a SunOp ja criou: a
  plataforma manda o INV_N de cada um (o EQUIP_NAMES dela), e o historico segue no mesmo equipamento.

O QUE VEM: `p_ac` (kW) de cada inversor e `poa`/`ghi` (W/m2) da estacao, de 5 em 5 min (a media do balde); a temperatura
do modulo e a do ar so quando a estacao manda (a GreenYellow, pela doc de 11/11, nao manda: o esperado usa 25 graus e a
Analise avisa). Carimbo com o fuso escrito (-03:00); carimbo sem fuso e erro, nao suposicao (o "Z" falso da rota dos
trackers custou um cabecalho inteiro em plat.py).

JANELA: a plataforma grava os inversores de 07h a 18:30 (e uma vez depois, que fecha o dia). Fora de `JANELA` esta fonte
nao pergunta e nao registra nada — madrugada sem dado novo nao e falha (a mesma licao da SunOp em 03/09). A primeira volta
de cada dia reconcilia 24 h (o arquivo de ontem inteiro), o que fecha o buraco de um inversor que falhou numa volta."""
from __future__ import annotations
import datetime as dt
import json

import requests

from gemeo.core import tempo
from gemeo.core.modelos import UsinaRef
from gemeo.ingest.base import Busca, Ingestor, valor_valido

FUSO_SCADA = dt.timezone(dt.timedelta(hours=-3))      # o dia dos arquivos da plataforma e o das usinas no supervisorio
JANELA = ("07:00", "19:00")
MEDIDAS_ESTACAO = ("poa", "ghi", "temp_modulo", "temp_ar")


def scada_ref(cfg, usina: UsinaRef) -> str | None:
    """A chave da usina no SCADA da Grid: o `fonte_ref` da usina `scada`, ou o `scada_ref` do config (a hibrida)."""
    if usina.fonte == "scada":
        return str(usina.fonte_ref)
    det = (getattr(cfg, "usinas_detalhe", {}) or {}).get(usina.codigo, {}) or {}
    return str(det.get("scada_ref") or "").strip() or None


def ts_utc(texto) -> dt.datetime:
    """'2026-11-30T12:05:00-03:00' -> UTC. Sem fuso e erro: a rota promete o fuso escrito."""
    d = dt.datetime.fromisoformat(str(texto or ""))
    if d.tzinfo is None or d.utcoffset() is None:
        raise ValueError(f"carimbo sem fuso na rota do SCADA da Grid: {texto!r}")
    return d.astimezone(dt.timezone.utc)


def dias_da_janela(ini: dt.datetime, fim: dt.datetime) -> list[dt.date]:
    d, ultimo = ini.astimezone(FUSO_SCADA).date(), fim.astimezone(FUSO_SCADA).date()
    out = []
    while d <= ultimo:
        out.append(d)
        d += dt.timedelta(days=1)
    return out


def _num(v) -> float | None:
    if v is None or isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v)


def _serie(pontos, ini: dt.datetime, fim: dt.datetime):
    for par in pontos or ():
        try:
            ts, v = ts_utc(par[0]), _num(par[1])
        except (ValueError, TypeError, IndexError):
            continue
        if v is not None and ini < ts <= fim:
            yield ts, v


def equipamento_do_inversor(nome: str, codigos: dict, por_codigo: dict, por_nome: dict, hibrida: bool) -> int | None:
    """O inversor do gemeo: pelo codigo da fonte que ja o criou (INV_N da SunOp na hibrida, o nome do supervisorio na
    `scada`) e, sem ele, pelo nome do cadastro (o `nome_exibicao`)."""
    cod = (codigos or {}).get("sunop" if hibrida else "scada")
    if cod and cod in por_codigo:
        return por_codigo[cod]
    return por_nome.get(" ".join(str(nome or "").split()).lower())


def leituras_da_resposta(payload, por_codigo: dict, por_nome: dict, estacao_id: int | None, ini: dt.datetime,
                         fim: dt.datetime, hibrida: bool, por_string: dict | None = None) -> tuple[list[tuple], list[str]]:
    """-> (leituras em (ini, fim], equipamentos da plataforma sem par no gemeo). A estacao so entra com `estacao_id`.
    As strings (`strings`: {inversor: {n: serie}}) so na hibrida, no `INV_N.I_PVn` que a SunOp ja criou (`por_string`):
    a string n do supervisorio e o I_PVn da SunOp, o mesmo par da tabela de strings da Athon na plataforma (25/11/2026)."""
    if not isinstance(payload, dict):
        return [], []
    out: list[tuple] = []
    nao: list[str] = []
    codigos = payload.get("codigos") or {}
    for nome, pontos in (payload.get("inversores") or {}).items():
        eid = equipamento_do_inversor(nome, codigos.get(nome) or {}, por_codigo, por_nome, hibrida)
        if eid is None:
            nao.append(str(nome))
            continue
        out.extend((eid, "p_ac", ts, v) for ts, v in _serie(pontos, ini, fim))
    if hibrida and por_string:
        for nome, por_n in (payload.get("strings") or {}).items():
            inv = (codigos.get(nome) or {}).get("sunop")
            if not inv or not isinstance(por_n, dict):
                continue
            for n, pontos in por_n.items():
                eid = por_string.get(f"{inv}.I_PV{n}")
                if eid is None:
                    nao.append(f"{inv}.I_PV{n}")
                    continue
                out.extend((eid, "i_string", ts, v) for ts, v in _serie(pontos, ini, fim) if valor_valido("i_string", v))
    if estacao_id is not None:
        for medida in MEDIDAS_ESTACAO:
            out.extend((estacao_id, medida, ts, v) for ts, v in _serie((payload.get("estacao") or {}).get(medida), ini, fim)
                       if valor_valido(medida, v))
    return out, nao


class IngestorScada(Ingestor):
    fonte = "scada"
    # marca d'agua so dos inversores: na hibrida a estacao e os trackers sao da SunOp, e a marca deles empurraria a desta
    # (a regra de 12/09/2026, `db.marca_dagua`); na `scada` a estacao vem no mesmo pedido e a reconciliacao a completa
    tipos = ("inversor",)
    _reconciliado_em: dt.date | None = None

    def __init__(self, cfg, conn, usinas: list[UsinaRef], http=None):
        super().__init__(cfg, conn, usinas)
        self.http = http or requests.Session()
        self._veio = False

    def _hibrida(self, usina: UsinaRef) -> bool:
        return usina.fonte != "scada"

    def _get(self, usina: UsinaRef, ini_d: dt.date, fim_d: dt.date, timeout: int = 60) -> dict:
        senha = (getattr(self.cfg, "senha_app", "") or "").strip()
        base = (getattr(self.cfg, "plataforma_url", "") or "").rstrip("/")
        if not (senha and base):
            raise RuntimeError("falta GEMEO_SENHA ou PLATAFORMA_URL para ler o SCADA da Grid na plataforma")
        ref = scada_ref(self.cfg, usina)
        r = self.http.get(f"{base}/api/gemeo/scada/{ref}", headers={"X-Gemeo-Senha": senha, "accept": "application/json"},
                          params={"ini": ini_d.isoformat(), "fim": fim_d.isoformat()}, timeout=timeout)
        if r.status_code in (401, 403):
            self.disjuntor.abrir(f"HTTP {r.status_code}: a plataforma recusou o X-Gemeo-Senha")
            raise RuntimeError("a Plataforma de Performance recusou o segredo compartilhado: conferir GEMEO_SENHA "
                               "nos dois lados (gemeo.env e tokens.txt)")
        if r.status_code == 404:
            raise RuntimeError(f"usina {ref} fora do GEMEO_SG da plataforma (plataforma/app.py)")
        if r.status_code == 429 or r.status_code >= 500:
            self.disjuntor.abrir(f"HTTP {r.status_code} ao ler o SCADA da Grid na plataforma")
            raise RuntimeError(f"plataforma HTTP {r.status_code} em /api/gemeo/scada")
        j = r.json()
        # corpo sem `inversores` e erro explicito: um 200 com outra coisa matou a fonte plat calada por dois dias (19-21/09)
        if not isinstance(j, dict) or "inversores" not in j:
            corpo = str(j.get("error") or j)[:160] if isinstance(j, dict) else str(j)[:160]
            raise RuntimeError(f"resposta sem inversores da plataforma (HTTP {r.status_code}): {corpo}")
        return j

    def _mapa(self, usina: UsinaRef) -> tuple[dict, dict, int | None]:
        with self.conn.cursor() as cur:
            cur.execute("SELECT tipo, codigo_fonte, nome_exibicao, id FROM equipamento WHERE usina_id=%s AND ativo "
                        "AND tipo IN ('inversor','estacao')", (usina.id,))
            rows = cur.fetchall()
        por_codigo = {c: i for t, c, _n, i in rows if t == "inversor"}
        por_nome = {" ".join(str(n).split()).lower(): i for t, _c, n, i in rows if t == "inversor" and n}
        est = next((i for t, c, _n, i in rows if t == "estacao" and c == "ESTM"), None)
        return por_codigo, por_nome, est

    def _strings(self, usina: UsinaRef) -> dict:
        """As strings que a SunOp ja criou na hibrida ('INV_3.I_PV7' -> id). Na `scada` nao ha (a Irece 2 nao tem)."""
        with self.conn.cursor() as cur:
            cur.execute("SELECT codigo_fonte, id FROM equipamento WHERE usina_id=%s AND ativo AND tipo='string'", (usina.id,))
            return {c: i for c, i in cur.fetchall()}

    def descobrir(self, usina: UsinaRef) -> None:
        """Na `scada`: a estacao ('ESTM', como nas outras fontes) e os inversores do de-para do config, sem pedido nenhum.
        Na hibrida, nada: os inversores sao os da SunOp. Idempotente; o de-para que chegou depois preenche o nome."""
        if self._hibrida(usina):
            return None
        nomes = (getattr(self.cfg, "usinas_detalhe", {}).get(usina.codigo, {}) or {}).get("inversores") or {}

        def _grava():
            with self.conn.cursor() as cur:
                cur.execute("INSERT INTO equipamento (usina_id, tipo, codigo_fonte, atributos) VALUES (%s,'estacao','ESTM','{}') "
                            "ON CONFLICT (usina_id, tipo, codigo_fonte) DO NOTHING", (usina.id,))
                for n, (cod, nome) in enumerate(nomes.items(), 1):
                    cur.execute("INSERT INTO equipamento (usina_id, tipo, codigo_fonte, nome_exibicao, atributos) "
                                "VALUES (%s,'inversor',%s,%s,%s) ON CONFLICT (usina_id, tipo, codigo_fonte) DO NOTHING",
                                (usina.id, str(cod), nome, json.dumps({"numero": n})))
                    cur.execute("UPDATE equipamento SET nome_exibicao=%s WHERE usina_id=%s AND tipo='inversor' AND codigo_fonte=%s "
                                "AND (nome_exibicao IS NULL OR nome_exibicao='')", (nome, usina.id, str(cod)))
            self.conn.commit()
        self._db.com_retentativa_de_lock(self.conn, _grava)

    def buscar(self, usina: UsinaRef, ini: dt.datetime, fim: dt.datetime) -> Busca:
        por_codigo, por_nome, est = self._mapa(usina)
        hibrida = self._hibrida(usina)
        dias = dias_da_janela(ini, fim)
        payload = self._get(usina, dias[0], dias[-1])
        leituras, nao = leituras_da_resposta(payload, por_codigo, por_nome, None if hibrida else est, ini, fim, hibrida,
                                             por_string=self._strings(usina) if hibrida else None)
        if nao:
            print(f"[scada] {usina.codigo}: {len(nao)} equipamento(s) da plataforma sem par no gemeo: {', '.join(nao[:5])}",
                  flush=True)
        self._veio = self._veio or bool(leituras)
        return Busca(leituras=leituras, n_requisicoes=1)

    def ciclo(self, agora: dt.datetime | None = None, reconciliar: bool = False) -> list[int]:
        """O ciclo padrao, so com as usinas dentro de `JANELA` e a reconciliacao na 1a volta do dia (ver o cabecalho)."""
        agora = agora or dt.datetime.now(dt.timezone.utc)
        ativas = [u for u in self.usinas if tempo.dentro_janela_solar(agora, u.tz, JANELA)]
        if not ativas:
            return []
        dia = tempo.dia_local(agora, ativas[0].tz)
        reconciliar = reconciliar or self._reconciliado_em != dia
        todas, self.usinas, self._veio = self.usinas, ativas, False
        try:
            ids = super().ciclo(agora, reconciliar=reconciliar)
        finally:
            self.usinas = todas
        if reconciliar and self._veio:                  # so conta como feita se voltou com dado
            self._reconciliado_em = dia
        return ids
