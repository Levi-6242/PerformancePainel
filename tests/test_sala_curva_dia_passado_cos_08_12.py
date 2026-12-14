# -*- coding: utf-8 -*-
"""A curva por string do DIA QUE PASSOU pelo histórico do logger do COS (Levi, 08/12/2026).

"Pq tem várias UFVs que não conseguimos ver dados de ontem na parte de potência da sala de controle? Conserte! Os dados
de strings do COS ficam guardados por até 90 dias!". A Morada Nova de 07/12 dizia "Sem curva por string deste inversor
neste dia" em todo inversor. Medido no servidor às 10:23: a API PV respondeu `motivo_api` "cota_api" (a cota histórica
da conta na reserva) e a reserva em potência com o token vencido em 30/11; o logger do COS só era usado com as strings
conferidas AGORA, e a conferência nunca tinha concluído nesta usina (das 141 da API PV, 15 tinham conferência guardada).

A regra nova roda de verdade aqui (no node), com o COS e a fonte de mentira:
- o dia que passou vale pelo logger com a ligação pelo nome; a conferência de agora inconclusiva (de noite) não segura;
- não vale quando as duas leituras DISCORDARAM, agora ou na última comparação guardada (a Rodrigues 1);
- hoje era só com as strings conferidas (a regra de 17/11) até 11/12/2026, quando o Levi mandou a curva vir do logger
  sempre que o COS a tem: hoje vale como o dia que passou (test_sala_curva_logger_sempre_11_12.py);
- sem curva, a tela diz o porquê (a cota da API PV, o token da reserva, o que faltou no COS).
"""
import json
import os
import shutil
import subprocess

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SALA = open(os.path.join(RAIZ, "plataforma", "templates", "sala_controle.html"), encoding="utf-8").read()
NODE = shutil.which("node")


def _trecho(ini, fim):
    a = SALA.index(ini)
    return SALA[a:SALA.index(fim, a)]


def _node(script):
    r = subprocess.run(["node", "-e", script], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


IV = {"n": "Inversor 1.3", "s": [["Ipv1", 8.8, "ativa"], ["Ipv2", 9.1, "ativa"], ["Ipv3", 0, "sem_corrente"],
                                  ["Ipv4", 8.9, "ativa"], ["Ipv5", 4.0, "baixa_perf"], ["Ipv6", 8.7, "ativa"]]}
CERTO = [[1, 8.9], [2, 9.0], [3, 0], [4, 9.1], [5, 4.1], [6, 8.6]]
TROCADO = [[1, 8.9], [2, 0], [3, 9.0], [4, 9.1], [5, 4.1], [6, 8.6]]         # a 2 e a 3 trocadas: discordam
NOITE = [[1, 0], [2, 0], [3, 0], [4, 0], [5, 0], [6, 0]]


def _roda(casos):
    """casos: [{dia, ss, conf (a guardada no servidor), logger (há logger?), pontos (o logger tem o dia?)}] → resultados."""
    js = (_trecho("const chaveInv = n =>", "function invsCos(u, nomes)") + "\n"
          + _trecho("const CONFG = {};", "\nasync function curvaCos(") + "\n"
          + _trecho("async function curvaCos(u, dr, invNome, dia) {", "\n}\n") + "\n}\n")
    stubs = """
const HOJE = "2026-12-08", dm = d => d.slice(8) + "/" + d.slice(5, 7);
let COS = {usinas: []}, COSI = {cartoes: []}, CASO = null; const PEDIDOS = [];
const lerCos = async () => {}, lerCosInv = async () => {};
const cosDe = u => CASO.logger === false ? [] : [{fonte: "SCADA Grid"}];
const paresCos = (u, dr) => ({porNome: true, pares: [{iv: dr.inv[0], s: {id: "lgmn:3", nome: "INV03", logger: "Morada Nova", ss: CASO.ss}}]});
const nexusPega = async url => { PEDIDOS.push(url); return CASO.pontos === false ? {strings: [], pontos: [], primeiro_dia: "2026-11-10"} : {ok: 1}; };
const cosCurvaDe = r => r.ok ? {s: {"String 1": [["10:00"], [8.9]]}, passo: 5} : null;
const pega = async url => ({conferencia: CASO.conf || {}});
"""
    corpo = """
(async () => { const out = [];
  for (const c of CASOS) { CASO = c; for (const k in CONFG) delete CONFG[k];
    const r = await curvaCos({u: "Morada Nova", g: "alveslima", pid: 18766373}, {inv: [IV]}, "Inversor 1.3", c.dia);
    out.push(r && r.s ? {curva: true, semConf: r.cos.semConf, zer: r.cos.zer} : {curva: false, porque: r.porque}); }
  console.log(JSON.stringify({out, pedidos: PEDIDOS})); })();
"""
    script = stubs + js + "\nconst IV = " + json.dumps(IV) + ", CASOS = " + json.dumps(casos) + ";\n" + corpo
    return _node(script)


@pytest.mark.skipif(not NODE, reason="node não instalado")
def test_o_dia_que_passou_vem_do_logger_mesmo_sem_a_conferencia_de_agora():
    r = _roda([{"dia": "2026-12-07", "ss": NOITE},                    # de noite: a conferência não conclui, o histórico vale
               {"dia": "2026-12-07", "ss": CERTO},                    # conferida: sem a nota de "não conferida"
               {"dia": "2026-12-08", "ss": NOITE}])                   # hoje também (desde 11/12/2026: sem prova, com a etiqueta)
    a, b, c = r["out"]
    assert a["curva"] is True and "de noite" in a["semConf"]
    assert b["curva"] is True and b["semConf"] == "" and b["zer"] == 1
    assert c["curva"] is True and "de noite" in c["semConf"]
    assert r["pedidos"] == ["/t/performance/sala-de-controle/cos/entradas?inv=lgmn%3A3&dia=2026-12-07"] * 2 + [
        "/t/performance/sala-de-controle/cos/entradas?inv=lgmn%3A3&dia=2026-12-08"]


@pytest.mark.skipif(not NODE, reason="node não instalado")
def test_provado_uma_vez_vale_sempre_hoje_tambem():
    """Levi, 08/12/2026: "Precisa comparar de hora em hora? tem que ser só uma vez e já era"."""
    provado = {"1.3": {"ok_em": "2026-11-27T11:00:00", "zer_em": "2026-11-27T11:00:00"}}
    so_inversor = {"1.3": {"ok_em": "2026-11-27T11:00:00"}}
    r = _roda([{"dia": "2026-12-08", "ss": NOITE, "conf": provado},       # hoje, de noite, provado antes: vem do logger
               {"dia": "2026-12-08", "ss": TROCADO, "conf": provado},      # discordou agora, mas com a numeração provada: a prova fica
               {"dia": "2026-12-08", "ss": NOITE},                         # hoje sem prova nenhuma: do logger, com a etiqueta (11/12)
               {"dia": "2026-12-08", "ss": NOITE, "conf": so_inversor},    # só "inversor", sem nada que desminta agora: do logger
               {"dia": "2026-12-08", "ss": TROCADO, "conf": so_inversor}])  # 14/12/2026: "inversor" não segura a discordância de agora
    a, b, c, d, e = r["out"]
    assert a["curva"] is True and a["semConf"] == "" and b["curva"] is True and b["semConf"] == ""
    assert c["curva"] is True and "de noite" in c["semConf"]                # a prova segue valendo: é ela que tira a etiqueta
    assert d["curva"] is True and d["semConf"] == ""
    # a Nova Londrina 2 de 14/12/2026 (test_sala_strings_nulas_e_logger_contradito_14_12.py): bater com tudo ligado não
    # prova qual inversor é, e a curva de outro inversor desmentia o chip da string parada
    assert e == {"curva": False, "porque": "COS: as strings do logger não conferem com as da fonte agora (2 de 6 strings não batem)"}
    assert r["pedidos"] == ["/t/performance/sala-de-controle/cos/entradas?inv=lgmn%3A3&dia=2026-12-08"] * 4


@pytest.mark.skipif(not NODE, reason="node não instalado")
def test_so_vai_ao_servidor_o_que_ainda_nao_foi_provado():
    js = (_trecho("const chaveInv = n =>", "function invsCos(u, nomes)") + "\n" + _trecho("const estadoConf = e =>", "\nfunction confGuardada(")
          + "\n" + _trecho("function paresConclusivos(u, dr, est) {", "\n}\n") + "\n}\n")
    ivs = [dict(IV, n="Inversor 1.1"), dict(IV, n="Inversor 1.2"), dict(IV, n="Inversor 1.3")]
    script = ("const paresCos = (u, dr) => ({pares: dr.inv.map(iv => ({iv, s: {ss: " + json.dumps(CERTO) + "}}))});\n" + js
              + "\nconsole.log(JSON.stringify([paresConclusivos({}, {inv: " + json.dumps(ivs) + "}, {'1.1': 'numeracao', '1.2': 'contradita'}).map(x => x.ch),"
              + " estadoConf({ok_em: '2026-11-20', falhou_em: '2026-11-27'}), estadoConf({falhou_em: '2026-11-20', ok_em: '2026-11-27'}), estadoConf({zer_em: '2026-11-27', ok_em: '2026-11-27'}), estadoConf({})]));")
    assert _node(script) == [["1.2", "1.3"], "contradita", "inversor", "numeracao", ""]


def test_a_varredura_passa_uma_vez_pelas_usinas_sem_prova():
    # 14/12/2026: a mesma função faz a frota inteira A PEDIDO (`tudo`, o botão da aba "COS × fonte"); a de sempre não mudou
    v = _trecho("async function conferirPendentes(tudo) {", "\n}\n")
    assert "if (VARRE.indo || !COS || COS.erro) {" in v
    assert "if (!tudo) { if (VARREU || h < 9 || h >= 16) return; VARREU = true; }" in v             # uma vez por carga, de dia
    assert 'pega("/api/sala/cos/conferencia?todas=1", 30000)' in v
    assert "if (tudo) return true;" in v and "!doCos.every(s => !s.ch || PROVADA.includes(est[s.ch]))" in v   # a provada nunca mais
    assert '"?tabela=1&so_tabela=1"' in v and "velha = (pl.idade_s || 0) > 1200" in v                # só a tabela, nada ao vivo
    assert "const pares = velha || cosVelho(u) ? [] : paresConclusivos(u, dr, est)" in v             # a leitura velha (da fonte ou do logger) não prova nem desprova
    assert "if (COS.velha) { if (!tudo) VARREU = false; VARRE.erro = cosVelho({}); return; }" in v    # o COS parado: nem começa
    assert "calcDvg(); cosAviso(); conferirPendentes();" in SALA


def test_o_servidor_nao_le_ao_vivo_na_varredura_e_lista_os_estados(monkeypatch, tmp_path):
    import app
    import sala_cos
    monkeypatch.setattr(app, "_pv_det_da_tabela", lambda pid: None)
    monkeypatch.setattr(app, "_pv_plant_inversores", lambda *a, **k: (_ for _ in ()).throw(AssertionError("leitura ao vivo")))
    cf = sala_cos.Conferencias(str(tmp_path / "c.json"), os.replace)
    cf.gravar(18766373, [{"ch": "1.1", "ok": True, "zer": 1, "comp": 6}], "2026-12-08T11:00:00")
    monkeypatch.setattr(app, "_SALA_COS_CONF", cf)
    monkeypatch.setattr(app, "DASH_PASSWORD", "", raising=False)
    app.app.config["TESTING"] = True
    with app.app.test_client() as c:
        r = c.get("/api/plant/18766373?tabela=1&so_tabela=1").get_json()
        e = c.get("/api/sala/cos/conferencia?todas=1").get_json()
    assert r == {"plant_id": 18766373, "inversores": [], "da_tabela": False, "sem_tabela": True}
    assert e == {"ok": True, "estados": {"18766373": {"1.1": "numeracao"}}}


@pytest.mark.skipif(not NODE, reason="node não instalado")
def test_o_logger_que_discordou_nao_entra_nem_no_dia_que_passou():
    contradita = {"1.3": {"ok_em": "2026-11-20T10:00:00", "falhou_em": "2026-11-27T11:00:00", "motivo": "2 de 6 strings não batem"}}
    provada_depois = {"1.3": {"falhou_em": "2026-11-20T10:00:00", "ok_em": "2026-11-27T11:00:00"}}
    r = _roda([{"dia": "2026-12-07", "ss": TROCADO},                  # discordam agora
               {"dia": "2026-12-07", "ss": NOITE, "conf": contradita},  # de noite, e a última conclusiva discordou
               {"dia": "2026-12-07", "ss": NOITE, "conf": provada_depois}])
    a, b, c = r["out"]
    assert a == {"curva": False, "porque": "COS: as strings do logger não conferem com as da fonte agora (2 de 6 strings não batem)"}
    assert b["curva"] is False and "última comparação" in b["porque"]
    assert c["curva"] is True                                         # a prova depois da discordância vale
    assert len(r["pedidos"]) == 1


@pytest.mark.skipif(not NODE, reason="node não instalado")
def test_sem_logger_ou_sem_o_dia_no_logger_volta_o_porque():
    r = _roda([{"dia": "2026-12-07", "ss": NOITE, "logger": False},
               {"dia": "2026-12-07", "ss": NOITE, "pontos": False}])
    a, b = r["out"]
    assert a == {"curva": False, "porque": "COS: não há logger desta usina no Monitoramento do COS"}
    assert b == {"curva": False, "porque": "COS: o logger não tem leitura deste inversor neste dia (o histórico dele começa em 10/11)"}


@pytest.mark.skipif(not NODE, reason="node não instalado")
def test_a_curva_vazia_da_api_pv_diz_o_motivo():
    js = _trecho("const SPV_PORQUE = {", "\n// a curva por string do dia:")
    # a resposta de verdade do servidor para a Morada Nova em 07/12 (medida em 08/12 às 10:23)
    d = {"data": "07/12/2026", "idusina": 18766373, "inversores": [], "motivo": "token_vencido", "motivo_api": "cota_api",
         "msg": "Sem corrente da API PV para esta data, e o token da PV Plataforma (a reserva em potência) venceu. Renove na tela Tokens.",
         "token_exp": "30/11/2026 08:37", "unidade": "potencia"}
    so_msg = {"inversores": [], "msg": "Sem dados de inversores para esta usina/data (API PV)."}
    script = js + "\nconsole.log(JSON.stringify([semCurvaPorque(" + json.dumps(d) + ", 'Inversor 1.3', 'COS: não há logger desta usina no Monitoramento do COS'), semCurvaPorque(" + json.dumps(so_msg) + ", 'Inversor 1', ''), semCurvaPorque({motivo_api: 'http_503'}, 'x', '')]));"
    a, b, c = _node(script)
    assert a == ("API PV: a cota de consultas históricas da conta está na reserva (800 por dia, o resto fica para a coleta da "
                 "noite; volta à meia-noite); a reserva em potência (PV Plataforma) está com o token vencido desde 30/11/2026 "
                 "08:37: renove na tela Tokens; COS: não há logger desta usina no Monitoramento do COS")
    assert b == "Sem dados de inversores para esta usina/data (API PV)"
    assert c == "API PV: respondeu HTTP 503"


def test_a_tela_mostra_o_porque_e_de_onde_veio_a_curva():
    assert "let porqueCos = \"\";" in SALA and "if (c && c.s) { D.curvas[k] = c;" in SALA and 'porqueCos = (c && c.porque) || "";' in SALA
    assert "vazia: true, porque: semCurvaPorque(d, invNome, porqueCos)}" in SALA
    # Potência › Corrente das strings e a aba Strings: o porquê no lugar do "sem curva" mudo
    assert '"Sem curva por string deste inversor neste dia" + (b.porque ? ": " + esc(b.porque) + "." : ".")' in SALA
    assert '"A fonte não trouxe curva por string deste inversor neste dia" + (bruta.porque ? ": " + esc(bruta.porque) + "." : ".")' in SALA
    assert "${tit}${deCos}${linhas(ser, \"Corrente das strings · \"" in SALA and "Pelo logger do COS" in SALA
    assert "cv.cos.semConf ? ` (a numeração das strings não foi conferida agora com a fonte:" in SALA
