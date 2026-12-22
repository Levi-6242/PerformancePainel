# -*- coding: utf-8 -*-
"""A CGC Energia separada da Thopen na Sala de controle (Levi, 22/12/2026).

"Na intranet, colocaram um cliente [CGC Energia]. Ele herdou algumas usinas da Thopen. E aí eu queria que você separasse isso
na sala de controle também, se já estiver no registro mestre."

As 9 usinas da Solar 39 mudaram de dono em 12/2026, mas o nome delas segue no BD_Thopen (pelo histórico) e os dados seguem
na mesma fonte, a API PV. Quem diz o dono é o Registro mestre do Nexus. O risco é a usina sumir da Sala: nenhum card nasce
fora de `_ENTRADA_GRUPOS`, então cliente sem card, ou Registro fora do ar, tem de deixar a usina na Thopen."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import app
import depara_fracttal as dpf
import sala_controle as S

DONO_REAL = app._dono_do_nome_thopen          # o conftest troca por "Thopen" em todo teste
TELAS = Path(__file__).resolve().parent.parent / "plataforma" / "templates"
SALA = (TELAS / "sala_controle.html").read_text(encoding="utf-8")
STRTRK = (TELAS / "strings_trackers.html").read_text(encoding="utf-8")

USINAS = [{"usina_id": 128, "nome": "Segredo", "cliente_id": 17, "excluido": ""},
          {"usina_id": 109, "nome": "Pharmas 3", "cliente_id": 17, "excluido": "não"},
          {"usina_id": 5, "nome": "Altair 1", "cliente_id": 1, "excluido": ""},
          {"usina_id": 6, "nome": "Usina do Outro", "cliente_id": 18, "excluido": ""},
          {"usina_id": 7, "nome": "Sem Dono", "cliente_id": "", "excluido": ""},
          {"usina_id": 8, "nome": "Dobrada", "cliente_id": 17, "excluido": ""}]
CLIENTES = [{"cliente_id": 1, "nome": "Thopen", "excluido": ""}, {"cliente_id": 17, "nome": "CGC", "excluido": ""},
            {"cliente_id": 18, "nome": "Cliente Sem Card", "excluido": ""}]
DE_PARA = [{"usina_id": 128, "sistema": "BD_Thopen · aba", "chave_externa": "Segredo"},
           {"usina_id": 109, "sistema": "BD_Thopen · Dados Gerais Usinas", "chave_externa": "Pharma III"},
           {"usina_id": 5, "sistema": "BD_Thopen · aba", "chave_externa": "Altair 1"},
           {"usina_id": 6, "sistema": "BD_Thopen · aba", "chave_externa": "Usina do Outro"},
           {"usina_id": 7, "sistema": "BD_Thopen · aba", "chave_externa": "Sem Dono"},
           {"usina_id": 8, "sistema": "BD_Thopen · aba", "chave_externa": "Dobrada"},
           {"usina_id": 5, "sistema": "BD_Thopen · aba", "chave_externa": "Dobrada"},
           {"usina_id": 128, "sistema": "Fracttal · Classificação 1", "chave_externa": "Altair 1"}]


class _Livro:
    def __init__(self, linhas):
        self.l = linhas

    def linhas(self, esperar=True):
        assert esperar is False, "a Sala não pode esperar o banco para dizer o cliente"
        return self.l, False, None


@pytest.fixture
def registro(monkeypatch):
    livros = {"usinas": USINAS, "clientes": CLIENTES, "de_para": DE_PARA}
    monkeypatch.setattr(app, "_dpf_livro", lambda nome: _Livro(livros[nome]))
    monkeypatch.setattr(app, "_DONO_BD_THOPEN", {"livros": None, "mapa": {}, "avisadas": set()})
    monkeypatch.setattr(app, "_dono_do_nome_thopen", DONO_REAL)
    monkeypatch.setattr(app, "_carteira_de", lambda u: "Copel" if u in {
        "Segredo", "Pharma III", "Altair 1", "Usina do Outro", "Sem Dono", "Dobrada", "Fora do Registro"} else None)
    return livros


# ── a regra pura ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_o_nome_do_bd_thopen_ganha_o_cliente_do_registro():
    m = dpf.cliente_por_nome_do_bd(USINAS, CLIENTES, DE_PARA)
    assert m == {"SEGREDO": "CGC", "PHARMA III": "CGC", "ALTAIR 1": "Thopen", "USINA DO OUTRO": "Cliente Sem Card"}


def test_usina_excluida_ou_cliente_excluido_nao_decide():
    us = [dict(USINAS[0], excluido="sim")]
    assert dpf.cliente_por_nome_do_bd(us, CLIENTES, DE_PARA) == {}
    cl = [dict(CLIENTES[1], excluido="sim")]
    assert dpf.cliente_por_nome_do_bd(USINAS[:1], cl, DE_PARA) == {}


# ── o dono na plataforma ─────────────────────────────────────────────────────────────────────────────────────────────
def test_dono_da_usina_que_mudou_e_a_cgc_e_o_resto_segue_thopen(registro):
    dono = app._dono_do_nome_thopen
    assert dono("Segredo", "API PV") == "CGC" and dono("Pharma III", "API PV") == "CGC"
    assert dono("Segredo") == "CGC"                                     # a linha de tracker não traz a fonte do card
    for u in ("Altair 1", "Sem Dono", "Dobrada", "Fora do Registro"):
        assert dono(u, "API PV") == "Thopen", u


def test_cliente_sem_card_nao_tira_a_usina_da_sala(registro, capsys):
    assert app._dono_do_nome_thopen("Usina do Outro", "API PV") == "Thopen"
    assert app._dono_do_nome_thopen("Usina do Outro", "API PV") == "Thopen"
    assert capsys.readouterr().out.count("não tem card") == 1           # fica no log, uma vez
    assert app._dono_do_nome_thopen("Segredo", "Thopen") == "Thopen"    # a CGC não tem card na fonte banco da Thopen


def test_registro_fora_do_ar_deixa_tudo_na_thopen(registro, monkeypatch):
    monkeypatch.setattr(app, "_dpf_livro", lambda nome: _Livro(None))
    assert app._dono_do_nome_thopen("Segredo", "API PV") == "Thopen"

    def _quebra(nome):
        raise OSError("banco fora")
    monkeypatch.setattr(app, "_dpf_livro", _quebra)
    assert app._dono_do_nome_thopen("Segredo", "API PV") == "Thopen"


def test_registro_relido_vale_sem_reiniciar(registro):
    assert app._dono_do_nome_thopen("Altair 1", "API PV") == "Thopen"
    registro["usinas"] = [dict(u, cliente_id=17) if u["usina_id"] == 5 else u for u in USINAS]
    assert app._dono_do_nome_thopen("Altair 1", "API PV") == "CGC"


# ── a Entrada do tempo real, que a Sala lê ───────────────────────────────────────────────────────────────────────────
@pytest.fixture
def entrada(registro, monkeypatch):
    linhas = [{"usina": "Segredo", "plant_id": 18749497, "status": "critico", "strings_faltando": 5, "fonte": "API PV",
               "partes": [{"plant_id": 18749497, "usina": "Segredo 1.3", "status": "critico", "strings_faltando": 5},
                          {"plant_id": 18749498, "usina": "Segredo 1.4", "status": "ok", "strings_faltando": 0}]},
              {"usina": "Pharma III", "plant_id": 18751504, "status": "ok", "strings_faltando": 0, "fonte": "API PV"},
              {"usina": "Altair 1", "plant_id": 1, "status": "ok", "strings_faltando": 0, "fonte": "API PV"}]
    monkeypatch.setattr(app, "_macro_cache", {"ts": 0.0, "warming": False, "data": {"usinas": linhas}})
    monkeypatch.setattr(app, "_portfolio_rollup", lambda: [dict(x) for x in linhas])
    monkeypatch.setattr(app, "_ENTRADA_TR_VIVO", {"ts": 0.0, "epoch": None, "data": None})
    monkeypatch.setattr(app, "_ENTRADA_TR_CACHE", {"ts": 0.0, "data": None, "building": False})
    monkeypatch.setattr(app, "_etm_prob_cache", {"ts": 0.0, "data": {"itens": [], "mes": "12/2026"}})
    monkeypatch.setattr(app, "_ENTRADA_TRK_PRAZO_S", 3)
    monkeypatch.setattr(app, "_ENTRADA_TRK_TARDIO", {})
    monkeypatch.setattr(app, "_CAMPO_PARADOS", {"data": None, "por_fonte": {}})
    monkeypatch.setattr(app, "_entrada_trk_ultimo_gravar", lambda saida: None)
    monkeypatch.setattr(app._sg, "configurado", lambda: False)
    monkeypatch.setattr(app, "_load_state", lambda: {"tracking": {"pv:18749497": 2}})
    for f in ("_sunop_parados_rows", "_pg_parados_rows", "_owen_parados_rows"):
        monkeypatch.setattr(app, f, lambda *a, **k: [])
    monkeypatch.setattr(app, "_pv_parados_rows", lambda *a, **k: [
        {"usina": "Segredo", "plant_id": 18749497, "tracker": 7}, {"usina": "Altair 1", "plant_id": 1, "tracker": 3}])
    return app._entrada_tempo_real_build()


def _card(d, fid):
    return [g for g in d["grupos"] if g["fonte_id"] == fid][0]


def test_a_cgc_tem_o_card_dela_e_a_thopen_fica_sem_as_usinas(entrada):
    cgc, tho = _card(entrada, "cgc"), _card(entrada, "thopen-pv")
    assert (cgc["cliente"], cgc["fonte"]) == ("CGC", "API PV")
    assert sorted(u["usina"] for u in cgc["usinas"]) == ["Pharma III", "Segredo"]
    assert [u["usina"] for u in tho["usinas"]] == ["Altair 1"]
    assert (cgc["trk_parados"], tho["trk_parados"]) == (1, 1) and cgc["trk_fonte_ok"] is True
    seg = [u for u in cgc["usinas"] if u["usina"] == "Segredo"][0]
    assert seg["strings_acomp"] == 2 and seg["strings_nao_rec"] == 3    # o acompanhamento "pv:<id>" segue valendo
    assert [p["strings_acomp"] for p in seg["partes"]] == [2, 0]


def test_a_leitura_ao_vivo_mantem_a_separacao(entrada):
    d = app._entrada_tr_strings_ao_vivo(entrada, 1.0)
    assert sorted(u["usina"] for u in _card(d, "cgc")["usinas"]) == ["Pharma III", "Segredo"]
    assert [u["usina"] for u in _card(d, "thopen-pv")["usinas"]] == ["Altair 1"]
    assert _card(d, "cgc")["strings_nao_rec"] == 3


def test_a_troca_de_cliente_depois_da_montagem_nao_poe_a_usina_em_dois_cards(entrada, registro, monkeypatch):
    """Visto em produção na subida (22/12/2026, 12:17): a montagem saiu com o Registro velho e a leitura ao vivo com o
    novo, e as 9 da CGC apareceram na Thopen (73) E na CGC (9), contadas duas vezes, até a montagem seguinte."""
    novos = registro["usinas"]
    registro["usinas"] = [dict(u, cliente_id=1) for u in USINAS]        # a montagem: tudo ainda da Thopen
    velha = app._entrada_tempo_real_build()
    assert len(_card(velha, "thopen-pv")["usinas"]) == 3 and _card(velha, "cgc")["usinas"] == []
    cache = {"ts": app.time.time(), "data": velha, "building": False}
    monkeypatch.setattr(app, "_ENTRADA_TR_CACHE", cache)
    registro["usinas"] = novos                                          # o Registro relido: a CGC
    d = app._entrada_tr_strings_ao_vivo(velha, 1.0)
    nomes = [u["usina"] for g in d["grupos"] for u in g["usinas"]]
    assert sorted(nomes) == ["Altair 1", "Pharma III", "Segredo"]       # cada uma uma vez só, com a leitura de agora
    assert _card(d, "thopen-pv")["strings_nao_rec"] == 3 and _card(d, "thopen-pv")["trk_parados"] == 2
    assert cache["refazer"] is True                                     # e os cards são refeitos já, não em 30 min
    # uma vez por troca: a mesma divergência não pede outra montagem
    cache["refazer"] = False
    app._ENTRADA_TR_VIVO["ts"] = 0.0
    app._entrada_tr_strings_ao_vivo(velha, 1.0)
    assert cache["refazer"] is False


def test_refazer_monta_os_cards_antes_de_vencer(entrada, monkeypatch):
    cache = {"ts": app.time.time(), "data": {"grupos": []}, "building": False}
    monkeypatch.setattr(app, "_ENTRADA_TR_CACHE", cache)
    monkeypatch.setattr(app._ln, "pedido_do_nexus", lambda: False)
    monkeypatch.setattr(app, "_entrada_tempo_real_build", lambda: {"grupos": ["nova"]})
    assert app._entrada_tr_disparar() is False                          # ainda vale
    cache["refazer"] = True
    assert app._entrada_tr_disparar() is True
    for _ in range(100):
        if not cache["building"]:
            break
        app.time.sleep(0.02)
    assert cache["data"] == {"grupos": ["nova"]} and cache["refazer"] is False


def test_a_ronda_do_app_segue_com_os_trackers_da_cgc(entrada):
    us = {u["usina"]: u for u in app._CAMPO_PARADOS["data"]["usinas"]}
    assert us["Segredo"]["n_parados"] == 1 and us["Segredo"]["falhou"] is False
    assert us["Pharma III"]["n_parados"] == 0 and us["Pharma III"]["falhou"] is False


def test_o_aviso_da_fonte_escreve_cgc_energia():
    ent = {"grupos": [{"cliente": "CGC", "fonte": "API PV", "fonte_id": "cgc", "usinas": [
        {"usina": "Sarandi", "plant_id": 9, "fora_da_fonte": True}]}]}
    assert S.fora_da_fonte_da_entrada(ent)[0] == {"cgc|9": {"usina": "Sarandi", "fonte": "CGC Energia · API PV"}}


# ── as telas ─────────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("tpl", [SALA, STRTRK], ids=["sala", "strings_trackers"])
def test_todo_card_do_servidor_tem_nome_rota_e_chave_na_tela(tpl):
    for const, esperado in (("NOME", None), ("SKEY", None), ("VKEY", app._ENTRADA_VKEY)):
        bloco = re.search(r"const %s = \{(.*?)\};" % const, tpl, re.S).group(1)
        mapa = dict(re.findall(r'"([^"]+)":\s*"([^"]+)"', bloco))
        for _c, _f, fid in app._ENTRADA_GRUPOS:
            assert fid in mapa, f"{const} sem o card {fid}: a tela esconde as usinas dele"
            if esperado:
                assert mapa[fid] == esperado[fid], fid
    assert '"cgc":"CGC Energia · API PV"' in tpl


def test_a_falha_do_mes_cai_no_card_da_cgc_mesmo_escrita_como_thopen():
    """O pacote de falhas do mês escreve o cliente pela Info Geral, que ainda diz Thopen: o card sai de quem tem a usina."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    cli = re.search(r"const CLI = \{.*?\};", SALA).group(0)
    i = SALA.index("  const dono = {}, db = new Set();")
    regra = SALA[i:SALA.index("\n", SALA.index("const grupo = r =>", i))]
    js = (cli + "const grupos = [{id:'thopen-pv',usinas:[{u:'Altair 1'}]},{id:'thopen-db',usinas:[{u:'Ipixuna 1'}]},{id:'cgc',usinas:[{u:'Segredo'}]}];"
          + regra + ";process.stdout.write(JSON.stringify([['Segredo','Thopen','pv'],['Segredo','CGC','pv'],['Segredo','CGC Energia','pv'],"
          "['Altair 1','Thopen','pv'],['Ipixuna 1','Thopen','pg'],['Que Saiu','Thopen','pv']].map(([u,c,f]) => grupo({usina:u,cliente:c,fonte:f}))));")
    p = subprocess.run([node, "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0, p.stderr
    assert json.loads(p.stdout) == ["cgc", "cgc", "cgc", "thopen-pv", "thopen-db", "thopen-pv"]
