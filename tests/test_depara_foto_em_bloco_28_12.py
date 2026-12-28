# -*- coding: utf-8 -*-
"""A dimensão de equipamento do Fracttal num bloco só, e só os códigos dela para o uso do dia todo (28/12/2026).

O `_DPF` do worker (os leitores do Modo de-para; não é o livro das falhas) ocupava 59 MB e prendia de 19 a 70: as 49 mil
linhas da dimensão soltas (395 mil objetos) e, em dobro, a árvore inteira feita delas (`Foto`, mais 215 mil), montada só para
traduzir o código dos trackers. O que se prova aqui, com os leitores de verdade e o banco dublado: quem lê recebe o mesmo de
antes, as linhas ficam num bloco (também as que vêm da cópia em disco) e o `_nexus_codigos` não monta mais a árvore."""
import gc
import json
import re

import app
import cobertura
import depara_fracttal as dpf
import pytest

FOTO = dpf.Foto                                              # a de verdade: há teste que troca a do módulo


def _ativo(eid, codigo, familia="TRKR", pai=None, atual=None):
    return [eid, codigo, f"Cliente - Ativo {eid}", 1, familia, pai, 1, "2026-09-22", atual]           # na ordem de CAB_EQUIP


def _dimensao():
    """Usinas inventadas. Na AAA100 o PCM trocou o código dos 40 trackers: cada um tem a linha do antigo e a do de hoje."""
    linhas = [_ativo(1, "CLIA-AAA100", "USINA"), _ativo(2, "CLIB-AAA100", "USINA"),       # a mesma base em dois clientes
              _ativo(3, " clia-bbb200", "USINA"), _ativo(4, "CCC300", "USINA"),           # caixa e espaço; sem cliente
              _ativo(5, "VELHO-DDD400", "USINA", atual=6), _ativo(6, "CLIC-DDD400", "USINA"),       # a usina também troca
              _ativo(7, "CLIA-BBB200-ETKR9.1", pai=3, atual=999), _ativo(8, "CLIA-BBB200-ETKR9.2", pai=3, atual=8),
              _ativo(None, "CLIZ-ZZZ900", "USINA"), _ativo(9, None, "USINA"),             # sem id e sem código: não contam
              _ativo(10, "CLIA-AAA100-CABN1", "CABN", pai=1), _ativo(11, "CLIA-AAA100-INVR1.1", "INVR", pai=10)]
    for n in range(1, 41):
        linhas += [_ativo(1000 + n, f"AAA100-ETKR1.{n}", pai=1, atual=2000 + n),
                   _ativo(2000 + n, f"CLIA-AAA100-ETKR1.{n}", pai=1)]
    return linhas


ANTIGOS = {"VELHO-DDD400": "CLIC-DDD400", **{f"AAA100-ETKR1.{n}": f"CLIA-AAA100-ETKR1.{n}" for n in range(1, 41)}}
PREFIXOS = {"AAA100": ["CLIA", "CLIB"], "BBB200": ["CLIA"], "DDD400": ["CLIC"]}


class _Resposta:
    def __init__(self, dado):
        self._d = dado

    def raise_for_status(self):
        pass

    def json(self):
        return json.loads(json.dumps(self._d))               # objetos novos a cada leitura, como os da rede


class _Banco:
    """A API do banco dublada: a lista das abas e as linhas em páginas, no formato da de verdade."""

    def __init__(self):
        self.linhas, self.fora = {dpf.ABA_EQUIP: _dimensao(), dpf.ABA_USINAS: []}, False

    def get(self, url, params=None, **_k):
        if self.fora:
            raise ConnectionError("banco fora")
        abas = [(dpf.LIVRO_EQUIP, dpf.ABA_EQUIP, dpf.CAB_EQUIP), (dpf.LIVRO_CADASTRO, dpf.ABA_USINAS, dpf.CAB_USINAS)]
        if url.endswith("/api/sheets"):
            return _Resposta([{"id": i, "workbook_key": livro, "sheet_name": aba} for i, (livro, aba, _c) in enumerate(abas)])
        _livro, aba, cab = abas[int(url.split("/")[-2])]
        de = params["offset"]
        return _Resposta({"rows": [{"headers": list(cab), "values": x} for x in self.linhas[aba][de:de + params["limit"]]]})


@pytest.fixture
def banco(monkeypatch, tmp_path):
    """Os leitores de verdade do app, com o banco dublado e a cópia em disco na pasta do teste."""
    b = _Banco()
    for nome in ("FOTO", "REGISTRO", "CLIENTES", "DE_PARA"):
        monkeypatch.setattr(app, f"_DPF_{nome}_PATH", str(tmp_path / f"{nome}.json"))
    monkeypatch.setattr(app, "_NEXUS_COD", {"ts": 0.0, "prefixos": {}, "por_nome": {}, "antigos": {}})
    _reinicia(monkeypatch, b)
    return b


def _reinicia(monkeypatch, b):
    """O processo que acabou de subir: nada na memória, só a cópia em disco (quando já houve leitura)."""
    monkeypatch.setattr(app, "_DPF", {"leitores": {}, "foto": (None, None), "codigos": (None, None), "busca": {}})
    for nome in ("foto", "usinas"):
        app._dpf_livro(nome).leitor._sessao = b


def _nexus_codigos(monkeypatch):
    """O de verdade, como no servidor: dentro do pytest ele só devolve o que o teste puser."""
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    app._NEXUS_COD["ts"] = 0.0
    return app._nexus_codigos()


def _pedacos(guardado):
    """Quantos objetos ficam na memória por trás do que se guardou: é o pedaço solto que segura a página de 4 KB."""
    vistos, pilha = set(), [guardado]
    while pilha:
        o = pilha.pop()
        if id(o) not in vistos and not isinstance(o, type):
            vistos.add(id(o))
            pilha += gc.get_referents(o)
    return len(vistos)


def test_as_linhas_ficam_num_bloco_e_se_leem_iguais(banco):
    linhas, _carregando, lido = app._dpf_livro("foto").linhas()
    assert len(linhas) == len(_dimensao()) and lido
    assert [list(x) for x in linhas] == _dimensao() == [list(x) for x in linhas]          # cada `for` começa do zero
    assert _pedacos(linhas) < 10                              # soltas são 593, só nesta dimensão de 92 linhas
    with open(app._DPF_FOTO_PATH, encoding="utf-8") as f:     # a cópia em disco não muda de formato
        assert json.load(f)["linhas"] == _dimensao()


def test_a_copia_em_disco_tambem_vira_bloco_e_vale_com_o_banco_fora(banco, monkeypatch):
    app._dpf_livro("foto").linhas()
    banco.fora = True
    _reinicia(monkeypatch, banco)
    linhas, _carregando, lido = app._dpf_livro("foto").linhas()
    assert [list(x) for x in linhas] == _dimensao() and lido and _pedacos(linhas) < 10


def test_o_leitor_do_banco_so_guarda_em_bloco_quando_se_pede(banco):
    def ler(**k):
        return cobertura.Decisoes("http://banco", "", app._DPF_FOTO_PATH, sessao=banco, livro=dpf.LIVRO_EQUIP,
                                  aba=dpf.ABA_EQUIP, cab=dpf.CAB_EQUIP, **k).linhas()
    for fora in (False, True):                                # do banco; e, com ele fora, da cópia em disco
        banco.fora = fora
        solto, bloco = ler(), ler(em_bloco=True)
        assert type(solto) is list and solto == list(bloco) == _dimensao()
        assert _pedacos(solto) > 400 and _pedacos(bloco) < 10


def test_o_codigo_de_hoje_sai_sem_montar_a_arvore(banco, monkeypatch):
    montou = []
    monkeypatch.setattr(dpf, "Foto", lambda linhas: montou.append(len(linhas)) or FOTO(linhas))
    c = _nexus_codigos(monkeypatch)
    assert c["antigos"] == ANTIGOS and c["prefixos"] == PREFIXOS
    assert app._frac_cod_de_hoje("AAA100-ETKR1.7") == "CLIA-AAA100-ETKR1.7"
    assert app._frac_cod_de_hoje("CLIA-AAA100-ETKR1.7") == "CLIA-AAA100-ETKR1.7"
    assert app._prefixo_unico_nexus("BBB200") == "CLIA" and app._prefixo_unico_nexus("AAA100") is None
    assert montou == []                                      # a árvore é só do Modo de-para


def test_os_codigos_sao_os_da_arvore():
    foto, antes = FOTO(_dimensao()), {}
    for cod in foto.por_codigo:                              # a conta do `_nexus_codigos` até 28/12/2026
        m = re.fullmatch(r"([A-Z0-9]+)-([A-Z]{3}\d{3})", cod)
        if m and m.group(1) not in antes.setdefault(m.group(2), []):
            antes[m.group(2)].append(m.group(1))
    assert foto.antigos == ANTIGOS and antes == PREFIXOS
    assert dpf.codigos(_dimensao()) == {"antigos": ANTIGOS, "prefixos": PREFIXOS}
    assert dpf.codigos(None) == dpf.codigos([]) == {"antigos": {}, "prefixos": {}}


def test_uma_conta_por_leitura_e_a_leitura_nova_refaz(banco, monkeypatch):
    antes = _nexus_codigos(monkeypatch)["antigos"]
    assert _nexus_codigos(monkeypatch)["antigos"] is antes    # de minuto em minuto, a mesma conta
    banco.linhas[dpf.ABA_EQUIP] += [_ativo(3001, "BBB200-ETKR1.1", atual=3002), _ativo(3002, "CLIA-BBB200-ETKR1.1")]
    livro = app._dpf_livro("foto")
    livro.leitor._lido = 0.0                                  # passaram as 3 h: a leitura nova vai em fundo
    _nexus_codigos(monkeypatch)
    livro._t.join(10)
    assert _nexus_codigos(monkeypatch)["antigos"] == {**ANTIGOS, "BBB200-ETKR1.1": "CLIA-BBB200-ETKR1.1"}


def test_o_banco_fora_no_boot_fica_com_os_codigos_que_ja_tinha(banco, monkeypatch):
    banco.fora = True
    app._NEXUS_COD["antigos"] = {"X": "Y"}
    c = _nexus_codigos(monkeypatch)
    assert c["antigos"] == {"X": "Y"} and c["prefixos"] == {}


def test_o_modo_depara_segue_com_a_mesma_arvore(banco):
    foto, _carregando, lido = app._dpf_foto()
    certa = FOTO(_dimensao())
    assert lido and app._dpf_foto()[0] is foto                # montada uma vez por leitura
    assert foto.usinas() == certa.usinas() and [u["codigo"] for u in certa.usinas()]
    for u in certa.usinas():
        assert foto.arvore(u["codigo"]) == certa.arvore(u["codigo"])
    assert foto.antigos == ANTIGOS and foto.achar("BBB200") == certa.achar("BBB200") == "CLIA-BBB200"
