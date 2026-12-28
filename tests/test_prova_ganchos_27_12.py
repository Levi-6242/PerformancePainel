# -*- coding: utf-8 -*-
"""O gráfico pronto de cada ocorrência (27/12/2026): quem guarda, quando, e a rota que a tela lê.

Levi: "quando a ocorrência fosse registrada, tivesse um motor ali processando esses dados". A conta e o arquivo estão em
`test_prova_ocorrencia_27_12.py`. Aqui: cada régua que registra a parada guarda a comparação com a curva que já tem na mão (sem
pedido a mais), só o worker grava, a falha não derruba o registro, e a rota entrega as linhas sem ir a fonte nenhuma."""
import json
import os
import re
import tempfile
import time
from datetime import date, datetime

import pytest

import app
import falhas_job
import leitura_nexus as L
import mural_perdas
import prova_ocorrencia as P
import sol
from test_falhas_backfill_pv import PA, PB, pv                                                    # noqa: F401
from test_athon_ocorrencias_pelo_scada_09_12 import P1, P2, athon                                 # noqa: F401
from test_prova_ocorrencia_27_12 import SOL, bl, curvas, dia_usina, tracker

HOJE, ONTEM = "2026-12-27", "2026-12-26"


@pytest.fixture(autouse=True)
def limpo(monkeypatch, freeze_now):
    monkeypatch.setattr(app, "_MODO_WEB", False)
    monkeypatch.setattr(app, "_prova_visto", {})
    monkeypatch.setattr(app, "_prova_fechado", {})
    monkeypatch.setattr(app, "_prova_avisou", {})
    monkeypatch.setattr(app, "_FALHAS_MORTAS", {})
    freeze_now("2026-12-27 15:00:00")


@pytest.fixture
def relogio(monkeypatch):
    """O `time.time` do app, que anda quando o teste manda."""
    t = {"v": 1_798_000_000.0}

    class _T:
        def __getattr__(self, n):
            return getattr(time, n)

        def time(self):
            return t["v"]
    monkeypatch.setattr(app, "time", _T())
    return t


def le(pid="7", mes="2026-12", **k):
    return [json.loads(x) for x in P.linhas(app.PROVA_DIR, pid, mes, **k)]


def registra(c, dia=HOJE, pid=7, fonte="pv", **k):
    app._falhas_registra(fonte, dia, pid, "Usina Q", c, **k)


# ── as strings ──
def test_a_regua_das_strings_guarda_a_comparacao_com_a_curva_que_ja_tem():
    registra(curvas(**{"1.1/3": (600, None)}))
    l, = le()
    assert (l["d"], l["p"], l["f"]) == (HOJE, "s", "pv")
    assert list(l["x"]["inv"]["Inversor 1.1"]["st"]) == ["ST 03"] and l["x"]["un"] == "A"
    assert app._FALHAS_MORTAS[("pv", HOJE)]["7"]["mortas"]                    # e o registro segue o de sempre


def test_dia_sem_parada_nao_cria_arquivo_e_a_que_deixou_de_ser_sai(relogio):
    registra(curvas())
    assert le() == [] and not os.path.exists(app.PROVA_DIR)
    registra(curvas(**{"1.1/3": (600, None)}))
    assert len(le()) == 1
    registra(curvas())
    assert le() == []


def test_a_mesma_parada_so_se_regrava_a_cada_15_minutos(relogio, monkeypatch):
    feitas = []
    conta = P.strings
    monkeypatch.setattr(app._prova, "strings", lambda *a, **k: feitas.append(1) or conta(*a, **k))
    c = curvas(**{"1.1/3": (600, None)})
    registra(c)
    relogio["v"] += 300
    registra(c)
    assert len(feitas) == 1
    relogio["v"] += 700
    registra(c)
    assert len(feitas) == 2
    relogio["v"] += 60
    registra(curvas(**{"1.1/3": (600, None), "1.2/5": (660, None)}))          # caiu mais uma: na hora
    assert len(feitas) == 3 and set(le()[0]["x"]["inv"]) == {"Inversor 1.1", "Inversor 1.2"}


def test_a_que_segue_morta_de_ontem_fica_com_o_grafico_do_dia_em_que_caiu():
    registra(curvas(**{"1.1/3": (600, None)}), dia=ONTEM)
    registra(curvas(**{"1.1/3": (0, None)}))
    ontem, hoje = le()
    assert "inv" in ontem["x"] and hoje["x"] == {"un": "A", "fim": [["Inversor 1.1", "ST 03"]]}


def test_no_dia_1_quem_ja_vinha_parado_se_guarda_de_novo():
    """O pacote do mês abre a ocorrência no dia 1, e a tela só lê o arquivo daquele mês: sem isso, tudo o que atravessa o mês passaria
    janeiro sem gráfico (em 27/12/2026, 679 strings e 581 trackers em aberto)."""
    registra(curvas(**{"1.1/3": (600, None)}), dia="2026-12-31")
    registra(curvas(**{"1.1/3": (0, None)}), dia="2027-01-01")
    registra(curvas(**{"1.1/3": (0, None)}), dia="2027-01-02")
    assert ["inv" in x["x"] for x in le()] == [True] and [(x["d"], "inv" in x["x"]) for x in le(mes="2027-01")] == [("2027-01-01", True), ("2027-01-02", False)]
    for dia in "31/12/2026", "01/01/2027", "02/01/2027":
        app._trk_eventos_do_dia("23", "Usina T", dia, curve=frota(t3=(420,)))
    assert [(x["d"], "tr" in x["x"]) for x in le("23") + le("23", "2027-01")] == [("2026-12-31", True), ("2027-01-01", True), ("2027-01-02", False)]


def test_o_web_nao_grava_e_o_desligado_tambem_nao(monkeypatch):
    c = curvas(**{"1.1/3": (600, None)})
    monkeypatch.setattr(app, "_MODO_WEB", True)
    registra(c)
    monkeypatch.setattr(app, "_MODO_WEB", False)
    monkeypatch.setattr(app, "PROVA_LIGADA", False)
    registra(c)
    assert le() == [] and len(app._FALHAS_MORTAS[("pv", HOJE)]["7"]["mortas"]) == 1


def test_a_falha_do_grafico_nao_derruba_o_registro_e_avisa_uma_vez(monkeypatch, capsys):
    def cai(*a, **k):
        raise PermissionError("disco")
    monkeypatch.setattr(app._prova, "guarda", cai)
    c = curvas(**{"1.1/3": (600, None)})
    for pid in (7, 8, 9):
        registra(c, pid=pid)
    assert set(app._FALHAS_MORTAS[("pv", HOJE)]) == {"7", "8", "9"}
    assert [x for x in capsys.readouterr().out.splitlines() if "[prova]" in x] == ["[prova] pv, usina 7: PermissionError: disco"]
    monkeypatch.undo()


def test_a_que_falhou_tenta_de_novo_na_proxima_volta(monkeypatch):
    guarda, c = P.guarda, curvas(**{"1.1/3": (600, None)})
    monkeypatch.setattr(app._prova, "guarda", lambda *a, **k: (_ for _ in ()).throw(OSError("x")))
    registra(c)
    monkeypatch.setattr(app._prova, "guarda", guarda)
    registra(c)
    assert len(le()) == 1


def test_a_renogrid_vai_em_watts():
    c = {i: {f"{k}.1": [(h, v * 40) for h, v in s] for k, s in enumerate(st.values(), 1)} for i, st in curvas(**{"1.1/3": (600, None)}).items()}
    registra(c, fonte="solaredge", zero=5, piso=30)
    assert le()[0]["x"]["un"] == "W"


def test_o_inversor_que_veio_so_com_o_id_ganha_o_nome_do_de_para(monkeypatch):
    # Paranaíba, 23/12/2026: a API não mandou os nomes, e a curva do dia saiu "INV-365512"
    monkeypatch.setattr(app, "_falhas_ler", lambda arq: {"7": {"nome_api": "Usina Q", "names": {"365512": "INVERSOR 1.4"}}} if arq == app._FALHAS_PV_DEV else {})
    c = curvas(**{"1.1/3": (600, None)})
    c["INV-365512"] = c.pop("Inversor 1.1")
    registra(c)
    x = le()[0]["x"]
    assert list(x["inv"]) == ["INVERSOR 1.4"] and x["fim"] == [["INVERSOR 1.4", "ST 03"]]
    # as usinas com String Box (`pvsb`) guardam o episódio pelo id: aqui o gráfico também fica pelo id, senão a tela não acha
    registra(c, fonte="pvsb")
    assert [list(z["x"]["inv"]) for z in le() if z["f"] == "pvsb"] == [["INV-365512"]]


def test_as_retroativas_guardam_o_dia_que_ja_baixaram(pv, athon, freeze_now):                    # noqa: F811
    app._falhas_backfill_pv(hoje=date(2026, 9, 4))
    assert {x["d"] for x in le(PB, "2026-09")} >= {"2026-09-03"} and le(PA, "2026-09") == []
    n = len(pv["chamadas"])
    app._falhas_backfill_sunop("gridco", hoje=date(2026, 9, 4))
    assert [x["d"] for x in le(P2, "2026-09")] and le(P1, "2026-09") == []
    assert len(pv["chamadas"]) == n                                           # nenhum pedido além dos dela


def test_as_strings_da_2c_que_nao_passam_pelo_registro(monkeypatch):
    dia = datetime(2026, 12, 27)
    c = {f"1.{i[-1]}": {s: [(dia.replace(hour=int(h[:2]), minute=int(h[3:])), v) for h, v in p] for s, p in st.items()}
         for i, st in curvas(**{"1.1/3": (600, None)}).items()}
    monkeypatch.setattr(app, "_trancadas", set())
    monkeypatch.setattr(falhas_job, "_CACHE_2C", {})
    monkeypatch.setattr(falhas_job, "_CACHE_2C_ARQ", {"path": None})
    falhas_job.montar(app, sol, HOJE, HOJE, geracao={}, str_store={}, trk_store={}, book={}, mortas_curva={},
                      hist_2c=lambda _d: {"strings": {"TUP": c}}, log=lambda m: None)
    l, = le("TUP")
    assert (l["f"], l["p"]) == ("owen", "s") and len(l["x"]["inv"]["1.1"]["st"]) == 1


# ── os trackers ──
def frota(n=12, **para):
    return {f"Tracker {k}": tracker(*para.get(f"t{k}", ())) for k in range(1, n + 1)}


def test_a_regua_dos_trackers_guarda_os_parados_do_dia():
    # o 5 travou duas horas e voltou: a régua o dá como severo, e ele não é linha de "parado"
    r = app._trk_eventos_do_dia("23", "Usina T", "26/12/2026", curve=frota(t3=(420,), t5=(660, 780)))
    assert (r["classes"]["Tracker 3"]["status"], r["classes"]["Tracker 5"]["status"]) == ("parado", "severo")
    l, = le("23")
    assert (l["d"], l["p"]) == (ONTEM, "t") and list(l["x"]["tr"]) == ["Tracker 3"] and l["x"]["fim"] == ["Tracker 3"]
    assert l["x"]["r"][bl(16)] == 44
    assert "alvo" not in l["x"] and set(r) == {"cobertura", "eventos", "disponibilidade", "disp_tempo", "classes", "inicio_rastreio", "sem_comunicacao"}


def test_com_o_alvo_da_fonte_a_frota_inteira_parada_tem_referencia():
    alvo = [(f"2026-12-26T{m // 60:02d}:{m % 60:02d}:00", (m - 720) / 300 * 55) for m in range(480, 1000, 5)]
    c = frota(**{f"t{k}": (420,) for k in range(1, 13)})
    app._trk_eventos_do_dia("23", "Usina T", "26/12/2026", curve=c, alvo=lambda: [alvo, None, []])
    x = le("23")[0]["x"]
    assert x["alvo"] == 1 and len(x["tr"]) == 12 and x["r"][bl(15)] == 33


def test_o_mudo_e_o_dia_sem_julgamento_nao_entram(monkeypatch):
    c = frota(t3=(420,))
    c["Tracker 4"] = tracker()[:3]                                            # emudeceu às 06:15
    app._trk_eventos_do_dia("23", "Usina T", "26/12/2026", curve=c)
    assert list(le("23")[0]["x"]["tr"]) == ["Tracker 3"]
    app._trk_eventos_do_dia("24", "Usina T", "26/12/2026", curve={"Tracker 1": tracker()[:4]})   # sem cobertura: ninguém julgou
    assert le("24") == []
    # sem julgamento (None) não é "nada parado": o que havia fica
    monkeypatch.setattr(app, "_trk_classifica_curso_perdas", lambda *a, **k: None)
    app._trk_eventos_do_dia("23", "Usina T", "26/12/2026", curve=c)
    assert len(le("23")) == 1


def test_cada_fonte_manda_o_alvo_que_ja_tem_na_memoria():
    """O alvo sai do que a própria leitura deixou no cache: procurar de novo seria pedido pago (SunOp) ou consulta ao banco."""
    fonte = open(app.__file__, encoding="utf-8-sig").read()
    for f in ("_sunop_eventos_calc", "_owen_eventos_calc", "_pg_eventos_calc", "_sg_trk_registra"):
        corpo = fonte.split(f"\ndef {f}(")[1].split("\ndef ")[0]
        assert "alvo=lambda" in corpo, f
        alvo = corpo.split("alvo=lambda")[1][:260]
        assert not any(x in alvo for x in ("_sunop_trk_curvas(", "_pg_trk_plant_curvas(", "_2c_trk_build_api(", "_owen_trackers_build(")), f


# ── as quedas de inversor e de usina ──
def curva_do_dia(pid="7", fonte="pv", dia=HOJE, **k):
    d = dict(dia_usina(**k), dia=dia, pid=str(pid), fonte=fonte)
    os.makedirs(app.CURVA_DIA_DIR, exist_ok=True)
    with open(app._cdia.arquivo(fonte, pid, app.CURVA_DIA_DIR), "w", encoding="utf-8") as f:
        json.dump(d, f)


@pytest.fixture
def estacao(monkeypatch):
    linhas = [{"plant_id": 7, "ultima_leitura": HOJE + " 18:55", "c5": SOL}, {"plant_id": 8, "ultima_leitura": ONTEM + " 18:55", "c5": SOL}]
    for nome in app._ETM_ANALISES:
        monkeypatch.setitem(getattr(app, nome), "payload", {"rows": linhas} if nome == "_etm_analise_cache" else None)
    monkeypatch.setattr(app, "_mural_da_usina", lambda mes, nomes: None)


def quando(h, m=0, d=27):
    return datetime(2026, 12, d, h, m)


def test_as_quedas_do_dia_se_guardam_de_noite_antes_de_a_curva_virar(estacao):
    curva_do_dia(zera={2: (600, 660)})
    curva_do_dia(pid="8", zera={2: (600, 660)})
    curva_do_dia(pid="9")                                                     # dia normal
    curva_do_dia(pid="10", dia=ONTEM, zera={2: (600, 660)})                   # arquivo que ficou de ontem
    for h in (5, 0), (11, 0), (19, 9):
        assert app._prova_quedas_em_dia(quando(*h)) is None
    assert app._prova_quedas_em_dia(quando(19, 12)) == 2
    l, = le("7")
    assert (l["d"], l["p"], l["f"]) == (HOJE, "q", "pv") and len(l["x"]["inv"]) == 6 and l["x"]["c5"] == SOL
    assert le("8")[0]["x"]["c5"] is None                                      # a estação de ontem não é o sol de hoje
    assert le("9") == [] and le("10") == []


def test_uma_vez_por_noite_e_o_reinicio_nao_repete(estacao, monkeypatch):
    curva_do_dia(zera={2: (600, 660)})
    app._prova_quedas_em_dia(quando(19, 12))
    vez = []
    quedas = P.quedas
    monkeypatch.setattr(app._prova, "quedas", lambda *a, **k: vez.append(1) or quedas(*a, **k))
    for h in (19, 13), (23, 0):
        app._prova_quedas_em_dia(quando(*h))
    app._prova_fechado.clear()                                                # o worker reiniciou: a marca está no disco
    app._prova_quedas_em_dia(quando(23, 30))
    assert vez == []
    app._prova_quedas_em_dia(quando(4, 5, d=28))                              # a 2ª, com os desligamentos do COS
    app._prova_quedas_em_dia(quando(4, 20, d=28))
    assert vez == [1]


def test_quem_subiu_depois_da_meia_noite_ainda_guarda_o_dia_de_ontem(estacao):
    curva_do_dia(zera={2: (600, 660)})
    assert app._prova_quedas_em_dia(quando(1, 0, d=28)) == 1
    assert le("7")[0]["d"] == HOJE


def test_o_desligamento_do_cos_guarda_a_usina_que_a_curva_nao_acusou(estacao, monkeypatch):
    curva_do_dia()
    monkeypatch.setitem(app._cache, "payload", {"rows": [{"plant_id": 7, "usina": "Usina Q"}]})
    app._prova_quedas_em_dia(quando(19, 12))
    assert le("7") == []
    pedidos = []

    def mural(mes, nomes):
        pedidos.append((mes, nomes))
        return {"desligamentos": [{"eq": "Inversor 1.2", "ini": HOJE + " 09:00", "fim": HOJE + " 09:10"}]}
    monkeypatch.setattr(app, "_mural_da_usina", mural)
    app._prova_quedas_em_dia(quando(4, 5, d=28))
    assert pedidos == [("2026-12", ["Usina Q", "Usina Q"])]                    # o nome da tabela e o físico
    assert le("7")[0]["x"]["c5"] == SOL                                       # o sol de ontem veio da 1ª passada


@pytest.mark.parametrize("pid, linha", [("7", 7), ("8", 7)])
def test_a_usina_se_acha_no_cos_pelo_nome_fisico(estacao, monkeypatch, pid, linha):
    """A tabela diz "Guatambu 1 (127)" e o COS, "Guatambu": em dezembro/2026, 83 das 143 plantas da API PV não casavam. E a Ipixuna do Pará são
    três plantas, com uma linha só na tabela: a 8 se acha pela irmã."""
    monkeypatch.setattr(app, "USINA_GRUPO", {"Guatambu 1 (127)": "Guatambu"})
    monkeypatch.setattr(app, "_2C_STR_PLANTAS", {"GTB": (7, 8, 9)})
    monkeypatch.setitem(app._cache, "payload", {"rows": [{"plant_id": linha, "usina": "Guatambu 1 (127)"}]})
    indice = mural_perdas.quedas({"mes": "2026-12", "dias": [HOJE], "us": [["Guatambu", "Thopen", 1000]], "occ": []})
    indice["por"][mural_perdas._chave_do_nome("Guatambu")] = ("Guatambu", [{"eq": "Cabine 2", "ini": HOJE + " 12:25", "fim": HOJE + " 13:40"}])
    monkeypatch.setattr(app, "_mural_da_usina", lambda mes, nomes: mural_perdas.quedas_da_usina(indice, nomes))
    curva_do_dia(pid=pid)
    assert app._prova_quedas_em_dia(quando(4, 5, d=28)) == 1 and len(le(pid)) == 1


def test_o_desligamento_de_outro_dia_nao_conta(estacao, monkeypatch):
    curva_do_dia()
    monkeypatch.setitem(app._cache, "payload", {"rows": [{"plant_id": 7, "usina": "Usina Q"}]})
    monkeypatch.setattr(app, "_mural_da_usina", lambda *a: {"desligamentos": [
        {"eq": "Inversor 1.2", "ini": "2026-12-20 09:00", "fim": "2026-12-21 09:10"}, {"eq": "x", "ini": "2026-12-28 09:00", "fim": ""}]})
    app._prova_quedas_em_dia(quando(4, 5, d=28))
    assert le("7") == []
    app._prova_fechado.clear()
    os.remove(os.path.join(app.PROVA_DIR, "fechado.json"))
    monkeypatch.setattr(app, "_mural_da_usina", lambda *a: {"desligamentos": [{"eq": "Inversor 1.2", "ini": "2026-12-20 09:00", "fim": ""}]})
    app._prova_quedas_em_dia(quando(4, 5, d=28))                              # em aberto desde o dia 20: ela atravessa o dia
    assert len(le("7")) == 1


def test_uma_usina_que_falha_nao_segura_as_outras(estacao, monkeypatch, capsys):
    curva_do_dia(pid="6", zera={2: (600, 660)})
    curva_do_dia(pid="7", zera={2: (600, 660)})
    quedas = P.quedas

    def meio(d, *a, **k):
        if d["pid"] == "6":
            raise ValueError("torto")
        return quedas(d, *a, **k)
    monkeypatch.setattr(app._prova, "quedas", meio)
    assert app._prova_quedas_em_dia(quando(19, 12)) == 1
    assert "[prova] pv, usina 6: ValueError: torto" in capsys.readouterr().out


def test_a_noite_tira_os_meses_velhos_e_o_web_nao_passa_por_aqui(estacao, monkeypatch):
    P.guarda(app.PROVA_DIR, "7", "2025-10-05", "s", "pv", {"fim": []})
    monkeypatch.setattr(app, "_MODO_WEB", True)
    assert app._prova_quedas_em_dia(quando(19, 12)) is None
    monkeypatch.setattr(app, "_MODO_WEB", False)
    app._prova_quedas_em_dia(quando(19, 12))
    assert not os.path.exists(os.path.join(app.PROVA_DIR, "2025-10"))


def test_a_irradiancia_sai_de_todas_as_estacoes_que_a_aba_etm_le():
    """A PE II, a Marialva e a Linhares 1 (Axis pelo SCADA da Grid) tinham a estação na ficha de hoje e saíam "sem a irradiância" amanhã."""
    fonte = open(app.__file__, encoding="utf-8-sig").read()
    todas = set(re.findall(r"^(_\w*etm\w*_cache|_\w*analise_cache) *= *\{", fonte, re.M))
    # as que ficam de fora são as listas da aba (sem a curva `c5`), a dos sensores com defeito e a Sal, que não tem estação
    assert todas - set(app._ETM_ANALISES) - {"_axs_etm_cache"} == {"_etm_prob_cache", "_etm_cache", "_sunop_etm_cache", "_axis_etm_cache", "_semp_etm_cache", "_alveslima_etm_cache", "_2capi_etm_cache", "_pg_etm_cache", "_sal_etm_cache"}


def test_a_estacao_da_axis_entra_so_na_irradiancia(monkeypatch):
    """A lista das análises também diz quem é "estação no ar e inversores mudos" na Entrada: pôr a Axis nela mudaria o estado das usinas."""
    assert "_axs_etm_cache" not in app._ETM_ANALISES
    c5 = {"poa": [500] * 168, "ghi": None}
    monkeypatch.setitem(app._axs_etm_cache, "payload", {"rows": [{"plant_id": "pe_ii", "ultima_leitura": HOJE + " 18:55", "c5": c5}]})
    assert app._prova_sol(HOJE)["pe_ii"] == c5


def test_o_laco_do_cos_chama_e_segue_se_ela_cair():
    corpo = open(app.__file__, encoding="utf-8-sig").read().split("\ndef _falhas_cos_loop(")[1].split("\n_falhas_cos_visto")[0]
    assert corpo.count("try:") == 3 and "_prova_quedas_em_dia()" in corpo


# ── a rota ──
@pytest.fixture
def cli(monkeypatch):
    monkeypatch.setattr(app, "DASH_PASSWORD", "")
    return app.app.test_client()


@pytest.fixture
def guardadas():
    for pid, dia, p in (("7", HOJE, "s"), ("7", HOJE, "q"), ("7", ONTEM, "t"), ("MAB100", HOJE, "s")):
        P.guarda(app.PROVA_DIR, pid, dia, p, "pv", {"fim": [pid]})


def test_rota_o_mes_da_usina(cli, guardadas):
    d = cli.get("/api/sala/provas?mes=2026-12&pid=7&pid=404").get_json()
    assert d["ok"] and [(x["d"], x["p"]) for x in d["p"]["7"]] == [(ONTEM, "t"), (HOJE, "q"), (HOJE, "s")] and d["p"]["404"] == []


def test_rota_a_usina_da_2c_vem_com_as_plantas_irmas(cli, guardadas, monkeypatch):
    """A Ipixuna do Pará são três plantas numa linha só da Sala: a queda de cada uma está no arquivo dela, e a tela só conhece uma."""
    monkeypatch.setattr(app, "_2C_STR_PLANTAS", {"IPX": (7, 8, 9)})
    P.guarda(app.PROVA_DIR, "9", HOJE, "q", "2capi", {"inv": []})
    d = cli.get("/api/sala/provas?mes=2026-12&pid=7&pid=MAB100").get_json()["p"]
    assert set(d) == {"7", "8", "9", "MAB100"} and d["9"][0]["f"] == "2capi" and d["8"] == []


def test_rota_os_dias_que_a_lista_mostra_vem_sem_as_quedas(cli, guardadas):
    d = cli.get(f"/api/sala/provas?dia=7|{HOJE}&dia=MAB100|{HOJE}&dia=7|2026-11-30").get_json()
    assert {k: [(x["d"], x["p"]) for x in v] for k, v in d["p"].items()} == {"7": [(HOJE, "s")], "MAB100": [(HOJE, "s")]}


def test_rota_desde_um_dia_leva_o_primeiro_guardado_de_cada_parte(cli, guardadas, freeze_now):
    """A string parada desde outubro só tem o gráfico do 1º dia em que o motor rodou: a lista pede "desde", e não o dia em que ela caiu."""
    freeze_now("2027-01-05 10:00:00")
    P.guarda(app.PROVA_DIR, "7", "2026-12-20", "q", "pv", {"inv": []})
    f = lambda q: [(x["d"], x["p"]) for x in cli.get("/api/sala/provas?" + q).get_json()["p"]["7"]]                       # noqa: E731
    assert f("desde=7|2026-10-02") == [(ONTEM, "t"), (HOJE, "s")]                  # sem as quedas, e cada parte no 1º dia dela
    assert f(f"desde=7|{HOJE}&dia=7|{ONTEM}") == [(ONTEM, "t"), (HOJE, "s")] and f("desde=7|2027-01-01") == []
    assert cli.get("/api/sala/provas?desde=7").status_code == 400


@pytest.mark.parametrize("q", ["", "mes=2026-12", "mes=2026-13&pid=7", "mes=..&pid=7", "dia=7", "dia=7|ontem", "pid=7",
                               "mes=2026-12&" + "&".join(f"pid={k}" for k in range(41)), "&".join(f"dia={k}|2026-12-01" for k in range(121))])
def test_rota_pedido_torto_e_400(cli, q):
    r = cli.get("/api/sala/provas?" + q)
    assert r.status_code == 400 and r.get_json()["ok"] is False


def test_rota_nao_sai_da_pasta(cli, guardadas):
    for pid in ("../../.env", "..%2F..%2Fapp", "a" * 400, "C:\\x"):
        assert cli.get("/api/sala/provas", query_string={"mes": "2026-12", "pid": pid}).get_json() == {"ok": True, "p": {pid: []}}


def test_rota_o_arquivo_que_nao_abriu_sai_dito_e_nao_derruba_as_outras(cli, guardadas, monkeypatch):
    linhas = P.linhas

    def meio(pasta, pid, *a, **k):
        if pid == "7":
            raise PermissionError("preso")
        return linhas(pasta, pid, *a, **k)
    monkeypatch.setattr(app._prova, "linhas", meio)
    d = cli.get("/api/sala/provas?mes=2026-12&pid=7&pid=MAB100").get_json()
    assert d["falhou"] == ["7"] and "7" not in d["p"] and len(d["p"]["MAB100"]) == 1


def test_rota_segue_o_acesso_das_outras_da_sala(monkeypatch):
    monkeypatch.setattr(app, "DASH_PASSWORD", "senha-de-teste")
    with app.app.test_client() as c:
        assert c.get("/api/sala/provas?mes=2026-12&pid=7").status_code in (302, 401)
    assert L.permitido_gestor("GET", "/api/sala/provas") and not L.permitido_gestor("POST", "/api/sala/provas")
    assert not L.permitido("GET", "/api/sala/provas")


def test_a_pasta_e_de_dado_fica_fora_do_repositorio_e_do_onedrive():
    """O gráfico de um dia que passou ninguém refaz: a pasta é de DADO (`_p_dado`, volume e backup), e não de cache, que pode ir para um
    disco que some a cada publicação."""
    raiz = os.path.join(os.path.dirname(app.__file__), "..")
    assert "\nprovas_ocorrencias/\n" in open(os.path.join(raiz, ".gitignore"), encoding="utf-8").read().replace("\r\n", "\n")
    assert '\nPROVA_DIR = _p_dado_em_pasta("provas_ocorrencias")' in open(app.__file__, encoding="utf-8-sig").read().replace("\r\n", "\n")
    assert app._p_dado_em_pasta("x", windows=False, ambiente={"GRIDCO_CACHE_DIR": "/some"}) == app._p_dado("x")
    assert app._p_dado_em_pasta("x", windows=True, ambiente={"GRIDCO_DADOS_DIR": "D:/estado"}) == app._p_dado("x")
    pc = app._p_dado_em_pasta("x", windows=True, ambiente={})
    assert pc.startswith(tempfile.gettempdir()) and "OneDrive" not in pc
    assert "provas_ocorrencias" not in json.dumps(sorted(app._persist_registry()))
