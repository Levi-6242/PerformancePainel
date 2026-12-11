# -*- coding: utf-8 -*-
"""Os Comentários adicionais no banco (11/12/2026): o cliente não conseguia gravar (a rota era só da Grid) e o pedido foi
vários comentários por usina, editados ou excluídos só pelo login que escreveu. O livro é falso (em memória); as contas
também (fictícias); a chave é gerada aqui."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "thopen"))
import acessos  # noqa: E402
import comentarios_extra as cx  # noqa: E402
import dashboard_thopen as dth  # noqa: E402
import livro_banco  # noqa: E402

PRIV, PUB = acessos.gerar_par()
CONTAS = {"c1": {"conta_id": "c1", "nome": "Ana Souza", "email": "ana@thopen.com.br", "carteiras": ["Thopen"],
                 "papel": "cliente"},
          "c4": {"conta_id": "c4", "nome": "Bia Lima", "email": "bia@thopen.com.br", "carteiras": ["Thopen"],
                 "papel": "cliente"},
          "c2": {"conta_id": "c2", "nome": "Paula", "email": "paula@polaris.com", "carteiras": ["Polaris"],
                 "papel": "cliente"},
          "c3": {"conta_id": "c3", "nome": "Levi", "email": "levi@gridco.com.br", "carteiras": list(acessos.CARTEIRAS),
                 "papel": "grid"}}
SENHA = "senha-de-teste-1"
USINAS = ["Altair", "Guaratinguetá V"]         # Thopen, Polaris


# ── as contas puras ────────────────────────────────────────────────────────────────────────────────────────────────
def _l(id_, usina, conta, acao, em, texto=""):
    return cx.linha(id_, usina, conta, acao, em, texto, PUB)


def test_o_texto_vai_selado_e_preso_a_linha():
    l = _l("a1", "Altair", "c1", "criou", "2026-12-11T10:00:00-03:00", "inversor 2 com ruído")
    assert "ruído" not in json.dumps(l, ensure_ascii=False) and l["texto_selado"].startswith(acessos.PREFIXO_SELO)
    v = cx.estado([l])
    assert cx.lista(v, "Altair", PRIV, lambda c: "Ana", "c1", False)[0]["texto"] == "inversor 2 com ruído"
    # copiado para outra linha (outro id), não abre: não aparece
    outra = dict(l, id="a2")
    assert cx.lista(cx.estado([outra]), "Altair", PRIV, lambda c: "Ana", "c1", False) == []


def test_so_quem_criou_edita_e_exclui_no_livro():
    linhas = [_l("a1", "Altair", "c1", "criou", "2026-12-11T10:00:00-03:00", "um"),
              _l("a1", "Altair", "c4", "editou", "2026-12-11T10:05:00-03:00", "de outra conta"),   # não vale
              _l("a1", "Altair", "c4", "apagou", "2026-12-11T10:06:00-03:00"),                    # não vale
              _l("a2", "Altair", "c4", "criou", "2026-12-11T11:00:00-03:00", "dois"),
              _l("a1", "Altair", "c1", "editou", "2026-12-11T12:00:00-03:00", "um, revisto")]
    v = cx.lista(cx.estado(linhas), "Altair", PRIV, lambda c: CONTAS[c]["nome"], "c1", False)
    assert [(c["texto"], c["autor"], c["meu"]) for c in v] == [("dois", "Bia Lima", False),
                                                               ("um, revisto", "Ana Souza", True)]
    assert v[1]["editado_em"] == "2026-12-11T12:00:00-03:00"
    linhas.append(_l("a1", "Altair", "c1", "apagou", "2026-12-11T13:00:00-03:00"))
    assert list(cx.estado(linhas)) == ["a2"]


def test_o_texto_antigo_do_json_entra_uma_vez_como_da_grid():
    em = "2026-11-01T09:00:00-03:00"
    novas = cx.do_json({"Altair": "texto antigo", "Vazia": "  "}, [], em, PUB)
    assert [l["usina"] for l in novas] == ["Altair"] and novas[0]["conta_id"] is None
    v = cx.estado(novas)
    grid = cx.lista(v, "Altair", PRIV, lambda c: "", "c3", True)
    cliente = cx.lista(v, "Altair", PRIV, lambda c: "", "c1", False)
    assert grid[0]["autor"] == "Grid Co." and grid[0]["meu"] and not cliente[0]["meu"]
    assert cx.do_json({"Altair": "texto antigo"}, novas, em, PUB) == []
    # excluído depois, não volta
    apagado = novas + [_l(novas[0]["id"], "Altair", "c3", "apagou", "2026-12-11T10:00:00-03:00")]
    assert cx.estado(apagado) == {} and cx.do_json({"Altair": "texto antigo"}, apagado, em, PUB) == []


# ── as rotas, com o login ligado ───────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def banco(monkeypatch, tmp_path):
    livros = {}
    monkeypatch.setattr(livro_banco, "ler", lambda livro, aba, tok: [dict(l) for l in livros.get((livro, aba), [])])

    def acrescentar(livro, nome, aba, cab, novas, tok):
        # a API recusa a planilha com texto vazio numa célula (o openpyxl grava inlineStr sem o <is>): no ar, a exclusão
        # (sem texto) e o comentário da Grid (sem conta_id) davam 500 em 11/12/2026
        if any(v == "" for l in novas for v in l.values()):
            raise livro_banco.GravacaoErro("Célula inlineStr sem elemento <is>")
        livros.setdefault((livro, aba), []).extend({c: l.get(c) for c in cab} for l in novas)
        return len(livros[(livro, aba)])
    monkeypatch.setattr(livro_banco, "acrescentar", acrescentar)
    monkeypatch.setattr(dth.fonte_api, "_token", lambda: "tok")
    monkeypatch.setattr(acessos, "_privada", lambda: PRIV)
    monkeypatch.setattr(dth, "_cx", {"ts": 0.0, "linhas": None, "erro": None})
    monkeypatch.setattr(dth, "_COMENTARIOS_PATH", str(tmp_path / "comentarios_adicionais.json"))
    return livros


@pytest.fixture
def entrar(monkeypatch, banco):
    monkeypatch.setenv("THOPEN_LOGIN", "1")
    monkeypatch.setitem(dth.app.config, "SESSION_COOKIE_SECURE", False)
    monkeypatch.setattr(acessos, "conta", lambda cid: CONTAS.get(cid))
    monkeypatch.setattr(acessos, "nome", lambda cid: (CONTAS.get(cid) or {}).get("nome", ""))
    monkeypatch.setattr(acessos, "verificar",
                        lambda e, s: next((c for c in CONTAS.values() if c["email"] == e and s == SENHA), None))
    monkeypatch.setattr(dth, "_usinas_disponiveis", lambda: list(USINAS))
    monkeypatch.setattr(dth, "_usinas_do_5080", lambda: list(USINAS))
    monkeypatch.setattr(dth, "_TENTATIVAS", acessos.Limite(tentativas=50, janela=900))

    def _como(email):
        c = dth.app.test_client()
        c.post("/login", data={"usuario": email, "senha": SENHA})
        return c
    return _como


def test_o_cliente_escreve_e_so_ele_edita_ou_exclui(entrar, banco):
    ana, bia, levi = entrar("ana@thopen.com.br"), entrar("bia@thopen.com.br"), entrar("levi@gridco.com.br")
    r = ana.post("/api/t/comentarios_extra", json={"usina": "Altair", "texto": "Limpeza dos módulos pedida"})
    assert r.status_code == 200, r.get_data(as_text=True)
    c = r.get_json()["comentarios"][0]
    assert (c["texto"], c["autor"], c["meu"]) == ("Limpeza dos módulos pedida", "Ana Souza", True)
    # o segundo comentário da mesma usina também entra (antes era um texto só, trocado)
    r = bia.post("/api/t/comentarios_extra", json={"usina": "Altair", "texto": "Visita marcada"})
    assert [x["autor"] for x in r.get_json()["comentarios"]] == ["Bia Lima", "Ana Souza"]
    assert [x["meu"] for x in r.get_json()["comentarios"]] == [True, False]
    # outra conta, nem a Grid, edita ou exclui o de quem escreveu
    for cli in (bia, levi):
        assert cli.post("/api/t/comentarios_extra/%s" % c["id"], json={"texto": "x"}).status_code == 403
        assert cli.post("/api/t/comentarios_extra/%s/apagar" % c["id"]).status_code == 403
    r = ana.post("/api/t/comentarios_extra/%s" % c["id"], json={"texto": "Limpeza feita em 10/12"})
    meu = next(x for x in r.get_json()["comentarios"] if x["id"] == c["id"])
    assert meu["texto"] == "Limpeza feita em 10/12" and meu["editado_em"]
    r = ana.post("/api/t/comentarios_extra/%s/apagar" % c["id"])
    assert [x["autor"] for x in r.get_json()["comentarios"]] == ["Bia Lima"]
    linhas = banco[(cx.LIVRO, cx.ABA)]
    assert [l["acao"] for l in linhas] == ["criou", "criou", "editou", "apagou"]           # o histórico fica
    assert "Limpeza" not in json.dumps(linhas, ensure_ascii=False)                          # o texto vai selado


def test_usina_fora_do_acesso_texto_vazio_e_comentario_que_nao_existe(entrar):
    ana, paula = entrar("ana@thopen.com.br"), entrar("paula@polaris.com")
    assert ana.post("/api/t/comentarios_extra", json={"usina": "Guaratinguetá V", "texto": "x"}).status_code == 403
    assert ana.post("/api/t/comentarios_extra", json={"usina": "Altair", "texto": "  "}).status_code == 400
    assert ana.post("/api/t/comentarios_extra", json={"usina": "Altair", "texto": "x" * 2001}).status_code == 400
    assert ana.post("/api/t/comentarios_extra/nao-existe", json={"texto": "x"}).status_code == 404
    c = ana.post("/api/t/comentarios_extra", json={"usina": "Altair", "texto": "x"}).get_json()["comentarios"][0]
    # de outra carteira, o comentário nem existe
    assert paula.post("/api/t/comentarios_extra/%s/apagar" % c["id"]).status_code == 404
    assert entrar("x@x").post("/api/t/comentarios_extra", json={"usina": "Altair", "texto": "x"}).status_code == 401


def test_com_a_chave_desligada_o_cliente_so_le(entrar, monkeypatch):
    monkeypatch.setitem(dth.LIBERADO_AO_CLIENTE, "comentarios_extra", False)
    ana, levi = entrar("ana@thopen.com.br"), entrar("levi@gridco.com.br")
    assert ana.post("/api/t/comentarios_extra", json={"usina": "Altair", "texto": "x"}).status_code == 403
    assert levi.post("/api/t/comentarios_extra", json={"usina": "Altair", "texto": "da Grid"}).status_code == 200


def test_o_json_de_antes_vai_ao_banco_na_primeira_leitura(entrar, banco, monkeypatch):
    with open(dth._COMENTARIOS_PATH, "w", encoding="utf-8") as f:
        json.dump({"Altair": "Comentário de antes"}, f, ensure_ascii=False)
    with dth.app.test_request_context("/"):
        v = dth._cx_lista("Altair")
    assert [(c["texto"], c["autor"]) for c in v] == [("Comentário de antes", "Grid Co.")]
    monkeypatch.setitem(dth._cx, "ts", 0.0)
    with dth.app.test_request_context("/"):
        dth._cx_lista("Altair")
    assert len(banco[(cx.LIVRO, cx.ABA)]) == 1                                              # uma vez só
    levi = entrar("levi@gridco.com.br")
    r = levi.post("/api/t/comentarios_extra/%s/apagar" % v[0]["id"])
    assert r.status_code == 200 and r.get_json()["comentarios"] == []


def test_a_tela_lista_e_nao_usa_mais_o_campo_unico():
    T = open(os.path.join(os.path.dirname(__file__), "..", "thopen", "templates", "dashboard_thopen.html"),
             encoding="utf-8").read()
    assert "/api/t/comentario_extra'" not in T and "comExtraView" not in T
    assert 'id="cxLista"' in T and "CX_ESCREVE=" in T and "_cxClique" in T
    assert ".cx-card.vazio{ display:none !important; }" in T                               # sem comentário, fora do PDF
