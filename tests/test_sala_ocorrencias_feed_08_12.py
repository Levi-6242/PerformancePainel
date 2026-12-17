# -*- coding: utf-8 -*-
"""O feed de Ocorrências da Sala de controle (08/12/2026). Levi, em Todas as fontes: "quero um consolidado das
ocorrências / Necessário pode filtrar usina, período, quando volta tá com data mas sem horário de retorno, demorando para
fazer leitura da curva do tracker ou string, sinalizar quando teve OS ou não nas ocorrências, quando tiver OS é preciso
conseguir ver o card da OS"; e, vendo a proposta: "Deixa por notificação mesmo e por data". Aqui: a rota que marca os
trackers com chamado de todas as usinas do mês de uma vez, a hora da volta pela curva e as OS da ocorrência."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

import sala_chamados as sc

TPL = (Path(__file__).resolve().parent.parent / "plataforma" / "templates" / "sala_controle.html").read_text(encoding="utf-8")


def _ch(os_, code, site="Thopen - Altair 1 - SP", sit="aberto", ab=20261201):
    return {"os": os_, "codigo_ativo": code, "site_fracttal": site, "componente": "Estrutura Trackers", "situacao": sit,
            "data_id_abertura": ab, "fabricante": "STI", "status": "Aguardando retorno do Fabricante"}


class _Livro:
    def __init__(self, linhas):
        self._l = linhas

    def linhas(self):
        return self._l, False, "2026-12-08T15:00:00"


@pytest.fixture
def lote(monkeypatch, tmp_path):
    import app
    import diag_tratamento as dt
    linhas = [[c.get(k) for k in dt.CAB_CHAMADO] for c in (
        _ch(101, "ALT100-ETKR5.103"), _ch(102, "ALT100-ETKR1"), _ch(103, "ALT100-ETKR5.102"))]
    dp = {"usinas": ["Altair 3 (75)"], "usina_fracttal": "Thopen - Altair 1 - SP",
          "trackers": [{"tracker": "TRK5", "code": "ALT100-ETKR5.103"}, {"tracker": "TRK6", "code": "ALT100-ETKR6.103"}]}
    outra = {"trackers": [{"tracker": "TRK5", "code": "ALT100-ETKR5.102"}]}
    pacote = {"trackers": {"rows": [
        {"fonte": "pv", "plant_id": "75", "usina": "Altair 3", "tracker": "TRK5", "inicio": "2026-12-03 10:00"},
        {"fonte": "pv", "plant_id": "75", "usina": "Altair 3", "tracker": "TRK7", "inicio": "2026-12-04 09:00"},
        {"fonte": "sunop", "plant_id": "9", "usina": "Outra", "tracker": "T1", "inicio": "2026-12-04 09:00"}]}}
    chamadas = []
    monkeypatch.setattr(app, "_dtr_chamados_livro", lambda: _Livro(linhas))
    monkeypatch.setattr(app, "_falhas_bytes", lambda mes: json.dumps(pacote).encode() if mes == "2026-12" else None)
    monkeypatch.setitem(app._falhas_mem, "2026-12", {"mtime": 1.0, "bytes": b""})
    monkeypatch.setattr(app, "_falhas_trk_nome_cadastro", lambda pid: "Altair 3 (75)" if str(pid) == "75" else "")
    monkeypatch.setattr(app, "_trk_depara_usina", lambda f, n: dp if f == "pv" else None)
    monkeypatch.setattr(app, "_trk_depara_carregar",
                        lambda: {"por_usina": {("pv", "altair 3"): dp, ("pv", "altair 2"): outra}})
    monkeypatch.setattr(app, "_frac_fractall_map", lambda: {"altair 3 (75)": "Thopen - Altair 1 - SP"})

    def _par(f, pid, u, t):
        chamadas.append((f, pid, t))
        return ({"code": "ALT100-ETKR5.103"}, None) if t == "TRK5" else (None, "fora")
    monkeypatch.setattr(app, "_falhas_os_trk_par", _par)
    monkeypatch.setattr(app, "_SALA_CHAMADOS_TRK", sc.Ligacoes(str(tmp_path / "lig.json")))
    app._SALA_CH_LOTE.clear()
    app.chamadas_par = chamadas
    yield app
    app._SALA_CH_LOTE.clear()


def test_lote_marca_os_trackers_do_mes_de_todas_as_usinas(lote):
    with lote.app.test_client() as c:
        with c.session_transaction() as s:
            s["auth"] = True
        j = c.get("/api/sala/chamados-trk/todas?mes=2026-12").get_json()
    assert j["ok"] and j["chamados_ok"]
    # o 101 é o TRK5 da Altair 3 (pelo de-para); o 103 é o TRK5 da Altair 2 e não entra; o 102 (estrutura) não tem tracker
    assert j["por_usina"] == {"pv|75": {"TRK5": [101]}}
    assert set(j["chamados"]) == {"101"} and j["chamados"]["101"]["link"] == "/t/engenharia/equipe/os/101?de=garantias"


def test_lote_inclui_a_ligacao_manual_gravada_pela_chave_da_sala(lote):
    # a SEMP vem pela API PV: a Sala grava "semp|<pid>", o pacote chama a fonte de "pv"
    lote._SALA_CHAMADOS_TRK.ligar("semp|75", 102, ["TRK7"], "x", __import__("datetime").datetime(2026, 12, 8))
    with lote.app.test_client() as c:
        with c.session_transaction() as s:
            s["auth"] = True
        j = c.get("/api/sala/chamados-trk/todas?mes=2026-12").get_json()
    assert j["por_usina"] == {"pv|75": {"TRK5": [101], "TRK7": [102]}}


def test_lote_guarda_por_dois_minutos_e_a_ligacao_nova_limpa(lote, monkeypatch):
    with lote.app.test_client() as c:
        with c.session_transaction() as s:
            s["auth"] = True
        c.get("/api/sala/chamados-trk/todas?mes=2026-12")
        n = len(lote.chamadas_par)
        c.get("/api/sala/chamados-trk/todas?mes=2026-12")
        assert len(lote.chamadas_par) == n                      # veio da memória
        monkeypatch.setattr(lote, "_eu_para_a_tela", lambda: {"grava": True})
        c.post("/api/sala/chamados-trk", json={"fonte": "pv", "pid": "75", "os": 102, "trackers": ["TRK7"]})
        j = c.get("/api/sala/chamados-trk/todas?mes=2026-12").get_json()
        assert len(lote.chamadas_par) > n and j["por_usina"]["pv|75"]["TRK7"] == [102]


def test_lote_sem_pacote_e_mes_invalido(lote):
    with lote.app.test_client() as c:
        with c.session_transaction() as s:
            s["auth"] = True
        j = c.get("/api/sala/chamados-trk/todas?mes=2026-10").get_json()
        assert j["ok"] and j["por_usina"] == {} and "não foi publicado" in j["motivo"]
        assert c.get("/api/sala/chamados-trk/todas?mes=dez").status_code == 400


# ── a tela: as regras puras do feed, rodadas no node ─────────────────────────────────────────────────────────────────
def _bloco(ini, fim):
    i = TPL.index(ini)
    return TPL[i:TPL.index(fim, i) + len(fim)]


def _node(js):
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    base = (_bloco("function horaGiro(", "\n  return {nunca: true}; }\n")
            + _bloco("const ocNumInv = ", "\n")
            + _bloco("function osDoInversor(", "\n}\n")
            + _bloco("const ocN = ", "\n")
            + _bloco("function osDaOc(", "\n  return out;\n}\n"))
    p = subprocess.run([node, "-e", base + js], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def test_hora_da_volta_pela_curva():
    r = _node("""const parado = [[300, 20], [600, 20], [700, 20.5], [745, 24], [800, 40]];
      const logo = [[330, 0], [335, -10], [340, -30]];
      const nunca = [[330, 12], [600, 12.4], [900, 12.1]];
      process.stdout.write(JSON.stringify([horaGiro(parado), horaGiro(logo), horaGiro(nunca), horaGiro([[400, 1]])]));""")
    assert r[0] == {"de": 700, "ate": 745, "logo": False}          # voltou a girar entre 11:40 e 12:25
    assert r[1]["logo"] is True and r[1]["ate"] == 335              # já girava na 1ª leitura do dia
    assert r[2] == {"nunca": True}
    assert r[3] is None                                             # leitura de menos: não diz nada


def test_os_da_ocorrencia_sem_fracttal():
    r = _node("""let OSVER = 1, HOJE = '2026-12-08';
      const D = {osMes: {'Usina A|Inversor 2.1': [
        {os: '500', status: 'Em Processo', data_evento: '2026-12-03', strings: 'Ipv3, Ipv4'},
        {os: '501', status: 'Concluída', data_evento: '2026-11-20', strings: ''},
        {os: '502', status: 'Em Processo', data_evento: '2026-12-04', strings: 'Ipv9'},
        {os: '503', status: 'Cancelada', data_evento: '2026-12-04', strings: ''}]}};
      const FEEDVIN = {d: {vinculos: [
        {tipo: 'strings', fonte: 'pv', plant_id: '7', equipamento: 'Inversor 2.1', dia_inicio: '2026-12-03', os: '600', origem: 'tela'},
        {tipo: 'trackers', fonte: 'pv', plant_id: '7', equipamento: 'TRK5', dia_inicio: '2026-12-01', os: '700', origem: 'tela'}]}};
      const FEEDCH = {d: {por_usina: {'pv|7': {TRK5: [800]}}, chamados: {'800': {situacao: 'verificacao', desde: '2026-12-02', codigo: 'X-ETKR5'}}}};
      const u = {u: 'Usina A'};
      const os = {dia: '2026-12-03', aberta: true, invs: ['Inversor 2.1'], ts: [],
        ss: [{inv: 'Inversor 2.1', s: 'PV3', d0: '2026-12-03', d1: '2026-12-08', f: 'pv', pid: '7'}]};
      const ot = {dia: '2026-12-05', aberta: false, invs: [], ss: [],
        ts: [{id: 'TRK5', fim: '2026-12-06', r: {fonte: 'pv', plant_id: '7', inicio: '2026-12-05 10:00'}}]};
      const ota = Object.assign({}, ot, {aberta: true});
      const st = osDaOc(u, os), tk = osDaOc(u, ot), tka = osDaOc(u, ota);
      process.stdout.write(JSON.stringify([st.map(x => x.os).sort(), tk.map(x => x.os), tka.map(x => [x.os, x.st])]));""")
    # 500 cita a string 3; 501 foi concluída antes; 502 cita outra string; 503 cancelada; 600 é o vínculo gravado
    assert r[0] == ["500", "600"]
    # o vínculo do tracker vale (dia 01 está fora da parada de 05 a 06: não entra); o chamado aberto antes da parada
    # que já voltou também não
    assert r[1] == []
    # com a parada em aberto o chamado do tracker conta
    assert r[2] == [["800", "Em verificação"]]


def test_a_tela_tem_o_feed_na_frente_e_o_sino_por_notificacao():
    i = TPL.index("function abasVg(")
    barra = TPL[i:TPL.index("\n}\n", i)]
    assert barra.index('ab("oc", "Ocorrências"') < barra.index('ab("str", "Strings"')
    s = TPL[TPL.index("function sino() {"):TPL.index("// ver = marcar como visto por mim")]
    assert "por usina</h4>" not in s and 'data-vgoc="1"' in s and "data-nl=" in s
    # o filtro de usina é digitável (a regra de ouro, 25/11/2026): desde 09/12/2026 pela lista da Sala (#esclista), a
    # mesma do tracker e do chamado, no lugar da datalist; a fonte também
    assert 'comb("u", "fu", "Usina (digite parte do nome)"' in TPL and 'comb("f", "ff", "Fonte (digite)"' in TPL
    assert 'data-escin="${t}"' in TPL and 'aria-controls="esclista"' in TPL and 'list="feedus"' not in TPL
