# -*- coding: utf-8 -*-
"""O que a revisão independente da régua das ocorrências achou (19/12/2026), um teste por defeito: o dia contado em
dobro na parada, o estado publicado também com a régua antiga (a volta atrás não voltava os leitores), a virada do mês,
os leitores que ainda decidiam "em aberto" pela falta do fim, a sombra pedindo a 2C outra vez, a ordem da publicação,
o sino calado pela parada que já tinha voltado, e quem pode baixar os insumos e trocar a régua."""
import inspect
import json
from datetime import date, datetime

import analise_usinas
import app
import falhas_job
import falhas_publicar
import inicio_performance
import porta_nexus
import relatorio_semanal
import sala_controle
import sol

PID = "18748739"          # Inhapi na API PV
ANTIGA = falhas_job.REGUA_OCORR_ANTIGA


def reg(**por_dia):
    out = {}
    for k, (st, evs) in por_dia.items():
        out[f"2026-09-{k[1:]}"] = {PID: {"nome": "Inhapi", "cobertura": 1.0, "classes": {"TRK1": {"status": st}},
                                         "eventos": [{"tracker": "TRK1", "parada": a, "retorno": b, "desvio": 35.0}
                                                     for a, b in evs]}}
    return out


def monta(trk, fim="2026-09-01", agora=None, regua=None, **k):
    return falhas_job.montar(app, sol, "2026-09-01", fim, geracao={}, str_store={}, trk_store=trk, book={},
                             hist_2c=lambda d: {}, agora=agora or datetime(2026, 9, 2, 12, 0), mortas_curva={},
                             log=lambda m: None, regua_ocorr=regua, **k)["trackers"]


def test_dois_eventos_no_dia_sem_retorno_no_primeiro_nao_contam_o_dia_em_dobro():
    (um,) = monta(reg(d01=("parado", [("08:00", None)])))["rows"]
    (dois,) = monta(reg(d01=("parado", [("08:00", None), ("13:00", None)])))["rows"]
    assert [d[0] for d in dois["dias"]] == ["2026-09-01"]
    assert dois["h_sol"] == um["h_sol"] and dois["perda_kwh"] == um["perda_kwh"]


def test_com_a_regua_antiga_o_pacote_nao_leva_o_estado():
    st = reg(d01=("parado", [("08:00", None)]), d02=("parado", [("10:30", None)]))
    velho = monta(st, fim="2026-09-02", agora=datetime(2026, 9, 2, 17, 0), regua=ANTIGA)
    assert velho["rows"] and all("estado" not in r and "fator_por_dia" not in r for r in velho["rows"])
    assert velho["estados"] == {}
    # e os leitores caem na regra de antes: sem fim = em aberto
    assert all(sala_controle.estado_tracker(r) == ("voltou" if r["fim"] else "em_aberto") for r in velho["rows"])
    novo = monta(st, fim="2026-09-02", agora=datetime(2026, 9, 2, 17, 0))
    assert all(r["estado"] and r["fator_por_dia"] for r in novo["rows"])


def test_virada_do_mes_segue_a_parada_lida_depois_das_9h_so_na_regua_nova():
    antes = {"trackers": {("pv", PID, "TRK1"): "2026-08-28 09:00"}, "strings": {}}
    st = reg(d01=("parado", [("10:30", None)]))
    (r,) = monta(st, abertos_antes=antes)["rows"]
    assert r["desde"] == "2026-08-28 09:00" and "volta não comprovada" in r["flags"]
    (v,) = monta(st, abertos_antes=antes, regua=ANTIGA)["rows"]
    assert not v.get("desde")


def test_parada_que_cruzou_a_meia_noite_e_voltou_com_hora_nao_cala_o_sino():
    rows = [{"usina": "A", "tracker": "T1", "inicio": "2026-12-18 08:00", "fim": "2026-12-19 08:40"},
            {"usina": "A", "tracker": "T2", "inicio": "2026-12-18 08:00", "fim": "2026-12-19"},
            {"usina": "A", "tracker": "T3", "inicio": "2026-12-18 08:00", "fim": None},
            {"usina": "A", "tracker": "T4", "inicio": "2026-12-18 08:00", "fim": "2026-12-18 15:00"}]
    assert sala_controle.parados_no_fim_do_dia(rows, "2026-12-18", nova=True) == {("A", "T2"), ("A", "T3")}
    assert sala_controle.parados_no_fim_do_dia(rows, "2026-12-18") == {("A", "T1"), ("A", "T2"), ("A", "T3")}


def test_em_aberto_le_o_estado_e_cai_no_fim_quando_o_pacote_nao_o_tem():
    ab = analise_usinas.em_aberto
    assert ab({"estado": "em_aberto"}) and ab({"fim": None})
    assert not ab({"estado": "sem_noticia", "fim": None}) and not ab({"estado": "a_confirmar"})
    assert not ab({"estado": "sem_comunicacao"}) and not ab({"fim": "2026-12-18"})
    lista = [{"inicio": "2026-12-18 08:00", "estado": "em_aberto"}, {"inicio": "2026-12-18 09:00", "estado": "sem_noticia"},
             {"inicio": "2026-12-18 10:00", "estado": "voltou", "fim": "2026-12-18"}]
    assert inicio_performance._serie(lista, ["2026-12-18"]) == [["2026-12-18", 3, 1]]


def test_relatorio_semanal_so_o_em_aberto_segue_parado():
    ep = lambda t, **k: dict({"fonte": "pv", "plant_id": "7", "tracker": t, "inicio": "2026-12-15 08:00", "fim": None}, **k)  # noqa: E731
    r = relatorio_semanal.trackers_pararam(
        {"Altair": [ep("T1", estado="em_aberto"), ep("T2", estado="sem_noticia"), ep("T3", estado="sem_comunicacao"),
                    ep("T4"), ep("T5", sem_com_desde="2026-12-16")]}, date(2026, 12, 14), date(2026, 12, 20))
    assert r["total"] == 5 and r["seguem"] == 2            # T1 (estado) e T4 (pacote de antes: sem fim)


def test_planilha_nao_chama_de_em_aberto_a_parada_muda_nem_a_sem_noticia():
    s = falhas_publicar._situacao_tracker
    assert s({"fim": None, "estado": "sem_comunicacao"}) == "sem comunicação"
    assert s({"fim": None, "estado": "sem_noticia"}) == "sem notícia"
    assert s({"fim": None, "estado": "em_aberto"}) == "em aberto" and s({"fim": None}) == "em aberto"


def test_mes_anterior_segue_remontado_enquanto_ha_volta_a_confirmar():
    meses, existe = ["2026-09", "2026-10"], lambda m: True
    f = app._falhas_meses_a_montar
    assert f(date(2026, 10, 3), meses, existe) == ["2026-10"]
    assert f(date(2026, 10, 3), meses, existe, pendente=lambda m: 12) == ["2026-09", "2026-10"]
    assert f(date(2026, 10, 3), meses, existe, pendente=lambda m: 0) == ["2026-10"]
    assert f(date(2026, 10, 6), meses, existe, pendente=lambda m: 12) == ["2026-10"]


def test_o_pacote_sai_antes_dos_insumos_e_da_sombra():
    src = inspect.getsource(app._falhas_recalcular)
    pub = src.index("_falhas_publicar(mes, pacote, meses)")
    assert pub < src.index("_falhas_insumos_guardar(mes, ini, fim") and pub < src.index("_falhas_sombra(mes, _sol")


def _sombra_isolada(tmp_path, monkeypatch, montar):
    monkeypatch.setattr(app, "_falhas_sombra_arquivo", lambda mes: str(tmp_path / f"falhas_{mes}_sombra.json"))
    monkeypatch.setattr(app, "_falhas_sombra_pedido", lambda: str(tmp_path / "falhas_sombra.pedido"))
    monkeypatch.setattr(app, "_FALHAS_CICLO_PATH", str(tmp_path / "falhas_ciclo.json"))
    monkeypatch.setattr(falhas_job, "montar", montar)
    monkeypatch.setattr(falhas_job, "sombra", lambda nova, antiga: {"ok": True})
    app._FALHAS_SOMBRA_TENTOU.clear()


def test_a_sombra_so_usa_a_2c_que_a_montagem_ja_leu(tmp_path, monkeypatch):
    visto = {}

    def montar(app_, sol_, ini, fim, **kw):
        visto.update(kw)
        return {"regua_ocorr": kw["regua_ocorr"]}
    _sombra_isolada(tmp_path, monkeypatch, montar)
    app._falhas_ciclo_marca(dias_2c_atrasados=3)
    app._falhas_sombra("2026-09", sol, "2026-09-01", "2026-09-03", {"hist_2c": lambda d: 1 / 0},
                       {"regua_ocorr": falhas_job.REGUA_OCORR}, lido_2c={"2026-09-01": {"strings": {"TUP": {}}}})
    assert visto["regua_ocorr"] == ANTIGA and visto["hist_2c"]("2026-09-01") == {"strings": {"TUP": {}}}
    try:
        visto["hist_2c"]("2026-09-02")                     # o dia que a montagem não leu NÃO vai à API PV
        raise AssertionError("pediu um dia fora do que a montagem leu")
    except RuntimeError:
        pass
    assert json.loads((tmp_path / "falhas_2026-09_sombra.json").read_text(encoding="utf-8"))["publicada"] == falhas_job.REGUA_OCORR
    assert json.loads((tmp_path / "falhas_ciclo.json").read_text(encoding="utf-8"))["dias_2c_atrasados"] == 3


def test_a_sombra_que_falhou_nao_se_repete_a_cada_volta(tmp_path, monkeypatch):
    vezes = []

    def montar(*a, **kw):
        vezes.append(1)
        raise ValueError("sem o registro")
    _sombra_isolada(tmp_path, monkeypatch, montar)
    (tmp_path / "falhas_sombra.pedido").write_text("x", encoding="utf-8")
    for _ in range(3):
        app._falhas_sombra("2026-09", sol, "2026-09-01", "2026-09-03", {}, {"regua_ocorr": falhas_job.REGUA_OCORR})
    assert len(vezes) == 1 and not (tmp_path / "falhas_sombra.pedido").exists()
    assert "ValueError" in json.loads((tmp_path / "falhas_2026-09_sombra.json").read_text(encoding="utf-8"))["erro"]


def test_trocar_a_regua_antecipa_a_volta_do_worker(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "_falhas_regua_arquivo", lambda: str(tmp_path / "falhas_regua_ocorr.txt"))
    antes = app._falhas_gatilho()
    (tmp_path / "falhas_regua_ocorr.txt").write_text("antiga", encoding="utf-8")
    assert app._falhas_gatilho() != antes


def test_insumos_sombra_e_regua_sao_so_de_admin_no_nexus():
    for rota in ("/api/painel/falhas/insumos", "/api/painel/falhas/sombra", "/api/painel/falhas/regua"):
        assert porta_nexus.so_admin(rota)
    assert not porta_nexus.so_admin("/api/painel/falhas") and not porta_nexus.so_admin("/api/painel/falhas/desvios")


def test_a_classe_do_tracker_dia_sai_do_pacote_para_um_arquivo_dela(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "_p_cache", lambda nome: str(tmp_path / nome))
    app._falhas_desv_mem.clear()
    pac = {"periodo": ["2026-12-01", "2026-12-09"], "gerado_em": "2026-12-09 18:00",
           "trackers": {"rows": [], "desvios": [], "classes_dia": {"2026-12-08": {"severo": 1}},
                        "dia_classe": {"cols": ["fonte", "plant_id", "tracker", "dia", "classe"],
                                       "rows": [["pv", "7", "TRK3", "2026-12-08", "severo"]]}}}
    app._falhas_publicar("2026-12", pac, ["2026-12"])
    t = json.loads((tmp_path / "falhas_2026-12.json").read_text(encoding="utf-8"))["trackers"]
    assert "dia_classe" not in t and t["classes_dia"] == {"2026-12-08": {"severo": 1}}
    with app.app.test_client() as c:
        with c.session_transaction() as s:
            s["auth"] = True
        j = c.get("/api/painel/falhas/desvios?mes=2026-12&classes=1").get_json()
        assert j["pronto"] and j["rows"] == [["pv", "7", "TRK3", "2026-12-08", "severo"]]
        assert c.get("/api/painel/falhas/desvios?mes=2026-11&classes=1").get_json()["pronto"] is False


def _morta(st, inv, voltou=None):
    return {"inversor": inv, "string": st, "saiu": "07:00", "voltou": voltou, "min_morta": 600, "trechos": [["07:00", voltou]],
            "criterio": {"zerada": 600, "abaixo_das_vizinhas": 0}, "ini_producao": "07:00", "fim_producao": "17:00",
            "sempre_zero": False}


def _strings(fonte, inv, regua=None):
    reg = {"2026-09-01": {fonte: {PID: {"usina": "Inhapi", "ts": 0, "mortas": [_morta("Ipv1", inv)], "vivas": {inv: 24}}}},
           "2026-09-02": {fonte: {PID: {"usina": "Inhapi", "ts": 0, "mortas": [], "vivas": {inv: 24}}}}}
    p = falhas_job.montar(app, sol, "2026-09-01", "2026-09-03", geracao={}, str_store={}, trk_store={}, book={},
                          hist_2c=lambda d: {}, agora=datetime(2026, 9, 3, 12, 0), mortas_curva=reg, log=lambda m: None,
                          pv_dev={PID: {"usina": "Inhapi", "names": {"54321": "Inversor 9.9"}}}, regua_ocorr=regua)
    return p["strings"]


def test_inversor_gravado_pelo_id_na_string_box_acha_o_registro_dele():
    # o episódio da String Box fica com o id (o add_seg só traduz na fonte "pv"); o registro tem de ter a mesma chave
    for fonte in ("pv", "pvsb"):
        (e,) = _strings(fonte, "54321")["episodios"]
        assert (e["estado"], e["voltou_tipo"], e["fim"]) == ("voltou", "sem_hora", "2026-09-02"), fonte


def test_com_a_regua_antiga_a_queda_de_string_tambem_nao_leva_o_estado():
    s = _strings("pv", "Inversor 3.3", regua=ANTIGA)
    assert s["episodios"] and all("estado" not in e and "voltou_tipo" not in e for e in s["episodios"])
    assert s["estados"] == {}
    assert sala_controle.estado_string(s["episodios"][0]) == "voltou"      # pela regra de antes: tem fim
