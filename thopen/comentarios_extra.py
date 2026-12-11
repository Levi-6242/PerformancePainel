# -*- coding: utf-8 -*-
"""Os Comentários adicionais de cada usina (aba Diário), no banco (11/12/2026).

Até aqui era UM texto por usina, num JSON ao lado do app, e só a conta Grid gravava: o cliente da Thopen não conseguia
subir comentário nenhum (403). O pedido (11/12/2026): vários comentários por usina, e editar ou excluir só pelo login
que escreveu. Agora toda conta que vê a usina escreve; cada comentário leva quem escreveu e a hora.

Livro `thopen_comentarios` · aba `comentarios` (Conhecida no catálogo do Nexus). Grão: 1 linha = 1 ação sobre 1
comentário (criou, editou, apagou), só ACRESCENTADA: o estado é a sequência de ações de cada id, e o histórico fica
(quem editou ou excluiu o quê, e quando). A API do banco tem leitura aberta: o texto vai SELADO (X25519 + HKDF +
AES-GCM, a receita do acessos.py com o `info` daqui) com a chave do próprio 5080 (THOPEN_ACESSOS_CHAVE_PRIVADA, a do
login; a pública sai dela), preso à linha pelo contexto `thopen_comentarios/<id>/<em>`; quem escreveu vai só como
`conta_id` (o id da conta do Nexus, sem nome nem e-mail).

Os textos do JSON de antes entram uma vez no livro (`do_json`), como comentários da Grid Co. (`conta_id` vazio): a
conta Grid edita e exclui esses. Nada roda no import; as contas daqui são puras (o dashboard faz a leitura e a gravação).
"""
import hashlib
import uuid

import acessos

LIVRO, ABA = "thopen_comentarios", "comentarios"
NOME = "Dashboard Thopen · comentários adicionais das usinas"
# coluna nova só no FIM: quem lê por posição não se perde
CAB = ("id", "usina", "conta_id", "acao", "em", "texto_selado")
ACOES = ("criou", "editou", "apagou")
TEXTO_MAX = 2000
AUTOR_GRID = "Grid Co."
_INFO = b"thopen-comentarios/v1"


def ctx(id_, em):
    return "%s/%s/%s" % (LIVRO, id_, em)


def novo_id():
    return uuid.uuid4().hex[:12]


def linha(id_, usina, conta_id, acao, em, texto, publica):
    """A linha de uma ação. O texto vai selado; a exclusão não leva texto. Vazio vai como None (célula vazia), nunca
    "": com "" o openpyxl grava a célula inlineStr sem o <is> e a API recusa a planilha inteira (11/12/2026, no ar: a
    exclusão e o texto antigo da Grid, sem conta_id, davam 500 e não gravavam)."""
    if acao not in ACOES:
        raise ValueError("ação desconhecida: %s" % acao)
    return {"id": id_, "usina": usina, "conta_id": conta_id or None, "acao": acao, "em": em,
            "texto_selado": None if acao == "apagou" else acessos.selar(texto, ctx(id_, em), publica, _INFO)}


def _s(v):
    return str(v or "").strip()


def estado(linhas):
    """{id: comentário vivo} na ordem do livro: "criou" abre; "editou" troca o texto; "apagou" tira. A edição e a
    exclusão só valem do mesmo `conta_id` de quem criou (o servidor já recusa as outras; aqui é a segunda trava, para
    linha gravada por fora); no comentário da Grid Co. (`conta_id` vazio), de qualquer uma (o servidor só deixa a Grid)."""
    vivos = {}
    for l in linhas or ():
        i, a, em = _s(l.get("id")), _s(l.get("acao")), _s(l.get("em"))
        if not i or not em:
            continue
        if a == "criou":
            if i not in vivos:
                vivos[i] = {"id": i, "usina": _s(l.get("usina")), "conta_id": _s(l.get("conta_id")), "criado_em": em,
                            "editado_em": None, "selado": l.get("texto_selado"), "ctx": ctx(i, em)}
            continue
        c = vivos.get(i)
        if c is None or (c["conta_id"] and _s(l.get("conta_id")) != c["conta_id"]):
            continue
        if a == "editou":
            c.update(selado=l.get("texto_selado"), ctx=ctx(i, em), editado_em=em)
        elif a == "apagou":
            del vivos[i]
    return vivos


def pode_mexer(comentario, conta_id, e_grid):
    """Quem escreveu edita e exclui; o comentário da Grid Co. (o texto antigo), a conta Grid."""
    if comentario["conta_id"]:
        return bool(conta_id) and conta_id == comentario["conta_id"]
    return bool(e_grid)


def lista(vivos, usina, privada, nome_de, conta_id, e_grid, pode_escrever=True):
    """Os comentários da usina, do mais novo ao mais antigo, com o texto aberto. O que não abre (outra chave ou
    adulterado) não aparece. `meu`: a conta da sessão pode editar e excluir."""
    out = []
    # do fim do livro para o começo: dois criados no mesmo segundo ficam com o mais novo em cima (a ordem é estável)
    for c in reversed(list(vivos.values())):
        if c["usina"] != usina:
            continue
        try:
            texto = acessos.abrir(c["selado"], c["ctx"], privada, _INFO)
        except acessos.CifraErro:
            continue
        autor = (nome_de(c["conta_id"]) or "Conta removida") if c["conta_id"] else AUTOR_GRID
        out.append({"id": c["id"], "texto": texto, "autor": autor, "em": c["criado_em"], "editado_em": c["editado_em"],
                    "meu": bool(pode_escrever) and pode_mexer(c, conta_id, e_grid)})
    out.sort(key=lambda x: x["em"], reverse=True)
    return out


def id_antigo(usina):
    return "antigo-" + hashlib.sha1(usina.encode("utf-8")).hexdigest()[:10]


def do_json(dados, linhas, em, publica):
    """As linhas que levam ao livro os textos do JSON de antes ({usina: texto}), uma vez: a usina cujo id antigo já
    passou pelo livro (mesmo excluído depois) fica de fora."""
    ja = {_s(l.get("id")) for l in linhas or ()}
    out = []
    for usina, texto in sorted((dados or {}).items()):
        usina, texto = _s(usina), _s(texto)
        if usina and texto and id_antigo(usina) not in ja:
            out.append(linha(id_antigo(usina), usina, "", "criou", em, texto[:TEXTO_MAX], publica))
    return out
