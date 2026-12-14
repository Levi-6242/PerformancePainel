# -*- coding: utf-8 -*-
"""A OS do tracker ligada sozinha à ocorrência (14/12/2026).

Levi, 14/12/2026: "também a opção da pessoa ligar a um OS [...] E aí ter essas ligações de OS também automático. Então,
tá tendo uma ocorrência, eu criei um OS de recomposição de string, de tracker parado, já vai ligar direto". A string
já ligava sozinha desde 30/11 (`strings_os` + o vínculo automático). O tracker não: das 781 paradas em aberto no pacote
de 14/12 10:02, só 32 tinham OS, e eram os chamados do Acompanhamento do Nexus.

O caminho é o das strings: a varredura do Fracttal que a Disponibilidade já faz a cada 30 min traz TODA OS; as de ativo
de tracker (o código com ETKR) vão para um índice (`os_tracker`), o worker liga cada uma ao tracker do pacote pelo "Code
Fracttal" do de-para (a régua do Criar OS de tracker, sem chute) e publica `trackers_os`. Nenhuma chamada nova ao
Fracttal. Os casos são os lidos no Fracttal em 14/12: Coração 1, TRK34 (COR100-ETKR34.100), com a 18650 "Verificação de
Tracker Parado", a 19525 "Inspeção para chamado Axial" e a 19600 "Acompanhamento de chamado Axial"."""
import json

import app
import falhas_vinculos as FV


def _t(code, desc, st=1, ev="2026-11-01T12:30:00+00:00", tipo="Corretiva"):
    return {"code": code, "description": desc, "id_status_work_order": st, "event_date": ev,
            "creation_date": ev, "tasks_log_task_type_main": tipo}


def test_o_indice_leva_as_os_de_ativo_de_tracker_da_varredura():
    wos = {"18650": [_t("COR100-ETKR34.100", "[Tracker 34.100] - Verificação de Tracker Parado", st=2)],
           "19600": [_t("COR100-ETKR34.100", "[Tracker 34.100] - Acompanhamento  de chamado Axial",
                        ev="2026-11-15T15:19:00+00:00", tipo="Administrativa")],
           "77": [_t("COR100-ETKR35.100", "cancelada", st=4)],                      # cancelada: fora
           "78": [_t("COR100-INVR1.2", "Recomposição de strings")],                 # não é ativo de tracker
           "79": [_t("thpn-clr100-etkr35.100 ", "Verificação de Tracker Parado"),   # o código comparável
                  _t("THPN-CLR100-ETKR36.100", "Verificação de Tracker Parado")]}   # uma OS, dois trackers
    idx = app._falhas_os_tracker(wos)
    assert [(o["os"], o["code"]) for o in idx] == [
        ("79", "THPN-CLR100-ETKR35.100"), ("79", "THPN-CLR100-ETKR36.100"), ("18650", "COR100-ETKR34.100"),
        ("19600", "COR100-ETKR34.100")]                                             # pelo dia do evento, depois a OS
    a = idx[2]
    assert a == {"os": "18650", "code": "COR100-ETKR34.100", "evento": "2026-11-01", "status": "Concluída",
                 "tipo": "Corretiva", "descricao": "[Tracker 34.100] - Verificação de Tracker Parado"}
    assert idx[-1]["descricao"] == "[Tracker 34.100] - Acompanhamento de chamado Axial" and idx[-1]["status"] == "Em andamento"


def test_o_pacote_leva_a_os_de_cada_tracker_pelo_code_do_depara(monkeypatch):
    def par(fonte, pid, usina, tracker):
        code = {("pv", "10", "TRK34"): "COR100-ETKR34.100", ("pv", "10", "TRK35"): "cor100-etkr35.100"}.get((fonte, pid, tracker))
        return ({"code": code, "situacao": "casado"}, None) if code else (None, "fora do de-para")
    monkeypatch.setattr(app, "_falhas_os_trk_par", par)
    monkeypatch.setattr(app, "_falhas_trk_nome_cadastro", lambda pid: "Coração 1")
    monkeypatch.setattr(app, "_trk_depara_usina", lambda f, n: {})
    monkeypatch.setattr(app, "_sala_ch_todos_codes", lambda: set())
    pac = {"trackers": {"rows": [{"fonte": "pv", "plant_id": "10", "usina": "Coração 1", "tracker": "TRK34"},
                                 {"fonte": "pv", "plant_id": "10", "usina": "Coração 1", "tracker": "TRK34"},
                                 {"fonte": "pv", "plant_id": "10", "usina": "Coração 1", "tracker": "TRK99"}],
                        # o tracker sem comunicação também leva a OS dele
                        "sem_comunicacao": [{"fonte": "pv", "plant_id": "10", "usina": "Coração 1", "tracker": "TRK35"}]}}
    idx = [{"os": "18650", "code": "COR100-ETKR34.100", "evento": "2026-11-01", "status": "Concluída", "tipo": "Corretiva",
            "descricao": "Verificação de Tracker Parado"},
           {"os": "20001", "code": "COR100-ETKR35.100", "evento": "2026-12-02", "status": "Em andamento", "tipo": "Corretiva",
            "descricao": "Verificação de Tracker Parado"},
           {"os": "5", "code": "OUT100-ETKR1.100", "evento": "2026-12-02", "status": "Em andamento", "tipo": "", "descricao": ""}]
    out = app._falhas_trk_os_pacote(pac, idx)
    assert out == [
        {"os": "18650", "status": "Concluída", "tipo": "Corretiva", "data_evento": "2026-11-01",
         "descricao": "Verificação de Tracker Parado", "code": "COR100-ETKR34.100", "fonte": "pv", "plant_id": "10",
         "usina": "Coração 1", "tracker": "TRK34"},
        {"os": "20001", "status": "Em andamento", "tipo": "Corretiva", "data_evento": "2026-12-02",
         "descricao": "Verificação de Tracker Parado", "code": "COR100-ETKR35.100", "fonte": "pv", "plant_id": "10",
         "usina": "Coração 1", "tracker": "TRK35"}]
    json.dumps(out)
    # sem o índice (a varredura ainda não publicou), a chave não sai: "não sei" não é "nenhuma OS"
    assert app._falhas_trk_os_pacote(pac, None) is None


def _row(trk, inicio, fim=None, desde=None, fonte="pv", pid="10"):
    return {"fonte": fonte, "plant_id": pid, "usina": "Coração 1", "tracker": trk, "inicio": inicio, "fim": fim,
            **({"desde": desde} if desde else {})}


def _os(n, trk, evento, status="Em andamento", fonte="pv", pid="10"):
    return {"os": n, "status": status, "data_evento": evento, "fonte": fonte, "plant_id": pid, "tracker": trk}


def _chaves(novas):
    return sorted((d["equipamento"], d["dia_inicio"], d["os"]) for d in FV.vigentes(novas))


def test_o_vinculo_automatico_do_tracker_segue_a_regra_das_strings():
    # a OS de até 7 dias antes do início liga; a de antes disso não; a cancelada não
    rows = [_row("TRK34", "2026-12-03 07:40")]
    assert _chaves(FV.automaticos_trk(rows, [_os("20982", "TRK34", "2026-11-30")], [])) == [("TRK34", "2026-12-03", 20982)]
    assert FV.automaticos_trk(rows, [_os("18650", "TRK34", "2026-11-01", "Concluída")], []) == []
    assert FV.automaticos_trk(rows, [_os("9", "TRK34", "2026-12-03", "Cancelada")], []) == []
    assert FV.automaticos_trk(rows, [_os("8", "TRK35", "2026-12-03")], []) == []          # de outro tracker
    assert FV.automaticos_trk(rows, [_os("7", "TRK34", "2026-12-03", pid="11")], []) == []  # de outra planta
    assert {d["origem"] for d in FV.vigentes(FV.automaticos_trk(rows, [_os("20982", "TRK34", "2026-11-30")], []))} == {"auto"}


def test_a_parada_que_vem_do_mes_anterior_conta_do_inicio_de_verdade():
    # Sete Lagoas 1.51: a linha de dezembro começa em 01/12, mas o tracker parou em 07/11 ("vem do mês anterior")
    rows = [_row("Tracker 1.51", "2026-12-01 07:40", desde="2026-11-07 09:10", fonte="owen", pid="STL")]
    oss = [_os("19396", "Tracker 1.51", "2026-11-12", fonte="owen", pid="STL"),
           _os("17262", "Tracker 1.51", "2026-10-14", "Concluída", fonte="owen", pid="STL")]   # concluída antes de ele parar
    assert _chaves(FV.automaticos_trk(rows, oss, [])) == [("Tracker 1.51", "2026-12-01", 19396)]


def test_a_os_em_aberto_no_ativo_cobre_o_tracker_que_segue_parado():
    """Sete Lagoas Tracker 1.58, 14/12/2026: parado desde 07/11, com a OS 17480 "Acompanhamento de chamado STI" em
    andamento desde 25/10 (13 dias antes). Só pela janela de 7 dias a parada aparecia "sem OS". A OS ainda aberta no
    ativo de um tracker que segue parado é a OS dele; a concluída e a parada que já voltou seguem pela janela."""
    aberta = [_row("Tracker 1.58", "2026-12-01 07:40", desde="2026-11-07 09:10", fonte="owen", pid="STL")]
    oss = [_os("17480", "Tracker 1.58", "2026-10-25", "Em andamento", fonte="owen", pid="STL"),
           _os("17262", "Tracker 1.58", "2026-10-14", "Concluída", fonte="owen", pid="STL"),
           _os("16000", "Tracker 1.58", "2026-09-01", "Pausada", fonte="owen", pid="STL")]
    assert _chaves(FV.automaticos_trk(aberta, oss, [])) == [("Tracker 1.58", "2026-12-01", 16000),
                                                            ("Tracker 1.58", "2026-12-01", 17480)]
    voltou = [_row("Tracker 1.58", "2026-12-01 07:40", fim="2026-12-02", fonte="owen", pid="STL")]
    assert FV.automaticos_trk(voltou, oss, []) == []


def test_a_parada_que_ja_voltou_nao_liga_a_os_aberta_depois_e_a_decisao_da_pessoa_vence():
    rows = [_row("TRK34", "2026-12-03 07:40", fim="2026-12-04 10:00"), _row("TRK34", "2026-12-09 08:00")]
    oss = [_os("21000", "TRK34", "2026-12-08")]
    assert _chaves(FV.automaticos_trk(rows, oss, [])) == [("TRK34", "2026-12-09", 21000)]
    desv = [FV.linha("trackers", "pv", "10", "TRK34", "2026-12-09", 21000, "desvincular")]
    assert FV.automaticos_trk(rows, oss, desv) == []                               # desvinculada na tela: não volta
    mao = [FV.linha("trackers", "pv", "10", "TRK34", "2026-12-09", 99, "vincular")]
    assert FV.automaticos_trk(rows, oss, mao) == []                                # ligada à mão: o automático não entra
    ja = FV.automaticos_trk(rows, oss, [])
    assert FV.automaticos_trk(rows, oss, ja) == []                                 # a 2ª volta não repete


def test_o_worker_so_grava_o_de_tracker_com_a_chave_ligada(monkeypatch, capsys):
    gravadas = []
    monkeypatch.setattr(app, "FV_AUTO", True)
    monkeypatch.setattr(app._FV_DECISOES, "linhas", lambda: [])
    monkeypatch.setattr(app._FV_DECISOES, "acrescentar", lambda novas: gravadas.extend(novas) or len(novas))
    pac = {"strings": {"episodios": []}, "strings_os": [],
           "trackers": {"rows": [_row("TRK34", "2026-12-03 07:40")]}, "trackers_os": [_os("20982", "TRK34", "2026-11-30")]}
    monkeypatch.setattr(app, "FV_AUTO_TRK", False)
    assert app._fv_auto(pac) == 0 and gravadas == []                 # a seco: diz quantas ligaria e não grava
    assert "1 OS de tracker" in capsys.readouterr().out
    monkeypatch.setattr(app, "FV_AUTO_TRK", True)
    assert app._fv_auto(pac) == 1 and len(gravadas) == 1


def test_a_gravacao_do_de_tracker_nasce_ligada_e_so_o_zero_desliga():
    """Levi, 14/12/2026 14:16, com o número do pacote das 12:08 na mão: "ligue agora"."""
    fonte = open(app.__file__, encoding="utf-8").read()
    assert 'FV_AUTO_TRK = os.environ.get("FALHAS_VINCULO_AUTO_TRK", "1") != "0"' in fonte


class _Livro:
    def __init__(self):
        self.l, self.erro, self.lido_em = [], None, "agora"

    def linhas(self, forcar=False):
        return list(self.l)

    def acrescentar(self, novas):
        self.l.extend(novas)
        return len(novas)


def _cliente(monkeypatch):
    livro = _Livro()
    monkeypatch.setattr(app, "_FV_DECISOES", livro)
    c = app.app.test_client()
    with c.session_transaction() as s:
        s["auth"] = True
    return c, livro


def test_a_rota_grava_varios_vinculos_de_uma_vez(monkeypatch):
    """A linha da frota parada tem dezenas de trackers (a SMP100 de 01/12, 88): ligar a OS a todos é um pedido só e uma
    gravação só no livro, tudo ou nada."""
    c, livro = _cliente(monkeypatch)
    it = lambda trk, os_=21000, dec="vincular": {"tipo": "trackers", "fonte": "pv", "plant_id": "10", "equipamento": trk,
                                                "dia_inicio": "2026-12-03", "os": os_, "decisao": dec}
    r = c.post("/api/painel/falhas/vinculos", json={"itens": [it("TRK34"), it("TRK35")], "origem": "forcado"})
    assert r.status_code == 200 and r.get_json()["ok"] is True
    assert sorted((v["equipamento"], v["os"], v["origem"]) for v in r.get_json()["vinculos"]) == [
        ("TRK34", 21000, "forcado"), ("TRK35", 21000, "forcado")]
    assert len(livro.l) == 2
    # um item fora do formato recusa o pedido inteiro
    r = c.post("/api/painel/falhas/vinculos", json={"itens": [it("TRK36"), dict(it("TRK37"), os="abc")]})
    assert r.status_code == 400 and len(livro.l) == 2
    r = c.post("/api/painel/falhas/vinculos", json={"itens": []})
    assert r.status_code == 400
    r = c.post("/api/painel/falhas/vinculos", json={"itens": [it("TRK34")] * (app.FALHAS_VINC_LOTE_MAX + 1)})
    assert r.status_code == 400
    # desligar em lote, e o pedido de um só segue valendo
    r = c.post("/api/painel/falhas/vinculos", json={"itens": [it("TRK34", dec="desvincular")]})
    assert [v["equipamento"] for v in r.get_json()["vinculos"]] == ["TRK35"]
    r = c.post("/api/painel/falhas/vinculos", json=it("TRK40"))
    assert r.status_code == 200 and len(r.get_json()["vinculos"]) == 2


def test_a_leitura_devolve_tambem_os_vinculos_desligados(monkeypatch):
    """A Sala mostra a OS que o índice do Fracttal aponta para o equipamento sem gravar nada; a pessoa que desliga uma
    delas grava a decisão, e a leitura tem de dizer quais estão desligadas para a tela não mostrar de novo."""
    c, livro = _cliente(monkeypatch)
    it = lambda trk, dec: {"tipo": "trackers", "fonte": "pv", "plant_id": "10", "equipamento": trk,
                           "dia_inicio": "2026-12-03", "os": 21000, "decisao": dec}
    r = c.post("/api/painel/falhas/vinculos", json={"itens": [it("TRK34", "vincular"), it("TRK35", "desvincular")]})
    j = r.get_json()
    assert [v["equipamento"] for v in j["vinculos"]] == ["TRK34"]
    assert [(v["equipamento"], v["os"], v["dia_inicio"]) for v in j["desligados"]] == [("TRK35", 21000, "2026-12-03")]
    g = c.get("/api/painel/falhas/vinculos").get_json()
    assert [v["equipamento"] for v in g["desligados"]] == ["TRK35"] and len(g["vinculos"]) == 1
    # ligar de novo tira dos desligados: vale a última decisão
    c.post("/api/painel/falhas/vinculos", json=it("TRK35", "vincular"))
    assert FV.desligados(livro.l) == [] and len(FV.vigentes(livro.l)) == 2
