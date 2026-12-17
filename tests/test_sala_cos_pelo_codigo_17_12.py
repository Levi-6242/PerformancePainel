# -*- coding: utf-8 -*-
"""O logger do COS casa com a usina da Sala pelo CÓDIGO do cadastro quando o nome não bate (17/12/2026).

Levi, 16/12/2026: "Eu quero um relatório do que tá ligado e o que não tá ligado em relação ao monitoramento de COS, pra
gente ligar logo, porque eu tô vendo que tem usinas que não estão ligadas por erros bobos de nome." O cruzamento de 17/12
(as 166 usinas do Monitoramento do COS × as 201 da Sala, com as funções reais da tela) deixou 33 do COS sem par, e 27
delas o cadastro do Nexus liga pelo código que o próprio COS manda: o Registro mestre dá a usina do código e o de-para
dela ("Plataforma · plant_id") dá as plantas da Sala. Os nomes eram outros só na escrita: "Guaratingueta 5" ×
"Guaratinguetá V", "Assis Chateaubriand 3" × "Assis Chateaubriand Skid 3", "Campos dos Goytacazes 1" × "Goytacazes 1",
"Senador Elói 1" × "Senador", "Capitão Poço 100" × "CPP100". O código entra DEPOIS do nome (o nome inteiro presente manda:
a "Ipixuna 2" do COS não pode virar a Ipixuna 1 só porque o cadastro guardou uma planta para a "Ipixuna 1 e 2"), e o número
da usina do COS, quando há, tem de ser o da planta. As 6 que o cadastro não cobre (Pacaembu sem código no COS, Pharmas com
o código errado lá, Rio do Peixe sem código no cadastro) vão pela tabela fixa, agora também pelo id do logger.
As funções REAIS da tela rodam no node; o servidor, pelo puro `sala_cos.plantas_por_codigo`.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import sala_cos

TPL = (Path(__file__).resolve().parent.parent / "plataforma" / "templates" / "sala_controle.html").read_text(encoding="utf-8")
NODE = shutil.which("node")
# as plantas como a Sala as tem em 17/12/2026 (nome, fonte, plant_id)
TR = [{"u": "Assis Chateaubriand Skid %d" % i, "fis": "Assis", "g": "thopen-pv", "pid": p}
      for i, p in enumerate((18747433, 18747548, 18747549, 18747550, 18748335), 1)] + [
    {"u": "Senador", "g": "thopen-pv", "pid": 18747467}, {"u": "Sitio Bonfim", "g": "thopen-pv", "pid": 18746601},
    {"u": "Goytacazes 1", "g": "thopen-db", "pid": 27}, {"u": "Guaratinguetá V", "g": "thopen-db", "pid": 26},
    {"u": "Santo Inácio XII", "g": "thopen-db", "pid": 6}, {"u": "CPP100", "g": "athon", "pid": "CPP100"},
    {"u": "PEII", "g": "axis", "pid": "pe_ii"}, {"u": "Linhares 1", "g": "axis", "pid": "linhares"},
    {"u": "Irece 2", "g": "greenyellow", "pid": "irece_2"}, {"u": "Ipixuna 1", "g": "thopen-db", "pid": 20},
    {"u": "Ipixuna 2", "g": "thopen-db", "pid": 33}, {"u": "Pharma III", "g": "thopen-pv", "pid": 18751504},
    {"u": "Pharma IV", "g": "thopen-pv", "pid": 18751503},
    {"u": "Pacaembu - Sítio Areia Branca 1.1", "fis": "Areia Branca", "g": "thopen-pv", "pid": 18749198},
    {"u": "Pacaembu - Sítio Areia Branca 1.2", "fis": "Areia Branca", "g": "thopen-pv", "pid": 18746464},
    {"u": "Rio do Peixe I e II", "g": "apolo", "pid": "rio_do_peixe_1_2"}, {"u": "Matão 2", "g": "thopen-pv", "pid": 18746667},
    {"u": "Ipixuna do Pará", "g": "2c", "pid": 18771915}]
# o que a rota `/api/sala/cos/plantas` manda (o cadastro de 17/12/2026)
PLANTAS = {"THPN-ACB100": ["18747433", "18747548", "18747549", "18747550", "18748335"], "THPN-SNE100": ["18747467"],
           "THPN-BLN100": ["18746601"], "THPN-GYT100": ["27"], "THPN-GTA500": ["26"], "THPN-STI100": ["6"],
           "ATHN-CPP100": ["CPP100"], "AXIS-PTL200": ["pe_ii"], "AXIS-LHN100": ["linhares"], "GY-IRC100": ["irece_2"],
           "THPN-IPX100": ["20"]}


def _trecho(rx):
    m = re.search(rx, TPL, re.S | re.M)
    assert m, f"sumiu da Sala: {rx}"
    return m.group(0)


def _roda(js, plantas=PLANTAS):
    if not NODE:
        pytest.skip("node não instalado")
    fonte = "\n".join([
        "const GR = %s; const todas = () => GR;" % json.dumps(TR),
        _trecho(r"^const normN = .*?;\n"), _trecho(r"^const COS_APELIDO = .*?;\n"), _trecho(r"^let COS_PLANTAS = .*?;\n"),
        _trecho(r"^const numDe = .*?; \};\n"), _trecho(r"^const porCodigo = .*?; \};\n"),
        _trecho(r"^const nomesDoCos = .*?; \};\n"), _trecho(r"^const trDoCos = .*?: \[\]; \};\n"),
        "COS_PLANTAS = %s;" % json.dumps(plantas),
        "const de = (nome, codigo, sub, id) => trDoCos({nome, codigo, sub_usina: sub, id}).map(u => u.u);", js])
    p = subprocess.run([NODE, "-e", fonte], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def test_o_codigo_do_cadastro_liga_o_que_o_nome_nao_ligava():
    r = _roda("""console.log(JSON.stringify({
        assis: [1, 2, 3, 4, 5].map(i => de("Assis Chateaubriand " + i, "THPN-ACB100", i)),
        sen: de("Senador Elói 1", "THPN-SNE100"), bon: de("Bonfim Limoeiro do Norte 1", "THPN-BLN100"),
        goy: de("Campos dos Goytacazes 1", "THPN-GYT100"), gua: de("Guaratingueta 5", "THPN-GTA500"),
        ina: de("Santo Inácio 12", "THPN-STI100"), cpp: de("Capitão Poço 100", "ATHN-CPP100"),
        pe2: de("Petrolina 2", "AXIS-PTL200"), lin: de("Linhares AXIS", "AXIS-LHN100"), ire: de("Irecê 1", "GY-IRC100")}));""")
    assert r["assis"] == [["Assis Chateaubriand Skid %d" % i] for i in range(1, 6)]   # o número escolhe a planta do código
    assert r["sen"] == ["Senador"] and r["bon"] == ["Sitio Bonfim"] and r["goy"] == ["Goytacazes 1"]
    assert r["gua"] == ["Guaratinguetá V"] and r["ina"] == ["Santo Inácio XII"]          # o romano é o mesmo número
    assert r["cpp"] == ["CPP100"] and r["pe2"] == ["PEII"] and r["lin"] == ["Linhares 1"]
    assert r["ire"] == ["Irece 2"]      # uma planta só no código e o COS sem sub-usina: o cadastro manda, o número não


def test_o_nome_vem_antes_e_o_numero_errado_nao_liga():
    r = _roda("""console.log(JSON.stringify({ip2: de("Ipixuna 2", "THPN-IPX100", 2), ip3: de("Ipixuna 3", "THPN-IPX100", 3),
        mat: de("Topázio (Matão 2)", "THPN-TPZ100"), sem: de("Usina Nova 1", "THPN-XYZ100")}));""")
    assert r["ip2"] == ["Ipixuna 2"]    # o nome inteiro presente manda (o código só guarda a planta da Ipixuna 1)
    assert r["ip3"] == []               # a sub-usina 3 não pega a planta da 1, ainda que seja a única do código
    assert r["mat"] == ["Matão 2"]      # as regras de nome de antes seguem
    assert r["sem"] == []


def test_sem_o_cadastro_fica_o_nome_como_antes():
    r = _roda("""console.log(JSON.stringify({sen: de("Senador Elói 1", "THPN-SNE100"), ip2: de("Ipixuna 2", "THPN-IPX100", 2)}));""",
              plantas={})
    assert r["sen"] == [] and r["ip2"] == ["Ipixuna 2"]


def test_o_que_o_cadastro_nao_cobre_vai_pela_tabela_fixa():
    r = _roda("""console.log(JSON.stringify({ph3: de("Pharmas 3", "THPN-PHS100", 3, "scada-pha03"),
        ph4: de("Pharmas 4", "THPN-PHS100", 4, "scada-pha04"), pa1: de("Pacaembu 1.1", "", null, "scada-arbr"),
        pa2: de("Pacaembu 1.2", "", null, "scada-arbrb"), rp1: de("Rio do Peixe I", "APOL-RDP100", null, "scada-rdp-rdpb"),
        rp2: de("Rio do Peixe II", "APOL-RDP100", null, "scada-rdpc-rdpd"), ipx: de("Ipixuna 2C", "2C-IPX100")}));""")
    assert r["ph3"] == ["Pharma III"] and r["ph4"] == ["Pharma IV"]
    assert r["pa1"] == ["Pacaembu - Sítio Areia Branca 1.1"] and r["pa2"] == ["Pacaembu - Sítio Areia Branca 1.2"]
    assert r["rp1"] == ["Rio do Peixe I e II"] and r["rp2"] == ["Rio do Peixe I e II"]
    assert r["ipx"] == ["Ipixuna do Pará"]   # a tabela pelo código, de 27/11, segue


def test_o_servidor_monta_as_plantas_de_cada_codigo_pelo_cadastro():
    reg = [{"usina_id": 212, "codigo": "THPN-ACB100", "excluido": "não"}, {"usina_id": "92.0", "codigo": " THPN-IPX100 ", "excluido": "não"},
           {"usina_id": 5, "codigo": "THPN-VELHA", "excluido": "sim"}, {"usina_id": 147, "codigo": None, "excluido": "não"}]
    dp = [{"usina_id": "212", "sistema": "Plataforma · plant_id", "chave_externa": "18747548"},
          {"usina_id": 212.0, "sistema": "Plataforma · plant_id", "chave_externa": 18747433},
          {"usina_id": 212, "sistema": "BD_Thopen · aba", "chave_externa": "Assis"},
          {"usina_id": 92, "sistema": "Plataforma · plant_id", "chave_externa": "20"},
          {"usina_id": 5, "sistema": "Plataforma · plant_id", "chave_externa": "999"},
          {"usina_id": 147, "sistema": "Plataforma · plant_id", "chave_externa": "rio_do_peixe_1_2"}]
    assert sala_cos.plantas_por_codigo(reg, dp) == {"THPN-ACB100": ["18747433", "18747548"], "THPN-IPX100": ["20"]}
