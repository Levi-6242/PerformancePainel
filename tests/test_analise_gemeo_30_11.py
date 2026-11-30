# -*- coding: utf-8 -*-
"""O gêmeo digital dentro da Análise das usinas (30/11/2026). Levi: "o gêmeo digital, seria uma extensão da análise das
usinas, e deixaria de ficar ter uma tela só para ele"; "enxugar [...] uma coisa mais direta e minimalista". Desenho
aprovado na Santarém 2: "Pelo gêmeo digital" embaixo da cascata, a coluna "Perda pelo gêmeo" nos inversores e, no dia, o
inversor parado na curva e o sensor quando falha. O serviço do gêmeo é dublado (`_au_gemeo_get`): nada vai à rede."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import analise_usinas as AU
import app

RAIZ = Path(__file__).resolve().parents[1] / "plataforma"


def _dia(esp, med, par=0.0, trk=0.0, stri=0.0, clip=0.0, res=0.0, invs=None, acoes=None, sensor=None, paradas=None):
    return {"cascata": {"e_esperado": esp, "e_medido": med, "delta": med - esp, "inv_parado": par, "tracker": trk,
                        "string": stri, "clipping": clip, "residuo": res},
            "inversores": invs or [], "acoes": acoes or [], "sensor": sensor or {}, "paradas": paradas or [], "curva": []}


def test_o_mes_e_a_soma_dos_dias_que_o_gemeo_tem_em_mwh():
    dias = [("2026-11-06", _dia(20000, 16000, par=2200, stri=300, res=1500,
                                invs=[{"nome": "Inversor 2.7", "inv_parado": 2200, "string": 0, "tracker": 0, "residuo": 0},
                                      {"nome": "Inversor 2.5", "inv_parado": 0, "string": 300, "tracker": 0, "residuo": 80}])),
            ("2026-11-07", None),                                   # o gêmeo não respondeu: fora da conta
            ("2026-11-08", {"cascata": None}),                      # o gêmeo não modelou: fora da conta
            ("2026-11-09", _dia(21000, 17000, par=2300, clip=400, res=1300,
                                invs=[{"nome": " Inversor  2.7 ", "inv_parado": 2300, "string": 0, "tracker": 0, "residuo": 0}]))]
    r = AU.gemeo_do_mes(dias)
    assert (r["n_dias"], r["de"], r["ate"]) == (2, "2026-11-06", "2026-11-09")
    assert (r["esp"], r["med"], r["par"], r["str"], r["clip"], r["res"], r["trk"]) == (41.0, 33.0, 4.5, 0.3, 0.4, 2.8, 0.0)
    # esperado − medido = as causas (a régua do gêmeo)
    assert round(r["esp"] - r["med"], 3) == round(r["par"] + r["trk"] + r["str"] + r["clip"] + r["res"], 3)
    assert r["inversores"] == {"Inversor 2.5": {"par": 0.0, "str": 0.3, "trk": 0.0, "res": 0.08},
                               "Inversor 2.7": {"par": 4.5, "str": 0.0, "trk": 0.0, "res": 0.0}}
    assert AU.gemeo_do_mes([])["n_dias"] == 0


def test_o_sensor_do_dia_so_quando_falha():
    falha = {"acoes": [{"tipo": "sensor_em_falha", "porque": "razão POA/GHI fora da faixa das 00:00 às 00:00. A POA medida é "
                                                             "a ENTRADA do modelo"}]}
    assert AU.sensor_do_dia(falha) == "razão POA/GHI fora da faixa"
    assert AU.sensor_do_dia({"sensor": {"congelado": True}}) == "sensor de irradiância congelado"
    assert "rendimento impossível" in AU.sensor_do_dia({"sensor": {"sensor_baixo": True}})
    assert AU.sensor_do_dia({"acoes": [{"tipo": "inversor_parado"}], "sensor": {"congelado": False}}) == ""


@pytest.fixture
def gem(monkeypatch):
    pedidos = []

    def falso(caminho, **p):
        pedidos.append((caminho, p))
        d = p.get("dia")
        if d == "2026-10-02":
            raise ConnectionError("fora")
        return _dia(10000, 9000, par=600, res=400,
                    invs=[{"nome": "Inversor 1.2", "inv_parado": 600, "string": 0, "tracker": 0, "residuo": 0}],
                    acoes=[{"tipo": "sensor_em_falha", "porque": "razão POA/GHI fora da faixa das 06:00 às 07:00."},
                           {"tipo": "inversor_parado", "acao": "Abrir OS", "equipamento": "Inversor 1.2", "kwh": 600}],
                    paradas=[{"hora_ini": "07:15", "hora_fim": "17:45", "n": 1, "de": 3, "equipamentos": ["Inversor 1.2"],
                              "kwh": 600}])
    monkeypatch.setattr(app, "_au_gemeo_get", falso)
    monkeypatch.setattr(app, "_au_gemeo_id", lambda u, completo=False: 7 if u == "Usina A" else None)
    app._AU_GEMEO_DIAS.clear()
    app.app.config["TESTING"] = True
    with app.app.test_client() as c:
        c.pedidos = pedidos
        yield c
    app._AU_GEMEO_DIAS.clear()


def test_a_rota_do_mes_soma_os_dias_do_mes_e_guarda_a_copia(gem):
    j = gem.get("/api/analise/usina/gemeo?usina=Usina A&mes=2026-10").get_json()
    # outubro: 31 dias pedidos, um falhou (fica fora), 30 na conta
    assert (j["n_dias"], j["dias_no_mes"], j["de"], j["ate"]) == (30, 31, "2026-10-01", "2026-10-31")
    assert (j["esp"], j["med"], j["par"], j["res"]) == (300.0, 270.0, 18.0, 12.0)
    assert j["inversores"]["Inversor 1.2"]["par"] == 18.0
    n = len(gem.pedidos)
    assert n == 31 and all(c == "api/usina/7" and p["periodo"] == "dia" for c, p in gem.pedidos)
    gem.get("/api/analise/usina/gemeo?usina=Usina A&mes=2026-10")
    assert len(gem.pedidos) == n + 1                                 # só o dia que falhou é pedido de novo
    assert gem.get("/api/analise/usina/gemeo?usina=Usina Z&mes=2026-10").get_json()["sem_gemeo"] is True
    assert gem.get("/api/analise/usina/gemeo?usina=Usina A&mes=2026-13").status_code == 400


def test_a_rota_do_dia_leva_o_parado_e_o_sensor(gem):
    j = gem.get("/api/analise/gemeo?usina=Usina A&dia=2026-10-05").get_json()
    assert j["paradas"] == [{"ini": "07:15", "fim": "17:45", "n": 1, "de": 3, "eq": ["Inversor 1.2"], "kwh": 600}]
    assert j["sensor"] == "razão POA/GHI fora da faixa"
    assert [a["tipo"] for a in j["acoes"]] == ["inversor_parado"]      # o sensor sai das sugestões e vira a linha
    # o mesmo dia já lido para o mês não é pedido de novo
    n = len(gem.pedidos)
    gem.get("/api/analise/gemeo?usina=Usina A&dia=2026-10-05")
    assert len(gem.pedidos) == n


def _tela():
    return (RAIZ / "templates" / "analise_usinas.html").read_text(encoding="utf-8")


def test_a_tela_tem_as_tres_pecas_e_some_sem_o_gemeo():
    h = _tela()
    assert "function lenteGemeo()" in h and "Pelo gêmeo digital" in h and "${lenteGemeo()}" in h
    assert "if (!gemOk()) return \"\";" in h                           # sem o gêmeo, nada (sem bloco vazio)
    assert "Perda pelo gêmeo</th>` : \"\"}" in h and "colspan=\"${comG ? 9 : 8}\"" in h
    assert "inversores parado" in h and "Sensor da estação com problema neste dia" in h
    assert "/api/analise/usina/gemeo?usina=" in h and "lerGemeoMes();" in h


@pytest.mark.skipif(not shutil.which("node"), reason="sem o node")
def test_o_javascript_da_tela_tem_sintaxe_valida(tmp_path):
    h = _tela()
    # bloco a bloco, só sem as marcas do Jinja ({% raw %}): o JS da tela está todo dentro do raw
    scripts = re.findall(r"<script>(.*?)</script>", h, re.S)
    assert len(scripts) >= 2
    for n, b in enumerate(scripts):
        f = tmp_path / f"analise{n}.js"
        f.write_text(re.sub(r"\{%.*?%\}", "", b, flags=re.S), encoding="utf-8")
        r = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
        assert r.returncode == 0, (n, r.stderr[:800])


# ── o aviso da temperatura (30/11/2026, Levi: "começa com Irecê 2 e CPP100, com o aviso") ────────────────────────────
@pytest.mark.parametrize("cat, aviso", [({"id": 7, "fonte": "scada", "tem_temperatura": False}, True),
                                        ({"id": 7, "fonte": "sunop", "tem_temperatura": True}, False),
                                        ({"id": 7, "fonte": "pg"}, False)])     # gêmeo antigo, sem a chave: nada se afirma
def test_o_mes_diz_quando_a_usina_nao_tem_temperatura(gem, monkeypatch, cat, aviso):
    """Sem temperatura do módulo nem do ar na estação, o gêmeo usa 25 °C fixos e o que o sol pedia sai alto ao meio-dia.
    Quem sabe é o catálogo do gêmeo (`tem_temperatura`), não a fonte: o supervisório pode mandar a temperatura."""
    monkeypatch.setattr(app, "_au_gemeo_id", lambda u, completo=False: (dict(cat) if completo else 7) if u == "Usina A" else None)
    j = gem.get("/api/analise/usina/gemeo?usina=Usina A&mes=2026-10").get_json()
    assert j["n_dias"] == 30 and j["sem_temperatura"] is aviso


def test_a_tela_avisa_sem_temperatura_numa_linha_apagada():
    h = _tela()
    assert "G.sem_temperatura ?" in h and ".gem-nota{" in h
    assert ("Sem temperatura do módulo nesta usina: o que o sol pedia pode sair até uns 10% alto ao meio-dia." in h)
