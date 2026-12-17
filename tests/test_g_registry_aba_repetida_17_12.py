# -*- coding: utf-8 -*-
"""Uma usina, uma aba no Gerencial (17/12/2026).

Levi: "na análise das usinas, os dias são duplicados. Eu acabei de abrir aqui na IRAMAIA 2, tem 2 dias 1 para dezembro".
O `/api/g/diario` da Apolo devolvia 62 pontos para 31 dias: duas abas do BD_Performance do servidor casavam com a Iramaia II,
o `_g_registry` punha a usina DUAS vezes no cliente e o `_g_build` lia a mesma aba duas vezes. Fica uma aba (a do nome
exato do cadastro), e a sobra vai ao log e ao /api/admin/bases.
"""
import app


class _Livro:
    def __init__(self, abas):
        self.sheetnames = abas

    def close(self):
        pass


def _registro(monkeypatch, tmp_path, abas):
    arq = tmp_path / "BD_Performance.xlsx"
    arq.write_bytes(b"x")
    monkeypatch.setattr(app, "_bd_perf_path", lambda: str(arq))
    monkeypatch.setattr(app, "_bd_readable", lambda *a, **k: str(arq))
    monkeypatch.setattr(app, "INFO_GERAL", {
        "iramaiaii": {"usina": "Iramaia II", "cliente": "Apolo"},
        "gravataii": {"usina": "Gravatá II", "cliente": "Apolo"},
    })
    monkeypatch.setattr(app, "USINA_DISPLAY", {})
    monkeypatch.setattr(app, "_g_reg_cache", {})
    monkeypatch.setattr(app, "_g_reg_repetidas", {})
    import openpyxl
    monkeypatch.setattr(openpyxl, "load_workbook", lambda *a, **k: _Livro(abas))
    return app._g_registry()


def test_duas_abas_da_mesma_usina_entram_uma_vez(monkeypatch, tmp_path):
    usinas, clientes = _registro(monkeypatch, tmp_path, ["Iramaia II", "Gravatá II", "Iramaia II (cópia)"])
    assert clientes == {"Apolo": ["Gravatá II", "Iramaia II"]}                  # antes: Iramaia II duas vezes
    assert usinas["Iramaia II"]["sheet"] == "Iramaia II"                         # a do nome exato, não a cópia
    assert app._g_reg_repetidas == {"Iramaia II": {"abas": ["Iramaia II", "Iramaia II (cópia)"], "lida": "Iramaia II"}}


def test_a_aba_de_nome_exato_vale_mesmo_vindo_depois(monkeypatch, tmp_path):
    usinas, clientes = _registro(monkeypatch, tmp_path, ["Iramaia II antiga", "Iramaia II"])
    assert clientes["Apolo"] == ["Iramaia II"] and usinas["Iramaia II"]["sheet"] == "Iramaia II"


def test_sem_aba_repetida_nada_muda(monkeypatch, tmp_path):
    usinas, clientes = _registro(monkeypatch, tmp_path, ["Iramaia II", "Gravatá II"])
    assert clientes == {"Apolo": ["Gravatá II", "Iramaia II"]} and app._g_reg_repetidas == {}


def test_o_estado_das_bases_mostra_a_aba_repetida():
    src = open(app.__file__, encoding="utf-8-sig").read()
    rota = src[src.index("def api_admin_bases():"):src.index("# ── Fontes do tempo real: a tela de administração")]
    assert '"abas_repetidas": dict(_g_reg_repetidas)' in rota


def test_a_analise_nao_repete_o_dia():
    src = open(app.__file__, encoding="utf-8-sig").read()
    corpo = src[src.index("def _au_diagnostico("):src.index("ocorr = _au.ocorrencias_usina(disp, nome, agora.date())")]
    assert 'if int(p["dia"]) in vistos:' in corpo
