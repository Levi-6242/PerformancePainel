# -*- coding: utf-8 -*-
"""O atraso do sino da Sala (26/12/2026).

Levi, 26/12/2026: "Investigar o atraso" e, com a causa na mão, "Corrigir os três". Naquele dia a Paranaíba perdeu 20 das 24
strings do Inversor 1.4 às 11:50 e o aviso só saiu às 18:24. O sino não atrasava (as duas réguas avisaram na mesma hora em
374 de 376 equipamentos); o tempo se perdia antes dele, e a hora que o aviso mostrava enganava:

1. o `inicio` do aviso era a 1ª parada do dia, não a parada em curso (30 de 75 trackers avisados tinham 2 ou mais);
2. a régua de strings não contava a queda em bloco: com quase todas as strings do inversor mortas, a mediana das que
   sobram fica abaixo de 12% do pico do dia e a célula era tratada como "o inversor não está gerando";
3. o pacote de falhas esperava o relógio dele (30 min) depois de a curva de strings do dia ser refeita.
"""
from datetime import datetime

import pytest

import sala_controle as S

HOJE = "2026-12-26"


def _trk(usina, t, ini, fim=None, **k):
    return {"usina": usina, "plant_id": "P1", "tracker": t, "inversor": "Inversor 5.5", "inicio": ini, "fim": fim,
            "estado": "voltou" if fim else "em_aberto", **k}


# ── 1. O início do aviso é o da parada em curso ────────────────────────────────────────────────────────────────────
def test_o_inicio_e_o_da_parada_em_curso_e_nao_o_da_1a_do_dia():
    # Altair 5, TRK102, 26/12/2026: parou 09:00, voltou 09:40, parou de novo 14:50. O aviso das 19:14 dizia "desde 09:00"
    pac = {"trackers": {"rows": [_trk("Altair 5", "TRK102", f"{HOJE} 09:00", f"{HOJE} 09:40"),
                                 _trk("Altair 5", "TRK102", f"{HOJE} 14:50")]}}
    o = S.ocorrencias_de_hoje(pac, HOJE)[f"t|Altair 5|TRK102|{HOJE}"]
    assert o["inicio"] == f"{HOJE} 14:50"
    assert o["aberta"] is True


def test_a_parada_partida_sem_volta_no_meio_segue_com_o_inicio_dela():
    # a régua de antes partia a mesma parada em duas linhas coladas (Aparecida 3, 08/12/2026: 06:50-10:30 e 10:30-aberto)
    pac = {"trackers": {"rows": [_trk("Aparecida 3", "Tracker 28", f"{HOJE} 06:50", f"{HOJE} 10:30"),
                                 _trk("Aparecida 3", "Tracker 28", f"{HOJE} 10:30")]}}
    assert S.ocorrencias_de_hoje(pac, HOJE)[f"t|Aparecida 3|Tracker 28|{HOJE}"]["inicio"] == f"{HOJE} 06:50"


def test_a_linha_em_aberto_nao_perde_o_inicio_para_outra_que_veio_depois():
    # a string com a queda em aberto desde 09:40 e um 2º trecho já fechado: a parada em curso é a das 09:40
    ep = {"usina": "Usina A", "plant_id": "P1", "inversor": "Inversor 2.1", "string": "3", "d0": HOJE, "d1": HOJE}
    pac = {"strings": {"episodios": [{**ep, "inicio": f"{HOJE} 09:40", "fim": None},
                                     {**ep, "inicio": f"{HOJE} 13:00", "fim": f"{HOJE} 13:50"}]}}
    assert S.ocorrencias_de_hoje(pac, HOJE)[f"s|Usina A|Inversor 2.1|3|{HOJE}"]["inicio"] == f"{HOJE} 09:40"


def test_com_todas_fechadas_o_inicio_e_o_da_ultima_parada():
    pac = {"trackers": {"rows": [_trk("Altair 5", "TRK9", f"{HOJE} 09:00", f"{HOJE} 09:40"),
                                 _trk("Altair 5", "TRK9", f"{HOJE} 11:00", f"{HOJE} 11:20")]}}
    assert S.ocorrencias_de_hoje(pac, HOJE)[f"t|Altair 5|TRK9|{HOJE}"]["inicio"] == f"{HOJE} 11:00"


def test_o_aviso_que_sai_no_sino_leva_o_inicio_da_parada_em_curso(tmp_path):
    av = S.Avisos(str(tmp_path / "avisos.json"))
    av.atualizar({}, HOJE, ["2026-12", 1.0], datetime(2026, 12, 26, 8, 0))               # semeia o dia
    pac = {"trackers": {"rows": [_trk("Altair 5", "TRK102", f"{HOJE} 09:00", f"{HOJE} 09:40"),
                                 _trk("Altair 5", "TRK102", f"{HOJE} 14:50"),
                                 _trk("Altair 5", "TRK113", f"{HOJE} 15:10")]}}
    assert av.atualizar(S.ocorrencias_de_hoje(pac, HOJE), HOJE, ["2026-12", 2.0], datetime(2026, 12, 26, 19, 14)) == 1
    aviso = av.depois_de(None)["avisos"][-1]
    assert (aviso["tipo"], aviso["trackers"]) == ("parou", ["TRK102", "TRK113"])
    assert aviso["inicio"] == f"{HOJE} 14:50"                                             # a mais antiga EM CURSO


# ── 2. A queda em bloco das strings de um inversor conta desde a hora em que acontece ─────────────────────────────
import math                                                                               # noqa: E402

import falhas                                                                             # noqa: E402


def _sino(pico, ate="18:00"):
    """Curva de string saudável (meia senoide das 06 às 18), uma leitura a cada 10 min, até `ate`."""
    fim = int(ate[:2]) * 60 + int(ate[3:])
    return [(f"{m // 60:02d}:{m % 60:02d}", max(0.0, pico * math.sin(math.pi * (m - 360) / 720)))
            for m in range(360, fim + 1, 10)]


def _desde(serie, hora, valor):
    return [(h, valor if h >= hora else v) for h, v in serie]


def _paranaiba(ate="18:00", sobra=0.8, mortas=20, vizinhos=6, tempestade=False):
    """A Paranaíba de 26/12/2026: às 11:50 o Inversor 1.4 perde `mortas` das 24 strings e as que sobram caem para `sobra` A
    (de 9,1 A para ~0,8 A, abaixo de 12% do pico do dia). `vizinhos` = os outros inversores da usina, saudáveis; com
    `tempestade`, eles caem junto (a usina inteira sem sol)."""
    usina = {"Inversor 1.4": {f"Ipv{i}": _desde(_sino(9.0, ate), "11:50", 0.0 if i <= mortas else sobra)
                              for i in range(1, 25)}}
    for k in range(vizinhos):
        usina[f"Inversor 2.{k + 1}"] = {f"Ipv{i}": (_desde(_sino(9.0, ate), "11:50", 0.8) if tempestade else _sino(9.0, ate))
                                        for i in range(1, 7)}
    return usina


def _mortas_do_14(curvas):
    return [m for m in falhas.avaliar_dia(curvas, zero=0.1, piso_inv=0.5)["mortas"] if m["inversor"] == "Inversor 1.4"]


def test_a_queda_em_bloco_aparece_duas_horas_depois_e_nao_no_fim_do_dia():
    # até 26/12/2026 a régua só enxergou as 20 strings às 15:50 (4 h depois), quando as que sobraram passaram de 12% do pico
    m = _mortas_do_14(_paranaiba(ate="14:10"))
    assert len(m) == 20
    assert {x["saiu"] for x in m} == {"11:50"}
    assert all(x["voltou"] is None and x["min_morta"] >= 120 for x in m)


def test_as_strings_que_sobraram_nao_viram_mortas():
    assert {x["string"] for x in _mortas_do_14(_paranaiba(ate="14:10"))} == {f"Ipv{i}" for i in range(1, 21)}


def test_no_dia_inteiro_a_queda_em_bloco_sai_as_11_50():
    m = _mortas_do_14(_paranaiba())
    assert len(m) == 20 and {x["saiu"] for x in m} == {"11:50"}


def test_com_a_usina_inteira_sem_sol_a_queda_em_bloco_nao_conta():
    # tempestade: os outros inversores caíram junto, não há sol forte para dizer que o defeito é deste
    assert _mortas_do_14(_paranaiba(ate="14:10", tempestade=True)) == []


def test_o_inversor_que_parou_de_vez_nao_aponta_string():
    # nenhuma string viva: o problema é do inversor, como sempre foi
    assert _mortas_do_14(_paranaiba(ate="14:10", mortas=24)) == []


def test_a_sobra_que_e_so_ruido_nao_prova_inversor_gerando():
    # as que "sobram" leem 0,3 A de fuga, abaixo do piso de inversor produzindo (0,5 A): segue sem apontar
    assert _mortas_do_14(_paranaiba(ate="14:10", sobra=0.3)) == []


def test_sem_dois_vizinhos_em_sol_forte_a_regua_nao_muda():
    assert _mortas_do_14(_paranaiba(ate="14:10", vizinhos=1)) == []


def test_com_a_maior_parte_dos_vizinhos_parada_a_queda_em_bloco_nao_conta():
    # 4 dos 6 outros inversores pararam na mesma hora: é evento da usina, dois em sol forte não bastam para apontar string
    usina = _paranaiba(ate="14:10")
    for k in range(1, 5):
        usina[f"Inversor 2.{k}"] = {s: _desde(c, "11:50", 0.0) for s, c in usina[f"Inversor 2.{k}"].items()}
    assert _mortas_do_14(usina) == []


def test_a_sombra_do_amanhecer_no_inversor_que_ainda_nao_gerou_nao_e_queda_em_bloco():
    # o arranjo que só pega sol às 09:40: até lá lê 0,6 A, com 3 strings na sombra (0 A), e os vizinhos já em sol forte
    cedo = {f"Ipv{i}": [(h, (0.0 if i <= 3 else 0.6) if h < "09:40" else v) for h, v in _sino(9.0)] for i in range(1, 25)}
    usina = {**_paranaiba(mortas=0, sobra=9.0), "Inversor 1.4": cedo}
    assert _mortas_do_14(usina) == []


# ── 3. As strings de hoje da API PV e da 2C são refeitas antes de cada pacote ─────────────────────────────────────
import threading                                                                          # noqa: E402
import time                                                                               # noqa: E402

DE_DIA = datetime(2026, 12, 26, 14, 0)


@pytest.fixture
def plat(monkeypatch):
    app = pytest.importorskip("app")
    lidas = []
    monkeypatch.setattr(app, "FALHAS_STR_HOJE", True)
    monkeypatch.setattr(app, "_perdas_str_hoje_feita", {})
    monkeypatch.setattr(app, "_falhas_str_hoje_fio", {"t": None})
    monkeypatch.setattr(app, "_perdas_str", {})
    monkeypatch.setattr(app, "_perdas_str_save", lambda: None)
    monkeypatch.setattr(app, "_strings_eventos_rows", lambda fonte, dia, force=False: lidas.append((fonte, dia)) or [
        {"plant_id": 18749694, "usina": "Paranaíba", "inversor": "Inversor 1.4", "string": "Ipv1", "caiu": "11:50"}])
    app.lidas = lidas
    yield app
    del app.lidas


def test_antes_do_pacote_refaz_hoje_so_da_api_pv_e_da_2c(plat):
    r = plat._falhas_str_hoje(DE_DIA)
    assert plat.lidas == [("pv", HOJE), ("owen", HOJE)]                 # SunOp e Axis seguem de hora em hora (cota)
    assert r["fontes"] == ["pv", "owen"] and r["no_prazo"] is True
    assert plat._perdas_str[HOJE]["pv"]["18749694"]["eventos"][0]["caiu"] == "11:50"


def test_fora_do_periodo_solar_o_pacote_nao_relê_a_curva(plat):
    assert plat._falhas_str_hoje(datetime(2026, 12, 26, 22, 0)).get("motivo")
    assert plat._falhas_str_hoje(datetime(2026, 12, 26, 5, 30)).get("motivo")
    assert plat.lidas == []


def test_desligada_no_ambiente_fica_como_era(plat, monkeypatch):
    monkeypatch.setattr(plat, "FALHAS_STR_HOJE", False)
    assert plat._falhas_str_hoje(DE_DIA).get("motivo") and plat.lidas == []


def test_sem_a_variavel_no_ambiente_o_passo_vem_desligado():
    # 27/12/2026, medido no ar com o passo ligado (3 voltas, 10:43, 11:34 e 12:29): o dia inteiro de todas as usinas não
    # coube nos 300 s em nenhuma (82, 127 e 67 leituras, 354 a 610 MB), e o pacote saiu 5 min mais tarde nas três sem a
    # curva nova. Ligar é decisão de quem tem a medida na mão: FALHAS_STR_HOJE=1 no ambiente
    app = pytest.importorskip("app")
    assert app.FALHAS_STR_HOJE_PADRAO == "0"
    fonte = open(app.__file__, encoding="utf-8").read()
    assert 'FALHAS_STR_HOJE = os.environ.get("FALHAS_STR_HOJE", FALHAS_STR_HOJE_PADRAO) == "1"' in fonte


def test_a_curva_refeita_ha_pouco_nao_e_baixada_de_novo(plat):
    plat._perdas_str_hoje_feita.update(pv=(HOJE, time.time() - 5 * 60), owen=(HOJE, time.time() - 50 * 60))
    plat._falhas_str_hoje(DE_DIA)
    assert plat.lidas == [("owen", HOJE)]                                # a da API PV tem 5 min: vale


def test_a_de_ontem_nao_vale_como_refeita(plat):
    plat._perdas_str_hoje_feita.update(pv=("2026-12-25", time.time() - 60), owen=("2026-12-25", time.time() - 60))
    plat._falhas_str_hoje(DE_DIA)
    assert plat.lidas == [("pv", HOJE), ("owen", HOJE)]


def test_o_pacote_nao_espera_a_api_pv_alem_do_prazo_nem_abre_duas_passadas(plat, monkeypatch):
    # 21/12/2026: uma volta do day_inverter levou 26 min; o pacote dos trackers não pode ficar atrás dela
    solta, entrou = threading.Event(), []
    monkeypatch.setattr(plat, "FALHAS_STR_HOJE_PRAZO_S", 0.2)

    def lenta(fonte, dia, force=False):
        entrou.append(fonte)
        solta.wait(10)
        return []
    monkeypatch.setattr(plat, "_strings_eventos_rows", lenta)
    t0 = time.monotonic()
    r = plat._falhas_str_hoje(DE_DIA)
    assert r["no_prazo"] is False and time.monotonic() - t0 < 3
    plat._falhas_str_hoje(DE_DIA)                                        # a volta seguinte, com a passada ainda no ar
    assert entrou == ["pv"]                                              # não abriu outra por cima
    solta.set()
    plat._falhas_str_hoje_fio["t"].join(5)
    assert entrou == ["pv", "owen"] and plat._perdas_str_hoje_feita["pv"][0] == HOJE


def test_a_passada_de_hora_em_hora_nao_repete_o_que_o_pacote_acabou_de_ler(plat, monkeypatch):
    hoje = datetime.now().strftime("%Y-%m-%d")
    monkeypatch.setattr(plat, "_perdas_ini_dt", lambda: datetime.now())  # só o dia de hoje
    plat._perdas_str[hoje] = {"pv": {}, "owen": {}}                      # o pacote releu e gravou há 10 min
    plat._perdas_str_hoje_feita.update(pv=(hoje, time.time() - 10 * 60), owen=(hoje, time.time() - 10 * 60))
    plat._perdas_str_backfill()
    assert plat.lidas == [("sunop", hoje), ("axis", hoje)]
    plat.lidas.clear()
    plat._perdas_str_hoje_feita.update(pv=(hoje, time.time() - 50 * 60))  # passou dos 45 min: a de hora em hora lê
    plat._perdas_str_backfill()
    assert plat.lidas == [("pv", hoje), ("sunop", hoje), ("axis", hoje)]
    assert time.time() - plat._perdas_str_hoje_feita["pv"][1] < 5        # e marca, para o pacote não repetir


def test_o_pacote_le_as_strings_antes_de_copiar_o_registro(plat):
    import inspect
    fonte = inspect.getsource(plat._falhas_recalcular)
    assert 0 < fonte.index("_falhas_str_hoje()") < fonte.index("json.loads(json.dumps(_perdas_str))")


def test_a_leitura_do_dia_inteiro_e_contada(plat, monkeypatch):
    class R:
        content = b"x" * 2_500_000

        def json(self):
            return [{"idefinversor": 1}]
    monkeypatch.setattr(plat, "_pv_tok_da_conta", lambda pid, token: token)
    monkeypatch.setattr(plat, "_pv_scada_dia", lambda pid: None)
    monkeypatch.setattr(plat, "_pv_sem_desconsiderados", lambda pid, recs: recs)
    monkeypatch.setattr(plat, "_http", lambda: type("H", (), {"post": staticmethod(lambda *a, **k: R())})())
    antes = dict(plat._pv_dia_inteiro)
    assert plat._pv_dia_do_inversor(18749694, "t", 45) == ([{"idefinversor": 1}], "API PV")
    assert plat._pv_dia_inteiro["n"] == antes["n"] + 1
    assert round(plat._pv_dia_inteiro["mb"] - antes["mb"], 1) == 2.5
