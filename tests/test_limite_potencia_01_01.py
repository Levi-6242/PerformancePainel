# -*- coding: utf-8 -*-
"""A linha do limite de potência nos gráficos da usina (01/01/2027).

A equipe de Performance pediu no Nexus (16/12/2026): "Adicionar uma linha tracejada por exemplo com a potência de clipping,
tivemos alguns casos de ultrapassagem de limitação e é um pouco difícil de monitorar como está agora [...] só com o de maior
potência já ia ajudar bastante!". Levi, 01/01/2027: "faça essa parte tanto na parte de usinas quanto análise das usinas".

Os números são os do cadastro das usinas do Nexus e os das curvas de 01/01/2027. Nada aqui vai à rede."""
import pytest

import app
import depara_fracttal as dpf
import limite_potencia as lim


def _usina(uid, nome, kw, cap=None, n=None, **x):
    return [dict({"usina_id": uid, "nome": nome, "potencia_inversores": kw, "capacidade_instalada": cap, "n_inversores": n}, **x).get(c)
            for c in dpf.CAB_USINAS]


def _versao(**x):
    base = {"limitacao_id": "a1", "evento": "registrou", "registrado_em": "2027-01-01T10:00:00.000Z", "usina_id": 2, "inversores": "*",
            "inversores_qtd": 10, "potencia_nominal_kw": 250, "limite_pct": 90, "data_id_inicio": 20270101, "data_id_fim": None}
    return [dict(base, **x).get(c) for c in lim.CAB]


def _limite(kw, cap=None, qtd=None, n=None, versoes=(), dia="2027-01-01", **k):
    u = dict(zip(dpf.CAB_USINAS, _usina(2, "Alto Paraná 1", kw, cap, n)))
    return lim.limite(u, qtd, lim.valem(versoes, 2, dia), **k)


# ── a potência do cadastro ───────────────────────────────────────────────────────────
@pytest.mark.parametrize("texto,kw", [(250, [250]), ("250", [250]), ("125,5 kW", [125.5]), ("75 e 100kW", [100, 75]),
                                      ("75 kVA, 50 kVA e 60 Kw", [75, 60, 50]), ("33 / 50 / 60 / 75 / 110 kW", [110, 75, 60, 50, 33]),
                                      ("250 / 250", [250]), ("N/I", []), ("", []), (None, []), (0, []), ("999,9 A / 800 Vca", [])])
def test_a_potencia_sai_do_texto_do_cadastro(texto, kw):
    """O campo é texto livre. Corrente e tensão não são potência; é a mesma leitura que o Nexus faz dele."""
    assert lim.potencias(texto) == kw


# ── a usina do cadastro ──────────────────────────────────────────────────────────────
REG = [_usina(27, "Linhares 1", "250"), _usina(96, "Linhares 1", "200"), _usina(2, "Alto Paraná 1", "250"), _usina(43, "Macaíba 1", "200"),
       _usina(100, "Macaíba 1", None), _usina(98, "Marajoara 1", "330"), _usina(7, "Irecê 2", "200", excluido="sim")]
DP = [[96, lim.SISTEMA_PID, "18743628", "chave"], [27, lim.SISTEMA_PID, "linhares", "chave"], [43, lim.SISTEMA_PID, "macaiba", "chave"],
      [98, lim.SISTEMA_PID, "3", "chave"], [27, "BD_Performance · aba", "Linhares 1", "nome"], [7, lim.SISTEMA_PID, "irece_2", "chave"],
      [2, "BD_Operações", "ALTO PARANA I", "nome"], [None, lim.SISTEMA_PID, "55", "nada"]]


@pytest.mark.parametrize("pids,nomes,uid", [
    (["18743628"], ["Linhares"], 96), (["linhares"], ["Linhares 1"], 27),      # duas usinas com o mesmo nome: quem decide é a planta
    ([43], ["Macaiba 1"], None), (["macaiba"], ["Macaiba 1"], 43), ([3], ["Marajoara I"], 98),
    (["18749270"], ["Alto Parana 1"], 2), ([], ["Alto Paraná I"], 2),          # a planta que o cadastro não tem: pelo nome, de qualquer sistema
    ([], ["Linhares 1"], None), (["irece_2"], ["Irecê 2"], None), (["55"], ["Usina que não existe"], None), ([], [None, ""], None)])
def test_a_usina_se_acha_pela_planta_e_sem_ela_pelo_nome_e_nunca_se_chuta(pids, nomes, uid):
    assert lim.acha(lim.indice(REG, DP), pids, nomes) == uid


# ── a linha do inversor e a da usina ────────────────────────────────────────────────────────
def test_a_linha_do_inversor_e_a_potencia_do_cadastro_e_a_da_usina_a_capacidade_dela():
    """Araçoiaba: 8 inversores de 330 kW e 2,4 MW de capacidade. Em 01/01/2027 a usina parou em 2.400 kW."""
    r = _limite("330", cap=2.4, qtd=8)
    assert [(x["kw"], x["rotulo"]) for x in r["inv"]] == [(330, "limite do inversor")]
    assert (r["usina"]["kw"], r["usina"]["rotulo"]) == (2400, "limite da usina") and "capacidade instalada" in r["usina"]["dica"]
    assert r["motivo"] is None and r["motivo_usina"] is None


@pytest.mark.parametrize("cap", [3.37, "3,37", None, "", "0,,643"])
def test_capacidade_que_os_inversores_nao_alcancam_e_potencia_de_pico_e_nao_e_o_limite(cap):
    """Colorado 1: o campo traz 3,37 MW, os MWp dos módulos; os 10 inversores de 250 kW param em 2.500. Sem o campo (ou com ele
    ilegível), também vale a soma dos inversores."""
    r = _limite("250", cap=cap, qtd=10)
    assert r["usina"]["kw"] == 2500 and "10 inversores de 250 kW" in r["usina"]["dica"]


def test_a_capacidade_da_usina_inteira_nao_vale_para_uma_parte_dela():
    """A Ipixuna 1 (9 inversores) e a Ipixuna 2 (13) são uma usina só no cadastro, de 3,23 MW."""
    assert [_limite("110", cap=3.23, qtd=q)["usina"]["kw"] for q in (9, 13)] == [990, 1430]


def test_inversores_de_potencias_diferentes_valem_o_maior_e_a_usina_so_com_a_capacidade():
    """Ouro Branco: "75 e 100kW", 30 inversores. O cadastro não diz quantos de cada: a soma não se inventa."""
    r = _limite("75 e 100kW", cap=4.034, qtd=30)
    assert [(x["kw"], x["rotulo"]) for x in r["inv"]] == [(100, "limite do maior inversor")]
    assert r["usina"] is None and "potências diferentes" in r["motivo_usina"] and r["motivo"] is None
    assert _limite("75 e 100kW", cap=2.5, qtd=30)["usina"]["kw"] == 2500


def test_sem_a_potencia_no_cadastro_nao_ha_linha_e_a_tela_diz_o_que_falta():
    for kw in (None, "N/I", ""):
        r = _limite(kw, cap=3.5, qtd=19)
        assert r["inv"] == [] and r["usina"] is None and r["motivo"] == r["motivo_usina"] == lim.SEM_POTENCIA
    assert "cadastro do Nexus" in lim.SEM_POTENCIA


def test_sem_saber_quantos_inversores_vale_o_numero_do_cadastro_e_sem_os_dois_nao_ha_linha_da_usina():
    assert _limite("250", cap=2.5, n=10)["usina"]["kw"] == 2500
    r = _limite("250", cap=2.5)
    assert r["inv"][0]["kw"] == 250 and r["usina"] is None and "quantos inversores" in r["motivo_usina"]


def test_a_linha_da_usina_e_a_dos_inversores_que_a_curva_soma():
    """01/01/2027: a SolarEdge deu a curva de 16 dos 50 inversores da Crateús (1.493 kW somados), e uma linha em 5.000 dizia que
    sobrava limite. A capacidade da usina, quando é ela que segura, continua sendo a da usina."""
    r = _limite("100", cap=5, qtd=16, total=50, cc=True)
    assert (r["usina"]["kw"], r["usina"]["rotulo"]) == (1600, "limite CA dos 16 inversores da curva") and "50" in r["usina"]["dica"]
    assert _limite("330", cap=2.4, qtd=8, total=9)["usina"]["rotulo"] == "limite da usina"
    cheia = _limite("250", cap=2.5, qtd=10, total=10)["usina"]
    assert (cheia["kw"], cheia["rotulo"]) == (2500, "limite da usina")
    mais = _limite("250", cap=2.5, qtd=8, total=4)["usina"]                      # a tabela contou 4 dos 8 (Rodrigues 1)
    assert (mais["kw"], mais["rotulo"]) == (2000, "limite da usina")
    assert _limite("250", cap=2.5, total=10)["usina"]["kw"] == 2500              # sem a curva à mão (a do gêmeo), a da tabela


def test_na_curva_em_corrente_continua_o_limite_diz_que_e_ca():
    """A RenoGrid (SolarEdge) mostra a potência CC, que passa um pouco da CA do inversor antes da conversão."""
    r = _limite("100", cap=2.5, qtd=25, cc=True)
    assert r["inv"][0]["rotulo"] == "limite CA do inversor" and r["usina"]["rotulo"] == "limite CA da usina"


# ── a limitação registrada no Nexus (Performance › Limitações de potência) ────────────────────────────────
def test_a_limitacao_de_todos_os_inversores_baixa_a_linha_da_usina_e_a_deles():
    r = _limite("250", cap=2.5, qtd=10, versoes=[_versao()])
    assert [(x["kw"], x["rotulo"]) for x in r["inv"]] == [(225, "limite do inversor, a 90%")] and "90% de 250 kW" in r["inv"][0]["dica"]
    assert r["usina"]["kw"] == 2250 and "com as limitações registradas" in r["usina"]["dica"]
    assert "limitações" not in _limite("250", cap=3, qtd=10)["usina"]["dica"]


def test_a_limitacao_de_alguns_e_outra_linha_com_o_nome_deles():
    v = _versao(inversores="THPN-APR100-INVR1.3;THPN-APR100-INVR1.10;THPN-APR100-INVR2.1;THPN-APR100-INVR2.2", limite_pct=60)
    r = _limite("250", cap=2.5, qtd=10, versoes=[v])
    assert [x["kw"] for x in r["inv"]] == [250, 150]
    assert r["inv"][1]["rotulo"] == "limitado a 60%: Inversor 1.3, 1.10 e mais 2"
    assert r["usina"]["kw"] == 6 * 250 + 4 * 150


def test_sem_a_potencia_nominal_na_limitacao_vale_a_do_cadastro():
    assert _limite("250", qtd=10, versoes=[_versao(potencia_nominal_kw=None, limite_pct=80)])["inv"][0]["kw"] == 200


def test_so_com_a_limitacao_registrada_a_linha_sai_da_potencia_dela():
    """A Fazenda Limão tem "N/I" no cadastro; a limitação registrada traz a potência nominal."""
    r = _limite("N/I", qtd=19, versoes=[_versao(potencia_nominal_kw=200, limite_pct=50)])
    assert [x["kw"] for x in r["inv"]] == [100] and r["motivo"] is None


@pytest.mark.parametrize("dia,kw", [("2026-12-31", 250), ("2027-01-01", 225), ("2027-01-03", 225), ("2027-01-04", 250)])
def test_a_limitacao_so_vale_nos_dias_dela(dia, kw):
    v = [_versao(data_id_fim=20270103)]
    assert _limite("250", qtd=10, versoes=v, dia=dia)["inv"][0]["kw"] == kw


def test_vale_a_ultima_versao_e_a_excluida_nao_conta():
    v = [_versao(evento="alterou", registrado_em="2027-01-01T12:00:00.000Z", limite_pct=70), _versao()]
    assert _limite("250", qtd=10, versoes=v)["inv"][0]["kw"] == 175
    v.append(_versao(evento="excluiu", registrado_em="2027-01-01T13:00:00.000Z"))
    assert _limite("250", qtd=10, versoes=v)["inv"][0]["kw"] == 250
    assert _limite("250", qtd=10, versoes=[_versao(usina_id=3)])["inv"][0]["kw"] == 250       # a de outra usina


def test_a_capacidade_e_da_usina_inteira_e_nao_limita_a_planta_que_e_parte_dela():
    """Rodrigues 2.1, 01/01/2027: 4 dos 8 inversores de uma usina que o cadastro diz ter 0,5 MW. A linha saía em 500 kW, com a curva
    em 1.006. Com a planta sozinha vale a capacidade, mesmo que o Tempo real conte um inversor a menos que o cadastro."""
    r = _limite("250", cap=0.5, qtd=4, total=4, n=8, irmas=True)
    assert r["usina"]["kw"] == 1000 and r["usina"]["dica"].startswith("A soma dos 4 inversores")
    assert _limite("330", cap=2.4, qtd=8, total=8, n=9)["usina"]["kw"] == 2400


def _inv(*numeros):
    return [f"Inversor {n}" for n in numeros]


def _daqui(a, b, n, mudo=None):
    """Os inversores a.b a a.n, como a curva os chama, sem o que não mandou leitura."""
    return lim.daqui(_inv(*[f"{a}.{k}" for k in range(b, n + 1) if k != mudo]))


def test_os_inversores_da_curva_pelo_numero_do_codigo_do_fracttal():
    """A limitação grava o CÓDIGO (THPN-BRS100-INVR1.21), e a curva só tem o nome que a fonte dá. Na Barretos o 2.1 da fonte é o
    INVR1.21, e é o código gravado no cadastro que diz. O nome de um nível só ("Inversor 2") é o 1.2 de lá."""
    assert lim.daqui(["inversor 2.3", "Inversor 2.4 · Santarém 2 (33)", "INVERSOR01", "Inversor 09", "Skid 7", None]) == {
        "Inversor 2.3": "Inversor 2.3", "Inversor 2.4": "Inversor 2.4", "Inversor 1": "Inversor 01", "Inversor 1.1": "Inversor 01",
        "Inversor 9": "Inversor 09", "Inversor 1.9": "Inversor 09"}
    gravado = {"Inversor 2.1": "BRS100-INVR1.21", "Inversor 2.2": "BRS100-INVR1.22"}.get
    brs = lim.daqui(["Inversor 2.1", "Inversor 2.2", "Inversor 2.3"], gravado)
    assert brs == {"Inversor 1.21": "Inversor 2.1", "Inversor 1.22": "Inversor 2.2", "Inversor 2.3": "Inversor 2.3"} and not lim.daqui(None)
    # a linha chama o inversor pelo nome que está no gráfico, e não pelo número do Fracttal
    v = [_versao(inversores="THPN-BRS100-INVR1.21;BRS100-INVR1.21", potencia_nominal_kw=125, limite_pct=60)]
    r = _limite("125", cap=5, qtd=20, total=20, n=40, versoes=v, daqui=brs)
    assert r["inv"][1]["rotulo"] == "limitado a 60%: Inversor 2.1" and r["inv"][1]["dica"].endswith(": Inversor 2.1")


def test_a_limitacao_de_alguns_so_vale_para_os_inversores_da_curva():
    """A Santarém 1 e a Santarém 2 são uma usina só no cadastro do Nexus (20 inversores), e em 01/01/2027 eram 104 das 187 plantas com
    curva nesse caso. Dois inversores da 2 limitados não são uma linha na 1, nem baixam o limite dela."""
    v = [_versao(inversores="THPN-STR100-INVR2.3;THPN-STR100-INVR2.4", limite_pct=60)]
    irma = _limite("250", cap=6.51, qtd=10, total=10, n=20, versoes=v, daqui=_daqui(1, 1, 10))
    assert [x["kw"] for x in irma["inv"]] == [250] and irma["usina"]["kw"] == 2500 and "limitações" not in irma["usina"]["dica"]
    dela = _limite("250", cap=6.51, qtd=10, total=10, n=20, versoes=v, daqui=_daqui(2, 1, 10))
    assert [x["kw"] for x in dela["inv"]] == [250, 150] and dela["usina"]["kw"] == 2300
    # o limitado que está mudo não entra na soma da curva: não há o que descontar dele
    mudo = _limite("250", cap=6.51, qtd=9, total=10, n=20, versoes=v, daqui=_daqui(2, 1, 10, mudo=4))
    assert mudo["usina"]["kw"] == 9 * 250 - 100 and mudo["inv"][1]["rotulo"] == "limitado a 60%: Inversor 2.3"
    # Brodowski: 16 no cadastro e 16 em cada uma das duas plantas. Quem diz que há irmã é o Tempo real
    assert _limite("250", qtd=10, total=10, n=10, versoes=v, daqui=_daqui(1, 1, 10), irmas=True)["usina"]["kw"] == 2500


def test_na_usina_que_e_uma_planta_so_a_limitacao_nao_some_pela_numeracao():
    """Nova Londrina 2: a fonte chama de 2.1 a 2.10 os INVR1.1 a 1.10 do Fracttal. Sem planta irmã não há de quem mais ser: esconder a
    limitação calada seria pior. Com a curva incompleta e algum deles nela, o que falta é o mudo."""
    v = [_versao(inversores="THPN-NVL200-INVR1.3;THPN-NVL200-INVR1.4", limite_pct=60)]
    for qtd in (10, 9):
        r = _limite("250", qtd=qtd, total=10, n=10, versoes=v, daqui=_daqui(2, 1, qtd))
        assert r["inv"][1]["rotulo"] == "limitado a 60%: Inversor 1.3, 1.4" and r["usina"]["kw"] == qtd * 250 - 200
    assert _limite("250", qtd=9, total=10, n=10, versoes=v, daqui=_daqui(1, 1, 10, mudo=4))["usina"]["kw"] == 9 * 250 - 100
    # a tabela contou 4 dos 8 da Rodrigues 1, e a curva trouxe os 8: a planta é a usina inteira
    v = [_versao(inversores="THPN-RDR100-INVR2.4", limite_pct=60)]
    assert _limite("250", qtd=8, total=4, n=8, versoes=v, daqui=_daqui(1, 1, 8))["usina"]["kw"] == 8 * 250 - 100


def test_o_mesmo_inversor_com_o_codigo_velho_e_o_novo_conta_uma_vez():
    """O Fracttal tem os dois códigos em 87 das 187 usinas: BRS100-INVR1.21 e THPN-BRS100-INVR1.21."""
    r = _limite("250", qtd=10, versoes=[_versao(inversores="APR100-INVR1.3;THPN-APR100-INVR1.3", limite_pct=60)])
    assert r["usina"]["kw"] == 9 * 250 + 150 and r["inv"][1]["rotulo"] == "limitado a 60%: Inversor 1.3"


def test_duas_limitacoes_no_mesmo_inversor_vale_a_menor():
    """O Nexus deixa registrar a segunda (outra causa) e diz que vale a de menor limite: descontar as duas baixava a linha demais."""
    v = [_versao(inversores="THPN-APR100-INVR1.1;THPN-APR100-INVR1.2", limite_pct=80), _versao(limitacao_id="a2", inversores="THPN-APR100-INVR1.1", limite_pct=60)]
    r = _limite("250", qtd=10, versoes=v)
    assert [(x["kw"], x["rotulo"]) for x in r["inv"]] == [(250, "limite do inversor"), (200, "limitado a 80%: Inversor 1.2"), (150, "limitado a 60%: Inversor 1.1")]
    assert r["usina"]["kw"] == 8 * 250 + 200 + 150


DURA = dict(inicio="2027-01-01T14:00-03:00", fim="2027-01-03T08:10-03:00", data_id_fim=20270103, limite_pct=60)


def _trechos(linhas):
    return [(x["kw"], x["rotulo"], x.get("de"), x.get("ate")) for x in linhas]


def test_no_dia_em_que_a_limitacao_comeca_ou_termina_a_linha_so_desce_nas_horas_dela():
    """Limitada a 60% às 14:00: de manhã a usina podia dar tudo, e uma linha baixa o dia inteiro mostraria uma ultrapassagem que
    não houve. A linha da potência fica o dia todo, e a da limitação só no trecho."""
    v, cheia = [_versao(**DURA)], (250, "limite do inversor", None, None)
    r = _limite("250", qtd=10, versoes=v)
    assert _trechos(r["inv"]) == [cheia, (150, "limite do inversor, a 60% desde 14:00", 840, None)]
    assert _trechos([r["usina"]]) == [(2500, "limite da usina", None, None)] and _trechos(r["usina_mais"]) == [(1500, "limite da usina desde 14:00", 840, None)]
    r = _limite("250", qtd=10, versoes=v, dia="2027-01-02")
    assert _trechos(r["inv"]) == [(150, "limite do inversor, a 60%", None, None)] and r["usina"]["kw"] == 1500 and not r.get("usina_mais")
    r = _limite("250", qtd=10, versoes=v, dia="2027-01-03")
    assert _trechos(r["inv"]) == [cheia, (150, "limite do inversor, a 60% até 08:10", None, 490)]
    assert _trechos(r["usina_mais"]) == [(1500, "limite da usina até 08:10", None, 490)]


def test_a_limitacao_de_algumas_horas_e_a_de_alguns_inversores_tambem_tem_hora():
    v = [_versao(inversores="THPN-APR100-INVR1.3", inicio="2027-01-01T10:00-03:00", fim="2027-01-01T15:30-03:00", data_id_fim=20270101, limite_pct=60)]
    r = _limite("250", qtd=10, versoes=v)
    assert _trechos(r["inv"])[1:] == [(150, "limitado a 60% das 10:00 às 15:30: Inversor 1.3", 600, 930)]
    assert _trechos(r["usina_mais"]) == [(2400, "limite da usina das 10:00 às 15:30", 600, 930)]
    # por cima de outra que vale o dia todo: cada hora com a menor das duas
    r = _limite("250", qtd=10, versoes=[_versao(limitacao_id="a0"), _versao(**dict(DURA, limite_pct=60))])
    assert _trechos(r["inv"]) == [(225, "limite do inversor, a 90%", None, None), (150, "limite do inversor, a 60% desde 14:00", 840, None)]
    # uma que emenda na outra é um trecho só
    emenda = [_versao(**dict(DURA, fim="2027-01-01T16:00-03:00", data_id_fim=20270101)), _versao(limitacao_id="a2", **dict(DURA, inicio="2027-01-01T16:00-03:00"))]
    assert _trechos(_limite("250", qtd=10, versoes=emenda)["inv"])[1:] == [(150, "limite do inversor, a 60% desde 14:00", 840, None)]


def test_as_linhas_vem_da_mais_alta_para_a_mais_baixa():
    """O nome de cada linha é empurrado para baixo do anterior: fora de ordem, ia parar longe da linha dele."""
    manha = _versao(inicio="2027-01-01T06:00-03:00", fim="2027-01-01T10:00-03:00", data_id_fim=20270101, limite_pct=60)
    tarde = _versao(limitacao_id="a2", inicio="2027-01-01T14:00-03:00", limite_pct=80)
    r = _limite("250", qtd=10, versoes=[manha, tarde])
    assert [x["kw"] for x in r["inv"]] == [250, 200, 150] and [x["kw"] for x in r["usina_mais"]] == [2000, 1500]


@pytest.mark.parametrize("troca,kws", [(dict(inicio="2027-01-01T00:00-03:00"), [225]), (dict(inicio="2026-12-20T14:00-03:00", data_id_inicio=20261220), [225]),
                                       (dict(inicio="2026-12-20T14:00-03:00", data_id_inicio=20261220, fim="2027-01-01T00:00-03:00", data_id_fim=20270101), [250]),
                                       (dict(inicio="sem hora"), [225]), (dict(inicio=None, fim=None), [225])])
def test_a_limitacao_do_dia_inteiro_e_uma_linha_so(troca, kws):
    r = _limite("250", qtd=10, versoes=[_versao(**troca)])
    assert [x["kw"] for x in r["inv"]] == kws and "desde" not in r["inv"][0]["rotulo"] and not r.get("usina_mais")


def test_a_limitacao_de_uma_parte_do_dia_sem_a_potencia_no_cadastro():
    """Sem a potência da usina não há linha da nominal; a da limitação registrada, que traz a dela, aparece no trecho."""
    r = _limite("N/I", qtd=10, versoes=[_versao(**DURA)])
    assert _trechos(r["inv"]) == [(150, "limite do inversor, a 60% desde 14:00", 840, None)] and r["motivo"] is None
    assert r["usina"] is None and [x["kw"] for x in r["usina_mais"]] == [1500] and r["motivo_usina"] is None


# ── nas rotas que entregam as curvas ───────────────────────────────────────────────────────
class _Livro:
    def __init__(self, linhas, lido="2027-01-01T03:00:00Z"):
        self._l, self._q = linhas, lido

    def linhas(self, esperar=True):
        assert esperar is False, "a curva não pode esperar o banco do Nexus"
        return self._l, False, self._q


@pytest.fixture
def cli(monkeypatch, freeze_now):
    freeze_now("2027-01-01 15:00:00")
    livros = {"usinas": [_usina(2, "Alto Paraná 1", "250", 2.5, 10), _usina(14, "Crateús 1", "100", 5, 50)],
              "de_para": [[14, lim.SISTEMA_PID, "777031", "chave"]], "limitacoes": [_versao(data_id_inicio=20270101)]}
    # cada leitura nova do livro tem a sua hora: aqui, o próprio conteúdo (o índice só se refaz quando ela muda)
    monkeypatch.setattr(app, "_dpf_livro", lambda nome: _Livro(livros[nome], str(livros[nome])))
    linha = lambda i, n, q: {"plant_id": i, "usina": n, "qtd_inversores": q}      # noqa: E731
    monkeypatch.setattr(app, "_pa_linhas_tempo_real", lambda f: {"pv": [linha(18749270, "Alto Paraná 1", 10)], "pg": [linha(31, "Alto Parana 1", 10)],
                                                                 "solaredge": [linha(777031, "Crateus", 50)]}.get(f, []))
    app.app.config["TESTING"] = True
    with app.app.test_client() as c:
        c.livros = livros
        yield c


def _sala(cli, monkeypatch, tmp_path, fonte="pv", pid="18749270", n=1):
    monkeypatch.setattr(app, "CURVA_DIA_DIR", str(tmp_path))
    app._cdia.soma(fonte, pid, [(str(k), f"Inversor {k}", "2027-01-01 12:00:00", 224.0) for k in range(1, n + 1)], app.datetime.now(), pasta=str(tmp_path))
    return cli.get(f"/api/sala/curva-dia?fonte={fonte}&id={pid}").get_json()


def test_a_curva_de_hoje_da_sala_traz_o_limite(cli, monkeypatch, tmp_path):
    d = _sala(cli, monkeypatch, tmp_path, n=10)
    assert d["inv"][0]["kw"][84] == 224 and d["limite"]["inv"][0]["kw"] == 225 and d["limite"]["usina"]["kw"] == 2250
    d = _sala(cli, monkeypatch, tmp_path, "solaredge", "777031", n=16)
    assert d["limite"]["inv"][0] == {"kw": 100, "rotulo": "limite CA do inversor", "dica": d["limite"]["inv"][0]["dica"]}
    assert d["limite"]["usina"]["kw"] == 1600 and "dos 16 inversores" in d["limite"]["usina"]["rotulo"]


def test_a_parte_da_usina_tem_o_limite_dela_e_acha_o_cadastro_pela_usina_inteira(cli, monkeypatch, tmp_path):
    """A Inhapi são três plantas de 3 inversores na API PV ("Inhapi 1 (576)"...), e o cadastro do Nexus tem uma Inhapi de 9. O
    de-para só conhece o nome da usina inteira: sem ele, a tela dizia que a planta não estava ligada ao cadastro."""
    cli.livros["usinas"] = [_usina(70, "Inhapi", "330", 2.97, 9), _usina(71, "Inhapi 2", "N/I", None, None)]
    cli.livros["de_para"] = [[71, "API PV", "Outra", "x"]]
    linha = lambda i, n: {"plant_id": i, "usina": n, "usina_sup": None, "qtd_inversores": 3}      # noqa: E731
    monkeypatch.setattr(app, "_pa_linhas_tempo_real", lambda f: [linha(18748737, "Inhapi 1 (576)"), linha(18748738, "Inhapi 2 (577)")] if f == "pv" else [])
    monkeypatch.setattr(app, "USINA_GRUPO", {"Inhapi 1 (576)": "Inhapi", "Inhapi 2 (577)": "Inhapi"})
    d = _sala(cli, monkeypatch, tmp_path, pid="18748737", n=3)
    assert d["limite"]["inv"][0]["kw"] == 330 and (d["limite"]["usina"]["kw"], d["limite"]["usina"]["rotulo"]) == (990, "limite da usina")
    # a parte com cadastro próprio fica com o dela, mesmo sem a potência: nunca a da usina inteira por cima
    cli.livros["de_para"] = [[71, lim.SISTEMA_PID, "18748738", "chave"]]
    assert _sala(cli, monkeypatch, tmp_path, pid="18748738", n=3)["limite"]["motivo"] == lim.SEM_POTENCIA


def test_o_inversor_que_parou_de_mandar_leitura_conta_na_usina(cli, monkeypatch, tmp_path):
    """Colorado 2, 01/01/2027: 3 dos 4 inversores mandaram leitura, e na API PV a tabela conta só quem mandou (`qtd_inversores`). A
    tela escrevia "limite da usina: 750 kW" com a curva encostada nele, numa usina de 1.000. O cadastro da linha diz 4 (`inv_esp`)."""
    linha = {"plant_id": 18749270, "usina": "Alto Paraná 1", "qtd_inversores": 3, "inv_esp": 4}
    monkeypatch.setattr(app, "_pa_linhas_tempo_real", lambda f: [linha] if f == "pv" else [])
    cli.livros["limitacoes"] = []
    u = _sala(cli, monkeypatch, tmp_path, n=3)["limite"]["usina"]
    assert (u["kw"], u["rotulo"]) == (750, "limite dos 3 inversores da curva") and "A usina tem 4" in u["dica"]
    assert app._limite_potencia("2027-01-01", nomes=("Alto Paraná 1",))["usina"]["kw"] == 1000          # a do gêmeo é a da usina inteira


def test_a_limitacao_dos_inversores_de_outra_planta_nao_entra_na_curva_desta(cli, monkeypatch, tmp_path):
    """A rota passa adiante os inversores da curva ("Inversor 1" a "Inversor 10" aqui) pelo código do Fracttal deles: o gravado no
    cadastro vence o número do nome. O Alto Paraná 1 é metade da usina do cadastro neste teste."""
    cli.livros["usinas"][0] = _usina(2, "Alto Paraná 1", 250, 6.9, 20)
    monkeypatch.setattr(app, "FRAC_COD_INV_DISP", {app._nrm("Alto Paraná 1"): {app._nrm("Inversor 5"): "THPN-APR100-INVR2.4"}})
    cli.livros["limitacoes"] = [_versao(inversores="THPN-APR100-INVR1.3;THPN-APR100-INVR2.4;THPN-APR100-INVR2.5", limite_pct=60)]
    r = _sala(cli, monkeypatch, tmp_path, n=10)["limite"]
    assert [x["rotulo"] for x in r["inv"]] == ["limite do inversor", "limitado a 60%: Inversor 3, 5"] and r["usina"]["kw"] == 2300


def test_quem_diz_que_ha_planta_irma_e_o_tempo_real(cli, monkeypatch, tmp_path):
    """Brodowski e Diamantino, 01/01/2027: o cadastro tem a quantidade de UMA das duas plantas (16 e 10), e a limitação de um inversor
    do skid 2 desceria também a linha do skid 1."""
    linhas = [{"plant_id": 18749270, "usina": "Alto Paraná 1", "qtd_inversores": 10}, {"plant_id": 999, "usina": "Outra parte", "qtd_inversores": 10}]
    monkeypatch.setattr(app, "_pa_linhas_tempo_real", lambda f: linhas if f == "pv" else [])
    cli.livros["limitacoes"] = [_versao(inversores="THPN-APR100-INVR2.3", limite_pct=60)]
    assert _sala(cli, monkeypatch, tmp_path, n=10)["limite"]["usina"]["kw"] == 2400                    # sem irmã, é dela: o número é que não bate
    cli.livros["de_para"] = [[2, lim.SISTEMA_PID, "999", "chave"]]
    r = _sala(cli, monkeypatch, tmp_path, n=10)["limite"]
    assert r["usina"]["kw"] == 2500 and len(r["inv"]) == 1


def test_a_planta_que_e_parte_usa_a_soma_mesmo_sem_limitacao_registrada(cli, monkeypatch, tmp_path):
    linhas = [{"plant_id": 18749270, "usina": "Alto Paraná 1", "qtd_inversores": 10}, {"plant_id": 999, "usina": "Outra parte", "qtd_inversores": 2}]
    monkeypatch.setattr(app, "_pa_linhas_tempo_real", lambda f: linhas if f == "pv" else [])
    cli.livros["usinas"][0], cli.livros["limitacoes"] = _usina(2, "Alto Paraná 1", 250, 2, 12), None
    assert _sala(cli, monkeypatch, tmp_path, n=10)["limite"]["usina"]["kw"] == 2000
    cli.livros["de_para"] = [[2, lim.SISTEMA_PID, "999", "chave"]]
    assert _sala(cli, monkeypatch, tmp_path, n=10)["limite"]["usina"]["kw"] == 2500


def test_a_curva_que_junta_as_plantas_da_usina_e_a_da_usina_inteira(cli, monkeypatch, tmp_path):
    """Ipixuna do Pará, na 2C: a linha da Sala são três plantas da API PV (8, 6 e 6 inversores), e a curva soma os 20. As outras duas
    não são irmãs dela: já estão na curva. A que não tem ligação com o cadastro não apaga a linha."""
    plantas = (18771915, 18771929, 18771930)
    linhas = [{"plant_id": p, "usina": f"Santa Cecilia {k}", "qtd_inversores": q} for k, (p, q) in enumerate(zip(plantas, (8, 6, 6)), 1)]
    monkeypatch.setattr(app, "_pa_linhas_tempo_real", lambda f: linhas if f == "2capi" else [])
    monkeypatch.setattr(app, "CURVA_DIA_DIR", str(tmp_path))
    cli.livros["de_para"], cli.livros["limitacoes"] = [[2, lim.SISTEMA_PID, str(p), "chave"] for p in plantas[:2]], None
    cli.livros["usinas"][0] = _usina(2, "Ipixuna do Pará 1", 250, 4, 20)

    def limite(mudo=0):
        for k, r in enumerate(linhas, 1):
            invs = [(str(k * 100 + n), f"Inversor {k}.{n}", "2027-01-01 12:00:00", 200.0) for n in range(1 + (mudo if k == 3 else 0), r["qtd_inversores"] + 1)]
            app._cdia.soma("2capi", str(r["plant_id"]), invs, app.datetime.now(), pasta=str(tmp_path))
        return cli.get("/api/sala/curva-dia?fonte=2capi&id=18771915").get_json()["limite"]["usina"]
    mudo = limite(mudo=1)
    assert mudo["kw"] == 4000 and limite()["kw"] == 4000                                                 # a capacidade vale: é a usina toda
    cli.livros["usinas"][0] = _usina(2, "Ipixuna do Pará 1", 250, None, 20)
    assert limite() == {"kw": 5000, "rotulo": "limite da usina", "dica": "A soma dos 20 inversores de 250 kW do cadastro do Nexus"}


def test_o_nome_que_o_tempo_real_nao_conhece_nao_faz_da_usina_uma_parte(cli, monkeypatch):
    """O gêmeo só tem o nome. Na 2C a Ipixuna do Pará aparece como Santa Cecilia 1: é ela mesma, e não uma irmã."""
    monkeypatch.setattr(app, "_pa_linhas_tempo_real", lambda f: [{"plant_id": 18771915, "usina": "Santa Cecilia 1", "qtd_inversores": 10}] if f == "2capi" else [])
    cli.livros["de_para"], cli.livros["limitacoes"] = [[2, lim.SISTEMA_PID, "18771915", "chave"]], None
    cli.livros["usinas"][0] = _usina(2, "Ipixuna do Pará 1", 250, 2, 10)
    assert app._limite_potencia("2027-01-01", nomes=("Ipixuna do Pará 1",))["usina"]["kw"] == 2000


def test_a_curva_junta_com_um_inversor_mudo_diz_quantos_a_usina_tem(cli, monkeypatch):
    linhas = [{"plant_id": p, "usina": "x", "qtd_inversores": q} for p, q in ((18771915, 8), (18771929, 6), (18771930, 6))]
    monkeypatch.setattr(app, "_pa_linhas_tempo_real", lambda f: linhas if f == "2capi" else [])
    cli.livros["de_para"] = [[2, lim.SISTEMA_PID, str(r["plant_id"]), "chave"] for r in linhas]
    cli.livros["usinas"][0], cli.livros["limitacoes"] = _usina(2, "Ipixuna do Pará 1", 250, None, 20), None
    us = app._limite_potencia("2027-01-01", "2capi", [r["plant_id"] for r in linhas], curva=_inv(*[f"1.{k}" for k in range(1, 20)]))["usina"]
    assert us["rotulo"] == "limite dos 19 inversores da curva" and us["dica"].endswith("A usina tem 20, e a curva só traz 19")


def test_na_curva_do_gemeo_a_limitacao_tambem_e_so_a_dos_inversores_da_usina(cli, monkeypatch):
    """A curva do gêmeo não traz os inversores: quem diz quais são os da Santarém 1 é o cadastro da plataforma."""
    monkeypatch.setattr(app, "_pa_linhas_tempo_real", lambda f: [{"plant_id": 18749270, "usina": "Alto Paraná 1", "qtd_inversores": 10}] if f == "pv" else [])
    monkeypatch.setattr(app, "POWER_INV_DISP", {app._nrm("Alto Paraná 1"): {f"inversor1.{k}": 300 for k in range(1, 11)}})
    cli.livros["usinas"][0] = _usina(2, "Alto Paraná 1", 250, 6.9, 20)
    cli.livros["limitacoes"] = [_versao(inversores="THPN-APR100-INVR2.3", limite_pct=60)]
    assert app._limite_potencia("2027-01-01", nomes=("Alto Paraná 1",))["usina"]["kw"] == 2500
    cli.livros["limitacoes"] = [_versao(inversores="THPN-APR100-INVR1.3", limite_pct=60)]
    assert app._limite_potencia("2027-01-01", nomes=("Alto Paraná 1",))["usina"]["kw"] == 2400


def test_quem_abre_a_lista_renova_os_livros_da_linha_sem_esperar(cli, monkeypatch):
    """A limitação registrada de noite: só a curva lia o livro dela, e a primeira usina aberta de manhã saía com a linha da véspera."""
    lidos = []
    monkeypatch.setattr(app, "_dpf_livro", lambda nome: lidos.append(nome) or _Livro([]))
    monkeypatch.setattr(app, "_entrada_tr_disparar", lambda *a, **k: False)
    monkeypatch.setattr(app, "_entrada_tr_payload", lambda: {"grupos": []})
    assert cli.get("/api/entrada/tempo-real").status_code == 200 and {"usinas", "de_para", "limitacoes"} <= set(lidos)
    lidos.clear(); monkeypatch.setattr(app, "_gerencial_payload", lambda **k: {"erro": "fora do ar"})      # noqa: E702
    assert cli.get("/api/analise/usinas").status_code == 503 and "limitacoes" in lidos
    monkeypatch.setattr(app, "_dpf_livro", lambda nome: (_ for _ in ()).throw(OSError("disco")))
    assert cli.get("/api/entrada/tempo-real").status_code == 200


def test_cada_dia_da_potencia_traz_o_limite_daquele_dia(cli, monkeypatch):
    dia = {"situacao": "ok", "inversores": [{"nome": "Inversor 1", "pontos": [[720, 249.0]]}], "sem_leitura": [], "faltaram": []}
    guardado = {}
    monkeypatch.setattr(app, "_pa_dia", lambda fam, f, p, d, agora=None: guardado.setdefault(d.isoformat(), dict(dia, dia=d.isoformat())))
    r = cli.get("/api/relatorio/potencia-ativa?fonte=pv&usina=18749270&ini=2026-12-31&fim=2027-01-01").get_json()
    assert [(d["dia"], d["limite"]["inv"][0]["kw"]) for d in r["dias"]] == [("2026-12-31", 250), ("2027-01-01", 225)]
    assert all("limite" not in d for d in guardado.values())        # a cópia do dia não guarda o limite: o cadastro muda


def test_as_curvas_e_o_gemeo_da_analise_trazem_o_limite(cli, monkeypatch):
    monkeypatch.setattr(app, "_au_curva_fonte", lambda u: ("pg", "pg", "31"))
    monkeypatch.setattr(app, "_au_curva_dia", lambda *a: {"pot": {"Inversor 1": {720: 249.0}}, "poa": {}})
    monkeypatch.setattr(app, "_pg_curva_com_copia", lambda *a: {"inversores": []})
    monkeypatch.setattr(app, "_au_gemeo_id", lambda u, completo=False: 9)
    monkeypatch.setattr(app, "_au_gemeo_dia", lambda gid, dia: {"curva": [{"hora": "12:00", "esperado_kw": 2400, "medido_kw": 2450}]})
    for rota in ("curvas", "gemeo"):
        j = cli.get(f"/api/analise/{rota}?usina=Alto Paraná 1&dia=2026-12-31").get_json()
        assert j["limite"]["inv"][0]["kw"] == 250, rota
        # a curva só trouxe 1 dos 10 inversores; a do gêmeo é a da usina inteira
        assert j["limite"]["usina"]["kw"] == (250 if rota == "curvas" else 2500), rota


@pytest.mark.parametrize("livros", [{"usinas": None}, {"usinas": []}, "quebra"])
def test_sem_o_cadastro_do_nexus_a_curva_vem_igual_e_nada_se_afirma(cli, monkeypatch, tmp_path, livros):
    def le(nome):
        if livros == "quebra":
            raise OSError("disco")
        return _Livro(livros.get(nome, []))
    monkeypatch.setattr(app, "_dpf_livro", le)
    d = _sala(cli, monkeypatch, tmp_path)
    assert d["inv"][0]["kw"][84] == 224 and d["limite"] is None


def test_o_livro_das_limitacoes_que_ainda_nao_existe_nao_tira_a_linha(cli, monkeypatch, tmp_path):
    """Em 01/01/2027 ninguém tinha registrado limitação nenhuma: o livro nem existia no banco."""
    cli.livros["limitacoes"] = None
    assert _sala(cli, monkeypatch, tmp_path)["limite"]["inv"][0]["kw"] == 250


def test_o_cadastro_novo_vale_sem_reiniciar(cli, monkeypatch, tmp_path):
    cli.livros.update(limitacoes=[])
    assert _sala(cli, monkeypatch, tmp_path)["limite"]["inv"][0]["kw"] == 250
    novo = [_usina(2, "Alto Paraná 1", "300", 2.5, 10)]
    monkeypatch.setattr(app, "_dpf_livro", lambda n: _Livro({"usinas": novo}.get(n, []), "2027-01-01T18:00:00Z"))
    assert _sala(cli, monkeypatch, tmp_path)["limite"]["inv"][0]["kw"] == 300


def test_a_copia_antiga_do_cadastro_nao_vira_falta_de_cadastro(cli, monkeypatch, tmp_path):
    """Logo depois da publicação, o arquivo do servidor tem só as colunas de antes: a potência que falta nele não é a que falta no
    Nexus. Nada se afirma até a leitura nova (10 min no pior caso), e o resto que usa o registro segue igual."""
    antiga = [2, "THPN-APR100", "Alto Paraná 1", "OPERAÇÃO", 1, 3.257, 3.26, None]
    assert dpf.CAB_USINAS[:8] == ("usina_id", "codigo", "nome", "status", "cliente_id", "potencia_real", "potencia_contratual", "excluido")
    assert lim.indice([antiga], []) is None and dpf.registro([antiga])[0]["kwp"] == 3257
    cli.livros["usinas"] = [antiga]
    assert _sala(cli, monkeypatch, tmp_path)["limite"] is None


def test_a_usina_que_o_cadastro_nao_tem_sai_com_o_motivo(cli, monkeypatch, tmp_path):
    """Em 01/01/2027 a Caroá 1.1, a Caroá 1.2 e a Sol Maior 2 - TO não tinham ligação com o cadastro: a tela diz isso, em vez de
    deixar procurar a linha."""
    monkeypatch.setattr(app, "_pa_linhas_tempo_real", lambda f: [{"plant_id": 18746543, "usina": "Caroá 1.1", "qtd_inversores": 28}])
    d = _sala(cli, monkeypatch, tmp_path, pid="18746543")
    assert d["limite"]["inv"] == [] and d["limite"]["usina"] is None and d["limite"]["motivo"] == d["limite"]["motivo_usina"] == lim.SEM_LIGACAO
    cli.livros["de_para"] = None                            # o de-para ainda não foi lido: não há como afirmar
    assert _sala(cli, monkeypatch, tmp_path, pid="18746543")["limite"] is None


def test_so_com_o_nome_duas_usinas_iguais_nao_se_chutam(cli, monkeypatch):
    """A Linhares 1 da Thopen (200 kW) e a da Axis (250): a curva do gêmeo só traz o nome."""
    cli.livros["usinas"], cli.livros["de_para"] = REG, DP
    monkeypatch.setattr(app, "_pa_linhas_tempo_real", lambda f: [{"plant_id": 18743628, "usina": "Linhares 1", "qtd_inversores": 10}] if f == "pv" else [])
    assert app._limite_potencia("2027-01-01", nomes=("Linhares 1",))["inv"][0]["kw"] == 200
    monkeypatch.setitem(app._axs_cache, "payload", {"rows": [{"plant_id": "linhares", "usina": "Linhares 1", "qtd_inversores": 8}]})
    assert app._limite_potencia("2027-01-01", nomes=("Linhares 1",)) is None
    r = app._limite_potencia("2027-01-01", "axis", "linhares", ("Linhares 1",), curva=_inv(*range(1, 9)))
    assert r["inv"][0]["kw"] == 250 and r["usina"]["kw"] == 2000


def test_a_mesma_usina_em_duas_fontes_e_uma_so(cli, monkeypatch):
    monkeypatch.setattr(app, "_pa_linhas_tempo_real", lambda f: {"pv": [{"plant_id": 1, "usina": "Alto Paraná 1", "qtd_inversores": 10}],
                                                                 "pg": [{"plant_id": 2, "usina": "Alto Parana 1", "qtd_inversores": 10}]}.get(f, []))
    assert app._limite_potencia("2026-12-31", nomes=("Alto Paraná 1",))["usina"]["kw"] == 2500
