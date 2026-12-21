# -*- coding: utf-8 -*-
"""A porta única com o Nexus (09/10/2026): o mapa das telas, o passe e os perfis.

Levi, 09/10/2026: "a partir de segunda quero o Nexus como link principal; o Nexus será o centro de tudo, precisamos
trazer o tempo real de performance painel para o Nexus". Desenho aprovado: "uma porta, dois motores"
(docs/superpowers/specs/2026-10-09-performance-no-nexus-design.md, no repositório do Nexus). O Nexus é a porta (menu,
login, endereço); esta plataforma continua o motor e desenha as próprias telas, dentro de uma moldura do Nexus.

Este módulo é PURO (não importa Flask nem o app): o `app.py` só o liga às rotas. Três partes:

1. O MAPA das telas (spec 5.6). Fonte única: o Nexus é o dono e esta é a cópia. Ele diz o destino que o passe pode
   pedir (nada de redirecionamento aberto), a tela de cada caminho e o que o gestor lê. `test_porta_nexus.py` confere a
   cópia pela `assinatura_do_mapa()` (o mesmo texto canônico existe no teste do Nexus) e quebra se uma rota de página
   da plataforma ficar sem lugar no mapa nem em `FORA_DO_MAPA`.

2. O PASSE (spec 5.2): `base64url(json) + "." + base64url(HMAC-SHA256(json))` com a chave `NEXUS_SSO_CHAVE`. O JSON:
       {"v": 1, "email": "...", "nome": "...", "admin": false, "destino": "/painel/sala-de-controle",
        "vence": <epoch em segundos, no máximo 60 s à frente>, "numero": "<aleatório, 16 a 128 de [A-Za-z0-9_-]>"}
   A assinatura é sobre os BYTES do primeiro segmento já decodificado (o JSON exatamente como o Nexus o escreveu), e o
   base64url vai sem `=` (aceito com ou sem). Chega por POST no campo `passe` de `/painel/nexus/entrar`, nunca na URL:
   ele leva o e-mail e não pode ficar em log de proxy nem no histórico do navegador.

3. Os PERFIS (spec 5.3): analista (tudo o que a senha faz) e gestor (só leitura), pelas listas `PLATAFORMA_ANALISTAS` e
   `PLATAFORMA_GESTORES` (e-mails separados por vírgula, ou `*`).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import math
import re
import threading
from collections import namedtuple
from urllib.parse import unquote

# ── 1. O mapa das telas ──────────────────────────────────────────────────────────────────────────────────────────────
# torre e tela = o id no Nexus (`/t/<torre>/<tela>`); caminho = a entrada da tela na plataforma; tambem = outros
# caminhos que são a MESMA tela (o Nexus acende o item por eles quando a moldura avisa onde está); so_admin = só quem é
# admin do Nexus abre (as chaves das fontes). Padrão: `<x>` é um segmento; `<path:x>` é o resto do caminho.
Tela = namedtuple("Tela", "torre tela nome caminho tambem so_admin")

MAPA = (
    # A Sala de controle (16/11/2026): a visão por fonte do tempo real que o Levi validou no mockup. Desde 02/12/2026 é a
    # única tela do tempo real: o Tempo real (a Entrada e o Monitoramento), as abas Strings e Trackers dele e o gêmeo
    # saíram do mapa, e os endereços antigos redirecionam para cá (as rotas `index` e `monitoramento` do app.py).
    Tela("performance", "sala-de-controle", "Sala de controle", "/painel/sala-de-controle", (), False),
    # A Análise das usinas (25/11/2026, docs/analise-das-usinas.md): substituiu o Painel NOC, o Diagnóstico, o Histórico
    # de PR e a Disponibilidade, que saíram do mapa em 02/12/2026 e redirecionam para cá.
    Tela("performance", "analise-das-usinas", "Análise das usinas", "/painel/analise-das-usinas", (), False),
    # A Análise de inversores (16/12/2026, docs/analise-de-inversores.md): o painel de desvio de inversores da Gabriela
    # (Performance), logo abaixo da Análise das usinas; o Levi olha no Nexus antes de levar partes para a Análise
    Tela("performance", "analise-de-inversores", "Análise de inversores", "/painel/analise-de-inversores", (), False),
    Tela("performance", "gerencial", "Visão gerencial", "/gerencial", (), False),
    # Os relatórios moram na torre Relatórios do Nexus desde 13/10/2026 (Levi: "Criador de relatório e relatório semanal
    # vai para a central de emissão no Nexus > Relatórios [...] Sai da parte de Performance!"), com a Potência Ativa dos
    # Inversores: abrem pela Central de emissão, que mostra os do setor da pessoa.
    Tela("relatorios", "relatorio", "Criador de relatório", "/relatorio", (), False),
    Tela("relatorios", "relatorio-semanal", "Relatório semanal", "/relatorio/semanal", (), False),
    Tela("relatorios", "potencia-ativa", "Potência Ativa dos Inversores", "/relatorio/potencia-ativa", (), False),
    # O Histórico da plataforma saiu em 11/10/2026 (Levi: "Pode matar a seção histórico da plataforma!"), com a rota e
    # o template. A ronda virou "Rondas de Trackers" no mesmo dia; o id ficou (é o endereço do item no Nexus).
    Tela("performance", "monitor-ronda", "Rondas de Trackers", "/ronda/monitor", (), False),
    # Comentários (03/11/2026, Levi: "Ter um campo na performance de Comentários"): todos os comentários das usinas
    Tela("performance", "comentarios", "Comentários", "/painel/comentarios", (), False),
    Tela("cos", "acompanhamento", "Acompanhamento COS", "/cos", (), False),
    # /tokens grava as chaves das fontes (SunOp, Axis, Plataforma): administração, só admin do Nexus (spec 5.3)
    Tela("base", "chaves-fontes", "Chaves das fontes", "/tokens", (), True),
    # Fontes do tempo real (11/10/2026): quais usinas de cada fonte entram no tempo real e são coletadas; só admin
    Tela("base", "fontes-tempo-real", "Fontes do tempo real", "/admin/tempo-real", (), True),
    # De-para de equipamentos (11/10/2026): o diagnóstico do de-para (fatia 1, só leitura); só admin
    Tela("base", "de-para-equipamentos", "De-para de equipamentos", "/admin/de-para", (), True),
)

# Os endereços das telas substituídas em 02/12/2026 (decisão do Levi): a Sala de controle e a Análise das usinas, que
# usam as mesmas APIs, ficaram no lugar do Tempo real (a Entrada e o Monitoramento, com as abas Strings e Trackers), do
# Painel NOC, do Diagnóstico e da Disponibilidade. Cada endereço antigo leva (302, não 404) à tela nova: os favoritos e
# os links das telas que ficaram não caem num erro. O app.py liga cada regra a uma rota (`_tela_substituida`); a
# consulta não vai junto (a tela nova não entende a de antes). A API da Disponibilidade (/api/gerencial/disponibilidade)
# fica: a Análise e o Gerencial a leem.
SALA_DE_CONTROLE = "/painel/sala-de-controle"
ANALISE_DAS_USINAS = "/painel/analise-das-usinas"
ENDERECOS_ANTIGOS = {
    "/": SALA_DE_CONTROLE, "/tempo-real": SALA_DE_CONTROLE, "/tempo-real/<fonte_id>": SALA_DE_CONTROLE,
    "/monitor": SALA_DE_CONTROLE, "/monitoramento": SALA_DE_CONTROLE, "/v2": SALA_DE_CONTROLE,
    "/teste": SALA_DE_CONTROLE, "/teste/<nivel>": SALA_DE_CONTROLE,
    "/painel": ANALISE_DAS_USINAS, "/painel/usina/<plant_id>": ANALISE_DAS_USINAS,
    "/gerencial/disponibilidade": ANALISE_DAS_USINAS,
}
# Rotas de página da plataforma que NÃO são tela do Nexus, cada uma com o porquê. Rota de página nova tem de entrar no
# MAPA ou aqui (test_toda_rota_de_pagina_tem_lugar_no_mapa): sem isso ela some do Nexus calada.
FORA_DO_MAPA = {
    # os endereços das telas substituídas em 02/12/2026: levam à Sala ou à Análise (fase 3: o "/" leva ao Nexus)
    **{c: f"endereço de tela substituída em 02/12/2026: leva a {d}" for c, d in ENDERECOS_ANTIGOS.items()},
    "/login": "login da plataforma (a senha fica de reserva)",
    "/logout": "sair da sessão por senha",
    "/auth/login": "login Microsoft (desligado no servidor)",
    "/auth/callback": "volta do login Microsoft",
    "/healthz": "saúde do processo, sem tela",
    "/versao": "qual commit está no ar, sem tela",
    # O desenho de Strings e trackers da Sala: a Sala o embute (?embed=1), não é mais item do menu do Nexus
    "/painel/falhas": "Strings e trackers, que a Sala de controle embute; saiu do menu do Nexus em 02/12/2026",
    "/gemeo/": "o proxy do gêmeo digital (outro processo): saiu do menu do Nexus em 02/12/2026, as APIs dele ficam",
    "/gemeo/<path:sub>": "o proxy do gêmeo digital (idem)",
    "/os/": "OS Creator Web: no Nexus, Criar OS é o OS Creator do próprio Nexus (spec 5.6; sai na fase 4)",
    "/os/<path:sub>": "OS Creator Web (idem)",
    "/painel/nexus/entrar": "o passe do Nexus (esta porta), não é tela",
    "/painel/nexus/sair": "o Sair do Nexus passa por aqui, não é tela",
    "/admin/de-para/tabela.js": "o componente da tabela do de-para (Tempo real e Base), não é tela: o /static/* do servidor é do Nexus",
}


def _rx(padrao: str) -> "re.Pattern":
    partes = re.split(r"(<[^>]+>)", padrao)
    rx = ""
    for p in partes:
        if p.startswith("<path:"):
            rx += r"[^?#]+"
        elif p.startswith("<"):
            rx += r"[^/?#]+"
        else:
            rx += re.escape(p)
    return re.compile("^" + rx + "$")


_PADROES = tuple((t, _rx(p)) for t in MAPA for p in (t.caminho,) + tuple(t.tambem))


_PADROES_ANTIGOS = tuple((_rx(p), d) for p, d in ENDERECOS_ANTIGOS.items())


def endereco_antigo(caminho: str):
    """A tela nova para onde o endereço antigo leva (ENDERECOS_ANTIGOS), ou None se o caminho não é um deles."""
    c = (caminho or "").split("?", 1)[0]
    for rx, destino in _PADROES_ANTIGOS:
        if rx.match(c):
            return destino
    return None


def tela_do_caminho(caminho: str):
    """A tela do mapa a que o caminho (sem query) pertence, ou None."""
    c = (caminho or "").split("?", 1)[0]
    for t, rx in _PADROES:
        if rx.match(c):
            return t
    return None


# Só admin do Nexus, em qualquer perfil (spec 5.3: "administração só admin_nexus"): as páginas `so_admin` do mapa e a
# API delas (a validade e o colar), e a administração da plataforma que não tem tela no mapa. Revisão de 10/10/2026: só
# o /tokens estava aqui, e com PLATAFORMA_ANALISTAS=* qualquer conta do Fracttal podia:
# - trocar o BD_Performance, o BD_Thopen ou os Tickets do espelho que o servidor sem OneDrive lê (/api/admin/base/...)
#   e ver os caminhos do servidor (/api/admin/bases);
# - (até 02/12/2026, quando a ronda pelo WhatsApp saiu com as rotas dela) mandar a ronda pelo chip da empresa, listar os
#   grupos do chip, derrubar o serviço do WhatsApp e ver o QR de pareamento.
# A sessão da senha não passa por aqui: segue como hoje.
# 19/12/2026: os insumos do pacote de falhas (os registros inteiros e o cadastro), o modo sombra e a troca da régua das
# ocorrências são administração: o prefixo /api/painel/falhas é leitura do gestor, e eles ficariam abertos por ele.
ROTAS_SO_ADMIN = tuple(t.caminho for t in MAPA if t.so_admin) + (
    "/api/tokens", "/api/admin", "/api/painel/falhas/insumos", "/api/painel/falhas/sombra", "/api/painel/falhas/regua")


def so_admin(caminho: str) -> bool:
    c = (caminho or "").split("?", 1)[0].rstrip("/") or "/"
    return any(c == b or c.startswith(b + "/") for b in ROTAS_SO_ADMIN)


def texto_canonico_do_mapa() -> str:
    """Uma linha por tela, na ordem do mapa: `torre|tela|caminho|tambem separados por espaço|admin ou vazio`. O mesmo
    texto existe no teste do Nexus: os dois lados comparam a assinatura dele (o nome de exibição fica de fora de
    propósito: cada lado pode acertar a grafia sem quebrar o outro)."""
    return "\n".join(f"{t.torre}|{t.tela}|{t.caminho}|{' '.join(t.tambem)}|{'admin' if t.so_admin else ''}"
                     for t in MAPA)


def assinatura_do_mapa() -> str:
    return hashlib.sha256(texto_canonico_do_mapa().encode("utf-8")).hexdigest()[:16]


_RX_CONTROLE = re.compile(r"[\x00-\x20\x7f\\#<>\"'`]")


def destino_permitido(destino) -> str | None:
    """O destino do passe, se for uma tela do mapa; None senão. Só caminho local (uma barra, sem esquema nem host), sem
    espaço, controle, barra invertida nem fragmento; a query passa (o Nexus devolve o `?p=` do favorito, como
    `/painel/analise-das-usinas?mes=2026-11`). Nada de redirecionamento aberto: `//outro.site` e `/\\outro.site` caem aqui."""
    if not isinstance(destino, str) or not destino or len(destino) > 2048:
        return None
    if not destino.startswith("/") or destino.startswith("//") or _RX_CONTROLE.search(destino):
        return None
    caminho = destino.split("?", 1)[0]
    # Segmento de ponto, escrito ou CODIFICADO (revisão de 10/10/2026): '/gemeo/%2e%2e/tokens' casava com
    # /gemeo/<path:resto>, e o navegador resolve o %2e%2e como '..' (vai a /tokens): o destino saía do mapa. Barra ou
    # barra invertida codificadas também não: viram outro segmento numa camada que decodifica. O gêmeo saiu do mapa em
    # 02/12/2026; a trava fica para a próxima tela com `<path:x>` ou um segmento livre (um nome de usina com '%' passa).
    for segmento in caminho.split("/"):
        claro = unquote(segmento)
        if claro in (".", "..") or "/" in claro or "\\" in claro:
            return None
    return destino if tela_do_caminho(caminho) else None


# ── 2. O passe ───────────────────────────────────────────────────────────────────────────────────────────────────────
VALIDADE_S = 60                  # o passe vale 60 s (spec 5.2)
FOLGA_RELOGIO_S = 5              # o Nexus e a plataforma rodam no mesmo servidor; 5 s cobrem o arredondamento
GUARDA_NUMEROS_S = 120           # os números usados ficam 2 min (spec 5.2): mais que a vida do passe
TAMANHO_MAXIMO = 4096            # passe maior que isto não é do Nexus
CHAVE_MINIMA = 32                # NEXUS_SSO_CHAVE: 32 caracteres ou mais, aleatória (spec 5.2)
_RX_NUMERO = re.compile(r"^[A-Za-z0-9_-]{16,128}$")


class PasseRecusado(Exception):
    """O passe não abre sessão. `motivo` é texto fixo, para a página "Abra de novo pelo Nexus"."""

    def __init__(self, motivo: str):
        super().__init__(motivo)
        self.motivo = motivo


def _b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).decode("ascii").rstrip("=")


def _deb64(texto: str) -> bytes:
    if not re.fullmatch(r"[A-Za-z0-9_-]*={0,2}", texto or ""):
        raise ValueError("fora do base64url")
    texto = texto.rstrip("=")
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def _assinatura(corpo: bytes, chave: str) -> bytes:
    return hmac.new(chave.encode("utf-8"), corpo, hashlib.sha256).digest()


def assinar_passe(dados: dict, chave: str) -> str:
    """Monta um passe (o Nexus tem o seu; este serve aos testes e à prova local)."""
    corpo = json.dumps(dados, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return _b64(corpo) + "." + _b64(_assinatura(corpo, chave))


class NumerosUsados:
    """Os números de passe já usados nos últimos `GUARDA_NUMEROS_S` (spec 5.2: uso único). Em memória, por processo: o
    web do servidor é um processo só (waitress com threads). Reiniciar esquece a lista, e um passe ainda vivo (60 s)
    poderia ser usado de novo nessa janela; risco aceito."""

    def __init__(self):
        self._vistos = {}
        self._trava = threading.Lock()

    def marcar(self, numero: str, agora: float) -> bool:
        """True se o número era novo (e fica marcado); False se já tinha sido usado."""
        with self._trava:
            for n, quando in list(self._vistos.items()):
                if agora - quando > GUARDA_NUMEROS_S:
                    del self._vistos[n]
            if numero in self._vistos:
                return False
            self._vistos[numero] = agora
            return True


def _constante_fora_do_json(nome):
    raise ValueError(f"{nome} não é JSON")


def ler_passe(passe, chave: str, agora: float, usados: NumerosUsados) -> dict:
    """Confere o passe e devolve {email, nome, admin, destino}. PasseRecusado com o motivo em qualquer falha.

    Ordem: formato, assinatura (compare_digest), conteúdo, vencimento, destino e, por último, o número (só passe
    autêntico entra na lista dos usados: sem a chave ninguém a enche)."""
    if not chave:
        raise PasseRecusado("a porta do Nexus está desligada nesta plataforma")
    if not passe or not isinstance(passe, str):
        raise PasseRecusado("o passe não chegou")
    if len(passe) > TAMANHO_MAXIMO or passe.count(".") != 1:
        raise PasseRecusado("o passe está fora do formato")
    seg_corpo, seg_assin = passe.split(".")
    try:
        corpo, assin = _deb64(seg_corpo), _deb64(seg_assin)
    except (ValueError, TypeError):
        raise PasseRecusado("o passe está fora do formato") from None
    if not hmac.compare_digest(assin, _assinatura(corpo, chave)):
        raise PasseRecusado("a assinatura do passe não confere: passe alterado no caminho, ou a chave do Nexus e a "
                            "da plataforma são diferentes")
    try:
        # NaN e Infinity não são JSON (o json do Python os aceita por padrão): com "vence": NaN as duas comparações de
        # vencimento davam falso e o passe não vencia nunca (revisão de 10/10/2026). Só quem tem a chave monta um assim
        # (o Nexus escreve um inteiro): defesa em profundidade.
        dados = json.loads(corpo.decode("utf-8"), parse_constant=_constante_fora_do_json)
    except (ValueError, UnicodeDecodeError):
        raise PasseRecusado("o passe está fora do formato") from None
    if not isinstance(dados, dict) or dados.get("v") != 1:
        raise PasseRecusado("versão do passe desconhecida")
    vence = dados.get("vence")
    if isinstance(vence, bool) or not isinstance(vence, (int, float)) or not math.isfinite(vence):
        raise PasseRecusado("o passe não diz quando vence")
    if agora > vence:
        raise PasseRecusado(f"o passe venceu (vale {VALIDADE_S} s)")
    if vence - agora > VALIDADE_S + FOLGA_RELOGIO_S:
        raise PasseRecusado(f"o passe vale mais que {VALIDADE_S} s")
    email = dados.get("email")
    if not isinstance(email, str) or "@" not in email or len(email) > 254 or _RX_CONTROLE.search(email):
        raise PasseRecusado("o passe não diz quem é a pessoa")
    destino = destino_permitido(dados.get("destino"))
    if destino is None:
        raise PasseRecusado("o destino não é uma tela da Performance no Nexus")
    numero = dados.get("numero")
    if not isinstance(numero, str) or not _RX_NUMERO.match(numero):
        raise PasseRecusado("o passe está fora do formato")
    if not usados.marcar(numero, agora):
        raise PasseRecusado("este passe já foi usado (cada abertura pelo Nexus gera um novo)")
    nome = dados.get("nome")
    return {"email": email.strip().lower(), "nome": nome.strip()[:120] if isinstance(nome, str) else "",
            "admin": dados.get("admin") is True, "destino": destino}


def marca_da_chave(chave: str) -> str:
    """Marca da chave guardada na sessão do passe: trocar a NEXUS_SSO_CHAVE derruba as sessões abertas por ela, não as
    da senha (spec 8). É um HMAC, não um pedaço da chave: o cookie é legível (só assinado)."""
    return hmac.new(chave.encode("utf-8"), b"sessao-da-plataforma", hashlib.sha256).hexdigest()[:16]


# ── 3. Os perfis ─────────────────────────────────────────────────────────────────────────────────────────────────────
ANALISTA, GESTOR = "analista", "gestor"


def ler_lista(texto) -> frozenset:
    """`PLATAFORMA_ANALISTAS`/`PLATAFORMA_GESTORES`: e-mails separados por vírgula (ou ponto e vírgula, ou espaço), ou
    `*` = todos. Caixa não importa."""
    return frozenset(e.lower() for e in re.split(r"[,;\s]+", texto or "") if e)


def perfil_de(email, analistas: frozenset, gestores: frozenset):
    """'analista', 'gestor' ou None (fora das duas listas: "sem acesso à Performance").

    O e-mail escrito vence o `*` (ANALISTAS=* com GESTORES=fulano: fulano é gestor, o resto analista); escrito nas
    duas, ou `*` nas duas, vence o mais restrito (gestor)."""
    e = (email or "").strip().lower()
    if not e:
        return None
    if e in gestores:
        return GESTOR
    if e in analistas:
        return ANALISTA
    if "*" in gestores:
        return GESTOR
    if "*" in analistas:
        return ANALISTA
    return None
