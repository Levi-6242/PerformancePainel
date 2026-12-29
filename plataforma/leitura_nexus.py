# -*- coding: utf-8 -*-
"""O que a chave de leitura do Nexus alcança (04/10/2026).

O Nexus mostra a Entrada e o Monitoramento desta plataforma por uma ponte, só leitura (Levi: "tudo da plataforma, só
leitura", "em paralelo por enquanto"). A ponte manda `X-Nexus-Leitura: <NEXUS_LEITURA_TOKEN>`; com ela, o `_auth_gate`
deixa passar só o que `permitido` aceita e devolve 403 para o resto. A lista é FECHADA de propósito: a chave não
alcança `/api/tokens`, a ronda, a coleta nem nada que dispare trabalho pesado. O teste
`test_a_lista_cobre_as_rotas_das_paginas` confere esta lista contra as rotas citadas nas duas páginas: rota nova numa
página quebra o teste, em vez de a aba do Nexus ficar em branco calada.
"""
import re
import threading

# as fontes do Monitoramento (o `/api/'+f+'/...` dinâmico das páginas)
FONTES_API = ("pv", "pg", "sunop", "axis", "solaredge", "owen", "2capi", "semp", "alveslima", "greenyellow", "salenergia",
              "apolo")

# páginas: o nível 2 e 3 da Entrada e o Monitoramento embutido (desde 02/12/2026 só redirecionam à Sala de controle);
# "/static" (fontes, logos) já é público sem a chave, e a ponte manda a chave em todo pedido — sem isto as páginas
# chegariam ao Nexus sem estilo
_PAGINAS = ("/tempo-real", "/monitor", "/static")

# leituras que as páginas fazem (GET/HEAD); "x" casa "x" e "x/..."
_GET = tuple(f"/api/{f}" for f in FONTES_API) + (
    "/api/sala/novas",                                        # o novo da Sala de controle (o sino do topo do Nexus até 08/12/2026)
    "/api/sala/avisos",                                       # os avisos do tempo real, para o sino e o pop-up do Nexus (08/12/2026)
    "/api/sala/cos/retrato",                                  # o retrato do COS que o Nexus mandou, já ligado às plantas (18/12/2026)
    "/api/state", "/api/entrada/tempo-real", "/api/data", "/api/plant", "/api/spv", "/api/etm",
    "/api/perdas", "/api/trackers", "/api/strings", "/api/fracttal/ultima-os", "/api/os-abertas", "/api/os-performance",
    # o ativo do Fracttal de um inversor, para o "Investigar ativo" do Tempo real (26/10/2026): só lê o cadastro e o
    # índice que já existem, sem ir ao Fracttal nem à API PV
    "/api/fracttal/ativo-do-inversor",
    # o que a sessão abre (13/10/2026: o atalho do Tempo real para o de-para); pela chave, sempre "não abre"
    "/api/eu",
    # a potência das abas Potência + POA e GHI do ··· (27/10/2026), a rota do relatório: o banco e o scadaGridco leem; a
    # API PV, pedido do Nexus não abre (trava acima), e o dia vem "falhou" com o motivo
    "/api/relatorio/potencia-ativa",
)

# leituras que valem só pelo caminho EXATO (sem o "x/..."): o De-para de equipamentos lido pelo Nexus (13/11/2026, Levi:
# "o equipamentos das usinas tem que ser junto do de para de equipamentos, pois um complementa o outro"): o diagnóstico e
# a usina aberta, SÓ leitura. O resto da administração do de-para (o Modo de-para do Tempo real: fracttal, registro,
# cadastro) segue fora da ponte; o /decidir é POST; no /usina vale a trava da API PV acima (nada abre a API PV na hora)
# e a cascata da Análise da usina (01/12/2026): a Visão do gestor do Nexus detalha o "Ofensor não mapeado" por ela, no
# clique, pela ponte (a mesma leitura que o gestor da porta única já faz; os parâmetros que disparam trabalho seguem
# negados acima, e o pedido do Nexus não abre a API PV); e o histórico desta plataforma (09/12/2026), que a aba
# Atualizações do Início do Nexus mistura com o dela (Levi: "eu fiz várias coisas de performance e não está aparecendo")
# e o resumo da Performance para o Início do Nexus (12/12/2026, Levi: "na visão geral ali do início, eu queria que a
# performance enxergasse coisas da performance"): uma rota só, que junta o que a Análise das usinas, as Ocorrências, a
# Sala de controle e o tempo real já têm montado (`inicio_performance.py`); não dispara fonte nenhuma
# e a usina da Sala na tela da usina do técnico (29/12/2026, Levi: "seria interessante eles conseguirem ver a visão de
# Usina da Sala de Controle"): a curva de potência de hoje e as quedas do mês, as duas lidas de arquivo, sem ir à fonte
_GET_EXATO = frozenset({"/api/admin/de-para", "/api/admin/de-para/usina", "/api/cascata", "/api/atualizacoes",
                        "/api/inicio/performance", "/api/sala/curva-dia", "/api/painel/falhas/mural"})

# POSTs que só consultam (corpo com a lista de usinas): contagem de OS, de-para do Fracttal, OS da ETM
# ESPELHADA no Nexus (`nexus/performance/ponte.py`): mudou aqui, muda lá; divergência falha fechada (403 da plataforma).
POSTS_DE_CONSULTA = frozenset({"/api/os-performance/counts", "/api/os-creator/fractall-usinas", "/api/etm/os"})

# o que as páginas gravam (documentação e teste): com a chave, tudo isto é 403
GRAVACOES = (
    "/api/state/string-trancada", "/api/state/comment/add", "/api/state/comment/del", "/api/state/comment/os",
    "/api/state/os-atribuir",
    "/api/state/os-desatribuir", "/api/state/usina-desligada", "/api/state/usina-religada", "/api/state/tracking",
    "/api/strings/tickets/", "/api/entrada/tempo-real/atualizar",
    # o Salvar do Modo de-para do Tempo real (20/10/2026) grava a ponte da fonte depois da estrutura no Nexus
    "/api/admin/de-para/decidir",
    # o "desconsiderar o equipamento" do Modo de-para (10/11/2026), gravado no estado da plataforma
    "/api/admin/de-para/desconsiderar",
)

# Administração que o Tempo real chama no Modo de-para (20/10/2026: a árvore do Fracttal, o Registro mestre, o
# diagnóstico): só admin, e a tela só oferece o modo com `RD.abreAdmin` (o `/api/eu`, que pela chave diz sempre "não
# abre"). A chave da ponte NÃO alcança nada disto (403: fora de `permitido` de propósito; a ponte não tem sessão, muito
# menos de admin). Fica listado para o teste das páginas saber que é escolha, não esquecimento. O gestor que é admin do
# Nexus lê pelo `_GET_GESTOR` ("/api/admin/de-para").
ADMIN_DAS_PAGINAS = ("/api/admin/de-para",)

# parâmetros de query que disparam trabalho pesado (rebuild/coleta/backfill): a ponte do Nexus os remove,
# e a chave recusa como segunda camada de defesa — com eles, mesmo GET passa a ser operação cara
# ESPELHADA no Nexus (`nexus/performance/ponte.py`): mudou aqui, muda lá; divergência falha fechada (403 da plataforma).
PARAMETROS_QUE_DISPARAM = frozenset({"force", "forcar", "run", "backfill"})

# rotas que são sempre negadas, mesmo sem parâmetros perigosos (ex: o fechamento de perdas dispara trabalho
# indetectável por parâmetro, então veta a rota inteira)
_NEGADOS = ("/api/perdas/fechamento",)

# ── A API PV fica de fora do Nexus (Levi, 05/10/2026: "por hora não puxa nada da API da thopen, estou tentando
# economizar requests e tenho medo que duplique as chamadas") ─────────────────────────────────────────────────────
# A API PV (`*.pvoperation.com*`) atende a Thopen e também a SEMP, a Alves Lima e a 2C-API. Pelo Nexus vale só o que a
# plataforma já tem guardado. Duas travas:
# 1) estas rotas, que abrem a usina na API PV na hora (medido com a rede cortada em tests/test_nexus_sem_api_pv.py),
#    são negadas pela chave: rodariam, falhariam e poderiam guardar a falha no cache de todo mundo;
# 2) `instalar_trava_api_pv`: o pedido que entrou pela chave não fala com a API PV, nem nas threads e tarefas que ele
#    abrir — é a garantia para o que a lista não previu.
HOSTS_API_PV = ("pvoperation.com",)          # apipv.pvoperation.com.br e apiplataforma.pvoperation.com
_FONTES_API_PV = "pv|2capi|semp|alveslima"
NEGADOS_API_PV = tuple(re.compile(r) for r in (
    r"^/api/plant/",                                        # inversores da usina (_pv_plant_inversores)
    r"^/api/pv/grupo/",
    r"^/api/pv/pr/",                                        # PR de uma usina, coletado na hora
    rf"^/api/({_FONTES_API_PV})/trackers/\d+",              # drill, curva e CSV de trackers de uma usina
    r"^/api/(2capi|semp|alveslima)/trackers$",              # a lista dessas três monta usina por usina na hora
    r"^/api/spv/(usina/|pdf)",                              # strings de uma usina, na hora (a lista /usinas é cache)
    r"^/api/etm/(chart|export)",                            # curva da estação, na hora
    r"^/api/owen/strings/plant/",
))
_marca = threading.local()


def _casa(caminho: str, base: str) -> bool:
    return caminho == base or caminho.startswith(base + "/")


def pedido_do_nexus() -> bool:
    """Este código roda por causa de um pedido só de leitura vindo do Nexus: pela chave da ponte (`nexus_leitura_ok`) ou
    pela sessão de GESTOR aberta pelo passe (`nexus_so_leitura`, porta única de 09/10/2026: "sem abrir a API PV na
    hora", spec 5.3) — no próprio pedido ou numa thread ou tarefa que ele abriu."""
    if getattr(_marca, "nexus", False):
        return True
    from flask import g, has_request_context
    return has_request_context() and bool(getattr(g, "nexus_leitura_ok", False) or getattr(g, "nexus_so_leitura", False))


def _marcado(fn):
    def corre(*a, **k):
        antes = getattr(_marca, "nexus", False)
        _marca.nexus = True
        try:
            return fn(*a, **k)
        finally:
            _marca.nexus = antes
    return corre


def instalar_trava_api_pv(excecao) -> None:
    """Pedido do Nexus não fala com a API PV: `requests` recusa o host com `excecao` (a `PVForaDoAr` da plataforma, que
    quem chama já trata como API fora), e a marca do pedido segue para a thread e para a tarefa de pool que ele abrir.
    Sem pedido do Nexus no caminho, tudo segue como antes. Idempotente."""
    import requests
    from concurrent.futures import ThreadPoolExecutor
    from concurrent.futures import thread as _cft

    if getattr(requests.Session.send, "_trava_nexus", False):
        return
    enviar = requests.Session.send

    def send(self, request, **kw):
        if pedido_do_nexus() and any(h in (request.url or "") for h in HOSTS_API_PV):
            raise excecao("pedido do Nexus: a API PV fica de fora (vale só o que a plataforma já tem)", request=request)
        return enviar(self, request, **kw)
    send._trava_nexus = True
    requests.Session.send = send

    iniciar = threading.Thread.start

    def start(self):
        # o operário de um pool é reaproveitado por pedidos de todo mundo: quem leva a marca é a TAREFA (submit)
        if pedido_do_nexus() and getattr(self, "_target", None) is not _cft._worker:
            self.run = _marcado(self.run)
        return iniciar(self)
    threading.Thread.start = start

    submeter = ThreadPoolExecutor.submit

    def submit(self, fn, /, *a, **k):
        return submeter(self, _marcado(fn) if pedido_do_nexus() else fn, *a, **k)
    ThreadPoolExecutor.submit = submit


def permitido(metodo: str, caminho: str, parametros=()) -> bool:
    m = (metodo or "").upper()
    c = (caminho or "").split("?", 1)[0].rstrip("/") or "/"
    p = parametros or ()

    # parâmetros perigosos negam a requisição em qualquer método
    if any(param in PARAMETROS_QUE_DISPARAM for param in p):
        return False

    # rotas totalmente negadas
    if any(_casa(c, neg) for neg in _NEGADOS):
        return False
    if any(r.match(c) for r in NEGADOS_API_PV):
        return False

    if m == "POST":
        return c in POSTS_DE_CONSULTA
    if m not in ("GET", "HEAD"):
        return False
    return c in _GET_EXATO or any(_casa(c, b) for b in _PAGINAS + _GET)


# ── O perfil GESTOR da porta única (09/10/2026) ──────────────────────────────────────────────────────────────────────
# Levi, 09/10: "uma porta, dois motores", para "tanto os gestores olharem quanto o analista fazer tudo pelo nexus". Quem
# entra pelo passe do Nexus como gestor (PLATAFORMA_GESTORES) só lê, pela MESMA lista da ponte acima, ampliada para as
# rotas de TODAS as telas do mapa (porta_nexus.MAPA, spec 5.3): sem gravação, sem os parâmetros que disparam coleta e
# sem abrir a API PV na hora (o pedido do gestor leva `nexus_so_leitura`, e o `pedido_do_nexus` trava a API PV para
# ele como para a ponte). A ponte segue com a lista dela (`permitido`), sem mudança: a chave X-Nexus-Leitura sai na
# fase 3 e esta lista fica, para o gestor. `test_porta_nexus.py::test_a_lista_do_gestor_cobre_as_rotas_das_telas` lê
# os templates das telas do mapa: rota nova numa tela entra aqui (leitura ou consulta) ou em GRAVACOES_GESTOR.

# leituras (GET/HEAD) das telas do mapa que a ponte não alcançava; "x" casa "x" e "x/..."
_GET_GESTOR = (
    "/api/sala",                                              # Sala de controle: a idade real, o visto e a conferência com o SCADA
    "/api/analise",                                           # Análise das usinas (25/11/2026): a visão inicial e o diagnóstico
    "/api/cos/mtta",                                          # Acompanhamento COS
    "/api/gerencial",                                         # Visão gerencial, grupos e Disponibilidade (e o Excel)
    "/api/cascata", "/api/macro", "/api/g", "/api/inv/pr-mes",  # Painel NOC e Diagnóstico
    # Diagnóstico (o lado API PV fica de fora, abaixo); inclui /api/diagnostico/tratamento (27/10/2026: as OS de
    # desligamento do índice da Disponibilidade e os chamados do livro do Nexus, sem Fracttal nem API PV na hora)
    "/api/diagnostico", "/api/painel/correlacao",
    # Strings e trackers: o pacote, as tiradas da conta, os vínculos gravados e a busca de OS do "Vincular OS"
    # (/api/painel/falhas/os, 20/10/2026: só no clique; o gestor alcança como já alcança a /api/fracttal/os). O
    # desconsiderar e o POST dos vínculos são gravação: fora, pelo método
    "/api/painel/falhas",
    "/api/relatorio",                                         # Criador de relatório e Relatório semanal
    "/api/ronda/recorrentes",
    "/api/ronda/mural",                                       # o mural da ronda do App (18/11/2026): só leitura
    "/api/comentarios",                                       # Comentários (03/11/2026): a lista; responder é gravação
    "/api/tokens",                                            # Chaves das fontes: a validade (e só para admin)
    "/api/admin/tempo-real/fontes",                           # Fontes do tempo real: a lista (e só para admin)
    # De-para de equipamentos (e só para admin): o diagnóstico, o editor e, desde 20/10/2026, as leituras do Modo de-para
    # (/fracttal/usinas, /fracttal/arvore e /registro: o banco do Nexus e o Fracttal em fundo, nunca a API PV)
    "/api/admin/de-para",
)

# POSTs que só consultam: os da ponte, as OS do Fracttal da usina (corpo com usina e inversores) e o Excel da aba Strings
# e trackers (20/10/2026: a tela manda as linhas que mostra e o servidor só formata; o gestor também baixa)
# e, da Sala de controle (16/11/2026): o Excel do que a tela mostra, e o visto, que é o que a PESSOA já olhou e não dado
# da Performance (o gestor também marca)
POSTS_DE_CONSULTA_GESTOR = POSTS_DE_CONSULTA | {"/api/fracttal/os", "/api/painel/falhas/exportar", "/api/sala/visto",
                                                "/api/sala/exportar",
                                                # as strings pelo logger do COS na Sala (26/11/2026): a montagem do drill
                                                # e o que a tela conferiu entre a API PV e o logger
                                                "/api/sala/cos/strings", "/api/sala/cos/conferencia"}

# o que as telas do mapa gravam além do que a ponte já listava (documentação e teste): para o gestor, tudo é 403
GRAVACOES_GESTOR = GRAVACOES + (
    "/api/state/comment", "/api/painel/falhas/desconsiderar", "/api/painel/falhas/vinculos", "/api/etm/ticket",
    "/api/relatorio/semanal/direcionamento", "/api/relatorio/semanal/emitir",
    "/api/admin/tempo-real/decidir", "/api/admin/tempo-real/migrar", "/api/admin/de-para/decidir",
    "/api/tokens/",
    "/api/analise/ocultas", "/api/analise/observacao",        # Análise das usinas: ocultar para a equipe, a observação do inversor
    "/api/analise/ofensor",                                   # e o ofensor que a equipe inclui no mês (16/12/2026)
)

# o lado API PV do Diagnóstico abre a usina na API PV na hora (_pv_plant_inversores, _pv_series_inversores): fora
NEGADOS_API_PV_GESTOR = NEGADOS_API_PV + tuple(re.compile(r) for r in (
    r"^/api/diagnostico/pv/",
    rf"^/api/painel/correlacao/({_FONTES_API_PV})/",
))

# fora das telas: "/" (na moldura vira o Tempo real), o /logout e os estáticos
_PAGINAS_GESTOR = ("/static", "/logout")


def permitido_gestor(metodo: str, caminho: str, parametros=()) -> bool:
    """O que a sessão de GESTOR (passe do Nexus) alcança. Mesmas negações da ponte; páginas = toda tela do mapa."""
    import porta_nexus

    m = (metodo or "").upper()
    c = (caminho or "").split("?", 1)[0].rstrip("/") or "/"
    if any(param in PARAMETROS_QUE_DISPARAM for param in (parametros or ())):
        return False
    if any(_casa(c, neg) for neg in _NEGADOS) or any(r.match(c) for r in NEGADOS_API_PV_GESTOR):
        return False
    if m == "POST":
        return c in POSTS_DE_CONSULTA_GESTOR
    if m not in ("GET", "HEAD"):
        return False
    if c == "/" or porta_nexus.tela_do_caminho(c) or porta_nexus.tela_do_caminho(c + "/"):
        return True
    return any(_casa(c, b) for b in _PAGINAS + _GET + _PAGINAS_GESTOR + _GET_GESTOR)
