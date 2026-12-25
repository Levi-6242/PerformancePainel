# -*- coding: utf-8 -*-
"""O cartão "Criar OS" do Resumo da Sala de controle (25/12/2026): o que a plataforma sabe do equipamento ANTES de criar.

Levi: "A pessoa chega, aperta um botão, já cria o OS direto"; e, sobre o cartão antes de criar: "Pode, com o cartão".
Só regra, sem Flask: a rota é a `/api/sala/os/preparo` do app.py. Nada aqui pergunta ao Fracttal: as OS vêm do índice que a
varredura da Disponibilidade publica a cada 30 min (o mesmo do `strings_os` e do `trackers_os` do pacote de falhas)."""
import re

DIAS = 60            # a janela do aviso "já existe OS", a mesma do Criar OS dos inversores (16/11/2026)
ITENS_MAX = 200      # equipamentos por pedido


def fechada(status) -> bool:
    return bool(re.match(r"(conclu|cancel)", str(status or "").strip(), re.I))


def recentes(oss, desde: str):
    """Das OS de um equipamento, as que valem de aviso antes de abrir outra: a em aberto, de qualquer data, e a de evento de
    `desde` (AAAA-MM-DD) para cá; a cancelada não conta. A mais nova na frente. None = o índice não foi publicado: "não
    sei" não é "nenhuma"."""
    if oss is None:
        return None
    out = {}
    for o in oss:
        st, ev, n = str(o.get("status") or ""), str(o.get("evento") or "")[:10], str(o.get("os") or o.get("folio") or "")
        if not n or re.match("cancel", st, re.I) or (fechada(st) and ev < desde):
            continue
        x = out.setdefault(n, {"os": n, "status": st, "evento": ev or None, "strings": [], "descricao": o.get("descricao") or ""})
        for s in o.get("strings") or ():
            if s not in x["strings"]:
                x["strings"].append(s)
    return sorted(out.values(), key=lambda x: (x["evento"] or "", int(x["os"]) if x["os"].isdigit() else 0), reverse=True)
