# -*- coding: utf-8 -*-
"""O chamado de cada tracker parado no /api/campo/parados, para o App de Campo (09/12/2026).

Levi, depois do feed de Ocorrências da Sala: "se a performance linkou aquele chamado, aquele tracker do supervisório,
quando chegar no app de campo, já vai aparecer que tem chamado aberto [...] não vai ter a opção dele ficar mexendo [...]
bora fazer essa ponte aí, para não ser só uma visualização vazia". Cada tracker leva o chamado que a Sala pinta de azul
(a regra da aba Trackers: o código do de-para e a ligação à mão); sem o livro de chamados, a chave não vai (nunca "sem
chamado" no lugar de "não li").
"""
import time
from datetime import datetime

import pytest

import app
import diag_tratamento as dt
import sala_chamados as sc

CHAVE = "chave-de-teste-campo"


def _ch(os_, code, sit="aberto", ab=20261201):
    return {"os": os_, "codigo_ativo": code, "site_fracttal": "Thopen - Ipixuna 2 - PA", "componente": "Estrutura Trackers",
            "situacao": sit, "data_id_abertura": ab, "fabricante": "STI", "status": "Aguardando retorno do Fabricante"}


class _Livro:
    def __init__(self, linhas):
        self._l = linhas

    def linhas(self):
        if self._l is None:
            return None, False, None
        return self._l, False, "2026-12-09T00:30:00"


@pytest.fixture
def campo(monkeypatch, tmp_path):
    import pandas as pd
    monkeypatch.setattr(app, "_macro_cache", {"ts": 0.0, "data": {"usinas": [
        {"usina": "Ipixuna 2", "plant_id": 33, "status": "ok", "strings_faltando": 0,
         "cliente": "Thopen", "fonte": "Thopen", "ultima_leitura": "2026-12-09T09:45"},
        {"usina": "CPP100", "plant_id": "cpp", "status": "ok", "strings_faltando": 0,
         "cliente": "Athon", "fonte": "Athon", "ultima_leitura": "2026-12-09T09:50"},
    ]}, "warming": False})
    monkeypatch.setattr(app, "_etm_prob_cache", {"ts": 0.0, "data": {"itens": [], "mes": "12/2026"}})
    monkeypatch.setattr(app, "_trk_geo_annotate", lambda rows: rows)
    monkeypatch.setattr(app, "_ENTRADA_TRK_PRAZO_S", 1)
    monkeypatch.setattr(app._sg, "configurado", lambda: False)
    monkeypatch.setattr(app, "_entrada_trk_ultimo_gravar", lambda grupos: None)
    monkeypatch.setattr(app, "_entrada_trk_anterior", lambda ant, c, f: None)
    monkeypatch.setattr(app, "_CAMPO_PARADOS", {"data": None, "por_fonte": {}})
    monkeypatch.setattr(app, "_CAMPO_FRACTTAL", {"ts": 0.0, "mapa": {}})
    monkeypatch.setattr(app, "_equipamentos_df", lambda: pd.DataFrame(columns=["Usina", "Usina Supervisório", "Usina Fractall"]))
    monkeypatch.setattr(app, "_pv_parados_rows", lambda *a, **k: [])
    monkeypatch.setattr(app, "_owen_parados_rows", lambda *a, **k: [])
    monkeypatch.setattr(app, "_sunop_parados_rows", lambda inst=None, *a, **k: [])
    monkeypatch.setattr(app, "_pg_parados_rows", lambda *a, **k: [
        {"plant_id": 33, "usina": "Ipixuna 2", "tracker": "TRK-12", "atual": 3.0, "alvo": 41.0, "disparidade": 38.0,
         "sem_comunicacao": False, "parado_desde": "2026-12-08T10:00:00", "inversor": "1.3"},
        {"plant_id": 33, "usina": "Ipixuna 2", "tracker": "TRK-2", "atual": None, "alvo": 41.0,
         "sem_comunicacao": True, "parado_desde": "2026-12-09T07:10:00", "inversor": ""},
        {"plant_id": 33, "usina": "Ipixuna 2", "tracker": "TRK-7", "atual": 1.0, "alvo": 41.0, "disparidade": 40.0,
         "sem_comunicacao": False, "parado_desde": "2026-12-09T08:00:00", "inversor": "2.1"}])
    # o de-para da Ipixuna 2 (fonte "pg" = a Thopen do tempo real): o TRK-12 casa com o ETKR1.12
    dp = {"usinas": ["Ipixuna 2"], "usina_fracttal": "Thopen - Ipixuna 2 - PA",
          "trackers": [{"num": 12, "tracker": "TRK-12", "code": "IPX200-ETKR1.12", "situacao": "casado", "usina": "Ipixuna 2"},
                       {"num": 7, "tracker": "TRK-7", "code": "IPX200-ETKR1.7", "situacao": "casado", "usina": "Ipixuna 2"}]}
    monkeypatch.setattr(app, "_trk_depara_usina", lambda f, n: dp if f == "pg" else None)
    monkeypatch.setattr(app, "_falhas_trk_nome_cadastro", lambda pid: None)
    monkeypatch.setattr(app, "_trk_depara_carregar", lambda: {"por_usina": {("pg", "ipixuna 2"): dp}})
    monkeypatch.setattr(app, "_frac_fractall_map", lambda: {})
    monkeypatch.setattr(app, "_SALA_CHAMADOS_TRK", sc.Ligacoes(str(tmp_path / "lig.json")))
    monkeypatch.setattr(app, "CAMPO_API_KEY", CHAVE)
    monkeypatch.setattr(app, "_entrada_tr_disparar", lambda forcar=False: False)
    monkeypatch.setitem(app._CAMPO_CH, "chave", None)
    livro = _Livro([[c.get(k) for k in dt.CAB_CHAMADO] for c in (
        _ch(501, "IPX200-ETKR1.12"),                      # o do TRK-12, pelo de-para
        _ch(502, "IPX200-ETKR1"),                         # a estrutura inteira: só à mão
        _ch(503, "IPX200-ETKR1.7", sit="concluida"))])    # fechado: não marca
    monkeypatch.setattr(app, "_dtr_chamados_livro", lambda: livro)
    app._entrada_tempo_real_build()
    monkeypatch.setattr(app, "_ENTRADA_TR_CACHE", {"ts": time.time(), "data": {"grupos": []}, "building": False})
    yield livro
    app._CAMPO_CH["chave"] = None


def _parados(c=None):
    c = c or app.app.test_client()
    j = c.get("/api/campo/parados", headers={"x-api-key": CHAVE}).get_json()
    ipx = next(u for u in j["usinas"] if u["usina"] == "Ipixuna 2")
    return j, {t["nome"]: t for t in ipx["parados"]}


def test_o_tracker_do_de_para_leva_o_chamado_aberto_e_o_fechado_nao(campo):
    j, t = _parados()
    assert j["chamados"] == {"ok": True, "lido_em": "2026-12-09T00:30:00"}
    ch = t["TRK-12"]["chamado"]
    assert ch["os"] == "501" and ch["codigo"] == "IPX200-ETKR1.12" and ch["ligado"] == "de-para"
    assert ch["desde"] == "2026-12-01" and ch["status"] == "Aguardando retorno do Fabricante" and ch["por"] is None
    assert t["TRK-7"]["chamado"] is None                  # o 503 está concluído
    assert t["TRK-2"]["chamado"] is None
    # a chave da Sala nunca sai na resposta
    assert all("_ref" not in x for x in t.values())


def test_a_ligacao_feita_na_sala_chega_ao_app_na_proxima_leitura(campo, monkeypatch):
    _parados()                                            # a 1ª leitura fica guardada (2 min)
    monkeypatch.setattr(app, "_eu_para_a_tela", lambda: {"grava": True})
    monkeypatch.setattr(app, "_sala_pessoa", lambda: ("Levi", "Levi"))
    c = app.app.test_client()
    with c.session_transaction() as s:
        s["auth"] = True
    r = c.post("/api/sala/chamados-trk", json={"fonte": "pg", "pid": "33", "os": 502, "trackers": ["TRK-2"]})
    assert r.status_code == 200, r.get_json()
    _j, t = _parados(c)
    ch = t["TRK-2"]["chamado"]
    assert ch["os"] == "502" and ch["ligado"] == "performance" and ch["por"] == "Levi" and ch["em"]
    assert t["TRK-12"]["chamado"]["os"] == "501"          # o do de-para segue


def test_sem_o_livro_de_chamados_nao_diz_sem_chamado(campo, monkeypatch):
    monkeypatch.setattr(app, "_dtr_chamados_livro", lambda: _Livro(None))
    j, t = _parados()
    assert j["chamados"]["ok"] is False and j["chamados"]["motivo"]
    assert all("chamado" not in x for x in t.values())
    assert len(t) == 3                                    # a lista segue inteira


def test_a_ligacao_a_mao_da_semp_vale_para_a_linha_da_api_pv():
    # a Sala grava "semp|<pid>" para as usinas da SEMP (API PV); a lista de parados chama a fonte de "pv"
    assert "semp" in app._SALA_CH_DA_FONTE["pv"] and "pv" in app._SALA_CH_DA_FONTE["semp"]
