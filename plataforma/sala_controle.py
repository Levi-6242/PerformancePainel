# -*- coding: utf-8 -*-
"""Sala de controle da Performance (`/painel/sala-de-controle`), entrega 3 (16/11/2026): o que a tela precisava e a
plataforma ainda não dizia. Só regra, sem Flask: quem liga às rotas (`/api/sala/*`) é o `app.py`.

1. A IDADE REAL da string parada. Levi: "Tem muitas strings que estão abertas há muito tempo [...] eu nem sei há quanto
   tempo está aberto". O pacote de falhas é do mês: quem já vinha parado no dia 1 aparecia como "desde antes deste mês".
   `idade_real` segue o episódio para trás, de mês em mês, enquanto houver pacote publicado.
2. O VISTO por pessoa. Levi: "ocorrência nova. E aí quando eu clico para ver, já some"; e todos veem quem já viu, para não
   abrir OS em dobro. `Vistos` guarda quem viu o quê e desde quando cada pessoa olha a tela.
3. CONFERIR FONTES: qual usina do SCADA da Grid é a segunda fonte de uma usina do Tempo real (`usinas_do_scada`), e a
   leitura de agora dela, inversor a inversor (`leituras_para_conferir`).
"""
import json
import math
import os
import re
import threading
import unicodedata
from datetime import date, datetime, timedelta

from scadagridco import angulo
from sol import FUSO_BRASILIA_H

# ── 1. A idade real ───────────────────────────────────────────────────────────────────────────────────────────────

def _chave_str(e) -> str:
    return f"{e.get('usina')}|{e.get('inversor')}|{e.get('string')}"


def idade_real(pacotes) -> dict:
    """`pacotes` = os pacotes de falhas do mais novo (o mês corrente) ao mais antigo, cada um o JSON do mês (`periodo`,
    `strings.episodios`). → {"strings": {"usina|inversor|string": {"d0", "inicio", "antes"}}, "ate": <1º dia olhado>}.

    Só entra o episódio que COMEÇA no 1º dia do mês corrente (os outros o pacote do mês já data certo). Ele é a
    continuação do mês anterior quando lá a mesma string tem um episódio que vai até o ÚLTIMO dia daquele pacote; aí
    vale o começo dele, e a busca segue para trás se ele também começa no dia 1. `antes` = a cadeia chegou ao 1º dia do
    pacote mais antigo publicado: a string já vinha parada de antes dele, e a tela diz "desde antes de <mês>" em vez de
    inventar uma data. Buraco entre os meses (voltou no dia 30, parou de novo no dia 1) NÃO é continuação: são paradas
    diferentes."""
    pacotes = [p for p in (pacotes or []) if isinstance(p, dict) and (p.get("periodo") or [None])[0]]
    if not pacotes:
        return {"strings": {}, "ate": None}
    atual = pacotes[0]
    d1 = atual["periodo"][0]
    fila = {}
    for e in ((atual.get("strings") or {}).get("episodios") or []):
        if e.get("d0") == d1:
            fila[_chave_str(e)] = {"d0": e["d0"], "inicio": e.get("inicio") or e["d0"], "antes": True}
    ate = d1
    vivos = set(fila)
    for p in pacotes[1:]:
        ini, fim = p["periodo"][0], p["periodo"][-1]
        # meses colados: o pacote anterior tem de acabar na véspera do começo do que já foi seguido
        if (date.fromisoformat(ate) - date.fromisoformat(fim)).days != 1:
            break
        ate = ini
        ate_o_fim = {}
        for e in ((p.get("strings") or {}).get("episodios") or []):
            if e.get("d1") == fim:
                ate_o_fim[_chave_str(e)] = e
        seguem = set()
        for k in vivos:
            e = ate_o_fim.get(k)
            if not e:
                fila[k]["antes"] = False            # a parada começou mesmo no dia 1 do mês seguinte
                continue
            fila[k]["d0"], fila[k]["inicio"] = e["d0"], e.get("inicio") or e["d0"]
            if e["d0"] == ini:
                seguem.add(k)                       # também vinha do mês anterior a este
            else:
                fila[k]["antes"] = False
        vivos = seguem
        if not vivos:
            break
    return {"strings": fila, "ate": ate}


# ── 2. O visto por pessoa ─────────────────────────────────────────────────────────────────────────────────────────
CHAVE_MAX, CHAVES_POR_PEDIDO, GUARDA_DIAS = 200, 400, 90
_RX_CHAVE = re.compile(r"^[st]\|[^\x00-\x1f]{3,190}\|\d{4}-\d{2}-\d{2}$")
SEM_IDENTIDADE = "(senha)"          # a senha compartilhada não diz quem é: todos que entram por ela são "uma pessoa"


def chave_valida(k) -> str | None:
    """`s|usina|inversor|string|AAAA-MM-DD` (a string que parou, pelo começo real) ou `t|usina|tracker|AAAA-MM-DD`."""
    k = " ".join(str(k or "").split())
    return k if len(k) <= CHAVE_MAX and _RX_CHAVE.match(k) else None


class Vistos:
    """Quem viu o quê, num arquivo JSON da máquina (como as notas do relatório semanal: só o processo web escreve, com
    trava e troca atômica). {"pessoas": {id: {"nome", "desde"}}, "vistos": {chave: {id: "AAAA-MM-DD HH:MM"}}}.

    `desde` de cada pessoa = a 1ª vez que ela abriu a tela: o que parou ANTES disso não é novidade para ela (a tela não
    acorda com o mês inteiro pulsando). O que parar depois fica "novo" até ela abrir, sem prazo."""

    def __init__(self, caminho, gravar_atomico=None):
        self.caminho = caminho
        self._trava = threading.Lock()
        self._troca = gravar_atomico or os.replace

    def _ler(self) -> dict:
        try:
            with open(self.caminho, encoding="utf-8") as f:
                d = json.load(f)
        except FileNotFoundError:
            d = {}
        if not isinstance(d, dict):
            raise ValueError("arquivo do visto fora do formato")
        d.setdefault("pessoas", {})
        d.setdefault("vistos", {})
        return d

    def _gravar(self, d) -> None:
        os.makedirs(os.path.dirname(self.caminho) or ".", exist_ok=True)
        tmp = self.caminho + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
        self._troca(tmp, self.caminho)

    @staticmethod
    def _podar(d, hoje: date) -> None:
        corte = (hoje - timedelta(days=GUARDA_DIAS)).isoformat()
        for k in [k for k in d["vistos"] if k[-10:] < corte]:
            del d["vistos"][k]

    def da_pessoa(self, pid, nome, agora: datetime) -> dict:
        """O que a tela pede ao abrir: {"eu": {"id", "nome", "desde"}, "vistos": {chave: [{"nome", "quando", "eu"}]}}.
        A 1ª abertura da pessoa grava o `desde` dela (agora)."""
        pid = pid or SEM_IDENTIDADE
        with self._trava:
            d = self._ler()
            p = d["pessoas"].get(pid)
            if not p:
                p = d["pessoas"][pid] = {"nome": nome or "", "desde": agora.strftime("%Y-%m-%d %H:%M")}
                self._podar(d, agora.date())
                self._gravar(d)
            elif nome and p.get("nome") != nome:
                p["nome"] = nome
                self._gravar(d)
        nomes = {i: (x.get("nome") or "") for i, x in d["pessoas"].items()}
        vistos = {k: sorted(({"nome": nomes.get(i) or ("alguém pela senha" if i == SEM_IDENTIDADE else "alguém"),
                              "quando": q, "eu": i == pid} for i, q in v.items()), key=lambda x: x["quando"])
                  for k, v in d["vistos"].items()}
        return {"eu": {"id": pid, "nome": p.get("nome") or "", "desde": p["desde"]}, "vistos": vistos}

    def consulta(self, pid):
        """(desde, chaves que a pessoa já viu) SEM criar a pessoa: quem nunca abriu a Sala volta (None, set()). É o que
        o sino do Nexus pergunta; a 1ª abertura da tela é que grava o `desde` (`da_pessoa`)."""
        pid = pid or SEM_IDENTIDADE
        d = self._ler()
        p = d["pessoas"].get(pid)
        if not p:
            return None, set()
        return p.get("desde"), {k for k, v in d["vistos"].items() if pid in v}

    def marcar(self, pid, nome, chaves, agora: datetime) -> int:
        """Marca as chaves como vistas pela pessoa (a 1ª vez de cada uma fica; ver de novo não muda a hora)."""
        pid = pid or SEM_IDENTIDADE
        boas = [k for k in (chave_valida(c) for c in (chaves or [])[:CHAVES_POR_PEDIDO]) if k]
        if not boas:
            return 0
        quando, n = agora.strftime("%Y-%m-%d %H:%M"), 0
        with self._trava:
            d = self._ler()
            d["pessoas"].setdefault(pid, {"nome": nome or "", "desde": quando})
            for k in boas:
                v = d["vistos"].setdefault(k, {})
                if pid not in v:
                    v[pid] = quando
                    n += 1
            if n:
                self._podar(d, agora.date())
                self._gravar(d)
        return n


# ── 3. Conferir fontes: a usina do SCADA da Grid que é a 2ª fonte de uma usina do Tempo real ───────────────────────

def norm(s) -> str:
    t = unicodedata.normalize("NFD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", t)).strip()


_RX_DUAS = re.compile(r"^(.*\D)\s*(\d+|i{1,3}|iv|v)\s+e\s+(\d+|i{1,3}|iv|v)$")


def nomes_cobertos(nome_scada) -> list:
    """Os nomes (normalizados) das usinas que uma usina do SCADA cobre. "Aparecida do taboado 1 e 2" → as duas; o resto,
    o próprio nome e ele sem a última palavra (o SCADA escreve "Ipixuna do para 2C": o cliente no fim)."""
    b = norm(nome_scada)
    m = _RX_DUAS.match(b)
    if m:
        return [f"{m.group(1).strip()} {m.group(2)}", f"{m.group(1).strip()} {m.group(3)}"]
    partes = b.split(" ")
    return [b] + ([" ".join(partes[:-1])] if len(partes) > 2 else [])


def usina_do_scada(usina, descobertas) -> dict | None:
    """A usina do SCADA (um item do `scadagridco.descobrir()`) que cobre a `usina` do Tempo real, pelo nome; None se
    nenhuma (ou se mais de uma casa: sem palpite). O item volta com `cobre` (os nomes normalizados, na ordem do SCADA)
    e `duas` (a usina do SCADA junta duas do Tempo real)."""
    alvo = norm(usina)
    # o nome inteiro igual vence (a "Rio do Peixe I e II" é UMA usina no Tempo real, com o "e" no nome)
    exatas = [x for x in (descobertas or []) if norm(x.get("nome")) == alvo]
    if exatas:
        return {**exatas[0], "cobre": [alvo], "duas": False} if len(exatas) == 1 else None
    achadas = []
    for x in descobertas or []:
        nomes = nomes_cobertos(x.get("nome"))
        duas = bool(_RX_DUAS.match(norm(x.get("nome"))))
        if alvo in nomes:
            achadas.append({**x, "cobre": nomes if duas else [alvo], "duas": duas})
    return achadas[0] if len(achadas) == 1 else None


def _ordem_natural(s):
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", str(s))]


def leituras_para_conferir(leituras) -> list:
    """As leituras do `scadagridco.leitura_mqtt/leitura_modbus` → o que a tela compara, na ordem natural do equipamento
    (inv-01, inv-02...): {eq, ok, kw, kwh, com_corrente (strings com corrente acima de zero), strings, sn}."""
    out = []
    for l in sorted(leituras or [], key=lambda x: _ordem_natural(x.get("equip"))):
        st = l.get("strings") or {}
        vals = [v for v in st.values() if isinstance(v, (int, float))]
        out.append({"eq": str(l.get("equip")), "ok": bool(l.get("ok")),
                    "kw": round(l["pot_kw"], 2) if isinstance(l.get("pot_kw"), (int, float)) else None,
                    "kwh": round(l["eday"], 1) if isinstance(l.get("eday"), (int, float)) else None,
                    "com_corrente": sum(1 for v in vals if v > 0) if l.get("ok") else None, "strings": len(vals),
                    "sn": l.get("serial") or "", "ts": l.get("ts")})
    return out


# ── 4. Exportar Excel (Geração e PR, Potência) ────────────────────────────────────────────────────────────────────
# Levi, 16/11/2026: "tem que ter a opção de exportar. Exportar Excel, aí vem a coluna ali das datas e os inversores
# pivotados [...] E a irradiação pivotada também". A tela manda o que mostra (as datas na 1ª coluna, um inversor por
# coluna, a irradiação noutra aba) e o servidor só formata: .xlsx de verdade, que o Excel abre sem aviso.
# cinco: a Geração e PR (27/12/2026) leva o resumo, a geração, o PR, o kWh por kWp e a irradiação
EXPORT_ABAS_MAX, EXPORT_COLUNAS_MAX, EXPORT_LINHAS_MAX, EXPORT_CORPO_MAX = 5, 400, 6000, 6 * 1024 * 1024
_RX_ARQUIVO = re.compile(r"[^A-Za-z0-9À-ÿ _.()-]")
_RX_NUMERO = re.compile(r"-?\d+([.,]\d+)?")


class ExportRecusado(ValueError):
    """O corpo do Exportar Excel fora do formato ou dos limites (o motivo vai para a tela)."""


def _celula(v):
    if v is None or (isinstance(v, (int, float)) and not isinstance(v, bool)):
        return v
    s = str(v)[:400]
    # texto que começa como fórmula não vira fórmula no Excel de quem abre
    return "'" + s if s[:1] in ("=", "+", "-", "@") and not _RX_NUMERO.fullmatch(s) else s


def planilha(corpo):
    """{"arquivo": "...", "abas": [{"nome", "cabecalho": [...], "linhas": [[...]]}]} → (Workbook, nome do arquivo .xlsx).
    A 1ª linha de cada aba é o cabeçalho, em negrito e congelado; número segue número."""
    import openpyxl
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter

    if not isinstance(corpo, dict) or not isinstance(corpo.get("abas"), list) or not corpo["abas"]:
        raise ExportRecusado("mande as abas da planilha")
    if len(corpo["abas"]) > EXPORT_ABAS_MAX:
        raise ExportRecusado(f"até {EXPORT_ABAS_MAX} abas")
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    usados = set()
    for a in corpo["abas"]:
        cab, linhas = (a or {}).get("cabecalho"), (a or {}).get("linhas")
        if not isinstance(cab, list) or not cab or not isinstance(linhas, list):
            raise ExportRecusado("cada aba tem um cabeçalho e as linhas")
        if len(cab) > EXPORT_COLUNAS_MAX or len(linhas) > EXPORT_LINHAS_MAX:
            raise ExportRecusado(f"até {EXPORT_COLUNAS_MAX} colunas e {EXPORT_LINHAS_MAX} linhas por aba")
        nome = re.sub(r"[\[\]:*?/\\]", " ", " ".join(str(a.get("nome") or "Dados").split()))[:31] or "Dados"
        while nome in usados:
            nome = nome[:28] + " 2"
        usados.add(nome)
        ws = wb.create_sheet(nome)
        ws.append([_celula(c) for c in cab])
        for c in ws[1]:
            c.font = Font(bold=True)
        for linha in linhas:
            if not isinstance(linha, list) or len(linha) > EXPORT_COLUNAS_MAX:
                raise ExportRecusado("linha fora do formato")
            ws.append([_celula(v) for v in linha])
        ws.freeze_panes = "B2"
        ws.column_dimensions["A"].width = 14
        for i in range(2, len(cab) + 1):
            ws.column_dimensions[get_column_letter(i)].width = max(12, min(28, len(str(cab[i - 1])) + 2))
    arq = _RX_ARQUIVO.sub("", " ".join(str(corpo.get("arquivo") or "sala-de-controle").split()))[:90].strip(" .") or "sala-de-controle"
    return wb, (arq[:-5] if arq.lower().endswith(".xlsx") else arq) + ".xlsx"


# ── 5. O raio-x do SCADA da Grid e a leitura de agora dos trackers e da estação ───────────────────────────────────
# Levi, 16/11/2026: "Quero que faça um raio-x de tudo que tem tracker [...] na nossa API do SCADA Grid e ETM também, e
# fazer aparecer [...] Não pode ter informação na API que a gente não tem aqui no tempo real". O raio-x diz o que cada
# usina do supervisório tem (inversor, tracker, estação); a tela mostra os trackers e a estação de agora de QUALQUER
# usina que o SCADA tenha, mesmo quando a fonte dela no Tempo real não traz (a 2C pela Owen, a Thopen pelo banco).
TIPOS_TRACKER = ("tracker", "tracker_ncu", "tcu", "rsu")
TIPOS_ESTACAO = ("weather",)
TIPOS_MEDIDOR = ("meter",)
MEDIDAS_ESTACAO = (("irradiance_poa", "POA", "W/m²"), ("irradiance_ghi", "GHI", "W/m²"), ("irradiance_poa_rear", "POA traseira", "W/m²"),
                   ("ambient_temperature", "Temperatura ambiente", "°C"), ("module_temperature", "Temperatura do módulo", "°C"),
                   ("wind_speed", "Vento", "m/s"), ("accumulated_rain", "Chuva acumulada", "mm"))
# O medidor (27/12/2026, Levi: "Tem a opção de medidor, que eu não vejo a nossa plataforma tendo, sendo que o nosso SCADA
# [...] algumas usinas têm"; no raio-x daquele dia, Castelo do Piauí, Cedro e Demerval Lobão com 4 e Iramaia II com 2).
# Nenhum pacote de medidor tinha sido visto até aqui. Os nomes são os do mesmo fornecedor nos outros equipamentos: o modelo
# do medidor no banco da Thopen, o relé da Rio do Peixe e os inversores. O que vier com outro nome aparece com o próprio
# nome e sem unidade, para se completar esta lista com o que o medidor de verdade mandar.
_FASES, _LINHAS = ("a", "b", "c"), ("ab", "bc", "ca")
MEDIDAS_MEDIDOR = (
    ("active_power", "Potência ativa", "kW"), ("power_reactive", "Potência reativa", "kvar"),
    ("reactive_power", "Potência reativa", "kvar"), ("apparent_power", "Potência aparente", "kVA"),
    ("power_factor", "Fator de potência", None), ("frequency", "Frequência", "Hz"),
    *((f"line_voltage_{x}", f"Tensão {x.upper()}", "V") for x in _LINHAS),
    *((f"voltage_{x}", f"Tensão {x.upper()}", "V") for x in _LINHAS),
    *((f"phase_voltage_{x}", f"Tensão da fase {x.upper()}", "V") for x in _FASES),
    *((f"voltage_{x}", f"Tensão da fase {x.upper()}", "V") for x in _FASES),
    *((f"current_phase_{x}", f"Corrente da fase {x.upper()}", "A") for x in _FASES),
    *((f"current_{x}", f"Corrente da fase {x.upper()}", "A") for x in _FASES),
    ("exported_active_energy", "Energia ativa exportada", "kWh"), ("imported_active_energy", "Energia ativa importada", "kWh"),
    ("exported_reactive_energy", "Energia reativa exportada", "kvarh"),
    ("imported_reactive_energy", "Energia reativa importada", "kvarh"),
    ("daily_active_energy", "Energia ativa do dia", "kWh"), ("total_daily_energy", "Energia ativa do dia", "kWh"),
    ("total_active_energy", "Energia ativa acumulada", "kWh"), ("cumulative_active_energy", "Energia ativa acumulada", "kWh"))
MEDIDOR_MAX_MEDIDAS = 24


def raiox_scada(todas, mq) -> list:
    """`/api/usinas` e `/api/mqtt` (2 chamadas) → uma linha por usina do supervisório: {id, nome, via, inv_total,
    equipamentos (os inversores, como o `scadagridco.descobrir`), tipos {tipo: quantos}, trackers, estacoes, medidores}."""
    por = {u.get("usina"): u for u in ((mq or {}).get("usinas") or []) if u.get("usina")}
    out = []
    for uid, st in sorted((todas or {}).items()):
        u = por.get(uid) or {}
        eqs = u.get("equipamentos") or []
        tipos = {}
        for e in eqs:
            k = str(e.get("tipo") or "?")
            tipos[k] = tipos.get(k, 0) + 1
        out.append({"id": uid, "nome": u.get("nome") or str(uid).replace("_", " "), "via": "mqtt" if eqs else "modbus",
                    "inv_total": (st or {}).get("inv_total"),
                    "equipamentos": [str(e.get("equipamento") or e.get("indice")) for e in eqs if e.get("tipo") == "inverter"],
                    "tipos": tipos, "trackers": sum(v for k, v in tipos.items() if k in TIPOS_TRACKER),
                    "estacoes": sum(v for k, v in tipos.items() if k in TIPOS_ESTACAO),
                    "medidores": sum(v for k, v in tipos.items() if k in TIPOS_MEDIDOR)})
    return out


def _n(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def trackers_de_agora(d) -> dict:
    """A resposta do `/api/trackers/<usina>` → {total, fora_do_alvo, sem_comunicacao, com_alarme, lista: [{eq, atual,
    alvo, desvio, fora, sem_com, alarmes}]} na ordem natural. Sem comunicação (ou leitura velha) não tem ângulo de agora. O
    ângulo que não cabe num tracker (`scadagridco.angulo`, 27/12/2026) é leitura que não veio, e o desvio dele também."""
    lista = []
    for t in sorted((d or {}).get("trackers") or [], key=lambda x: _ordem_natural(x.get("equipamento") or x.get("indice"))):
        pos, alvo = angulo(t.get("posicao_atual")), angulo(t.get("posicao_alvo"))
        mudo = bool(t.get("sem_comunicacao") or t.get("stale") or (pos is None and _n(t.get("posicao_atual")) is not None))
        al = t.get("alarmes")
        lista.append({"eq": str(t.get("equipamento") or t.get("indice")), "atual": None if mudo else pos,
                      "alvo": alvo, "desvio": None if mudo or alvo is None else _n(t.get("desvio")),
                      "fora": bool(t.get("fora_do_alvo")) and not mudo and alvo is not None, "sem_com": mudo,
                      "alarmes": len(al) if isinstance(al, list) else int(al or 0)})
    return {"total": len(lista), "fora_do_alvo": sum(1 for x in lista if x["fora"]), "sem_comunicacao": sum(1 for x in lista if x["sem_com"]),
            "com_alarme": sum(1 for x in lista if x["alarmes"]), "lista": lista}


def estacoes_de_agora(mq_usina, com_ok=192) -> list:
    """Os equipamentos `weather` do `/api/mqtt/<usina>` → [{eq, ok, medidas: [{nome, valor, unidade}]}]. Leitura ruim do
    gateway não traz valor (lacuna, não zero); só entram as medidas que a estação manda como número."""
    out = []
    for e in (mq_usina or {}).get("equipamentos") or []:
        if e.get("tipo") not in TIPOS_ESTACAO:
            continue
        m = e.get("measurements") if isinstance(e.get("measurements"), dict) else {}
        ok = e.get("communication_fault") == com_ok and not e.get("stale") and not e.get("falha_comunicacao")
        medidas = [{"nome": nome, "valor": round(_n(m.get(k)), 2), "unidade": un} for k, nome, un in MEDIDAS_ESTACAO if ok and _n(m.get(k)) is not None]
        out.append({"eq": str(e.get("equipamento") or e.get("indice")), "ok": bool(ok), "medidas": medidas, "ts": e.get("ts")})
    return out


def medidores_de_agora(mq_usina, com_ok=192) -> list:
    """Os equipamentos `meter` do MESMO `/api/mqtt/<usina>` → [{eq, ok, ts, medidas: [{nome, valor, unidade, chave}]}]. As
    medidas conhecidas na ordem de MEDIDAS_MEDIDOR e depois as outras, na ordem em que vieram, até MEDIDOR_MAX_MEDIDAS; só
    número finito (o sinalizador do fornecedor vem "0" em texto). O sinal é o da fonte: no relé da Rio do Peixe a potência
    negativa é a usina exportando. Leitura ruim do gateway não traz valor: lacuna, não zero."""
    out, nomes = [], {k: (nome, un) for k, nome, un in MEDIDAS_MEDIDOR}
    for e in (mq_usina or {}).get("equipamentos") or []:
        if e.get("tipo") not in TIPOS_MEDIDOR:
            continue
        m = e.get("measurements") if isinstance(e.get("measurements"), dict) else {}
        ok = e.get("communication_fault") == com_ok and not e.get("stale") and not e.get("falha_comunicacao")
        medidas = []
        for k in [*(k for k in nomes if k in m), *(k for k in m if k not in nomes)] if ok else ():
            v = _n(m[k])
            if v is not None and math.isfinite(v):
                nome, un = nomes.get(k, (str(k), None))
                medidas.append({"nome": nome, "valor": round(v, 3), "unidade": un, "chave": str(k)})
        out.append({"eq": str(e.get("equipamento") or e.get("indice")), "ok": bool(ok), "ts": e.get("ts"),
                    "medidas": medidas[:MEDIDOR_MAX_MEDIDAS]})
    return out


# ── 6. O novo por pessoa, agrupado por usina, para o sino do topo do Nexus ─────────────────────────────────────────
# Levi, 16/11/2026: as ocorrências novas chegam no sino agrupadas POR USINA. É a MESMA regra da tela (o `montar` do
# template): novo = parou depois da 1ª vez que a pessoa abriu a Sala, segue parado e ela ainda não abriu. Quem nunca
# abriu a Sala não tem "desde": o sino não mostra nada dela (não acorda ninguém com o mês inteiro).

# ── As plantas de uma usina agrupada, cada uma na sua linha, SÓ na Sala (22/11/2026) ───────────────────────────────
# Levi, perguntado se a planta 297415 da API PV é a Barretos 2: "é a Barretos 2, separa e sobe", e na escolha "Só na Sala e
# no aviso". O cadastro junta várias plantas da API PV numa usina física (Barretos 1 e 2, Indaiatuba 1 a 4, Segredo 1.1 a
# 1.5: 30 usinas da Thopen · API PV em 22/11) e a Sala lia só a planta que representa a soma: as strings e os trackers das outras nunca
# apareciam lá, e o aviso do sino contava os trackers das duas Barretos juntos (81 trackers, 58 nomes: TRK42 nas duas).
# Fora da Sala nada muda: o Tempo real, as metas, a disponibilidade, o Fracttal e o App seguem com a usina física.
def nome_da_planta(nome) -> str:
    """O nome da planta na fonte sem o "(id)" do fim e sem espaço dobrado: "Barretos 2 (83)" → "Barretos 2"."""
    return re.sub(r"\s+", " ", re.sub(r"\s*\(\d+\)\s*$", "", str(nome or ""))).strip()


def plantas_da_usina(fisica, partes, outros=()) -> list:
    """[{plant_id, nome}] das plantas de uma usina agrupada, na ordem recebida. O nome vazio, repetido, igual ao da usina
    física ou ao de outra usina (`outros`) leva " · <id>": duas linhas da Sala nunca podem cair no mesmo nome."""
    nomes = [nome_da_planta((p or {}).get("usina")) for p in partes or []]
    out = []
    for p, n in zip(partes or [], nomes):
        pid = (p or {}).get("plant_id")
        if not n or nomes.count(n) > 1 or n == fisica or n in outros:
            n = f"{n or fisica} · {pid}"
        out.append({"plant_id": pid, "nome": n})
    return out


def plantas_da_entrada(entrada) -> dict:
    """{plant_id (texto): nome da planta} das usinas agrupadas que a Entrada separou (`partes` de cada usina)."""
    out = {}
    for g in (entrada or {}).get("grupos") or []:
        for u in g.get("usinas") or []:
            for p in u.get("partes") or []:
                if p.get("plant_id") not in (None, "") and p.get("nome"):
                    out[str(p["plant_id"])] = p["nome"]
    return out


def ultimo_fechado(dias, hoje):
    """O último dia fechado do pacote do mês (`dias` em ordem, "AAAA-MM-DD"), o que decide o que segue parado. No DIA 1
    o pacote do mês só tem hoje: o dia fechado é ONTEM, que mora no pacote do mês anterior. Sem isso, no dia 1 a Sala dizia
    "encerrada" em toda ocorrência e o sino ficava sem novidade de string (Levi, 01/12/2026, Jucurutu 1.2, Inversor 2.1,
    string 23 parada desde 23/11: "Por qual motivo a ocorrência está encerrada?"). É a mesma regra do `ultimoFechado` da
    tela."""
    fechados = [d for d in dias if d < hoje]
    if fechados:
        return fechados[-1]
    if not dias:
        return None
    return (date.fromisoformat(hoje) - timedelta(days=1)).isoformat()


# ── Cadastro incompleto não é ocorrência (12/12/2026) ───────────────────────────────────────────────────────────────
# Levi, 12/12/2026, na revisão das Ocorrências: "Se os dados são confiáveis, se não tem nenhum dado que fica se repetindo
# ali diariamente"; e "Sim, começa" para tirar do feed o cadastro incompleto. O caso: Monte Aprazível (API PV 18746473)
# entrou na régua em 10/12 sem o número de strings dos inversores; a fonte manda 32 entradas por inversor, só 6 ou 7 têm
# string, e sem o número a régua não separa entrada vazia de string parada: 255 "strings sem corrente" em 10 inversores,
# 18.734 kWh de perda que não existe (o tempo real dizia 0). No pacote de dezembro eram 774 das 972 em aberto.
# As marcas são as que o `falhas_job.perda_seg` escreve; a tela tem a gêmea (`cadFalta`, sala_controle.html). Mudou
# uma, muda a outra (tests/test_sala_cadastro_incompleto_12_12.py prende as duas ao texto do falhas_job).
def cadastro_incompleto(x) -> str:
    """O que falta no cadastro do inversor da linha ou do episódio de string: "kwp" (usina e inversor fora do cadastro:
    "sem kWp"), "strings" (sem o número de strings: "strings esperadas ausentes (20)") ou "" (cadastro completo)."""
    flags = [str(f) for f in ((x or {}).get("flags") or [])]
    if "sem kWp" in flags:
        return "kwp"
    if any(f.startswith("strings esperadas ausentes") for f in flags):
        return "strings"
    return ""


# ── O estado da queda de string é o que o worker publicou (auditoria das Ocorrências, 19/12/2026) ───────────────────
# A tela dizia "em aberto" pelo último dia do episódio (`d1 >= último dia fechado`) e o sino pelo fim (`not fim`): em
# 19/12/2026 10:14 discordavam em 47 de 88 chaves, e 284 quedas com volta apareciam "em aberto". O `falhas_job` decide
# uma vez (`estado`: em_aberto, voltou, a_confirmar, sem_noticia) e aqui só se lê. A gêmea da tela é `estStr`
# (sala_controle.html); tests/test_ocorr_estado_string_19_12.py prende as duas.
def estado_string(e, ult=None) -> str:
    """O estado da queda de string `e` do pacote. Pacote de antes do campo: com fim, voltou; sem fim, em aberto se
    chegou ao último dia fechado (`ult`; sem ele, em aberto) e sem notícia se não chegou."""
    est = (e or {}).get("estado")
    if est:
        return str(est)
    if e.get("fim"):
        return "voltou"
    return "em_aberto" if not ult or (e.get("d1") or "") >= ult else "sem_noticia"


def estado_tracker(r) -> str:
    """O estado da parada de tracker `r` do pacote (falhas_job, 19/12/2026): em_aberto, voltou, sem_comunicacao (a
    parada que ficou muda) ou sem_noticia (a usina não foi mais lida). Pacote de antes do campo: pelo fim, como era."""
    est = (r or {}).get("estado")
    if est:
        return str(est)
    return "voltou" if r.get("fim") else "em_aberto"


def novas_por_usina(pacote, idade, desde, vistas, hoje, plantas=None) -> list:
    """`pacote` = o pacote de falhas do mês (strings.rows, strings.episodios, trackers.rows); `idade` = o resultado do
    `idade_real` (a data real de quem já vinha parado no dia 1); `desde` = "AAAA-MM-DD HH:MM" da pessoa; `vistas` = as
    chaves que ela já abriu; `hoje` = "AAAA-MM-DD". → [{usina, strings, inversores, trackers, inv, trk}], a com mais
    novidade primeiro. Sem `desde`, lista vazia.

    `inv` e `trk` = QUAIS inversores e trackers, na ordem natural (22/11/2026, Levi, com o print do sino do Nexus: "quando
    eu abrir uma notificação da sala de controle tem que abrir exatamente na usina e nos equipamentos citados, se não, não
    serve"): o link do sino leva a lista e a Sala abre neles.

    `plantas` = {plant_id: nome} das usinas agrupadas que a Sala separa (`plantas_da_entrada`): a linha da planta sai com
    o nome dela, como na tela. A idade real segue pela usina física (é assim que os pacotes antigos a guardam)."""
    if not desde or not isinstance(pacote, dict):
        return []
    st = pacote.get("strings") or {}
    dias = sorted({r.get("dia") for r in (st.get("rows") or []) if r.get("dia")})
    ult, d1mes = ultimo_fechado(dias, hoje), (dias[0] if dias else None)
    real = (idade or {}).get("strings") or {}
    por = {}
    plantas = plantas or {}

    def nome(x):
        return plantas.get(str(x.get("plant_id"))) or x.get("usina")

    def de(usina):
        return por.setdefault(usina, {"usina": usina, "strings": 0, "inv": set(), "trackers": 0, "trk": set()})
    for e in st.get("episodios") or []:
        if not ult or estado_string(e, ult) != "em_aberto":
            continue                                     # já voltou, a confirmar ou sem notícia: não é novidade
        if cadastro_incompleto(e):
            continue                                     # a régua não separa entrada vazia de string parada
        r = real.get(_chave_str(e)) if e.get("d0") == d1mes else None
        d0, ini = (r["d0"], r.get("inicio") or r["d0"]) if r else (e.get("d0"), e.get("inicio") or e.get("d0"))
        k = f"s|{nome(e)}|{e.get('inversor')}|{e.get('string')}|{d0}"
        if str(ini) >= desde and k not in vistas:
            o = de(nome(e))
            o["strings"] += 1
            o["inv"].add(e.get("inversor"))
    for r in (pacote.get("trackers") or {}).get("rows") or []:
        if estado_tracker(r) != "em_aberto":
            continue                                     # o tracker que já voltou (ou ficou mudo) não é novidade
        ini = str(r.get("inicio") or "")
        if ini >= desde and f"t|{nome(r)}|{r.get('tracker')}|{ini[:10]}" not in vistas:
            o = de(nome(r))
            o["trackers"] += 1
            o["trk"].add(str(r.get("tracker") or ""))
    nat = lambda xs: sorted((str(x) for x in xs if x not in (None, "")), key=_ordem_natural)       # noqa: E731
    out = [{"usina": o["usina"], "strings": o["strings"], "inversores": len(o["inv"]), "trackers": o["trackers"],
            "inv": nat(o["inv"]), "trk": nat(o["trk"])} for o in por.values()]
    return sorted(out, key=lambda x: (-(x["strings"] + x["trackers"]), str(x["usina"])))


# ── Os nomes e os grupos das UFVs SÓ na Sala (16/11/2026, noite) ────────────────────────────────────────────────────
# Levi, sobre a engrenagem: "eu deverei também conseguir editar o nome e agrupar UFVs"; e, perguntado: "Só sala!" (não
# muda o Tempo real, o Monitoramento, o Painel NOC nem a ronda) e "cada usina diferente!" (o grupo só junta as usinas na
# lista; cada uma segue com os números dela, nada se soma). O nome novo é RÓTULO: a usina continua sendo a da fonte em
# tudo o que liga dado (falhas, OS, comentários, de-para). A chave é "<fonte da tela>|<id da usina na fonte>".
ARRANJO_MAX, ARRANJO_TEXTO_MAX = 3000, 60
_ARRANJO_CHAVE = re.compile(r"[a-z0-9_-]{1,40}\|[^|\x00-\x1f]{1,80}")


def arranjo_limpo(d) -> dict:
    """{chave: texto} sem vazio, sem espaço sobrando e sem caractere de controle. Fora do formato: ValueError."""
    if d is None:
        return {}
    if not isinstance(d, dict) or len(d) > ARRANJO_MAX:
        raise ValueError("nomes e grupos: um objeto {chave: texto}")
    limpo = {}
    for k, v in d.items():
        if not isinstance(k, str) or not _ARRANJO_CHAVE.fullmatch(k) or not isinstance(v, str):
            raise ValueError("chave ou texto fora do formato")
        v = " ".join(v.split())
        if any(ord(c) < 32 for c in v) or len(v) > ARRANJO_TEXTO_MAX:
            raise ValueError("texto com mais de %d letras ou com caractere de controle" % ARRANJO_TEXTO_MAX)
        if v:
            limpo[k] = v
    return limpo


class Arranjo:
    """O arquivo dos nomes e dos grupos: {"nomes": {chave: nome}, "grupos": {chave: grupo}, "por", "em"}. Gravar troca
    tudo de uma vez (a tela manda o quadro inteiro), com trava e troca atômica, como o visto."""

    def __init__(self, caminho, gravar_atomico=None):
        self.caminho = caminho
        self._trava = threading.Lock()
        self._troca = gravar_atomico or os.replace

    def ler(self) -> dict:
        try:
            with open(self.caminho, encoding="utf-8") as f:
                d = json.load(f)
        except FileNotFoundError:
            d = {}
        if not isinstance(d, dict):
            raise ValueError("arquivo dos nomes e grupos fora do formato")
        return {"nomes": d.get("nomes") or {}, "grupos": d.get("grupos") or {}, "por": d.get("por") or "", "em": d.get("em") or ""}

    def gravar(self, nomes, grupos, quem: str, agora: datetime) -> dict:
        d = {"nomes": arranjo_limpo(nomes), "grupos": arranjo_limpo(grupos), "por": quem or "", "em": agora.strftime("%Y-%m-%d %H:%M")}
        with self._trava:
            os.makedirs(os.path.dirname(self.caminho) or ".", exist_ok=True)
            tmp = self.caminho + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
            self._troca(tmp, self.caminho)
        return d


# ── 7. Os avisos do TEMPO REAL no sino e no pop-up do Nexus (08/12/2026) ───────────────────────────────────────────
# Levi, 08/12/2026: "Ficou muita notificação [...] a minha ideia é mais ter ali o tempo real [...] as ocorrências do tempo
# real [...] conforme fosse vendo [...] só ia aparecendo as novas [...] um pop-up dizendo qual foi a ocorrência [...] tal
# tracker parou". Escolhas dele no esboço: só TRACKER PAROU e STRING SEM CORRENTE (usina e inversor ficam fora: "Só tracker
# e string"); a volta aparece só no sino, sem pop-up. O sino de antes (`novas_por_usina`) somava o que parou desde a 1ª
# abertura da Sala até a pessoa abrir cada usina: em 08/12 eram 84 usinas e 724 ocorrências acumuladas desde 16/11 para uma
# pessoa só. Agora: as ocorrências da aba Ocorrências da Sala (o pacote de falhas do mês, publicado de 30 em 30 min) que
# COMEÇARAM HOJE viram UM aviso por usina a cada publicação em que aparecem; quem viu até onde mora no Nexus.
# Medido no pacote de dezembro: 50 a 70 avisos por dia, em 27 a 34 usinas, até 8 na mesma publicação.
AVISOS_GUARDA_DIAS, AVISOS_MAX, AVISOS_POR_PEDIDO = 3, 1500, 200


def parados_no_fim_do_dia(rows, dia, nova=False) -> set:
    """{(usina, tracker)} dos trackers que seguiam parados no fim de `dia` ("AAAA-MM-DD"): a linha daquele dia sem fim, ou
    com o fim no dia seguinte (a régua fecha assim o tracker que ficou parado até o fim do sol: Aparecida 3, Tracker 64,
    07/12 09:10 → fim "2026-12-08"). O parado de ontem ganha linha nova HOJE (a chave leva a data) e sem isto avisaria todo
    dia; o que voltou ontem e parou de novo hoje é novo (em 08/12: 41 de 242 trackers do dia vinham parados de ontem)."""
    out = set()
    for r in rows or []:
        # QUALQUER parada que cruza a meia-noite, não só a que começou em `dia` (19/12/2026): a de anteontem que seguia
        # aberta ficava de fora, e a linha nova de hoje do mesmo tracker saía no sino como parada nova
        ini = str(r.get("inicio") or "")[:10]
        if not ini or ini > dia:
            continue
        fim = str(r.get("fim") or "")
        # `nova` = o pacote é da régua de 19/12/2026, em que a parada não se parte sem a volta LIDA: a linha que cruzou a
        # meia-noite e fechou hoje COM HORA voltou de verdade, e a parada seguinte do mesmo tracker é nova (sem isto o
        # sino a calaria). Na régua de antes a linha de hoje era o "parou de novo" do mesmo defeito
        if not fim or (fim[:10] > dia and not (nova and len(fim) > 10)):
            out.add((r.get("usina"), str(r.get("tracker") or "")))
    return out


def strings_abertas_no_fim_do_mes(episodios, ultimo_dia) -> set:
    """{(usina, inversor, string)} em aberto no último dia do pacote do mês anterior. No DIA 1 o pacote do mês só tem hoje
    e a parada que vinha de antes começa nele de novo (d0 = dia 1): sem isto, o dia 1 avisaria todas as strings paradas do
    mês anterior como novas (o mesmo furo do "encerrada" no dia 1, `ultimo_fechado`)."""
    return {(e.get("usina"), e.get("inversor"), str(e.get("string") or "")) for e in episodios or []
            if e.get("d1") == ultimo_dia and not e.get("fim")}


# O SINO CONFERE A LEITURA DO MOMENTO (22/12/2026). Levi: "como podemos melhorar a identificação de strings sem corrente e
# trackers parados sem gerar informações precipitadas?"; "faz tudo". O aviso saía do pacote de falhas, montado de hora em
# hora com o registro lido no começo da volta: dos 377 "parou" de tracker de 18, 19 e 21/12, só 108 (29%) fecharam o dia
# parados, e dos 99 errados com a hora da volta lida, 79 já tinham voltado quando o aviso saiu (mediana de 76 min antes). E
# a linha do tracker que voltou some do pacote: o sino nunca se corrigia. Agora:
# - o "parou" de tracker só sai se o registro de AGORA (`trk_hoje.json`, que o worker regrava a cada recálculo) o confirma;
#   o que já anda fica segurado e é conferido de novo a cada publicação;
# - o tracker avisado que o registro vê andando em VOLTA_LEITURAS leituras seguidas ganha o "voltou", com a hora lida;
# - a frota parada é UM aviso da usina no dia (a regra da lista da Sala, 14/12/2026), e o recorrente leva a marca (o corte
#   de 5 dias que o Levi escolheu em 13/12/2026).
# Sem o registro da planta não há o que conferir, e o aviso sai como antes: falta de leitura não prova que o tracker anda.
REC_DIAS = 5
_ANOITECEU = 16 * 60 + 30           # "voltou" dali em diante é o tracker indo dormir (a régua `_TRK_PARADO_ANOITE`)


def _hm(s):
    m = re.match(r"\s*(\d{1,2}):(\d{2})", str(s or ""))
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def registro_de_agora(do_dia, dia) -> dict:
    """O registro de trackers de HOJE ({pid: {"ts", "classes", "eventos", "sem_comunicacao"}}) no que o sino usa: {"dia",
    "pl": {pid: {"ts", "par": [parados agora], "anda": {tracker: a hora da última volta, ou ""}}}}. Parado = a classe do
    dia, ou a última parada ainda sem volta (a parada longa que a classe chama de severo é parada no pacote: 10/12/2026).
    O tracker mudo não está em nenhum dos dois: emudecer não é voltar a andar. Planta não classificada fica de fora."""
    pl = {}
    for pid, ent in (do_dia or {}).items():
        cls = (ent or {}).get("classes")
        if cls is None:
            continue
        par, ult = {str(t) for t, c in cls.items() if (c or {}).get("status") == "parado"}, {}
        for e in ent.get("eventos") or []:
            t, p = str(e.get("tracker") or ""), _hm(e.get("parada"))
            if t and p is not None and p >= ult.get(t, (-1, None))[0]:
                ult[t] = (p, e.get("retorno"))
        mudos = {str(t) for t in ent.get("sem_comunicacao") or ()}
        mudos |= {str(t) for t, c in cls.items() if (c or {}).get("status") == "sem_comunicacao"}
        anda = {}
        for t in {str(t) for t in cls} | set(ult):
            r = _hm(ult[t][1]) if t in ult else -1
            if r is None or r >= _ANOITECEU:
                par.add(t)
            elif t not in par and t not in mudos:
                anda[t] = f"{r // 60:02d}:{r % 60:02d}" if r >= 0 else ""
        pl[str(pid)] = {"ts": round(ent.get("ts") or 0), "par": sorted(par), "anda": anda}
    return {"dia": dia, "pl": pl}


def _anda(vivo, pids, tracker, hoje) -> tuple:
    """(True = a leitura de agora o vê andando, False = segue parado, None = sem leitura dele; "HH:MM" da volta ou ""; o
    carimbo da leitura)."""
    pl = (vivo or {}).get("pl") or {}
    lidas = [pl[p] for p in pids or () if p in pl] if (vivo or {}).get("dia") == hoje else []
    if any(tracker in x["par"] for x in lidas):
        return False, "", 0
    lidas = [x for x in lidas if tracker in x["anda"]]
    if not lidas:
        return None, "", 0
    return True, max(x["anda"][tracker] for x in lidas), max(x["ts"] for x in lidas)


def _dias_com_parada(pacote, frota) -> dict:
    """{chave do equipamento: {dias do mês em que uma parada dele começou}}, como os Recorrentes da lista da Sala: o dia de
    frota parada é da frota, não de cada tracker."""
    out = {}
    for r in (pacote.get("trackers") or {}).get("rows") or []:
        d, p = str(r.get("inicio") or "")[:10], str(r.get("plant_id"))
        if (p, d) not in frota:
            out.setdefault(("t", p, str(r.get("tracker") or "")), set()).add(d)
    for e in (pacote.get("strings") or {}).get("episodios") or []:
        out.setdefault(("s", str(e.get("plant_id")), e.get("inversor"), str(e.get("string") or "")), set()).add(e.get("d0"))
    return out


def inicio_da_parada_em_curso(linhas) -> str:
    """[(inicio, fim)] das linhas de UM equipamento no dia → o início da parada EM CURSO: a última que começou depois de a
    anterior ter voltado. A linha colada na anterior (a régua de antes partia a mesma parada em duas: Aparecida 3, 08/12/2026,
    06:50-10:30 e 10:30-aberto) e tudo o que vem depois de uma linha em aberto são a mesma parada.

    Até 26/12/2026 o aviso levava a 1ª parada do dia: o TRK102 da Altair 5 parou 09:00, voltou 09:40, parou de novo 14:50 e
    o sino das 19:14 dizia "desde 09:00" (30 dos 75 trackers avisados naquele dia tinham duas ou mais paradas)."""
    ini, fim = "", None
    for a, b in sorted(linhas or ()):
        if fim is None or (fim and a > fim):
            ini, fim = a, b
        else:
            fim = max(fim, b) if fim and b else ""       # "" = em aberto: o que vier depois é a mesma parada
    return ini


def ocorrencias_de_hoje(pacote, hoje, trk_ontem=(), str_ontem=(), plantas=None) -> dict:
    """O que COMEÇOU hoje no pacote de falhas do mês → {chave: {"tipo": "s"|"t", "usina", "inversor", "item", "inicio",
    "aberta"}}. `item` = o número da string ou o nome do tracker.

    - string: o episódio com d0 = hoje (a parada que vem de ontem é o mesmo episódio, com d0 antigo); fora o que estava em
      aberto no fim do mês anterior (`str_ontem`, só no dia 1). Chave `s|usina|inversor|string|hoje`.
    - tracker: a linha que começou hoje, de tracker que não seguia parado no fim de ontem (`trk_ontem`, de
      `parados_no_fim_do_dia`); fora o crônico e o sem comunicação (`sem_com_desde`: o tracker mudo não parou, a Sala o chama
      de sem comunicação). Os vários episódios do mesmo tracker no dia são um só (Aparecida 3, 08/12: 06:50-10:30 e
      10:30-aberto). Chave `t|usina|tracker|hoje`.
    - aberta = algum episódio daquela chave sem fim. `plantas` = {plant_id: nome} das usinas que a Sala separa."""
    if not isinstance(pacote, dict):
        return {}
    plantas, trk_ontem, str_ontem = plantas or {}, set(trk_ontem or ()), set(str_ontem or ())
    frota = {(str(f.get("plant_id")), f.get("dia")): [int(f.get("parados") or 0), int(f.get("frota") or 0)]
             for f in (pacote.get("trackers") or {}).get("frota_parada") or []}
    dias = _dias_com_parada(pacote, frota)
    out, linhas = {}, {}

    def nome(x):
        return plantas.get(str(x.get("plant_id"))) or x.get("usina")

    def junta(k, tipo, usina, inv, item, ini, est, x):
        # `voltou` = TODOS os episódios da chave com a volta provada (estado "voltou"): o "a confirmar" e o "sem notícia"
        # não estão em aberto, mas também não voltaram, e o sino não diz "voltou" deles
        aberta, voltou = est == "em_aberto", est == "voltou"
        o = out.get(k)
        if o is None:
            o = out[k] = {"tipo": tipo, "usina": usina, "inversor": inv or "", "item": item, "inicio": ini, "aberta": aberta,
                          "voltou": voltou, "pids": [], "fim": ""}
        else:
            o["aberta"] = o["aberta"] or aberta
            o["voltou"] = o["voltou"] and voltou
        linhas.setdefault(k, []).append((ini, str(x.get("fim") or "")))
        p = str(x.get("plant_id"))
        if p not in o["pids"]:
            o["pids"].append(p)
        o["fim"] = max(o["fim"], str(x.get("fim") or ""))
        n = len(dias.get(("t", p, item) if tipo == "t" else ("s", p, x.get("inversor"), item)) or ())
        if n >= REC_DIAS:
            o["rec"] = max(n, o.get("rec") or 0)
        if tipo == "t" and (p, hoje) in frota:
            o["frota"] = {p: frota[p, hoje]}
    for e in (pacote.get("strings") or {}).get("episodios") or []:
        if e.get("d0") != hoje or (e.get("usina"), e.get("inversor"), str(e.get("string") or "")) in str_ontem:
            continue
        if cadastro_incompleto(e):
            continue                                     # cadastro incompleto não avisa (Monte Aprazível, 10/12/2026)
        u, s = nome(e), str(e.get("string") or "")
        junta(f"s|{u}|{e.get('inversor')}|{s}|{hoje}", "s", u, e.get("inversor"), s,
              str(e.get("inicio") or hoje), estado_string(e), e)
    for r in (pacote.get("trackers") or {}).get("rows") or []:
        ini = str(r.get("inicio") or "")
        t = str(r.get("tracker") or "")
        if ini[:10] != hoje or not t or r.get("cronico") or r.get("sem_com_desde") or (r.get("usina"), t) in trk_ontem:
            continue
        u = nome(r)
        junta(f"t|{u}|{t}|{hoje}", "t", u, r.get("inversor"), t, ini, estado_tracker(r), r)
    for k, l in linhas.items():
        out[k]["inicio"] = inicio_da_parada_em_curso(l)
    return out


def aviso_por_usina(chaves, oc, tipo, quando) -> list:
    """As chaves de UMA publicação → um aviso por usina: {"tipo": "parou"|"voltou", "usina", "em", "inicio", "trackers":
    [nomes], "strings": [{"inversor", "strings": [números]}], "inv", "trk"}, na ordem natural. `inv`/`trk` vão no link da
    Sala (ela abre na usina e nos equipamentos citados, `irParaNovo`). Quando há (22/12/2026): `volta` = [a 1ª, a última]
    hora lida da volta dos trackers; `frota` = [parados, trackers da frota] do dia; `rec` = {"n": quantos do aviso são
    recorrentes, "dias": o maior número de dias com parada no mês}."""
    por = {}
    for k in chaves:
        o = oc.get(k)
        if not o:
            continue
        a = por.setdefault(o["usina"], {"usina": o["usina"], "inicio": o["inicio"], "trk": set(), "str": {}, "volta": [],
                                        "frota": {}, "rec": []})
        a["inicio"] = min(a["inicio"], o["inicio"])
        if tipo == "voltou" and o.get("volta"):
            a["volta"].append(o["volta"])
        if tipo == "parou":
            a["frota"].update(o.get("frota") or {})
            a["rec"] += [o["rec"]] if o.get("rec") else []
        if o["tipo"] == "t":
            a["trk"].add(o["item"])
        else:
            a["str"].setdefault(o["inversor"], set()).add(o["item"])
    nat = lambda xs: sorted((str(x) for x in xs if x not in (None, "")), key=_ordem_natural)      # noqa: E731
    out = []
    for a in por.values():
        invs = nat(a["str"])
        out.append({"tipo": tipo, "usina": a["usina"], "em": quando, "inicio": a["inicio"], "trackers": nat(a["trk"]),
                    "strings": [{"inversor": i, "strings": nat(a["str"][i])} for i in invs], "inv": invs,
                    "trk": nat(a["trk"])})
        if a["volta"]:
            out[-1]["volta"] = [min(a["volta"]), max(a["volta"])]
        if a["frota"]:
            out[-1]["frota"] = [sum(v[0] for v in a["frota"].values()), sum(v[1] for v in a["frota"].values())]
        if a["rec"]:
            out[-1]["rec"] = {"n": len(a["rec"]), "dias": max(a["rec"])}
    return sorted(out, key=lambda x: (x["inicio"], _ordem_natural(x["usina"])))


def fora_da_fonte_da_entrada(entrada) -> tuple:
    """({chave: {"usina", "fonte"}} das plantas que a fonte deixou de listar, {chaves que a fonte lista agora}), pela
    marca `fora_da_fonte` da Entrada do tempo real, planta por planta nas usinas agrupadas. Chave = "<fonte_id>|<plant_id>".
    `fonte` = o rótulo da Sala ("Thopen · API PV"; o cliente com o nome da fonte não se repete: "SEMP")."""
    fora, presentes = {}, set()
    for g in (entrada or {}).get("grupos") or []:
        cli, fon = str(g.get("cliente") or "").strip(), str(g.get("fonte") or "").strip()
        cli = {"CGC": "CGC Energia"}.get(cli, cli)            # como a Sala escreve (22/12/2026)
        rot = fon if not cli or cli.lower() == fon.lower() else f"{cli} · {fon}"
        for u in g.get("usinas") or []:
            for x in (u.get("partes") or [u]):
                pid = x.get("plant_id")
                if pid in (None, ""):
                    continue
                k = f"{g.get('fonte_id')}|{pid}"
                if x.get("fora_da_fonte"):
                    fora[k] = {"usina": str(x.get("nome") or x.get("usina") or u.get("usina") or pid), "fonte": rot}
                else:
                    presentes.add(k)
    return fora, presentes


class Avisos:
    """Os avisos do tempo real, num arquivo JSON da máquina (só o processo web escreve, com trava e troca atômica, como o
    visto). {"seq", "dia", "marca", "oc": {chave: {"aberta", "avisada"}}, "avisos": [{"id", ...aviso_por_usina}],
    "fora": [chaves das usinas que a fonte deixou de listar, já avisadas (`da_fonte`)]}.

    `atualizar` compara a publicação nova do pacote com a MEMÓRIA DO DIA (uma entrada por chave, que não se apaga até o
    dia virar). A 1ª vez que roda (o arquivo não existe: o dia da subida) só SEMEIA, sem avisar o que já estava lá: ninguém
    recebe o dia inteiro de uma vez. Na troca de dia, tudo o que começar no dia novo é novo.

    AS REGRAS (19/12/2026, auditoria das Ocorrências; de 16 a 18/12, de 960 avisos "parou", 71 eram repetição e 13 dos 29
    "voltou" eram falsos):
    - "parou" = a 1ª vez que a chave aparece em aberto no dia. A chave que SOME da publicação fica na memória e, quando
      reaparece, não avisa de novo: a memória só guardava as chaves presentes, e a Ibaté 2 avisou os mesmos 42 trackers às
      12:08 e às 14:28 de 16/12.
    - "voltou" = a chave avisada que aparece fechada, COM A VOLTA PROVADA (`voltou`), em VOLTA_PUBLICACOES publicações
      seguidas. Uma só não basta: Ipixuna do Pará, Inv 2.5 string 10, parou 09:17, "voltou" 11:27, parou 12:08 e seguiu
      parada até 19/12.
    - "parou" de novo só depois de um "voltou" dito: a chave que fechou numa publicação e reabriu na seguinte nunca
      deixou de estar parada para quem lê o sino.

    COM A LEITURA DO MOMENTO (22/12/2026; ver `registro_de_agora`): `atualizar(..., vivo=)` segura o "parou" do tracker que
    já anda (`segura` na memória; a publicação seguinte confere de novo) e dá um aviso só por frota parada no dia; e
    `conferir` diz "voltou" do tracker avisado que anda em VOLTA_LEITURAS leituras seguidas do registro. `vivo` None = a
    régua de antes."""

    VOLTA_PUBLICACOES = 2
    VOLTA_LEITURAS = 2

    def __init__(self, caminho, gravar_atomico=None):
        self.caminho = caminho
        self._trava = threading.Lock()
        self._troca = gravar_atomico or os.replace

    def _ler(self) -> dict:
        try:
            with open(self.caminho, encoding="utf-8") as f:
                d = json.load(f)
        except FileNotFoundError:
            return {}
        if not isinstance(d, dict):
            raise ValueError("arquivo dos avisos fora do formato")
        return d

    def _gravar(self, d) -> None:
        os.makedirs(os.path.dirname(self.caminho) or ".", exist_ok=True)
        tmp = self.caminho + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
        self._troca(tmp, self.caminho)

    def marca(self):
        """A marca da última publicação já comparada (para o `app.py` não ler o pacote à toa)."""
        try:
            return self._ler().get("marca")
        except (OSError, ValueError):
            return None

    def atualizar(self, oc, hoje, marca, agora: datetime, vivo=None) -> int:
        """→ quantos avisos novos saíram. `marca` = a marca da publicação do pacote (a mesma não compara de novo); `vivo` =
        o `registro_de_agora` ({} = a régua nova sem leitura nenhuma: avisa como antes)."""
        marca = list(marca) if isinstance(marca, (list, tuple)) else marca
        with self._trava:
            d = self._ler()
            if d.get("marca") == marca:
                return 0
            semear = not d.get("dia")
            antes = (d.get("oc") or {}) if d.get("dia") == hoje else {}
            agora_txt = agora.strftime("%Y-%m-%d %H:%M")
            novas, voltaram = [], []
            estado = {k: dict(v) for k, v in antes.items() if isinstance(v, dict)}     # a chave que some NÃO sai da memória
            frota = set((d.get("frota") or {}).get("usinas") or []) if (d.get("frota") or {}).get("dia") == hoje else set()
            frota_antes = set(frota)

            def avisa_agora(k, o, e) -> bool:
                """O "parou" sai agora? Guarda em `e` o que o `conferir` precisa, ou desde quando está segurado."""
                if vivo is None or o["tipo"] != "t":
                    return True
                if _anda(vivo, o.get("pids"), o["item"], hoje)[0]:
                    e["aberta"] = False                          # a próxima publicação que a trouxer aberta confere de novo
                    e.setdefault("segura", agora_txt)
                    return False
                if o.get("frota"):
                    if o["usina"] in frota_antes:
                        return False                             # a frota desta usina já foi avisada hoje
                    frota.add(o["usina"])
                e.update(u=o["usina"], t=o["item"], p=o.get("pids") or [], i=o["inicio"])
                return True
            for k, o in oc.items():
                a = antes.get(k)
                if a is None:                                    # a 1ª vez da chave no dia
                    e = estado[k] = {"aberta": bool(o["aberta"]), "avisada": False}
                    if o["aberta"] and not semear and avisa_agora(k, o, e):
                        novas.append(k)
                        e["avisada"] = True
                    continue
                e = estado[k]
                if o["aberta"]:
                    e.pop("fech", None)                          # reabriu antes de o "voltou" sair: nunca deixou de estar parada
                    if not a.get("aberta") and not semear:
                        # fechada para o sino (o "voltou" já foi dito, ou nunca tinha sido avisada) e parada de novo
                        e["aberta"] = True
                        if avisa_agora(k, o, e):
                            novas.append(k)
                            e["avisada"] = True
                    elif not a.get("aberta"):
                        e["aberta"] = True
                elif a.get("aberta"):
                    if not a.get("avisada"):
                        e["aberta"] = False                      # semeada em aberto: fecha sem aviso (ninguém soube dela)
                    elif o.get("voltou", True):
                        n = int(a.get("fech") or 0) + 1
                        if n >= self.VOLTA_PUBLICACOES and not semear:
                            voltaram.append(k)
                            e.pop("fech", None)
                            e["aberta"] = False
                        else:
                            e["fech"] = n
                    else:
                        e.pop("fech", None)                      # sem a volta provada (a confirmar, sem notícia): espera
            if vivo is not None:                                 # a volta que o pacote provou leva a hora dela
                for k in voltaram:
                    f = str(oc[k].get("fim") or "")
                    if oc[k]["tipo"] == "t" and len(f) > 10:
                        oc[k]["volta"] = f[11:16]
            else:                                                # a régua de antes não leva a frota nem o recorrente
                oc = {k: {c: v for c, v in o.items() if c not in ("frota", "rec")} for k, o in oc.items()}
            saem = aviso_por_usina(novas, oc, "parou", agora_txt) + aviso_por_usina(voltaram, oc, "voltou", agora_txt)
            seq, avisos = self._numera(d, saem, agora)
            self._gravar({"seq": seq, "dia": hoje, "marca": marca, "oc": estado, "avisos": avisos,
                          **({"frota": {"dia": hoje, "usinas": sorted(frota)}} if frota else {}),
                          # a memória do `da_fonte`, a do `da_temperatura` e a leitura que o `conferir` já viu seguem
                          **{k: d[k] for k in ("fora", "quente", "vm") if d.get(k)}})
            return len(saem)

    @staticmethod
    def _numera(d, saem, agora) -> tuple:
        """(o novo `seq`, a lista guardada com os `saem` numerados no fim, sem o que passou de AVISOS_GUARDA_DIAS)."""
        seq = int(d.get("seq") or 0)
        for a in saem:
            seq += 1
            a["id"] = seq
        corte = (agora.date() - timedelta(days=AVISOS_GUARDA_DIAS)).isoformat()
        return seq, ([a for a in (d.get("avisos") or []) if str(a.get("em") or "")[:10] >= corte] + saem)[-AVISOS_MAX:]

    def conferir(self, vivo, hoje, agora: datetime) -> int:
        """O tracker AVISADO que o registro de agora vê andando em VOLTA_LEITURAS leituras seguidas da planta → "voltou", com
        a hora lida (sem hora quando o registro não a tem). → quantos avisos saíram. A mesma leitura não conta duas vezes.
        Uma leitura só não basta: é a mesma cautela do "voltou" pelo pacote."""
        if not vivo or vivo.get("dia") != hoje:
            return 0
        with self._trava:
            d = self._ler()
            if d.get("dia") != hoje or d.get("vm") == vivo.get("em"):
                return 0
            oc = {}
            for k, e in (d.get("oc") or {}).items():
                if not (isinstance(e, dict) and e.get("aberta") and e.get("avisada") and e.get("p")):
                    continue
                anda, hora, ts = _anda(vivo, e["p"], e["t"], hoje)
                if anda is None:
                    continue                                     # sem leitura da planta: nem confirma nem desfaz
                if not anda:
                    e.pop("v", None)
                    continue
                v = e.get("v") or []
                if ts not in v:
                    v.append(ts)
                if len(v) < self.VOLTA_LEITURAS:
                    e["v"] = v
                    continue
                e.pop("v", None)
                e["aberta"] = False
                oc[k] = {"tipo": "t", "usina": e["u"], "inversor": "", "item": e["t"], "inicio": e["i"],
                         "volta": hora if hora > e["i"][11:16] else ""}
            saem = aviso_por_usina(list(oc), oc, "voltou", agora.strftime("%Y-%m-%d %H:%M"))
            seq, avisos = self._numera(d, saem, agora)
            d.update(seq=seq, avisos=avisos, vm=vivo.get("em"))
            self._gravar(d)
            return len(saem)

    def resumo(self) -> dict:
        """O que este sino disse e segurou, para comparar a régua nova com a de antes: {"dia", "dias": {dia: {"avisos",
        "trackers", "strings", "voltaram"}}, "seguradas": [{"chave", "desde"}]} (as de hoje que nunca viraram aviso)."""
        d, dias = self._ler(), {}
        for a in d.get("avisos") or []:
            if a.get("tipo") not in ("parou", "voltou"):
                continue
            x = dias.setdefault(str(a.get("em") or "")[:10], {"avisos": 0, "trackers": 0, "strings": 0, "voltaram": 0})
            x["avisos"] += 1
            if a["tipo"] == "voltou":
                x["voltaram"] += len(a.get("trackers") or [])
            else:
                x["trackers"] += len(a.get("trackers") or [])
                x["strings"] += sum(len(s.get("strings") or []) for s in a.get("strings") or [])
        return {"dia": d.get("dia") or "", "dias": dias,
                "seguradas": [{"chave": k, "desde": e["segura"]} for k, e in (d.get("oc") or {}).items()
                              if isinstance(e, dict) and e.get("segura") and not e.get("avisada")]}

    def da_fonte(self, fora, presentes, agora: datetime) -> int:
        """A usina que a FONTE deixou de listar (15/12/2026) → quantos avisos saíram: UM por fonte, com as usinas que
        entraram em `fora` desde a última vez ({"tipo": "fonte", "usina" (a 1ª), "fonte", "usinas", "em", "inicio"}; os
        campos de tracker e de string vão vazios, para quem lê o aviso pelo formato de sempre). `fora` e `presentes` vêm
        do `fora_da_fonte_da_entrada`. Só a chave que a fonte voltou a listar (`presentes`) é esquecida: logo depois de um
        reinício a Entrada vem sem a usina, e esquecê-la ali repetiria o aviso a cada subida. Caso: as 17 plantas que a
        API PV deixou de listar em 11/12/2026 ficaram 4 dias fora da tela sem ninguém ser avisado. Não mexe na
        comparação do pacote de falhas (`atualizar`), nem ela nesta memória."""
        fora, presentes = fora or {}, set(presentes or ())
        with self._trava:
            d = self._ler()
            ja = set(d.get("fora") or [])
            novas = sorted(k for k in fora if k not in ja)
            ficam = (ja - presentes) | set(novas)
            if not novas and ficam == ja:
                return 0
            agora_txt = agora.strftime("%Y-%m-%d %H:%M")
            por = {}
            for k in novas:
                x = fora[k] or {}
                por.setdefault(str(x.get("fonte") or ""), set()).add(str(x.get("usina") or k))
            seq, saem = int(d.get("seq") or 0), []
            for fonte in sorted(por):
                nomes = sorted(por[fonte], key=_ordem_natural)
                seq += 1
                saem.append({"id": seq, "tipo": "fonte", "usina": nomes[0], "fonte": fonte, "usinas": nomes,
                             "em": agora_txt, "inicio": agora_txt, "trackers": [], "strings": [], "inv": [], "trk": []})
            d.update(seq=seq, fora=sorted(ficam), avisos=((d.get("avisos") or []) + saem)[-AVISOS_MAX:])
            self._gravar(d)
            return len(saem)

    def da_temperatura(self, quentes, hoje, agora: datetime) -> int:
        """O ALARME DE TEMPERATURA (Levi, 17/12/2026: "Caso chegue a 50 graus, manda um alarme [...] Manda notificação
        avisando"; do inversor e do módulo) → quantos avisos saíram: UM por usina por dia, na 1ª vez que ela aparece em
        `quentes` ({usina: {"inv", "c", "n", "mod"}}: o inversor mais quente, a temperatura dele, quantos estão em 50 °C
        ou mais e a do módulo; o que a usina não tem fica de fora). Aviso {"tipo": "temperatura", "usina", "em", "inicio",
        "temp": {...}, "inv": [o inversor]}; os campos de tracker e de string vão vazios. A memória (`quente`: {"dia",
        "usinas"}) zera na troca de dia. A 1ª vez que roda (sem a memória: o dia da subida) só SEMEIA, como o `atualizar`:
        às 12:17 de 17/12 eram ~120 usinas acima, e ninguém recebe o dia inteiro de uma vez."""
        quentes = quentes or {}
        with self._trava:
            d = self._ler()
            q = d.get("quente")
            semear = not isinstance(q, dict)
            ja = set((q or {}).get("usinas") or []) if (q or {}).get("dia") == hoje else set()
            novas = sorted((u for u in quentes if u not in ja), key=_ordem_natural)
            if not novas and not semear and (q or {}).get("dia") == hoje:
                return 0
            agora_txt = agora.strftime("%Y-%m-%d %H:%M")
            seq, saem = int(d.get("seq") or 0), []
            for u in ([] if semear else novas):
                x = quentes.get(u) or {}
                t = {k: x[k] for k in ("inv", "c", "n", "mod") if x.get(k) not in (None, "")}
                seq += 1
                saem.append({"id": seq, "tipo": "temperatura", "usina": u, "em": agora_txt, "inicio": agora_txt, "temp": t,
                             "trackers": [], "strings": [], "inv": [str(t["inv"])] if t.get("inv") else [], "trk": []})
            d.update(seq=seq, quente={"dia": hoje, "usinas": sorted(ja | set(novas), key=_ordem_natural)},
                     avisos=((d.get("avisos") or []) + saem)[-AVISOS_MAX:])
            self._gravar(d)
            return len(saem)

    def so_temperatura_de(self, usinas) -> int:
        """Tira do arquivo os avisos de temperatura de usinas fora de `usinas` → quantos saíram (17/12/2026, Levi, uma hora
        depois de subir o alarme: "eu quero só para Alves Lima [...] Pode tirar de todas as outras usinas"; das 14:03 às
        14:18 tinham saído 23, de outras fontes). A memória `quente` perde as mesmas usinas. Sem nada a tirar, não grava."""
        usinas = set(usinas or ())
        with self._trava:
            d = self._ler()
            lista = d.get("avisos") or []
            fica = [a for a in lista if a.get("tipo") != "temperatura" or a.get("usina") in usinas]
            if len(fica) == len(lista):
                return 0
            q = d.get("quente")
            if isinstance(q, dict):
                q = {**q, "usinas": [u for u in q.get("usinas") or [] if u in usinas]}
            d.update(avisos=fica, **({"quente": q} if isinstance(q, dict) else {}))
            self._gravar(d)
            return len(lista) - len(fica)

    def depois_de(self, apos, limite=AVISOS_POR_PEDIDO) -> dict:
        """{"seq", "dia", "avisos"}: os avisos com id > `apos`, do mais antigo ao mais novo, no máximo `limite` (os mais
        novos). `apos` None = os últimos `limite`."""
        d = self._ler()
        lista = d.get("avisos") or []
        if apos is not None:
            lista = [a for a in lista if int(a.get("id") or 0) > apos]
        return {"seq": int(d.get("seq") or 0), "dia": d.get("dia") or "", "avisos": lista[-limite:]}


# ── Strings em furto (Levi, 10/12/2026) ──────────────────────────────────────────────────────────────────────────────
# "Na sala de controle, nos cards de usina, gostaria que ao clicar com o botão direito em cima da string, ficasse com uma
# borda tracejada em laranja. E aí vai ser para contar as strings em furto, tá certo? Que aí eu vou ter uma noção desse
# acompanhamento desses furtos." É uma marca de quem acompanha, no estado da plataforma (`strings_furto`), com a chave
# da trava (planta|inversor|string). Não tranca, não muda a conta de strings fora nem alarme: por isso não invalida
# cache nenhum. A 1ª marca fica (quem e quando): o acompanhamento conta desde ela, e marcar de novo não a troca.
def _curto(v, n) -> str:
    return " ".join(str(v or "").split())[:n]


def furto_marcar(est, plant_id, inv_id, strings, furto, quem="", quando="", usina="", fonte="", inversor="") -> int:
    """Marca (ou tira a marca de) furto das `strings` de um inversor em `est` ({chave: {...}}), no lugar. Devolve quantas
    strings ficam marcadas ao todo. Pedido sem planta, sem inversor, sem string ou com "|" (quebraria a chave) levanta
    ValueError ANTES de mexer em qualquer coisa."""
    pid, iid = _curto(plant_id, 80), _curto(inv_id, 80)
    nomes = [_curto(s, 40) for s in (strings or [])]
    if not pid or not iid or not nomes or any(not s or "|" in s for s in nomes) or "|" in pid or "|" in iid:
        raise ValueError("plant_id, inv_id e string são obrigatórios")
    for s in nomes:
        k = f"{pid}|{iid}|{s}"
        if not furto:
            est.pop(k, None)
        elif k not in est:
            est[k] = {"usina": _curto(usina, 80), "fonte": _curto(fonte, 40), "inversor": _curto(inversor, 40),
                      "string": s, "por": _curto(quem, 120), "em": _curto(quando, 19)}
    return len(est)


def furto_para_tela(est) -> dict:
    """As marcas como a tela as recebe: sem quem marcou (a regra dos comentários, 03/11/2026: o e-mail de quem escreveu
    não vai para a tela; fica no estado e no log da máquina)."""
    return {k: {c: v for c, v in x.items() if c != "por"} for k, x in (est or {}).items() if isinstance(x, dict)}


# ── 4. Por que a usina está nesta cor (16/12/2026) ──────────────────────────────────────────────────────────────────
# Levi, 16/12/2026: "aquelas cores ali do lado das usinas, verde, vermelho, laranja, eu gostaria que ao passar o mouse em
# cima da usina ou em cima daquela bolinha, explicasse exatamente por que está naquela cor". A régua é a do macro
# (`app._macro_status` e `_macro_causa`): aqui só se escreve, com os números da linha, o que decidiu a cor. Quem lê pode
# não ser da Performance: a frase diz a regra junto (5 strings ou mais é vermelho, de 1 a 4 é laranja).
COR_DA_SITUACAO = {"ok": "Verde", "atencao": "Laranja (atenção)", "critico": "Vermelho (crítico)",
                   "sem_producao": "Vermelho (sem produção)", "sem_comm": "Lilás (sem comunicação)",
                   "desligada": "Cinza (desligada)"}


def _pl(n, um, varios) -> str:
    return f"{n} {um if n == 1 else varios}"


def _quando(ts) -> str:
    """'2026-12-16 06:10:00' → '16/12 às 06:10'. O sufixo Z é UTC (a RenoGrid): sai na hora de Brasília (27/12/2026)."""
    t = str(ts or "")
    if t.endswith("Z"):
        try:
            t = str(datetime.fromisoformat(t[:-1]) + timedelta(hours=FUSO_BRASILIA_H))
        except ValueError:
            return ""
    return f"{t[8:10]}/{t[5:7]} às {t[11:16]}" if len(t) >= 16 else ""


_RX_PADRAO = re.compile(r"^(?P<inv>.+?) a (?P<r>-?\d+) % do padrão de (?P<b>-?\d+) % \([-+]?\d+ pp, (?P<q>[^)]+)\)(?P<resto>.*)$")
_RX_PARADOS = re.compile(r"(\d+)/(\d+) inversores parados")


def _padrao_frase(cor, st, causa) -> str:
    """A causa da régua do padrão por inversor (`app._inv_padrao_causa`: "Inversor 1.6 a 84 % do padrão de 102 % (-18 pp,
    11/12) · +2 inversor(es) abaixo do padrão") em frase. Formato que não casa vai como veio."""
    m = _RX_PADRAO.match(causa)
    if not m:
        return f"{cor}: {causa}."
    q = m["q"].strip()
    quando = q if q == "ontem" else f"em {q}"
    extra = []
    for parte in [x.strip() for x in m["resto"].split(" · ") if x.strip()]:
        k = re.match(r"^\+(\d+) inversor\(es\) abaixo do padrão$", parte)
        z = re.match(r"^(\d+) inversor\(es\) parado\(s\)$", parte)
        if k:
            extra.append("mais " + _pl(int(k[1]), "inversor abaixo do padrão", "inversores abaixo do padrão"))
        elif z:
            extra.append(_pl(int(z[1]), "inversor parado", "inversores parados") + " agora")
        else:
            extra.append(parte)
    quanto = "muito abaixo" if st == "critico" else "abaixo"
    return (f"{cor}: o {m['inv']} rendeu {quanto} do padrão dele {quando}: {m['r']}%, quando o normal dele é {m['b']}%"
            + ("; " + "; ".join(extra) if extra else "") + ".")


def _kw_txt(kw) -> str:
    """'850 kW', '1,2 MW' (o `kw_txt` do Monitoramento do COS); sem número, '—'."""
    if not isinstance(kw, (int, float)) or isinstance(kw, bool):
        return "—"
    return f"{kw / 1000:.1f}".replace(".", ",") + " MW" if abs(kw) >= 1000 else f"{kw:.0f} kW"


def _do_cos(causa) -> str:
    """Os pedaços da causa que falam do COS ("o logger do COS sem leitura nova desde 13:50"), para a frase da cor."""
    return "; ".join(p for p in str(causa or "").split(" · ") if "COS" in p)


def _cor_pelo_cos(cor, st, u, vc) -> str:
    """A cor que o logger do COS decidiu (`via_cos`, 18/12/2026): a fonte da usina sem leitura nova e o logger lendo ao
    vivo. A frase diz as duas coisas, para ninguém achar que a API PV voltou."""
    q = _quando(u.get("ultima_leitura"))
    if u.get("fonte_pausada"):                    # a SunOp pausada por nós (27/12/2026): não é a fonte que falhou
        fonte = u["fonte_pausada"] + (f", com a última leitura em {q}" if q else "")
    else:
        fonte = ("a API PV não respondeu agora" if u.get("fonte_sem_resposta") else
                 "a fonte não manda leitura nova desta usina") + (f" (a última chegou em {q})" if q else "")
    on, tot, lido = vc.get("inv_on"), vc.get("inv_tot"), vc.get("lido") or "—"
    # a conta desconhecida (None) não vira "None de 10" nem zero (revisão de 19/12/2026): a frase fica sem ela
    conta = f"{on} de {tot} inversores, " if isinstance(on, int) and isinstance(tot, int) else ""
    if st == "ok":
        return (f"{cor}: {fonte}, mas o logger do COS lê a usina gerando: {conta}{_kw_txt(vc.get('kw'))} às "
                f"{lido}. As strings não se julgam pelo logger.")
    off = u.get("inv_off")
    if st == "critico":
        quantos = (f"{off} de {tot} inversores parados" if isinstance(off, int) and off and isinstance(tot, int) else
                   _pl(off, "inversor parado", "inversores parados") if isinstance(off, int) and off else "inversor parado")
        return f"{cor}: {fonte}, e o logger do COS lê {quantos} às {lido}, com a usina gerando."
    return (f"{cor}: {fonte}, e o logger do COS lê a usina parada"
            + (f", {off} de {tot} inversores sem gerar" if isinstance(off, int) and off and isinstance(tot, int) else "")
            + f" às {lido}.")


def cor_porque(u, str_critico=5) -> str:
    """A frase do passar o mouse na bolinha da usina (ou da planta da usina agrupada): a cor e o que a decidiu. Com a tabela
    da fonte atrasada na plataforma (`tabela_de`, 21/12/2026) ou a SunOp pausada (`fonte_pausada`, 27/12/2026), a hora em que
    ela foi lida vai no fim."""
    frase, u = _cor_porque(u, str_critico), u or {}
    de, pausa, q = u.get("tabela_de"), u.get("fonte_pausada"), _quando(u.get("ultima_leitura"))
    if frase and de:
        return f"{frase} É a leitura das {de}: a tabela desta fonte está atrasada na plataforma."
    if frase and pausa and q and u.get("status") != "sem_comm" and not u.get("via_cos"):     # nesses dois a frase já diz
        return f"{frase} É a leitura de {q}: {pausa}."
    return frase


def _cor_porque(u, str_critico=5) -> str:
    u = u or {}
    st, causa = u.get("status") or "", str(u.get("causa") or "").strip().rstrip(".")
    cor = COR_DA_SITUACAO.get(st)
    if not cor:
        return causa
    vc = u.get("via_cos")
    if isinstance(vc, dict) and st in ("ok", "critico", "sem_producao"):
        return _cor_pelo_cos(cor, st, u, vc)
    off, n, sf = u.get("inv_off"), u.get("qtd_inversores"), int(u.get("strings_faltando") or 0)
    strs = lambda k: _pl(k, "string abaixo do esperado", "strings abaixo do esperado")
    if st == "ok":
        if causa.startswith("Sem visão por string"):
            return (f"{cor}: a fonte não mostra a corrente de cada string desta usina, então só os inversores são julgados,"
                    " e nenhum está fora do padrão.")
        if causa.startswith("Baixa irradiância"):
            return f"{cor}: pouca luz agora (nuvem, começo ou fim do dia); com pouca luz não se julga string nem inversor."
        if causa.startswith("Sem sol na última leitura"):          # o sol já subiu e a leitura ainda é a da noite (27/12/2026)
            return (f"{cor}: a última leitura, de {_quando(u.get('ultima_leitura'))}, foi feita sem sol na usina; nada se "
                    "julga até chegar outra.")
        if causa.startswith("Sem sol"):
            return f"{cor}: sem sol na usina agora; nada se julga ao vivo."
        if causa in ("", "Normal"):
            return f"{cor}: tudo normal agora, nenhum inversor parado e nenhuma string abaixo do esperado."
        return f"{cor}: {causa}."
    if st == "sem_producao":
        m = _RX_PARADOS.search(causa)         # a causa traz a conta dela (a Boa Esperança do Sul 2 vinha com inv_off 0)
        if m:
            return f"{cor}: a usina está parada de dia, {m[1]} de {m[2]} inversores sem gerar."
        if isinstance(off, int) and off and isinstance(n, int) and n:
            return f"{cor}: a usina está parada de dia, {off} de {n} inversores sem gerar."
        return f"{cor}: a usina está gerando quase nada de dia."
    if st == "sem_comm":
        if u.get("fora_da_fonte"):
            return f"{cor}: {causa}."
        q = _quando(u.get("ultima_leitura"))
        # o que o logger do COS disse dela (18/12/2026): sem leitura nova também, ou sem par certo; vai no fim da frase
        cos = _do_cos(causa)
        cos = f" No COS: {cos}." if cos else ""
        if u.get("fonte_pausada"):                # a pausa é nossa: a usina não calou, ninguém a leu (27/12/2026)
            return (f"Lilás (sem leitura nova): {u['fonte_pausada']}."
                    + (f" A última leitura chegou em {q} e não diz se a usina está gerando agora." if q else "") + cos)
        if causa.startswith("Telemetria parada"):
            return (f"{cor}: a última leitura chegou {'em ' + q if q else 'há mais de 2 h'}, e passou de 2 h sem leitura nova"
                    " enquanto as outras usinas seguem mandando." + cos)
        if u.get("fonte_sem_resposta"):           # a API PV deu erro nesta volta: não é o link da usina (18/12/2026)
            return f"{cor}: a API PV não respondeu agora" + (f"; a última leitura chegou em {q}." if q else ".") + cos
        return f"{cor}: a fonte não está mandando leitura desta usina" + (f"; a última chegou em {q}." if q else ".") + cos
    if st == "desligada":
        return f"{cor}: {causa or 'usina desligada'}."
    if "% do padrão de" in causa:               # a régua do padrão por inversor (o último dia julgado)
        return _padrao_frase(cor, st, causa)
    if st == "critico":
        if causa.startswith("Baixa irradiância") and " · " in causa:
            return f"{cor}: pouca luz agora, mas {causa.split(' · ', 1)[1]}."
        if isinstance(off, int) and off > 0:
            de = f" de {n}" if isinstance(n, int) and n else ""
            return (f"{cor}: {_pl(off, 'inversor parado', 'inversores parados')}{de}, com a usina gerando"
                    + (f", e {strs(sf)}." if sf else "."))
        if sf >= str_critico:
            return f"{cor}: {strs(sf)} agora (com {str_critico} ou mais fica vermelho; de 1 a {str_critico - 1}, laranja)."
    if st == "atencao" and 0 < sf < str_critico:
        return f"{cor}: {strs(sf)} agora (com {str_critico} ou mais fica vermelho)."
    return f"{cor}: {causa}." if causa else f"{cor}."


def com_cor_porque(entrada, str_critico=5):
    """Põe `cor_porque` em cada usina e em cada planta (`partes`) da Entrada do tempo real. Devolve a mesma Entrada."""
    for g in (entrada or {}).get("grupos") or []:
        for u in g.get("usinas") or []:
            u["cor_porque"] = cor_porque(u, str_critico)
            for q in u.get("partes") or []:
                q["cor_porque"] = cor_porque(q, str_critico)
    return entrada
