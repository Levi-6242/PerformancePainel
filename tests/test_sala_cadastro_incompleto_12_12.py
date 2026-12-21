# -*- coding: utf-8 -*-
"""Cadastro incompleto fora das Ocorrências da Sala (12/12/2026).

Levi, 12/12/2026, pedindo a revisão das Ocorrências: "Se os dados são confiáveis, se não tem nenhum dado que fica se
repetindo ali diariamente"; e, vendo o resultado, "Sim, começa" para tirar do feed o que é cadastro incompleto.

O caso: Monte Aprazível (API PV, planta 18746473) entrou na régua em 10/12 sem o número de strings dos inversores no
cadastro. A fonte manda 32 entradas por inversor e só 6 ou 7 têm string; sem o número, a régua não separa entrada vazia de
string parada e abriu 255 "strings sem corrente" em 10 inversores, com 18.734 kWh de perda que não existe (o tempo real
das 15:38 dizia 0 sem corrente). No pacote de dezembro, 774 das 972 strings em aberto eram disso (as outras: Caroá e
Aparecida do Taboado, inversor fora do cadastro, "sem kWp").

A regra: o episódio e a linha que o `falhas_job` marca com "sem kWp" ou "strings esperadas ausentes (20)" não são
ocorrência; vão para uma lista própria (usina, inversor, o que falta). Vale na tela e no sino."""
import json
import shutil
import subprocess
from datetime import date, timedelta
from pathlib import Path

import pytest

import sala_controle as S

RAIZ = Path(__file__).resolve().parents[1]
TPL = (RAIZ / "plataforma" / "templates" / "sala_controle.html").read_text(encoding="utf-8")
JOB = (RAIZ / "plataforma" / "falhas_job.py").read_text(encoding="utf-8")

HOJE = date.today().isoformat()
ONTEM = (date.today() - timedelta(days=1)).isoformat()
SEM_N = "strings esperadas ausentes (20)"


def _ep(usina, pid, inv, s, flags=(), d0=ONTEM, perda=10.0, cliente="Thopen"):
    return {"fonte": "pv", "plant_id": pid, "cliente": cliente, "usina": usina, "inversor": inv, "string": s,
            "inicio": d0 + " 07:20", "fim": None, "d0": d0, "d1": HOJE, "dias": 2, "h_sol": 9.0, "perda_kwh": perda,
            "flags": list(flags)}


def _row(usina, pid, inv, dia, qtd, strings, perda, flags=(), cliente="Thopen"):
    return {"fonte": "pv", "plant_id": pid, "cliente": cliente, "usina": usina, "inversor": inv, "dia": dia, "qtd": qtd,
            "strings": strings, "dur_h": 9.0, "perda_kwh": perda, "flags": list(flags)}


def _pacote():
    eps = [_ep("Monte Teste", "1", "Inversor 1", s, [SEM_N, "sem geração no dia (4,5 kWh/kWp)"]) for s in ("Ipv7", "Ipv8", "Ipv9")]
    eps.append(_ep("Monte Teste", "1", "Inversor 2", "Ipv1", ["sem geração no dia (4,5 kWh/kWp)"], perda=5.0))
    eps += [_ep("Sem Kwp", "2", "INVERSOR02", s, ["sem kWp"], perda=0.0) for s in ("Ipv1", "Ipv2")]
    rows = []
    for dia in (ONTEM, HOJE):
        rows.append(_row("Monte Teste", "1", "Inversor 1", dia, 3, "Ipv7, Ipv8, Ipv9", 15.0, [SEM_N]))
        rows.append(_row("Monte Teste", "1", "Inversor 2", dia, 1, "Ipv1", 2.5))
        rows.append(_row("Sem Kwp", "2", "INVERSOR02", dia, 2, "Ipv1, Ipv2", 0.0, ["sem kWp"]))
    return {"gerado_em": HOJE + " 14:08", "strings": {"rows": rows, "episodios": eps}, "trackers": {"rows": []}}


# ── a regra, no servidor ─────────────────────────────────────────────────────────────────────────────────────────────
def test_as_marcas_sao_as_que_a_regua_escreve():
    # se o falhas_job mudar o texto da marca, este teste quebra antes de a Sala voltar a mostrar as falsas
    assert 'flags.add("sem kWp")' in JOB and 'flags.add("strings esperadas ausentes (20)")' in JOB


def test_o_que_falta_no_cadastro():
    assert S.cadastro_incompleto({"flags": ["sem kWp"]}) == "kwp"
    assert S.cadastro_incompleto({"flags": ["sem geração no dia (4,5 kWh/kWp)", SEM_N]}) == "strings"
    assert S.cadastro_incompleto({"flags": ["sem geração no dia (4,5 kWh/kWp)", "trava não conferida (sem de-para)"]}) == ""
    assert S.cadastro_incompleto({}) == "" and S.cadastro_incompleto({"flags": None}) == ""


def test_o_sino_nao_conta_a_string_de_cadastro_incompleto():
    r = S.novas_por_usina(_pacote(), None, ONTEM + " 00:00", set(), HOJE)
    assert r == [{"usina": "Monte Teste", "strings": 1, "inversores": 1, "trackers": 0, "inv": ["Inversor 2"], "trk": []}]


def test_o_aviso_do_tempo_real_nao_sai_para_cadastro_incompleto():
    p = _pacote()
    p["strings"]["episodios"] = [_ep("Monte Teste", "1", "Inversor 1", "Ipv7", [SEM_N], d0=HOJE),
                                 _ep("Monte Teste", "1", "Inversor 2", "Ipv1", d0=HOJE),
                                 _ep("Sem Kwp", "2", "INVERSOR02", "Ipv1", ["sem kWp"], d0=HOJE)]
    assert list(S.ocorrencias_de_hoje(p, HOJE)) == [f"s|Monte Teste|Inversor 2|Ipv1|{HOJE}"]


# ── a tela: o pacote separado antes de qualquer conta, rodado no node ────────────────────────────────────────────────
def _bloco(ini, fim):
    i = TPL.index(ini)
    return TPL[i:TPL.index(fim, i) + len(fim)]


def _node(js):
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    base = ('const NOME = {"thopen-pv": "Thopen"}; let D = null;\n'
            + _bloco("const isoDe = ", "\n") + _bloco("const CLI = ", "\n") + _bloco("const natural = ", "\n")
            + _bloco("const FORA_DA_SALA = ", "!FORA_DA_SALA.has(id);") + "\n"
            + _bloco("function ultimoFechado(", "\n}\n")
            # o estado da queda é o que o worker publica (19/12/2026): `montar` o lê pelo `estStr` (o `trkAb`, do
            # tracker, mora logo depois do OC_TOL_MIN e vem no bloco de baixo)
            + _bloco("const estStr = ", "\n")
            + _bloco("const cadFalta = ", "\n") + _bloco("function separaCadastro(", "\n}\n")
            + _bloco("function montar(", "\n  return d;\n}\n")
            # do OC_TOL_MIN ao fim de `ocorrenciasDe` (desde 14/12/2026 ela fecha com a linha dos sem comunicação,
            # não mais no `.reverse()`, e lê o `DESC` e o `scSegue`, que moram no meio do caminho)
            + _bloco("const OC_TOL_MIN = ", "\nfunction ocorrenciasDe(")[:-len("function ocorrenciasDe(")]
            + _bloco("function ocorrenciasDe(", "\n}\n"))
    p = subprocess.run([node, "-e", base + js], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


ENT = {"grupos": [{"fonte_id": "thopen-pv", "usinas": [{"usina": "Monte Teste", "plant_id": "1", "status": "ok"},
                                                      {"usina": "Sem Kwp", "plant_id": "2", "status": "ok"}]}]}


def test_separa_o_pacote_e_lista_por_inversor():
    r = _node(f"const x = separaCadastro({json.dumps(_pacote())});"
              "process.stdout.write(JSON.stringify({eps: x.fal.strings.episodios.map(e => e.inversor + '|' + e.string),"
              " rows: x.fal.strings.rows.length, cad: x.cad}));")
    assert r["eps"] == ["Inversor 2|Ipv1"] and r["rows"] == 2
    cad = {c["usina"] + "|" + c["inversor"]: c for c in r["cad"]}
    assert set(cad) == {"Monte Teste|Inversor 1", "Sem Kwp|INVERSOR02"}
    m = cad["Monte Teste|Inversor 1"]
    assert (m["falta"], m["n"], m["d0"], m["kwh"]) == ("strings", 3, ONTEM, 30.0)
    assert (cad["Sem Kwp|INVERSOR02"]["falta"], cad["Sem Kwp|INVERSOR02"]["n"]) == ("kwp", 2)


def test_a_sala_inteira_fica_sem_o_cadastro_incompleto():
    r = _node(f"D = montar({json.dumps(ENT)}, {json.dumps(_pacote())}, null, null, null);"
              """const oc = n => ocorrenciasDe({u: n, g: "thopen-pv"}, D).map(o => o.ss.map(e => e.inv + "|" + e.s));
              process.stdout.write(JSON.stringify({eps: Object.keys(D.eps), idade: D.idade.map(x => [x.u, x.i, x.n]),
                perda: D.perda.map(p => [p.u, p.t, p.kwh]), fs: D.serie.reduce((a, x) => a + x.fs, 0), ns: D.serie.reduce((a, x) => a + x.ns, 0),
                sd: D.sdI, oc1: oc("Monte Teste"), oc2: oc("Sem Kwp"), cad: D.cad.map(c => [c.g, c.u, c.i, c.falta, c.n])}));""")
    assert r["eps"] == ["Monte Teste|Inversor 2"]
    assert r["idade"] == [["Monte Teste", "Inversor 2", 1]]                    # "há quanto tempo paradas" sem os 2 inversores
    assert r["perda"] == [["Monte Teste", "s", 5]]                             # a perda falsa não soma
    assert (r["fs"], r["ns"]) == (2, 1)                                        # nem o total de strings fora de cada dia
    assert r["sd"] == {"Monte Teste|Inversor 2": 1}
    assert r["oc1"] == [["Inversor 2|Ipv1"]] and r["oc2"] == []                # o feed
    assert r["cad"] == [["thopen-pv", "Monte Teste", "Inversor 1", "strings", 3], ["thopen-pv", "Sem Kwp", "INVERSOR02", "kwp", 2]]


def test_o_feed_diz_o_que_ficou_de_fora_e_abre_a_lista():
    feed = _bloco("function feedHtml() {", "\n  let dia = \"\";")
    assert "cadNota(dd)" in feed                                    # a linha no cabeçalho, na lista e nos cards
    assert feed.index("cadNota(dd)") < feed.index('FEED.vis === "cards"')
    nota = _bloco("function cadNota(", "\n}\n")
    assert 'data-cadver="1"' in nota and "<table>" in nota          # a lista é uma tabela, aberta por um botão
    assert "pulsa" not in nota                                      # número neutro, sem pulsar (10/12/2026)
