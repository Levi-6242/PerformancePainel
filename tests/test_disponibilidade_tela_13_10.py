# -*- coding: utf-8 -*-
"""Tela Disponibilidade (/gerencial/disponibilidade) — os pedidos do Levi em 13/10/2026:

3. "Em Disponibilidade tire esse aviso de "24 OS(s) de religamento ainda abertas sem data final" deixe como um
   informação de atenção em um ícone de exclamação acima do filtro do mês, ao clicar no ícone aparece a mensagem!"
4. "Em disponibilidade nos KPIS tire a informação de disponibilidade por queda e por equipamento, deixe só o valor
   principal"
5. "Em disponibilidade visão "o que derruba o mês" estou achando muita informação. (...) Tem que deixar mais enxuto.
   "Usina - Equipamento (Inversor 1.1, Usina, Cabine 1, Skid 1 etc)" Abaixo ficaria: "OS X Tipo de tarefa Data do
   evento e data fim da atividade - hora solar. E mantém a perda ao lado!"
6. "Em disponibilidade mude a disponibilidade por usina e deixe disponibilidade por cliente! Ao clicar na linha vai
   expandir as usinas daquele cliente! ao clicar na usina aparecerá as OSs em formato de dril down!!!"

Em 13/10 só a apresentação mudou: o cliente pondera as usinas dele pela MESMA conta do total, então fecha com ele. Em
15/10/2026 a regra mudou (Levi: só o Fracttal, OS abertas contando, nada de geração), e o gabarito
`tests/fixtures/disp_antes_13_10.json` (a saída de 13/10) é a régua do que podia mudar: só a OS 20 (o dia 11/07 que a
geração "desmentia" na Beta 1 volta a contar) e a OS 40 (aberta sem data final na Delta desde 25/07 09:00, que entrava
com 0 h, conta até o fim do mês). Contas à mão, julho/2026 (31 dias × 12 h = 372 h): Alfa 14,5 h em 1.000 kWp, Beta 1
24 h e Beta 2 27 h em 500, Gama 7,75 h em 800 e Delta 82,5 h em 300 (a 42: 3 h num inversor de metade da usina = 1,5 h;
a 40: 9 h em 25/07 + 6 × 12 h = 81 h). A página saiu em 02/12/2026 (a Análise das usinas a substituiu) e os testes da
tela saíram com ela; fica a prova do módulo contra o gabarito, que a API da Disponibilidade segue servindo.
"""
import json
import pathlib
from datetime import datetime

import pytest

import app
import disponibilidade as dm
from disponibilidade import calcular

RAIZ = pathlib.Path(app.__file__).resolve().parents[1]
GAB = json.loads((RAIZ / "tests" / "fixtures" / "disp_antes_13_10.json").read_text(encoding="utf-8"))
MES = "2026-07"


def _calcula(entrada=None):
    e = entrada or GAB["entrada"]
    return calcular(e["wos"], e["equip"], datetime.fromisoformat(e["per_ini"]), datetime.fromisoformat(e["per_fim"]),
                    agora=datetime.fromisoformat(e["agora"]))


@pytest.fixture
def servir(tmp_path, monkeypatch):
    """A rota de verdade servindo um índice gravado numa pasta temporária (o web só lê o arquivo do worker)."""
    monkeypatch.setattr(app, "_FRAC_DISP_FILE", str(tmp_path / "frac_disp_index.json"))
    monkeypatch.setattr(app, "_FRAC_DISP_STATUS", str(tmp_path / "frac_disp_status.json"))
    monkeypatch.setattr(app, "_frac_disp_mem", {"mtime": 0.0, "dados": {}})
    monkeypatch.setattr(app, "DASH_PASSWORD", "")
    web = app.app.test_client()

    def _servir(mes_calc, cliente=""):
        (tmp_path / "frac_disp_index.json").write_text(
            json.dumps({"ts": 1784000000.0, "meses": {MES: mes_calc}}, ensure_ascii=False), encoding="utf-8")
        app._frac_disp_mem.update(mtime=0.0, dados={})
        r = web.get(f"/api/gerencial/disponibilidade?mes={MES}" + (f"&cliente={cliente}" if cliente else ""))
        assert r.status_code == 200
        return r.get_json()
    return _servir


# ── 0. o que a regra de 15/10 mudou, e só isso ──────────────────────────────────────────────────────────────────────
@pytest.fixture(autouse=True)
def _janela_de_antes(monkeypatch):
    """Estes testes provam outras regras com usinas fictícias do cliente "Thopen" e números das 06–18 h: ficam nessa
    janela. A da Thopen, 07:30–17:30 desde 05/11/2026, tem teste próprio (test_janela_thopen.py)."""
    monkeypatch.setattr(dm, "JANELA_POR_CLIENTE", {})


def test_o_modulo_so_muda_o_que_a_regra_de_15_10_mudou():
    """Sobre a entrada gravada, a saída é a de 13/10 (6ad711e) com só o que a regra nova pede: a OS 20 conta os dois dias
    na Beta 1 (o juiz da geração saiu) e a OS 40, aberta sem data final, conta de 25/07 09:00 até o fim do mês na Delta.
    O resto (Alfa, Beta 2, Gama, as outras OS e os outros dias) fica igual, valor a valor. A perda de cada OS em cada
    usina (`kwh_usina`) soma a da OS e a da usina, e a parcela de cada OS em cada dia (`os` no diário) soma o h_eq."""
    novo = json.loads(json.dumps(_calcula(), ensure_ascii=False))
    antes = json.loads(json.dumps(GAB["saida"], ensure_ascii=False))
    partes = {o["folio"]: o.pop("kwh_usina") for o in novo["oss"]}
    do_dia = {(u, d): v.pop("os") for u, dias in novo["diario"].items() for d, v in dias.items()}
    for (u, d), lst in do_dia.items():
        assert lst and abs(sum(x["h"] for x in lst) - novo["diario"][u][d]["h_eq"]) <= 0.002 * len(lst), (u, d)
    for o in novo["oss"]:
        assert sum(partes[o["folio"]].values()) == o["kwh"], o["folio"]
    for u in novo["usinas"]:
        assert sum(p.get(u["usina"], 0) for p in partes.values()) == u["kwh"], u["usina"]
        assert sum(1 for p in partes.values() if u["usina"] in p) == u["n_os"], u["usina"]
    assert partes[20] == {"Beta 1": 12000, "Beta 2": 12000} and partes[40] == {"Delta": 24300}

    # o que é da regra nova: a fonte, e a lista do que alinhar no lugar do cenário das abertas
    assert novo.pop("fonte") == "Fracttal" and "cenario_abertas" in antes
    antes.pop("cenario_abertas")
    assert {a["folio"]: a["motivo"] for a in novo.pop("alinhar")} == {
        20: "religamento de 36 h: conferir as datas; site agrupado sem a usina na descrição: contei o grupo inteiro",
        35: "fim antes do evento, sem data de criação: conta 0 h",
        70: "sem data final na tarefa: usei a data final da WO",
        40: "OS aberta sem data final: conta enquanto estiver aberta (21 dias em aberto)"}

    # usinas: Beta 1 (24 h × 500 kWp) e Delta (82,5 h × 300 kWp)
    for u in novo["usinas"]:
        assert u.pop("janela_h") == [6, 18], u["usina"]                    # o período solar (05/11/2026), 06–18 aqui
    us_n, us_a = {u["usina"]: u for u in novo["usinas"]}, {u["usina"]: u for u in antes["usinas"]}
    assert {u for u in us_n if us_n[u] != us_a[u]} == {"Beta 1", "Delta"}
    b1, dl = us_n["Beta 1"], us_n["Delta"]
    assert (b1["h_perdidas"], b1["disp"], b1["kwh"], b1["n_os"]) == (24.0, 93.55, 12000, 1)      # 1 − 24 ÷ 372
    assert (dl["h_perdidas"], dl["disp"], dl["kwh"], dl["n_os"]) == (82.5, 77.82, 24750, 3)      # 1 − 82,5 ÷ 372
    assert dl["inversores"] == [{"inversor": "Inversor 1.1", "cabine": 1, "disp": 77.42, "h_perdidas": 84.0},
                                {"inversor": "Inversor 1.2", "cabine": 1, "disp": 78.23, "h_perdidas": 81.0}]
    # clientes: TesteCo 1 − 40.000 ÷ (2.000 × 372); OutraCo 1 − 30.950 ÷ (1.100 × 372)
    assert {c["cliente"]: c["disp"] for c in novo["clientes"]} == {"TesteCo": 94.62, "OutraCo": 92.44}

    # diário: só o 11/07 da Beta 1 e os dias da Delta de 25 a 31/07, que antes não tinham perda
    dias_novos = {(u, d) for u, dias in novo["diario"].items() for d in dias
                  if antes["diario"].get(u, {}).get(d) != novo["diario"][u][d]}
    assert dias_novos == {("Beta 1", "2026-07-11")} | {("Delta", f"2026-07-{d}") for d in range(25, 32)}
    assert all(d in novo["diario"][u] for u, dias in antes["diario"].items() for d in dias)
    assert novo["diario"]["Delta"]["2026-07-25"]["h_eq"] == 9.0 and novo["diario"]["Delta"]["2026-07-31"]["h_eq"] == 12.0

    # OS: só a 20 (sem o dia exonerado), a 35 (o aviso diz que não tem criação) e a 40 (conta até o fim do mês)
    os_n, os_a = {o["folio"]: o for o in novo["oss"]}, {o["folio"]: o for o in antes["oss"]}
    assert set(os_n) == set(os_a)
    # campos: entram a criação e os dias em aberto (para o "alinhar"); sai o dia exonerado pela geração
    criada = {f: (o.pop("criada"), o.pop("dias_aberta")) for f, o in os_n.items()}
    assert {f: v for f, v in criada.items() if v != (None, None)} == {40: (None, 21)}
    assert {f for f, o in os_a.items() if o.pop("dias_exonerados")} == {20}
    assert {f for f in os_n if os_n[f] != os_a[f]} == {20, 35, 40}
    assert (os_n[20]["kwh"], os_n[40]["kwh"], os_n[40]["h_solar"], os_n[40]["fim"]) == (24000, 24300, 81.0, None)
    assert os_n[40]["aberta"] is True

    for k in ("usinas", "clientes", "diario", "oss"):
        novo.pop(k), antes.pop(k)
    assert novo == antes                                         # período e lacunas: iguais


