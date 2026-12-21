# -*- coding: utf-8 -*-
"""As Ocorrências em cards e os filtros novos da lista (Levi, 09/12/2026).

"a planilha que a gente tem hoje de ocorrências, ela já é muito boa. Eu só incluiria filtros. Filtro o quê? De período, de
quando parou, filtro de usina, quando foi em todas as fontes, filtro se é tracker, se é string, filtro do tamanho das
perdas, filtro do que tem OS do que não tem [...] Eu só incluiria agora a visão dos cards". O Kanban do dia segue a régua
do gráfico de trackers: congelou e retomou no dia = desvio; não retomou = parado; a "volta" seguida de nova parada em até
20 min é pulo de ângulo, a mesma parada. Aqui as regras puras do modelo (kbModelo), rodadas no node, e a rota dos desvios.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

TPL = (Path(__file__).resolve().parent.parent / "plataforma" / "templates" / "sala_controle.html").read_text(encoding="utf-8")


def _bloco(ini, fim):
    i = TPL.index(ini)
    return TPL[i:TPL.index(fim, i) + len(fim)]


STUBS = """
const HOJE = '2026-12-09', NOME = {'thopen-pv': 'Thopen · API PV', 'thopen-db': 'Thopen · Banco de dados'};
let SEL = {g: null, u: null};
const semAc = s => String(s || '').normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').toLowerCase();
const isoDe = d => d.toISOString().slice(0, 10);
const natural = (a, b) => String(a).localeCompare(String(b), 'pt-BR', {numeric: true});
const rotN = (n, g) => n, mesAtual = () => '2026-12', pega = () => Promise.resolve({}), ocPinta = () => {};
const US = [{u: 'Altair', g: 'thopen-pv'}, {u: 'Caxambu', g: 'thopen-db'}];
const usinas = () => US;
const FEED = {u: '', f: '', de: '', ate: '', tipo: '', sit: '', os: '', kmin: '', mes: '', vis: 'cards', kdia: '', kmais: {}};
"""


def _node(dd, dv, js):
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    base = STUBS + f"const DD = {json.dumps(dd)}; DD.donoDe = () => null; const D = DD; const feedDados = () => DD;\n"
    base += _bloco("const KB_PULO = ", "\n// a barra do dia")
    p = subprocess.run([node, "-e", base + f"\nconst DV = {json.dumps(dv)};\n" + js], capture_output=True, text=True,
                       encoding="utf-8", timeout=60)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def row(t, ini, fim, dias, dp=40.0, usina="Altair", fonte="pv", pid="7", flags=None, cron=False):
    return {"fonte": fonte, "plant_id": pid, "usina": usina, "tracker": t, "inicio": ini, "fim": fim, "desvio_pico": dp,
            "dias": dias, "flags": flags or [], "cronico": cron, "cliente": "Thopen"}


COLS = ["fonte", "plant_id", "usina", "tracker", "inversor", "dia", "ini", "fim", "horas", "kwh", "desvio", "grau", "pulos",
        "classe_dia"]

RESUMO = """const M = kbModelo(DD, DV, '2026-12'), y = d => M.porDia[d] || {};
const out = {};
M.dias.forEach(d => { const x = M.porDia[d]; out[d] = {par: x.par.map(p => [p.g.t, p.sit]), vinham: x.vinham.map(p => p.g.t),
  des: Object.values(x.des).map(g => [g.t, g.g, g.segs.map(s => [s[0], s[1]]), g.pl, [...g.volta]]), str: Object.values(x.str).map(g => [g.inv, g.ss, Math.round(g.kwd)]),
  strVinham: x.strVinham.length, kw: Object.fromEntries(Object.entries(x.kw).map(([k, v]) => [k, Math.round(v)]))}; });
process.stdout.write(JSON.stringify(out));"""


def test_volta_e_parada_de_novo_em_ate_20_min_e_pulo_e_a_que_retomou_no_dia_e_desvio():
    dd = {"trkRows": [row("TRK1", "2026-12-08 08:00", "2026-12-08 10:00", [["2026-12-08", "08:00", "10:00", 2, 10]]),
                      row("TRK1", "2026-12-08 10:10", "2026-12-08 12:00", [["2026-12-08", "10:10", "12:00", 1.8, 9]])],
          "eps": {}, "subp": {}, "dispOss": []}
    r = _node(dd, {"cols": COLS, "rows": []}, RESUMO)["2026-12-08"]
    assert r["par"] == []
    (d,) = r["des"]
    assert d[0] == "TRK1" and d[2] == [[480, 720]] and d[3] == [600] and d[4] == ["m"]
    assert r["kw"]["d"] == 19


def test_parado_de_varios_dias_conta_no_dia_em_que_parou_e_vem_nos_seguintes():
    dd = {"trkRows": [row("TRK2", "2026-12-07 09:00", "", [["2026-12-07", "09:00", "18:00", 9, 30],
                                                          ["2026-12-08", "06:00", "18:00", 12, 40]])],
          "eps": {}, "subp": {}, "dispOss": []}
    r = _node(dd, {"cols": COLS, "rows": []}, RESUMO)
    assert r["2026-12-07"]["par"] == [["TRK2", "a"]] and r["2026-12-08"]["vinham"] == ["TRK2"]
    assert r["2026-12-08"]["kw"]["p"] == 40


def test_desvio_do_worker_e_o_parado_que_pulou_de_angulo():
    dv = {"cols": COLS, "rows": [
        ["pv", "7", "Altair", "TRK3", "", "2026-12-08", "09:00", "11:00", 2.0, 12.0, 40.0, "severo", [], "severo"],
        ["pv", "7", "Altair", "TRK4", "", "2026-12-08", "08:00", "", 10.0, 50.0, 50.0, "parado", ["09:00"], "severo"],
        ["pg", "23", "Caxambu", "Tracker 06", "", "2026-12-08", "07:40", "09:00", 1.3, 3.0, 12.0, "medio", [], "medio"]]}
    r = _node({"trkRows": [], "eps": {}, "subp": {}, "dispOss": []}, dv, RESUMO)["2026-12-08"]
    assert r["par"] == [["TRK4", "j"]]
    assert sorted(x[0] for x in r["des"]) == ["TRK3", "Tracker 06"]
    assert r["kw"]["d"] == 15 and r["kw"]["p"] == 50


def test_parou_4_h_ou_mais_ate_o_fim_do_dia_e_parado_mesmo_amanhecendo_girando():
    """Levi, 10/12/2026, sobre o desvio longo: "Se ele continuou como parado muda para parado". A parada do pacote que
    foi até o fim do dia e amanheceu girando era desvio; com 4 h ou mais é parado. Com menos, segue desvio."""
    dd = {"trkRows": [row("TRK5", "2026-12-08 13:00", "2026-12-09", [["2026-12-08", "13:00", "18:00", 5, 20]]),
                      row("TRK6", "2026-12-08 15:30", "2026-12-09", [["2026-12-08", "15:30", "18:00", 2.5, 8]])],
          "eps": {}, "subp": {}, "dispOss": []}
    r = _node(dd, {"cols": COLS, "rows": []}, RESUMO)["2026-12-08"]
    assert r["par"] == [["TRK5", "n"]]
    (d,) = r["des"]
    assert d[0] == "TRK6" and d[4] == ["n"]
    assert r["kw"]["p"] == 20 and r["kw"]["d"] == 8


def test_parado_do_worker_sem_pulo_e_o_que_congelou_4_h_ou_mais():
    dv = {"cols": COLS, "rows": [
        ["pv", "7", "Altair", "TRK7", "", "2026-12-08", "13:30", "", 4.5, 22.0, 40.0, "parado", [], "severo"],
        ["pv", "7", "Altair", "TRK4", "", "2026-12-08", "08:00", "", 10.0, 50.0, 50.0, "parado", ["09:00"], "severo"]]}
    r = _node({"trkRows": [], "eps": {}, "subp": {}, "dispOss": []}, dv, RESUMO)["2026-12-08"]
    assert sorted(r["par"]) == [["TRK4", "j"], ["TRK7", "l"]]


# ── A classe é a do worker (régua das ocorrências de 19/12/2026) ───────────────────────────────────────────────────
# Levi, 18/12/2026: tracker parado e atraso severo são dois KPIs que não se misturam. Com o pacote da régua nova
# (`regua_ocorr` → `dd.reguaNova`) os cards não reclassificam: toda linha de parada é PARADO, e o desvio de um
# tracker-dia parado (coluna `classe`) não entra no atraso severo. Em 18/12 eram 720 tracker-dias nas duas colunas.
COLS_N = COLS + ["classe"]


def test_com_a_regua_nova_a_parada_de_um_dia_ja_fechada_segue_parado():
    linha = row("TRK1", "2026-12-08 08:00", "2026-12-08 10:00", [["2026-12-08", "08:00", "10:00", 2, 10]])
    dd = {"trkRows": [dict(linha, estado="voltou")], "eps": {}, "subp": {}, "dispOss": [], "reguaNova": True}
    r = _node(dd, {"cols": COLS_N, "rows": []}, RESUMO)["2026-12-08"]
    assert r["par"] == [["TRK1", "v"]] and r["des"] == [] and r["kw"]["p"] == 10
    # o pacote de antes da régua segue pela conta antiga (a mesma linha era desvio)
    r = _node(dict(dd, reguaNova=False), {"cols": COLS, "rows": []}, RESUMO)["2026-12-08"]
    assert r["par"] == [] and len(r["des"]) == 1


def test_o_desvio_de_um_tracker_dia_parado_nao_entra_no_atraso_severo():
    dd = {"trkRows": [dict(row("TRK2", "2026-12-07 09:00", "2026-12-08 10:00",
                               [["2026-12-07", "09:00", "18:00", 9, 30], ["2026-12-08", "06:00", "10:00", 4, 12]]),
                           estado="voltou")], "eps": {}, "subp": {}, "dispOss": [], "reguaNova": True}
    dv = {"cols": COLS_N, "rows": [
        # o mesmo TRK2 no dia 08, depois de voltar: é da parada, não do atraso severo
        ["pv", "7", "Altair", "TRK2", "", "2026-12-08", "13:00", "15:00", 2.0, 12.0, 40.0, "severo", [], "severo", "parado"],
        ["pv", "7", "Altair", "TRK3", "", "2026-12-08", "09:00", "11:00", 2.0, 7.0, 40.0, "severo", [], "severo", "severo"]]}
    r = _node(dd, dv, RESUMO)
    assert [x[0] for x in r["2026-12-08"]["des"]] == ["TRK3"] and r["2026-12-08"]["kw"]["d"] == 7
    assert r["2026-12-07"]["par"] == [["TRK2", "v"]] and r["2026-12-08"]["vinham"] == ["TRK2"]


def test_a_parada_que_ficou_muda_ou_sem_leitura_nao_e_segue_parado():
    um = lambda t, est, **k: dict(row(t, "2026-12-08 08:00", "", [["2026-12-08", "08:00", "18:00", 10, 20]]),   # noqa: E731
                                  estado=est, **k)
    dd = {"trkRows": [um("TRK1", "em_aberto"), um("TRK2", "sem_comunicacao", sem_com_desde="2026-12-09"),
                      um("TRK3", "sem_noticia", visto_ate="2026-12-08")],
          "eps": {}, "subp": {}, "dispOss": [], "reguaNova": True}
    r = _node(dd, {"cols": COLS_N, "rows": []}, RESUMO)["2026-12-08"]
    assert sorted(r["par"]) == [["TRK1", "a"], ["TRK2", "m"], ["TRK3", "q"]]


def test_filtro_voltaram_so_mostra_quem_voltou_na_regua_nova():
    um = lambda t, est, fim="", **k: dict(row(t, "2026-12-08 08:00", fim, [["2026-12-08", "08:00", "18:00", 10, 20]]),   # noqa: E731
                                          estado=est, **k)
    ep = lambda s, st, fim="": {"s": s, "d0": "2026-12-08", "d1": "2026-12-08", "ini": "2026-12-08 10:00", "antes": False,   # noqa: E731
                                "dias": 1, "kwh": 5, "aberta": st == "em_aberto", "fim": fim, "st": st}
    dd = {"trkRows": [um("TRK1", "em_aberto"), um("TRK2", "sem_comunicacao"), um("TRK3", "sem_noticia"),
                      um("TRK4", "voltou", "2026-12-08 12:00")],
          "eps": {"Altair|Inversor 1": [ep("Ipv1", "sem_noticia"), ep("Ipv2", "a_confirmar"), ep("Ipv3", "voltou", "2026-12-08")]},
          "subp": {}, "dispOss": [], "reguaNova": True}
    js = "FEED.sit = 'volt';\n" + RESUMO
    r = _node(dd, {"cols": COLS_N, "rows": []}, js)["2026-12-08"]
    # até a revisão de 19/12/2026 a parada muda, a sem notícia e a queda a confirmar apareciam em "Voltaram"
    assert r["par"] == [["TRK4", "v"]] and [g[1] for g in r["str"]] == [["Ipv3"]]
    r = _node(dd, {"cols": COLS_N, "rows": []}, "FEED.sit = 'ab';\n" + RESUMO)["2026-12-08"]
    assert r["par"] == [["TRK1", "a"]] and r["str"] == []


def test_o_pulo_que_junta_duas_linhas_fica_com_o_estado_da_ultima():
    a = dict(row("TRK1", "2026-12-08 08:00", "2026-12-08 10:00", [["2026-12-08", "08:00", "10:00", 2, 4]]), estado="voltou")
    b = dict(row("TRK1", "2026-12-08 10:10", "", [["2026-12-08", "10:10", "18:00", 8, 16]]), estado="sem_comunicacao")
    dd = {"trkRows": [a, b], "eps": {}, "subp": {}, "dispOss": [], "reguaNova": True}
    r = _node(dd, {"cols": COLS_N, "rows": []}, RESUMO)["2026-12-08"]
    assert r["par"] == [["TRK1", "m"]]                       # era "a" (segue parado): o estado ficava o da primeira


def _os_inv(folio, cos=None, **k):
    o = {"folio": folio, "ini": "2026-12-05T16:40:00", "fim": "2026-12-06T09:00:00", "aberta": False, "h_solar": 3.0,
         "kwh": 120.0, "tipos": ["Corretiva Emergencial"], "escopo": [{"usina": "Altair", "rotulo": "Inversor 7.1"}]}
    if cos is not None:
        o["cos"] = cos
    return dict(o, **k)


COS_JS = """const esc = s => String(s), dm = s => s.slice(8, 10) + '/' + s.slice(5, 7);
const inv = kbModelo(DD, DV, '2026-12').porDia['2026-12-05'].inv;
console.log(JSON.stringify({inv: inv.map(e => [e.os, e.cos === undefined ? 'sem a chave' : e.cos.length]),
  html: inv.map(e => [kbCos(e.cos, '/nexus'), kbCos(e.cos, null)])}));"""


def test_card_de_inversor_desligado_leva_a_ocorrencia_do_cos_com_o_link():
    """Levi, 10/12/2026: "na coluna de desligados, liga com a ocorrência do COS [...] Se tiver ocorrência, a gente
    linka". O link abre o Console do COS no Nexus com a ocorrência; fora do Nexus fica só o texto."""
    cos = [{"registro": "reg 1", "por": "os", "tipo": "desligamento de inversor", "ini": "2026-12-05T16:28:00",
            "fim": "2026-12-06T08:25:00", "aberta": False}]
    r = _node({"trkRows": [], "eps": {}, "subp": {}, "dispOss": [_os_inv(21471, cos)]}, None, COS_JS)
    assert r["inv"] == [["21471", 1]]
    (no_nexus, fora), = r["html"]
    assert 'href="/nexus/t/cos/console?registro=reg%201"' in no_nexus
    assert "desligamento de inversor" in no_nexus and "05/12 16:28" in no_nexus and "06/12 08:25" in no_nexus
    assert "<a" not in fora and "Ocorrência do COS" in fora


def test_card_de_inversor_sem_ocorrencia_diz_e_o_pacote_antigo_nao_diz_nada():
    aberta = [{"registro": "r2", "por": "ativo", "tipo": "desligamento de inversor", "ini": "2026-12-05T07:00:00",
               "fim": None, "aberta": True}]
    dd = {"trkRows": [], "eps": {}, "subp": {},
          "dispOss": [_os_inv(1, []), _os_inv(2), _os_inv(3, aberta), _os_inv(-305419896, aberta)]}
    r = _node(dd, None, COS_JS)
    # a ocorrência da Thopen sem OS vem com o folio negativo: não é nº de OS, o card não o mostra
    assert r["inv"] == [["1", 0], ["2", "sem a chave"], ["3", 1], ["", 1]]
    assert "Sem ocorrência no COS" in r["html"][0][0]
    assert r["html"][1] == ["", ""]
    assert "em aberto" in r["html"][2][0] and "pelo ativo" in r["html"][2][0]


def test_strings_dividem_a_perda_pelos_dias_e_o_card_e_do_dia_em_que_caiu():
    dd = {"trkRows": [], "subp": {}, "dispOss": [], "eps": {"Altair|Inversor 5.1": [
        {"s": "Ipv3", "d0": "2026-12-07", "d1": "2026-12-08", "ini": "2026-12-07 10:12", "antes": False, "dias": 2, "kwh": 30,
         "aberta": True, "fim": ""}]}}
    r = _node(dd, {"cols": COLS, "rows": []}, RESUMO)
    assert r["2026-12-07"]["str"] == [["Inversor 5.1", ["Ipv3"], 15]]
    assert r["2026-12-08"]["str"] == [] and r["2026-12-08"]["strVinham"] == 1 and r["2026-12-08"]["kw"]["s"] == 15


def test_filtros_de_fonte_tipo_e_perda_minima():
    dd = {"trkRows": [], "subp": {}, "dispOss": [], "eps": {"Altair|Inversor 1": [
        {"s": "Ipv1", "d0": "2026-12-08", "d1": "2026-12-08", "ini": "2026-12-08 10:00", "antes": False, "dias": 1, "kwh": 5,
         "aberta": False, "fim": "2026-12-08 12:00"}]}}
    dv = {"cols": COLS, "rows": [
        ["pv", "7", "Altair", "TRK3", "", "2026-12-08", "09:00", "11:00", 2.0, 12.0, 40.0, "severo", [], "severo"],
        ["pg", "23", "Caxambu", "Tracker 06", "", "2026-12-08", "07:40", "09:00", 1.3, 3.0, 12.0, "medio", [], "medio"]]}
    js = "const res = [];\n"
    for filtro in ({"f": "banco"}, {"tipo": "s"}, {"kmin": "10"}):
        js += ("Object.assign(FEED, {f: '', tipo: '', kmin: ''}, %s);\n" % json.dumps(filtro)
               + "{ const M = kbModelo(DD, DV, '2026-12'), x = M.porDia['2026-12-08'];"
               + " res.push([Object.values(x.des).map(g => g.t).sort(), Object.values(x.str).map(g => g.inv), M.verT, M.verS]); }\n")
    r = _node(dd, dv, js + "process.stdout.write(JSON.stringify(res));")
    assert r[0] == [["Tracker 06"], [], True, True]            # só a fonte "Banco": a Caxambu
    assert r[1] == [[], ["Inversor 1"], False, True]           # só strings
    assert r[2] == [["TRK3"], [], True, True]                  # perda a partir de 10 kWh


def test_rota_dos_desvios_publicados_pelo_worker(tmp_path, monkeypatch):
    import app
    monkeypatch.setattr(app, "_p_cache", lambda nome: str(tmp_path / nome))
    app._falhas_desv_mem.clear()
    pac = {"periodo": ["2026-12-01", "2026-12-09"], "gerado_em": "2026-12-09 18:00",
           "trackers": {"rows": [], "desvios": [["pv", "7", "Altair", "TRK3", "", "2026-12-08", "09:00", "11:00", 2.0, 12.0,
                                                 40.0, "severo", [], "severo"]]}}
    app._falhas_publicar("2026-12", pac, ["2026-12"])
    # o pacote não leva os desvios (a Sala lê o pacote a cada volta); eles vão para o arquivo à parte
    assert "desvios" not in json.loads((tmp_path / "falhas_2026-12.json").read_text(encoding="utf-8"))["trackers"]
    with app.app.test_client() as c:
        with c.session_transaction() as s:
            s["auth"] = True
        j = c.get("/api/painel/falhas/desvios?mes=2026-12").get_json()
        assert j["cols"][11] == "grau" and j["rows"][0][3] == "TRK3"
        assert c.get("/api/painel/falhas/desvios?mes=2026-11").get_json() == {"pronto": False, "mes": "2026-11", "rows": []}
        assert c.get("/api/painel/falhas/desvios?mes=dez").status_code == 400
