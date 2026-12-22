# -*- coding: utf-8 -*-
"""Os avisos do TEMPO REAL no sino e no pop-up do Nexus (08/12/2026).

Levi: "Ficou muita notificação [...] a minha ideia é mais ter ali o tempo real [...] só ia aparecendo as novas [...] um
pop-up [...] tal tracker parou". Escolhas dele: só tracker parado e string sem corrente; a volta só no sino. O sino de antes
somava, para uma pessoa, 84 usinas e 724 ocorrências desde 16/11. Agora: o que COMEÇOU HOJE no pacote de falhas, um aviso
por usina a cada publicação em que aparece (`sala_controle.Avisos`, rota `/api/sala/avisos`).
"""
import json
import os
from datetime import datetime, timedelta

import pytest

import app
import sala_controle as S

HOJE = "2026-12-08"
ONTEM = "2026-12-07"


def _ep(usina, inv, s, d0, ini, fim=None, plant_id="P1"):
    return {"usina": usina, "plant_id": plant_id, "inversor": inv, "string": s, "d0": d0, "d1": HOJE, "inicio": ini,
            "fim": fim}


def _trk(usina, t, ini, fim=None, **k):
    return {"usina": usina, "plant_id": "P1", "tracker": t, "inversor": "Inversor 1.1", "inicio": ini, "fim": fim, **k}


def test_o_parado_ate_o_fim_de_ontem_nao_e_novo_hoje():
    # o formato real do pacote de dezembro: Aparecida 3, Tracker 64, 07/12 09:10, fim "2026-12-08" (parado até o fim do sol)
    rows = [_trk("Aparecida 3", "Tracker 64", "2026-12-07 09:10", "2026-12-08"),
            _trk("Aparecida 3", "Tracker 65", "2026-12-07 09:10", None),
            _trk("Aparecida 3", "Tracker 66", "2026-12-07 09:10", "2026-12-07 10:30"),     # voltou ontem
            _trk("Aparecida 3", "Tracker 67", "2026-12-06 09:10", "2026-12-07")]           # outro dia
    assert S.parados_no_fim_do_dia(rows, ONTEM) == {("Aparecida 3", "Tracker 64"), ("Aparecida 3", "Tracker 65")}


def test_so_o_que_comecou_hoje_e_cada_tracker_uma_vez():
    pac = {"strings": {"episodios": [
        _ep("Usina A", "Inversor 2.1", "3", HOJE, "2026-12-08 09:40"),
        _ep("Usina A", "Inversor 2.1", "3", HOJE, "2026-12-08 13:00", "2026-12-08 13:50"),  # 2º episódio da mesma string
        _ep("Usina A", "Inversor 2.1", "7", "2026-12-02", "2026-12-02 08:00"),             # vem de antes: não é de hoje
        _ep("Usina B", "Inversor 1.1", "1", HOJE, "2026-12-08 10:00", "2026-12-08 11:00")]},
        "trackers": {"rows": [
            _trk("Aparecida 3", "Tracker 28", "2026-12-08 06:50", "2026-12-08 10:30"),
            _trk("Aparecida 3", "Tracker 28", "2026-12-08 10:30", None),                   # mesmo tracker, 2 episódios
            _trk("Aparecida 3", "Tracker 64", "2026-12-08 06:50", None),                   # parado desde ontem
            _trk("Aparecida 3", "Tracker 70", "2026-12-08 07:00", None, cronico=True),
            _trk("Jacundá 1", "Tracker 3", "2026-12-08 07:00", None, sem_com_desde="2026-11-28"),
            _trk("Aparecida 3", "Tracker 9", "2026-12-07 07:00", None)]}}
    oc = S.ocorrencias_de_hoje(pac, HOJE, trk_ontem={("Aparecida 3", "Tracker 64")})
    assert set(oc) == {"s|Usina A|Inversor 2.1|3|2026-12-08", "s|Usina B|Inversor 1.1|1|2026-12-08",
                       "t|Aparecida 3|Tracker 28|2026-12-08"}
    assert oc["s|Usina A|Inversor 2.1|3|2026-12-08"] == {"tipo": "s", "usina": "Usina A", "inversor": "Inversor 2.1",
                                                          "item": "3", "inicio": "2026-12-08 09:40", "aberta": True,
                                                          "voltou": False,      # a volta provada (19/12/2026)
                                                          "pids": ["P1"], "fim": "2026-12-08 13:50"}   # 22/12/2026
    assert oc["t|Aparecida 3|Tracker 28|2026-12-08"]["aberta"] is True
    assert oc["t|Aparecida 3|Tracker 28|2026-12-08"]["inicio"] == "2026-12-08 06:50"
    assert oc["s|Usina B|Inversor 1.1|1|2026-12-08"]["aberta"] is False


def test_a_planta_separada_sai_com_o_nome_dela():
    pac = {"strings": {"episodios": [_ep("Barretos", "Inversor 1.1", "2", HOJE, "2026-12-08 09:00", plant_id="297415")]}}
    assert list(S.ocorrencias_de_hoje(pac, HOJE, plantas={"297415": "Barretos 2"})) == ["s|Barretos 2|Inversor 1.1|2|2026-12-08"]


def test_no_dia_1_a_string_que_vinha_do_mes_anterior_nao_e_nova():
    ant = [_ep("Usina A", "Inversor 1.1", "4", "2026-11-20", "2026-11-20 08:00") | {"d1": "2026-11-30"},
           _ep("Usina A", "Inversor 1.1", "5", "2026-11-20", "2026-11-20 08:00", "2026-11-30 12:00") | {"d1": "2026-11-30"}]
    str_ontem = S.strings_abertas_no_fim_do_mes(ant, "2026-11-30")
    assert str_ontem == {("Usina A", "Inversor 1.1", "4")}
    pac = {"strings": {"episodios": [_ep("Usina A", "Inversor 1.1", "4", "2026-12-01", "2026-12-01 06:10"),
                                     _ep("Usina A", "Inversor 1.1", "5", "2026-12-01", "2026-12-01 09:10")]}}
    assert list(S.ocorrencias_de_hoje(pac, "2026-12-01", str_ontem=str_ontem)) == ["s|Usina A|Inversor 1.1|5|2026-12-01"]


def _oc(*itens):
    """("s"|"t", usina, inversor, item, inicio, aberta) → o dicionário do `ocorrencias_de_hoje`."""
    out = {}
    for tipo, u, inv, item, ini, ab in itens:
        k = f"s|{u}|{inv}|{item}|{HOJE}" if tipo == "s" else f"t|{u}|{item}|{HOJE}"
        out[k] = {"tipo": tipo, "usina": u, "inversor": inv, "item": item, "inicio": f"{HOJE} {ini}", "aberta": ab}
    return out


def test_a_primeira_vez_so_semeia_e_depois_um_aviso_por_usina(tmp_path):
    av = S.Avisos(str(tmp_path / "sala_avisos.json"))
    t0 = datetime(2026, 12, 8, 9, 0)
    base = _oc(("t", "Usina A", "Inversor 1.1", "Tracker 5", "07:00", True))
    assert av.atualizar(base, HOJE, ["2026-12", 1.0], t0) == 0                      # a subida não avisa o que já estava lá
    assert av.depois_de(None) == {"seq": 0, "dia": HOJE, "avisos": []}
    assert av.atualizar(base, HOJE, ["2026-12", 1.0], t0) == 0                      # mesma publicação: nem compara
    nova = dict(base, **_oc(("t", "Usina A", "Inversor 1.1", "Tracker 12", "08:40", True),
                            ("t", "Usina A", "Inversor 1.1", "Tracker 9", "08:50", True),
                            ("s", "Usina A", "Inversor 2.1", "13", "08:30", True),
                            ("s", "Usina A", "Inversor 2.1", "4", "08:35", True),
                            ("s", "Usina B", "Inversor 1.1", "1", "09:10", True),
                            ("s", "Usina C", "Inversor 1.1", "2", "09:00", False)))      # já voltou: não é notícia
    assert av.atualizar(nova, HOJE, ["2026-12", 2.0], t0.replace(minute=30)) == 2
    l = av.depois_de(0)["avisos"]
    assert [(a["id"], a["tipo"], a["usina"]) for a in l] == [(1, "parou", "Usina A"), (2, "parou", "Usina B")]
    assert l[0]["trackers"] == ["Tracker 9", "Tracker 12"] and l[0]["trk"] == ["Tracker 9", "Tracker 12"]
    assert l[0]["strings"] == [{"inversor": "Inversor 2.1", "strings": ["4", "13"]}] and l[0]["inv"] == ["Inversor 2.1"]
    assert l[0]["inicio"] == f"{HOJE} 08:30" and l[0]["em"] == "2026-12-08 09:30"
    assert av.depois_de(1)["avisos"] == l[1:]


def test_a_volta_so_do_que_foi_avisado_e_parar_de_novo_avisa(tmp_path):
    av = S.Avisos(str(tmp_path / "sala_avisos.json"))
    t = datetime(2026, 12, 8, 9, 0)
    av.atualizar(_oc(("t", "Usina A", "", "Tracker 1", "07:00", True)), HOJE, [1], t)            # semeia
    pub2 = _oc(("t", "Usina A", "", "Tracker 1", "07:00", True), ("t", "Usina A", "", "Tracker 2", "08:00", True))
    assert av.atualizar(pub2, HOJE, [2], t) == 1
    pub3 = _oc(("t", "Usina A", "", "Tracker 1", "07:00", False), ("t", "Usina A", "", "Tracker 2", "08:00", False))
    # o "voltou" só sai com a chave fechada em DUAS publicações seguidas (19/12/2026: 13 dos 29 "voltou" de 16 a 18/12
    # eram falsos; Ipixuna do Pará, Inv 2.5 string 10, "voltou" 11:27 e parou 12:08)
    assert av.atualizar(pub3, HOJE, [3], t) == 0
    assert av.atualizar(pub3, HOJE, [4], t) == 1                                                 # só o 2 foi avisado
    v = av.depois_de(1)["avisos"]
    assert [(a["tipo"], a["trackers"]) for a in v] == [("voltou", ["Tracker 2"])]
    pub4 = _oc(("t", "Usina A", "", "Tracker 1", "07:00", False), ("t", "Usina A", "", "Tracker 2", "08:00", True))
    assert av.atualizar(pub4, HOJE, [5], t) == 1
    assert av.depois_de(2)["avisos"][0]["tipo"] == "parou"


def test_no_dia_novo_tudo_o_que_comeca_e_novo_e_o_velho_sai_depois_de_3_dias(tmp_path):
    av = S.Avisos(str(tmp_path / "sala_avisos.json"))
    av.atualizar({}, "2026-12-04", [1], datetime(2026, 12, 4, 6, 0))
    assert av.atualizar(_oc(("t", "Usina A", "", "Tracker 1", "07:00", True)) | {}, "2026-12-04", [2],
                        datetime(2026, 12, 4, 7, 30)) == 1
    oc = {k.replace(HOJE, "2026-12-08"): v for k, v in _oc(("t", "Usina A", "", "Tracker 1", "07:00", True)).items()}
    assert av.atualizar(oc, HOJE, [3], datetime(2026, 12, 8, 7, 30)) == 1
    d = av.depois_de(None)
    assert d["seq"] == 2 and [a["id"] for a in d["avisos"]] == [2]                       # o de 04/12 saiu (mais de 3 dias)


@pytest.fixture
def cli(tmp_path, monkeypatch):
    agora = datetime.now()
    mes, hoje = agora.strftime("%Y-%m"), agora.strftime("%Y-%m-%d")
    arq = tmp_path / f"falhas_{mes}.json"
    pac = {"strings": {"rows": [{"dia": hoje}], "episodios": []},
           "trackers": {"rows": [_trk("Usina A", "Tracker 1", f"{hoje} 06:30")]}}

    def publicar(p, n):
        arq.write_text(json.dumps(p), encoding="utf-8")
        os.utime(arq, (1_000_000 + n, 1_000_000 + n))
    publicar(pac, 1)
    monkeypatch.setattr(app, "_SALA_AVISOS", S.Avisos(str(tmp_path / "sala_avisos.json")))
    monkeypatch.setattr(app, "_falhas_arquivo", lambda m: str(arq) if m == mes else str(tmp_path / "nao.json"))
    monkeypatch.setattr(app, "_falhas_bytes", lambda m: arq.read_bytes() if m == mes else None)
    monkeypatch.setitem(app._sala_pacote_mem, "marca", None)
    monkeypatch.setitem(app._ENTRADA_TR_CACHE, "data", {"grupos": []})
    app.app.config["TESTING"] = True
    with app.app.test_client() as c:
        c.publicar, c.pac, c.hoje = publicar, pac, hoje
        yield c


def test_rota_semeia_e_depois_avisa_o_que_entrou_na_publicacao_nova(cli):
    r = cli.get("/api/sala/avisos").get_json()
    assert r == {"ok": True, "seq": 0, "dia": cli.hoje, "avisos": []}
    cli.pac["trackers"]["rows"].append(_trk("Usina A", "Tracker 7", f"{cli.hoje} 09:10"))
    cli.publicar(cli.pac, 2)
    r = cli.get("/api/sala/avisos?desde=0").get_json()
    assert r["ok"] and r["seq"] == 1 and [(a["usina"], a["trackers"]) for a in r["avisos"]] == [("Usina A", ["Tracker 7"])]
    assert cli.get("/api/sala/avisos?desde=1").get_json()["avisos"] == []
    assert cli.get("/api/sala/avisos?desde=x").status_code == 400


def test_rota_espera_a_entrada_montada_para_nao_trocar_o_nome_da_planta(cli, monkeypatch):
    monkeypatch.setitem(app._ENTRADA_TR_CACHE, "data", None)
    assert cli.get("/api/sala/avisos").get_json()["seq"] == 0
    assert not os.path.exists(app._SALA_AVISOS.caminho)                 # nem semeou: compara quando a Entrada chegar


def test_a_ponte_do_nexus_le_os_avisos():
    import leitura_nexus as L
    assert L.permitido("GET", "/api/sala/avisos") and L.permitido_gestor("GET", "/api/sala/avisos")
    assert not L.permitido("POST", "/api/sala/avisos")
