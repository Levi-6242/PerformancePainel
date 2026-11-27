# -*- coding: utf-8 -*-
"""O cadastro das usinas SÓ pelo Nexus (27/11/2026, Levi: "NÃO PODE EXISTIR ABA ANTIGA, TUDO TEM QUE SER NOVO E
INTERLIGAR"). Com a visão total do Nexus inteira, o `_equipamentos_df` sai dela e a aba Equipamentos nem é aberta; a
grafia que só a aba sabia (a Assis Skid 1 de espaço duplo, quatro nomes do Fracttal) vai fixa; sem a total, o de antes."""
import pytest

import app
import estrutura_nexus as EN


def _linha(chave, eq, **kw):
    x = {c: None for c in EN.CAB}
    x.update({"Usina": "Assis Chateaubriand", "Usina Supervisório": chave, "Equipamento": eq}, **kw)
    return x


TOTAL = ([_linha("Assis Chateaubriand Skid 1 (79)", f"Inversor 1.{m}", **{"Strings Ativas": 21,
                                                                          "Equipamento Supervisório": f"INVERSOR0{m}"})
          for m in range(1, 5)]
         + [_linha("Belo Jardim (588)", "Inversor 1.1", **{"Usina": "Belo Jardim",
                                                          "Usina Fractall": "Thopen - Belo Jardim 1 - PE"})])


@pytest.fixture
def so_nexus(monkeypatch):
    monkeypatch.setattr(app, "ESTRUTURA_NEXUS", True)
    monkeypatch.setattr(app, "ESTRUTURA_FONTE", "nexus")
    monkeypatch.setattr(EN, "TOTAL_MIN_LINHAS", 3)

    class _Leitor:
        linhas_ = [{"headers": list(EN.CAB), "values": [x.get(c) for c in EN.CAB]} for x in TOTAL]

        def linhas(self):
            return [dict(zip(r["headers"], r["values"])) for r in self.linhas_]
    monkeypatch.setattr(app, "_en_leitor_total", lambda: _Leitor())
    monkeypatch.setattr(app, "_aba_equipamentos_df", lambda: (_ for _ in ()).throw(AssertionError("abriu a aba")))
    return _Leitor


def test_com_a_visao_total_o_cadastro_e_so_o_nexus_e_a_aba_nem_abre(so_nexus):
    df = app._equipamentos_df(registrar=True)
    assert len(df) == 5 and app._EN_ESTADO["fonte"] == "nexus"
    assert set(df["Usina Supervisório"]) == {"Assis Chateaubriand  Skid 1 (79)", "Belo Jardim (588)"}   # a grafia da API
    assert set(df["Usina Fractall"].dropna()) == {"Thopen - Belo Jardim  1 - PE"}                       # e a do Fracttal
    assert "Observações" in df.columns and df["Observações"].isna().all()


def test_a_visao_total_curta_ou_desligada_volta_ao_caminho_de_antes(so_nexus, monkeypatch):
    lido = []
    monkeypatch.setattr(app, "_aba_equipamentos_df", lambda: lido.append(1) or app.pd.DataFrame(columns=list(EN.CAB)))
    monkeypatch.setattr(app, "_en_visao", lambda: [])
    monkeypatch.setattr(EN, "TOTAL_MIN_LINHAS", 1000)                  # 5 linhas: leitura ruim, vale a aba
    app._equipamentos_df(registrar=True)
    assert lido == [1] and app._EN_ESTADO["fonte"] == "aba"
    monkeypatch.setattr(EN, "TOTAL_MIN_LINHAS", 3)
    monkeypatch.setattr(app, "ESTRUTURA_FONTE", "aba")                 # a máquina que pediu o de antes
    app._equipamentos_df()
    assert lido == [1, 1]


def test_a_mudanca_da_visao_total_recarrega_o_cadastro(so_nexus):
    app._EN_ESTADO["carregada"] = EN.marca(app._en_total())
    assert not app._en_mudou()
    so_nexus.linhas_ = so_nexus.linhas_[:-1]
    assert app._en_mudou()
