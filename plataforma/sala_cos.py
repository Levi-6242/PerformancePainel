# -*- coding: utf-8 -*-
"""As strings pelo logger do COS no formato da API PV, na Sala de controle (26/11/2026).

Levi, na Santo Anastácio (a API PV fora, e a aba Strings no quadro cru do logger: os nomes e a numeração dele, sem
esperadas, trancadas nem OS): "está mostrando essa visualização aí completamente fora do padrão criado, sendo que os
dados que a gente puxa do COS tem dado histórico [...] Não é full tempo real"; e, à proposta de fazer do COS a reserva
por dentro da Sala, "sim".

Como: a leitura de agora do logger (a `/cos/inversores` do Nexus, que a tela já pede) vira REGISTROS no formato do
`day_inverter` da API PV, com o id do dispositivo dela, e passa pela MESMA montagem do drill (`_pv_plant_inversores_busca`,
`so_cache`): os nomes, as esperadas, as trancadas e a régua das strings saem iguais aos de sempre. Aqui, só o puro:
- `chave_inv`: "Inversor 1.3" → "1.3" (o mesmo `chaveInv` da tela; do lado do logger a tela manda a chave pronta, o
  `chaveCos`: "SKID 1 - INV03" → "1.3");
- `mapa_dispositivos`: a chave → o dispositivo da API PV (pelo nome de cadastro do dispositivo; chave repetida não liga);
- `registros`: os registros do `day_inverter` a partir do logger, com a corrente de cada entrada na string de MESMO
  número ("Ipv7" = a entrada 7), e o que ficou fora, com o motivo;
- `Conferencias`: o que a tela já viu ao comparar as duas leituras (`confereCos`), guardado por usina e inversor. A
  numeração das strings só é PROVADA com string parada igual nas duas (`zer`); com todas ligadas, só o inversor está
  provado. O inversor em que as duas DISCORDARAM (strings com e sem corrente diferentes) fica fora até nova prova: é o caso
  da Rodrigues 1 de 17/11/2026 (Roger Lélis: a entrada 14 com 0 A e a curva dela com corrente).
- o RETRATO de cada comparação, para a aba "COS × fonte" da Sala (14/12/2026): o inversor do logger, as strings que não
  batem e a pista do de-para de cada par (`visto`), e quem ficou sem par na usina (`resumo`). Não mexe na prova.
"""
import json
import os
import re
import threading

RX_CHAVE = re.compile(r"(\d+)\s*\.\s*(\d+)\s*$")
RX_UG = re.compile(r"\bUG\s*0*(\d+)\D+?0*(\d+)\s*$", re.I)      # "UG1 INVERSOR01" (a União 1 e 2 da 2C, 17/12/2026): a UG é a cabine
COMP_MIN = 4          # o mesmo piso do `confereCos` da tela: menos que isso não prova nem desprova nada
DIF_MAX = 30          # strings que não batem guardadas por par (um inversor tem até 28 entradas)
CAND_MAX = 6          # inversores do logger com a mesma string parada (a pista do de-para) guardados por par
NOMES_MAX = 80        # inversores sem par guardados por usina, de cada lado


def chave_inv(nome) -> str | None:
    """'Inversor 1.3' → '1.3'; '1.10' → '1.10'; 'UG2 INVERSOR06' → '2.6'; sem 'N.M' no fim nem a UG → None."""
    m = RX_CHAVE.search(str(nome or "")) or RX_UG.search(str(nome or ""))
    return f"{int(m.group(1))}.{int(m.group(2))}" if m else None


def mapa_dispositivos(dev_names: dict, nome_do) -> dict:
    """{chave: id do dispositivo}. `dev_names` = {id: nome na API PV}; `nome_do(nome na API PV)` = o nome do cadastro
    ("Inversor 1.3"). A chave de dois dispositivos não liga nenhum (ligação errada é pior que faltando)."""
    por = {}
    for dev, api in (dev_names or {}).items():
        ch = chave_inv(nome_do(api))
        if ch:
            por.setdefault(ch, []).append(dev)
    return {ch: ds[0] for ch, ds in por.items() if len(ds) == 1}


def estado(conf_usina: dict, ch) -> str:
    """'numeracao' (string parada igual nas duas leituras), 'inversor' (as duas com tudo ligado: só o inversor provado),
    'contradita' (a última comparação conclusiva discordou) ou '' (nunca comparado)."""
    e = (conf_usina or {}).get(str(ch)) or {}
    ok, zer, falhou = e.get("ok_em") or "", e.get("zer_em") or "", e.get("falhou_em") or ""
    if falhou and falhou > max(ok, zer):
        return "contradita"
    if zer and zer > falhou:          # a prova da numeração de ANTES de uma discordância não vale mais
        return "numeracao"
    if ok:
        return "inversor"
    return ""


def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def registros(inversores: list, mapa: dict, conf_usina: dict, agora_txt: str) -> tuple:
    """(registros no formato do `day_inverter`, {id do dispositivo: chave}, [{nome, motivo}] do que ficou fora).
    `inversores` = os do logger como a tela manda: [{ch, n, nome, kw, ss: [[entrada, corrente A]]}]. `n` = o número do
    inversor quando o nome dele no logger não diz a cabine ("INVERSOR05") e a usina tem um logger só: na usina em que TODOS
    os inversores da API PV estão numa cabine só, ele é dessa cabine (a Guatambu 2 de 09/12/2026, quatro usinas no Tempo
    real, uma por logger: o "INVERSOR05" é o 2.5 dela, e a chave da tela dizia 1.5)."""
    recs, usados, fora = [], {}, []
    cabs = {str(k).split(".")[0] for k in (mapa or {})}
    cab = next(iter(cabs)) if len(cabs) == 1 else None
    for x in inversores or []:
        if not isinstance(x, dict):
            continue
        ch, nome = str(x.get("ch") or ""), str(x.get("nome") or x.get("ch") or "?")[:80]
        dev = mapa.get(ch) if ch else None
        n_inv = x.get("n")
        if dev is None and cab and isinstance(n_inv, int) and not isinstance(n_inv, bool) and n_inv > 0:
            ch = f"{cab}.{n_inv}"
            dev = mapa.get(ch)
        if dev is None:
            fora.append({"nome": nome, "motivo": "nenhum inversor da API PV com este nome"})
            continue
        if estado(conf_usina, ch) == "contradita":
            fora.append({"nome": nome, "motivo": "na última comparação as strings com e sem corrente não bateram com as "
                                                 "da API PV (a numeração pode ser outra)"})
            continue
        cj = {}
        for par in x.get("ss") or []:
            if not isinstance(par, (list, tuple)) or len(par) != 2:
                continue
            try:
                n = int(par[0])
            except (TypeError, ValueError):
                continue
            a = _num(par[1])
            if n > 0 and a is not None:
                cj[f"Ipv{n}"] = round(a, 3)
        kw = _num(x.get("kw"))
        if kw is not None:
            cj["Pac"] = kw
        if not cj:
            fora.append({"nome": nome, "motivo": "o logger não trouxe leitura deste inversor agora"})
            continue
        recs.append({"idefinversor": dev, "tsleitura_new": agora_txt, "conteudojson": json.dumps(cj)})
        usados[dev] = ch
    return recs, usados, fora


def _texto(v, n=80) -> str:
    return str(v).strip()[:n] if isinstance(v, (str, int, float)) and not isinstance(v, bool) else ""


def _inteiro(v) -> int:
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 else 0


def _nomes(lista, teto=NOMES_MAX) -> list:
    return [t for t in (_texto(x) for x in (lista if isinstance(lista, list) else [])) if t][:teto]


def _idade(v):
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 else None


def _retrato(p: dict, agora_iso: str) -> dict | None:
    """A comparação CONCLUSIVA de um par como a tela a viu ({ok, comp, bate, zer, dif: [[a string, a corrente na fonte,
    a do logger]], cand: [inversores do logger com a mesma string parada], idade_s: a idade da leitura da fonte}); a que
    não concluiu (pouca string, de noite, o logger sem as strings) devolve None."""
    comp = _inteiro(p.get("comp"))
    if not isinstance(p.get("ok"), bool) or comp < COMP_MIN:
        return None
    dif = [[_texto(d[0], 12), _num(d[1]), _num(d[2])] for d in (p.get("dif") if isinstance(p.get("dif"), list) else [])
           if isinstance(d, (list, tuple)) and len(d) == 3 and _texto(d[0], 12)]
    return {"em": agora_iso, "ok": p["ok"], "comp": comp, "bate": _inteiro(p.get("bate")), "zer": _inteiro(p.get("zer")),
            "dif": dif[:DIF_MAX], "cand": _nomes(p.get("cand"), CAND_MAX), "idade_s": _idade(p.get("idade_s"))}


class Conferencias:
    """{plant_id: {chave: {ok_em, zer_em, falhou_em, falha_desde, motivo, n, log, ult, inc}}, "_usinas": {plant_id:
    resumo}} num JSON (o estado da Sala, fora do git). `n`/`log` = o nome do inversor na fonte e no logger; `ult` = a
    última comparação conclusiva (`_retrato`); `inc` = a que não concluiu depois dela, com o motivo."""

    def __init__(self, caminho, substituir):
        self.caminho, self._substituir, self._trava = caminho, substituir, threading.Lock()

    def _tudo(self) -> dict:
        try:
            with open(self.caminho, encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def ler(self, pid) -> dict:
        return self._tudo().get(str(pid)) or {}

    def estados(self) -> dict:
        """{plant_id: {chave: estado}} de todas as usinas (a varredura da Sala pula o que já está provado)."""
        return {pid: {ch: estado(us, ch) for ch in (us or {})} for pid, us in self._tudo().items()
                if isinstance(us, dict) and not pid.startswith("_")}

    def painel(self) -> list:
        """A frota para a aba "COS × fonte" (Levi, 14/12/2026: "Faz uma tela só para acompanhar o que tá batendo, o que
        não tá batendo. E aí direcionar melhor [...] se for por aí, é tudo às escuras"): por usina, o resumo que a tela
        mandou ({usina, fonte, em, idade_s, inversores, sem_par, sobra}) e cada par com o estado da prova e o retrato."""
        d = self._tudo()
        res = d.get("_usinas") if isinstance(d.get("_usinas"), dict) else {}
        out = []
        for pid in sorted({k for k, v in d.items() if isinstance(v, dict) and not k.startswith("_")} | set(res)):
            us = d.get(pid) if isinstance(d.get(pid), dict) else {}
            r = res.get(pid) if isinstance(res.get(pid), dict) else {}
            out.append(dict(r, plant_id=pid,
                            pares=[dict(e, ch=ch, estado=estado(us, ch)) for ch, e in us.items() if isinstance(e, dict)]))
        return out

    def gravar(self, pid, pares: list, agora_iso: str, visto: list | None = None, resumo: dict | None = None) -> int:
        """Guarda o que é CONCLUSIVO de cada par {ch, ok, zer, comp, motivo}: a prova (ok, e com `zer` a numeração) e a
        discordância (comp >= COMP_MIN e não ok). O resto (pouca string, de noite) não muda nada. Devolve quantos mudou.

        A PROVA É UMA VEZ SÓ (Levi, 08/12/2026: "Precisa comparar de hora em hora? tem que ser só uma vez e já era"): o
        par com a NUMERAÇÃO provada (uma string parada igual nas duas) fica provado; uma discordância depois não o tira (a
        leitura da tabela da API PV tem até 30 min e a do logger é de agora: a string que caiu no meio parecia "não bate").

        A PROVA "INVERSOR" NÃO SEGURA A DISCORDÂNCIA (Levi, 14/12/2026, a string 18 da Nova Londrina 2: "eu passo o mouse
        [...] e destaca que está com corrente, não está zerado não"). "Inversor" é as duas leituras com todas as strings
        com corrente, e quaisquer dois inversores sãos passam nisso: o Inversor 2.6 estava "provado" desde 09/12 com o
        INV06 do logger, que é outro inversor (a string 18 parou no INV07, no mesmo minuto da API PV). Lidos nesse dia, 7
        dos 93 pares assim em 12 usinas discordavam. A discordância conclusiva passa a valer também neles; a comparação
        conclusiva seguinte que bater desfaz, como sempre. A numeração ainda pode subir de "inversor" para "numeracao".

        O RETRATO NÃO MEXE NA PROVA (14/12/2026, a aba "COS × fonte"). `visto` = TODOS os pares da usina como a tela os
        viu ({ch, n, log, ok: True, False ou None = não concluiu, comp, bate, zer, motivo, dif, cand, idade_s}) e `resumo`
        = {usina, fonte, idade_s, inversores, sem_par: [{n, cand}], sobra: [nomes do logger sem par]}. Só os `pares` (o
        conclusivo que a tela filtrou, como sempre) mudam `ok_em`/`zer_em`/`falhou_em`; o retrato é o que a tela de
        acompanhamento mostra: com qual inversor do logger, quais strings, e a pista do de-para. Caso: o inversor 4.2 da
        Guatambu 4, 6 de 13 strings sem bater com o INV02 desde 11/12, e o servidor só sabia a data."""
        n, det = 0, False
        with self._trava:
            d = self._tudo()
            us = d.setdefault(str(pid), {})
            for p in pares or []:
                if not isinstance(p, dict) or not str(p.get("ch") or "").strip():
                    continue
                ch = str(p.get("ch"))
                e = us.setdefault(ch, {})
                comp = int(p.get("comp") or 0)
                if p.get("ok") is True and comp >= COMP_MIN:
                    e["ok_em"] = agora_iso
                    if int(p.get("zer") or 0) > 0:
                        e["zer_em"] = agora_iso
                    n += 1
                elif p.get("ok") is False and comp >= COMP_MIN and estado(us, ch) != "numeracao":
                    # desde quando não bate (`falhou_em` é a ÚLTIMA vez): do registro antigo, vale a data que ele tem
                    if estado(us, ch) != "contradita":
                        e["falha_desde"] = agora_iso
                    elif not e.get("falha_desde"):
                        e["falha_desde"] = e.get("falhou_em") or agora_iso
                    e["falhou_em"], e["motivo"] = agora_iso, str(p.get("motivo") or "")[:160]
                    n += 1
                if not e:
                    us.pop(ch, None)
            for p in visto if isinstance(visto, list) else []:
                ch = _texto(p.get("ch"), 20) if isinstance(p, dict) else ""
                if not ch:
                    continue
                e = us.setdefault(ch, {})
                e["n"], e["log"] = _texto(p.get("n")), _texto(p.get("log"))
                ult = _retrato(p, agora_iso)
                if ult:
                    e["ult"] = ult
                    e.pop("inc", None)
                else:
                    e["inc"] = {"em": agora_iso, "motivo": _texto(p.get("motivo"), 160)}
                det = True
            if isinstance(resumo, dict):
                sp = resumo.get("sem_par") if isinstance(resumo.get("sem_par"), list) else []
                d.setdefault("_usinas", {})[str(pid)] = {
                    "em": agora_iso, "usina": _texto(resumo.get("usina")), "fonte": _texto(resumo.get("fonte")),
                    "idade_s": _idade(resumo.get("idade_s")), "inversores": _inteiro(resumo.get("inversores")),
                    "sem_par": [{"n": _texto(x.get("n")), "cand": _nomes(x.get("cand"), CAND_MAX)}
                                for x in sp if isinstance(x, dict) and _texto(x.get("n"))][:NOMES_MAX],
                    "sobra": _nomes(resumo.get("sobra"))}
                det = True
            if n or det:
                os.makedirs(os.path.dirname(self.caminho) or ".", exist_ok=True)
                tmp = self.caminho + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(d, f, ensure_ascii=False)
                self._substituir(tmp, self.caminho)
        return n
# ── As plantas de cada código do cadastro (17/12/2026) ─────────────────────────────────────────────────────────────────
# Levi, 16/12/2026: "tem usinas que não estão ligadas por erros bobos de nome". O Monitoramento do COS manda o código do
# cadastro de cada usina (THPN-GTA500) e a Sala só ligava pelo nome: em 17/12, 27 das 166 usinas do COS ficavam sem par
# por escrita ("Guaratingueta 5" × "Guaratinguetá V", "Capitão Poço 100" × "CPP100"). O cadastro do Nexus já diz as
# plantas de cada código: o Registro mestre dá a usina do código, e o de-para dela, no sistema "Plataforma · plant_id", o
# plant_id de cada planta como a Sala o tem. A tela casa por aqui só quando o nome não casou (`porCodigo`).
SISTEMA_PLANT_ID = "Plataforma · plant_id"


def _id_usina(v) -> str:
    return str(v if v is not None else "").strip().split(".")[0]


def plantas_por_codigo(registro, de_para) -> dict:
    """{código: [plant_id, ...]} a partir das linhas (dicts) do Registro mestre e do de-para do cadastro. Fora a usina
    excluída e a sem código; o plant_id sai como texto, sem repetir, em ordem."""
    cods = {}
    for x in registro or ():
        cod, uid = str(x.get("codigo") or "").strip(), _id_usina(x.get("usina_id"))
        if cod and uid and str(x.get("excluido") or "").strip().lower() != "sim":
            cods.setdefault(uid, set()).add(cod)
    out = {}
    for p in de_para or ():
        if str(p.get("sistema") or "").strip() != SISTEMA_PLANT_ID:
            continue
        pid = _id_usina(p.get("chave_externa")) if isinstance(p.get("chave_externa"), float) else str(p.get("chave_externa") or "").strip()
        for cod in cods.get(_id_usina(p.get("usina_id"))) or ():
            if pid:
                out.setdefault(cod, set()).add(pid)
    return {c: sorted(ps) for c, ps in sorted(out.items())}
