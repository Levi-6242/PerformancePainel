# -*- coding: utf-8 -*-
"""Os chamados de tracker em aberto na aba Trackers da Sala de controle (08/12/2026).

Levi, 08/12/2026: "em trackers da sala de controle, ao abrir o gráfico de trackers, abaixo dos gráficos ter a lista de
chamados de trackers abertos para aquela usina de forma que seja possível relacionar um chamado a um tracker e a linha do
tracker ficar em azul" (e, perguntado: "é a linha no gráfico").

- O CHAMADO vem do Acompanhamento de chamados do Nexus, o livro `nexus_chamados · fato_chamado` que a plataforma já lê a
  cada 10 min (`diag_tratamento`): situação `aberto` ou `verificacao`, e de tracker = o componente diz Tracker, Estrutura
  Trackers, TCU, NCU ou RSU, ou o código do ativo tem ETKR/TCU/NCU/RSU (a OS 17307, "GDEN-GJR100-ETKR1", veio com o
  componente "Sem OS de abertura"). Medido em 08/12/2026: 169 abertos em 50 usinas.
- O LOCAL DA FALHA (10/12/2026, Levi: "criasse uma nova coluna com os motivos. Então, que é o local da falha"): as colunas
  `local_falha` e `local_falha_por` do mesmo livro, como o Nexus as publica. Medido em 10/12: 129 dos 173 em aberto com
  o local (128 pelo levantamento, 1 pela tela); os 44 sem escolha saem vazios.
- A USINA do chamado: o código exato de um tracker desta usina no de-para dos trackers; senão o site do Fracttal (a "Usina
  Fractall" do cadastro ou a "UFV Fracttal" do de-para) ou o code-base do código ("ALT100" de "ALT100-ETKR5.101") igual
  ao dos códigos desta usina no de-para. O código exato de OUTRA usina do de-para não entra, mesmo com o site igual: as
  Altair 1 a 5 dividem o site "Thopen - Altair 1 - SP" e o code-base ALT100, e o chamado do tracker de uma não é da outra.
- A LIGAÇÃO AUTOMÁTICA: o código do ativo do chamado igual ao "Code Fracttal" que o de-para dá a um tracker do gráfico, pela
  mesma régua do Criar OS de tracker (`_falhas_os_trk_par` no app.py, sem chute). Em 08/12/2026, 87 dos 169 casavam assim.
- A LIGAÇÃO MANUAL: o resto (o "ETKR1" da estrutura inteira, o RSU, o NCU, o código fora do de-para) quem cria OS na Sala
  liga a um ou mais trackers; `Ligacoes` guarda por usina e por OS, com quem ligou e quando.

Puro: sem Flask e sem rede. O app.py injeta as linhas do livro, o de-para e a hora.
"""
import json
import os
import re
import threading
from datetime import datetime

import diag_tratamento as _dtr

RX_COMPONENTE = re.compile(r"tracker|tcu|ncu|rsu", re.I)
RX_CODIGO = re.compile(r"(?:^|-)(?:ETKR|TCU|NCU|RSU)\d", re.I)
_RX_PARTE_TRK = re.compile(r"-(?:ETKR|TCU|NCU|RSU)\d.*$", re.I)
MAX_TRACKERS = 200          # numa ligação manual (a maior usina de tracker tem ~400; ninguém liga um chamado a todos)
MAX_ID = 80


def cod(c) -> str:
    """O código do ativo comparável: sem espaço, maiúsculo ("alt100-etkr1.101 " ≡ "ALT100-ETKR1.101")."""
    return re.sub(r"\s+", "", str(c or "")).upper()


def prefixo(code) -> str:
    """O code-base da usina no código de um ativo de tracker: "ALT100" de "ALT100-ETKR1.101", "THPN-DMT100" de
    "THPN-DMT100-ETKR1". Vazio quando o código não tem a parte do tracker."""
    c = cod(code)
    p = _RX_PARTE_TRK.sub("", c)
    return p if p != c else ""


def de_tracker(c: dict) -> bool:
    return bool(RX_COMPONENTE.search(str(c.get("componente") or "")) or RX_CODIGO.search(cod(c.get("codigo_ativo"))))


def _texto(v) -> str:
    return str(v or "").strip()


def chamados_da_usina(linhas, *, sites=(), codes_tracker=None, codes_depara=None, codes_outras=(), ligacoes=None,
                      agora: datetime, hoje=None) -> list:
    """Os chamados de tracker em aberto desta usina, cada um com os trackers do gráfico a que está ligado.

    `linhas`: as do livro (dicionários pelo cabeçalho). `sites`: os nomes do site no Fracttal desta usina.
    `codes_tracker`: {código: [ids do gráfico]}, o par de cada tracker do gráfico no de-para. `codes_depara`: {código:
    tracker do supervisório} de toda a usina no de-para (inclusive quem não está no gráfico). `codes_outras`: os códigos
    do de-para das outras usinas. `ligacoes`: {os: {"trackers", "por", "em"}} desta usina (`Ligacoes.da_usina`).
    `hoje`: {código antigo: o de hoje} (o PCM troca o código do ativo no Fracttal; o chamado guarda o do dia em que abriu,
    e o de-para vem com o de hoje). Os mais antigos primeiro (é quem espera há mais tempo)."""
    sites_n = {_dtr.nrm(s) for s in sites or () if s}
    codes_tracker = {cod(k): list(v) for k, v in (codes_tracker or {}).items() if k}
    codes_depara = {cod(k): v for k, v in (codes_depara or {}).items() if k}
    outras = {cod(k) for k in codes_outras or ()} - set(codes_depara)
    prefixos = {prefixo(k) for k in codes_depara} - {""}
    ligacoes = ligacoes or {}
    out = []
    for c in linhas or ():
        if str(c.get("situacao") or "") not in _dtr.CHAMADO_EM_ABERTO or not de_tracker(c):
            continue
        code = cod(c.get("codigo_ativo"))
        code = (hoje or {}).get(code, code)
        if code in codes_depara:
            pass
        elif code in outras:
            continue                       # o tracker de outra usina do mesmo site
        elif not (_dtr.nrm(c.get("site_fracttal")) in sites_n or (prefixo(code) and prefixo(code) in prefixos)):
            continue
        n = c.get("os")
        so = str(n or "").strip()
        ab = _dtr._data_id(c.get("data_id_abertura"))
        auto = sorted(set(codes_tracker.get(code) or ()))
        lig = ligacoes.get(so) or {}
        manual = [t for t in (lig.get("trackers") or ()) if t not in auto]
        out.append({
            # o nº abre o Raio X da OS de Garantias (o chamado), não o card do OS Creator (Levi, 17/12/2026: "clicar na OS,
            # vai abrir uma aba do raio-x da OS da parte de garantia de chamados [...] Não inicie o card da OS"); a mesma
            # regra do Prontuário do Nexus, e o `?de=garantias` dá a volta para Garantias e os blocos do chamado
            "os": n, "link": f"/t/engenharia/equipe/os/{so}?de=garantias" if so.isdigit() else None,
            "codigo": _texto(c.get("codigo_ativo")), "fabricante": _texto(c.get("fabricante")),
            "componente": _texto(c.get("componente")), "situacao": c.get("situacao"), "status": _texto(c.get("status")),
            "site": _texto(c.get("site_fracttal")),
            # o local da falha é o do Nexus (a tela de Garantias ou o levantamento de 10/12/2026); sem escolha fica
            # vazio, e o componente da marca NÃO entra no lugar (153 dos 173 dizem só "Tracker" ou "Estrutura Trackers")
            "local": _texto(c.get("local_falha")), "local_por": _texto(c.get("local_falha_por")),
            "desde": ab.isoformat() if ab else None, "dias": max(0, (agora.date() - ab).days) if ab else None,
            # o de-para conhece o ativo, mas o tracker dele não está no gráfico (a fonte não o lista hoje)
            "depara": codes_depara.get(code) if code in codes_depara and not auto else None,
            "auto": auto, "manual": manual, "trackers": auto + manual,
            "por": lig.get("por") or "" if manual else "", "em": lig.get("em") or "" if manual else "",
        })
    out.sort(key=lambda x: (x["desde"] or "9999", str(x["os"])))
    return out


def por_tracker(itens) -> dict:
    """{id do tracker: [os dos chamados ligados a ele]}: o que a tela pinta de azul."""
    m = {}
    for x in itens or ():
        for t in x.get("trackers") or ():
            m.setdefault(t, []).append(x.get("os"))
    return m


def trackers_limpos(lista) -> list:
    """A lista que a tela manda: textos, sem repetição, na ordem; vazia desliga. ValueError se não for lista ou passar
    do tamanho (ninguém liga um chamado a centenas de trackers por engano sem a gente avisar)."""
    if not isinstance(lista, list):
        raise ValueError("trackers: uma lista")
    out = []
    for t in lista:
        s = _texto(t)
        if not s:
            continue
        if len(s) > MAX_ID:
            raise ValueError(f"o tracker '{s[:20]}…' tem nome comprido demais")
        if s not in out:
            out.append(s)
    if len(out) > MAX_TRACKERS:
        raise ValueError(f"no máximo {MAX_TRACKERS} trackers por chamado")
    return out


class Ligacoes:
    """O arquivo das ligações manuais: {"<fonte>|<plant_id>": {"<os>": {"trackers": [...], "por", "em"}}}. Por usina,
    porque o id do tracker é o da fonte daquela usina (o "TRK5" da Altair 3 não é o da Altair 2). Trava e troca atômica,
    como o visto e o arranjo da Sala."""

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
            raise ValueError("arquivo das ligações dos chamados fora do formato")
        return d

    def da_usina(self, chave: str) -> dict:
        return dict(self._ler().get(str(chave or "")) or {})

    def todas(self) -> dict:
        """O arquivo inteiro, numa leitura só (o feed de Ocorrências passa por todas as usinas do mês de uma vez)."""
        return self._ler()

    def ligar(self, chave: str, os_, trackers, quem: str, agora: datetime) -> dict:
        """Troca a ligação manual do chamado `os_` nesta usina pela lista `trackers` (vazia = desliga). → a ligação."""
        chave = _texto(chave)
        so = _texto(os_)
        if not chave or len(chave) > 200:
            raise ValueError("a usina não veio")
        if not so.isdigit():
            raise ValueError("o número da OS do chamado não veio")
        ts = trackers_limpos(trackers)
        with self._trava:
            d = self._ler()
            us = d.setdefault(chave, {})
            if ts:
                us[so] = {"trackers": ts, "por": quem or "", "em": agora.strftime("%Y-%m-%d %H:%M")}
            else:
                us.pop(so, None)
                if not us:
                    d.pop(chave, None)
            os.makedirs(os.path.dirname(self.caminho) or ".", exist_ok=True)
            tmp = self.caminho + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
            self._troca(tmp, self.caminho)
        return (d.get(chave) or {}).get(so) or {"trackers": []}
