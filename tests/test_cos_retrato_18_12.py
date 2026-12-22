# -*- coding: utf-8 -*-
"""O COS pelo servidor (18/12/2026): a usina que o logger do COS lê ao vivo não fica "sem comunicação".

Levi, 18/12/2026: "Por que tantas usinas estão como sem comunicação, sendo que a gente tem elas na porra do COS também?"
Naquela tarde 94 das 142 usinas da Thopen · API PV estavam lilás e 89 delas tinham leitura da API PV no dia: a API PV ficou
lenta desde ~09:30, o `process_plant` engolia o erro e a linha virava a última leitura guardada ("sem comunicação"). O
Monitoramento do COS lia as mesmas usinas ao vivo pelo logger, mas só a TELA da Sala lia o COS. Agora o Nexus empurra o
retrato do COS (`POST /api/cos/retrato`), o servidor liga cada logger à planta pela tabela fixa e pelo código do
cadastro, e o `_macro_item` decide: GERANDO → verde; GERANDO com inversor parado → crítico; PAROU → sem produção; o
resto segue lilás, com o COS na causa. Sem retrato, tudo como antes.
"""
import json
import os
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

import pytest

import cos_retrato as C
import sala_controle as S

RAIZ = Path(__file__).resolve().parent.parent
TPL = (RAIZ / "plataforma" / "templates" / "sala_controle.html").read_text(encoding="utf-8")
FIX = json.loads((Path(__file__).resolve().parent / "fixtures" / "cos_ligacao_18_12.json").read_text(encoding="utf-8"))
NODE = shutil.which("node")
SSO = "c" * 40
VETOR = "7a3c9d5c1317515f2e3b3082ff81b727f349a4e40505373233124a7d5446d30a"
AGORA = datetime(2026, 12, 18, 14, 8)


def _lg(id_, nome, codigo="", sit="GERANDO", on=10, tot=10, kw=850.0, lido="2026-12-18T14:05:00", alarme=None,
        sub=None, fonte="SCADA Grid"):
    return {"id": id_, "fonte": fonte, "codigo": codigo, "nome": nome, "sub_usina": sub, "cliente": "Thopen", "kw": kw,
            "inversores_online": on, "inversores_total": tot, "situacao": sit.title(), "situacao_chave": sit,
            "grupo": "gerando", "tom": "ok", "fresca": True, "lido_em": lido, "minutos_atras": 3, "alarme": alarme}


def _ret(usinas, gerado="2026-12-18T14:06:00", copia=None):
    return {"versao": 1, "gerado_em": gerado, "copia_lida_em": copia, "velha": False, "erro": None, "usinas": usinas}


def _info(*loggers, gerado="2026-12-18T14:06:00", varias=False, pid="11"):
    lig = {"por_logger": {x["id"]: {"pids": [pid], "como": "codigo", "varias": varias} for x in loggers},
           "por_planta": {pid: [x["id"] for x in loggers]}, "sem_par": []}
    return C.da_planta(_ret(list(loggers), gerado), lig, AGORA)[pid]


# ── o contrato ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_chave_e_o_hmac_do_rotulo_com_o_vetor_do_contrato():
    assert C.ROTULO == b"nexus/cos/retrato/v1" and C.VERSAO == 1
    assert C.chave(SSO) == VETOR
    assert C.chave("c" * 31) == "" and C.chave("") == "" and C.chave(None) == ""     # sem chave (ou curta): não existe


def test_validar_aceita_o_contrato_e_recusa_o_resto():
    ok = C.validar(_ret([_lg("scada-alt1", "Altair 1", "THPN-ALT100")]), AGORA)
    assert ok["usinas"][0]["situacao_chave"] == "GERANDO" and ok["gerado_em"] == "2026-12-18T14:06:00"

    def recusa(corpo):
        with pytest.raises(C.Recusa) as e:
            C.validar(corpo, AGORA)
        return e.value.status

    # o retrato INTEIRO: a forma, a versão, o `gerado_em`
    assert recusa(dict(_ret([]), versao=2)) == 400
    assert recusa(dict(_ret([]), usinas={"a": 1})) == 400
    assert recusa(dict(_ret([]), gerado_em="ontem")) == 400
    assert recusa(dict(_ret([]), gerado_em="2026-12-18T14:14:00")) == 400                # 6 min no futuro: relógio errado
    assert recusa(_ret([_lg(f"x{i}", "X") for i in range(C.MAX_USINAS + 1)])) == 413
    assert recusa([1, 2]) == 400
    assert ok["descartadas"] == 0 and ok["descartada_motivo"] is None and ok["sem_hora"] == 0


def test_uma_linha_ruim_nao_recusa_o_retrato_inteiro():
    """Revisão de 19/12/2026: um `kw` em texto numa usina deixava a Sala inteira sem o COS (400 no retrato todo)."""
    v = C.validar(_ret([_lg("a", "A"), dict(_lg("b", "B"), kw="850"), dict(_lg("c", "C"), id=" "),
                        dict(_lg("d", "D"), situacao_chave="ANDANDO"), dict(_lg("e", "E"), fonte="Outra"), "lixo",
                        dict(_lg("f", "F"), alarme={"motivo": "OUTRO"}), _lg("a", "A de novo"), _lg("g", "G")]), AGORA)
    assert [x["id"] for x in v["usinas"]] == ["a", "g"]
    assert v["descartadas"] == 7 and v["descartada_motivo"] == "usinas[1].kw: um número ou null"
    assert C.validar(_ret([dict(_lg("n", "N"), kw=float("nan"))]), AGORA)["descartadas"] == 1   # NaN não é leitura
    # a hora no futuro (mais de 5 min): a linha fica, sem a hora, e não conta como fresca
    v = C.validar(_ret([_lg("x", "X", lido="2026-12-18T14:14:00"), _lg("y", "Y", lido="2026-12-18T14:12:00")]), AGORA)
    x, y = v["usinas"]
    assert (x["lido_em"], x["fresca"], x["minutos_atras"], x["lido_em_no_futuro"]) == (None, False, None, "2026-12-18T14:14:00")
    assert y["lido_em"] == "2026-12-18T14:12:00" and y["fresca"] is True               # 4 min: desvio de relógio, passa
    assert v["sem_hora"] == 1 and v["descartadas"] == 0
    it = C.sobre_sem_comm(dict(SC), _info(x), AGORA)
    assert it["status"] == "sem_comm" and it["causa"].endswith("· o logger do COS sem leitura agora")


def test_gravar_e_inteiro_ou_nada(tmp_path):
    caminho = str(tmp_path / "cos_retrato.json")
    C.gravar(caminho, _ret([_lg("a", "A")]), recebido_em="2026-12-18T14:06:01")
    assert C.ler(caminho)["usinas"][0]["id"] == "a" and C.ler(caminho)["recebido_em"] == "2026-12-18T14:06:01"

    def falha(origem, destino):
        raise OSError("disco cheio")
    with pytest.raises(OSError):
        C.gravar(caminho, _ret([_lg("b", "B")]), falha)
    assert C.ler(caminho)["usinas"][0]["id"] == "a"                                  # o anterior fica inteiro
    assert sorted(os.listdir(tmp_path)) == ["cos_retrato.json"]                     # e o temporário não sobra


# ── a ligação ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_tabela_fixa_e_a_mesma_da_sala():
    m = re.search(r"^const COS_APELIDO = (\{.*?\});", TPL, re.S | re.M)
    assert m and json.loads(m.group(1)) == C.APELIDO


def _sala(*nomes):
    return [{"plant_id": str(i), "nome": n, "fis": n} for i, n in enumerate(nomes, 1)]


def test_o_numero_escolhe_a_planta_do_codigo():
    sala = _sala("Céu Azul I", "Céu Azul II", "Céu Azul III", "Brodowski - Skid 1", "Brodowski - Skid 2",
                 "Junco 1", "Junco 2.1", "Junco 2.2", "Junco 2.3")
    por = {"CEU": ["1", "2", "3"], "BRO": ["4", "5"], "JNC": ["6", "7", "8", "9"]}
    cos = [_lg("c3", "Céu Azul 3", "CEU", sub=3), _lg("b2", "Brodowski 2", "BRO"),
           # o COS numera as sub-usinas da Junco em ordem (1 a 4): o número do NOME manda, não a sub-usina
           _lg("j21", "Junco 2.1", "JNC", sub=2), _lg("j1", "Junco 1", "JNC", sub=1)]
    lig = C.ligacao(cos, por, sala)
    assert {k: v["pids"] for k, v in lig["por_logger"].items()} == {"c3": ["3"], "b2": ["5"], "j21": ["7"], "j1": ["6"]}
    assert lig["sem_par"] == []


def test_sem_escolha_certa_nao_liga_e_diz_por_que():
    sala = _sala("Ipixuna 1", "Ceilândia II - Atena", "Ceilândia II - Cedro", "Pharma III")
    por = {"IPX": ["1"], "CLN": ["2", "3"]}
    cos = [_lg("ipx2", "Ipixuna 2", "IPX"),                           # o cadastro só tem a Ipixuna 1: não vira ela
           _lg("cei", "Ceilândia Sul", "CLN"),                        # duas plantas e o COS sem número
           _lg("sem", "Sapopema", "SPM"),                             # código sem planta no cadastro
           _lg("nada", "Nova Iguaçu 2.1"),                            # sem código
           _lg("scada-pha03", "Pharmas 3", "THPN-PHS100"),            # a tabela fixa
           _lg("sunop", "CPP100", "ATHN-CPP100", fonte="SunOP")]      # o SunOP do COS é a mesma API: fica fora
    lig = C.ligacao(cos, por, sala)
    assert {k: v["pids"] for k, v in lig["por_logger"].items()} == {"scada-pha03": ["4"]}
    mot = {s["id"]: s["motivo"] for s in lig["sem_par"]}
    assert set(mot) == {"ipx2", "cei", "sem", "nada"}
    assert "não liga" in mot["ipx2"] and "não diz o número" in mot["cei"] and "não tem planta" in mot["sem"]
    assert "sem o código" in mot["nada"]
    # o nome INTEIRO igual só com a opção (ligada no app desde 19/12/2026: `test_o_app_liga_tambem_pelo_nome_inteiro`)
    assert "nada" in C.ligacao(cos, por, _sala("Ipixuna 1", "Nova Iguaçu 2.1"), pelo_nome=True)["por_logger"]


def test_o_logger_de_varias_plantas_liga_a_todas_e_fica_marcado():
    sala = _sala("Segredo 1.1", "Segredo 1.2", "Segredo 1.3")
    lig = C.ligacao([_lg("seg", "Segredo 1.1 e 1.2", "SGD")], {"SGD": ["1", "2", "3"]}, sala)
    assert lig["por_logger"]["seg"] == {"pids": ["1", "2"], "como": "codigo+numero", "varias": True}
    assert C.da_planta(_ret([_lg("seg", "Segredo 1.1 e 1.2", "SGD")]), lig, AGORA)["1"]["compartilhado"] is True


SEM_PAR_SO_CODIGO = {
    "scada-alp01", "scada-alp02", "scada-apt01", "scada-apt02", "scada-beja", "scada-ca2", "scada-cei01", "scada-cei02",
    "scada-cei03", "scada-cei04", "scada-cigu", "scada-cigub", "scada-ciguc", "scada-co1", "scada-co2", "scada-coo",
    "scada-gvt", "scada-inh01", "scada-inh02", "scada-inh03", "scada-ipx02", "scada-irc", "scada-irm", "scada-lvma",
    "scada-noig", "scada-noigb", "scada-nolo", "scada-nolob", "scada-para", "scada-rd201", "scada-rd202", "scada-rd203",
    "scada-saan", "scada-sap01", "scada-soro", "scada-tpz100", "scada-vert"}


def _pid(nome):
    return next(s["plant_id"] for s in FIX["sala"] if s["nome"] == nome)


def test_a_cobertura_no_cos_de_15_12_com_o_cadastro_e_a_sala_de_18_12():
    """A medida que vai no CLAUDE.md: dos 156 loggers do COS, a tabela fixa e o código (o exato ou sem o prefixo do
    cliente) ligam 119; os 37 que sobram, quase todos por falta da ligação "Plataforma · plant_id" no cadastro. Com o nome
    inteiro igual (ligado no app), 150."""
    lig = C.ligacao(FIX["cos"], FIX["por_codigo"], FIX["sala"])
    assert sum(1 for x in FIX["cos"] if x["fonte"] == "SCADA Grid") == 156
    assert len(lig["por_logger"]) == 119 and {s["id"] for s in lig["sem_par"]} == SEM_PAR_SO_CODIGO
    assert lig["por_logger"]["scada-ju2"]["pids"] == [_pid("Junco 2.1")]
    com_nome = C.ligacao(FIX["cos"], FIX["por_codigo"], FIX["sala"], pelo_nome=True)
    assert len(com_nome["por_logger"]) == 150
    assert {s["id"] for s in com_nome["sem_par"]} == {"scada-tpz100", "scada-soro", "scada-vert", "scada-beja",
                                                      "scada-para", "scada-irc"}


def test_o_codigo_com_o_prefixo_do_cliente_liga_pelo_do_cadastro():
    """Revisão de 19/12/2026: o COS manda "THPN-SGD100" e "THPN-ARA100"; o cadastro tem "SGD100" e "ARA100"."""
    lig = C.ligacao(FIX["cos"], FIX["por_codigo"], FIX["sala"])["por_logger"]
    assert lig["scada-seg01"] == {"pids": [_pid("Segredo 1.1"), _pid("Segredo 1.2")], "como": "codigo+numero", "varias": True}
    assert lig["scada-seg02"]["pids"] == [_pid("Segredo 1.3"), _pid("Segredo 1.4"), _pid("Segredo 1.5")]
    assert lig["scada-arua"]["pids"] == [_pid("Aruanã")] and lig["scada-itj01"]["pids"] == [_pid("Itaja 1")]
    # só se o código sem o prefixo existir e for o único com esse final
    assert C.codigo_do_cadastro("THPN-SGD100", {"SGD100": ["1"]}) == "SGD100"
    assert C.codigo_do_cadastro("THPN-SGD100", {"SGD100": ["1"], "ATHN-SGD100": ["2"]}) is None
    assert C.codigo_do_cadastro("THPN-SGD100", {"SGD200": ["1"]}) is None
    assert C.codigo_do_cadastro("SGD100", {"SGD100": ["1"]}) == "SGD100" and C.codigo_do_cadastro("", {}) is None


def test_o_nome_inteiro_so_liga_quando_da_uma_planta():
    sala = _sala("Altair 1", "Altair 1", "Boa Vista")      # o mesmo nome em duas plantas (duas fontes)
    lig = C.ligacao([_lg("a", "Altair 1"), _lg("b", "Boa Vista")], {}, sala, pelo_nome=True)
    assert {k: v["pids"] for k, v in lig["por_logger"].items()} == {"b": ["3"]}
    assert "é de 2 plantas na Sala (1, 2)" in lig["sem_par"][0]["motivo"]


# ── a régua ─────────────────────────────────────────────────────────────────────────────────────────────────────────
SC = {"status": "sem_comm", "sev": 3, "causa": "A API PV não respondeu agora · última leitura 13:40",
      "ultima_leitura": "2026-12-18 13:40:00", "fonte_sem_resposta": True, "qtd_inversores": 8, "inv_off": 0,
      "strings_ativas": 100, "diferenca": -20, "strings_faltando": 0, "temp_max": 61.0}


def test_gerando_ao_vivo_vira_verde_e_guarda_o_antes():
    it = C.sobre_sem_comm(dict(SC), _info(_lg("a", "Altair 1")), AGORA)
    assert (it["status"], it["sev"], it["inv_off"], it["qtd_inversores"]) == ("ok", 5, 0, 10)
    assert it["causa"] == "API PV sem resposta agora (última leitura 13:40) · o COS lê 10/10 inversores, 850 kW às 14:05"
    assert it["via_cos"]["antes"] == "sem_comm" and it["via_cos"]["lido"] == "14:05" and it["via_cos"]["inv_tot"] == 10
    assert it["strings_ativas"] is None and it["diferenca"] is None and it["temp_max"] is None   # nada da leitura velha


def test_logger_ou_retrato_velho_segue_lilas_e_diz_desde_quando():
    it = C.sobre_sem_comm(dict(SC), _info(_lg("a", "A", lido="2026-12-18T13:48:00")), AGORA)    # 20 min
    assert it["status"] == "sem_comm" and "via_cos" not in it
    assert it["causa"].endswith("· o logger do COS sem leitura nova desde 13:48")
    it = C.sobre_sem_comm(dict(SC), _info(_lg("a", "A"), gerado="2026-12-18T13:55:00"), AGORA)   # retrato de 13 min
    assert it["status"] == "sem_comm" and it["causa"].endswith("· COS sem leitura nova desde 13:55")
    assert "sem logger" not in it["causa"]


AL_PAROU = {"motivo": "PAROU", "texto": "Usina parada", "desde_min": 25, "inversores_fora": 10, "total_inversores": 10}


def test_parou_com_o_alarme_e_sem_producao_e_inversor_parado_e_critico():
    it = C.sobre_sem_comm(dict(SC), _info(_lg("a", "A", sit="PAROU", on=0, kw=0.0, alarme=AL_PAROU)), AGORA)
    assert (it["status"], it["sev"], it["inv_off"]) == ("sem_producao", 0, 10)
    assert "o COS lê a usina parada: 10/10 inversores parados às 14:05" in it["causa"]
    al = {"motivo": "PAROU", "texto": "2 inversores parados", "desde_min": 25, "inversores_fora": 2, "total_inversores": 10}
    it = C.sobre_sem_comm(dict(SC), _info(_lg("a", "A", on=8, alarme=al)), AGORA)
    assert (it["status"], it["sev"], it["inv_off"]) == ("critico", 1, 2) and it["via_cos"]
    assert it["causa"].endswith("· o COS lê 8/10 inversores, 850 kW às 14:05 · 2 inversor(es) parado(s)")


def test_parou_sem_o_alarme_segue_lilas():
    """Revisão de 19/12/2026: o dia escuro às 10h, com 0 kW, é PAROU no Monitoramento; sem a guarda do alarme da Ronda COS
    viraria "sem produção" (o topo da Sala, "Usina desligada" na Entrada e no modo cliente)."""
    it = C.sobre_sem_comm(dict(SC), _info(_lg("a", "A", sit="PAROU", on=0, kw=0.0)), AGORA)
    assert it["status"] == "sem_comm" and "via_cos" not in it and it["inv_off"] == 0
    assert it["causa"].endswith("· o COS diz que a usina não está gerando (0 kW às 14:05), sem alarme de parada")
    # dois loggers, um parado sem alarme: também não vira crítico
    info = _info(_lg("a", "A 1"), _lg("b", "A 2", sit="PAROU", on=0, kw=0.0))
    it = C.sobre_sem_comm(dict(SC), info, AGORA)
    assert it["status"] == "sem_comm" and "o logger A 2 não está gerando" in it["causa"]
    # com o alarme, mas a estação da usina em pouca luz (o app põe a `pouca_luz` no info): não é parada
    info = dict(_info(_lg("a", "A", sit="PAROU", on=0, kw=0.0, alarme=AL_PAROU)), pouca_luz="a estação a 42,0 W/m²")
    it = C.sobre_sem_comm(dict(SC), info, AGORA)
    assert it["status"] == "sem_comm" and it["causa"].endswith("com a estação a 42,0 W/m²: pouca luz, nada se julga")


def test_gerando_com_inversor_fora_sem_alarme_e_verde_com_a_conta_desconhecida():
    """O Nexus só sobe "inversor desligado" pelo alarme PAROU (decisão de 15/12/2026): 8 de 10 online sem alarme fica
    verde, mas os 2 que faltam não são zero parados: `inv_off` None (desconhecido)."""
    it = C.sobre_sem_comm(dict(SC), _info(_lg("a", "A", on=8)), AGORA)
    assert (it["status"], it["inv_off"], it["qtd_inversores"]) == ("ok", None, 10)
    assert it["causa"].endswith("· o COS lê 8/10 inversores, 850 kW às 14:05")
    assert "8 de 10 inversores, 850 kW às 14:05" in S.cor_porque(dict(it, status="ok"))


def test_a_conta_de_inversores_desconhecida_nao_vira_zero():
    it = C.sobre_sem_comm(dict(SC), _info(_lg("a", "A", on=None, tot=None)), AGORA)
    assert (it["status"], it["inv_off"], it["qtd_inversores"]) == ("ok", None, 8)    # fica a conta da fonte
    assert it["causa"].endswith("· o COS lê a usina gerando, 850 kW às 14:05") and it["via_cos"]["inv_on"] is None
    assert S.cor_porque(it) == ("Verde: a API PV não respondeu agora (a última chegou em 18/12 às 13:40), mas o logger do "
                                "COS lê a usina gerando: 850 kW às 14:05. As strings não se julgam pelo logger.")
    al = dict(AL_PAROU, inversores_fora=None, total_inversores=None)
    it = C.sobre_sem_comm(dict(SC), _info(_lg("a", "A", sit="PAROU", on=None, tot=None, kw=0.0, alarme=al)), AGORA)
    assert (it["status"], it["inv_off"]) == ("sem_producao", None)
    assert it["causa"].endswith("· o COS lê a usina parada (0 kW) às 14:05") and "/" not in it["causa"].split(" · ")[-1]
    assert S.cor_porque(it).endswith("e o logger do COS lê a usina parada às 14:05.")
    al = {"motivo": "PAROU", "texto": "INV 3 parado", "desde_min": 25, "inversores_fora": None, "total_inversores": None}
    it = C.sobre_sem_comm(dict(SC), _info(_lg("a", "A", on=None, tot=None, alarme=al)), AGORA)
    assert (it["status"], it["inv_off"]) == ("critico", None) and it["causa"].endswith("· alarme de parada no COS: INV 3 parado")


def test_a_copia_velha_do_cos_nao_culpa_o_logger():
    """Revisão de 19/12/2026: com a cópia do Andamento parada, a causa dizia "o logger do COS sem leitura nova"."""
    ret = dict(_ret([_lg("a", "A", lido="2026-12-18T13:40:00")]), copia_lida_em="2026-12-18T13:41:00")
    lig = {"por_logger": {"a": {"pids": ["11"], "como": "codigo", "varias": False}}, "por_planta": {"11": ["a"]}, "sem_par": []}
    info = C.da_planta(ret, lig, AGORA)["11"]
    assert info["retrato_velho"] is True and C.velho(ret, AGORA) and C.resumo(ret, lig, AGORA)["velho"] is True
    assert C.sobre_sem_comm(dict(SC), info, AGORA)["causa"].endswith("· COS sem leitura nova desde 13:41")
    assert not C.velho(dict(ret, copia_lida_em="2026-12-18T14:00:00"), AGORA)        # 8 min: a cópia de agora


def test_outra_situacao_no_cos_segue_lilas_com_o_cos_na_causa():
    it = C.sobre_sem_comm(dict(SC), _info(_lg("a", "A", sit="SEM_COMUNICACAO", on=0)), AGORA)
    assert it["status"] == "sem_comm" and "o COS também está sem comunicação com o logger (14:05)" in it["causa"]
    assert C.sobre_sem_comm(dict(SC, status="ok"), _info(_lg("a", "A")), AGORA)["status"] == "ok"   # só toca sem_comm


def test_o_logger_de_varias_plantas_so_troca_com_tudo_gerando():
    it = C.sobre_sem_comm(dict(SC), _info(_lg("s", "Segredo 1.1 e 1.2", on=16, tot=16), varias=True), AGORA)
    assert it["status"] == "ok" and it["qtd_inversores"] == 8                       # a conta da planta, não a do logger
    it = C.sobre_sem_comm(dict(SC), _info(_lg("s", "Segredo 1.1 e 1.2", on=14, tot=16), varias=True), AGORA)
    assert it["status"] == "sem_comm" and "serve mais de uma planta" in it["causa"]


# ── a frase da cor ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_frase_da_cor_diz_a_fonte_e_o_logger():
    vc = {"lido": "14:05", "kw": 850.0, "inv_on": 10, "inv_tot": 10}
    u = {"status": "ok", "via_cos": vc, "fonte_sem_resposta": True, "ultima_leitura": "2026-12-18 13:40:00"}
    assert S.cor_porque(u) == ("Verde: a API PV não respondeu agora (a última chegou em 18/12 às 13:40), mas o logger do "
                               "COS lê a usina gerando: 10 de 10 inversores, 850 kW às 14:05. As strings não se julgam "
                               "pelo logger.")
    assert S.cor_porque(dict(u, status="critico", inv_off=2)).startswith("Vermelho (crítico): a API PV não respondeu")
    assert "2 de 10 inversores parados às 14:05" in S.cor_porque(dict(u, status="critico", inv_off=2))
    assert "lê a usina parada, 10 de 10 inversores sem gerar às 14:05" in S.cor_porque(dict(u, status="sem_producao",
                                                                                              inv_off=10))
    sc = {"status": "sem_comm", "fonte_sem_resposta": True, "ultima_leitura": "2026-12-18 13:40:00",
          "causa": "A API PV não respondeu agora · última leitura 13:40 · o logger do COS sem leitura nova desde 13:48"}
    assert S.cor_porque(sc) == ("Lilás (sem comunicação): a API PV não respondeu agora; a última leitura chegou em 18/12 "
                                "às 13:40. No COS: o logger do COS sem leitura nova desde 13:48.")
    # a sem comunicação comum segue como era
    assert S.cor_porque({"status": "sem_comm", "causa": "Sem comunicação", "ultima_leitura": "2026-12-18 13:40:00"}) == \
        "Lilás (sem comunicação): a fonte não está mandando leitura desta usina; a última chegou em 18/12 às 13:40."


# ── a tela ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_sala_le_o_retrato_da_plataforma_e_cai_no_nexus_sem_ele():
    if not NODE:
        pytest.skip("node não instalado")
    m = re.search(r"^async function pegaCos\(\) .*?\n  return nexusPega\(.*?\); \}\n", TPL, re.S | re.M)
    assert m, "sumiu da Sala: pegaCos"
    js = "\n".join([
        "let RESP = null, FALHA = false;",
        "async function pega(url) { if (FALHA) throw new Error('fora'); return RESP; }",
        "async function nexusPega(url) { return {de: 'nexus', url}; }",
        m.group(0),
        "(async () => { const out = [];",
        "  RESP = {ok: true, usinas: [{id: 'a'}]}; out.push(await pegaCos());",
        "  RESP = {ok: false, sem_retrato: true}; out.push(await pegaCos());",
        "  FALHA = true; out.push(await pegaCos());",
        "  console.log(JSON.stringify(out)); })();"])
    r = subprocess.run([NODE, "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr
    a, b, c = json.loads(r.stdout)
    assert a == {"ok": True, "usinas": [{"id": "a"}]}
    assert b == c == {"de": "nexus", "url": "/t/performance/sala-de-controle/cos/usinas"}
    # a linha leva o `vc`, o lado a lado conta a cor do COS como a fonte sem comunicação, e as strings dizem o porquê
    assert "vc: x.via_cos || null" in TPL and 'euSem = u.st === "sem_comm" || !!u.vc' in TPL
    assert "A cor é a do logger do COS" in TPL and 'u.st === "sem_comm" || u.vc ? "Sem leitura nova da fonte"' in TPL


# ── a ligação com o app ─────────────────────────────────────────────────────────────────────────────────────────────
import app  # noqa: E402
import leitura_nexus  # noqa: E402

LINHA = {"usina": "Altair 1 (73)", "plant_id": 11, "qtd_inversores": 8, "strings_ativas": 100, "str_esp": 120,
         "diferenca": -20, "temp_media": 55.0, "temp_max": 61.0, "ultima_leitura": "2026-12-18 13:40:00",
         "sem_dados": True, "falha_comunicacao": True, "dado_historico": True, "fonte_sem_resposta": True}


@pytest.fixture
def dia(freeze_now, monkeypatch):
    freeze_now("2026-12-18 14:08:00")
    monkeypatch.setattr(app, "_macro_sol_baixo", lambda r, agora=None: False)
    monkeypatch.setattr(app, "_calou_com_o_sol", lambda r, agora=None: False)


def test_a_leitura_velha_de_outro_dia_diz_a_data():
    """19/12/2026, 1ª hora no ar: a Aparecida 3 dizia "sem leitura nova desde 14:15" às 12:48, de um logger calado havia
    quase 4 dias. A hora de outro dia leva a data."""
    lig = C.ligacao([_lg("a", "Altair 1", "ALT")], {"ALT": ["1"]}, _sala("Altair 1"))
    item = {"status": "sem_comm", "causa": "Sem comunicação"}
    velho = C.da_planta(_ret([_lg("a", "Altair 1", "ALT", lido="2026-12-15T14:15:00")]), lig, AGORA)["1"]
    assert C.sobre_sem_comm(item, velho, AGORA)["causa"].endswith("desde 15/12 14:15")
    hoje = C.da_planta(_ret([_lg("a", "Altair 1", "ALT", lido="2026-12-18T09:38:00")]), lig, AGORA)["1"]
    assert C.sobre_sem_comm(item, hoje, AGORA)["causa"].endswith("desde 09:38")


def test_o_app_liga_tambem_pelo_nome_inteiro():
    """19/12/2026: só pela tabela e pelo código a régua alcança 56 das 98 usinas "sem comunicação" de 18/12; o cadastro não
    tem a ligação "Plataforma · plant_id" de 28 loggers (Iramaia II, Alvares Machado, Cipó Guaçu, Inhapi...). O nome
    INTEIRO igual liga 31 (76 das 98); o nome PARECIDO (variante, número cortado) segue de fora."""
    assert app.COS_LIGA_PELO_NOME is True
    lig = C.ligacao(FIX["cos"], FIX["por_codigo"], FIX["sala"], pelo_nome=app.COS_LIGA_PELO_NOME)
    assert len(lig["por_logger"]) == 150
    como = {v["como"] for v in lig["por_logger"].values()}
    assert como <= {"tabela", "codigo", "codigo+numero", "nome"}
    # o parecido não liga: "Altair" não é "Altair 1"
    assert "a" not in C.ligacao([_lg("a", "Altair")], {}, _sala("Altair 1"), pelo_nome=True)["por_logger"]


def test_a_causa_da_api_pv_sem_resposta(dia):
    it = app._macro_item("API PV", dict(LINHA))
    assert it["status"] == "sem_comm" and it["fonte_sem_resposta"] is True
    assert it["causa"] == "A API PV não respondeu agora · última leitura 13:40"
    sem = {k: v for k, v in LINHA.items() if k != "fonte_sem_resposta"}
    it = app._macro_item("API PV", sem)
    assert it["causa"] == "Sem comunicação" and "fonte_sem_resposta" not in it       # a saída de antes


def test_o_macro_item_aplica_o_cos_so_de_dia_e_nunca_na_desligada(dia, monkeypatch):
    info = _info(_lg("a", "Altair 1"))
    it = app._macro_item("API PV", dict(LINHA), cos=info)
    assert it["status"] == "ok" and it["sev"] == 5 and it["via_cos"]["antes"] == "sem_comm"
    assert it["causa"].startswith("API PV sem resposta agora (última leitura 13:40) · o COS lê 10/10")
    assert app._macro_item("Thopen", dict(LINHA, fonte_sem_resposta=False), cos=info)["causa"].startswith(
        "Banco da Thopen sem leitura nova (última leitura 13:40)")
    it = app._macro_item("API PV", dict(LINHA, desligada={"texto": "religamento"}), cos=info)
    assert it["status"] == "desligada" and "via_cos" not in it
    monkeypatch.setattr(app, "_macro_sol_baixo", lambda r, agora=None: True)          # a noite vence
    assert "via_cos" not in app._macro_item("API PV", dict(LINHA), cos=info)


def _rollup(monkeypatch, rows, por_codigo, poa=None, grupo=None):
    vazio = {"payload": {"rows": []}}
    for nome in ("_sunop_cache", "_axis_cache", "_axs_cache", "_se_cache", "_semp_cache", "_2capi_cache",
                 "_alveslima_cache", "_gy_cache", "_sal_cache", "_apo_cache"):
        monkeypatch.setattr(app, nome, dict(vazio))
    monkeypatch.setattr(app, "_cache", {"payload": {"rows": rows}})
    monkeypatch.setattr(app, "INV_PADRAO_PLANTAS", set())
    monkeypatch.setattr(app, "USINA_GRUPO", dict(grupo or {}))
    monkeypatch.setattr(app, "_pg_get_snapshot", lambda force=False: ([], None))
    monkeypatch.setattr(app, "_usinas_desligadas_marcas", lambda: {})
    monkeypatch.setattr(app, "_religamentos_abertos_usina", lambda: {})
    monkeypatch.setattr(app, "_etm_leitura_por_pid", lambda: {})
    monkeypatch.setattr(app, "_poa_atual_por_pid", lambda: dict(poa or {}))
    monkeypatch.setattr(app, "_cos_por_codigo", lambda: por_codigo)
    return {u["usina"]: u for u in app._portfolio_rollup()}


ROWS = [dict(LINHA),
        dict(LINHA, usina="Matão 2 (9)", plant_id=12, via="scadaGridco"),                # lida do SCADA da Grid
        dict(LINHA, usina="Junco 2.1 (5)", plant_id=13),                                 # sem logger
        {"usina": "Inhapi 1 (4)", "plant_id": 14, "qtd_inversores": 4, "strings_ativas": 40, "str_esp": 40, "diferenca": 0,
         "ultima_leitura": "2026-12-18 14:05:00", "sem_dados": False, "falha_comunicacao": False}]
POR = {"THPN-ALT100": ["11"], "THPN-MAT200": ["12"], "THPN-INP100": ["14"]}


def test_sem_retrato_o_rollup_e_o_de_antes_e_nem_abre_o_cadastro(dia, monkeypatch):
    def proibido():
        raise AssertionError("sem retrato o rollup não lê o cadastro")
    us = _rollup(monkeypatch, [dict(r) for r in ROWS], POR)
    monkeypatch.setattr(app, "_cos_por_codigo", proibido)
    monkeypatch.setattr(app, "_cos_sala_lista", lambda pg_rows=None: proibido())
    us2 = {u["usina"]: u for u in app._portfolio_rollup()}
    assert json.dumps(us, sort_keys=True, default=str) == json.dumps(us2, sort_keys=True, default=str)
    assert not any("via_cos" in u for u in us2.values())
    assert [us2[n]["status"] for n in ("Altair 1", "Matão 2", "Junco 2.1", "Inhapi 1")] == ["sem_comm"] * 3 + ["ok"]


def test_com_o_retrato_so_a_usina_que_o_logger_le_sai_do_lilas(dia, monkeypatch, tmp_path):
    C.gravar(app.COS_RETRATO_PATH, _ret([_lg("scada-alt1", "Altair 1", "THPN-ALT100", on=8, tot=8),
                                         _lg("scada-tpz100", "Topázio (Matão 2)", "THPN-MAT200"),
                                         _lg("scada-inh01", "Inhapi 1", "THPN-INP100", sit="PAROU", on=0)]))
    us = _rollup(monkeypatch, [dict(r) for r in ROWS], POR)
    a = us["Altair 1"]
    assert a["status"] == "ok" and a["via_cos"]["inv_tot"] == 8 and a["fonte_sem_resposta"] is True
    assert us["Matão 2"]["status"] == "sem_comm" and "via_cos" not in us["Matão 2"]   # do SCADA: o mesmo dado do logger
    assert us["Junco 2.1"]["status"] == "sem_comm"
    assert us["Inhapi 1"]["status"] == "ok" and "via_cos" not in us["Inhapi 1"]      # a fonte lendo: o COS não toca
    # o retrato de ontem não vale
    C.gravar(app.COS_RETRATO_PATH, _ret([_lg("scada-alt1", "Altair 1", "THPN-ALT100", lido="2026-12-17T14:05:00")],
                                        gerado="2026-12-17T14:06:00"))
    assert app._cos_contexto() == {}


def test_na_usina_agrupada_a_fatia_verde_do_cos_nao_esconde_a_critica(dia, monkeypatch):
    """19/12/2026, a simulação da tabela de 18/12 com o COS ao vivo: a Embu Guaçu 1 (API PV calada, COS 5/5 gerando) ficou
    verde e, no empate da severidade (o inversor parado com as strings em dia também é 5), escondia a Embu Guaçu 2
    "crítico · 1 inversor parado" lida pela fonte. A usina tem de sair crítica."""
    base = {"qtd_inversores": 5, "strings_ativas": 50, "str_esp": 50, "diferenca": 0, "sem_dados": False,
            "falha_comunicacao": False, "inv_off": 0, "ultima_leitura": "2026-12-18 14:05:00"}
    rows = [dict(base, usina="Embu Guaçu 1 (119)", plant_id=21511, falha_comunicacao=True, dado_historico=True,
                 ultima_leitura="2026-12-18 09:15:00", fonte_sem_resposta=True),
            dict(base, usina="Embu Guaçu 2 (120)", plant_id=21512, inv_off=1),
            dict(base, usina="Embu Guaçu 3 (121)", plant_id=21513, qtd_inversores=3)]
    grupo = {"Embu Guaçu 1 (119)": "Embu Guaçu", "Embu Guaçu 2 (120)": "Embu Guaçu", "Embu Guaçu 3 (121)": "Embu Guaçu"}
    C.gravar(app.COS_RETRATO_PATH, _ret([_lg("scada-emgu", "Embu Guaçu 1", "EMG", on=5, tot=5)]))
    u = _rollup(monkeypatch, rows, {"EMG": ["21511"]}, grupo=grupo)["Embu Guaçu"]
    assert u["status"] == "critico" and u["inv_off"] == 1 and "logger do COS" not in u["causa"]
    p = {x["plant_id"]: x for x in u["partes"]}
    assert p[21511]["status"] == "ok" and p[21511]["via_cos"]["inv_on"] == 5
    assert p[21512]["status"] == "critico"


def test_sem_o_cos_a_fatia_com_inversor_parado_vence_a_normal(dia, monkeypatch):
    """O empate antigo (achado em 19/12/2026, na simulação do COS): o "crítico · inversor parado" com as strings em dia
    tinha a severidade do normal (5: a `severidade` não olha o `inv_off`). Na usina agrupada, a fatia normal que chegasse
    antes escondia a crítica, sem COS nenhum; na lista, a usina crítica ia para o fim, junto das normais."""
    base = {"qtd_inversores": 5, "strings_ativas": 50, "str_esp": 50, "diferenca": 0, "sem_dados": False,
            "falha_comunicacao": False, "inv_off": 0, "ultima_leitura": "2026-12-18 14:05:00"}
    rows = [dict(base, usina="Embu Guaçu 1 (119)", plant_id=21511),
            dict(base, usina="Embu Guaçu 2 (120)", plant_id=21512, inv_off=1),
            dict(base, usina="Altair 1 (8)", plant_id=11)]
    grupo = {"Embu Guaçu 1 (119)": "Embu Guaçu", "Embu Guaçu 2 (120)": "Embu Guaçu"}
    lista = list(_rollup(monkeypatch, rows, {}, grupo=grupo).values())
    u = {x["usina"]: x for x in lista}["Embu Guaçu"]
    assert u["status"] == "critico" and u["inv_off"] == 1 and u["sev"] == 1
    assert [x["usina"] for x in app._portfolio_rollup()][0] == "Embu Guaçu"   # a crítica antes da normal na lista


def test_parou_no_rollup_com_o_alarme_e_a_estacao_da_usina(dia, monkeypatch):
    """O PAROU com o alarme é sem produção; com a estação da usina fresca em pouca luz (o `_poa` que o rollup já leu), não."""
    C.gravar(app.COS_RETRATO_PATH, _ret([_lg("scada-alt1", "Altair 1", "THPN-ALT100", sit="PAROU", on=0, kw=0.0,
                                             alarme=AL_PAROU)]))
    assert _rollup(monkeypatch, [dict(LINHA)], POR)["Altair 1"]["status"] == "sem_producao"
    a = _rollup(monkeypatch, [dict(LINHA)], POR, poa={"11": (42.0, "2026-12-18 14:00:00")})["Altair 1"]
    assert a["status"] == "sem_comm" and a["causa"].endswith("com a estação a 42,0 W/m²: pouca luz, nada se julga")
    # a estação velha (mais de 90 min) não serve: vale o alarme
    a = _rollup(monkeypatch, [dict(LINHA)], POR, poa={"11": (42.0, "2026-12-18 12:00:00")})["Altair 1"]
    assert a["status"] == "sem_producao"


def test_o_guarda_de_telemetria_nao_desfaz_e_usa_o_cos(dia):
    info = _info(_lg("a", "Altair 1"), pid="21")
    fresca = {"usina": "X", "plant_id": 20, "status": "ok", "sev": 5, "ultima_leitura": "2026-12-18 14:00:00"}
    ja = {"usina": "Altair 1", "plant_id": 21, "fonte": "API PV", "status": "ok", "sev": 5, "via_cos": {"lido": "14:05"},
          "ultima_leitura": "2026-12-18 09:00:00", "causa": "pelo COS"}
    velha = dict(ja, via_cos=None, causa="Normal")
    us = [dict(fresca), dict(ja)]
    app._guarda_telemetria_parada(us, {"21": info})
    assert us[1]["status"] == "ok" and us[1]["causa"] == "pelo COS"                   # o COS já decidiu: fica
    us = [dict(fresca), dict(velha)]
    app._guarda_telemetria_parada(us, {"21": info})
    assert us[1]["status"] == "ok" and us[1]["via_cos"]
    assert us[1]["causa"].startswith("API PV sem leitura nova (última leitura 09:00) · o COS lê 10/10")
    us = [dict(fresca), dict(velha)]
    app._guarda_telemetria_parada(us)                                                 # sem o COS: como antes
    assert us[1]["status"] == "sem_comm" and not us[1].get("via_cos")


def test_a_entrada_as_plantas_e_o_ao_vivo_levam_o_via_cos(dia, monkeypatch):
    a = dict(app._macro_item("API PV", dict(LINHA, usina="Segredo 1.1"), cos=_info(_lg("a", "Segredo 1.1"))),
             usina_fonte="Segredo 1.1")
    b = dict(app._macro_item("API PV", dict(LINHA, usina="Segredo 1.2", plant_id=12, fonte_sem_resposta=False)),
             usina_fonte="Segredo 1.2")
    item = dict(b)
    app._somar_partes_da_usina(item, [a, b])
    assert [("via_cos" in p, p.get("fonte_sem_resposta", False)) for p in item["partes"]] == [(True, True), (False, False)]
    partes = app._entrada_partes(dict(item, fonte="API PV", usina="Segredo"), "thopen-pv", {}, set())
    assert partes[0]["via_cos"]["lido"] == "14:05" and "via_cos" not in partes[1]
    de = app._entrada_tr_strings_de(a)
    assert de["via_cos"] and de["qtd_inversores"] == 10 and de["status"] == "ok"
    assert set(app._entrada_tr_strings_de(b)) == {"status", "causa", "strings_faltando", "str_esp", "strings_ativas",
                                                  "ultima_leitura"}                  # sem COS: as chaves de antes
    # ao vivo: a usina que o build pintou pelo COS e agora não é mais volta a ser a da fonte
    r = dict(b, cliente="Thopen", plant_id=11, usina="Altair 1")
    monkeypatch.setattr(app, "_portfolio_rollup", lambda: [r])
    monkeypatch.setattr(app, "_trk_geo_annotate", lambda rows: rows)
    monkeypatch.setattr(app, "_ENTRADA_TR_VIVO", {"ts": 0.0, "epoch": None, "data": None})
    data = {"grupos": [{"cliente": "Thopen", "fonte": "API PV", "fonte_id": "thopen-pv", "usinas": [
        {"usina": "Altair 1", "plant_id": 11, "status": "ok", "via_cos": {"lido": "13:00"}, "qtd_inversores": 10}]}]}
    u = app._entrada_tr_strings_ao_vivo(data, 1)["grupos"][0]["usinas"][0]
    assert u["status"] == "sem_comm" and "via_cos" not in u and u["qtd_inversores"] == 8


# ── a marca do erro da API PV ───────────────────────────────────────────────────────────────────────────────────────
def test_erro_da_api_pv_marca_e_resposta_vazia_nao(monkeypatch):
    monkeypatch.setattr(app, "_pv_token_for", lambda pid: "t")

    def erro(pid, token, timeout):
        raise RuntimeError("a API PV não respondeu (o disjuntor aberto)")
    monkeypatch.setattr(app, "_pv_ultimas_do_inversor", erro)
    r = app.process_plant("t", {"id": 7, "nome": "Altair 1"})
    assert r["sem_dados"] is True and r["fonte_sem_resposta"] is True
    monkeypatch.setattr(app, "_pv_ultimas_do_inversor", lambda pid, token, timeout: ([], "API PV"))
    r = app.process_plant("t", {"id": 7, "nome": "Altair 1"})
    assert r["sem_dados"] is True and "fonte_sem_resposta" not in r


def test_a_marca_e_da_ultima_tentativa_e_so_desta_volta(monkeypatch):
    tent = {}

    def _pp(token, p, timeout=45):
        tent[p["id"]] = tent.get(p["id"], 0) + 1
        base = {"usina": p["nome"], "plant_id": p["id"], "sem_dados": True, "falha_comunicacao": False}
        if p["id"] == 1 and tent[1] == 1:
            return dict(base, fonte_sem_resposta=True)          # erro na 1ª, vazia na 2ª: a API respondeu
        return dict(base, fonte_sem_resposta=True) if p["id"] == 2 else base
    monkeypatch.setattr(app, "process_plant", _pp)
    monkeypatch.setattr(app, "get_token", lambda force=False: "t")
    monkeypatch.setattr(app, "get_plants", lambda token, force=False: [{"id": 1, "nome": "A"}, {"id": 2, "nome": "B"}])
    monkeypatch.setattr(app, "_pv_plantas_da_fonte", lambda todas, fonte: todas)
    monkeypatch.setattr(app, "_pv_volta_medida", {})
    rows = {r["plant_id"]: r for r in app.fetch_all("semp")}
    assert "fonte_sem_resposta" not in rows[1] and rows[2]["fonte_sem_resposta"] is True
    # a linha histórica leva a marca desta volta; a leitura guardada, não
    boa = {"usina": "B", "plant_id": 2, "sem_dados": False, "strings_ativas": 10, "temp_media": None,
           "ultima_leitura": "2026-12-18 13:40:00"}
    monkeypatch.setattr(app, "_last_known", {2: dict(boa)})
    monkeypatch.setattr(app, "fetch_all", lambda fonte=None: [dict(rows[2])])
    h = app._build_data_payload()["rows"][0]
    assert h["dado_historico"] is True and h["fonte_sem_resposta"] is True and "fonte_sem_resposta" not in app._last_known[2]
    monkeypatch.setattr(app, "fetch_all", lambda fonte=None: [{"usina": "B", "plant_id": 2, "sem_dados": True}])
    assert "fonte_sem_resposta" not in app._build_data_payload()["rows"][0]


def test_o_diario_conta_as_sem_resposta_e_as_lidas_pelo_cos(dia, monkeypatch):
    monkeypatch.setattr(app, "_largada_cache", {"ts": 0.0, "payload": None})
    monkeypatch.setattr(app, "_persist_mark", lambda: None)
    monkeypatch.setattr(app, "_cache", {"payload": None, "ts": 0.0})
    monkeypatch.setattr(app, "_data_refreshing", {"on": False})
    monkeypatch.setattr(app, "_build_data_payload", lambda fonte=None, parcial=None: {"rows": [dict(LINHA), dict(LINHA, plant_id=12)]})
    app._refresh_data_cache()
    v = app._largada_cache["payload"]["voltas"][-1]
    assert v["sem_resposta"] == 2 and "lidas_pelo_cos" not in v                        # sem retrato: nada do COS
    monkeypatch.setattr(app, "_cos_contexto", lambda pg_rows=None: {"11": _info(_lg("a", "Altair 1"))})
    assert app._cos_na_volta([dict(LINHA), dict(LINHA, plant_id=12)]) == {"lidas_pelo_cos": 1}


# ── as rotas ────────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def cli(monkeypatch):
    monkeypatch.setattr(app, "DASH_PASSWORD", "senha-de-teste")          # o portão ligado: o POST passa sem sessão
    monkeypatch.setattr(app, "NEXUS_SSO_CHAVE", SSO)
    return app.app.test_client()


def _post(cli, corpo, chave=VETOR, **kw):
    h = {"X-Cos-Chave": chave} if chave is not None else {}
    return cli.post("/api/cos/retrato", data=corpo if isinstance(corpo, (bytes, str)) else json.dumps(corpo),
                    headers=h, content_type="application/json", **kw)


def test_o_post_do_retrato(cli, dia, monkeypatch):
    corpo = _ret([_lg("scada-alt1", "Altair 1", "THPN-ALT100")])
    assert _post(cli, corpo, chave=None).status_code == 401
    assert _post(cli, corpo, chave="0" * 64).status_code == 401
    r = _post(cli, dict(corpo, versao=2))
    assert r.status_code == 400 and r.get_json() == {"ok": False, "motivo": "versao: 1"}   # o erro: {ok: false, motivo}
    assert _post(cli, b"{nao e json").status_code == 400
    assert _post(cli, dict(corpo, gerado_em="2026-12-18T14:20:00")).status_code == 400
    assert _post(cli, _ret([_lg(f"x{i}", "X") for i in range(601)])).status_code == 413
    assert _post(cli, b"[" + b" " * (C.MAX_BYTES + 10) + b"]").status_code == 413
    assert not os.path.exists(app.COS_RETRATO_PATH)                                    # nada recusado foi gravado
    r = _post(cli, corpo)
    # o 200 traz sempre os cinco campos que o Nexus lê
    assert r.status_code == 200 and r.get_json() == {"ok": True, "usinas": 1, "descartadas": 0, "descartada_motivo": None,
                                                     "sem_hora": 0}
    assert C.ler(app.COS_RETRATO_PATH)["usinas"][0]["id"] == "scada-alt1"
    assert C.ler(app.COS_RETRATO_PATH)["recebido_em"] == "2026-12-18T14:08:00"
    # a linha ruim sai e a de hora no futuro fica sem a hora; o retrato passa e o Nexus fica sabendo
    r = _post(cli, _ret([_lg("a", "A"), dict(_lg("b", "B"), kw="850"), _lg("c", "C", lido="2026-12-18T14:20:00")]))
    assert r.status_code == 200 and r.get_json() == {"ok": True, "usinas": 2, "descartadas": 1, "sem_hora": 1,
                                                     "descartada_motivo": "usinas[1].kw: um número ou null"}
    assert [x["lido_em"] for x in C.ler(app.COS_RETRATO_PATH)["usinas"]] == ["2026-12-18T14:05:00", None]
    monkeypatch.setattr(app, "NEXUS_SSO_CHAVE", "")                                    # sem a chave: a rota não existe
    assert _post(cli, corpo).status_code == 404
    assert app._rota_publica("/api/cos/retrato") and not app._rota_publica("/api/cos/retrato/x")


def test_a_sala_le_o_retrato_so_enquanto_a_cor_o_usa(dia, monkeypatch):
    """Revisão de 19/12/2026: a tela lia o retrato por 30 min e a cor deixava de usá-lo aos 10."""
    monkeypatch.setattr(app, "DASH_PASSWORD", "")
    monkeypatch.setattr(app, "_cos_por_codigo", lambda: POR)
    monkeypatch.setattr(app, "_cos_sala_lista", lambda pg_rows=None: [])
    assert app.COS_RETRATO_TELA_MIN == C.RETRATO_VELHO_MIN == 10
    C.gravar(app.COS_RETRATO_PATH, _ret([_lg("scada-alt1", "Altair 1")], gerado="2026-12-18T13:57:00"))   # 11 min
    assert app.app.test_client().get("/api/sala/cos/retrato").get_json()["sem_retrato"] is True
    C.gravar(app.COS_RETRATO_PATH, dict(_ret([_lg("scada-alt1", "Altair 1")]), copia_lida_em="2026-12-18T13:50:00"))
    assert app.app.test_client().get("/api/sala/cos/retrato").get_json()["velha"] is True    # a cópia de 18 min


def test_a_sala_le_o_retrato_ligado_e_a_largada_resume(dia, monkeypatch):
    monkeypatch.setattr(app, "DASH_PASSWORD", "")
    cli = app.app.test_client()
    monkeypatch.setattr(app, "_cos_por_codigo", lambda: POR)
    monkeypatch.setattr(app, "_cos_sala_lista", lambda pg_rows=None: [
        {"plant_id": "11", "nome": "Altair 1", "fis": "Altair 1", "fonte": "API PV"}])
    assert cli.get("/api/sala/cos/retrato").get_json() == {"ok": False, "sem_retrato": True,
                                                            "motivo": "sem retrato do COS de agora na plataforma"}
    assert "cos" not in cli.get("/api/sala/largada").get_json()                        # sem retrato: o diário de antes
    C.gravar(app.COS_RETRATO_PATH, _ret([_lg("scada-alt1", "Altair 1", "THPN-ALT100", lido="2026-12-18T13:58:00"),
                                         _lg("scada-x", "Sem Par", "THPN-XXX")]))
    j = cli.get("/api/sala/cos/retrato").get_json()
    assert j["ok"] is True and j["ligadas"] == {"scada-alt1": ["11"]} and [s["id"] for s in j["sem_par"]] == ["scada-x"]
    x = j["usinas"][0]
    assert (x["kw_txt"], x["lido"], x["minutos_atras"], x["fresca"]) == ("850 kW", "13:58", 10, True)
    assert j["velha"] is False and j["gerado_em"] == "2026-12-18T14:06:00"
    c = cli.get("/api/sala/largada").get_json()["cos"]
    assert (c["usinas"], c["loggers"], c["ligadas"], c["sem_par"], c["velho"]) == (2, 2, 1, 1, False)
    assert leitura_nexus.permitido("GET", "/api/sala/cos/retrato", [])
