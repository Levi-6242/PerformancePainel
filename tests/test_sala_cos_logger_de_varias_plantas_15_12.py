# -*- coding: utf-8 -*-
"""O logger do COS que serve VÁRIAS plantas casa com cada uma delas (15/12/2026).

Levi, 15/12/2026, das 17 plantas que a API PV deixou de listar em 11/12: "essas usinas aí não tem no monitoramento do
COS, para a gente estar olhando pelo menos os inversores, as strings". Têm: Cipó Guaçu 1 a 3, Alvares Machado e Santo
Anastácio com inversores e strings; a Segredo em dois loggers, "Segredo 1.1 e 1.2" (16 inversores) e "Segredo 1.3, 1.4 e
1.5" (24), só com a potência dos inversores. A Sala casa o logger com a usina pelo nome, e "Segredo 1.1 e 1.2" não casava
com a Segredo 1.1 nem com a 1.2: a regra do "X 1 e 2" só entendia número inteiro e dois nomes. As funções REAIS da tela
(`nomesDoCos`, `trDoCos`, `calcDvg`) rodam no node.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

TPL = (Path(__file__).resolve().parent.parent / "plataforma" / "templates" / "sala_controle.html").read_text(encoding="utf-8")
NODE = shutil.which("node")
TR = [{"u": f"Segredo 1.{n}", "fis": "Segredo", "g": "thopen-pv", "st": "sem_comm", "inv": 8} for n in range(1, 6)] + [
    {"u": "Coração 1", "fis": "Coração 1", "g": "thopen-pv", "st": "ok", "inv": 4},
    {"u": "Coração 2", "fis": "Coração 2", "g": "thopen-pv", "st": "ok", "inv": 4},
    {"u": "Cipó-Guaçu 2", "fis": "Cipó-Guaçu", "g": "thopen-pv", "st": "sem_comm", "inv": 4},
    {"u": "Altair 1", "fis": "Altair", "g": "thopen-pv", "st": "ok", "inv": 5},
    {"u": "Tucano 1", "g": "thopen-pv", "st": "ok", "inv": 4}, {"u": "Tucano 2", "g": "thopen-pv", "st": "ok", "inv": 4}]


def _trecho(rx):
    m = re.search(rx, TPL, re.S | re.M)
    assert m, f"sumiu da Sala: {rx}"
    return m.group(0)


def _roda(js):
    if not NODE:
        pytest.skip("node não instalado")
    fonte = "\n".join([
        "let D = {grupos: [{id: 'thopen-pv', usinas: %s}]};" % json.dumps(TR),
        "const todas = () => D.grupos.flatMap(g => g.usinas.map(u => ({...u, g: g.id}))), doScadaGrid = u => false;",
        _trecho(r"^const normN = .*?;\n"), _trecho(r"^const COS_APELIDO = .*?;\n"), _trecho(r"^let COS_PLANTAS = .*?;\n"), _trecho(r"^const numDe = .*?; \};\n"),
        _trecho(r"^const porCodigo = .*?; \};\n"), _trecho(r"^const nomesDoCos = .*?; \};\n"),
        _trecho(r"^const trDoCos = .*?: \[\]; \};\n"), js])
    p = subprocess.run([NODE, "-e", fonte], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def test_o_logger_de_duas_ou_tres_plantas_casa_com_cada_uma():
    r = _roda("""const de = n => trDoCos({nome: n, codigo: "X"}).map(u => u.u);
        console.log(JSON.stringify({a: de("Segredo 1.1 e 1.2"), b: de("Segredo 1.3, 1.4 e 1.5"), c: de("Coração 1 e 2"),
                                    d: de("Cipó Guaçu 2"), e: de("Altair 1"), f: de("Segredo 2.1 e 2.2")}));""")
    assert r["a"] == ["Segredo 1.1", "Segredo 1.2"]
    assert r["b"] == ["Segredo 1.3", "Segredo 1.4", "Segredo 1.5"]
    assert r["c"] == ["Coração 1", "Coração 2"]                     # a regra de antes segue
    assert r["d"] == ["Cipó-Guaçu 2"] and r["e"] == ["Altair 1"]     # o nome inteiro segue valendo sozinho
    assert r["f"] == []                                              # planta que não existe não casa com as outras


def test_o_logger_dividido_entre_plantas_nao_acusa_a_quantidade_de_inversores():
    cos = [{"fonte": "SCADA Grid", "nome": "Segredo 1.1 e 1.2", "codigo": "THPN-SGD100", "grupo": "gerando",
            "inversores_total": 16, "minutos_atras": 0},
           {"fonte": "SCADA Grid", "nome": "Cipó Guaçu 2", "codigo": "THOPEN-CGU100", "grupo": "gerando",
            "inversores_total": 5, "minutos_atras": 0}]
    i = TPL.index("\nlet DVG = {}") + 1
    r = _roda("let COS = {usinas: %s};\n%s\ncalcDvg(); console.log(JSON.stringify({DVG, DVGI, COSU}));"
              % (json.dumps(cos), TPL[i:TPL.index("\n}", i) + 2]))
    # o logger é das duas plantas (8 + 8 inversores): 16 contra 8 não é divergência
    assert r["COSU"]["thopen-pv|Segredo 1.1"] == 1 and r["COSU"]["thopen-pv|Segredo 1.2"] == 1
    assert "thopen-pv|Segredo 1.1" not in r["DVG"] and "thopen-pv|Segredo 1.2" not in r["DVG"]
    # o de uma planta só segue acusando
    assert r["DVG"]["thopen-pv|Cipó-Guaçu 2"] == "a fonte tem 4 inversores e o logger do COS, 5"


def test_a_usina_que_a_fonte_deixou_de_listar_diz_isso_no_lugar_de_nao_respondeu():
    assert "fora: !!x.fora_da_fonte" in TPL                          # a marca da Entrada chega à linha da Sala
    i = TPL.index("<b>Strings pelo logger do COS</b>")
    trecho = TPL[i:TPL.index("</div>`", i)]
    assert "u.fora ?" in trecho and "deixou de listar esta usina" in trecho
    assert "FALHOU[u.u] && !u.fora" in trecho                        # sem o "Ler a API PV de novo", que só devolveria erro


def test_o_logger_de_varias_plantas_sem_a_cabine_no_nome_nao_liga_inversor_por_palpite():
    def log(i, nome, nomes):
        return ({"id": i, "fonte": "SCADA Grid", "nome": nome, "codigo": "X"},
                {"pid": i, "inversores": [{"id": f"{i}:{k}", "nome": n, "modbus_id": k, "kw": 22.0, "ss": []} for k, n in enumerate(nomes, 1)]})
    pares = [log("seg01", "Segredo 1.1 e 1.2", ["INV%02d" % k for k in range(1, 17)]),
             log("tcn", "Tucano 1 e 2", ["SKID %d · INV%02d" % (c, k) for c in (1, 2) for k in range(1, 5)]),
             log("cgu2", "Cipó Guaçu 2", ["INV%02d" % k for k in range(1, 5)])]
    i, c = TPL.index("\nfunction invsCos(") + 1, TPL.index("\nlet DVG = {}") + 1
    r = _roda("\n".join([
        "let COS = {usinas: %s}, COSI = {cartoes: %s}; D.drill = {};" % (json.dumps([p[0] for p in pares]), json.dumps([p[1] for p in pares])),
        _trecho(r"^const natural = .*?;\n"), _trecho(r"^const cosDe = .*?;\n"), _trecho(r"^const chaveInv = .*?; \};\n"),
        _trecho(r"^const chaveCos = .*?: null; \};\n"), _trecho(r"^const serieCos = .*?\}; \};\n"), TPL[i:TPL.index("\n}", i) + 2],
        TPL[c:TPL.index("\n}", c) + 2], "calcDvg();",          # é o calcDvg que conta quantas plantas cada logger serve
        "const de = n => invsCos(todas().find(u => u.u === n)).map(s => [s.nome, s.ch, s.numInv]);",
        "console.log(JSON.stringify({seg: de('Segredo 1.1'), seg2: de('Segredo 1.2'), tcn: de('Tucano 1'), cgu: de('Cipó-Guaçu 2')}));"]))
    # a Segredo: os 16 aparecem nas duas plantas, nenhum com chave nem número (o servidor não liga nenhum)
    assert len(r["seg"]) == 16 and len(r["seg2"]) == 16
    assert all(ch is None and n is None for _, ch, n in r["seg"] + r["seg2"])
    # quem diz a cabine no nome segue ligando, e o logger de uma planta só também
    assert [ch for _, ch, _ in r["tcn"]] == ["1.1", "1.2", "1.3", "1.4", "2.1", "2.2", "2.3", "2.4"]
    assert [(ch, n) for _, ch, n in r["cgu"]] == [("1.1", 1), ("1.2", 2), ("1.3", 3), ("1.4", 4)]


def test_sem_inversor_que_de_para_ligar_fica_o_quadro_do_logger_com_o_motivo():
    i = TPL.index("\nasync function cosParaDrill(")
    corpo = TPL[i:TPL.index("\n}", i)]
    assert 'if (!doCos.some(s => s.ch || s.numInv != null)) { COSDR[u.u] = "o logger serve mais de uma planta' in corpo
    assert corpo.index("doCos.some(") < corpo.index('grava("/api/sala/cos/strings"')      # nem pergunta ao servidor
    assert 'u.fora ? `<div class="aviso"><b>Sem leitura nova da fonte</b>' in TPL          # sem o "Não consegui ler"


def test_o_quadro_do_logger_nao_fica_preso_em_lendo_quando_outro_ja_pediu_a_leitura():
    if not NODE:
        pytest.skip("node não instalado")
    js = TPL[TPL.index("const chaveInv = n =>"):TPL.index("// A CURVA DE STRINGS PELO LOGGER DO COS")]
    cosi = {"cartoes": [{"pid": 7, "inversores": [{"id": "t:1", "nome": "INVERSOR01", "modbus_id": 1, "kw": 98.4, "ss": [[1, 4.0]]}]}]}
    script = """const natural = (a, b) => String(a).localeCompare(String(b), 'pt-BR', {numeric: true}), esc = s => String(s), nf = (v, d) => Number(v).toFixed(d || 0), horaSP = () => '12:14', DIA = null, HOJE = '2026-12-15', SOLAR = false, dm = d => d, mm = s => 0, linhas = () => '';
const SKEY = {g1: 'pv'}, NOME = {g1: 'Thopen · API PV'}, COSU = {'g1|A': 1, 'g1|B': 1}, ehApiPv = sk => sk === 'pv', SEL = {u: 'A'}, D = {drill: {}};
const cosDe = () => [{id: 7, nome: 'Logger', fonte: 'SCADA Grid'}]; let COS = {usinas: []}, COSI = null, COSI_EM = 0, ABA = 'str', pedidos = 0, redes = 0, solta;
const redesenhar = () => { redes++; }, voo = new Promise(r => { solta = r; });
function lerCosInv() { pedidos++; return voo; } lerCosInv.p = voo;                       // a leitura JÁ estava no ar, pedida por outro
""" + js + """
(async () => { const a = cosProv({u: 'A', g: 'g1', pid: 1}); cosProv({u: 'A', g: 'g1', pid: 1}); SEL.u = 'B'; cosProv({u: 'B', g: 'g1', pid: 2});
  const antes = redes; COSI = %s; solta(); await voo; await new Promise(r => setTimeout(r, 0));
  console.log(JSON.stringify({lendo: /Lendo os inversores/.test(a), pedidos, antes, redes, quadro: /INVERSOR01/.test(cosProv({u: 'B', g: 'g1', pid: 2}))})); })();
""" % json.dumps(cosi)
    r = subprocess.run([NODE, "-"], input=script, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout)
    assert o["lendo"] and o["pedidos"] == 1 and o["antes"] == 0      # três desenhos esperando: uma espera só
    assert o["redes"] == 1 and o["quadro"]                            # a leitura chegou: redesenha a usina ABERTA (a B)


def test_a_fonte_que_falhou_antes_do_cos_ainda_tenta_o_formato_de_sempre_uma_vez():
    i = TPL.index("\nasync function cosParaDrill(")
    assert TPL[i:TPL.index("\n}", i)].lstrip().startswith("async function cosParaDrill(u, dr) {\n  COST[u.u] = 1;")
    gat = ('if (!dr && (ABA === "str" || ABA === "us" || ABA === "pot" && PV === "str") && FALHOU[u.u] && COSI && !COSI.erro '
           '&& COSU[u.g + "|" + u.u] && ehApiPv(SKEY[u.g], u.pid) && !COST[u.u]) cosParaDrill(u, {')
    assert TPL.count(gat) == 1 and TPL.index(gat) < TPL.index('const prov = ABA === "str" ? cosProv(u) : "";')


def test_a_usina_fora_da_lista_lida_pelo_logger_nao_soma_strings_fora_na_lista():
    if not NODE:
        pytest.skip("node não instalado")
    i = TPL.index("\nconst naConta = i =>") + 1
    trecho = TPL[i:TPL.index("\nconst AOVIVO", i)]
    inv = [{"esp": 20, "at": 17, "dif": -3}] * 10
    script = """const D = {grupos: [{id: 'g', usinas: [{u: 'Fora', fora: true, sf: 0, sa: 0}, {u: 'Normal', sf: 0, sa: 0}, {u: 'Fora sem logger', fora: true, sf: 0, sa: 0}]}],
  drill: {Fora: {cos: {lido: '11:11'}}, Normal: {cos: {lido: '11:11'}}, 'Fora sem logger': {}}};
""" + trecho + """
const inv = %s; ['Fora', 'Normal', 'Fora sem logger'].forEach(n => recontaStrings(n, 'g', inv));
console.log(JSON.stringify(D.grupos[0].usinas.map(x => [x.u, x.sf, !!x.rec])));""" % json.dumps(inv)
    r = subprocess.run([NODE, "-"], input=script, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    # a fora da lista pelo logger fica como estava; a fonte só fora do ar (e a fora da lista com a leitura da fonte) recontam
    assert json.loads(r.stdout) == [["Fora", 0, False], ["Normal", 30, True], ["Fora sem logger", 30, True]]
    assert "a diferença abaixo não soma na lista enquanto a fonte não voltar" in TPL
