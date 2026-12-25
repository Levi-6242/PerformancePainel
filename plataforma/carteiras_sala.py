# -*- coding: utf-8 -*-
"""A carteira de cada usina da fonte Thopen · API PV na Sala de controle (25/12/2026).

Levi: "na parte de Thopen API PV, tenta separar por carteira [...] a pessoa abre Thopen API PV, aí vai ter as carteiras
ali, o resumo das carteiras". A lista de quem é de quem é a dos botões do dashboard do cliente (`CARTEIRAS` do
thopen/dashboard_thopen.py), que tem o nome do BD_Thopen; aqui só se casa o nome da Sala com o de lá:
  1. igual (sem acento, caixa e pontuação);
  2. sem o número do fim: "Nova Londrina 1" é a "Nova Londrina" da lista (duas plantas da mesma usina);
  3. o contrário: "Ouro Branco" é o começo de "Ouro Branco I" a "V", todas da mesma carteira;
  4. o apelido escrito à mão, quando nada disso resolve.
Quem não casa fica SEM carteira, e a tela diz: não se adivinha o dono de uma usina."""
import re
import unicodedata

# a "Vargem Grande IB" da Info Geral é a "Vargem Grande 1" da lista (Levi; ver `usina_canonica` no dashboard_thopen.py)
APELIDOS = {"aparecida do taboado": "ap do taboado", "vargem grande ib": "vargem grande 1"}


def chave(s):
    s = unicodedata.normalize("NFD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def indice(carteiras):
    return {chave(n): c for c, nomes in (carteiras or {}).items() for n in nomes}


def por_nome(ix):
    """O índice com os apelidos, para a tela achar a carteira da usina que não está no tempo real. O caso é a Vargem Grande IB
    no Mural de dezembro/2026: 21 MWh de desligamento contados na Thopen · API PV, e ela é da Polaris, que vive no Banco de
    dados (as 20 usinas da Polaris com nome igual estão todas lá, e nenhuma na API PV)."""
    return dict(ix, **{a: ix[k] for a, k in APELIDOS.items() if k in ix})


def carteira_da_usina(nome, ix):
    k = chave(nome)
    k = APELIDOS.get(k, k)
    if not k:
        return ""
    if k in ix:
        return ix[k]
    curta = re.sub(r" (\d+|[ivx]+)$", "", k)
    if curta != k and curta in ix:
        return ix[curta]
    donas = {c for n, c in ix.items() if n.startswith(k + " ")}
    return donas.pop() if len(donas) == 1 else ""
