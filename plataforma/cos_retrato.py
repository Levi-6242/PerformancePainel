# -*- coding: utf-8 -*-
"""O retrato do COS no servidor (18/12/2026).

Levi, 18/12/2026: "Por que tantas usinas estão como sem comunicação, sendo que a gente tem elas na porra do COS também?
[...] Só resolve essa porra aí." Naquele dia 94 das 142 usinas da tabela Thopen · API PV estavam "sem comunicação" e 89
delas tinham leitura da própria API PV no dia: a API PV ficou lenta desde ~09:30, o `process_plant` engolia o erro, a
linha virava `sem_dados`, entrava a última leitura guardada com `falha_comunicacao` e o macro dava `sem_comm`. O
Monitoramento do COS lia essas usinas ao vivo pelo logger, mas só a TELA da Sala lia o COS (pelo Nexus); o servidor,
que decide a cor, nunca. Decisão (o Levi pode vetar antes da subida): a usina que o COS lê ao vivo NÃO fica "sem
comunicação".

Como: o Nexus empurra o retrato das usinas do Monitoramento do COS para `POST /api/cos/retrato` (o contrato abaixo, o
MESMO do lado do Nexus); a plataforma guarda em disco e o rollup do macro (`app._macro_item`) consulta. Aqui, só o puro:
- `chave`, `validar`, `gravar`, `ler`: o contrato e o arquivo;
- `ligacao`: o logger do COS → a planta da Sala, determinística (a tabela fixa, o código do cadastro e o número, e o
  nome INTEIRO igual que dá uma planta só; nada de nome parecido: ligação errada é pior que faltando);
- `da_planta` e `sobre_sem_comm`: a regra, num ponto só.

O CONTRATO (idêntico no Nexus; mudou lá, muda aqui no mesmo trabalho):
  ROTULO = b"nexus/cos/retrato/v1", VERSAO = 1; a chave é o HMAC-SHA256 da NEXUS_SSO_CHAVE com o ROTULO (sem a
  NEXUS_SSO_CHAVE, ou com menos de 32 caracteres, não existe: a mesma regra do `recoleta_apipv.chave_do_nexus`).
  POST /api/cos/retrato, cabeçalho X-Cos-Chave, JSON {versao, gerado_em, copia_lida_em, velha, erro, usinas: [linha]},
  horários de Brasília sem fuso; linha = {id, fonte, codigo, nome, sub_usina, cliente, kw, inversores_online,
  inversores_total, situacao, situacao_chave, grupo, tom, fresca, lido_em, minutos_atras, alarme}.
  200 {"ok": true, "usinas": n (as aceitas), "descartadas": d, "descartada_motivo": o da primeira ou null, "sem_hora":
  as de `lido_em` no futuro}; erro {"ok": false, "motivo"}; 401 chave; 400 só o que é do retrato inteiro (forma, versão, `gerado_em` mais de 5
  min no futuro); a LINHA ruim é descartada e a de `lido_em` mais de 5 min no futuro fica sem a hora (19/12/2026); 413
  corpo > 1 MB ou > 600 usinas; sem a NEXUS_SSO_CHAVE na plataforma, 404 (inerte).
"""
import hashlib
import hmac
import json
import math
import os
import re
import threading
import unicodedata
from datetime import datetime, timedelta
from datas import ler_data

ROTULO = b"nexus/cos/retrato/v1"
VERSAO = 1
CHAVE_MINIMA = 32                 # a mesma régua da porta única e do `recoleta_apipv.chave_do_nexus`
MAX_BYTES = 1_000_000
MAX_USINAS = 600
FUTURO_TOL_MIN = 5                # relógios de dois servidores: até 5 min "no futuro" é desvio de relógio, não erro
FRESCO_MIN = 15                   # o logger lido há até 15 min é leitura de AGORA
RETRATO_VELHO_MIN = 10            # o retrato inteiro com mais de 10 min: o Nexus parou de mandar
FONTE_LOGGER = "SCADA Grid"       # só o logger é leitura independente: o SunOP do COS é a mesma API da Athon
FONTES = frozenset({"SCADA Grid", "SunOP", "SolarEdge"})
SITUACOES = frozenset({"GERANDO", "PAROU", "SEM_COMUNICACAO", "SEM_INVERSOR", "STANDBY", ""})
MOTIVOS = frozenset({"PAROU", "SEM_COMUNICACAO"})
_FMT = "%Y-%m-%dT%H:%M:%S"


class Recusa(Exception):
    """O retrato recusado: `status` (400 ou 413) e o motivo, que volta ao Nexus no corpo da resposta."""

    def __init__(self, status: int, motivo: str):
        super().__init__(motivo)
        self.status, self.motivo = status, motivo


def chave(sso) -> str:
    """A chave do retrato: HMAC-SHA256 da NEXUS_SSO_CHAVE com o ROTULO. Sem ela (ou curta demais), "" (não existe)."""
    s = str(sso or "")
    if len(s) < CHAVE_MINIMA:
        return ""
    return hmac.new(s.encode("utf-8"), ROTULO, hashlib.sha256).hexdigest()


def instante(v):
    """'AAAA-MM-DDTHH:MM:SS' (Brasília, sem fuso) → datetime; o resto → None."""
    if not isinstance(v, str):
        return None
    try:
        return ler_data(v.strip()[:19], _FMT)
    except ValueError:
        return None


def _hm(t) -> str:
    return t.strftime("%H:%M") if t else ""


def _quando(t, agora) -> str:
    """A hora de uma leitura velha: "HH:MM" se é de hoje, "dd/mm HH:MM" se não. Na 1ª hora no ar (19/12/2026, 12:48) a
    Aparecida 3 dizia "o logger do COS sem leitura nova desde 14:15": era o logger calado havia quase 4 dias (5.669 min), e
    a hora solta lia como hoje à tarde, no futuro."""
    if not t:
        return ""
    return _hm(t) if agora is None or t.date() == agora.date() else t.strftime("%d/%m %H:%M")


def _num(v):
    # o NaN e o infinito passam no json.loads do Python e não são número de leitura nenhuma
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def _inteiro(v):
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and float(v).is_integer() else None


def _texto_ou_vazio(v, campo, n=200) -> str:
    if v is None:
        return ""
    if not isinstance(v, str):
        raise Recusa(400, f"{campo}: um texto")
    return v[:n]


# ── o contrato: validar e guardar ────────────────────────────────────────────────────────────────────────────────
def _alarme(a, i):
    if a is None:
        return None
    if not isinstance(a, dict) or a.get("motivo") not in MOTIVOS:
        raise Recusa(400, f"usinas[{i}].alarme: null ou {{motivo: PAROU | SEM_COMUNICACAO, ...}}")
    return {"motivo": a["motivo"], "texto": _texto_ou_vazio(a.get("texto"), f"usinas[{i}].alarme.texto"),
            "desde_min": _num(a.get("desde_min")), "inversores_fora": _inteiro(a.get("inversores_fora")),
            "total_inversores": _inteiro(a.get("total_inversores"))}


def _linha(x, i, limite_futuro):
    if not isinstance(x, dict):
        raise Recusa(400, f"usinas[{i}]: um objeto")
    lid = x.get("id")
    if not isinstance(lid, str) or not lid.strip():
        raise Recusa(400, f"usinas[{i}].id: o id do logger no COS")
    if x.get("fonte") not in FONTES:
        raise Recusa(400, f"usinas[{i}].fonte: SCADA Grid, SunOP ou SolarEdge")
    sit = x.get("situacao_chave")
    sit = "" if sit is None else sit
    if sit not in SITUACOES:
        raise Recusa(400, f"usinas[{i}].situacao_chave: GERANDO, PAROU, SEM_COMUNICACAO, SEM_INVERSOR, STANDBY ou vazio")
    for campo in ("kw", "minutos_atras"):
        if x.get(campo) is not None and _num(x.get(campo)) is None:
            raise Recusa(400, f"usinas[{i}].{campo}: um número ou null")
    for campo in ("inversores_online", "inversores_total"):
        if x.get(campo) is not None and _inteiro(x.get(campo)) is None:
            raise Recusa(400, f"usinas[{i}].{campo}: um inteiro ou null")
    sub = x.get("sub_usina")
    if sub is not None and not isinstance(sub, (str, int, float)) or isinstance(sub, bool):
        raise Recusa(400, f"usinas[{i}].sub_usina: um número, um texto ou null")
    lido = x.get("lido_em")
    futuro = False
    if lido is not None:
        t = instante(lido)
        if t is None:
            raise Recusa(400, f"usinas[{i}].lido_em: AAAA-MM-DDTHH:MM:SS (Brasília) ou null")
        # no futuro: o relógio de um dos lados está errado, e a leitura pareceria fresca para sempre. A linha fica, SEM a
        # hora (não conta como fresca; o logger dela segue "sem leitura agora")
        futuro = t > limite_futuro
    if not isinstance(x.get("fresca"), bool):
        raise Recusa(400, f"usinas[{i}].fresca: true ou false")
    return {"id": lid.strip()[:80], "fonte": x["fonte"], "codigo": _texto_ou_vazio(x.get("codigo"), f"usinas[{i}].codigo", 40),
            "nome": _texto_ou_vazio(x.get("nome"), f"usinas[{i}].nome", 120),
            "sub_usina": (_inteiro(sub) if isinstance(sub, float) else (sub[:20] if isinstance(sub, str) else sub)),
            "cliente": _texto_ou_vazio(x.get("cliente"), f"usinas[{i}].cliente", 80), "kw": _num(x.get("kw")),
            "inversores_online": _inteiro(x.get("inversores_online")),
            "inversores_total": _inteiro(x.get("inversores_total")),
            "situacao": _texto_ou_vazio(x.get("situacao"), f"usinas[{i}].situacao", 80), "situacao_chave": sit,
            "grupo": _texto_ou_vazio(x.get("grupo"), f"usinas[{i}].grupo", 40),
            "tom": _texto_ou_vazio(x.get("tom"), f"usinas[{i}].tom", 20), "fresca": x["fresca"] and not futuro,
            "lido_em": None if lido is None or futuro else lido.strip()[:19],
            "minutos_atras": None if futuro else _num(x.get("minutos_atras")),
            "alarme": _alarme(x.get("alarme"), i), **({"lido_em_no_futuro": lido.strip()[:19]} if futuro else {})}


def validar(corpo, agora: datetime) -> dict:
    """O retrato limpo (só os campos do contrato) ou `Recusa` (400; 413 com mais de MAX_USINAS usinas). `agora` é a hora
    de Brasília do servidor.

    Recusa só o que é do retrato INTEIRO: a forma, a versão e o `gerado_em` (mais de FUTURO_TOL_MIN no futuro: o relógio
    errado). Uma linha ruim não derruba as outras 165 (revisão de 19/12/2026: um `kw` em texto numa usina deixava a Sala
    inteira sem o COS): a linha com campo inválido, ou com o id repetido, é DESCARTADA (`descartadas` e o motivo da
    primeira, `descartada_motivo`, voltam ao Nexus), e a com `lido_em` mais de FUTURO_TOL_MIN no futuro fica sem a hora
    (`lido_em` None, `fresca` falsa: não conta como leitura de agora)."""
    if not isinstance(corpo, dict):
        raise Recusa(400, "o corpo: um objeto JSON")
    v = corpo.get("versao")
    if isinstance(v, bool) or v != VERSAO:
        raise Recusa(400, f"versao: {VERSAO}")
    limite = agora + timedelta(minutes=FUTURO_TOL_MIN)
    gerado = instante(corpo.get("gerado_em"))
    if gerado is None:
        raise Recusa(400, "gerado_em: AAAA-MM-DDTHH:MM:SS (Brasília)")
    if gerado > limite:
        raise Recusa(400, f"gerado_em no futuro ({corpo.get('gerado_em')}): o relógio de um dos lados está errado")
    copia = corpo.get("copia_lida_em")
    if copia is not None and instante(copia) is None:
        raise Recusa(400, "copia_lida_em: AAAA-MM-DDTHH:MM:SS (Brasília) ou null")
    if not isinstance(corpo.get("velha"), bool):
        raise Recusa(400, "velha: true ou false")
    erro = corpo.get("erro")
    if erro is not None and not isinstance(erro, str):
        raise Recusa(400, "erro: um texto ou null")
    us = corpo.get("usinas")
    if not isinstance(us, list):
        raise Recusa(400, "usinas: uma lista")
    if len(us) > MAX_USINAS:
        raise Recusa(413, f"usinas: no máximo {MAX_USINAS}")
    linhas, ids, fora = [], set(), []
    for i, x in enumerate(us):
        try:
            ln = _linha(x, i, limite)
        except Recusa as e:
            fora.append(e.motivo)
            continue
        if ln["id"] in ids:                   # o id é a chave da ligação: o segundo apagaria o primeiro
            fora.append(f"usinas[{i}].id repetido ({ln['id']})")
            continue
        ids.add(ln["id"])
        linhas.append(ln)
    return {"versao": VERSAO, "gerado_em": corpo["gerado_em"].strip()[:19],
            "copia_lida_em": copia.strip()[:19] if copia is not None else None, "velha": corpo["velha"],
            "erro": erro[:300] if erro else None, "usinas": linhas, "descartadas": len(fora),
            "descartada_motivo": fora[0] if fora else None,
            "sem_hora": sum(1 for x in linhas if x.get("lido_em_no_futuro"))}


def gravar(caminho: str, retrato: dict, substituir=os.replace, recebido_em: str | None = None) -> None:
    """Grava inteiro ou nada (o arquivo temporário e a troca atômica): o rollup do worker lê o mesmo arquivo a qualquer
    hora e não pode pegar meio retrato. O temporário é de cada gravação (o processo e a thread): dois retratos chegando
    juntos não escrevem no mesmo arquivo."""
    d = dict(retrato, recebido_em=recebido_em or datetime.now().strftime(_FMT))
    os.makedirs(os.path.dirname(caminho) or ".", exist_ok=True)
    tmp = f"{caminho}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        substituir(tmp, caminho)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


_LIDO = {}                         # caminho → (mtime_ns, tamanho, retrato): o web e o worker leem o mesmo arquivo
_LIDO_TRAVA = threading.Lock()


def ler(caminho: str):
    """O retrato guardado, ou None (sem arquivo, ou ilegível). Relido só quando o arquivo muda (data de modificação e
    tamanho): o rollup consulta a cada volta, e o Nexus troca o arquivo de minuto em minuto."""
    try:
        st = os.stat(caminho)
    except OSError:
        return None
    marca = (st.st_mtime_ns, st.st_size)
    with _LIDO_TRAVA:
        c = _LIDO.get(caminho)
        if c and c[0] == marca:
            return c[1]
    try:
        with open(caminho, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    d = d if isinstance(d, dict) and isinstance(d.get("usinas"), list) else None
    with _LIDO_TRAVA:
        _LIDO[caminho] = (marca, d)
    return d


# ── a ligação: o logger do COS → a planta da Sala ────────────────────────────────────────────────────────────────
# A TABELA FIXA: a mesma `COS_APELIDO` da Sala (templates/sala_controle.html, 17/12/2026), pelo id do logger ou pelo
# código: o que o cadastro não liga pelo código. A Pacaembu vem do COS sem código, as Pharmas 3 e 4 com o THPN-PHS100 (no
# cadastro são a PHS300 e a PHS400), a Rio do Peixe com um código que o cadastro não tem e as da 2C com o nome de lá.
# Corrigido o cadastro, a linha sai daqui E de lá (o teste confere que as duas são a mesma tabela).
APELIDO = {"2C-IPX100": "Ipixuna do Pará", "2C-UNI100": "União 1 e 2", "APOL-RDP100": "Rio do Peixe I e II",
           "scada-pha03": "Pharma III", "scada-pha04": "Pharma IV", "scada-arbr": "Pacaembu - Sítio Areia Branca 1.1",
           "scada-arbrb": "Pacaembu - Sítio Areia Branca 1.2"}

_TOKEN = r"\d+(?:\.\d+)?|[ivx]{1,5}"
_RX_NUM = re.compile(rf"(?:^|\s)({_TOKEN})$")
_RX_LISTA = re.compile(rf"\s((?:{_TOKEN})(?:\s+(?:{_TOKEN}))*\s+e\s+(?:{_TOKEN}))$")   # a vírgula já virou espaço
_ROMANO = {"i": 1, "v": 5, "x": 10}


def norm_n(s) -> str:
    """O `normN` da Sala: sem acento, minúsculo, só letra, número e espaço."""
    t = unicodedata.normalize("NFD", str(s or ""))
    t = "".join(c for c in t if not "\u0300" <= c <= "\u036f").lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", t)).strip()


def _norm_com_ponto(s) -> str:
    t = unicodedata.normalize("NFD", str(s or ""))
    t = "".join(c for c in t if not "\u0300" <= c <= "\u036f").lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9. ]", " ", t)).strip(" .")


def _valor(t: str) -> str:
    if any(c.isdigit() for c in t):
        return t
    tot = 0
    for k, c in enumerate(t):
        v, prox = _ROMANO[c], (_ROMANO[t[k + 1]] if k + 1 < len(t) else 0)
        tot += -v if v < prox else v
    return str(tot)


def numero(s):
    """O número do fim do nome, em texto ("Altair 1" → "1"; o romano vale o mesmo: "Céu Azul III" → "3"; "Junco 2.1" →
    "2.1"). É o `numDe` da Sala com UMA diferença, de propósito: lá o ponto vira espaço antes ("Junco 2.1" dá "1"), o que
    não faz mal porque a tela casa pelo nome inteiro antes do código. Aqui, sem o nome, o "1" da Junco 2.1 escolhia a
    Junco 1 entre as quatro plantas do THPN-JNC100, e a sub-usina 2 da "Junco 2.1" do COS (o COS numera as sub-usinas
    em ordem: 1, 2, 3, 4) pegava a Junco 2.2 (medido com o cadastro e o COS de 15 a 18/12/2026)."""
    m = _RX_NUM.search(_norm_com_ponto(s))
    return _valor(m.group(1)) if m else None


def numeros_do_cos(x) -> tuple:
    """(números da usina do COS, é lista). O do fim do nome manda (a "Junco 2.1" é a sub-usina 2 do COS); sem número no
    nome, a sub-usina. A LISTA no fim do nome ("Segredo 1.1 e 1.2", "Tucano 1 e 2") é um logger de várias plantas: os
    números todos, e ele só troca a cor com tudo gerando (`sobre_sem_comm`)."""
    nome = _norm_com_ponto(x.get("nome"))
    m = _RX_LISTA.search(nome)
    if m:
        return frozenset(_valor(t) for t in re.split(r"\s+e\s+|\s+", m.group(1))), True
    n = numero(x.get("nome"))
    if n is not None:
        return frozenset({n}), False
    sub = x.get("sub_usina")
    if isinstance(sub, float) and sub.is_integer():
        sub = int(sub)
    if sub in (None, "", 0) or isinstance(sub, bool):
        return frozenset(), False
    return frozenset({str(sub).strip()}), False


def _uniq(xs):
    vistos, out = set(), []
    for x in xs:
        if x not in vistos:
            vistos.add(x)
            out.append(x)
    return out


_RX_PREFIXO = re.compile(r"^[A-Za-z0-9]{2,6}-(.+)$")


def _sem_prefixo(cod: str) -> str:
    m = _RX_PREFIXO.match(cod or "")
    return m.group(1) if m else cod


def codigo_do_cadastro(cod, por_codigo):
    """O código do COS como o cadastro o tem: o exato; sem ele, o código sem o prefixo do cliente, SÓ se ele existir no
    cadastro e for o único com esse final. Revisão de 19/12/2026: o COS manda "THPN-SGD100", "THPN-ARA100", "THOPEN-ITA100"
    e o cadastro tem "SGD100", "ARA100", "ITA100" (as Segredo, a Aruanã 1, as Itajá, as Caicó, as Diamantino ficavam sem
    par). Dois códigos do cadastro com o mesmo final ("SGD100" e "ATHN-SGD100") = sem escolha certa: None."""
    if not cod or cod in por_codigo:
        return cod if cod in por_codigo else None
    suf = _sem_prefixo(cod)
    if suf == cod or suf not in por_codigo:
        return None
    return suf if sum(1 for k in por_codigo if k == suf or _sem_prefixo(k) == suf) == 1 else None


def _pelo_codigo(x, cod, por_codigo, por_pid):
    """(plant_ids, como, motivo) pelo código do cadastro (o exato, ou o sem o prefixo do cliente: `codigo_do_cadastro`);
    com várias plantas no código, o número escolhe."""
    achado = codigo_do_cadastro(cod, por_codigo)
    if achado is None:
        return [], "", f"o código {cod} não tem planta no cadastro (Registro mestre + de-para \"Plataforma · plant_id\")"
    cod = achado
    cs = [p for p in _uniq(str(p) for p in por_codigo[cod]) if p in por_pid]
    if not cs:
        return [], "", f"as plantas do código {cod} no cadastro ({', '.join(map(str, por_codigo[cod]))}) não estão na Sala agora"
    ns, lista = numeros_do_cos(x)
    nm = {p: numero(por_pid[p].get("nome")) for p in cs}
    if lista:                                 # o logger de várias plantas: as plantas de cada número dele
        ps = [p for p in cs if nm[p] in ns]
        return (ps, "codigo+numero", "") if ps else (
            [], "", f"nenhuma planta do código {cod} tem os números {', '.join(sorted(ns))} do logger")
    n = next(iter(ns), None)
    if len(cs) == 1:
        # uma planta só no código e a usina do COS sem número, ou com o mesmo: vale o cadastro. Com OUTRO número, não: a
        # "Ipixuna 2" do COS tem o THPN-IPX100, que o cadastro dá só à Ipixuna 1 (a Sala, na tela, segura pelo nome)
        if n is None or nm[cs[0]] is None or nm[cs[0]] == n:
            return cs, "codigo", ""
        return [], "", (f"o código {cod} dá uma planta só ({por_pid[cs[0]].get('nome')}) e o número da usina do COS ({n}) é "
                        "outro: sem escolha certa, não liga")
    if n is None:
        return [], "", f"o código {cod} tem {len(cs)} plantas na Sala e a usina do COS não diz o número"
    exatas = [p for p in cs if nm[p] == n]
    if len(exatas) == 1:
        return exatas, "codigo+numero", ""
    if len(exatas) > 1:
        return [], "", f"o código {cod} tem {len(exatas)} plantas com o número {n}: sem escolha certa, não liga"
    sem_num = [p for p in cs if nm[p] is None]
    if len(sem_num) == 1:                     # a planta sem número no nome serve a qualquer número (a regra da Sala)
        return sem_num, "codigo", ""
    return [], "", f"nenhuma das {len(cs)} plantas do código {cod} tem só o número {n}"


def _liga_um(x, por_codigo, por_pid, por_nome, por_fis, pelo_nome):
    """(plant_ids, como, motivo) de um logger. Ordem: a tabela fixa (pelo id, depois pelo código), o código do cadastro
    (com várias plantas nele, o número escolhe) e, só com `pelo_nome`, o nome INTEIRO igual (sem acento e sem caixa; nada
    de parecido). Sem escolha certa, não liga: o motivo diz por quê."""
    apelidos = [APELIDO[k] for k in (x.get("id"), x.get("codigo")) if k and k in APELIDO]
    for a in apelidos:
        ps = por_nome.get(norm_n(a)) or por_fis.get(norm_n(a))
        if ps:
            return _uniq(ps), "tabela", ""
    cod = x.get("codigo") or ""
    if cod:
        pids, como, motivo = _pelo_codigo(x, cod, por_codigo, por_pid)
    else:
        pids, como, motivo = [], "", "o COS manda esta usina sem o código do cadastro" + (
            f" e a tabela fixa ({apelidos[0]}) não achou a planta na Sala" if apelidos else "")
    if not pids and pelo_nome:
        ps = _uniq(por_nome.get(norm_n(x.get("nome"))) or [])
        if len(ps) == 1:
            return ps, "nome", ""
        if ps:                                # o mesmo nome em duas plantas (fontes diferentes): sem escolha certa
            return [], "", motivo + f"; e o nome \"{x.get('nome')}\" é de {len(ps)} plantas na Sala ({', '.join(ps)})"
    return pids, como, motivo


def ligacao(usinas_cos, por_codigo, sala, pelo_nome=False) -> dict:
    """O logger do COS → as plantas da Sala, só os loggers (`fonte` SCADA Grid).

    `usinas_cos` = as linhas do retrato; `por_codigo` = {código do cadastro: [plant_id]} (o `sala_cos.plantas_por_codigo`
    que a `/api/sala/cos/plantas` já monta); `sala` = [{plant_id, nome (o da planta, sem o "(id)"), fis (o da usina
    física)}]. → {"por_logger": {id: {"pids", "como", "varias"}}, "por_planta": {plant_id: [ids]}, "sem_par": [{id, nome,
    codigo, motivo}]}. `varias` = o logger serve mais de uma planta (mais de uma ligada, ou a lista no nome dele).

    A Sala na tela casa também pelo nome PARECIDO (`trDoCos`: variantes, o número do fim cortado); aqui não, de propósito:
    a cor da usina não pode depender de nome parecido. Com `pelo_nome` (o app liga desde 19/12/2026, `COS_LIGA_PELO_NOME`),
    depois do código vale o nome INTEIRO igual (sem acento e sem caixa), e só quando ele dá UMA planta."""
    por_pid, por_nome, por_fis = {}, {}, {}
    for s in sala or ():
        pid = str(s.get("plant_id") if s.get("plant_id") is not None else "")
        if not pid or pid in por_pid:
            continue
        por_pid[pid] = s
        por_nome.setdefault(norm_n(s.get("nome")), []).append(pid)
        if s.get("fis"):
            por_fis.setdefault(norm_n(s.get("fis")), []).append(pid)
    por_logger, sem_par = {}, []
    for x in usinas_cos or ():
        if not isinstance(x, dict) or x.get("fonte") != FONTE_LOGGER:
            continue
        pids, como, motivo = _liga_um(x, por_codigo or {}, por_pid, por_nome, por_fis, pelo_nome)
        if pids:
            por_logger[x["id"]] = {"pids": pids, "como": como, "varias": len(pids) > 1 or numeros_do_cos(x)[1]}
        else:
            sem_par.append({"id": x.get("id"), "nome": x.get("nome"), "codigo": x.get("codigo") or "", "motivo": motivo})
    por_planta = {}
    for lid, v in por_logger.items():
        for pid in v["pids"]:
            por_planta.setdefault(pid, []).append(lid)
    return {"por_logger": por_logger, "por_planta": por_planta, "sem_par": sem_par}


# ── a regra ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def idade_min(retrato, agora: datetime):
    """Minutos desde o `gerado_em` do retrato (None sem retrato)."""
    g = instante((retrato or {}).get("gerado_em"))
    return None if g is None else max(0.0, (agora - g).total_seconds() / 60.0)


def velho(retrato, agora: datetime) -> bool:
    """O retrato não serve para a cor de agora: o Nexus parou de mandar (`gerado_em` com mais de RETRATO_VELHO_MIN) ou a
    CÓPIA do Andamento do COS que ele leu está velha (`copia_lida_em` com mais de FRESCO_MIN: nenhum logger dela pode
    estar fresco). Revisão de 19/12/2026: com a cópia velha a causa culpava o logger ("o logger do COS sem leitura nova"),
    e quem parou foi a cópia; agora diz "COS sem leitura nova desde HH:MM", a hora da cópia."""
    gerado = instante((retrato or {}).get("gerado_em"))
    if gerado is None or (agora - gerado) > timedelta(minutes=RETRATO_VELHO_MIN):
        return True
    copia = instante((retrato or {}).get("copia_lida_em"))
    return copia is not None and (agora - copia) > timedelta(minutes=FRESCO_MIN)


def da_planta(retrato, lig, agora: datetime) -> dict:
    """{plant_id (texto): {"loggers": [linhas do retrato], "compartilhado": o logger serve mais de uma planta,
    "retrato_velho", "retrato_desde": "HH:MM"}} das plantas ligadas a algum logger."""
    if not retrato or not lig:
        return {}
    por_id = {x.get("id"): x for x in retrato.get("usinas") or [] if isinstance(x, dict) and x.get("fonte") == FONTE_LOGGER}
    desde = instante(retrato.get("copia_lida_em")) or instante(retrato.get("gerado_em"))
    velho_ = velho(retrato, agora)
    out = {}
    for pid, lids in (lig.get("por_planta") or {}).items():
        ls = [por_id[i] for i in lids if i in por_id]
        if not ls:
            continue
        varias = any(lig["por_logger"][i].get("varias") for i in lids if i in lig["por_logger"])
        out[str(pid)] = {"loggers": ls, "compartilhado": varias, "retrato_velho": velho_,
                         "retrato_desde": _quando(desde, agora)}
    return out


def kw_txt(kw) -> str:
    """O `kw_txt` do Monitoramento do COS: "812 kW", "1,2 MW"; None é "—" (nunca zero)."""
    if kw is None:
        return "—"
    if abs(kw) >= 1000:
        return f"{kw / 1000:.1f}".replace(".", ",") + " MW"
    return f"{kw:.0f} kW"


def linha_da_tela(x: dict, agora: datetime, idade_retrato_min: float = 0.0) -> dict:
    """A linha do retrato no formato da `/cos/usinas` do Nexus (`nexus/cos/monitoramento.py::_linha`), que a Sala já
    entende: `kw_txt` e `lido` ("HH:MM") prontos, `minutos_atras` recontado agora (o retrato pode ter minutos) e a
    `fresca` que caiu com o tempo. Vão junto a `situacao_chave`, o `alarme` e o `lido_em` do contrato."""
    t = instante(x.get("lido_em"))
    if t is not None:
        m = max(0, int((agora - t).total_seconds() // 60))
    else:
        m0 = x.get("minutos_atras")
        m = int(m0 + idade_retrato_min) if isinstance(m0, (int, float)) and not isinstance(m0, bool) else None
    return {"id": x.get("id"), "fonte": x.get("fonte"), "codigo": x.get("codigo") or "", "nome": x.get("nome") or "",
            "sub_usina": x.get("sub_usina"), "cliente": x.get("cliente") or "", "kw": x.get("kw"), "kw_txt": kw_txt(x.get("kw")),
            "inversores_online": x.get("inversores_online"), "inversores_total": x.get("inversores_total"),
            "situacao": x.get("situacao") or "", "situacao_chave": x.get("situacao_chave") or "", "grupo": x.get("grupo") or "",
            "tom": x.get("tom") or "", "fresca": bool(x.get("fresca")) and m is not None and m <= FRESCO_MIN,
            "lido": _hm(t) or None, "lido_em": x.get("lido_em"), "minutos_atras": m, "alarme": x.get("alarme")}


def resumo(retrato, lig, agora: datetime) -> dict:
    """O retrato em números, para o diário da largada (`/api/sala/largada`): de quando é, quantas usinas e loggers vieram
    e quantos loggers ligaram a uma planta da Sala."""
    us = [x for x in (retrato or {}).get("usinas") or [] if isinstance(x, dict)]
    idade = idade_min(retrato, agora)
    return {"retrato_em": (retrato or {}).get("gerado_em"), "copia_lida_em": (retrato or {}).get("copia_lida_em"),
            "recebido_em": (retrato or {}).get("recebido_em"), "usinas": len(us),
            "loggers": sum(1 for x in us if x.get("fonte") == FONTE_LOGGER),
            "ligadas": len((lig or {}).get("por_logger") or {}), "sem_par": len((lig or {}).get("sem_par") or []),
            "idade_min": None if idade is None else round(idade, 1), "velho": velho(retrato, agora),
            "descartadas": (retrato or {}).get("descartadas") or 0}


def _quando_txt(ts, agora: datetime) -> str:
    """'2026-12-18 13:40:00' → '13:40' (hoje) ou '17/12 13:40'. Com o 'Z' do fim (a SolarEdge manda em UTC), em Brasília:
    a mesma conta do `app._macro_idade_h`."""
    t = str(ts or "").strip()
    try:
        d = ler_data(t[:16].replace("T", " "), "%Y-%m-%d %H:%M")
    except ValueError:
        return ""
    if t.endswith("Z"):
        d -= timedelta(hours=3)
    return d.strftime("%H:%M") if d.date() == agora.date() else d.strftime("%d/%m %H:%M")


def _da_fonte(item, agora, fonte_txt) -> str:
    """O que a fonte da usina diz, para abrir a causa: "API PV sem resposta agora (última leitura 13:40)"."""
    ult = _quando_txt(item.get("ultima_leitura"), agora)
    if item.get("fora_da_fonte"):
        return f"{fonte_txt} deixou de listar esta usina"
    if item.get("fonte_pausada"):                 # a SunOp pausada (domingo, teto do dia; 27/12/2026)
        return item["fonte_pausada"] + (f", última leitura {ult}" if ult else "")
    s = f"{fonte_txt} sem resposta agora" if item.get("fonte_sem_resposta") else f"{fonte_txt} sem leitura nova"
    return s + (f" (última leitura {ult})" if ult else "")


def _junta(causa, extra) -> str:
    return f"{causa} · {extra}" if causa else extra


def sobre_sem_comm(item: dict, info, agora: datetime, fonte_txt: str = "API PV") -> dict:
    """A usina que saiu "sem comunicação" pela fonte dela, à luz do logger do COS. Quem chama (`app._macro_item`) já
    tirou o que a regra não toca: a usina do SCADA da Grid (é a mesma leitura do logger), a noite e a desligada.

    Com o logger lido há até FRESCO_MIN (e o retrato, e a cópia do COS, novos: `velho`):
      GERANDO sem alarme de parada → ok (inversor fora sem alarme não é parado, mas também não é zero: `inv_off` None);
      GERANDO com alarme PAROU → crítico, com os inversores fora do alarme;
      PAROU COM o alarme PAROU da Ronda COS → sem produção (Levi, 19/12/2026); PAROU SEM o alarme, ou com a estação da
      usina em pouca luz (`info["pouca_luz"]`, do app) → segue sem comunicação, e a causa cita o COS;
      outra situação (sem comunicação também no COS, standby...) → segue sem comunicação, e a causa cita o COS.
    A conta de inversores desconhecida (None) fica desconhecida: sem "0/0" e sem "10/10 parados" inventados.
    Na troca, as strings saem da conta (a corrente por string não se soma pelo logger, decisão de 15/12/2026), a
    quantidade de inversores é a do COS e a temperatura (da última leitura da fonte, horas atrás) não acende alarme; o
    `via_cos` diz o que se leu e o que era antes. O logger de VÁRIAS plantas só troca com tudo gerando: não diz de qual
    planta é o inversor parado. Logger ou retrato velho: segue sem comunicação, e a causa diz desde quando."""
    if not info or not info.get("loggers") or item.get("status") != "sem_comm":
        return item
    causa = item.get("causa") or "Sem comunicação"
    if info.get("retrato_velho"):
        return dict(item, causa=_junta(causa, f"COS sem leitura nova desde {info.get('retrato_desde') or '—'}"))
    ls = info["loggers"]
    lidos = [instante(x.get("lido_em")) for x in ls]
    velhos = [t for t in lidos if t is None or (agora - t) > timedelta(minutes=FRESCO_MIN)]
    if velhos:
        ts = [t for t in velhos if t is not None]
        extra = (f"o logger do COS sem leitura nova desde {_quando(min(ts), agora)}" if ts
                 else "o logger do COS sem leitura agora")
        return dict(item, causa=_junta(causa, extra))
    lido = _hm(min(lidos))
    chaves = {x.get("situacao_chave") or "" for x in ls}
    # a conta de inversores só existe com a de TODOS os loggers: None é desconhecido, nunca zero (revisão de 19/12/2026:
    # o None virava 0 e a frase dizia "0/0" ou "10/10 parados" sem o COS ter dito)
    ons, tots = [x.get("inversores_online") for x in ls], [x.get("inversores_total") for x in ls]
    on = sum(ons) if all(isinstance(v, int) for v in ons) else None
    tot = sum(tots) if all(isinstance(v, int) for v in tots) else None
    kws = [x.get("kw") for x in ls if isinstance(x.get("kw"), (int, float))]
    kw = round(sum(kws), 1) if kws else None
    parou_al = [_alarme_parou(x) for x in ls if _alarme_parou(x)]
    if not chaves <= {"GERANDO", "PAROU"}:
        sit = next((x for x in ls if (x.get("situacao_chave") or "") not in ("GERANDO", "PAROU")), ls[0])
        txt = ("o COS também está sem comunicação com o logger" if sit.get("situacao_chave") == "SEM_COMUNICACAO"
               else f"no COS: {sit.get('situacao') or sit.get('situacao_chave') or 'situação sem nome'}")
        return dict(item, causa=_junta(causa, f"{txt} ({_hm(instante(sit.get('lido_em')))})"))
    if info.get("compartilhado") and (chaves != {"GERANDO"} or parou_al or tot is None or on != tot):
        return dict(item, causa=_junta(causa, f"o logger do COS serve mais de uma planta e não está com todos os inversores "
                                              f"gerando ({_conta(on, tot) or '?'} às {lido}): não diz qual planta"))
    parados = [x for x in ls if x.get("situacao_chave") == "PAROU"]
    # PAROU sem o alarme de parada da Ronda COS segue sem comunicação (revisão de 19/12/2026): o dia escuro às 10h, com
    # 0 kW, é PAROU no Monitoramento, e viraria "sem produção" (o topo da Sala, "Usina desligada" na Entrada e no modo
    # cliente). O alarme PAROU é o que tem a persistência e a guarda da noite; sem ele, a causa só cita o COS
    sem_al = [x for x in parados if not _alarme_parou(x)]
    if sem_al:
        x = sem_al[0]
        quem = "a usina" if len(ls) == 1 else f"o logger {x.get('nome') or x.get('id')}"
        return dict(item, causa=_junta(causa, f"o COS diz que {quem} não está gerando ({kw_txt(x.get('kw'))} às "
                                              f"{_hm(instante(x.get('lido_em')))}), sem alarme de parada"))
    if chaves == {"PAROU"} and info.get("pouca_luz"):       # a estação da usina, fresca, com pouca luz: não é parada
        return dict(item, causa=_junta(causa, f"o COS diz que a usina não está gerando às {lido}, com {info['pouca_luz']}: "
                                              "pouca luz, nada se julga"))
    via = {"lido": lido, "kw": kw, "inv_on": on, "inv_tot": tot, "antes": "sem_comm",
           "loggers": [{"id": x.get("id"), "nome": x.get("nome"), "situacao": x.get("situacao") or x.get("situacao_chave"),
                        "lido": _hm(instante(x.get("lido_em"))), "kw": x.get("kw"), "inv_on": x.get("inversores_online"),
                        "inv_tot": x.get("inversores_total")} for x in ls]}
    base = _da_fonte(item, agora, fonte_txt)
    base = base[:1].upper() + base[1:]
    conta = _conta(on, tot)
    lendo = f"o COS lê {conta} inversores, {kw_txt(kw)} às {lido}" if conta else f"o COS lê a usina gerando, {kw_txt(kw)} às {lido}"
    if chaves == {"PAROU"}:
        # todos parados, com o alarme: quantos, pelo alarme; sem a conta dele, os que não estão online; sem nenhuma, None
        off = _soma_ou_none(_fora(x) for x in ls)
        st, sev = "sem_producao", 0
        causa = (f"{base} · o COS lê a usina parada: {off}/{tot} inversores parados às {lido}" if off and tot is not None
                 else f"{base} · o COS lê a usina parada ({kw_txt(kw)}) às {lido}")
    elif parados or parou_al:
        # um logger parado (com alarme) e outro gerando (a planta de dois loggers), ou o logger gerando com o alarme de
        # inversor parado: os parados são os do alarme (o GERANDO sem alarme não conta parado: decisão de 15/12/2026)
        off = _soma_ou_none(_fora(x) for x in ls if x.get("situacao_chave") == "PAROU" or _alarme_parou(x))
        st, sev = "critico", 1
        textos = "; ".join(a.get("texto") for a in parou_al if a.get("texto")) or "inversor parado"
        causa = f"{base} · {lendo} · " + (f"{off} inversor(es) parado(s)" if off else f"alarme de parada no COS: {textos}")
    else:
        # todos gerando: o inversor que não está online sem alarme de parada NÃO conta como parado (o Nexus só sobe
        # "inversor desligado" pelo alarme PAROU, decisão de 15/12/2026), mas também não é zero: é desconhecido
        off = 0 if conta and on == tot else None
        st, sev = "ok", 5
        causa = f"{base} · {lendo}"
        com_sc = [x["alarme"] for x in ls if isinstance(x.get("alarme"), dict) and x["alarme"].get("motivo") == "SEM_COMUNICACAO"]
        if com_sc:                            # inversor sem comunicação com o logger: ninguém o vê, a frase diz
            causa += " · no COS: " + "; ".join(a.get("texto") or "inversor sem comunicação" for a in com_sc)
    novo = dict(item, status=st, sev=sev, causa=causa, strings_faltando=0, strings_ativas=None, diferenca=None,
                inv_off=off, via_cos=via, temp_media=None, temp_max=None, temp_max_inv=None, temp_n_aviso=None)
    if tot is not None and not info.get("compartilhado"):
        novo["qtd_inversores"] = tot          # o logger de várias plantas soma as outras: fica a conta da fonte
    return novo


def _alarme_parou(x):
    a = x.get("alarme")
    return a if isinstance(a, dict) and a.get("motivo") == "PAROU" else None


def _conta(on, tot) -> str:
    """'8/10' com as duas contas; '' sem alguma delas (a frase não inventa)."""
    return f"{on}/{tot}" if isinstance(on, int) and isinstance(tot, int) else ""


def _fora(x):
    """Os inversores parados de um logger: os do alarme PAROU; sem a conta dele, o total menos os online (o logger
    PAROU); sem as duas, None (desconhecido)."""
    a = _alarme_parou(x)
    if a and isinstance(a.get("inversores_fora"), int):
        return a["inversores_fora"]
    on, tot = x.get("inversores_online"), x.get("inversores_total")
    if x.get("situacao_chave") == "PAROU" and isinstance(on, int) and isinstance(tot, int):
        return max(0, tot - on)
    return None


def _soma_ou_none(vs):
    vs = list(vs)
    return sum(vs) if vs and all(isinstance(v, int) for v in vs) else None
