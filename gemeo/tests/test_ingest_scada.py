# gemeo/tests/test_ingest_scada.py
"""Fonte `scada`: o SCADA da Grid lido pela Plataforma de Performance (30/11/2026, Levi: "ok, começa com Irecê 2 e CPP100,
com o aviso"). HTTP de mentira e banco de verdade. O que estes testes seguram:
  1. a Irecê 2 inteira (inversores do de-para do config + estacao) e a CPP100 so nos inversores, nos INV_N da SunOp;
  2. o carimbo com fuso (-03:00) e o unico aceito — o "Z" falso da rota dos trackers nao se repete;
  3. madrugada nao e falha: fora da janela nao pergunta nem registra; a 1a volta do dia reconcilia 24 h;
  4. 401/403/5xx abrem o disjuntor, e um 200 sem `inversores` e erro em voz alta."""
import datetime as dt
import shutil
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from semear import limpar_tudo  # noqa: E402
from gemeo.core import db  # noqa: E402
from gemeo.core.modelos import UsinaRef  # noqa: E402
from gemeo.ingest import runner, scada  # noqa: E402

UTC = dt.timezone.utc
DEPARA = {f"inversor-{i:02d}": f"Inversor 1.{i}" for i in range(1, 11)}


class Resp:
    def __init__(self, status=200, corpo=None):
        self.status_code, self._corpo = status, corpo

    def json(self):
        return self._corpo


class Http:
    def __init__(self, resp):
        self.resp, self.pedidos = resp, []

    def get(self, url, headers=None, params=None, timeout=None):
        self.pedidos.append({"url": url, "headers": headers, "params": params})
        return self.resp


def _cfg(**det):
    return types.SimpleNamespace(senha_app="segredo", plataforma_url="http://plat:5050", sobreposicao_min=30,
                                 usinas_detalhe=det or {"Irece 2": {"fonte": "scada", "fonte_ref": "irece_2", "inversores": DEPARA},
                                                        "CPP100": {"fonte": "sunop", "scada_ref": "cpp_100"}})


def _ts(dia, hhmm):
    return f"{dia}T{hhmm}:00-03:00"


def payload(dia="2026-11-30"):
    return {"pid": "irece_2", "inversores": {"Inversor 1.1": [[_ts(dia, "12:00"), 250.0], [_ts(dia, "12:05"), 251.0]],
                                             "Inversor 1.2": [[_ts(dia, "12:00"), 240.0], [_ts(dia, "12:05"), None]],
                                             "Inversor 9.9": [[_ts(dia, "12:00"), 1.0]]},
            "codigos": {"Inversor 1.1": {"scada": "inversor-01", "sunop": None},
                        "Inversor 1.2": {"scada": "renomeado-02", "sunop": None}},     # o supervisorio renomeou: vale o nome
            "estacao": {"poa": [[_ts(dia, "12:00"), 900.0]], "ghi": [[_ts(dia, "12:00"), -999.0]],   # -999: sensor, nao sol
                        "temp_modulo": [], "temp_ar": [[_ts(dia, "12:00"), 31.0]]}}


@pytest.fixture
def irece(conn):
    limpar_tudo(conn)
    with conn.cursor() as cur:
        cur.execute("INSERT INTO usina (codigo, nome, fonte, fonte_ref, tz) VALUES ('Irece 2','Irece 2','scada','irece_2','America/Bahia') RETURNING id")
        uid = cur.fetchone()[0]
    conn.commit()
    u = UsinaRef(uid, "Irece 2", "scada", "irece_2", "America/Bahia")
    yield u
    limpar_tudo(conn)


@pytest.fixture
def cpp(conn):
    """A CPP100 como a SunOp a deixou: INV_N, a estacao e um tracker."""
    limpar_tudo(conn)
    with conn.cursor() as cur:
        cur.execute("INSERT INTO usina (codigo, nome, fonte, fonte_ref, tz) VALUES ('CPP100','CPP100','sunop','CPP100','America/Belem') RETURNING id")
        uid = cur.fetchone()[0]
        ids = {}
        for tipo, cod in (("inversor", "INV_1"), ("inversor", "INV_3"), ("estacao", "ESTM"), ("tracker", "TRK_1"),
                          ("string", "INV_1.I_PV1"), ("string", "INV_3.I_PV2")):
            cur.execute("INSERT INTO equipamento (usina_id, tipo, codigo_fonte) VALUES (%s,%s,%s) RETURNING id", (uid, tipo, cod))
            ids[cod] = cur.fetchone()[0]
    conn.commit()
    yield UsinaRef(uid, "CPP100", "sunop", "CPP100", "America/Belem"), ids
    limpar_tudo(conn)


def _equip(conn, uid):
    with conn.cursor() as cur:
        cur.execute("SELECT tipo, codigo_fonte, nome_exibicao, id FROM equipamento WHERE usina_id=%s ORDER BY id", (uid,))
        return cur.fetchall()


# ── as pecas puras ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_chave_no_scada_e_a_da_usina_ou_a_do_config():
    cfg = _cfg()
    assert scada.scada_ref(cfg, UsinaRef(1, "Irece 2", "scada", "irece_2", "America/Bahia")) == "irece_2"
    assert scada.scada_ref(cfg, UsinaRef(2, "CPP100", "sunop", "CPP100", "America/Belem")) == "cpp_100"
    assert scada.scada_ref(cfg, UsinaRef(3, "MRO100", "sunop", "MRO100", "America/Belem")) is None


def test_o_carimbo_precisa_do_fuso():
    assert scada.ts_utc("2026-11-30T12:05:00-03:00") == dt.datetime(2026, 11, 30, 15, 5, tzinfo=UTC)
    with pytest.raises(ValueError):
        scada.ts_utc("2026-11-30T12:05:00")                     # sem fuso nao se supoe nada


def test_os_dias_sao_os_das_usinas_no_supervisorio():
    ini, fim = dt.datetime(2026, 11, 30, 2, 0, tzinfo=UTC), dt.datetime(2026, 11, 30, 3, 30, tzinfo=UTC)   # 23:00 a 00:30
    assert scada.dias_da_janela(ini, fim) == [dt.date(2026, 11, 29), dt.date(2026, 11, 30)]


# ── a Irece 2: inversores e estacao ─────────────────────────────────────────────────────────────────────────────────
def test_descobrir_cria_a_estacao_e_os_inversores_do_de_para_sem_pedido(conn, irece):
    http = Http(Resp(500))
    ing = scada.IngestorScada(_cfg(), conn, [irece], http=http)
    ing.descobrir(irece)
    ing.descobrir(irece)                                           # idempotente
    eqs = _equip(conn, irece.id)
    assert http.pedidos == []
    assert [(t, c) for t, c, _n, _i in eqs if t == "estacao"] == [("estacao", "ESTM")]
    invs = {c: n for t, c, n, _i in eqs if t == "inversor"}
    assert invs == DEPARA                                          # nome_exibicao = o do cadastro (o kWp casa por ele)


def test_buscar_le_a_rota_com_o_segredo_e_grava_o_que_cabe_na_janela(conn, irece):
    http = Http(Resp(200, payload()))
    ing = scada.IngestorScada(_cfg(), conn, [irece], http=http)
    ing.descobrir(irece)
    ini, fim = dt.datetime(2026, 11, 30, 15, 0, tzinfo=UTC), dt.datetime(2026, 11, 30, 15, 30, tzinfo=UTC)
    b = ing.buscar(irece, ini, fim)
    p = http.pedidos[0]
    assert p["url"] == "http://plat:5050/api/gemeo/scada/irece_2" and p["headers"]["X-Gemeo-Senha"] == "segredo"
    assert p["params"] == {"ini": "2026-11-30", "fim": "2026-11-30"} and b.n_requisicoes == 1
    ids = {c: i for _t, c, _n, i in _equip(conn, irece.id)}
    got = sorted((e, m, ts.strftime("%H:%M"), v) for e, m, ts, v in b.leituras)
    # 12:00 de Irece = 15:00Z, a borda aberta da janela: fica de fora; 12:05 entra. O 1.2 casou pelo nome; o 9.9 nao casa
    assert got == [(ids["inversor-01"], "p_ac", "15:05", 251.0)]
    b = ing.buscar(irece, ini - dt.timedelta(minutes=1), fim)
    got = sorted((e, m, ts.strftime("%H:%M"), v) for e, m, ts, v in b.leituras)
    assert got == sorted([(ids["inversor-01"], "p_ac", "15:00", 250.0), (ids["inversor-01"], "p_ac", "15:05", 251.0),
                          (ids["inversor-02"], "p_ac", "15:00", 240.0),
                          (ids["ESTM"], "poa", "15:00", 900.0), (ids["ESTM"], "temp_ar", "15:00", 31.0)])


# ── a CPP100: so os inversores, nos INV_N da SunOp ──────────────────────────────────────────────────────────────────
def test_a_hibrida_grava_so_inversores_nos_equipamentos_da_sunop(conn, cpp):
    u, ids = cpp
    corpo = {"inversores": {"Inversor 1.1": [[_ts("2026-11-30", "12:00"), 300.0]],
                            "Inversor 2.1": [[_ts("2026-11-30", "12:00"), 310.0]],
                            "Inversor 7.2": [[_ts("2026-11-30", "12:00"), 1.0]]},
             "codigos": {"Inversor 1.1": {"scada": "1", "sunop": "INV_1"}, "Inversor 2.1": {"scada": "3", "sunop": "INV_3"},
                         "Inversor 7.2": {"scada": "14", "sunop": "INV_14"}},
             "estacao": {"poa": [[_ts("2026-11-30", "12:00"), 900.0]]}}
    http = Http(Resp(200, corpo))
    ing = scada.IngestorScada(_cfg(), conn, [u], http=http)
    antes = _equip(conn, u.id)
    ing.descobrir(u)
    assert _equip(conn, u.id) == antes                             # nada novo: os inversores sao os da SunOp
    b = ing.buscar(u, dt.datetime(2026, 11, 30, 14, 0, tzinfo=UTC), dt.datetime(2026, 11, 30, 16, 0, tzinfo=UTC))
    assert http.pedidos[0]["url"].endswith("/api/gemeo/scada/cpp_100")
    assert sorted((e, m, v) for e, m, _t, v in b.leituras) == sorted([(ids["INV_1"], "p_ac", 300.0), (ids["INV_3"], "p_ac", 310.0)])
    # a estacao e o tracker seguem na SunOp: nada deles aqui, e o INV_14 que o gemeo nao tem fica contado, nao inventado


def test_a_hibrida_grava_as_strings_nas_da_sunop(conn, cpp, capsys):
    """07/12/2026, Levi: "Não tem string do CPP100 no SCADA?". A string n do supervisorio e o I_PVn da SunOp (o par da
    tabela de strings da Athon): vai para a INV_N.I_PVn que a SunOp criou; a que o gemeo nao tem fica contada."""
    u, ids = cpp
    corpo = {"inversores": {"Inversor 1.1": [[_ts("2026-11-30", "12:00"), 300.0]]},
             "codigos": {"Inversor 1.1": {"scada": "1", "sunop": "INV_1"}, "Inversor 2.1": {"scada": "3", "sunop": "INV_3"}},
             "strings": {"Inversor 1.1": {"1": [[_ts("2026-11-30", "12:00"), 9.5], [_ts("2026-11-30", "12:05"), None]],
                                          "2": [[_ts("2026-11-30", "12:00"), 9.4]]},
                         "Inversor 2.1": {"2": [[_ts("2026-11-30", "12:00"), 8.0], [_ts("2026-11-30", "10:00"), 7.0]]}}}
    ing = scada.IngestorScada(_cfg(), conn, [u], http=Http(Resp(200, corpo)))
    b = ing.buscar(u, dt.datetime(2026, 11, 30, 14, 0, tzinfo=UTC), dt.datetime(2026, 11, 30, 16, 0, tzinfo=UTC))
    sid = {cod: ids[cod] for cod in ("INV_1.I_PV1", "INV_3.I_PV2")}
    assert sorted((e, m, v) for e, m, _t, v in b.leituras) == sorted([
        (ids["INV_1"], "p_ac", 300.0), (sid["INV_1.I_PV1"], "i_string", 9.5), (sid["INV_3.I_PV2"], "i_string", 8.0)])
    assert "INV_1.I_PV2" in capsys.readouterr().out          # a string que a SunOp nunca criou: contada, nao inventada
    # na `scada` (a Irece 2) as strings nao entram: o gemeo nao tem string dela
    leit, _ = scada.leituras_da_resposta(corpo, {"INV_1": 1}, {}, None, dt.datetime(2026, 11, 30, 14, 0, tzinfo=UTC),
                                         dt.datetime(2026, 11, 30, 16, 0, tzinfo=UTC), False, por_string={"INV_1.I_PV1": 9})
    assert all(m == "p_ac" for _e, m, _t, _v in leit)


# ── o disjuntor e o corpo errado ────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("status, abre", [(401, True), (403, True), (500, True), (429, True), (404, False)])
def test_erros_da_plataforma(conn, irece, status, abre):
    ing = scada.IngestorScada(_cfg(), conn, [irece], http=Http(Resp(status, {"error": "x"})))
    with pytest.raises(RuntimeError):
        ing.buscar(irece, dt.datetime(2026, 11, 30, 15, tzinfo=UTC), dt.datetime(2026, 11, 30, 16, tzinfo=UTC))
    assert ing.disjuntor.aberto() is abre


def test_um_200_sem_inversores_e_erro_em_voz_alta(conn, irece):
    ing = scada.IngestorScada(_cfg(), conn, [irece], http=Http(Resp(200, {"error": "nao autenticado"})))
    with pytest.raises(RuntimeError, match="sem inversores"):
        ing.buscar(irece, dt.datetime(2026, 11, 30, 15, tzinfo=UTC), dt.datetime(2026, 11, 30, 16, tzinfo=UTC))


def test_sem_segredo_nao_pergunta():
    cfg = _cfg()
    cfg.senha_app = ""
    u = UsinaRef(1, "Irece 2", "scada", "irece_2", "America/Bahia")
    http = Http(Resp(200, payload()))
    ing = scada.IngestorScada(cfg, None, [u], http=http)
    with pytest.raises(RuntimeError, match="GEMEO_SENHA"):
        ing._get(u, dt.date(2026, 11, 30), dt.date(2026, 11, 30))
    assert http.pedidos == []


# ── o ciclo: janela e reconciliacao ─────────────────────────────────────────────────────────────────────────────────
def _runs(conn, uid):
    with conn.cursor() as cur:
        cur.execute("SELECT fonte, status FROM ingest_run WHERE usina_id=%s ORDER BY id", (uid,))
        return cur.fetchall()


def test_de_madrugada_nao_pergunta_nem_registra(conn, irece):
    http = Http(Resp(200, payload()))
    ing = scada.IngestorScada(_cfg(), conn, [irece], http=http)
    assert ing.ciclo(agora=dt.datetime(2026, 11, 30, 9, 0, tzinfo=UTC)) == []      # 06:00 em Irece
    assert ing.ciclo(agora=dt.datetime(2026, 11, 30, 23, 0, tzinfo=UTC)) == []     # 20:00
    assert http.pedidos == [] and _runs(conn, irece.id) == []


def test_a_primeira_volta_do_dia_reconcilia_24h_e_a_seguinte_e_incremental(conn, irece):
    http = Http(Resp(200, payload()))
    ing = scada.IngestorScada(_cfg(), conn, [irece], http=http)
    ing.descobrir(irece)
    ing.ciclo(agora=dt.datetime(2026, 11, 30, 15, 30, tzinfo=UTC))                 # 12:30 em Irece
    assert http.pedidos[0]["params"]["ini"] == "2026-11-27"                         # 1o ciclo: 3 dias (e 24 h cabem)
    assert _runs(conn, irece.id) == [("scada", "ok")]
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM leitura l JOIN equipamento e ON e.id=l.equipamento_id WHERE e.usina_id=%s", (irece.id,))
        assert cur.fetchone()[0] == 5
    ing.ciclo(agora=dt.datetime(2026, 11, 30, 15, 45, tzinfo=UTC))
    assert http.pedidos[1]["params"] == {"ini": "2026-11-30", "fim": "2026-11-30"}  # da marca (15:05Z) menos 30 min
    # no dia seguinte, com a marca ja de hoje, a 1a volta volta 24 h (o arquivo de ontem inteiro: o inversor que falhou
    # numa volta se completa) e a seguinte, nao
    inv = next(i for t, c, _n, i in _equip(conn, irece.id) if c == "inversor-03")
    db.upsert_leituras(conn, [(inv, "p_ac", dt.datetime(2026, 12, 1, 10, 0, tzinfo=UTC), 5.0)])
    ing.ciclo(agora=dt.datetime(2026, 12, 1, 10, 30, tzinfo=UTC))                   # 07:30 em Irece
    assert http.pedidos[2]["params"] == {"ini": "2026-11-30", "fim": "2026-12-01"}
    ing.ciclo(agora=dt.datetime(2026, 12, 1, 10, 45, tzinfo=UTC))
    assert http.pedidos[3]["params"] == {"ini": "2026-12-01", "fim": "2026-12-01"}


def test_reconciliacao_que_nao_trouxe_dado_fica_para_a_volta_seguinte(conn, irece):
    http = Http(Resp(500))
    ing = scada.IngestorScada(_cfg(), conn, [irece], http=http)
    ing.ciclo(agora=dt.datetime(2026, 11, 30, 15, 30, tzinfo=UTC))
    assert _runs(conn, irece.id) == [("scada", "falha")] and ing._reconciliado_em is None


# ── a ligacao no runner ─────────────────────────────────────────────────────────────────────────────────────────────
def _cfg_runner(senha="s"):
    return type("C", (), {"ritmo_min": {"pg": 15, "sunop_fino": 15, "sunop_lento": 60, "cadastro": 30, "scada": 15},
                          "usinas_piloto": ("CPP100", "Irece 2"), "sobreposicao_min": 30, "cache_dir": ".", "sunop_base": "",
                          "sunop_token": "", "lote_pathnames": 600, "teto_sunop_dia": 600, "janela_solar": ("05:40", "18:20"),
                          "bd_api_base": "", "bd_api_token": "", "senha_app": senha, "plataforma_url": "http://127.0.0.1:5050",
                          "usinas_detalhe": {"CPP100": {"fonte": "sunop", "scada_ref": "cpp_100"},
                                             "Irece 2": {"fonte": "scada", "fonte_ref": "irece_2", "tz": "America/Bahia",
                                                         "inversores": DEPARA}}})()


def test_montar_liga_a_fonte_scada_para_a_irece_2_e_a_cpp100():
    us = [UsinaRef(1, "CPP100", "sunop", "CPP100", "America/Belem"), UsinaRef(2, "Irece 2", "scada", "irece_2", "America/Bahia"),
          UsinaRef(3, "MRO100", "sunop", "MRO100", "America/Belem")]
    itens = runner.montar(_cfg_runner(), conn_gemeo=None, conn_fonte=None, usinas=us)
    assert {(r, m) for r, _, m in itens} == {("sunop_fino", 15), ("sunop_lento", 60), ("scada", 15), ("cadastro", 30)}
    sc = next(i for r, i, _ in itens if r == "scada")
    assert sc.fonte == "scada" and [u.codigo for u in sc.usinas] == ["CPP100", "Irece 2"]
    su = next(i for r, i, _ in itens if r == "sunop_fino")
    assert [u.codigo for u in su.usinas] == ["CPP100", "MRO100"]                  # a CPP100 segue na SunOp (ESTM/trackers)
    sem = runner.montar(_cfg_runner(senha=""), conn_gemeo=None, conn_fonte=None, usinas=us)
    assert "scada" not in {r for r, _, _ in sem}


def test_garantir_usinas_antes_da_migracao_nao_derruba_a_coleta(tmp_path):
    """Com o config novo e o banco sem a 0005, o CHECK recusa a Irece 2. Sem o cuidado, a excecao derrubava o
    `gemeo ingest` inteiro — e o systemd o reerguia em laco. As outras usinas seguem; o migrate resolve."""
    pasta = tmp_path / "ate_0004"
    pasta.mkdir()
    for arq in sorted(db.PASTA_MIGRACOES.glob("*.sql")):
        if arq.name < "0005":
            shutil.copy(arq, pasta / arq.name)
    c = db.conectar(tmp_path / "velho.sqlite")
    db.migrar(c, pasta)
    cfg = types.SimpleNamespace(usinas_piloto=("Irece 2", "MRO100"), usinas_detalhe=_cfg_runner().usinas_detalhe)
    assert runner.garantir_usinas(c, cfg) == 1
    assert [u.codigo for u in runner.usinas_do_piloto(c, cfg.usinas_piloto)] == ["MRO100"]
    assert db.migrar(c) == ["0005_fonte_scada.sql"]
    assert runner.garantir_usinas(c, cfg) == 1
    us = {u.codigo: u for u in runner.usinas_do_piloto(c, cfg.usinas_piloto)}
    assert (us["Irece 2"].fonte, us["Irece 2"].fonte_ref, us["Irece 2"].tz) == ("scada", "irece_2", "America/Bahia")
    c.close()
