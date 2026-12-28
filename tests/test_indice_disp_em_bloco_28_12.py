# -*- coding: utf-8 -*-
"""O índice da disponibilidade fica num bloco por mês na memória do worker (28/12/2026).

Na medida das 07:36 ele ocupava 18 MB e prendia 102: ~80 mil objetos pequenos (no arquivo do PC), refeitos a cada 30 min, cada
um segurando a página de 4 KB em que caiu. O que muda é só como fica guardado: quem lê recebe os mesmos valores do arquivo do worker."""
import gc
import json
import os

import pytest

import app
import compacto


def _os(n, mes, **k):
    return dict({"folio": n, "aberta": True, "tipos": ["Religamento"], "ini": f"{mes}-10T10:00:00", "desc": "Religamento",
                 "excl": None, "kwh": 1.5, "usinas": ["Alfa"],
                 "escopo": [{"nivel": "usina", "usina": "Alfa", "rotulo": "Usina inteira", "kwp": 1200.0}]}, **k)


def _indice(oss=None):
    meses = {}
    for mes in ("2026-11", "2026-12"):
        meses[mes] = {"periodo": {"ini": f"{mes}-01", "fim": f"{mes}-28", "dias": 28},
                      "usinas": [{"usina": f"Usina {i}", "cliente": "TesteCo", "pot_kwp": 100.0 + i} for i in range(40)],
                      "diario": {f"Usina {i}": {str(d): 99.5 - d for d in range(28)} for i in range(40)},
                      "oss": [_os(100 + i, mes, escopo=[], aberta=False) for i in range(60)]}
    meses["2026-12"]["oss"] += oss if oss is not None else [_os(900, "2026-12")]
    return {"ts": 1784000000.0, "meses": meses, "varredura": {"linhas": 17499}, "cos": {"ok": True, "erro": ""},
            "comunicacao": {str(i): "parada" for i in range(300)},
            "os_string": [{"os": 700 + i, "usina": "Alfa", "strings": [1, 2]} for i in range(50)], "os_tracker": []}


@pytest.fixture
def publicar(tmp_path, monkeypatch):
    """O arquivo que o worker grava. Devolve publicar(índice), com a hora de gravação sempre mais nova."""
    arq, vez = tmp_path / "frac_disp_index.json", [1_784_000_000]
    monkeypatch.setattr(app, "_FRAC_DISP_FILE", str(arq))
    monkeypatch.setattr(app, "_frac_disp_mem", {"mtime": 0.0, "dados": {}})
    monkeypatch.setattr(app, "_religamentos_memo", {"meses": None, "out": {}}, raising=False)
    monkeypatch.setattr(app, "_macro_usina_nome", lambda nome: nome)

    def _publicar(d):
        arq.write_text(d if isinstance(d, str) else json.dumps(d, ensure_ascii=False), encoding="utf-8")
        vez[0] += 60
        os.utime(arq, (vez[0], vez[0]))
    return _publicar


def _soltos(raiz):
    """Quantos objetos vivos dá para alcançar a partir de `raiz` (os que seguram página)."""
    vistos, fila = set(), [raiz]
    while fila:
        o = fila.pop()
        if id(o) in vistos or isinstance(o, type) or type(o).__name__ in ("module", "function"):
            continue
        vistos.add(id(o))
        fila.extend(gc.get_referents(o))
    return len(vistos)


def test_quem_le_recebe_os_mesmos_valores_do_arquivo(publicar):
    d = _indice()
    publicar(d)
    lido = app._frac_disp_dados()
    assert sorted(lido) == sorted(d) and sorted(lido["meses"]) == ["2026-11", "2026-12"] and max(lido["meses"]) == "2026-12"
    assert {m: v for m, v in lido.get("meses").items()} == d["meses"]
    assert {k: lido.get(k) for k in d if k != "meses"} == {k: v for k, v in d.items() if k != "meses"}
    assert lido.get("nada") is None and lido["meses"].get("2026-10") is None and "2026-10" not in lido["meses"]


def test_o_indice_guardado_nao_deixa_o_mes_espalhado_na_memoria(publicar):
    d = _indice()
    publicar(d)
    app._frac_disp_dados()
    um_mes = _soltos(d["meses"]["2026-12"])
    assert um_mes > 1500, "o caso de prova tem de ser grande"
    assert _soltos(app._frac_disp_mem) < um_mes / 2, "os meses seguem objeto por objeto na memória"


def test_as_outras_listas_do_indice_tambem_ficam_num_bloco(publicar):
    """A de OS de string cresce com o ano: 2 mil a mais não podem virar 2 mil objetos vivos."""
    vivos = []
    for n in (1, 2000):
        publicar(dict(_indice(), os_string=[{"os": 700 + i, "usina": "Alfa"} for i in range(n)]))
        assert len(app._frac_disp_dados()["os_string"]) == n
        vivos.append(_soltos(app._frac_disp_mem))
    assert vivos[1] - vivos[0] < 100, vivos


def test_mexer_no_que_foi_lido_nao_estraga_o_guardado(publicar):
    d = _indice()
    publicar(d)
    app._frac_disp_dados()["meses"]["2026-12"]["oss"].clear()
    assert app._frac_disp_dados()["meses"]["2026-12"] == d["meses"]["2026-12"]


def test_a_decisao_de_comunicacao_e_lida_sem_abrir_bloco(publicar, monkeypatch):
    """A cascata e o relatório semanal a perguntam OS por OS, num laço."""
    publicar(_indice())
    app._frac_disp_dados()
    abertos = []
    monkeypatch.setattr(compacto.pickle, "loads", lambda b: abertos.append(b))
    assert app._frac_disp_dados().get("comunicacao")["7"] == "parada" and abertos == []


def test_a_tabela_nao_abre_os_meses_a_cada_pedido(publicar, monkeypatch):
    """`_religamentos_abertos_usina` roda a cada tabela servida e a cada tempo real."""
    publicar(_indice())
    alfa = app._nrm("Alfa")
    assert app._religamentos_abertos_usina()[alfa]["folio"] == 900
    abertos, real = [], compacto.pickle.loads
    monkeypatch.setattr(compacto.pickle, "loads", lambda b: abertos.append(1) or real(b))
    assert app._religamentos_abertos_usina()[alfa]["folio"] == 900 and abertos == []
    publicar(_indice([_os(900, "2026-12", aberta=False)]))          # a OS fechou: o índice novo tem de valer na hora
    assert app._religamentos_abertos_usina() == {} and abertos


def test_arquivo_ruim_ou_ausente(publicar):
    assert app._frac_disp_dados() == {} and app._religamentos_abertos_usina() == {}
    publicar(_indice())
    antes = app._frac_disp_dados()
    publicar("{cortado no meio")
    assert app._frac_disp_dados() is antes, "a leitura ruim não apaga a boa"
