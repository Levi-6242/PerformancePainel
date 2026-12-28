# -*- coding: utf-8 -*-
"""A aba Usina da ficha e a Geração e PR do mês acumulado (27/12/2026).

Levi: "O que eu sinto falta também é ter uma aba escrito usina. Que aí vai dar um resumo da usina em si. Ou seja, quantas
strings esperadas, quantas estão fora, os trackers, ter a curva da usina [...] em comparação com a irradiância [...] em vez
de alarmes a gente pode colocar as ocorrências. Pela última ocorrência. E aí ser tipo o mural da usina"; "mostrar sempre o
mês acumulado. E tem um botão de hoje e escolher período [...] Tanto em geração quanto em PR"; "Se não tiver, aí já avisa
logo, entendeu? Não deixa a pessoa esperando".

As contas da tela rodam de verdade, no node; nada aqui vai à rede."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
MODELOS = RAIZ / "plataforma" / "templates"
SALA = (MODELOS / "sala_controle.html").read_text(encoding="utf-8")
USINA = (MODELOS / "_sala_usina.html").read_text(encoding="utf-8") if (MODELOS / "_sala_usina.html").exists() else ""


def _entre(t, a, b):
    i = t.index(a)
    return t[i:t.index(b, i)]


APOIO = r"""
const natural = (a, b) => String(a).localeCompare(String(b), 'pt-BR', {numeric: true});
const mediana = l => { const a = l.slice().sort((x, y) => x - y); return a.length ? (a.length % 2 ? a[(a.length - 1) / 2] : (a[a.length / 2 - 1] + a[a.length / 2]) / 2) : 0; };
const N = null;
"""


def _node(js):
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    contas = _entre(USINA, "// ── as contas ──", "// ── a tela ──")
    p = subprocess.run([node, "-"], input=APOIO + contas + "\n" + js, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


# ── a curva da usina ──────────────────────────────────────────────────────────────────────────────────
def test_a_curva_da_usina_nao_inventa_queda_no_bloco_que_falta_um_inversor():
    """A soma por hora de quem tem leitura desenhava um dente a cada bloco em que um inversor atrasava 5 minutos: com 20
    inversores de 100 kW, a usina "caía" 100 kW sem ter caído. Até 15 min, vale a reta entre as duas leituras DELE, a mesma
    que o gráfico por inversor desenha."""
    r = _node("""console.log(JSON.stringify([somaUsina([{nome: 'A', kw: [100, 100, 100, 100]}, {nome: 'B', kw: [100, N, 100, 100]}]),
                                              somaUsina([{nome: 'A', kw: [100, 100, 100, 100]}, {nome: 'B', kw: [100, N, N, 40]}])]));""")
    assert r[0]["y"] == [200, 200, 200, 200] and r[0]["b"] == [0, 1, 2, 3] and r[0]["fora"] == []
    assert r[1]["y"] == [200, 180, 160, 140]


def test_inversores_que_leem_em_minutos_alternados_seguem_com_a_curva_inteira():
    """Aparecida do Taboado 2, 27/12/2026: 99% dos blocos de 5 min tinham algum dos 14 inversores sem ler. Pular o bloco
    incompleto apagava a curva da usina."""
    r = _node("""console.log(JSON.stringify(somaUsina([{nome: 'A', kw: [10, N, 30, N, 50]}, {nome: 'B', kw: [N, 20, N, 40, N]}])));""")
    assert r["b"] == [0, 1, 2, 3] and r["y"] == [10, 40, 60, 80] and r["fora"] == []      # o último bloco espera o B


def test_a_usina_toda_muda_quebra_a_linha_e_ninguem_leva_a_culpa():
    r = _node("""console.log(JSON.stringify(somaUsina([{nome: 'A', kw: [50, N, N, N, N, N, 50]}, {nome: 'B', kw: [50, N, N, N, N, N, 50]}])));""")
    assert r["y"] == [100, None, 100] and r["fora"] == []


def test_inversor_mudo_por_mais_de_15_min_sai_da_soma_e_a_tela_diz_desde_quando():
    r = _node("""console.log(JSON.stringify(somaUsina([{nome: 'A', kw: [100, 100, 100, 100, 100, 100]}, {nome: 'B', kw: [100, N, N, N, N, 100]}])));""")
    assert r["y"] == [200, 100, 100, 100, 100, 200] and r["fora"] == [{"nome": "B", "de": 1, "ate": 4}]


def test_o_ultimo_bloco_espera_quem_ainda_nao_leu():
    r = _node("""console.log(JSON.stringify(somaUsina([{nome: 'A', kw: [100, 100, 100, N]}, {nome: 'B', kw: [100, 100, N, N]}])));""")
    assert r["y"] == [200, 200] and r["fora"] == []                       # não termina com a usina "pela metade"
    r = _node("""console.log(JSON.stringify([somaUsina([]), somaUsina([{nome: 'A', kw: [N, N]}])]));""")
    assert [x["y"] for x in r] == [[], []]


def test_o_inversor_que_acorda_mais_tarde_nao_esconde_o_comeco_do_dia():
    r = _node("""console.log(JSON.stringify(somaUsina([{nome: 'A', kw: [1, 2, 3, 4, 5, 6]}, {nome: 'B', kw: [N, N, N, N, 5, 6]}])));""")
    assert r["y"] == [1, 2, 3, 4, 10, 12]


# ── a escala que casa a potência com a irradiância ────────────────────────────────────────────────────
def test_a_irradiancia_e_a_potencia_andam_juntas_quando_a_usina_rende_a_meta():
    """1.000 kWp com meta de PR de 80%: 1.000 W/m² valem 800 kW, na mesma altura do gráfico."""
    e = _node("console.log(JSON.stringify(escala(700, 1000, 1000, 0.8)));")
    assert e["hi"] == 800 and e["h2"] == 1000 and e["casada"] is True
    e = _node("console.log(JSON.stringify(escala(900, 500, 1000, 0.8)));")
    assert e["hi"] == 1000 and e["h2"] == 1250                            # a potência acima do esperado também cabe
    e = _node("console.log(JSON.stringify(escala(700, 1000, null, 0.8)));")
    assert e == {"hi": 800, "h2": 1000, "casada": False}                  # sem kWp ou sem meta, cada uma na sua escala


# ── a faixa do dia de cada inversor ───────────────────────────────────────────────────────────────────
def test_a_faixa_separa_sem_leitura_de_zero_e_so_acusa_quem_zerou_sozinho():
    r = _node("""
      const cheio = [0, 50, 50, 50, 50, 50, 50, 50, 50, N];
      const inv = [{id: 1, nome: 'A', kwp: 100, kw: [0, 50, 50, 0, N, N, N, N, 50, N]}, {id: 2, nome: 'B', kwp: 100, kw: cheio}, {id: 3, nome: 'C', kwp: 100, kw: cheio}];
      const f = faixas(inv);
      console.log(JSON.stringify({a: f.por[1].t, b: f.por[2].t, fim: f.fim, zero: f.por[1].zero}));""")
    # [início, quantos blocos, o que é]: 'm' = sem leitura, 'z' = zerado com os outros gerando, número = o tom da potência
    assert r["a"][0] == [0, 1, 0] and r["a"][1][:2] == [1, 2] and r["a"][2] == [3, 1, "z"] and r["a"][3] == [4, 4, "m"]
    assert r["fim"] == 8 and len(r["a"]) == 5                             # depois da última leitura da usina não há nada
    assert r["b"][0] == [0, 1, 0] and r["b"][1][:2] == [1, 8]             # vizinhos iguais viram um pedaço só
    assert r["zero"] == [[3, 1]]


def test_o_atraso_de_ate_15_min_nao_vira_sem_leitura_na_faixa():
    r = _node("""
      const inv = [{id: 1, nome: 'A', kwp: 100, kw: [50, N, 50, N, 50, N]}, {id: 2, nome: 'B', kwp: 100, kw: [50, 50, 50, 50, 50, 50]}];
      const f = faixas(inv); console.log(JSON.stringify([f.por[1].t, f.por[1].desde]));""")
    assert [x[2] for x in r[0]] == [8] and r[0][0][:2] == [0, 5] and r[1] is None      # o fim ainda não chegou: nada se desenha


def test_o_mural_traz_as_paradas_de_hoje_pela_curva():
    """O pacote do Mural só tem as quedas até ontem. Em 27/12/2026 a Tupi Paulista perdeu 10 inversores às 14:15 e os outros
    10 às 14:55, todos de volta às 15:40; na Barretos 2 o 2.12 parou às 08:55 e não voltou; a São Bento V caiu quatro vezes.
    O mural da usina tem de dizer isso no mesmo dia, sem chamar o anoitecer de volta."""
    r = _node("""
      const dia = (fim, ...z) => new Array(fim).fill(0).map((v, k) => k < 20 || k >= 150 ? 0 : z.some(([a, b]) => k >= a && k < b) ? 0 : 60);
      const us = (n, f) => new Array(n).fill(0).map((v, k) => ({id: k + 1, n: 'Inversor 1.' + (k + 1), nome: 'Inversor 1.' + (k + 1), kwp: 100, kw: f(k)}));
      const p = l => paradasDeHoje(l, faixas(l)).map(x => [x.a, x.volta, x.eq, x.cedo ? "cedo" : x.det, x.vezes]);
      console.log(JSON.stringify([p(us(20, k => dia(130, k < 10 ? [111, 128] : [119, 128]))), p(us(20, k => k === 11 ? dia(130, [47, 200]) : dia(130))), p(us(5, k => dia(130, [47, 50], [54, 58], [61, 64], [89, 101]))),
                                  p(us(4, k => k === 2 ? dia(168, [100, 200]) : dia(168))), p(us(4, k => k === 2 ? dia(130, [60, 62]) : dia(130))),
                                  p(us(5, k => dia(130, [47, 48], [89, 101]))), p(us(5, k => k ? dia(130) : dia(130, [36, 200]).map((v, q) => q >= 70 && q < 90 ? N : v))),
                                  p(us(4, k => k ? dia(130) : dia(130, [0, 200]))), p(us(6, k => dia(130, [60, 70 + k % 4]))),
                                  p(us(10, k => dia(130, [47, k === 5 ? 47 : 48], [54, 55], [61, 62], [89, 101]))), p(us(10, k => dia(130, [47, k < 5 ? 48 : 47])))]));""")
    assert r[0] == [[119, 128, "10 inversores", "1.11 a 1.20", 1], [111, 128, "10 inversores", "1.1 a 1.10", 1]]                 # a última em cima
    assert r[1] == [[47, None, "Inversor 1.12", "", 1]]                    # segue parado
    assert r[2] == [[47, 101, "Usina inteira", "", 4]]                    # três ou mais paradas dos mesmos inversores viram uma linha
    assert r[3] == [[100, None, "Inversor 1.3", "", 1]]                   # escureceu com ele parado: não voltou
    assert r[4] == []                                                     # 10 min de um inversor só não é parada
    assert r[5] == [[89, 101, "Usina inteira", "", 1], [47, 48, "Usina inteira", "", 1]]                                          # a usina toda em zero é, por menor que seja
    assert r[6] == [[36, None, "Inversor 1.1", "", 1]]                    # o buraco no meio não faz duas (Junco 1: sem leitura das 10:50 às 12:30)
    assert r[7] == [[20, None, "Inversor 1.1", "cedo", 1]]                # não gerou nada hoje
    assert r[8] == [[60, 70, "Usina inteira", "", 1]]                     # cada inversor volta no seu minuto: uma parada só
    assert r[9] == [[47, 101, "Usina inteira", "", 4]]                    # na 1ª da São Bento V o 1.6 já foi lido voltando: é a mesma usina caindo
    assert r[10] == []                                                    # 5 min com metade em zero não diz nada


def test_a_parada_de_agora_nao_se_parte_com_um_inversor_voltando_nem_segue_aberta_com_a_usina_gerando():
    """Tupi Paulista, 27/12/2026, na leitura das 15:40: dez inversores parados desde as 14:55, um já lido voltando, e o mural
    abria duas linhas ("9 inversores" em aberto e "Inversor 2.8" de volta). Depois de 15 min é que cada um conta a sua. E a
    leitura da usina mais nova que a curva, com todos gerando, encerra a parada."""
    r = _node("""
      const dia = (fim, a, b) => new Array(fim).fill(0).map((v, k) => k < 20 || (k >= a && k < b) ? 0 : 60);
      const us = f => new Array(10).fill(0).map((v, k) => ({id: k, n: 'Inversor 2.' + (k + 1), nome: 'Inversor 2.' + (k + 1), kwp: 100, kw: f(k)}));
      const p = (l, vivos) => paradasDeHoje(l, faixas(l), vivos).map(x => [x.a, x.volta, x.eq, !!x.viva]);
      const um = us(k => dia(129, 119, k === 7 ? 128 : 200)), velho = us(k => dia(136, 119, k === 7 ? 128 : 200));
      console.log(JSON.stringify([p(um), p(velho), p(um, new Set([0, 1, 2, 3, 4, 5, 6, 7, 8, 9])), p(um, new Set([0, 1]))]));""")
    assert r[0] == [[119, None, "Usina inteira", False]] == r[3]
    assert sorted(r[1], key=lambda x: x[2]) == [[119, None, "9 inversores", False], [119, 128, "Inversor 2.8", False]]
    assert r[2] == [[119, None, "Usina inteira", True]]


def test_a_curva_do_registrador_em_outro_fuso_vai_para_o_horario_de_brasilia():
    """O registrador da Diamantino 1 e 2 está uma hora atrás: a curva guardada fica na hora dele e diz quantas horas somar."""
    r = _node("""const c = {relogio_h: 1, inv: [{id: 1, nome: 'A', kw: [1, 2].concat(new Array(166).fill(null))}]};
      const d = noFuso(c), kw = d.inv[0].kw; console.log(JSON.stringify([kw.length, kw.slice(10, 15), noFuso({inv: c.inv}).inv[0].kw.slice(0, 2), noFuso(null), c.inv[0].kw.slice(0, 2)]));""")
    assert r == [168, [None, None, 1, 2, None], [1, 2], None, [1, 2]]


def test_a_usina_que_caiu_por_cinco_minutos_fica_vermelha_mesmo_com_um_inversor_ja_de_volta():
    """São Bento V, 27/12/2026, 08:55: nove dos dez inversores em 0 kW e um já lido com 24,8 kW da volta. Exigir todos em
    zero deixava a queda em branco. Com a estação lendo sol, 0 kW é 0 kW, voltando os outros ou não."""
    r = _node("""
      const kw = (k0, v) => new Array(100).fill(50).map((x, k) => k < 20 ? 0 : k === 47 ? v : x), us = l => l.map((v, k) => ({id: k, nome: 'I' + k, kwp: 100, kw: kw(47, v)}));
      const z = (l, s) => Object.values(faixas(us(l), s).por).map(x => x.zero.length);
      console.log(JSON.stringify([z([0, 0, 0, 0, 8]), z([0, 3, 3, 3, 3]), z([0, 3, 3, 3, 3], k => k > 40)]));""")
    assert r == [[1, 1, 1, 1, 0], [0, 0, 0, 0, 0], [1, 0, 0, 0, 0]]        # sem estação e com os outros perto de zero, não há como saber


def test_sensor_parado_ou_estacao_que_comecou_tarde_nao_da_pr_de_hoje():
    """27/12/2026: o POA do Castelo do Piauí parado em 1.018,3 W/m² desde 00:00 dava 17,1 kWh/m² de irradiação; a estação
    da União 1 e 2 só leu a partir das 16:34 (0,11 kWh/m²). O PR de hoje sairia falso nas duas. Um buraco curto, que a
    conta da irradiação já atravessa, não tira o PR de ninguém."""
    r = _node("""
      const bom = new Array(168).fill(0).map((v, k) => k < 12 ? 2 * k : k < 144 ? 200 + k : N), com = (de, ate, v) => bom.map((x, k) => k >= de && k < ate ? v : x);
      const e = poa => ({ipoa: 5, c5: {ini: 300, poa}});
      console.log(JSON.stringify([solServe(e(bom)), solServe(e(com(60, 65, N))), solServe(e(com(0, 144, 1018.3))), solServe(e(com(0, 139, N))),
                                  solServe(e(com(50, 90, N))), solServe({ipoa: N, c5: {ini: 300, poa: []}}), solServe(N), solServe(e(com(90, 130, 0))),
                                  solServe(e(com(60, 168, N)), 143), solServe(e(com(140, 168, N)), 143), solServe({ipoa: 5})]));""")
    assert r[0] == r[1] == "" and r[7] == ""                              # zero repetido é noite ou queda, não sensor parado
    assert r[2] == "sensor parado em 1.018 W/m²" and r[3] == "a estação só leu a partir das 16:35"
    assert r[4] == "a estação ficou 3h20 sem ler" and r[5] == r[6] == "sem POA"
    assert r[8] == "a estação parou de ler às 09:55" and r[9] == ""       # a geração seguiu até as 17:00
    assert r[10] == ""                                                    # a fonte que ainda não manda a curva de 5 min fica com a irradiação dela


def test_poa_em_zero_com_a_usina_gerando_ou_longe_do_ghi_nao_da_pr_de_hoje():
    """27/12/2026: o POA da Marajoara I marcou 0 até as 08:00, com a usina já a 75% do pico (o PR de hoje saía 89,8%), e o da
    Aparecida do Taboado 2 lia 110 W/m² com o GHI acima de 1.000 (1,09 kWh/m² no lugar de uns 7)."""
    r = _node("""const dia = f => Array.from({length: 168}, (_, k) => k < 24 || k > 150 ? 0 : f(k)), sol = k => 1000 * Math.sin((k - 24) / 126 * Math.PI);
      const e = (poa, ghi) => ({ipoa: 5, c5: {ini: 300, poa, ghi}}), pot = {b: Array.from({length: 168}, (_, k) => k), y: dia(k => 2 * sol(k))};
      const bom = dia(sol), tarde = bom.map((v, k) => k < 48 ? 0 : v), baixo = bom.map(v => v * .11);
      console.log(JSON.stringify([solServe(e(bom, bom), 143, pot), solServe(e(tarde, bom), 143, pot), solServe(e(tarde, []), 143, pot), solServe(e(tarde, bom), 143),
                                  solServe(e(baixo, bom), 143, pot), solServe(e(baixo, []), 143, pot), solServe(e(bom.map(v => v * 1.6), bom), 143, pot)]));""")
    assert r[0] == "" and r[6] == ""
    assert r[1] == r[2] == "a estação marcou 0 com a usina gerando (07:25 às 08:55)"
    assert r[3] == ""                                    # sem a curva da usina não há como saber
    assert r[4] == "o POA está em 11% do GHI" and r[5] == ""


def test_ha_sol_pela_estacao_mesmo_com_o_poa_ruim():
    """A Aparecida do Taboado 2 em 0 kW o dia todo só ficava vermelha a partir das 08:30, quando o POA defeituoso passava de
    100 W/m²; o GHI dela já dizia que havia sol às 07:00. POA parado também não decide nada: vale o GHI."""
    r = _node("""const x = [360, 365, 370, 375], S = (p, g) => ({poa: {x, y: p}, ghi: {x, y: g}}), v = s => { const f = solDe(s); return f && [12, 13, 14, 15].map(f); };
      const longo = Array.from({length: 40}, () => 1018.3), xs = longo.map((_, k) => 360 + 5 * k);
      console.log(JSON.stringify([v(S([14, 60, 90, 110], [80, 150, 900, 1000])), v(S([20, 120, 300, 60], [N, N, N, N])), v(S([0, 0, 0, 0], [0, 0, 0, 0])),
                                  v({poa: {x: xs, y: longo}, ghi: {x: xs, y: longo.map((_, k) => k < 2 ? 10 : 400 + k)}}), v({poa: {x: xs, y: longo}, ghi: {x: [], y: []}}), v(null)]));""")
    assert r == [[False, True, True, True], [False, True, True, False], None, [False, False, True, True], None, None]


def test_a_estacao_que_le_sol_antes_do_amanhecer_nao_serve():
    """27/12/2026, às 05:00: a estação da Nova Londrina 1 e 2 lia 469 W/m² (e pulava entre 0 e 800 o dia todo), a das cinco
    Altair, 509, e a do Junco, 51. Com ela dizendo que havia sol, o mural mostrava queda às 05:20 e às 18:20: era o amanhecer e o
    pôr do sol. Nenhuma estação boa da frota passou de 42 W/m² antes das 05:20, nem no litoral (a Fazenda Limão é a maior)."""
    r = _node("""const s = y => ({x: y.map((_, k) => 300 + 5 * k), y}), dia = l => l.concat(Array.from({length: 160 - l.length}, (_, k) => 300 + k));
      const nl = [468.8, 341.3, 202.2, 60.1, 0, 270.2, 0, 410.7], jp = [50.7, 20.7, 6.8, 114.1, 82.5, 86.5], jg = [18.1, 45.6, 123.1, 122.1, 48.2, 158], alt = [509.3, 510.9, 511.3, 512.3],
        fl = [6.2, 10.3, 20.2, 41.6, 60.3, 95.1, 131.2, 158.5], gy = [6.1, 7.6, 19, 34, 46.2, 69.5, 104.6, 117.6], ind = [0, 0, 909.9, .4, 1.6];
      const e = l => ({ipoa: 5, c5: {ini: 300, poa: dia(l), ghi: []}});
      console.log(JSON.stringify([[nl, jp, jg, alt, ind, fl, gy].map(l => defeito(s(l))), defeito(s(Array(40).fill(1018.3))), defeito({x: [], y: []}),
        [nl, alt, fl].map(l => solServe(e(l), 143)), solDe({poa: s(dia(nl)), ghi: s(dia(jg))}), solDe({poa: s(dia(nl)), ghi: s(dia(fl))})(100)]));""")
    assert r[0][:5] == ["leu 469 W/m² às 05:00, antes do sol", "leu 51 W/m² às 05:00, antes do sol", "leu 123 W/m² às 05:10, antes do sol",
                        "leu 509 W/m² às 05:00, antes do sol", "leu 910 W/m² às 05:10, antes do sol"] and r[0][5:] == ["", ""]
    assert r[1] == "está parado em 1.018 W/m²" and r[2] == ""
    assert r[3] == ["a estação leu 469 W/m² às 05:00, antes do sol", "a estação leu 509 W/m² às 05:00, antes do sol", ""]
    assert r[4] is None and r[5] is True                                   # as duas ruins: vale o horário; uma boa: vale a boa


def test_o_amanhecer_e_o_por_do_sol_nao_viram_queda_com_a_estacao_ruim():
    """Junco 1, 27/12/2026: cinco dos dez inversores parados desde a véspera, e os outros cinco apareciam em queda às 05:25
    ("voltou 05:50") e às 18:20 ("em aberto"), só porque a estação lia de 80 a 160 W/m² no escuro."""
    r = _node("""const inv = Array.from({length: 10}, (_, n) => ({id: n, n: 'Inversor 1.' + (n + 1), nome: 'I', kwp: 100, kw: Array.from({length: 168}, (_, k) => n < 5 || k < 10 || k >= 160 ? 0 : 60)}));
      const ruido = Array.from({length: 168}, (_, k) => k % 3 ? 114 : 160), S = {poa: {x: ruido.map((_, k) => 300 + 5 * k), y: ruido}, ghi: {x: [], y: []}};
      console.log(JSON.stringify(paradasDeHoje(inv, faixas(inv, solDe(S))).map(p => [p.eq, p.det, p.cedo, p.volta])));""")
    assert r == [["5 inversores", "1.1 a 1.5", True, None]]


def test_a_usina_inteira_em_zero_com_sol_fica_vermelha():
    """Alto Paraná 1, 27/12/2026: das 14:20 às 15:30 os 10 inversores em 0 kW. Sem "os outros gerando" a faixa ficava em
    branco, igual à noite. Com a estação lendo, manda a irradiância; sem ela, o horário de 08 às 16 h."""
    r = _node("""
      const um = n => ({id: n, nome: 'I' + n, kwp: 100, kw: new Array(168).fill(0).map((v, k) => k >= 24 && k < 156 ? (k >= 112 && k < 126 ? 0 : 50) : 0)});
      const f = faixas([um(1), um(2), um(3)]), g = faixas([um(1), um(2), um(3)], k => k > 100 && k < 118);
      console.log(JSON.stringify([f.por[1].zero, g.por[2].zero]));""")
    assert r == [[[112, 14]], [[112, 6]]]                                  # o começo e o fim do dia, em zero, não


def test_de_manha_ninguem_fica_vermelho():
    r = _node("""
      const f = faixas([{id: 1, nome: 'A', kwp: 100, kw: [0, 1, 0, 0]}, {id: 2, nome: 'B', kwp: 100, kw: [0, 2, 0, 0]}, {id: 3, nome: 'C', kwp: 100, kw: [0, 2, 0, 0]}]);
      console.log(JSON.stringify([f.por[1].zero, f.por[2].zero]));""")
    assert r == [[], []]


def test_acordar_um_pouco_depois_dos_outros_nao_e_parada_mas_nao_acordar_e():
    """Santo Antônio da Platina 1, 27/12/2026: às 06:45, 11 dos 20 inversores ainda em zero com os outros já em 10%. É o
    amanhecer, não uma parada. Quem segue zerado uma hora depois dos outros está parado desde cedo, e fica vermelho desde
    o começo."""
    r = _node("""
      const dia = n => [0, 0].concat(new Array(20).fill(50)), tarde = q => new Array(2 + q).fill(0).concat(new Array(20 - q).fill(50));
      const f = faixas([{id: 1, nome: 'A', kwp: 100, kw: tarde(4)}, {id: 2, nome: 'B', kwp: 100, kw: tarde(20)}, {id: 3, nome: 'C', kwp: 100, kw: dia()}, {id: 4, nome: 'D', kwp: 100, kw: dia()}, {id: 5, nome: 'E', kwp: 100, kw: dia()}]);
      console.log(JSON.stringify([f.por[1].zero, f.por[2].zero, f.por[2].desde]));""")
    assert r == [[], [[2, 20]], 2]


def test_a_faixa_compara_na_mesma_regua_e_sem_o_kwp_usa_o_maior_da_usina():
    """O tom é o kW/kWp na régua da usina (o maior do dia, no mínimo 0,5): o inversor que rende a metade fica mais claro, e
    o dia escuro inteiro fica apagado em vez de parecer dia cheio."""
    r = _node("""
      const t = (l, i) => faixas(l).por[i].t[0][2];
      const a = [{id: 1, nome: 'A', kwp: 100, kw: [80]}, {id: 2, nome: 'B', kwp: 100, kw: [40]}, {id: 3, nome: 'C', kwp: 100, kw: [80]}];
      const escuro = [{id: 1, nome: 'A', kwp: 100, kw: [5]}, {id: 2, nome: 'B', kwp: 100, kw: [5]}];
      const semKwp = [{id: 1, nome: 'A', kw: [80]}, {id: 2, nome: 'B', kw: [40]}];
      console.log(JSON.stringify([t(a, 1), t(a, 2), t(escuro, 1), t(semKwp, 1), t(semKwp, 2)]));""")
    assert r[0] == 8 and r[1] == 4 and r[2] <= 1 and r[3] == 8 and r[4] == 4


# ── a geração e o PR do período ───────────────────────────────────────────────────────────────────────
G = {"dias": ["2026-12-24", "2026-12-25", "2026-12-26"], "ipoa": [5.0, None, 4.0], "prMeta": 0.8,
     "inv": {"Inversor 1": [500.0, 300.0, 200.0], "Inversor 2": [300.0, None, 360.0]},
     "meta": {"Inversor 1": [450.0, 450.0, 450.0], "Inversor 2": [450.0, 450.0, 450.0]},
     "kwp": {"Inversor 1": 100.0, "Inversor 2": 100.0}}


def test_o_pr_do_periodo_so_conta_os_dias_com_irradiancia():
    """A mesma conta do servidor (`_inv_historico`): Σ geração nos dias com IPOA ÷ Σ IPOA × kWp. O 25/12, sem IPOA, entra na
    geração e não entra no PR."""
    r = _node("const G = %s; console.log(JSON.stringify(doPeriodo(G, [0, 1, 2])));" % json.dumps(G))
    um, dois = r["inv"]
    assert (um["n"], um["kwh"], round(um["pr"], 4)) == ("Inversor 1", 1000, round(700 / 900, 4))
    assert (dois["kwh"], round(dois["pr"], 4), dois["dias"]) == (660, round(660 / 900, 4), 2)
    t = r["tot"]
    assert t["kwh"] == 1660 and round(t["pr"], 4) == round(1360 / 1800, 4) and t["diasPr"] == 2 and t["dias"] == 3
    assert round(t["pctMeta"], 1) == round(1660 / 2250 * 100, 1)          # a meta só dos dias em que o inversor tem dado


@pytest.mark.parametrize("arquivo", ["hist_Alto_Paraná_1.json", "hist_platina_fisica.json", "hist_Piracicaba_I.json"])
def test_a_conta_da_tela_fecha_com_a_do_servidor_nas_respostas_reais(arquivo):
    """Só roda onde as respostas de produção de 27/12 estão guardadas (o rascunho da sessão): inversor por inversor."""
    import os
    pasta = Path(os.environ.get("FICHA_HIST", ""))
    if not os.environ.get("FICHA_HIST") or not (pasta / arquivo).exists():
        pytest.skip("sem as respostas guardadas nesta máquina")
    resp = json.loads((pasta / arquivo).read_text(encoding="utf-8"))
    r = _node("const G = montaG(%s); const x = doPeriodo(G, G.dias.map((d, k) => k)); console.log(JSON.stringify(x));" % json.dumps(resp))
    for i in r["inv"]:
        s = resp["inversores"][i["n"]]
        assert abs(i["kwh"] - s["ger"]) < 0.3 and (i["pr"] is None) == (s["pr"] is None), i["n"]
        assert s["pr"] is None or abs(i["pr"] - s["pr"]) < 0.0011, (i["n"], i["pr"], s["pr"])
    u = resp["da_usina"]
    assert abs(r["tot"]["kwh"] - u["ger"]) < 1 and (u["pr"] is None or abs(r["tot"]["pr"] - u["pr"]) < 0.0011)


def test_o_pr_de_hoje_sai_da_energia_do_dia_e_da_irradiacao_ate_agora():
    """Sem pedido novo: a energia de cada inversor é a da leitura que a ficha já tem."""
    r = _node("""console.log(JSON.stringify(deHoje([{n: 'Inversor 2', eday: 300}, {n: 'Inversor 1', eday: 500}, {n: 'Inversor 3', eday: null}], {'Inversor 1': 100, 'Inversor 2': 100}, 5)));""")
    assert [(i["n"], i["kwh"], i["pr"]) for i in r["inv"]] == [("Inversor 1", 500, 1.0), ("Inversor 2", 300, 0.6), ("Inversor 3", None, None)]
    assert r["tot"]["kwh"] == 800 and r["tot"]["pr"] == 0.8
    r = _node("""console.log(JSON.stringify(deHoje([{n: 'Inversor 1', eday: 500}], {'Inversor 1': 100}, null)));""")
    assert r["tot"]["pr"] is None and r["inv"][0]["pr"] is None and r["inv"][0]["y"] == 5     # sem estação: o kWh/kWp fica


def test_sem_o_contador_do_dia_a_energia_sai_da_curva():
    """Enquanto a fonte não responde (ou quando ela falha), o "Hoje" ficava vazio com a curva já na tela. A soma da curva confere
    com o contador (27/12/2026: Tupi Paulista +0,1%, Platina 1 e Barretos 2 0,0%, Canarana 2 +0,9%, São Bento V −0,6%). Curva que
    começou tarde (guardada só a partir do meio do dia) ou com mais de 1 h de buraco contaria a menos: aí não sai número."""
    r = _node("""const c = (de, l) => Array(de).fill(N).concat(l), r1 = v => v == null ? null : +v.toFixed(3);
      console.log(JSON.stringify([kwhDaCurva(c(12, Array(13).fill(60))), kwhDaCurva(c(60, Array(13).fill(60))), kwhDaCurva(c(60, [0, 60, 60])),
        kwhDaCurva(c(12, [60, N, N, 60])), kwhDaCurva(c(12, [60].concat(Array(20).fill(N), [60]))), kwhDaCurva([]), kwhDaCurva(Array(20).fill(N)),
        kwhDaCurva(c(12, [60].concat(Array(7).fill(N), [60, 60])))].map(r1)));""")
    assert r == [60, None, 7.5, 15, None, None, None, 5]        # 13 leituras = 1 h; um buraco de 40 min não entra na soma
    assert "pela curva" in USINA and "/ativa/i" in USINA         # a SolarEdge manda potência CC: não vira energia


def test_o_inversor_que_parou_nao_sai_duas_vezes_no_mural():
    """Paranaíba, 27/12/2026: o inversor 1.4 caiu às 11:55 e o mural trazia "20 strings sem corrente" e "em 0 kW", as duas em
    aberto e do mesmo caso. Fica a das strings, que tem a perda e a OS. Uma string caída num inversor que parou depois, ou a
    parada de outro inversor, seguem sendo dois casos."""
    r = _node("""const mm = h => +h.slice(0, 2) * 60 + +h.slice(3), s = (inv, n) => Array(n).fill({inv}), o = (t, inv, n, k) => ({t: '2026-12-27 ' + t, ss: s(inv, n), aberta: true, fim: '', ...k}), I = 'Inversor 1.4', D = ['2026-12-27', 715], V = {aberta: false};
      console.log(JSON.stringify([mesmaParada(o('12:00', I, 20), I, D), mesmaParada(o('12:00', I, 1), I, D), mesmaParada(o('09:50', I, 20), I, D), mesmaParada(o('12:00', 'Inversor 1.8', 20), I, D),
        mesmaParada({t: '2026-12-27 12:00', ss: s(I, 20).concat(s('Inversor 1.5', 20)), aberta: true}, 'Inversor 1.5', D),
        ...[{}, {...V, fim: '2026-12-28 09:00'}, {...V, fim: '2026-12-27 15:00'}].map(k => mesmaParada(o('12:00', I, 20, k), I, ['2026-12-28', 380], true))]));""")
    # as strings de dois inversores numa linha só valem para cada um deles; e no dia seguinte, com o inversor já amanhecido
    # parado, a linha das strings ainda é a mesma falha enquanto elas não tiverem voltado
    assert r == [True, False, False, False, True, True, True, False]


def test_a_parada_que_vem_de_antes_e_a_do_cos():
    """27/12/2026: a Piracicaba I trazia o inversor 1.5 "sem OS" hoje e, embaixo, em aberto desde 24/12 com a OS 23340: a mesma
    parada, e quem lesse a primeira abriria outra OS. O COS numera de 1.1 em diante a Nova Londrina 2 (o "1.9" dele é o 2.9) e a
    Aparecida 3 (o "1.7" é o 7); na usina que é parte de outra, o "1.9" pode ser da irmã, e aí só vale o nome igual."""
    r = _node("""const f = (l, ab, nomes, inteira) => { const x = foraDoCos(l, ab.map(eq => ({eq})), nomes, inteira !== false); return [x.resta, x.por.map(p => [p.x.eq, p.l]), x.talvez]; };
      const pira = ['Inversor 1.4', 'Inversor 1.5'], nl2 = ['Inversor 2.2', 'Inversor 2.8', 'Inversor 2.9', 'Inversor 2.10'], ap3 = ['INVERSOR 5', 'INVERSOR07', 'INVERSOR 8'];
      console.log(JSON.stringify([f(['Inversor 1.5'], ['Inversor 1.5'], pira), f(['inversor 4.6'], ['Inversor 4.6'], ['inversor 4.6', 'inversor 4.7'], false), f(['Inversor 2.9'], ['Inversor 1.9', 'Inversor 1.1'], nl2),
        f(['Inversor 2.9'], ['Inversor 1.9'], nl2, false), f(ap3, ['Inversor 1.8', 'Inversor 1.7'], ap3), f(['Inversor 1.1', 'Inversor 1.2'], ['Usina inteira'], ['Inversor 1.1', 'Inversor 1.2', 'Inversor 1.3'], false),
        f(['Inversor 2.1', 'Inversor 2.3'], ['Cabine 2'], ['Inversor 2.1', 'Inversor 2.2', 'Inversor 2.3']), f(['Inversor 1.5'], ['Inversor 1.4'], pira), f(['Inversor 1.5'], [], pira)]));""")
    assert r[0] == [[], [["Inversor 1.5", ["Inversor 1.5"]]], ""] and r[1] == [[], [["Inversor 4.6", ["inversor 4.6"]]], ""]
    assert r[2] == [[], [["Inversor 1.9", ["Inversor 2.9"]]], ""] and r[3] == [["Inversor 2.9"], [], ""]
    assert r[4] == [["INVERSOR 5"], [["Inversor 1.8", ["INVERSOR 8"]], ["Inversor 1.7", ["INVERSOR07"]]], ""]
    assert r[5] == [[], [["Usina inteira", ["Inversor 1.1", "Inversor 1.2"]]], ""]
    assert r[6] == [["Inversor 2.1", "Inversor 2.3"], [], "Cabine 2"]      # a cabine: não se sabe quais inversores
    assert r[7] == [["Inversor 1.5"], [], ""] and r[8] == [["Inversor 1.5"], [], ""]


def test_quem_rende_muito_abaixo_dos_outros_hoje_ganha_cor_na_tabela():
    """Barretos 2, 27/12/2026: o inversor 2.3 fez 70 kWh contra uns 930 dos outros, sem parar nenhuma vez, e a tabela não dizia
    nada. A régua é a da Geração e PR (−5% normal, −10% observar, −20% crítico). De manhã cedo, ou sem o kWp, não se julga."""
    r = _node("""const inv = (l, kwp) => l.map((e, k) => ({id: k, eday: e, kwp}));
      const f = l => Object.values(contraOsOutros(l)).map(d => d == null ? null : [Math.round(d), corDesvio(d)]);
      console.log(JSON.stringify([f(inv([931, 984, 70, 738, 879], 166.5)), f(inv([931, 984, 70, 738, 879], null)), f(inv([40, 41, 3, 39], 166.5)),
        f(inv([500, null, 440], 100)), f([{id: 1, eday: 500, kwp: 100}, {id: 2, eday: 250, kwp: 50}, {id: 3, eday: 445, kwp: 100}])]));""")
    assert r[0] == [[6, ""], [12, ""], [-92, "var(--critico)"], [-16, "var(--severo)"], [0, ""]]
    assert r[1] == [None] * 5 and r[2] == [None] * 4 and r[3] == [None] * 3          # sem kWp; cedo demais; só dois com leitura
    assert r[4] == [[0, ""], [0, ""], [-11, "var(--severo)"]]                        # compara pelo kWp, não pela energia


def test_a_causa_da_sala_cabe_no_cartao_da_potencia():
    """Causas reais de 27/12/2026. Saía "Desligada · Usina desligada · OS 23380..." e "Crítico · 1 inversor(es) parado(s)", e o
    fim, que é o que interessa, era cortado pelas reticências."""
    r = _node("""console.log(JSON.stringify([['Desligada', 'Usina desligada · OS 23380 de religamento aberta'], ['Crítico', '1 inversor(es) parado(s)'],
      ['Crítico', 'Baixa irradiância · 6 inversor(es) desligado(s)'], ['Sem produção', 'Sem produção · 8/8 inversores parados'],
      ['Sem comunicação', 'Telemetria parada (última leitura 2026-12-26T23:35:58)'], ['Atenção', ''],
      ['Crítico', 'Inversor 2.12 a 14 % do padrão de 100 % (-86 pp, ontem) · 2 inversor(es) parado(s)']].map(x => causaCurta(...x))));""")
    assert r == ["Usina desligada · OS 23380 de religamento aberta", "1 inversor parado", "Baixa irradiância · 6 inversores desligados",
                 "Sem produção · 8/8 inversores parados", "Telemetria parada", "Atenção",
                 "Inversor 2.12 a 14 % do padrão de 100 % · 2 inversores parados"]
    assert ".us-kpis .d-kpi em i.q{white-space:normal" in USINA                        # duas linhas, em vez de reticências


def test_a_estacao_e_a_da_usina_aberta_mesmo_quando_a_leitura_e_da_irma():
    """Santo Antônio da Platina 1 e 2 dividem o cartão "(641)". Com `?pid=` o servidor manda só o que é da usina, e a linha da
    metade cuja estação não mandou nada vem com o plant_id da irmã. Da lista inteira (o servidor de antes, sem a curva `c5`)
    não se pega a estação de outra usina."""
    r = _node(_entre(SALA, "const linhaDaEstacao", "const AOVIVO") + """
      const irma = {plant_id: 18749704, usina: '(641) Platina', c5: {}, ultima_leitura: '17:00'};
      const f = (l, pid, nome) => { const x = linhaDaEstacao(l, pid, nome); return x ? [x.plant_id, x.etm_est || null] : null; };
      console.log(JSON.stringify([
        f([irma], 18749703, 'Platina 1'),
        f([{plant_id: 1, usina: 'A'}, {plant_id: 2, usina: 'B'}], 3, 'C'),
        f([{plant_id: 1, usina: 'A'}, {plant_id: 2, usina: 'B'}], '2', 'Z'),
        f([{plant_id: 9, usina: 'A'}, {plant_id: 8, usina: 'B'}], 3, 'B'),
        f([{plant_id: 'TIM100', etm_est: 'ESTM', sem_dados: true}, {plant_id: 'TIM100', etm_est: 'ESTM_1', sem_dados: false}], 'TIM100', 'x'),
        f([{plant_id: 'TIM100', etm_est: 'ESTM', sem_dados: true}, {plant_id: 'TIM100', etm_est: 'ESTM_1', sem_dados: true}], 'TIM100', 'x'),
        f([], 3, 'x'), f(undefined, 3, 'x')]));""")
    assert r == [[18749704, None], None, [2, None], [8, None], ["TIM100", "ESTM_1"], ["TIM100", "ESTM"], None, None]


def test_a_irradiacao_acumulada_do_mes_e_a_dos_dias_fechados_medidos():
    """Na aba ETM: "mostrar sempre o mês acumulado". O dia sem medição não é dia sem sol, e o de hoje ainda não fechou."""
    js = """const G = {dias: ['2026-11-30', '2026-12-01', '2026-12-02', '2026-12-03', '2026-12-27'], ipoa: [6, 5.5, N, 4.25, 3]};
            console.log(JSON.stringify([irradDoMes(G, '2026-12-27'), irradDoMes({dias: ['2026-12-01'], ipoa: [N]}, '2026-12-27'), irradDoMes({dias: [], ipoa: []}, '2026-12-01')]));"""
    assert _node(js) == [{"soma": 9.75, "dias": 2, "ate": "2026-12-03"}, None, None]


# ── a tela ────────────────────────────────────────────────────────────────────────────────────────────
def test_a_aba_etm_mostra_a_irradiacao_do_mes_e_a_de_hoje():
    etm = SALA[SALA.index('} else if (ABA === "etm") {'):]
    assert "GERPR.daEstacao(u, dr)" in etm[:etm.index('} else if (ABA === "oc")')]
    ger = SALA[SALA.index("async function lerGer(u"):]                  # a do mês chega depois da aba aberta
    assert '["gp", "us", "etm"].includes(ABA)' in ger[:ger.index("\n}\n")]


def test_a_aba_usina_e_a_primeira_e_a_que_abre_no_clique():
    abas = SALA[SALA.index('let h = `<div class="abas">'):]
    abas = abas[:abas.index("\n")]
    assert abas.index('aba("us", "Usina")') < abas.index('aba("str", "Strings"')
    assert '{% include "_sala_usina.html" %}' in SALA
    assert 'abrirUsina(x.dataset.g, x.dataset.u); ABA = "us";' in SALA
    assert 'ABA = x.dataset.pa || (x.dataset.pi ? "str" : "us");' in SALA   # o painel que aponta um inversor abre as strings dele
    # o aviso do sino, que cita inversor, tracker ou estação, segue abrindo a aba do problema
    assert 'ABA = inv.length && aba !== "trk" ? "str" : trk.length ? "trk" : aba === "etm" ? "etm" : "str";' in SALA


def test_a_aba_usina_nao_espera_a_leitura_da_fonte():
    """A leitura da usina leva de 0,2 a 60 s conforme a fonte: a aba abre com a curva guardada e cada bloco enche quando o
    dado dele chega."""
    assert 'if (!dr && ["str", "cf"].includes(ABA))' in SALA
    assert "USINA.html(u, dr || null" in SALA
    assert '(!aba || ABA === aba || ABA === "us"' in SALA


def test_a_geracao_e_o_pr_abrem_no_mes_acumulado_com_hoje_e_periodo():
    gp = USINA[USINA.index("const GERPR"):]
    for rot, v in (("Mês", "mes"), ("Hoje", "hoje"), ("Período", "per")):
        assert 'botao("%s", ' % rot in gp and '"per", "%s"' % v in gp, rot
    assert 'let GPER = "mes"' in SALA or 'GPER = "mes"' in SALA
    assert "lerPr(" not in SALA                                            # o PR de hoje já não pede a tabela da frota


def test_a_tabela_do_mes_que_o_servidor_esta_refazendo_entra_sozinha():
    """O PR do mês vem da tabela pronta. Quando o BD acabou de mudar, o servidor responde na hora com a de antes e marca
    `refazendo`: a tela pede de novo dali a 1 min, sem voltar para o "lendo", e só se a usina ainda estiver aberta."""
    fn = SALA[SALA.index("async function lerGer(u"):SALA.index("// (c) Potência ativa de hoje")]
    r = _node("""
      const SKEY = {a: "pv"}, HOJE = "2026-12-27", D = {ger: {}}, GERL = {}, GERF = {}, SEL = {u: "X"}, esperas = []; let ABA = "gp", pedidos = 0;
      const USINA = {contas: {montaG: g => ({dias: g.dias})}}, cabecalho = () => {}, redesenhar = () => {};
      const espera = (f, ms) => { esperas.push([f, ms]); };
      let fila = []; const pega = async () => { pedidos++; const r = fila.shift(); if (r instanceof Error) throw r; return r; };
      """ + fn.replace("setTimeout(", "espera(") + """
      (async () => { const u = {u: "X", g: "a", pid: 1}, o = [], v = () => o.push([D.ger.dias, pedidos, esperas.length, GERF.X || ""]);
        const volta = async () => { esperas.shift()[0](); await new Promise(r => setImmediate(r)); };
        fila = [{dias: 1, refazendo: true}, new Error("caiu"), {dias: 2, refazendo: true}, {dias: 3, refazendo: false}];
        await lerGer(u); v(); o.push(esperas[0][1]);
        await volta(); v();                                   // a volta que falha deixa a de antes na tela, sem erro
        esperas.length = 0; D.ger = {}; await lerGer(u); v(); await volta(); v();
        esperas.length = 0; D.ger = {}; fila = [{dias: 4, refazendo: true}]; await lerGer(u); SEL.u = "Y"; await volta(); v();
        SEL.u = "X"; esperas.length = 0; D.ger = {}; fila = Array.from({length: 9}, () => ({dias: 5, refazendo: true})); await lerGer(u); let n = 0;
        while (esperas.length) { n++; await volta(); } o.push(n);
        console.log(JSON.stringify(o)); })();""")
    assert r[0] == [1, 1, 1, ""] and r[1] == 60000
    assert r[2] == [1, 2, 0, ""]
    assert r[3] == [2, 3, 1, ""] and r[4] == [3, 4, 0, ""]
    assert r[5] == [4, 5, 0, ""]                                           # saiu da usina: não pede
    assert r[6] == 3                                                       # e não pergunta para sempre


def test_sem_estacao_a_tela_diz_na_hora_e_mostra_a_geracao():
    assert "não tem estação ou ela não manda" in USINA


def test_a_aba_nova_nao_tem_emoji_nem_pulsa():
    import re
    assert not re.search(r"[\U0001F000-\U0001FAFF☀-➿]", USINA)
    assert "animation" not in USINA
# ── a tela inteira, com a usina que ninguém leu hoje ────────────────────────────────────────────────
def _tela(roteiro, rotas, tmp_path, agora="2026-12-27T15:00:00"):
    """A Sala inteira num navegador de mentira (`tests/ferramentas/sala_no_node.js`): abre a usina, a aba, e lê o que saiu."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    from jinja2 import Environment, FileSystemLoader
    base = {"/api/painel/falhas?mes=": {"mes": "2026-12", "gerado_em": "2026-12-27 14:30", "periodo": ["2026-12-01", "2026-12-27"], "meses": ["2026-12"],
                                        "strings": {"episodios": [], "rows": []}, "trackers": {"rows": [], "sem_comunicacao": []}, "strings_os": [], "trackers_os": []},
            "/api/painel/falhas/desconsideradas": {"ok": True, "strings": {}, "trackers": {}}, "/api/painel/falhas/vinculos": {"ok": True, "vinculos": []},
            "/api/sala/chamados-trk/todas": {"ok": True, "chamados_ok": True, "chamados": {}, "por_usina": {}}}
    apoio = """const cartao = k => acha(`.d-kpi[data-kpi="${k}"]`, "corpo")[0].texto.replace(/\\s+/g, " ").trim();
      const abre = async (g, u) => { ABERTOS.add(g); arvore(); clica(`.u[data-g="${g}"][data-u="${u}"]`); await espera(260); };
    """
    arq = tmp_path / "sala.json"
    arq.write_text(json.dumps({"pagina": Environment(loader=FileSystemLoader(str(MODELOS))).get_template("sala_controle.html").render(), "agora": agora,
                               "grava": False, "rotas": dict(base, **rotas), "roteiro": apoio + roteiro}, ensure_ascii=False), encoding="utf-8")
    p = subprocess.run([node, str(RAIZ / "tests" / "ferramentas" / "sala_no_node.js"), str(arq)], capture_output=True, text=True,
                       encoding="utf-8", timeout=60, stdin=subprocess.DEVNULL)
    assert p.returncode == 0, p.stderr[:3000]
    return json.loads(p.stdout)


def _grupo(fonte, *usinas):
    base = {"strings_faltando": 0, "strings_acomp": 0, "strings_nao_rec": 0, "trk_parados": 0, "trk_com_os": 0, "etm": [], "etm_alarmes": [],
            "qtd_inversores": 2, "inv_off": 0, "status": "ok"}
    return {"/api/entrada/tempo-real": {"ttl_s": 300, "cache_ts": "14:55", "grupos": [{"fonte_id": fonte, "cliente": "X", "fonte": "X",
                                                                                      "usinas": [dict(base, **u) for u in usinas]}]}}


def test_a_usina_que_ninguem_leu_hoje_nao_mostra_o_dia_de_ontem_como_o_de_hoje(tmp_path):
    """Domingo, 27/12/2026, a SunOp pausada: o servidor segura a última leitura boa, a de sábado às 23:38. A aba Usina somava a
    energia de sábado em "Geração hoje", dizia "0 strings fora" e "0 trackers parados" sem ninguém ter lido, e contava os
    inversores zerados da noite como desligados."""
    ivs = [{"nome": n, "id": n, "active_power": 0, "eday": 5000.0, "strings": [{"id": "PV1", "corrente": 0, "status": "sem_corrente"}]} for n in ("INV 1", "INV 2")]
    rotas = dict(_grupo("athon", {"usina": "MAB100", "plant_id": "MAB100", "status": "sem_comm", "fonte_pausada": "SunOp pausada (domingo)",
                                  "causa": "SunOp pausada (domingo) · última leitura 26/12 23:38"}), **{
        "/api/sunop/plant/MAB100": {"inversores": ivs, "idade_s": 55000, "retido": True},
        "/api/sunop/trackers/MAB100": {"tem_trackers": True, "sem_comunicacao": True, "total": 2, "parados": 0, "parados_com": 0, "parados_sem": 0, "severos": 0,
                                       "trackers": [{"id": "T1", "atual": None, "status": "normal"}, {"id": "T2", "atual": None, "status": "normal"}]},
        "/api/sunop/etm/analise": {"sunop_pausa": "domingo", "rows": [{"plant_id": "MAB100", "usina": "MAB100", "ultima_leitura": "2026-12-26 18:50", "flags": [],
                                   "spark": {"labels": ["12:00"], "poa": [900], "ghi": [880]}, "c5": None, "ipoa_dia": 6.1, "ipoa_ate": "18:50",
                                   "clima": {"ar": 31, "modulo": 40}}]},
        "/api/sala/curva-dia": {"ok": True, "vazia": True, "motivo": "a leitura de hoje desta usina ainda não começou"}})
    r = _tela("""await abre("athon", "MAB100"); const o = {k: ["pot", "gp", "str", "trk", "etm"].map(cartao), corpo: texto("corpo")};
      clica('.aba[data-aba="gp"]', 0, "corpo"); clica('[data-gp="per"][data-v="hoje"]', 0, "corpo"); await espera(60); o.hoje = texto("corpo"); return o;""", rotas, tmp_path)
    pot, ger, st, trk, etm = r["k"]
    assert "—" in pot and "SunOp pausada (domingo) · última leitura 26/12 23:38" in pot
    assert ger.startswith("Geração hoje—") and "kWh" not in ger and "SunOp pausada" not in ger
    assert st.startswith("Strings fora—") and "sem leitura hoje" in st
    assert trk.startswith("Trackers parados—") and "nenhuma leitura hoje" in trk
    assert etm.startswith("Irradiância agora—") and "última leitura 26/12 às 18:50" in etm and "31" not in etm
    assert "desligado" not in r["corpo"] and "10.000" not in r["corpo"] and "SunOp pausada (domingo)" in r["corpo"]
    assert "sem leitura hoje" in r["corpo"] and "não começou" not in r["corpo"]           # a pausa é nossa: a leitura de hoje não vai começar
    assert "10.000 kWh" not in r["hoje"] and "10 MWh" not in r["hoje"] and "SunOp pausada (domingo)" in r["hoje"]


def test_a_noite_a_usina_pausada_tambem_diz_a_pausa(tmp_path):
    """Sem sol a pausada sai "ok" (domingo, 27/12/2026, às 18:20, logo depois de um reinício): a aba dizia "A fonte não respondeu
    agora. 2 lote(s) do last_values sem resposta" e "0 strings fora", que ninguém leu."""
    rotas = dict(_grupo("athon", {"usina": "MAB100", "plant_id": "MAB100", "status": "ok", "fonte_pausada": "SunOp pausada (domingo)",
                                  "causa": "Sem sol na usina (fora da janela solar)"}), **{
        "/api/sunop/plant/MAB100": None, "/api/sala/curva-dia": {"ok": True, "vazia": True, "motivo": "SunOp pausada (domingo): a usina não foi lida hoje"}})
    r = _tela("""await abre("athon", "MAB100"); return {k: ["pot", "gp", "str", "trk"].map(cartao), corpo: texto("corpo")};""", rotas, tmp_path, agora="2026-12-27T19:20:00")
    pot, ger, st, trk = r["k"]
    assert pot.startswith("Potência agora—") and "SunOp pausada (domingo)" in pot and ger.startswith("Geração hoje—")
    assert st.startswith("Strings fora—") and "sem leitura hoje" in st and trk.startswith("Trackers") and "—" in trk
    assert "A fonte não respondeu" not in r["corpo"] and "Tentar de novo" not in r["corpo"]


def test_no_teto_do_dia_o_que_foi_lido_hoje_segue_na_tela(tmp_path):
    """A SunOp também para quando bate o teto do dia, e aí a usina FOI lida de manhã: a energia até ali é de hoje. Só o "agora" não
    existe: a potência das 13:00 não é a de agora."""
    ivs = [{"nome": n, "id": n, "active_power": 40.0, "eday": 300.0, "strings": []} for n in ("INV 1", "INV 2")]
    rotas = dict(_grupo("athon", {"usina": "MAB100", "plant_id": "MAB100", "status": "sem_comm", "fonte_pausada": "SunOp pausada (teto do dia)",
                                  "causa": "SunOp pausada (teto do dia) · última leitura 27/12 13:00"}), **{
        "/api/sunop/plant/MAB100": {"inversores": ivs, "idade_s": 7200, "retido": True}, "/api/sala/curva-dia": {"ok": True, "vazia": True, "motivo": "x"}})
    r = _tela("""await abre("athon", "MAB100"); return {k: ["pot", "gp", "str"].map(cartao), corpo: texto("corpo"), kw: acha("td.kwh", "corpo").map(x => x.texto)};""", rotas, tmp_path)
    pot, ger, st = r["k"]
    assert pot.startswith("Potência agora—") and "última leitura 27/12 13:00" in pot
    assert ger.startswith("Geração hoje600kWh") and st.startswith("Strings fora—") and "sem leitura agora" in st
    assert "sem leitura hoje" not in r["corpo"] and "INV 1sem a curva hoje—300 kWh" in r["corpo"] and "40 kW" not in r["corpo"]


def test_a_usina_sem_comunicacao_nao_diz_zero_strings_fora(tmp_path):
    """Quem está sem comunicação chega com `strings_faltando` 0 porque ninguém leu, não porque as strings estão boas. Os trackers
    dela também: a Fernandópolis 2, muda desde a véspera, dizia "0 trackers parados" ao lado de "sem leitura agora"."""
    rotas = dict(_grupo("thopen-pv", {"usina": "Muda", "plant_id": 7, "status": "sem_comm", "causa": "Telemetria parada (última leitura 2026-12-26 20:04)"}), **{
        "/api/plant/7": {"inversores": [{"nome": "INV 1", "id": 1, "active_power": None, "eday": None, "falha_comunicacao": True, "strings": []}]},
        "/api/pv/trackers/7": {"tem_trackers": True, "total": 2, "parados": 0, "parados_com": 0, "parados_sem": 0, "severos": 0,
                               "trackers": [{"id": "T1", "atual": 10, "status": "normal"}, {"id": "T2", "atual": 10, "status": "normal"}]},
        "/api/sala/curva-dia": {"ok": True, "vazia": True, "motivo": "a leitura de hoje desta usina ainda não começou"}})
    r = _tela("""await abre("thopen-pv", "Muda"); return ["pot", "str", "trk"].map(cartao);""", rotas, tmp_path)
    assert "Telemetria parada" in r[0] and r[1].startswith("Strings fora—") and "sem leitura agora" in r[1]
    assert r[2].startswith("Trackers parados—") and "sem leitura agora" in r[2]


def test_a_base_do_mes_fora_do_ar_nao_faz_a_tela_pedir_sem_parar(tmp_path):
    """No "Hoje", a base do mês só dá o kWp e a meta. Ela falhava, a falha redesenhava a aba, e o desenho pedia de novo: um
    pedido atrás do outro enquanto a aba ficasse aberta."""
    rotas = dict(_grupo("thopen-pv", {"usina": "A", "plant_id": 7}), **{
        "/api/plant/7": {"inversores": [{"nome": "INV 1", "id": 1, "active_power": 50, "eday": 400.0, "strings": []}]},
        "/api/sala/curva-dia": {"ok": True, "vazia": True, "motivo": "a leitura de hoje desta usina ainda não começou"}})
    r = _tela("""let n = 0; ROTAS["/inversores/historico/"] = () => { if (++n > 25) return new Promise(() => {}); return null; };
      await abre("thopen-pv", "A"); clica('.aba[data-aba="gp"]', 0, "corpo"); await espera(60);
      clica('[data-gp="per"][data-v="hoje"]', 0, "corpo"); await espera(250); return [n, texto("corpo")];""", rotas, tmp_path)
    assert r[0] <= 2, r[0]
    assert "400 kWh" in r[1]                                                   # a geração de hoje não depende dela
# ── a hora da leitura, fonte por fonte ──────────────────────────────────────────────────────────────
def _depara(tmp_path, fonte, sk, rota, inv, usina=None, agora="2026-12-27T15:00:00", roteiro="", **resposta):
    """Abre a usina e a aba De-para com a resposta da rota no formato da fonte. Devolve a frase, a coluna Agora e a aba Usina."""
    u = dict({"usina": "Usina Q", "plant_id": 7}, **(usina or {}))
    ivs = [dict({"nome": f"INV {n}", "id": n, "strings": []}, **dict(inv, **m)) for n, m in ((1, {}), (2, {}))]
    dep = {"ok": True, "usina": "Usina Q", "fontes_lidas": [sk], "conferido_em": None, "carregado_em": None, "chaves": [
        {"chave": "Usina Q", "exibicao": "Usina Q", "plantas": [{"fonte": sk, "id": 7, "usina": "Usina Q"}],
         "inversores": [{"esup": f"INV {n}", "nome": f"INV {n}", "esp": 9, "kwp": 100.0, "ug": None, "cod_fracttal": None, "nome_fracttal": None, "cabine": None} for n in (1, 2)]}]}
    rotas = dict(_grupo(fonte, u), **{rota + "7": dict({"inversores": ivs}, **resposta), "/api/sala/depara": dep, "/api/sala/curva-dia": {"ok": True, "vazia": True, "motivo": "x"}})
    r = _tela("""await abre(%s, "Usina Q"); const usina = texto("corpo"); clica('.aba[data-aba="dp"]', 0, "corpo"); await espera(120); %s
      const t = texto("corpo"), i = t.indexOf("está ligada à planta"); return {usina, frase: t.slice(i, i + 260), tudo: t};""" % (json.dumps(fonte), roteiro), rotas, tmp_path, agora=agora)
    return r


def test_o_banco_da_thopen_diz_a_hora_da_leitura_e_nao_a_da_pagina(tmp_path):
    """O banco guarda a última leitura de 30 dias e manda `falha_comunicacao: false` para todo inversor. A São Bento V, muda
    desde as 15:10 de 02/12, saía "10 de 10 inversores com leitura às 01:05", a hora em que a página abriu."""
    base = {"active_power": 38.0, "eday": None, "falha_comunicacao": False, "desligado": False}
    r = _depara(tmp_path, "thopen-db", "pg", "/api/pg/plant/", dict(base, ultima_leitura="2026-12-26 15:10"), cache_ts="14:59:00", snapshot_idade_s=60, snapshot_velho=False)
    assert "0 de 2 inversores com leitura: a última foi em 26/12 às 15:10" in r["frase"] and r["tudo"].count("sem leitura desde 26/12 às 15:10") == 2
    assert "38 kW" not in r["usina"] and "76 kW" not in r["usina"]                       # nem a potência de ontem vira a de agora
    r = _depara(tmp_path, "thopen-db", "pg", "/api/pg/plant/", dict(base, ultima_leitura="2026-12-27 14:50"), cache_ts="14:59:00", snapshot_idade_s=60, snapshot_velho=False)
    assert "2 de 2 inversores com leitura às 14:50" in r["frase"] and "sem leitura" not in r["tudo"] and "38 kW" in r["usina"]


def test_a_sunop_que_o_servidor_segurou_diz_de_quando_e(tmp_path):
    """A rota da SunOp serve a cópia de qualquer idade (`idade_s`). Na segunda, a de 6 h atrás sai com a hora dela; no domingo,
    com a fonte pausada, a de sábado sai com o dia, o motivo, e sem o botão de ler de novo, que devolveria a mesma cópia."""
    base = {"active_power": 38.0, "eday": 100.0, "falha_comunicacao": False, "desligado": False}
    r = _depara(tmp_path, "athon", "sunop", "/api/sunop/plant/", base, agora="2026-12-28T15:00:00", idade_s=21600, cache_ts="09:00:00")
    assert "2 de 2 inversores com leitura às 09:00, há 6 h" in r["frase"] and "Ler de novo" in r["frase"]
    r = _depara(tmp_path, "athon", "sunop", "/api/sunop/plant/", base, usina={"status": "sem_comm", "fonte_pausada": "SunOp pausada (domingo)", "causa": "SunOp pausada (domingo)"},
                idade_s=55320, retido=True, cache_ts="23:38:00")
    assert "a última leitura foi em 26/12 às 23:38 (SunOp pausada (domingo))" in r["frase"] and "Ler de novo" not in r["frase"]
    assert "15:00" not in r["frase"] and "com leitura às" not in r["frase"]


def test_a_solaredge_diz_a_hora_da_ultima_potencia(tmp_path):
    """A SolarEdge devolve a última potência do dia: a Colider 1, parada desde as 10:00, seguia "com leitura às 18:04"."""
    base = {"eday": 100.0, "falha_comunicacao": False, "desligado": False}
    r = _depara(tmp_path, "renogrid", "solaredge", "/api/solaredge/plant/", dict(base, ultima_leitura="2026-12-27 10:00"))
    assert "0 de 2 inversores com leitura: a última foi às 10:00" in r["frase"] and r["tudo"].count("sem leitura desde 10:00") == 2
    r = _depara(tmp_path, "renogrid", "solaredge", "/api/solaredge/plant/", dict(base, ultima_leitura="2026-12-27 14:15"))    # o quarto de hora fecha e atrasa
    assert "2 de 2 inversores com leitura às 14:15" in r["frase"]
    r = _depara(tmp_path, "renogrid", "solaredge", "/api/solaredge/plant/", dict(base, ultima_leitura=None))                  # sem a hora, não se inventa uma
    assert "2 de 2 inversores com leitura" in r["frase"] and "com leitura às" not in r["frase"]


def test_o_inversor_calado_diz_desde_quando(tmp_path):
    base = {"active_power": None, "eday": 100.0, "falha_comunicacao": True, "desligado": False, "ultima_leitura": "2026-12-27 10:26:00"}
    r = _depara(tmp_path, "thopen-pv", "pv", "/api/plant/", base, da_tabela=True, idade_s=120, lido_em="14:58")
    assert "0 de 2 inversores com leitura às 14:58" in r["frase"] and r["tudo"].count("sem leitura desde 10:26") == 2


def test_a_releitura_que_falha_e_dita(tmp_path):
    """O "Ler agora" que não teve resposta voltava para a mesma frase, sem dizer que falhou."""
    base = {"active_power": 38.0, "eday": 100.0, "falha_comunicacao": False, "desligado": False}
    r = _depara(tmp_path, "thopen-pv", "pv", "/api/plant/", base, da_tabela=True, idade_s=3540, lido_em="14:01",
                roteiro="""const antes = texto("corpo"); ROTAS["/api/plant/7"] = null; clica("[data-aovivo]", 0, "corpo"); await espera(200);""")
    assert "2 de 2 inversores com leitura às 14:01, há 59 min" in r["frase"] and "a fonte não respondeu à última tentativa" in r["frase"]
# ── a aba Usina é a de tempo real: a leitura dela se renova ─────────────────────────────────────────
def _inversores(kw, **muda):
    return [dict({"nome": f"INV {n}", "id": n, "strings": [], "active_power": kw, "eday": 100.0, "falha_comunicacao": False, "desligado": False}, **muda) for n in (1, 2)]


def _curva(*kws):
    """A curva de hoje, um valor por bloco de 5 min a partir das 14:00, igual nos dois inversores."""
    ini, v = (14 * 60 - 300) // 5, [None] * 168
    v[ini:ini + len(kws)] = kws
    return {"ok": True, "dia": "2026-12-27", "ini": 300, "passo": 5, "n": 168, "lido": "14:55", "grandeza": "Potência ativa",
            "inv": [{"id": str(n), "nome": f"INV {n}", "kwp": 100.0, "kw": v} for n in (1, 2)]}


def test_a_usina_aberta_se_rele_sozinha_onde_nao_custa(tmp_path):
    """Só o "Ler agora" renovava a leitura dos inversores: com a aba aberta, o "agora" era o da hora em que a pessoa entrou."""
    roteiro = """await abre(%s, "Usina Q"); const q = () => PEDIDOS.filter(p => p[1].includes(%s)).length, t0 = Date.now(), n = [q()], antes = cartao("pot");
      ROTAS[%s] = {inversores: ROTAS[%s].inversores.map(i => ({...i, active_power: 60})), idade_s: 0};
      for (const min of [3, 6, 12]) { Date.now = () => t0 + min * 60000; redesenhar(); await espera(80); n.push(q()); }
      const depois = cartao("pot"); Date.now = () => t0 + 40 * 60000; redesenhar(); await espera(80); n.push(q()); return {n, antes, depois};"""
    vazia = {"/api/sala/curva-dia": {"ok": True, "vazia": True, "motivo": "x"}}
    um = lambda fonte, rota, **u: _tela(roteiro % tuple(json.dumps(x) for x in (fonte, rota, rota, rota)),  # noqa: E731
                                        dict(_grupo(fonte, dict({"usina": "Usina Q", "plant_id": 7}, **u)), **{rota: {"inversores": _inversores(38), "idade_s": 0}}, **vazia), tmp_path)
    r = um("thopen-pv", "/api/plant/7")
    assert r["n"] == [1, 1, 2, 3, 4] and r["antes"].startswith("Potência agora76") and r["depois"].startswith("Potência agora120")
    assert um("thopen-db", "/api/pg/plant/7")["n"] == [1, 1, 2, 3, 4] and um("greenyellow", "/api/greenyellow/plant/7")["n"] == [1, 1, 2, 3, 4]
    # a SunOp e a SolarEdge têm cota: aberta, não pedem de novo; quem volta com a leitura de mais de 30 min, sim (o 40 é a volta)
    assert um("athon", "/api/sunop/plant/7")["n"] == [1, 1, 1, 1, 2] and um("renogrid", "/api/solaredge/plant/7")["n"] == [1, 1, 1, 1, 2]
    # trocar de aba e voltar aos 7, 14 e 21 min não custa leitura: na Athon cada volta pedia de novo
    volta = """const t0 = Date.now(), n = []; await abre(%s, "Usina Q");
      for (const min of [7, 14, 21]) { Date.now = () => t0 + min * 60000; clica('.aba[data-aba="str"]', 0, "corpo"); await espera(40); clica('.aba[data-aba="us"]', 0, "corpo"); await espera(60); }
      return PEDIDOS.filter(p => p[1].includes(%s)).length;"""
    for fonte, rota, quer in (("athon", "/api/sunop/plant/7", 1), ("renogrid", "/api/solaredge/plant/7", 1), ("2c", "/api/owen/strings/plant/7", 4)):
        assert _tela(volta % (json.dumps(fonte), json.dumps(rota)), dict(_grupo(fonte, {"usina": "Usina Q", "plant_id": 7}), **{rota: {"inversores": _inversores(38), "idade_s": 0}}, **vazia), tmp_path) == quer
    assert um("2c", "/api/owen/strings/plant/7")["n"] == [1, 1, 1, 1, 2]                 # a 2C, ao vivo mas sem cota própria: só na volta
    assert um("athon", "/api/sunop/plant/7", status="sem_comm", fonte_pausada="SunOp pausada (domingo)")["n"] == [1, 1, 1, 1, 1]


def test_a_potencia_de_agora_e_a_da_curva_quando_a_leitura_e_mais_velha(tmp_path):
    """A Athon aberta há uma hora: a leitura dos inversores é a das 14:00, e o servidor já guardou a curva até as 14:55."""
    rotas = dict(_grupo("athon", {"usina": "Usina Q", "plant_id": 7}), **{"/api/sunop/plant/7": {"inversores": _inversores(38), "idade_s": 3600},
                                                                          "/api/sala/curva-dia": _curva(38, 40, 42, 44, 46, 48, 50, 51, 52, 53, 54, 55)})
    r = _tela("""await abre("athon", "Usina Q"); return {pot: cartao("pot"), linhas: acha(".us-in[data-ir]", "corpo").map(x => x.texto.replace(/\\s+/g, " "))};""", rotas, tmp_path)
    assert r["pot"].startswith("Potência agora110") and all("55 kW" in x for x in r["linhas"])
    rotas["/api/sunop/plant/7"]["idade_s"] = 120                                       # a leitura mais nova que a curva é a que vale
    assert _tela("""await abre("athon", "Usina Q"); return cartao("pot");""", rotas, tmp_path).startswith("Potência agora76")


def test_o_inversor_que_o_banco_nao_ouve_mais_sai_da_soma(tmp_path):
    ivs = _inversores(38, eday=None)
    ivs[0]["ultima_leitura"], ivs[1]["ultima_leitura"] = "2026-12-27 14:50", "2026-12-27 10:26"
    rotas = dict(_grupo("thopen-db", {"usina": "Usina Q", "plant_id": 7}), **{"/api/pg/plant/7": {"inversores": ivs, "snapshot_idade_s": 60}, "/api/sala/curva-dia": {"ok": True, "vazia": True, "motivo": "x"}})
    r = _tela("""await abre("thopen-db", "Usina Q"); return {pot: cartao("pot"), linhas: acha(".us-in[data-ir]", "corpo").map(x => x.texto.replace(/\\s+/g, " "))};""", rotas, tmp_path)
    assert r["pot"].startswith("Potência agora38") and "1 inv. sem leitura" in r["pot"]
    assert "38 kW" in r["linhas"][0] and "sem com." in r["linhas"][1] and "38 kW" not in r["linhas"][1]


def test_de_noite_o_inversor_calado_nao_e_falha(tmp_path):
    """Depois do pôr do sol o inversor desliga e para de responder: a lista inteira ficava "sem com." com a usina normal."""
    ivs = _inversores(0, falha_comunicacao=True, ultima_leitura="2026-12-27 18:41:00")
    rotas = dict(_grupo("thopen-pv", {"usina": "Usina Q", "plant_id": 7}), **{"/api/plant/7": {"inversores": ivs, "idade_s": 60}, "/api/sala/curva-dia": {"ok": True, "vazia": True, "motivo": "x"}})
    r = _tela("""await abre("thopen-pv", "Usina Q"); return acha(".us-in[data-ir]", "corpo").map(x => x.texto);""", rotas, tmp_path, agora="2026-12-27T20:30:00")
    assert not any("sem com." in x for x in r)
    # de dia, com a usina sem comunicação no resumo, é falha
    rotas = dict(rotas, **_grupo("thopen-pv", {"usina": "Usina Q", "plant_id": 7, "status": "sem_comm", "causa": "sem comunicação"}))
    r = _tela("""await abre("thopen-pv", "Usina Q"); return acha(".us-in[data-ir]", "corpo").map(x => x.texto);""", rotas, tmp_path, agora="2026-12-27T20:30:00")
    assert all("sem com." in x for x in r)
def test_o_mural_junta_a_parada_de_hoje_com_a_queda_em_aberto_do_cos(tmp_path):
    """27/12/2026. Piracicaba I: o inversor que amanheceu parado é a queda em aberto do COS, com a OS dela, e não uma linha nova
    "sem OS". Araçoiaba da Serra 2: o COS seguia com o 1.4 em aberto desde 22/12, e ele tinha gerado 2.302 kWh. E quem para
    hoje, sem queda no COS, não ganha "sem OS": ninguém procurou a OS dele."""
    ini, dia = (6 * 60 - 300) // 5, [None] * 168
    cheio, zero, caiu = dia[:], dia[:], dia[:]
    for k in range(ini, 120):
        cheio[k], zero[k], caiu[k] = 60.0, 0.0, 60.0 if k < 84 else 0.0
    nomes = ["Inversor 1.1", "Inversor 1.2", "Inversor 1.3", "Inversor 1.4", "Inversor 1.5"]
    curva = {"ok": True, "dia": "2026-12-27", "ini": 300, "passo": 5, "n": 168, "lido": "14:55", "grandeza": "Potência ativa",
             "inv": [{"id": str(n), "nome": nome, "kwp": 100.0, "kw": kw} for n, (nome, kw) in enumerate(zip(nomes, (cheio, cheio, caiu, cheio, zero)))]}
    ivs = [{"nome": n, "id": i, "strings": [], "active_power": 0.0 if i in (2, 4) else 60.0, "eday": 400.0, "falha_comunicacao": False, "desligado": False} for i, n in enumerate(nomes)]
    cos = [{"eq": "Inversor 1.5", "oque": "Desligamento de inversor", "ini": "2026-12-24 12:00", "fim": "", "aberta": True, "os": 23340, "kwh": 2596.0},
           {"eq": "Inversor 1.4", "oque": "Desligamento de inversor", "ini": "2026-12-22 07:52", "fim": "", "aberta": True, "os": 23057, "kwh": 9000.0}]
    rotas = dict(_grupo("thopen-pv", {"usina": "Usina Q", "plant_id": 7}), **{
        "/api/plant/7": {"inversores": ivs, "idade_s": 60}, "/api/sala/curva-dia": curva,
        "/api/painel/falhas/mural": {"pronto": True, "mes": "2026-12", "ate": "2026-12-26", "usina": "Usina Q", "desligamentos": cos}})
    r = _tela("""await abre("thopen-pv", "Usina Q"); return acha(".us-oc", "corpo").map(x => x.texto.replace(/\\s+/g, " ").trim());""", rotas, tmp_path)
    assert len(r) == 3
    assert "Hoje" in r[0] and "12:00" in r[0] and "Inversor 1.3" in r[0] and "em aberto" in r[0] and "sem OS" not in r[0]
    assert "24/12" in r[1] and "Inversor 1.5" in r[1] and "OS 23340" in r[1] and "0 kW hoje" in r[1]
    assert "22/12" in r[2] and "Inversor 1.4" in r[2] and "gerou hoje" in r[2]
    # a Tanabi 2: 8 de 20 inversores em 0 e a "Cabine 2" em aberto no COS, que não diz quais são os dela
    rotas["/api/painel/falhas/mural"]["desligamentos"] = [dict(cos[0], eq="Cabine 2", oque="Desligamento de cabine", os=23409)]
    r = _tela("""await abre("thopen-pv", "Usina Q"); return acha(".us-oc", "corpo").map(x => x.texto.replace(/\\s+/g, " ").trim());""", rotas, tmp_path)
    assert len(r) == 3 and "Inversor 1.5" in r[1] and "sem gerar hoje (ver Cabine 2 em aberto)" in r[1] and "OS 23409" in r[2]
def test_quantas_strings_sao_esperadas_sai_do_cadastro_em_qualquer_hora(tmp_path):
    """Levi: "quantas strings esperadas, quantas estão fora". No fim do dia o inversor sai da conta (a rampa) e a usina que é
    parte de outra ficava sem o total: o Junco 1 dizia só "0". O total é o do cadastro, com todos os inversores; se um deles não
    está no cadastro, o total não é dito (a soma dos outros seria menor que a usina)."""
    ivs = [dict(i, str_esp=20, strings_ativas=0, diferenca=None, rampa=True) for i in _inversores(0)]
    rotas = dict(_grupo("thopen-pv", {"usina": "Usina Q", "plant_id": 7}), **{"/api/plant/7": {"inversores": ivs, "idade_s": 60}, "/api/sala/curva-dia": {"ok": True, "vazia": True, "motivo": "x"}})
    abre = """await abre("thopen-pv", "Usina Q"); return cartao("str");"""
    assert _tela(abre, rotas, tmp_path, agora="2026-12-27T18:50:00") == "Strings fora0de 40 esperadas"
    ivs[1]["str_esp"] = None
    assert _tela(abre, rotas, tmp_path, agora="2026-12-27T18:50:00") == "Strings fora0"
    # a String Box à noite fica sem visão (as 20 da Barretos 2): a API PV manda as do cadastro à parte
    ivs[1]["str_cad"] = 20
    assert _tela(abre, rotas, tmp_path, agora="2026-12-27T18:50:00") == "Strings fora0de 40 esperadas"
    # o inversor desligado também conta: a usina tem 40, e o resumo do servidor desconta as dele
    dia = [dict(i, str_esp=20, strings_ativas=20, diferenca=0) for i in _inversores(38)]
    dia[1].update(desligado=True, strings_ativas=0, diferenca=-20)
    rotas.update(_grupo("thopen-pv", {"usina": "Usina Q", "plant_id": 7, "str_esp": 20}), **{"/api/plant/7": {"inversores": dia, "idade_s": 60}})
    assert _tela(abre, rotas, tmp_path) == "Strings fora0de 40 esperadas"
# ── sem a potência instalada não há PR: a tela diz ──────────────────────────────────────────────────
def _dia(ipoa, kwp, *ger):
    """Um mês de um dia só, com `ger` kWh em cada inversor e a potência instalada `kwp` (None = fora do cadastro)."""
    ns = [f"INV {n}" for n in range(1, len(ger) + 1)]
    return {"dias": [{"data": "2026-12-26", "ipoa": ipoa, "inv": {n: {"ger": g} for n, g in zip(ns, ger)}}], "n_dias": 1,
            "inversores": {n: {"pot_kwp": k} for n, k in zip(ns, kwp)}, "pr_meta": 0.8, "da_usina": {"ger": sum(ger), "dias": 1}}


def test_sem_a_potencia_no_cadastro_a_tela_diz_por_que_nao_ha_pr(tmp_path):
    """Aparecida do Taboado, 27/12/2026: 7,42 kWh/m² medidos, 2.208 kWh gerados e o PR em "—", sem uma palavra. Os inversores
    dela não estão no cadastro, e sem a potência instalada não há conta de PR."""
    ler = """GP = "pr"; const le = async p => { GPER = p; desenhar(); await espera(120); return texto("corpo").replace(/\\s+/g, " "); };
      await abre("thopen-pv", "Usina Q"); ABA = "gp"; return {mes: await le("mes"), hoje: await le("hoje")};"""
    etm = {"rows": [{"plant_id": 7, "usina": "Usina Q", "flags": [], "sensores": {}, "ipoa_dia": 5.0, "ipoa_ate": "14:50", "ultima_leitura": "2026-12-27 14:50"}]}
    um = lambda kwp: _tela(ler, dict(_grupo("thopen-pv", {"usina": "Usina Q", "plant_id": 7}), **{  # noqa: E731
        "/api/plant/7": {"inversores": _inversores(38), "idade_s": 0}, "/api/sala/curva-dia": {"ok": True, "vazia": True, "motivo": "x"},
        "/api/etm/analise": etm, "/inversores/historico/": _dia(5.0, kwp, 100, 90)}), tmp_path)
    r = um((None, None))
    for k in ("mes", "hoje"):
        assert "Sem PR nem kWh/kWp: a potência instalada desta usina não está no cadastro." in r[k], k
    r = um((25.0, None))
    assert "O PR e o kWh/kWp deixam de fora 1 inversor sem potência instalada no cadastro." in r["mes"]
    r = um((25.0, 25.0))
    assert "cadastro" not in r["mes"] + r["hoje"] and "PR76%" in r["mes"].replace(" ", "")


def test_o_kwh_por_kwp_da_usina_so_soma_quem_tem_potencia():
    """A soma do mês dividia a geração de todos pela potência de quem tem: o kWh/kWp da usina saía maior do que o de cada um."""
    r = _node("""const G = montaG({dias: [{data: "2026-12-26", ipoa: 5, inv: {A: {ger: 100}, B: {ger: 60}, C: {ger: null}}}],
        inversores: {A: {pot_kwp: 25}, B: {pot_kwp: null}, C: {pot_kwp: 25}}});
      const t = doPeriodo(G, [0]).tot; console.log(JSON.stringify([t.kwh, t.y, t.pr]));""")
    assert r == [160, 4, 0.8]                                              # o C, sem leitura, não conta como quem gerou zero
def test_a_leitura_da_usina_que_a_pessoa_deixou_nao_toma_o_lugar_da_aberta(tmp_path):
    """Medido em 27/12/2026 varrendo as usinas: a leitura dos inversores de uma RenoGrid leva 8 s; quem já tinha passado para outra
    usina via o mês dela trocado pelo da anterior ("Lendo a geração de dezembro…", de novo), e a que ficou para trás ainda
    pedia o mês dela ao servidor."""
    usinas = _grupo("thopen-pv", {"usina": "Lenta", "plant_id": 1}, {"usina": "Outra", "plant_id": 2})
    ler = {"inversores": _inversores(38), "idade_s": 0}
    rotas = dict(usinas, **{"/api/plant/2": ler, "/api/sala/curva-dia": {"ok": True, "vazia": True, "motivo": "x"}, "/inversores/historico/": _dia(5.0, (25.0, 25.0), 100, 90)})
    r = _tela("""let solta; ROTAS["/api/plant/1"] = () => new Promise(ok => { solta = () => ok(LER); });
      const mes = pid => PEDIDOS.filter(p => p[1].includes("/inversores/historico/" + pid)).length;
      await abre("thopen-pv", "Lenta"); await abre("thopen-pv", "Outra"); const antes = [D.ger.usina, mes(1), mes(2)];
      solta(); await espera(300); return {antes, depois: [D.ger.usina, mes(1), mes(2)]};""".replace("LER", json.dumps(ler)), rotas, tmp_path)
    assert r == {"antes": ["Outra", 0, 1], "depois": ["Outra", 0, 1]}
    # e o mês que demora: chega depois da troca e não entra no lugar do da usina aberta
    r = _tela("""const boa = ROTAS["/inversores/historico/"]; let solta; ROTAS["/api/plant/1"] = ROTAS["/api/plant/2"];
      ROTAS["/inversores/historico/1"] = () => new Promise(ok => { solta = () => ok(boa); });
      await abre("thopen-pv", "Lenta"); await abre("thopen-pv", "Outra"); const antes = D.ger.usina; solta(); await espera(300); return [antes, D.ger.usina];""", rotas, tmp_path)
    assert r == ["Outra", "Outra"]
def test_o_eixo_da_potencia_sai_em_numeros_redondos(tmp_path):
    """A Tupi Paulista, 27/12/2026, sem irradiância no dia: o eixo dizia 5.005,1 · 3.753,8 · 2.502,5 · 1.251,3 kW."""
    r = _node("console.log(JSON.stringify([5005.1, 5000, 412, 309, 90, 45, 27, 800].map(v => escala(v, 1, 0, null).hi)));")
    assert r == [6000, 5000, 500, 400, 100, 60, 30, 800]
    rotas = dict(_grupo("thopen-db", {"usina": "Usina Q", "plant_id": 7}), **{"/api/pg/plant/7": {"inversores": _inversores(1206.4), "snapshot_idade_s": 60},
                                                                              "/api/sala/curva-dia": _curva(*[1206.4] * 11)})
    t = _tela("""await abre("thopen-db", "Usina Q"); return texto("corpo");""", rotas, tmp_path)
    assert "0" "750" "1.500" "2.250" "3.000" "06h" in t                    # o eixo, de baixo para cima
def test_o_excel_da_geracao_leva_o_que_esta_na_tela(tmp_path):
    """Mês, Hoje e Período: o resumo por inversor e, no mês e no período, os dias com os inversores nas colunas. O corpo passa
    pela conta do servidor (`sala_controle.planilha`), que recusa o que está fora do formato."""
    sys.path.insert(0, str(RAIZ / "plataforma"))
    import sala_controle
    etm = {"rows": [{"plant_id": 7, "usina": "Usina Q", "flags": [], "sensores": {}, "ipoa_dia": 5.0, "ipoa_ate": "14:50", "ultima_leitura": "2026-12-27 14:50"}]}
    rotas = dict(_grupo("thopen-pv", {"usina": "Usina Q", "plant_id": 7}), **{
        "/api/plant/7": {"inversores": _inversores(38), "idade_s": 0}, "/api/sala/curva-dia": {"ok": True, "vazia": True, "motivo": "x"},
        "/api/etm/analise": etm, "/inversores/historico/": _dia(5.0, (25.0, 25.0), 100, 90), "/api/sala/exportar": {"ok": True}})
    r = _tela("""const baixa = async p => { GPER = p; desenhar(); await espera(150); clica('[data-exp="ger"]', 0, "corpo"); await espera(40);
        return PEDIDOS.filter(p => p[1].includes("sala/exportar")).pop()[2]; };
      await abre("thopen-pv", "Usina Q"); ABA = "gp"; GP = "pr"; return [await baixa("mes"), await baixa("hoje"), await baixa("per")];""", rotas, tmp_path)
    mes, hoje, per = r
    assert [a["nome"] for a in mes["abas"]] == ["Resumo", "Geração (kWh)", "PR (%)", "kWh por kWp", "Irradiação"] == [a["nome"] for a in per["abas"]]
    assert mes["abas"][0]["linhas"] == [["INV 1", 25, 100, 4, 80], ["INV 2", 25, 90, 3.6, 72]]
    assert mes["abas"][1]["cabecalho"] == ["Data", "INV 1", "INV 2"] and mes["abas"][1]["linhas"] == [["26/12/2026", 100, 90]]
    assert [a["nome"] for a in hoje["abas"]] == ["Resumo"] and hoje["abas"][0]["linhas"][0] == ["INV 1", 25, 100, 4, 80]
    assert (mes["arquivo"], hoje["arquivo"], per["arquivo"]) == ("Geração e PR Usina Q 2026-12", "Geração e PR Usina Q 2026-12-27",
                                                                "Geração e PR Usina Q 2026-12-01 a 2026-12-26")
    for corpo in r:
        wb, nome = sala_controle.planilha(corpo)
        assert wb.sheetnames == [a["nome"] for a in corpo["abas"]] and nome.endswith(".xlsx")
def test_a_estacao_que_nao_respondeu_nao_vira_usina_sem_estacao(tmp_path):
    """Canarana 2, 27/12/2026: a leitura da estação passou de 60 s e a ficha dizia "sem estação nesta fonte" e "esta usina não
    tem estação na fonte dela", com a estação lá. Falhar não é não ter: a tela diz que a leitura falhou, tenta de novo sozinha
    na releitura da usina e no botão, e só diz que não há estação quando a fonte respondeu sem ela."""
    base = dict(_grupo("thopen-pv", {"usina": "Usina Q", "plant_id": 7}), **{
        "/api/plant/7": {"inversores": _inversores(38), "idade_s": 0}, "/api/sala/curva-dia": _curva(*[38] * 12), "/inversores/historico/": _dia(5.0, (25.0, 25.0), 100, 90)})
    boa = {"rows": [{"plant_id": 7, "usina": "Usina Q", "flags": [], "sensores": {}, "ipoa_dia": 5.0, "ipoa_ate": "14:50", "ultima_leitura": "2026-12-27 14:50"}]}
    ler = """const le = async (a, p) => { ABA = a; if (p) GPER = p; desenhar(); await espera(60); return texto("corpo"); }, tudo = async () => [await le("us"), await le("etm"), await le("gp", "hoje")];
      let falha = %s; const boa = %s; ROTAS["/api/etm/analise"] = () => { if (falha) throw new Error("a fonte não respondeu em 60 s"); return boa; };
      await abre("thopen-pv", "Usina Q"); const o = {antes: await tudo(), n: PEDIDOS.filter(p => p[1].includes("/api/etm/analise")).length};
      ABA = "etm"; desenhar(); await espera(40); falha = false; clica('[data-denovo]', 0, "corpo"); await espera(200); o.depois = await tudo(); return o;"""
    r = _tela(ler % ("true", json.dumps(boa)), base, tmp_path)
    us, etm, hoje = r["antes"]
    assert r["n"] == 1 and all("Tentar de novo" in t for t in r["antes"])
    assert "a leitura falhou" in us and "Não consegui ler a estação" in us
    assert "Não consegui ler a estação desta usina." in etm and "Tentar de novo" in etm
    assert "Não consegui ler a estação" in hoje
    for t in r["antes"]:
        assert "sem estação" not in t and "não tem estação" not in t and "não traz a leitura" not in t, t
    assert "5 kWh/m²" in r["depois"][0].replace(",00", "") and "80%" in r["depois"][2], r["depois"]
    vazia = _tela((ler % ("false", json.dumps({"rows": []}))).replace("""clica('[data-denovo]', 0, "corpo");""", ""), base, tmp_path)
    assert "sem estação nesta fonte" in vazia["antes"][0] and "não tem estação na fonte dela" in vazia["antes"][0] and "Não consegui ler a estação" not in vazia["antes"][0]


def test_enquanto_a_estacao_e_lida_o_cartao_diz_que_esta_lendo(tmp_path):
    """No mesmo caso, durante o minuto da espera o cartão mostrava só "Irradiância agora —"."""
    base = dict(_grupo("thopen-pv", {"usina": "Usina Q", "plant_id": 7}), **{
        "/api/plant/7": {"inversores": _inversores(38), "idade_s": 0}, "/api/sala/curva-dia": _curva(38, 38), "/inversores/historico/": _dia(5.0, (25.0, 25.0), 100, 90)})
    r = _tela("""ROTAS["/api/etm/analise"] = () => new Promise(() => {}); await abre("thopen-pv", "Usina Q"); return cartao("etm");""", base, tmp_path)
    assert r == "Irradiância agora—lendo a estação"
def test_a_noite_a_ficha_nao_conta_os_inversores_como_desligados(tmp_path):
    """Castelo do Piauí, 27/12/2026, às 20:00: "16 inversores · 16 desligados", com a usina normal. O sol se pôs, e todo
    inversor desliga. De dia, sem a curva para mostrar o vermelho, o número fica."""
    ler = """await abre("thopen-pv", "Usina Q"); return texto("corpo");"""
    um = lambda agora: _tela(ler, dict(_grupo("thopen-pv", {"usina": "Usina Q", "plant_id": 7}), **{  # noqa: E731
        "/api/plant/7": {"inversores": _inversores(0, desligado=True), "idade_s": 0}, "/api/sala/curva-dia": {"ok": True, "vazia": True, "motivo": "x"}}), tmp_path, agora=agora)
    assert "2 inversores · 2 desligados" in um("2026-12-27T11:00:00")
    noite = um("2026-12-27T20:00:00")
    assert "2 inversores" in noite and "desligado" not in noite
# ── o que a revisão da tela achou (27/12/2026, à noite) ───────────────────────────────────────────
def test_a_parada_so_entra_no_mural_quando_e_parada():
    """As 168 curvas reais de 27/12 cortadas de 5 em 5 min: entre 05:30 e 06:30, de 16 a 31 usinas teriam no mural um "em
    aberto" que sumia sozinho (o inversor que ainda não acordou), e no resto do dia bastava uma leitura em zero. Quem não
    gerou hoje só acusa uma hora depois do sol dele; a parada, com 15 min em zero, somados os dois lados de um buraco de
    leitura; a usina inteira em zero acusa na hora."""
    r = _node("""
      const dia = (fim, a, b) => new Array(fim).fill(0).map((v, k) => k < 10 || (k >= a && k < b) ? 0 : 60), nome = n => 'Inversor 1.' + (n + 1);
      const us = f => new Array(5).fill(0).map((v, k) => ({id: k, n: nome(k), nome: nome(k), kwp: 100, kw: f(k)}));
      const p = l => paradasDeHoje(l, faixas(l)).map(x => [x.a, x.volta, x.eq, x.cedo]);
      const dorme = fim => p(us(k => k ? dia(fim) : dia(fim, 0, 200))), um = fim => p(us(k => k ? dia(fim) : dia(fim, 60, 200))), todas = p(us(() => dia(61, 60, 200)));
      const furo = p(us(k => k ? dia(110) : dia(110, 60, 84).map((v, q) => q > 60 && q < 67 ? N : v)));
      console.log(JSON.stringify([dorme(11), dorme(16), dorme(22), dorme(23), um(61), um(62), um(63), todas, furo]));""")
    assert r[0] == r[1] == r[2] == []                                      # os outros acordaram às 05:50: até as 06:50 ele ainda pode acordar
    assert r[3] == [[10, None, "Inversor 1.1", True]]
    assert r[4] == r[5] == [] and r[6] == [[60, None, "Inversor 1.1", False]]
    assert r[7] == [[60, None, "Usina inteira", False]]
    assert r[8] == [[60, 84, "Inversor 1.1", False]]                       # 5 min em zero, 30 min sem leitura e mais 1h25 em zero: duas horas parado


def test_usina_inteira_e_a_usina_inteira():
    """Dois de dez inversores em zero, com os outros oito sem leitura hoje, saíam no mural como "Usina inteira"."""
    r = _node("""
      const us = n => Array.from({length: n}, (_, k) => ({id: k, n: 'Inversor 1.' + (k + 1), nome: 'I', kwp: 100, kw: Array.from({length: 100}, (_, q) => q < 10 || q >= 60 ? 0 : 60)}));
      const p = (l, total) => paradasDeHoje(l, faixas(l), new Set(), total).map(x => [x.eq, x.det]);
      console.log(JSON.stringify([p(us(2), 10), p(us(9), 10), p(us(10), 10), p(us(3))]));""")
    assert r == [[["2 inversores", "1.1, 1.2"]], [["Usina inteira", ""]], [["Usina inteira", ""]], [["Usina inteira", ""]]]


def test_de_madrugada_a_estacao_que_marca_sol_nao_da_pr_de_hoje():
    """Altair 1, 28/12/2026, à 01:28: o POA dela lê 510 W/m² no escuro, e a ficha dizia "PR hoje 0%" sobre 0,71 kWh/m²."""
    r = _node("""const e = (ipoa, ipoaAte) => ({ipoa, ipoaAte, c5: {ini: 300, poa: new Array(168).fill(N)}});
      console.log(JSON.stringify([solServe(e(.71, "01:24")), solServe(e(5, "14:50")), solServe({ipoa: 5})]));""")
    assert r == ["a estação marca sol antes de amanhecer", "", ""]


def test_ao_amanhecer_a_irradiacao_que_mal_comecou_nao_da_pr_nem_culpa_a_estacao():
    """Matão 2, 27/12/2026, às 06:30: 0,04 kWh/m² medidos, e a tela dizia "a estação ficou 0h00 sem ler"."""
    r = _node("""
      const poa = ate => new Array(168).fill(0).map((v, k) => k > ate ? N : 8 * k), e = (ipoa, ate) => ({ipoa, c5: {ini: 300, poa: poa(ate)}});
      console.log(JSON.stringify([solServe(e(.04, 18)), solServe(e(.31, 26)), solServe(e(.8, 40)), solServe({ipoa: .2}), solServe(e(.04, 18)).startsWith(CEDO)]));""")
    assert r == ["a irradiação de hoje ainda é de 0,04 kWh/m²", "a irradiação de hoje ainda é de 0,31 kWh/m²", "", "a irradiação de hoje ainda é de 0,2 kWh/m²", True]
_ETM = {"plant_id": 7, "usina": "Usina Q", "flags": [], "sensores": {}, "ipoa_dia": 5.0, "ipoa_ate": "14:50", "ultima_leitura": "2026-12-27 14:50"}


def _pv(tmp_path=None, **mais):
    """A Usina Q da API PV com dois inversores, a curva das 14:00 às 14:55 e a estação lida; `mais` troca a resposta de uma rota."""
    nomes = {"planta": "/api/plant/7", "curva": "/api/sala/curva-dia", "mes": "/inversores/historico/", "etm": "/api/etm/analise", "trk": "/api/pv/trackers/7",
             "cos": "/api/painel/falhas/mural", "cos_str": "/api/sala/cos/strings"}
    curva = dict(_curva(*[38] * 12), inv=[dict(i, kwp=None) for i in _curva(*[38] * 12)["inv"]])     # a rota não manda a potência instalada
    base = {"planta": {"inversores": _inversores(38), "idade_s": 0}, "curva": curva, "mes": _dia(5.0, (25.0, 25.0), 100, 90), "etm": {"rows": [_ETM]},
            "trk": {"tem_trackers": True, "total": 2, "parados": 0, "trackers": [{"id": "T1", "status": "normal"}, {"id": "T2", "status": "normal"}]}}
    return dict(_grupo("thopen-pv", {"usina": "Usina Q", "plant_id": 7}), **{nomes[k]: v for k, v in dict(base, **mais).items() if v is not None})


def test_os_trackers_lidos_ontem_nao_sao_os_de_agora(tmp_path):
    """Os trackers têm leitura própria (077dbbb), que pode ser de outro dia: o cartão não diz "0 parados" com a de ontem, e
    aparece com a leitura das strings fora do ar."""
    trk = {"tem_trackers": True, "total": 2, "parados": 0, "trackers": [{"id": "T1", "status": "normal"}, {"id": "T2", "status": "normal"}]}
    le = lambda **mais: _tela('await abre("thopen-pv", "Usina Q"); return cartao("trk");', _pv(**mais), tmp_path)
    assert le(trk=dict(trk, ultima_leitura="2026-12-27 14:50")) == "Trackers parados0de 2"
    ontem = le(trk=dict(trk, ultima_leitura="2026-12-26 17:45"))
    assert ontem.startswith("Trackers parados—") and "nenhuma leitura hoje" in ontem and "2 trackers" in ontem, ontem
    rotas = _pv(trk=dict(trk, ultima_leitura="2026-12-27 14:50")); rotas["/api/plant/7"] = None                    # a fonte das strings fora
    assert _tela('await abre("thopen-pv", "Usina Q"); return cartao("trk");', rotas, tmp_path) == "Trackers parados0de 2"


def test_as_quedas_que_nao_vieram_do_cos_nao_viram_nenhuma_queda(tmp_path):
    """Com as quedas do COS fora do ar, ou no dia 1 (sem o pacote do mês), o mural dizia "Nenhuma string sem corrente, tracker
    parado ou queda registrada nesta usina neste mês". Ninguém tinha lido as quedas."""
    rot = """await abre("thopen-pv", "Usina Q"); return texto("corpo");"""
    fora, cedo = _tela(rot, _pv(), tmp_path), _tela(rot, _pv(cos={"pronto": False, "mes": "2026-12"}), tmp_path)
    vazio = _tela(rot, _pv(cos={"pronto": True, "mes": "2026-12", "ate": "2026-12-26", "usina": "Usina Q", "desligamentos": []}), tmp_path)
    assert "tracker parado ou queda registrada nesta usina neste mês" in vazio and "quedas até 26/12 pelo COS" in vazio
    for t, diz in ((fora, "Não consegui ler as quedas do COS agora"), (cedo, "As quedas do COS deste mês ainda não estão prontas")):
        assert "Nenhuma string sem corrente nem tracker parado nesta usina neste mês" in t and diz in t and "ou queda" not in t


def test_a_curva_de_ontem_na_memoria_e_trocada_uma_vez_e_a_de_hoje_nunca(tmp_path):
    """A página aberta de um dia para o outro segue com a data de ontem até a volta de 5 min: a curva de hoje chegava, era tomada
    por velha e pedida de novo sem parar (81 pedidos seguidos no ensaio). A que ficou de ontem é relida, uma vez."""
    conta = """const n = () => PEDIDOS.filter(p => p[1].includes("curva-dia")).length; %s
      await abre("thopen-pv", "Usina Q"); for (let k = 0; k < 6; k++) { desenhar(); await espera(60); } return {n: n(), pot: cartao("pot"), t: texto("corpo")};"""
    hoje = _tela(conta % 'HOJE = "2026-12-27";', _pv(curva=dict(_curva(*[38] * 12), dia="2026-12-28")), tmp_path, agora="2026-12-28T15:00:00")
    assert hoje["n"] == 1 and "curva até 14:55" in hoje["pot"] and "ainda não começou" not in hoje["t"]
    ontem = _tela(conta % "", _pv(), tmp_path, agora="2026-12-28T00:03:00")
    assert ontem["n"] == 2


def test_o_agora_de_horas_atras_nao_e_agora(tmp_path):
    """A SunOp no teto do dia parou às 13:00 e, às 15:30, a coluna "Agora" ainda dizia 40 kW; a estação da Embu Guaçu 2, calada
    desde as 09:55, tinha "Irradiância agora 106 W/m²" à noite."""
    c5 = {"ini": 300, "poa": [None] * 108 + [845 + 5 * k for k in range(12)], "ghi": []}
    rot = """await abre("thopen-pv", "Usina Q"); return {pot: cartao("pot"), etm: cartao("etm"), l: acha(".us-in[data-ir]", "corpo").map(x => x.filhos[2].texto)};"""
    rotas = _pv(planta=None, etm={"rows": [dict(_ETM, c5=c5)]})
    cedo, tarde, noite = (_tela(rot, rotas, tmp_path, agora=f"2026-12-27T{h}:00") for h in ("15:10", "17:00", "22:00"))
    assert cedo["l"] == ["38 kW", "38 kW"] and cedo["pot"].startswith("Potência agora76kW") and cedo["etm"].startswith("Irradiância agora900W/m²")
    for t in (tarde, noite):
        assert t["l"] == ["—", "—"] and t["pot"].startswith("Potência agora—") and "curva até 14:55" in t["pot"]
        assert t["etm"].startswith("Irradiância agora—") and "última leitura às 14:55" in t["etm"]


def test_o_kwh_por_kwp_da_tabela_e_o_do_cartao(tmp_path):
    """Dez inversores de 100 kWp com quatro mudos: o cartão dizia 4 kWh/kWp e a última linha da tabela, 2,4."""
    ivs = _inversores(38)
    ivs[1].update(eday=None, active_power=None)
    r = _tela("""await abre("thopen-pv", "Usina Q"); return {gp: cartao("gp"), tot: acha(".us-in.tt", "corpo")[0].texto};""", _pv(planta={"inversores": ivs, "idade_s": 0}, etm={"rows": []}), tmp_path)
    assert "4 kWh/kWp" in r["gp"] and "4,00" in r["tot"], r


def test_sem_dia_fechado_no_mes_ha_pr_de_hoje_e_ninguem_culpa_o_cadastro(tmp_path):
    """No dia 1 de cada mês nenhuma usina tem dia fechado: a tabela do mês vinha sem inversor nenhum, e a ficha dizia "a potência
    instalada desta usina não está no cadastro". O servidor manda a potência à parte (`pot_inversores`)."""
    ler = """GP = "pr"; await abre("thopen-pv", "Usina Q"); const us = cartao("gp"); ABA = "gp"; GPER = "hoje"; desenhar(); await espera(150); return {us, t: texto("corpo")};"""
    vazio = {"dias": [], "n_dias": 0, "inversores": {}, "pr_meta": 0.8, "da_usina": None, "motivo": "ainda não tem geração por inversor em 01/2027"}
    dia1 = _tela(ler, _pv(mes=dict(vazio, pot_inversores={"INV 1": 25.0, "INV 2": 25.0})), tmp_path)
    assert "PR hoje 80%" in dia1["us"] and "80%" in dia1["t"] and "cadastro" not in dia1["t"], dia1
    # o mês que não abriu: a potência vem com ele, e é isso que a tela diz
    caiu = _tela(ler, _pv(mes=None), tmp_path)
    assert "cadastro" not in caiu["t"] and "a potência instalada vem com a geração do mês, que não consegui ler agora" in caiu["t"] and "Tentar de novo" in caiu["t"], caiu
    # e a que não está mesmo no cadastro segue dizendo
    fora = _tela(ler, _pv(mes=dict(vazio, pot_inversores={})), tmp_path)
    assert "a potência instalada desta usina não está no cadastro" in fora["t"]


def test_a_fonte_que_falha_nao_apaga_a_estacao_nem_os_trackers(tmp_path):
    """Os inversores, os trackers e a estação são três leituras. Quando só a dos inversores falhava, a estação e os trackers que
    já estavam na tela sumiam dela; e, com o quadro do logger do COS no lugar, a ficha dizia "sem estação nesta fonte" e "sem
    trackers na fonte" de uma usina que tem os dois."""
    cos_ou_nada = lambda q: q["gp"]                                        # a irradiação da estação, no cartão da geração
    ler = """const le = () => ({trk: cartao("trk"), etm: cartao("etm"), gp: cartao("gp"), t: texto("corpo")}); let nega; ROTAS["/api/plant/7"] = () => new Promise((ok, no) => { nega = () => no(new Error("a API PV não respondeu em 90 s")); });
      await abre("thopen-pv", "Usina Q"); const antes = le(); nega(); await espera(200); const o = {antes, depois: le(), abas: {}};
      %s
      for (const a of ["trk", "etm"]) { ABA = a; desenhar(); await espera(60); o.abas[a] = texto("corpo"); } return o;"""
    r = _tela(ler % "", _pv(planta=None), tmp_path)
    for q in (r["antes"], r["depois"]):
        assert q["trk"].startswith("Trackers parados0de 2") and "sem estação" not in q["etm"] and "5 kWh/m²" in cos_ou_nada(q), q
    assert "A fonte não respondeu agora" in r["depois"]["t"] and r["antes"]["etm"] == r["depois"]["etm"]
    assert "Não consegui ler esta usina" not in r["abas"]["trk"] and "Não consegui ler esta usina" not in r["abas"]["etm"], r["abas"]
    # e com o logger do COS no lugar dos inversores que não vieram (a tela o chama sozinha, com o COS já lido)
    cos = _tela(ler % """COSI = {l: []}; COS = {l: []}; COSU["thopen-pv|Usina Q"] = 1; invsCos = () => [{ch: "1.1", numInv: 1, nome: "INV 1", kw: 38, ss: []}];
      ABA = "us"; desenhar(); await espera(150); o.cos = le(); o.doCos = !!(D.drill["Usina Q"] || {}).cos;""",
                _pv(planta=None, **{"cos_str": {"ok": True, "lido_em": "14:58", "inversores": _inversores(38)[:1]}}), tmp_path)
    assert cos["doCos"] is True and cos["cos"]["trk"] == r["depois"]["trk"] and cos["cos"]["etm"] == r["depois"]["etm"], cos["cos"]


def test_o_ano_digitado_aos_poucos_nao_pede_mes_nenhum(tmp_path):
    """O campo de data avisa a cada dígito: com o ano ainda em "0002" a tela pedia ao servidor, de uma vez, os 1.488 meses de 1903
    a 2026. E quem digita "15" não perde o campo depois do "1"."""
    r = _tela("""const n = () => PEDIDOS.filter(p => p[1].includes("historico")).length, per = () => GERPR.periodo.de + " a " + GERPR.periodo.ate;
      await abre("thopen-pv", "Usina Q"); ABA = "gp"; GPER = "per"; desenhar(); await espera(120); const n0 = n(), o = {ini: per()};
      const digita = async (k, v) => { const x = acha(`[data-gpd="${k}"]`, "corpo")[0]; evento("keydown", x); x.value = v; evento("change", x); await espera(20); };
      const sai = async k => { evento("focusout", acha(`[data-gpd="${k}"]`, "corpo")[0]); await espera(260); };
      for (const v of ["0002-12-20", "0020-12-20", "0202-12-20"]) await digita("de", v); await digita("ate", "0002-12-20"); await sai("ate"); o.ano = [n() - n0, per()];
      await digita("de", "2026-12-10"); await digita("de", "0002-12-10"); await sai("de"); o.pela_metade = [n() - n0, per()];
      await digita("de", "2026-12-01"); await digita("de", "2026-12-15"); o.no_meio = per(); await espera(1600); o.parou = [n() - n0, per()];
      await digita("ate", "2027-05-05"); await digita("de", "2020-01-01"); await sai("de"); o.longe = [n() - n0, per()];
      const x = acha('[data-gpd="de"]', "corpo")[0], t0 = Date.now(); Date.now = () => t0 + 60000; x.value = "2026-12-20"; evento("change", x); o.calendario = per(); return o;""", _pv(), tmp_path)
    assert r["ano"] == r["pela_metade"] == [0, r["ini"]] and r["no_meio"] == r["ini"], r          # espera quem digita acabar
    assert r["parou"] == r["longe"] == [0, "2026-12-15 a 2026-12-26"] and r["calendario"] == "2026-12-20 a 2026-12-26", r     # no calendário é na hora


def test_a_geracao_do_mes_se_rele_na_volta_da_tela(tmp_path):
    """A geração do mês era lida uma vez por usina aberta: a ficha que ficou aberta da véspera seguia sem o dia que fechou, e na
    virada do mês mostrava o mês passado como o corrente."""
    r = _tela("""const n = () => PEDIDOS.filter(p => p[1].includes("historico")).length, o = {};
      await abre("thopen-pv", "Usina Q"); ABA = "gp"; desenhar(); await espera(80); o.abriu = n();
      await ligar(false); await espera(120); o.volta = n(); const nova = ROTAS["/inversores/historico/"]; nova.dias[0].inv["INV 1"].ger = 310; nova.inversores["INV 1"].pot_kwp = 25;
      D.ger.dia = "2026-12-26"; await ligar(false); await espera(120); o.virou = [n(), texto("corpo").includes("400 kWh")];
      const t0 = Date.now(); Date.now = () => t0 + 40 * 60000; await ligar(false); await espera(120); o.depois = n();
      ROTAS["/inversores/historico/"] = () => { throw new Error("caiu"); }; D.ger.dia = "2026-12-26"; await ligar(false); await espera(150); o.caiu = [n(), texto("corpo").includes("400 kWh")]; return o;""", _pv(), tmp_path)
    assert r == {"abriu": 1, "volta": 1, "virou": [2, True], "depois": 3, "caiu": [4, True]}, r
def test_a_usina_sem_tracker_nao_pergunta_por_eles_a_cada_releitura(tmp_path):
    """A resposta "sem trackers" não muda no dia. Aberta por 2 h, a usina ia 5 vezes à API PV e à reserva dela só para ouvir isso."""
    rot = """const n = () => PEDIDOS.filter(p => p[1].includes("/api/pv/trackers/7")).length, t0 = Date.now(); await abre("thopen-pv", "Usina Q"); const o = [n()];
      for (const min of [6, 12, 40]) { Date.now = () => t0 + min * 60000; redesenhar(); await espera(80); } o.push(n(), PEDIDOS.filter(p => p[1].includes("/api/plant/7")).length); return o;"""
    assert _tela(rot, _pv(trk={"tem_trackers": False}), tmp_path) == [1, 1, 4]
    assert _tela(rot, _pv(), tmp_path)[1] == 4 and _tela(rot, _pv(trk=None), tmp_path)[1] == 4      # com trackers, e com a leitura que falhou, segue lendo


def _cedro(**mais):
    """A Cedro 1 da GreenYellow, que o SCADA da Grid junta com a 2; `rx` é o raio-x e `sc`, a leitura do supervisório."""
    r = {"rx": {"ok": True, "usinas": [{"id": "cedro", "nome": "Cedro 1 e 2", "medidores": 1}]}, "sc": _medidores("14:58", 1234)}
    r.update(mais)
    return dict(_grupo("greenyellow", {"usina": "Cedro 1", "plant_id": "cedro_1"}), **{k: v for k, v in {
        "/api/greenyellow/plant/cedro_1": {"inversores": _inversores(38), "idade_s": 0}, "/api/sala/curva-dia": {"ok": True, "vazia": True, "motivo": "x"},
        "/api/sala/scada/raiox": r["rx"], "/api/sala/scada?": r["sc"]}.items() if v is not None})


def _medidores(quando, kw, duas=True):
    return {"ok": True, "situacao": "tem", "scada": {"id": "cedro", "nome": "Cedro 1 e 2"}, "duas": duas, "quando": quando, "trackers": None, "estacoes": [],
            "medidores": [{"eq": "Medidor 1", "ok": True, "medidas": [{"nome": "Potência ativa", "valor": kw, "unidade": "kW"}]}]}


def test_o_medidor_diz_que_nao_leu_e_se_renova_com_a_usina(tmp_path):
    """Uma falha do SCADA na hora de abrir apagava o bloco sem uma palavra até recarregar a página; e a leitura que dava certo
    era a única do dia. A Cedro 1 e a 2 são uma usina só no SCADA: a lista é das duas, e dizia-se de cada uma."""
    rot = """const t0 = Date.now(), le = () => { const x = acha(".us-md", "corpo").length, b = acha(".d-bl", "corpo").map(e => e.texto).filter(t => /edidor/.test(t)).map(t => t.replace(/\\s+/g, " ")); return b.join(" | "); };
      await abre("greenyellow", "Cedro 1"); await espera(150); const o = [le()]; %s return o;"""
    deu = _tela(rot % """ROTAS["/api/sala/scada?"] = JSON.parse(JSON.stringify(ROTAS["/api/sala/scada?"]).replace("14:58", "15:18").replace("1234", "987"));
      Date.now = () => t0 + 20 * 60000; redesenhar(); await espera(200); o.push(le()); delete ROTAS["/api/sala/scada?"]; Date.now = () => t0 + 40 * 60000; redesenhar(); await espera(200); o.push(le());""", _cedro(), tmp_path)
    assert "lido às 14:58" in deu[0] and "1.234 kW" in deu[0] and 'O SCADA junta duas usinas em "Cedro 1 e 2": a lista é das duas' in deu[0]
    assert "lido às 15:18" in deu[1] and "987 kW" in deu[1] and deu[2] == deu[1]          # a releitura que falha não apaga a de antes
    for falta, diz in (({"sc": None}, "Não consegui ler o medidor"), ({"rx": None}, "Não consegui ver se esta usina tem medidor")):
        r = _tela(rot % """ROTAS["/api/sala/scada/raiox"] = {ok: true, usinas: [{id: "cedro", medidores: 1}]}; ROTAS["/api/sala/scada?"] = %s; clica("[data-denovo2]", 0, "corpo"); await espera(250); o.push(le());"""
                  % json.dumps(_medidores("15:01", 55, False)), _cedro(**falta), tmp_path)
        assert diz in r[0] and "Tentar de novo" in r[0] and "55" in r[1] and "junta duas" not in r[1], r
    assert _tela(rot % "", _cedro(rx={"ok": True, "usinas": [{"id": "cedro", "medidores": 0}]}, sc=None), tmp_path) == [""]        # a que não tem medidor segue sem bloco


def test_a_estacao_calada_nao_diz_o_tempo_de_agora(tmp_path):
    """A Saturnino 1, 27/12/2026, calada desde as 08:14: às 18:45 o cartão ainda dizia "chovendo agora", e o GHI da manhã pintava de
    vermelho a potência zerada do anoitecer, como se a usina estivesse parada com sol."""
    c5 = {"ini": 300, "poa": [None] * 168, "ghi": [None] * 30 + [600 + 8 * k for k in range(9)] + [None] * 129}
    est = dict(_ETM, ipoa_dia=None, ultima_leitura="2026-12-27 08:10", c5=c5, clima={"modulo": 32, "ar": 24, "vento": 1.2, "chove": True, "ts": "2026-12-27 08:14"})
    rot = """await abre("thopen-pv", "Usina Q"); const p = acha('.d-kpi[data-kp="pot"]', "corpo")[0]; return {etm: cartao("etm"), pot: p ? p.classe || p.className || "" : "?", html: acha('.d-kpi', "corpo").map(x => (x.classe || x.className || "") + ":" + x.texto).join("|")};"""
    zero = _curva(*[0] * 12)
    r = _tela(rot, _pv(planta={"inversores": _inversores(0), "idade_s": 0}, curva=zero, etm={"rows": [est]}), tmp_path, agora="2026-12-27T18:45:00")
    assert "chovendo" not in r["etm"] and "32" not in r["etm"] and "24" not in r["etm"], r
    vivo = dict(est, clima=dict(est["clima"], ts="2026-12-27 18:40"))
    assert "chovendo agora" in _tela(rot, _pv(planta={"inversores": _inversores(0), "idade_s": 0}, curva=zero, etm={"rows": [vivo]}), tmp_path, agora="2026-12-27T18:45:00")["etm"]


def test_a_ipixuna_do_para_abre_inteira(tmp_path):
    """Três plantas numa linha só: a ficha lia uma, e a curva da string, a trava e o furto do inversor de outra iam com o número da
    planta errada."""
    iv = lambda n, p, i: dict(_inversores(50)[0], nome=n, id=i, plant_id=p)  # noqa: E731
    rotas = dict(_grupo("2c", {"usina": "Ipixuna do Pará", "plant_id": 18771915}), **{
        "/api/owen/strings/plant/18771915?inteira=1": {"plant_id": 18771915, "plantas": [18771915, 18771929], "inversores": [iv("Inversor 1.1", 18771915, 400840), iv("Inversor 2.1", 18771929, 400882)]},
        "/api/sala/curva-dia": {"ok": True, "vazia": True, "motivo": "x"}, "/api/spv/usina/": {"inversores": []}, "/api/relatorio/potencia-ativa": {"dias": []}, "/api/state/string-trancada": {"ok": True}})
    r = _tela("""await abre("2c", "Ipixuna do Pará"); const o = {pot: cartao("pot")};
      await lerCurva(usinas()[0], "Inversor 2.1", HOJE); ABA = "pot"; PV = "usina"; desenhar(); await espera(60);
      o.curva = PEDIDOS.map(p => p[1]).filter(x => x.includes("/api/spv/usina/")); o.pot2 = PEDIDOS.map(p => p[1]).filter(x => x.includes("potencia-ativa"));
      o.furto = furtoChave(pidInv(usinas()[0], D.drill["Ipixuna do Pará"].inv[1]), 400882, 3); return o;""", rotas, tmp_path)
    assert r["pot"].startswith("Potência agora100") and len(r["curva"]) == 1 and "/api/spv/usina/18771929?" in r["curva"][0], r
    assert r["pot2"] and all("inteira=1" in x for x in r["pot2"]) and r["furto"] == "18771929|400882|3"


def test_a_marca_de_furto_e_a_trava_vao_com_a_planta_do_inversor():
    html = (Path(__file__).resolve().parents[1] / "plataforma" / "templates" / "sala_controle.html").read_text(encoding="utf-8-sig")
    assert "furtoChave(u.pid" not in html and html.count("plant_id: String(pidInv(u, iv))") == 2       # a trava e o furto
def test_pouca_irradiacao_de_manha_cedo_nao_e_defeito_da_estacao(tmp_path):
    """Às 06:30 a irradiação do dia ainda é de 0,04 kWh/m²: não dá PR, e a aba ETM punha a etiqueta âmbar de sensor com defeito."""
    est = dict(_ETM, ipoa_dia=0.04, ipoa_ate="06:30", ultima_leitura="2026-12-27 06:30", c5={"ini": 300, "poa": [None] * 6 + [0, 0, 1, 2, 4, 6, 9, 12, 15, 19, 24, 30, 37] + [None] * 149, "ghi": [None] * 168})
    r = _tela("""await abre("thopen-pv", "Usina Q"); const o = {tile: cartao("etm")}; ABA = "etm"; desenhar(); await espera(60);
      o.etm = GERPR.daEstacao(usinas()[0], D.drill["Usina Q"]); return o;""", _pv(etm={"rows": [est]}, curva={"ok": True, "vazia": True, "motivo": "x"}), tmp_path, agora="2026-12-27T06:30:00")
    assert "ainda é de" not in r["tile"] and "37" in r["tile"], r
    assert "0,04 kWh/m²" in r["etm"] and "até 06:30" in r["etm"] and "não serve" not in r["etm"] and 'class="tag n"' in r["etm"].split("Irradiação de hoje")[1], r
def _ate(bloco, kw=50):
    """A curva de dois inversores a `kw` das 06:00 até o bloco, e a estação lida até ele, com a irradiação da soma."""
    v = [None] * 12 + [kw] * (bloco - 11) + [None] * (167 - bloco)
    p = [None] * 12 + [400 + 3 * k for k in range(bloco - 11)] + [None] * (167 - bloco)
    ate = f"{(300 + bloco * 5) // 60:02d}:{(300 + bloco * 5) % 60:02d}"
    curva = dict(_curva(), lido=ate, inv=[{"id": str(n), "nome": f"INV {n}", "kw": v} for n in (1, 2)])
    return curva, {"rows": [dict(_ETM, ipoa_dia=round(sum(x or 0 for x in p) / 12000, 3), ipoa_ate=ate, ultima_leitura="2026-12-27 " + ate, c5={"ini": 300, "poa": p, "ghi": [None] * 168})]}


def test_a_athon_aberta_por_horas_segue_viva_sem_ler_a_fonte(tmp_path):
    """Aberta às 10:00 e olhada às 13:00, a ficha dizia a geração das 10:00, "sem PR hoje" e "a estação parou de ler às 10:00", com
    a estação viva. A curva e a estação saem do servidor: a energia é a do contador na leitura mais a da curva dali em diante."""
    (c10, e10), (c13, e13) = _ate(59), _ate(95)
    rot = """const t0 = Date.now(), q = k => PEDIDOS.filter(p => p[1].includes(k)).length; await abre(%s, "Usina Q"); const o = {antes: cartao("gp")}; if (NOHOJE) { ABA = "gp"; GP = "pr"; GPER = "hoje"; desenhar(); await espera(80); }
      ROTAS["/api/sala/curva-dia"] = %s; ROTAS[%s] = %s;
      for (let m = 5; m <= 180; m += 5) { Date.now = () => t0 + m * 60000; VOLTA++; redesenhar(); await espera(25); }
      await espera(80); if (NOHOJE) o.hoje = texto("corpo").replace(/\\s+/g, " "); else Object.assign(o, {gp: cartao("gp"), etm: cartao("etm"), pot: cartao("pot")});
      return Object.assign(o, {leu: q(%s), est: q(%s)});"""
    for g, planta, est in (("athon", "/api/sunop/plant/7", "/api/sunop/etm/analise"), ("2c", "/api/owen/strings/plant/7", "/api/owen/etm/analise")):
        rotas = dict(_grupo(g, {"usina": "Usina Q", "plant_id": 7}), **{planta: {"inversores": _inversores(50, eday=200.0), "idade_s": 0}, est: e10, "/api/sala/curva-dia": c10,
                                                                        "/inversores/historico/": _dia(5.0, (100.0, 100.0), 100, 100)})
        r, t = (_tela(("const NOHOJE = %s; " % h) + rot % tuple(json.dumps(x) for x in (g, c13, est, e13, planta, est)), rotas, tmp_path, agora="2026-12-27T10:00:00") for h in ("false", "true"))
        assert r["antes"].startswith("Geração hoje400kWh") and "pela curva" not in r["antes"], r["antes"]
        kwh = 2 * (200 + 50 * 175 / 60)                                                    # das 10:00 às 12:55, a 50 kW
        pr = kwh / (200 * e13["rows"][0]["ipoa_dia"]) * 100
        assert r["gp"].startswith(f"Geração hoje{kwh:.0f}kWh") and f"PR hoje {pr:.1f}%".replace(".", ",") in r["gp"] and "pela curva" in r["gp"], (pr, r)
        assert r["leu"] == 1 and r["est"] > 20 and "a estação" not in r["etm"] and r["pot"].startswith("Potência agora100"), r
        assert t["leu"] == 1 and t["est"] > 20 and "de hoje · até 12:55" in t["hoje"] and f"PR{pr:.1f}%".replace(".", ",") in t["hoje"] and "A leitura dos inversores é das 10:00" in t["hoje"], t


def test_a_geracao_de_leitura_antiga_diz_a_hora(tmp_path):
    """A curva da RenoGrid é a potência CC: não emenda a energia. Três horas depois a ficha ainda dizia "Geração hoje" sem a hora."""
    rotas = dict(_grupo("renogrid", {"usina": "Usina Q", "plant_id": 7}), **{"/api/solaredge/plant/7": {"inversores": _inversores(50, eday=200.0), "idade_s": 0},
                                                                             "/api/sala/curva-dia": dict(_ate(95)[0], grandeza="Potência CC")})
    r = _tela("""const t0 = Date.now(); await abre("renogrid", "Usina Q"); const o = [cartao("gp")]; for (const m of [10, 180]) { Date.now = () => t0 + m * 60000; DPVISTA["us|Usina Q"] = Date.now(); redesenhar(); await espera(60); o.push(cartao("gp")); } return o;""",
              rotas, tmp_path, agora="2026-12-27T10:00:00")
    assert all(x.startswith("Geração hoje400kWh") for x in r) and "até as 10:00" not in r[0] + r[1] and "até as 10:00" in r[2], r


def test_de_madrugada_sem_trackers_nao_vale_para_o_dia(tmp_path):
    """Antes do sol a API PV responde a lista vazia: aberta às 04:30, a usina de 40 trackers dizia "sem trackers na fonte" às 10:00."""
    rot = """const t0 = Date.now(); await abre("thopen-pv", "Usina Q"); const o = [cartao("trk")];
      ROTAS["/api/pv/trackers/7"] = {tem_trackers: true, total: 2, parados: 0, trackers: [{id: 1, atual: 10, alvo: 10, disparidade: 0, status: "normal"}, {id: 2, atual: 10, alvo: 10, disparidade: 0, status: "normal"}]};
      Date.now = () => t0 + 330 * 60000; redesenhar(); await espera(120); o.push(cartao("trk")); return o;"""
    r = _tela(rot, _pv(trk={"tem_trackers": False}), tmp_path, agora="2026-12-27T04:30:00")
    assert "sem trackers" in r[0] and "de 2" in r[1], r


def test_o_medidor_tenta_de_novo_sozinho_depois_da_falha(tmp_path):
    rot = """const t0 = Date.now(), le = () => acha(".d-bl", "corpo").map(e => e.texto).filter(t => /edidor/.test(t)).join(" | ").replace(/\\s+/g, " ");
      await abre("greenyellow", "Cedro 1"); await espera(150); const o = [le()]; ROTAS["/api/sala/scada/raiox"] = {ok: true, usinas: [{id: "cedro", medidores: 1}]}; ROTAS["/api/sala/scada?"] = %s;
      Date.now = () => t0 + 5 * 60000; await ligar(false); await espera(300); o.push(le()); return o;""" % json.dumps(_medidores("15:05", 55, False))
    for falta in ("sc", "rx"):
        r = _tela(rot, _cedro(**{falta: None}), tmp_path)
        assert "Não consegui" in r[0] and "lido às 15:05" in r[1] and "55" in r[1], (falta, r)


def test_a_leitura_com_menos_inversores_que_a_lista_e_dita(tmp_path):
    """A linha "Mandaguaçu" da lista soma 40 inversores, e a planta que ela abre traz 8: a potência de 8 passava pela da usina."""
    rotas = lambda n: dict(_pv(), **_grupo("thopen-pv", {"usina": "Usina Q", "plant_id": 7, "qtd_inversores": n}))  # noqa: E731
    rot = """await abre("thopen-pv", "Usina Q"); return texto("corpo").replace(/\\s+/g, " ");"""
    assert "A leitura traz 2 dos 40 inversores desta usina" in _tela(rot, rotas(40), tmp_path)
    assert "A leitura traz" not in _tela(rot, rotas(2), tmp_path)
    # a linha da usina física que a lista repete ao lado das partes (a Lyon, 31 inversores em cinco plantas): diz onde está o resto
    p = lambda n, i: {"nome": n, "plant_id": i, "qtd_inversores": 2, "status": "ok"}  # noqa: E731
    r = _tela(rot, dict(_pv(), **_grupo("thopen-pv", {"usina": "Usina Q", "plant_id": 8, "partes": [p("Parte 1", 7), p("Parte 2", 8)]}, {"usina": "Usina Q", "plant_id": 7, "qtd_inversores": 4})), tmp_path)
    assert "A leitura traz 2 dos 4 inversores" in r and "Cada parte tem a sua linha na lista: Parte 1 e Parte 2." in r, r


_GP = """const vai = async (gp, per) => { ABA = "gp"; GP = gp; GPER = per; desenhar(); await espera(150); return texto("corpo"); };"""


def test_pr_impossivel_nao_sai_como_bom(tmp_path):
    """Paranavaí, dezembro de 2026: "PR do mês 288,2% · meta 84,4%" em verde. Acima de 130% a casa já lê como irradiação abaixo da
    real (a régua do sensor); a ficha pintava de bom. Vale para o mês, o dia e o cabeçalho."""
    r = _tela(_GP + """await abre("thopen-pv", "Usina Q"); await espera(100); return {cab: ELS.recorte.innerHTML, us: cartao("gp"), mes: await vai("pr", "mes"), hoje: await vai("pr", "hoje")};""",
              _pv(mes=dict(_dia(1.0, (25.0, 25.0), 100, 90), da_usina={"ger": 190, "dias": 1, "pr": 3.8}), etm={"rows": [dict(_ETM, ipoa_dia=2.0)]}), tmp_path)
    assert "PR do mês" in r["cab"] and "380" in r["cab"] and "tag o" not in r["cab"] and "<b>380" not in r["cab"], r["cab"]
    assert "PR—" in r["mes"] and "380%" in r["mes"] and "irradiação" in r["mes"] and "abaixo da real" in r["mes"], r["mes"]
    assert "PR hoje 200" not in r["us"] and "sem PR hoje" in r["us"] and "PR—" in r["hoje"] and "200%" in r["hoje"] and "abaixo da real" in r["hoje"], r
    bom = _tela(_GP + """await abre("thopen-pv", "Usina Q"); return await vai("pr", "mes");""", _pv(), tmp_path)
    assert "PR76%" in bom and "abaixo da real" not in bom, bom


def test_o_contador_de_ontem_nao_entra_na_geracao_de_hoje(tmp_path):
    """A SunOp manda o último valor do contador, de qualquer dia: o inversor calado desde a véspera entrava com a energia de ontem."""
    ivs = _inversores(38, ultima_leitura="2026-12-27 14:50:00")
    ivs[1].update(ultima_leitura="2026-12-26 15:00:00", eday=377.0, falha_comunicacao=True, active_power=None)
    r = _tela(_GP + """await abre("thopen-pv", "Usina Q"); return {us: cartao("gp"), hoje: await vai("ger", "hoje")};""", _pv(planta={"inversores": ivs, "idade_s": 0}), tmp_path)
    assert r["us"].startswith("Geração hoje100kWh") and "377" not in r["hoje"] and "477" not in r["hoje"], r


def test_o_hoje_da_geracao_se_rele_e_diz_a_hora(tmp_path):
    """Aberto das 12:00 às 15:00, o Hoje seguia com a geração do meio-dia, sem a hora: só a aba Usina se relia."""
    rot = _GP + """const t0 = Date.now(), q = () => PEDIDOS.filter(p => p[1].includes(%s)).length; await abre(%s, "Usina Q"); const o = {antes: await vai("ger", "hoje")}, n0 = q();
      ROTAS[%s] = {inversores: ROTAS[%s].inversores.map(i => ({...i, eday: 160})), idade_s: 0};
      for (let m = 5; m <= 60; m += 5) { Date.now = () => t0 + m * 60000; redesenhar(); await espera(40); } await espera(80); o.leu = q() - n0; o.depois = texto("corpo"); return o;"""
    vazia = {"/api/sala/curva-dia": {"ok": True, "vazia": True, "motivo": "x"}, "/inversores/historico/": _dia(5.0, (25.0, 25.0), 100, 90)}
    um = lambda g, rota: _tela(rot % tuple(json.dumps(x) for x in (rota, g, rota, rota)), dict(_grupo(g, {"usina": "Usina Q", "plant_id": 7}), **{rota: {"inversores": _inversores(38), "idade_s": 0}}, **vazia), tmp_path)  # noqa: E731
    r = um("thopen-pv", "/api/plant/7")
    assert "de hoje · até 15:00" in r["antes"] and "200 kWh" in r["antes"] and r["leu"] == 12 and "320 kWh" in r["depois"] and "até 16:00" in r["depois"], r
    r = um("athon", "/api/sunop/plant/7")                                      # a SunOp, só ao abrir a aba: aberta, a hora é a da leitura
    assert r["leu"] == 0 and "até 15:00" in r["depois"], r


def test_o_mes_com_dias_faltando_diz_quais(tmp_path):
    """Corrego do Sapucaia, dezembro de 2026, sem 12 a 15/12: "Geração de dezembro · 01 a 26/12 · 331,7 MWh", como se fosse o mês."""
    um = _dia(5.0, (25.0, 25.0), 100, 90)
    dias = [dict(um["dias"][0], data=f"2026-12-{d:02d}") for d in range(1, 27) if d not in (12, 13, 14, 15, 20)]
    ler = _GP + """await abre("thopen-pv", "Usina Q"); return await vai("ger", "mes");"""
    r = _tela(ler, _pv(mes=dict(um, dias=dias, n_dias=len(dias))), tmp_path)
    assert "Faltam 5 dias na base (12 a 15/12 e 20/12)" in r, r
    nulo = dict(um, dias=dias[:11] + [{"data": "2026-12-12", "ipoa": 5.0, "inv": {}}] + dias[11:], n_dias=22)       # o dia que veio sem geração também falta
    assert "Faltam 5 dias" in _tela(ler, _pv(mes=nulo), tmp_path) and "Falta" not in _tela(ler, _pv(), tmp_path)


def test_com_a_fonte_fora_o_hoje_usa_a_curva_como_a_aba_usina(tmp_path):
    """A aba Usina dizia 1.080 kWh pela curva, e o Hoje da mesma usina, "a fonte não respondeu agora: sem a geração de hoje"."""
    ler = _GP + """await abre("thopen-pv", "Usina Q"); await espera(300); const o = {us: cartao("gp"), hoje: await vai("ger", "hoje")}; o.n = PEDIDOS.length; await espera(300); o.n2 = PEDIDOS.length; return o;"""
    curva, est = _ate(118)
    r = _tela(ler, _pv(planta=None, curva=curva, etm=est), tmp_path)
    assert "pela curva" in r["us"] and r["us"].split("kWh")[0].replace("Geração hoje", "") in r["hoje"] and "não respondeu agora: sem a geração" not in r["hoje"], r
    assert r["n2"] == r["n"], "o Hoje sem a leitura da usina pedia sem parar"
    vazio = _tela(ler, _pv(planta=None), tmp_path)                                     # sem curva que sirva, aí sim: não há de onde tirar
    assert "não respondeu agora" in vazio["hoje"], vazio
    assert "Lendo a geração" not in _tela(ler, _pv(planta={"inversores": [], "idade_s": 0}, curva=curva, etm=est), tmp_path)["hoje"]


def test_quem_calou_no_meio_do_dia_sai_do_pr_e_diz_desde_quando(tmp_path):
    """Um de quatro inversores iguais, mudo desde as 11:00: a usina saía com PR 68,3% em vez de 80%, e ele, com −58,3% em vermelho,
    como quem rende mal."""
    um = _inversores(38, ultima_leitura="2026-12-27 14:50:00", eday=100.0)[0]
    ivs = [dict(um, nome=f"INV {n}", id=n) for n in (1, 2, 3, 4)]; ivs[3].update(ultima_leitura="2026-12-27 11:00:00", eday=40.0, falha_comunicacao=True)
    mes = _dia(5.0, (25.0,) * 4, 100, 90, 95, 97)
    r = _tela(_GP + """await abre("thopen-pv", "Usina Q"); return {us: cartao("gp"), hoje: await vai("pr", "hoje"), linhas: acha("[data-gi]", "corpo").map(x => x.texto.replace(/\\s+/g, " "))};""",
              _pv(planta={"inversores": ivs, "idade_s": 0}, mes=mes), tmp_path)
    assert r["us"].startswith("Geração hoje340kWhPR hoje 80%") and "PR80%" in r["hoje"], r
    assert "sem leitura desde 11:00" in r["linhas"][3] and "−" not in r["linhas"][3] and "-" not in r["linhas"][3].replace("—", ""), r["linhas"]
    # de noite todos param de responder, uns minutos antes dos outros: ninguém sai da conta
    ivs[3].update(ultima_leitura="2026-12-27 14:10:00", eday=99.0)
    ler = _GP + """await abre("thopen-pv", "Usina Q"); return await vai("pr", "hoje");"""
    assert "sem leitura desde" not in _tela(ler, _pv(planta={"inversores": ivs, "idade_s": 0}, mes=mes), tmp_path)
    # a Sol Maior GD III, 27/12/2026: seis dos oito acabaram o dia às 18:50 e o último às 19:55. Seis saíam do PR às 21:00
    def noite(*hs):
        l = [dict(i, ultima_leitura=f"2026-12-27 {h}:00", active_power=0, desligado=True) for i, h in zip(ivs, hs)]
        return _tela(ler, _pv(planta={"inversores": l, "idade_s": 0}, mes=mes, curva={"ok": True, "vazia": True, "motivo": "x"}), tmp_path, agora="2026-12-27T21:00:00")
    assert "sem leitura desde" not in noite("18:50", "18:50", "18:11", "19:55")
    assert noite("18:50", "18:50", "11:00", "19:55").count("sem leitura desde 11:00") == 1


def test_a_fonte_que_falhou_e_tentada_de_novo_com_a_ficha_aberta(tmp_path):
    """A API PV falhou às 09:00 e voltou às 09:20; ao meio-dia a tela ainda dizia "A fonte não respondeu agora"."""
    rot = """const t0 = Date.now(), q = () => PEDIDOS.filter(p => p[1].includes(%s)).length; await abre(%s, "Usina Q"); await espera(1900); redesenhar(); await espera(60); const o = {n: [q()], antes: texto("corpo").includes("não respondeu agora")};
      ROTAS[%s] = {inversores: %s, idade_s: 0}; Date.now = () => t0 + 5 * 60000; redesenhar(); await espera(150); o.n.push(q()); o.pot = cartao("pot"); return o;"""
    um = lambda g, rota: _tela(rot % (json.dumps(rota), json.dumps(g), json.dumps(rota), json.dumps(_inversores(38))), dict(_grupo(g, {"usina": "Usina Q", "plant_id": 7}), **{"/api/sala/curva-dia": {"ok": True, "vazia": True, "motivo": "x"}}), tmp_path)  # noqa: E731
    r = um("thopen-pv", "/api/plant/7")
    assert r["antes"] and r["n"] == [1, 2] and r["pot"].startswith("Potência agora76"), r
    r = um("athon", "/api/sunop/plant/7")
    assert r["antes"] and r["n"][1] == r["n"][0], r                            # a que tem cota espera o clique


def test_de_noite_o_agora_nao_e_o_do_fim_da_tarde(tmp_path):
    """Cidade Gaúcha, 27/12/2026, 20:35: "Irradiância agora 23 W/m²" ao lado de "Potência agora 0 kW". A janela do dia fecha às 19:00
    com 58 das 142 estações ainda lendo sol."""
    poa = [None] * 12 + [300 + k for k in range(150)] + [40, 30, 28, 26, 24, 23]
    ver = """await abre("thopen-pv", "Usina Q"); return [cartao("etm"), cartao("pot")];"""
    est = lambda p: {"rows": [dict(_ETM, ipoa_ate="19:00", ultima_leitura="2026-12-27 20:30", c5={"ini": 300, "poa": p, "ghi": [None] * 168})]}  # noqa: E731
    curva = _curva(); curva["inv"] = [dict(i, kw=[None] * 12 + [50] * 156) for i in curva["inv"]]
    r = _tela(ver, _pv(planta=None, curva=curva, etm=est(poa)), tmp_path, agora="2026-12-27T20:35:00")
    assert r[0].startswith("Irradiância agora—") and "última leitura às 18:55" in r[0] and r[1].startswith("Potência agora—"), r
    zero = _tela(ver, _pv(curva=curva, planta={"inversores": _inversores(0), "idade_s": 0}, etm=est(poa[:-3] + [0, 0, 0])), tmp_path, agora="2026-12-27T20:35:00")
    assert zero[0].startswith("Irradiância agora0W/m²") and zero[1].startswith("Potência agora0"), zero
    assert _tela(ver, _pv(planta=None, curva=curva, etm=est(poa)), tmp_path, agora="2026-12-27T18:58:00")[0].startswith("Irradiância agora23")


def test_o_hoje_ao_amanhecer_nao_compara(tmp_path):
    """Rio do Peixe I e II, 06:30: 9 de 19 inversores em vermelho no Hoje, e nenhum na aba Usina, que só compara com 0,5 kWh/kWp."""
    ivs = [dict(_inversores(5)[0], nome=f"INV {n}", id=n, eday=e) for n, e in ((1, 8.0), (2, 8.0), (3, 5.0))]
    cor = """await abre("thopen-pv", "Usina Q"); await vai("ger", "hoje"); return ELS.corpo.innerHTML.includes("--critico)\\">-") || acha("[data-gi]", "corpo").map(x => x.texto).join("|");"""
    r = _tela(_GP + cor, _pv(planta={"inversores": ivs, "idade_s": 0}, mes=_dia(5.0, (100.0,) * 3, 100, 90, 95)), tmp_path)
    assert isinstance(r, str) and all(x.endswith("%—") for x in r.split("|")), r
    alto = [dict(i, eday=i["eday"] * 40) for i in ivs]
    assert "37" in str(_tela(_GP + """await abre("thopen-pv", "Usina Q"); await vai("ger", "hoje"); return acha("[data-gi]", "corpo").map(x => x.texto).join("|");""",
                             _pv(planta={"inversores": alto, "idade_s": 0}, mes=_dia(5.0, (100.0,) * 3, 100, 90, 95)), tmp_path))


def test_no_periodo_de_outro_mes_o_detalhe_nao_troca_de_dias(tmp_path):
    """Período de 20 a 25/11, clique no INV 1: abria "O que aconteceu com o INV 1 · 20/12 a 26/12"."""
    nov = dict(_dia(5.0, (25.0, 25.0), 100, 90)); nov["dias"] = [dict(nov["dias"][0], data=f"2026-11-{d}") for d in range(20, 26)]
    rotas = dict(_pv(), **{"/inversores/historico/7?usina=Usina%20Q&mes=2026-11": nov})
    r = _tela("""await abre("thopen-pv", "Usina Q"); ABA = "gp"; GPER = "per"; GERPR.periodo.de = "2026-11-20"; GERPR.periodo.ate = "2026-11-25"; desenhar(); await espera(150); GI = "INV 1"; redesenhar(); await espera(60); const o = [texto("corpo")];
      GPER = "hoje"; redesenhar(); await espera(60); o.push(texto("corpo")); return o;""", rotas, tmp_path)
    assert "20 a 25/11" in r[0] and "O que aconteceu com" not in r[0] and "só existe para o mês atual" in r[0], r[0]
    assert "O que aconteceu com" in r[1]


def test_a_unidade_da_bateria_nao_vira_codigo(tmp_path):
    trk = {"tem_trackers": True, "total": 2, "parados": 0, "bateria": {"min": 40, "unidade": "<u>V</u>", "min_id": "1"}, "trackers": [{"id": 1, "atual": 10, "alvo": 10, "disparidade": 0, "status": "normal"}]}
    r = _tela("""await abre("thopen-pv", "Usina Q"); return ELS.corpo.innerHTML.includes("<u>V</u>") + "|" + cartao("trk");""", _pv(trk=trk), tmp_path)
    assert r.startswith("false|") and "bateria mínima 40" in r, r
def test_voltar_a_uma_usina_ja_lida_traz_o_mes_dela(tmp_path):
    """Barretos 1, Barretos 2, Barretos 1 de novo: os inversores já estavam na tela, o mês era o da outra, e ninguém pedia o dela. O
    cabeçalho ficava sem o PR do mês e a lista, sem kWh/kWp, até recarregar a página."""
    mes = dict(_dia(5.0, (25.0, 25.0), 100, 90), da_usina={"ger": 190, "dias": 1, "pr": 0.76})
    rotas = dict(_pv(mes=mes), **_grupo("thopen-pv", {"usina": "Usina Q", "plant_id": 7}, {"usina": "Usina R", "plant_id": 9}),
                 **{"/api/plant/9": {"inversores": _inversores(38), "idade_s": 0}})
    r = _tela("""const n = () => PEDIDOS.filter(p => p[1].includes("/inversores/historico/7")).length, o = [], tem = () => ELS.recorte.innerHTML.includes("PR do mês");
      for (const u of ["Usina Q", "Usina R", "Usina Q"]) { await abre("thopen-pv", u); await espera(120); o.push([tem(), D.ger.usina, n()]); }
      const h = ROTAS["/inversores/historico/"]; delete ROTAS["/inversores/historico/"]; await abre("thopen-pv", "Usina R"); await espera(120); o.push([tem(), D.ger.usina, n()]);
      ROTAS["/inversores/historico/"] = h; await abre("thopen-pv", "Usina Q"); await espera(120); await abre("thopen-pv", "Usina R"); await espera(120); o.push([tem(), D.ger.usina, n()]); return o;""", rotas, tmp_path)
    assert r[0] == [True, "Usina Q", 1] and r[1] == [True, "Usina R", 1] and r[2] == [True, "Usina Q", 2], r
    assert not r[3][0] and r[4] == [True, "Usina R", 2], r                      # o mês que falhou se pede de novo ao voltar
def test_na_usina_dividida_o_mural_diz_primeiro_o_que_caiu(tmp_path):
    """Santo Antônio da Platina 1, 20/12/2026: "Santo Antonio do Pla… · Desligamento", com o nome da usina física cortado e sem dizer
    o que caiu. O equipamento vem primeiro; a queda da física diz que foi nas partes todas, e a do que não é desta parte, de onde é."""
    p = lambda n, i: {"nome": n, "plant_id": i, "qtd_inversores": 2, "status": "ok"}  # noqa: E731
    q = lambda eq, h, que="usina": {"eq": eq, "oque": "Desligamento de " + que, "ini": f"2026-12-20 {h}", "fim": "2026-12-20 11:20", "aberta": False, "os": 22832, "kwh": 100.0}  # noqa: E731
    cos = {"pronto": True, "mes": "2026-12", "ate": "2026-12-26", "usina": "Usina Q", "desligamentos": [q("Usina inteira", "09:15"), q("INV 1", "08:15", "inversor"), q("Inversor 2.7", "07:15", "inversor"), q("Cabine 2", "06:15", "cabine")]}
    rotas = dict(_pv(cos=cos), **_grupo("thopen-pv", {"usina": "Usina Q", "plant_id": 7, "partes": [p("Parte 1", 7), p("Parte 2", 8)]}))
    r = _tela("""await abre("thopen-pv", "Parte 1"); return acha(".us-oc", "corpo").map(x => x.texto.replace(/\\s+/g, " ").trim());""", rotas, tmp_path)
    r = [x.split("OS 22832")[0] for x in r if "20/12" in x]
    assert r == ["20/1209:15Usina inteiraDesligamento nas 2 partes · voltou 11:20", "20/1208:15INV 1Desligamento de inversor · voltou 11:20",
                 "20/1207:15Inversor 2.7Desligamento de inversor, em Usina Q · voltou 11:20", "20/1206:15Cabine 2Desligamento de cabine, em Usina Q · voltou 11:20"], r
def test_o_hoje_da_athon_nao_gasta_a_sunop_a_cada_troca_de_aba(tmp_path):
    """A curva e a estação que o servidor guarda já trazem a energia e o PR até agora: o passeio pelas abas em 2 h 30 ia de 1 para
    4 leituras na fonte paga."""
    (c10, e10), (c12, e12) = _ate(59), _ate(89)
    rot = """const t0 = Date.now(), q = () => PEDIDOS.filter(p => p[1].includes("/api/sunop/plant/7")).length; await abre("athon", "Usina Q"); ROTAS["/api/sala/curva-dia"] = %s; ROTAS["/api/sunop/etm/analise"] = %s;
      for (const m of [40, 80, 120, 150]) { Date.now = () => t0 + m * 60000; ABA = "etm"; desenhar(); await espera(60); ABA = "gp"; GP = "pr"; GPER = "hoje"; desenhar(); await espera(150); }
      return {n: q(), t: texto("corpo")};""" % (json.dumps(c12), json.dumps(e12))
    r = _tela(rot, dict(_grupo("athon", {"usina": "Usina Q", "plant_id": 7}), **{"/api/sunop/plant/7": {"inversores": _inversores(50, eday=200.0), "idade_s": 0}, "/api/sunop/etm/analise": e10,
                                                                                 "/api/sala/curva-dia": c10, "/inversores/historico/": _dia(5.0, (100.0, 100.0), 100, 100)}), tmp_path, agora="2026-12-27T10:00:00")
    assert r["n"] == 1 and "de hoje · até 12:25" in r["t"] and "A leitura dos inversores é das 10:00" in r["t"], r


def test_o_inversor_em_zero_que_se_cala_segue_na_conta(tmp_path):
    """Junco 1, 27/12/2026: cinco dos dez em 0 kW o dia todo e sem leitura das 10:50 às 12:30. Ao meio-dia eles saíam da conta, a
    usina saltava de 1,23 para 2,45 kWh/kWp e os cinco perdiam o −100% em vermelho."""
    bom = _inversores(38, ultima_leitura="2026-12-27 12:00:00", eday=50.0)[0]
    zero = dict(bom, active_power=0, eday=0.0, desligado=True, ultima_leitura="2026-12-27 10:50:00", falha_comunicacao=True)
    ivs = [dict(bom if n < 4 else zero, nome=f"INV {n}", id=n) for n in range(1, 6)]
    r = _tela(_GP + """await abre("thopen-pv", "Usina Q"); return {us: cartao("gp"), t: await vai("pr", "hoje"), linhas: acha("[data-gi]", "corpo").map(x => x.texto.replace(/\\s+/g, " "))};""",
              _pv(planta={"inversores": ivs, "idade_s": 0}, mes=_dia(5.0, (25.0,) * 5, 100, 90, 95, 97, 98), curva={"ok": True, "vazia": True, "motivo": "x"}), tmp_path, agora="2026-12-27T12:00:00")
    assert "sem leitura desde" not in r["t"] and all("100,0%" in x for x in r["linhas"][3:]), r
    assert "1,2 kWh/kWp" in r["t"], r                                          # 150 kWh em 125 kWp, e não 150 em 75


def test_a_api_pv_que_volta_toma_o_lugar_do_quadro_do_cos(tmp_path):
    """Com o logger do COS no lugar da API PV que falhou (118 das 149 usinas dela têm logger), a tela parava: 1 pedido em 3 h, o
    quadro das 09:00 e "a estação parou de ler às 09:00". Agora os dois se renovam, o motivo segue dito e a API PV volta sozinha."""
    rot = """const t0 = Date.now(), q = k => PEDIDOS.filter(p => p[1].includes(k)).length, le = () => [q("/api/plant/7"), q("/api/sala/cos/strings"), q("/api/etm/analise")];
      lerCosInv = async () => {}; await abre("thopen-pv", "Usina Q"); await espera(1900);
      COSI = {l: []}; COS = {l: []}; COSU["thopen-pv|Usina Q"] = 1; invsCos = () => [{ch: "1.1", numInv: 1, nome: "INV 1", kw: 38, ss: []}]; ABA = "us"; desenhar(); await espera(150);
      const o = {cos: [!!(D.drill["Usina Q"] || {}).cos], n: [le()]};
      for (const m of [5, 10, 15]) { Date.now = () => t0 + m * 60000; redesenhar(); await espera(150); } o.n.push(le()); o.cos.push(!!D.drill["Usina Q"].cos); o.motivo = !!FALHOU["Usina Q"];
      ROTAS["/api/plant/7"] = {inversores: %s, idade_s: 0}; Date.now = () => t0 + 20 * 60000; redesenhar(); await espera(250); o.cos.push(!!D.drill["Usina Q"].cos); o.pot = cartao("pot"); o.falhou = !!FALHOU["Usina Q"];
      return o;""" % json.dumps(_inversores(38))
    curva, est = _ate(118)
    r = _tela(rot, _pv(planta=None, curva=curva, etm=est, cos_str={"ok": True, "lido_em": "14:58", "inversores": _inversores(38)[:1]}), tmp_path)
    assert r["cos"] == [True, True, False] and r["motivo"] is True and r["falhou"] is False and r["pot"].startswith("Potência agora76"), r
    assert all(b - a >= 3 for a, b in zip(r["n"][0][:2], r["n"][1][:2])), r           # a fonte e o quadro do COS, a cada 5 min
    # a usina que a API PV deixou de listar é do logger: ninguém pergunta por ela à fonte
    rotas = dict(_pv(planta=None, curva=curva, etm=est, cos_str={"ok": True, "lido_em": "14:58", "inversores": _inversores(38)[:1]}), **_grupo("thopen-pv", {"usina": "Usina Q", "plant_id": 7, "fora_da_fonte": True}))
    fora = _tela(rot, rotas, tmp_path)
    assert fora["cos"][:2] == [True, True] and fora["n"][1][0] == fora["n"][0][0], fora
def test_a_irradiacao_do_pr_de_hoje_para_na_hora_da_energia():
    """A estação é relida a cada volta de 5 min e os inversores podem ter ficado para trás: a energia das 12:00 sobre o sol das 14:55
    dava 58% do PR de verdade. Sem a curva de 5 min, ou sem a hora da energia, vale a do dia."""
    r = _node("""const poa = Array(168).fill(N); for (let k = 36; k < 120; k++) poa[k] = 600; const e = {ipoa: 4.2, ipoaAte: "14:55", c5: {ini: 300, poa}};
      console.log(JSON.stringify([ipoaAte(e, 895), ipoaAte(e, 720), ipoaAte(e, null), ipoaAte({ipoa: 4.2, ipoaAte: "14:55"}, 720), ipoaAte(null, 720), ipoaAte({ipoa: null}, 720)]));""")
    assert r[0] == r[2] == r[3] == {"ipoa": 4.2, "ipoaAte": "14:55"} and r[4] == r[5] == {"ipoa": None, "ipoaAte": ""}
    assert abs(r[1]["ipoa"] - 2.45) < 1e-9 and r[1]["ipoaAte"] == "12:00"               # 35 blocos de 5 min a 600 W/m² saem


def test_a_estacao_que_segue_com_os_inversores_parados_nao_derruba_o_pr(tmp_path):
    """Os inversores leram pela última vez às 12:00 e a estação segue: o PR é o das 12:00 nas três contas (a aba Usina, a Geração
    e PR e o Excel dela), e a tela diz até que hora foi."""
    ivs = _inversores(38, ultima_leitura="2026-12-27 12:00:00", eday=50.0)
    sol = lambda b: _ate(b)[1]["rows"][0]["ipoa_dia"]  # noqa: E731
    r = _tela(_GP + """await abre("thopen-pv", "Usina Q"); const o = {gp: cartao("gp"), dica: acha('.d-kpi[data-kpi="gp"]', "corpo")[0].getAttribute("title")}; o.t = await vai("pr", "hoje"); o.x = GERPR.excel(usinas()[0]).abas[0].linhas.map(l => l[4]); return o;""",
              _pv(planta={"inversores": ivs, "idade_s": 0}, curva={"ok": True, "vazia": True, "motivo": "x"}, etm=_ate(118)[1]), tmp_path)
    pr = 100 / (50 * sol(84)) * 100
    diz = f"{pr:.1f}%".replace(".", ",")
    assert f"PR hoje {diz}" in r["gp"] and "até 12:00" in r["dica"] and f"PR{diz}" in r["t"] and "kWh/m² até 12:00" in r["t"], (pr, 100 / (50 * sol(118)) * 100, r)
    assert all(abs(v - pr) < .06 for v in r["x"]), r


def test_a_estacao_da_lista_nao_faz_pr_sem_a_curva_conferida(tmp_path):
    """A linha da lista (a visão geral) não traz a curva de 5 min: o sensor travado passaria. A ficha mostra a irradiância dela na hora e
    segura o PR até a leitura da própria usina, que é a que confere o sensor; se ela falha, diz isso."""
    lista = dict(_ETM, spark={"labels": ["14:45", "14:50"], "poa": [610, 620], "ghi": [600, 605]})
    rot = _GP + """ETMS.pv = {volta: 0, foi: true, rows: [%s]}; const fecho = {}; ROTAS["/api/etm/analise"] = () => new Promise((s, n) => { fecho.sim = s; fecho.nao = n; });
      await abre("thopen-pv", "Usina Q"); const o = {gp: cartao("gp"), etm: cartao("etm")}; o.lendo = await vai("pr", "hoje"); %s; await espera(120); o.depois = await vai("pr", "hoje"); ABA = "us"; desenhar(); o.gp2 = cartao("gp"); return o;"""
    boa, ruim = (_tela(rot % (json.dumps(lista), x), _pv(), tmp_path) for x in ("fecho.sim(%s)" % json.dumps({"rows": [_ETM]}), 'fecho.nao(new Error("rede"))'))
    for r in (boa, ruim):
        assert "PR hoje" not in r["gp"] and "620" in r["etm"] and "Lendo a estação da usina" in r["lendo"], r
    assert "PR hoje" in boa["gp2"] and "Lendo a estação" not in boa["depois"], boa
    assert "sem PR hoje" in ruim["gp2"] and "Não consegui ler a estação agora: rede" in ruim["depois"], ruim
def test_a_estacao_que_a_fonte_nao_respondeu_nao_e_usina_sem_estacao(tmp_path):
    """27/12/2026, 21:36: a API PV não respondeu à estação da Canarana 2 e a ficha dizia "a estação não mandou irradiância hoje"."""
    falhou = dict(_ETM, falhou=True, sem_dados=True, ultima_leitura=None, ipoa_dia=None, ipoa_ate=None)
    r = _tela(_GP + """await abre("thopen-pv", "Usina Q"); const o = {etm: cartao("etm"), us: texto("corpo")}; o.pr = await vai("pr", "hoje"); ABA = "etm"; desenhar(); o.aba = texto("corpo"); return o;""", _pv(etm={"rows": [falhou]}), tmp_path)
    assert "a leitura falhou" in r["etm"] and "não mandou irradiância" not in r["us"] and "Não consegui ler a estação agora: a fonte não respondeu" in r["us"], r
    assert "Não consegui ler a estação agora: a fonte não respondeu" in r["pr"] and "Não consegui ler a estação desta usina. a fonte não respondeu" in r["aba"], r
