# gemeo/gemeo/ingest/cadastro.py
"""Cadastro e metas vindos da Gridco Performance API (BD_Performance). Rebaixa so se o updated_at do
workbook mudou — a mesma revalidacao barata do bd_api da plataforma."""
from __future__ import annotations
import json
import os
import re

import requests

from gemeo.core import alias as _alias
from gemeo.core import db as _db


def _get(http, base, token, caminho, params=None):
    r = http.get(f"{base}{caminho}", params=params, headers={"Accept": "application/json", "Authorization": f"Bearer {token}"}, timeout=90)
    r.raise_for_status()
    return r.json()


def linhas_da_aba(http, base: str, token: str, sheet_id: int, header_row: int) -> list[dict]:
    """Cada linha vira {header: valor}; linhas ate header_row sao cabecalho e saem. Pagina de 500."""
    out, off = [], 0
    while True:
        j = _get(http, base, token, f"/api/sheets/{sheet_id}/rows", {"offset": off, "limit": 500})
        rows = j.get("rows") or []
        for r in rows:
            if int(r.get("row_number") or 0) <= header_row:
                continue
            hs, vs = r.get("headers") or [], r.get("values") or []
            out.append({str(h).strip(): vs[i] if i < len(vs) else None for i, h in enumerate(hs) if str(h).strip()})
        if len(rows) < 500:
            return out
        off += 500


def _sim(v) -> bool:
    return str(v or "").strip().lower() in ("sim", "s", "true", "1")


# A estrutura do Nexus no lugar da aba Equipamentos (13/10/2026, Levi: "pode fazer todas as fases! vamos pra cima!"): a
# tela Base > Equipamentos das usinas do Nexus publica a visao `nexus_estrutura_usina · aba_equipamentos` (o formato da aba)
# das chaves marcadas "no lugar da aba", e esta leitura troca as linhas dessas chaves pelas da visao. A mesma regra da
# plataforma (plataforma/estrutura_nexus.py), do Nexus e do coletor: mudou la, muda aqui. ESTRUTURA_NEXUS=0 desliga.
# Desde o Modo de-para (20/10/2026) a visao leva "Código Fracttal" no fim (o ativo que o Nexus grava): aqui cada linha e um
# dicionario por nome de coluna, e o gemeo nao usa o codigo — a coluna a mais passa sem mudar nada (teste em
# tests/test_ingest_cadastro.py). Se um dia o gemeo precisar do ativo do Fracttal, e dela que ele sai.
NEXUS_LIVRO, NEXUS_ABA = "nexus_estrutura_usina", "aba_equipamentos"
# A FONTE UNICA (27/11/2026; Levi: "NAO PODE EXISTIR ABA ANTIGA, TUDO TEM QUE SER NOVO E INTERLIGAR"): o Nexus publica a
# visao TOTAL (todas as usinas, marcadas ou nao, sem comparar com a aba). Com ela inteira, o cadastro sai SO dela e a aba
# Equipamentos nem e lida; curta ou ilegivel, o caminho de antes. `ESTRUTURA_FONTE=aba` volta ao de antes. A mesma regra
# da plataforma (`plataforma/estrutura_nexus.py`): mudou la, muda aqui.
NEXUS_ABA_TOTAL = "aba_equipamentos_total"
TOTAL_MIN_LINHAS = 1500            # a de 27/11/2026 tem 2.662 linhas de 141 usinas
# a grafia que so a aba sabia, copiada dela uma vez em 27/11/2026 (a API PV e o Fracttal escrevem com espaco duplo)
GRAFIAS_FIXAS = {"Assis Chateaubriand Skid 1 (79)": "Assis Chateaubriand  Skid 1 (79)"}
FRACTTAL_FIXO = {("Belo Jardim (588)", "Thopen - Belo Jardim 1 - PE"): "Thopen - Belo Jardim  1 - PE",
                 ("MTS200", "Athon - Matões 2 - MA"): "Athon - Matões  2 - MA",
                 ("TIM100", "Athon - Timon 1 - MA"): "Athon -  Timon 1 - MA",
                 ("TIM200", "Athon - Timon 2 - MA"): "Athon -  Timon 2 - MA"}


def _usa_nexus() -> bool:
    return os.environ.get("ESTRUTURA_NEXUS", "1") != "0"


def _so_nexus_ligado() -> bool:
    return _usa_nexus() and os.environ.get("ESTRUTURA_FONTE", "nexus").strip().lower() == "nexus"


def so_nexus(total: list[dict]) -> list[dict]:
    """O cadastro so pelo Nexus: as linhas da visao total com a grafia fixa da chave e do Fracttal."""
    out = []
    for x in total or ():
        y = dict(x)
        for col in ("Usina Supervisório", "Usina"):
            g = GRAFIAS_FIXAS.get(" ".join(str(y.get(col) or "").split()))
            if g is not None:
                y[col] = g
        fr = FRACTTAL_FIXO.get((_chave_efetiva(x), " ".join(str(y.get("Usina Fractall") or "").split())))
        if fr is not None:
            y["Usina Fractall"] = fr
        out.append(y)
    return out


def _chave_efetiva(ln: dict) -> str:
    """A chave da linha como a plataforma a le: "Usina Supervisório" e, sem ela, "Usina"."""
    return " ".join(str(ln.get("Usina Supervisório") or "").split()) or " ".join(str(ln.get("Usina") or "").split())


def _tipo(eq) -> str:
    e = str(eq or "").strip()
    return ("ufv" if e.upper() == "UFV" else "ug" if e.upper().startswith("UG")
            else "inversor" if e.lower().startswith("inversor") else "")


def _grafias_da_aba(linhas: list[dict]) -> dict:
    """{nome com os espacos juntados: o nome como a aba o escreve}, so onde a aba escreve diferente (espaco duplo). A
    "Usina Supervisório" vence a "Usina". A mesma regra de plataforma/estrutura_nexus.py (`grafias_da_aba`)."""
    out = {}
    for col in ("Usina Supervisório", "Usina"):
        for x in linhas or ():
            v = x.get(col)
            if isinstance(v, str) and v.strip() and v.strip() != " ".join(v.split()):
                out.setdefault(" ".join(v.split()), v.strip())
    return out


def sobrepor_nexus(linhas: list[dict], visao: list[dict]) -> list[dict]:
    """As linhas da aba com as chaves da visao do Nexus trocadas: saem as de UFV, UG e inversor dessas chaves e entram as
    da visao. Sem visao, a aba como esta.

    A linha da visao HERDA a grafia da aba quando o nome bate com os espacos juntados (20/10/2026): o Nexus grava a chave
    "Assis Chateaubriand Skid 1 (79)" e a aba (e a API PV) escrevem "Assis Chateaubriand  Skid 1 (79)", com espaco duplo.
    O `separar_equipamentos` compara a "Usina Supervisório" crua com o piloto: com a grafia do Nexus, a usina marcada no
    lugar da aba saia do cadastro do gemeo. A mesma regra da plataforma (`estrutura_nexus.herda_grafia`).
    O "Usina Fractall" tambem herda, pela MESMA chave e com os espacos juntados batendo (2a revisao final, 21/10/2026): o
    gemeo guarda o nome do Fracttal da usina, e a "Thopen - Belo Jardim  1 - PE" (espaco duplo na aba e no Fracttal)
    chegava com os espacos juntados."""
    visao = [dict(x) for x in visao or () if _chave_efetiva(x)]
    chaves = {_chave_efetiva(x) for x in visao}
    if not chaves:
        return list(linhas or ())
    grafias = _grafias_da_aba(linhas)
    fracttal = {}
    for x in linhas or ():
        v = x.get("Usina Fractall")
        if isinstance(v, str) and v.strip():
            fracttal.setdefault((_chave_efetiva(x), " ".join(v.split())), v.strip())
    for x in visao:
        k = _chave_efetiva(x)
        for col in ("Usina Supervisório", "Usina"):
            g = grafias.get(" ".join(str(x.get(col) or "").split()))
            if g is not None:
                x[col] = g
        fr = fracttal.get((k, " ".join(str(x.get("Usina Fractall") or "").split())))
        if fr is not None:
            x["Usina Fractall"] = fr
    return [x for x in linhas or () if _chave_efetiva(x) not in chaves or not _tipo(x.get("Equipamento"))] + visao


def separar_equipamentos(linhas: list[dict], piloto: tuple[str, ...]) -> tuple[dict, dict]:
    """Aba Equipamentos → (usinas, inversores por usina), so para as usinas do piloto."""
    usinas: dict[str, dict] = {}
    invs: dict[str, list] = {}
    # A linha UFV vem SEM "Usina Supervisório" (so os inversores trazem), entao ela cairia para "Usina"
    # e a usina ficaria numa chave e os inversores em OUTRA — nas 18 do PG a UFV dava "Caxambu" e os
    # inversores "(292) Caxambu", e `aplicar_equipamentos`, que itera as usinas e busca `invs[cod]`,
    # nunca achava inversor nenhum. Nas tres da 2C isso nao aparecia porque la o supervisorio e igual
    # ao nome ("Araputanga"), e as duas chaves calhavam de coincidir. Este mapa fecha a diferenca:
    # "Usina" -> supervisorio usado pelas linhas de equipamento DAQUELA usina (22/09/2026).
    sup_da_usina = {}
    for ln in linhas:
        sup, usi = str(ln.get("Usina Supervisório") or "").strip(), str(ln.get("Usina") or "").strip()
        if sup and usi:
            sup_da_usina.setdefault(usi, sup)
    for ln in linhas:
        cod = (str(ln.get("Usina Supervisório") or "").strip()
               or sup_da_usina.get(str(ln.get("Usina") or "").strip())
               or str(ln.get("Usina") or "").strip())
        if cod not in piloto:
            continue
        eh_ufv = str(ln.get("Equipamento") or "").strip().upper() == "UFV"
        eh_agrupador = str(ln.get("Equipamento Parente") or "").strip().upper() == "UFV" and not str(ln.get("Equipamento Supervisório") or "").strip()
        if eh_ufv or eh_agrupador:
            # a UG (agrupador) so vale quando nao ha linha UFV: na Tupi a UG 02 (3402 kWp, 10 inversores) passava por cima da UFV (6804, 20)
            if eh_ufv or cod not in usinas:
                usinas[cod] = {"cliente": ln.get("Cliente"), "fracttal": ln.get("Usina Fractall"), "kwp": ln.get("Potência (kWp)"),
                               "n_inversores": ln.get("N de Inversores"), "full_om": _sim(ln.get("Full O&M")), "string_box": _sim(ln.get("String Box"))}
            continue
        codigo_fonte, nome = str(ln.get("Equipamento Supervisório") or "").strip(), ln.get("Equipamento")
        if not (codigo_fonte or nome):
            continue
        invs.setdefault(cod, []).append({"codigo_fonte": codigo_fonte, "nome": nome,
                                         "kwp": ln.get("Potência (kWp)"), "n_strings_esperadas": ln.get("Strings Ativas")})
    return usinas, invs


def separar_info_geral(linhas: list[dict], piloto: tuple[str, ...]) -> dict:
    """Aba Info Geral (cabecalho na linha 2): kWp TOTAL da usina, quantidade de inversores e trackers, cliente, P50 anual e,
    desde 12/09, LATITUDE/LONGITUDE (Levi: "preenchido no info_geral, colunas criadas"). E a fonte da placa da usina — a aba
    Equipamentos so lista PARTE dos inversores (03/09: MRO100 12 de 25, MTS100 4 de 40, CPP100 2 de 14), e somar o que ela tem
    dava metade do esperado. A coordenada e o que liga a posicao solar (fracao direta, horario solar) as usinas da SunOp."""
    def num(ln, k):
        v = ln.get(k)
        if isinstance(v, str):
            v = v.strip().replace(",", ".")       # coordenada digitada com virgula decimal ("-1,763717")
        try:
            return float(v) if v not in (None, "") else None
        except (TypeError, ValueError):
            return None
    out = {}
    for ln in linhas:
        cod = str(ln.get("Usina") or "").strip()
        if cod not in piloto:
            continue
        ni, nt = num(ln, "Quantidade de Inversores"), num(ln, "Qnt. Trackers")
        out[cod] = {"kwp": num(ln, "Potência (KWp)"), "n_inversores": int(ni) if ni else None, "n_trackers": int(nt) if nt else None,
                    "cliente": (str(ln.get("Cliente")).strip() if ln.get("Cliente") else None), "p50_mwh_ano": num(ln, "P50 (MWh)"),
                    "lat": num(ln, "LATITUDE"), "lon": num(ln, "LONGITUDE")}
    return out


def aplicar_info_geral(conn, dados: dict) -> int:
    n = 0
    with conn.cursor() as cur:
        for cod, d in dados.items():
            if not d.get("kwp"):
                continue
            # coordenada: a Info Geral manda quando traz; sem ela fica o que veio do PG ou do /plants da API PV
            cur.execute("UPDATE usina SET kwp_dc=%s, n_inversores=coalesce(%s, n_inversores), cliente=coalesce(%s, cliente), "
                        "lat=coalesce(%s, lat), lon=coalesce(%s, lon) WHERE codigo=%s",
                        (d["kwp"], d.get("n_inversores"), d.get("cliente"), d.get("lat"), d.get("lon"), cod))
            n += max(0, cur.rowcount)
    conn.commit()
    return n


VERSAO_CADASTRO = "2026-09-12a"   # entra na marca de versao: mudou o parser, reprocessa mesmo com o workbook igual (12/09: lat/lon da Info Geral)


def separar_trackers(linhas: list[dict], piloto: tuple[str, ...]) -> dict[str, list[tuple[str, str, str]]]:
    """Aba BD_Trackers: (tracker supervisorio, inversor supervisorio, inversor nome) por usina do piloto. Formatos vistos em
    03/09: tracker 'TRK_17' (igual a SunOp); inversor 'INV_1' (MAB100) ou 'Inversor 1.4' (MRO100, CPP100). A MTS100 vem
    com 'SKC_1' e sem inversor — nao casa com nada (pendencia)."""
    out: dict[str, list] = {}
    for ln in linhas:
        cod = str(ln.get("Usina Supervisório") or "").strip()
        if cod not in piloto:
            continue
        trk = str(ln.get("Tracker Supervisório") or "").strip()
        if not trk:
            continue
        inv_sup = str(ln.get("Inversor Supervisório") or "").strip().replace("\n", "")
        inv_nome = str(ln.get("Inversor") or "").strip().replace("\n", "")
        out.setdefault(cod, []).append((trk, inv_sup, inv_nome))
    return out


def _inversor_de(cur, usina_id: int, inv_sup: str, inv_nome: str) -> tuple[int | None, str]:
    """Resolve o inversor do tracker: codigo da fonte ('INV_4') > nome de exibicao do cadastro ('Inversor 1.4') >
    numero apos o ponto ('Inversor 2.11' -> INV_11, a convencao que casou 119 de 120 na MRO100)."""
    for cand in (inv_sup, inv_nome):
        if re.fullmatch(r"INV_\d+", cand):
            cur.execute("SELECT id FROM equipamento WHERE usina_id=%s AND tipo='inversor' AND codigo_fonte=%s", (usina_id, cand))
            r = cur.fetchone()
            if r:
                return r[0], "direto"
    for cand in (inv_sup, inv_nome):
        if cand:
            cur.execute("SELECT id FROM equipamento WHERE usina_id=%s AND tipo='inversor' AND nome_exibicao=%s", (usina_id, cand))
            r = cur.fetchone()
            if r:
                return r[0], "direto"
    for cand in (inv_sup, inv_nome):
        m = re.search(r"(\d+)\s*$", cand) if cand else None
        if m:
            cur.execute("SELECT id FROM equipamento WHERE usina_id=%s AND tipo='inversor' AND codigo_fonte=%s", (usina_id, f"INV_{int(m.group(1))}"))
            r = cur.fetchone()
            if r:
                return r[0], "ordem"
    return None, ""


def aplicar_trackers(conn, dados: dict[str, list[tuple[str, str, str]]]) -> dict:
    """Grava o pai (inversor) de cada tracker e o alias bd_trackers com a confianca de como casou. Sem isso toda
    perda de tracker vai para a usina, nao para um inversor."""
    mapeados = sem_inversor = sem_tracker = 0
    with conn.cursor() as cur:
        for cod, itens in dados.items():
            cur.execute("SELECT id FROM usina WHERE codigo=%s", (cod,))
            u = cur.fetchone()
            if not u:
                continue
            for trk, inv_sup, inv_nome in itens:
                cur.execute("SELECT id FROM equipamento WHERE usina_id=%s AND tipo='tracker' AND codigo_fonte=%s", (u[0], trk))
                t = cur.fetchone()
                if not t:
                    sem_tracker += 1
                    continue
                inv_id, conf = _inversor_de(cur, u[0], inv_sup, inv_nome)
                if inv_id is None:
                    sem_inversor += 1
                    continue
                cur.execute("UPDATE equipamento SET pai_id=%s WHERE id=%s", (inv_id, t[0]))
                _alias.gravar(conn, "bd_trackers", f"{cod}|{trk}", conf, "aba BD_Trackers", equipamento_id=t[0], usina_id=u[0])
                mapeados += 1
    conn.commit()
    return {"mapeados": mapeados, "sem_inversor": sem_inversor, "sem_tracker": sem_tracker}


class IngestorCadastro:
    fonte = "cadastro"

    def __init__(self, cfg, conn, http=None):
        self.cfg, self.conn, self.http = cfg, conn, http or requests.Session()

    def _sheets(self) -> dict[str, dict]:
        lst = _get(self.http, self.cfg.bd_api_base, self.cfg.bd_api_token, "/api/sheets")
        lst = lst if isinstance(lst, list) else lst.get("items") or []
        return {str(s["sheet_name"]).strip().lower(): s for s in lst if s.get("workbook_key") == "bd_performance"}

    def _visao_nexus(self, aba: str = NEXUS_ABA) -> list[dict]:
        """A visao do Nexus (as chaves no lugar da aba; com `NEXUS_ABA_TOTAL`, todas as usinas), ou [] (desligado, livro
        que nao existe, leitura que falha: a aba inteira, como antes)."""
        if not _usa_nexus():
            return []
        try:
            lst = _get(self.http, self.cfg.bd_api_base, self.cfg.bd_api_token, "/api/sheets")
            lst = lst if isinstance(lst, list) else lst.get("items") or []
            s = next((s for s in lst if s.get("workbook_key") == NEXUS_LIVRO
                      and str(s.get("sheet_name")).strip() == aba), None)
            if not s:
                return []
            return linhas_da_aba(self.http, self.cfg.bd_api_base, self.cfg.bd_api_token, s["id"], int(s.get("header_row") or 0))
        except Exception as e:                       # noqa: BLE001 — a visao nunca derruba o cadastro
            print(f"[cadastro] visao do Nexus nao lida ({e}); vale a aba Equipamentos inteira")
            return []

    def _piloto_amplo(self) -> tuple[str, ...]:
        """Codigos do piloto MAIS o `nome` de cada usina ativa (22/09/2026).

        A aba Equipamentos chama as 18 usinas do PG de "(311) Santa Barbara I" — com o numero do
        supervisorio e acento. No config o codigo e "SANTA BARBARA I", e o filtro `cod not in piloto`
        descartava a linha ANTES de qualquer casamento. O `nome` da usina no gemeo e exatamente o que
        a aba usa, entao aceitar os dois abre o portao sem afrouxar nada: quem resolve a linha para a
        usina certa continua sendo `aplicar_equipamentos`, que casa por codigo e depois por nome.

        Sem isto, o inversor dessas usinas ficava com kwp=0 e a CALIBRACAO morria em "razoes invalidas"
        — tres camadas depois da causa. A cascata nao acusava nada porque usa o kWp da Info Geral.
        """
        try:
            with self.conn.cursor() as cur:
                cur.execute("SELECT nome FROM usina WHERE ativo AND nome IS NOT NULL AND nome <> ''")
                nomes = [str(n).strip() for n, in cur.fetchall() if str(n or "").strip()]
        except Exception as e:                       # noqa: BLE001 — sem banco, segue so com o config
            print(f"[cadastro] nao consegui ler os nomes das usinas ({e}); uso so os codigos do piloto")
            nomes = []
        return tuple(dict.fromkeys(tuple(self.cfg.usinas_piloto) + tuple(nomes)))

    def ciclo(self, force: bool = False) -> dict:
        wbs = _get(self.http, self.cfg.bd_api_base, self.cfg.bd_api_token, "/api/workbooks")
        lst_wbs = wbs if isinstance(wbs, list) else wbs.get("items") or []
        wb = next((w for w in lst_wbs if w.get("key") == "bd_performance"), {})
        # a visao do Nexus tambem muda o cadastro: com o livro dela, a versao leva o updated_at dele (sem o livro, a marca
        # e a de sempre: nada a reprocessar)
        nx = next((w for w in lst_wbs if w.get("key") == NEXUS_LIVRO), {}) if _usa_nexus() else {}
        versao = (f"{wb.get('updated_at') or ''}|{nx['updated_at']}|{VERSAO_CADASTRO}" if nx.get("updated_at")
                  else f"{wb.get('updated_at') or ''}|{VERSAO_CADASTRO}")
        if not force and versao and versao == _db.ler_estado(self.conn, "cadastro.updated_at"):
            return {"mudou": False}
        sheets = self._sheets()
        total = self._visao_nexus(NEXUS_ABA_TOTAL) if _so_nexus_ligado() else []
        if len(total) >= TOTAL_MIN_LINHAS:
            linhas = so_nexus(total)                              # so o Nexus, sem ler a aba (27/11/2026)
        else:
            eq = sheets["equipamentos"]
            linhas = linhas_da_aba(self.http, self.cfg.bd_api_base, self.cfg.bd_api_token, eq["id"],
                                   int(eq.get("header_row") or 0))
            linhas = sobrepor_nexus(linhas, self._visao_nexus())  # as chaves no lugar da aba vêm do Nexus (13/10/2026)
        usinas, invs = separar_equipamentos(linhas, self._piloto_amplo())
        # cada gravacao insiste no lock: as fontes escrevem no mesmo arquivo (12/09/2026: 'database is locked' no aplicar_trackers
        # enquanto a fonte plat gravava 17 mil angulos — a passada inteira do cadastro foi perdida)
        res = _db.com_retentativa_de_lock(self.conn, lambda: aplicar_equipamentos(self.conn, usinas, invs))
        ig = sheets.get("info geral")
        if ig:                                   # a placa TOTAL da usina vem daqui, por cima da soma parcial da Equipamentos
            linhas_ig = linhas_da_aba(self.http, self.cfg.bd_api_base, self.cfg.bd_api_token, ig["id"], int(ig.get("header_row") or 0))
            dados_ig = separar_info_geral(linhas_ig, self.cfg.usinas_piloto)
            res["info_geral"] = _db.com_retentativa_de_lock(self.conn, lambda: aplicar_info_geral(self.conn, dados_ig))
        bt = sheets.get("bd_trackers")
        if bt:                                   # tracker -> inversor
            linhas_bt = linhas_da_aba(self.http, self.cfg.bd_api_base, self.cfg.bd_api_token, bt["id"], int(bt.get("header_row") or 0))
            dados_bt = separar_trackers(linhas_bt, self.cfg.usinas_piloto)
            res["trackers"] = _db.com_retentativa_de_lock(self.conn, lambda: aplicar_trackers(self.conn, dados_bt))
        _db.gravar_estado(self.conn, "cadastro.updated_at", versao)
        return {"mudou": True, **res}


def _aplicar_inversor(cur, usina_id: int, iv: dict):
    """Escada igual a do tracker: codigo da fonte ('INV_1') > nome de exibicao ('Inversor 1.1'). O segundo degrau e o das
    usinas da API PV (11/09/2026): la o codigo_fonte e o idefinversor (400771) e o cadastro so conhece 'INVERSOR01' — o que
    os dois tem em comum e o nome, que o de-para do config ja escreveu no equipamento na descoberta."""
    patch = json.dumps({"kwp": iv["kwp"], "n_strings_esperadas": iv["n_strings_esperadas"]})
    # A comparacao ignora caixa e espaco (22/09/2026): a IBATE 1 chega do PG com os inversores em
    # "inversor 11" (minuscula, sem ponto) — e o nome vem do `tb_devices.device_name`, nao e escolha
    # nossa — enquanto a aba traz "Inversor 1". Igualdade exata deixava 12 de 12 sem kWp, sozinha
    # entre as 18 do PG. `lower()` nao afrouxa: "inversor 1" continua diferente de "inversor 11".
    for coluna, valor in (("codigo_fonte", iv["codigo_fonte"]), ("nome_exibicao", iv["nome"]),
                          ("nome_exibicao", iv["codigo_fonte"])):
        if not valor:
            continue
        cur.execute(f"UPDATE equipamento SET nome_exibicao=%s, atributos = json_patch(atributos, %s) "
                    f"WHERE usina_id=%s AND tipo='inversor' AND lower(trim({coluna}))=lower(trim(%s)) RETURNING id",
                    (iv["nome"], patch, usina_id, str(valor).strip()))
        e = cur.fetchone()
        if e:
            return e
    return None


def aplicar_equipamentos(conn, usinas: dict, invs: dict) -> dict:
    n_u = n_i = 0
    with conn.cursor() as cur:
        for cod, u in usinas.items():
            # ESCADA, como a do inversor: codigo > nome. O segundo degrau entrou em 22/09/2026 e e o
            # das 18 usinas do PG. Na aba Equipamentos elas se chamam "(311) Santa Barbara I"; no gemeo
            # o `codigo` e "SANTA BARBARA I" (maiuscula, sem acento, sem o numero) e o `nome` e
            # EXATAMENTE "(311) Santa Barbara I". A igualdade so no codigo nao casava, e a consequencia
            # nao aparecia na tela: a cascata segue funcionando porque o kWp da USINA vem da Info Geral,
            # e so a CALIBRACAO, que trabalha por inversor, quebrava — kwp=0 por inversor => esperado
            # zero => razao medido/esperado = infinito => "razoes invalidas nos dias limpos".
            # Conferido antes de ligar: `nome` e unico entre as ativas e nenhum nome colide com o
            # codigo de outra usina, entao o degrau novo nao pode roubar linha de ninguem.
            for coluna in ("codigo", "nome"):
                cur.execute(f"UPDATE usina SET cliente=%s, kwp_dc=%s, n_inversores=%s, full_om=%s WHERE {coluna}=%s RETURNING id",
                            (u["cliente"], u["kwp"], u["n_inversores"], u["full_om"], cod))
                r = cur.fetchone()
                if r:
                    break
            if not r:
                continue
            n_u += 1
            if u.get("fracttal"):
                _alias.gravar(conn, "fracttal", str(u["fracttal"]), "direto", "aba Equipamentos", usina_id=r[0])
            for iv in invs.get(cod, []):
                e = _aplicar_inversor(cur, r[0], iv)
                if e:
                    n_i += 1
                    _alias.gravar(conn, "bd_performance", f"{cod}|{iv['nome']}", "direto", "aba Equipamentos", equipamento_id=e[0], usina_id=r[0])
    conn.commit()
    return {"usinas": n_u, "inversores": n_i}


def inspecionar_cli() -> int:
    from gemeo.core.config import carregar
    cfg = carregar(); http = requests.Session()
    for nome, s in sorted(IngestorCadastro(cfg, None, http)._sheets().items()):
        if nome in ("equipamentos", "info geral", "info mensal", "bd_trackers"):
            j = _get(http, cfg.bd_api_base, cfg.bd_api_token, f"/api/sheets/{s['id']}/rows", {"offset": int(s.get('header_row') or 0), "limit": 1})
            print(f"{s['sheet_name']} (id {s['id']}, header_row {s.get('header_row')}):", (j.get("rows") or [{}])[0].get("headers"))
    return 0
