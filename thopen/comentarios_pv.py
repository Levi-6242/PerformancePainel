# -*- coding: utf-8 -*-
"""Comentários escritos à mão para os dias de outubro/2026 abaixo de 100% que ficaram sem comentário (26/11/2026).

Os 42 dias da OBS 1 da Ana (perda menor que 1 ponto, sem ocorrência na Ronda COS, porque a regra é só cadastrar parada
com perda de 1 ponto ou mais), menos os 7 da Segredo: o inversor 3.5 parava de 1 a 3 h toda tarde, e esses dias foram
cadastrados na Ronda COS em 26/11 (a Ana e o dono: "Cadastra"), como os outros 13 dias de outubro do mesmo inversor. O Fernando (Thopen) pediu, em 25/11: "As inconsistências de 10 minutos, coloca um
comentário sobre isso, só pra não deixar em branco mesmo". Cada texto é o que o histórico de alarmes da PV Operation
mostra no dia ("Potência zerada" e "Queda no envio de dados", lidos em 26/11/2026, todas as páginas). Inversor N.M = sub-usina N
da PV, inversor M (o catálogo da Ronda COS). A planilha com a prova de cada dia está com o COS:
"Saidas abaixo de 1 ponto - outubro - PV Operation (26-11).xlsx".

Mais um dia: Santo Antônio da Platina em 01/10, que a Thopen explicou em 26/11 ("baixa isolação nos inversores até 9:30
mais ou menos").

O texto daqui só entra no dia que está SEM comentário: o relato do COS, a frase das OS e o comentário do BD_Thopen
vencem sempre (`operacao_mes.resposta`). O nome da usina é comparado sem acento e sem caixa ("Santo Anastacio" é o
nome do 5080)."""
import datetime as dt
import unicodedata


def _d(dia):
    return dt.date(2026, 10, dia)


COMENTARIOS = {
    # Santana do Ipanema: a PV numera os 24 inversores de 1 a 24 (o catálogo da Ronda COS vai de 1.1 a 12.2); o texto usa
    # a numeração da PV, que é a que a Thopen vê
    ("Santana do Ipanema", _d(6)): ["Inversor 20 (numeração da PV Operation) parado das 13:31 às 13:41 (10 min)."],
    ("Santana do Ipanema", _d(11)): ["Inversor 3 (numeração da PV Operation) parado das 09:05 às 09:14 (9 min)."],
    ("Santana do Ipanema", _d(18)): ["Inversor 21 (numeração da PV Operation) com potência zerada das 13:22 às 13:32 "
                                     "(10 min); o contador de energia do supervisório mostra que ele gerou nesse intervalo.",
                                     "Inversor 24 desligou às 17:12, 10 min antes dos outros."],
    ("Santana do Ipanema", _d(27)): ["Inversor 2 (numeração da PV Operation) parado das 11:54 às 12:04 (10 min).",
                                     "Os 24 inversores zeraram às 08:30 por menos de 2 min.",
                                     "Estação solarimétrica sem comunicação das 10:05 às 10:42."],
    ("Santana do Ipanema", _d(28)): ["Inversor 16 (numeração da PV Operation) parado das 10:14 às 10:23 (9 min)."],
    ("Santana do Ipanema", _d(29)): ["Inversor 3 (numeração da PV Operation) parado das 09:30 às 09:40 (10 min)."],

    ("Lyon", _d(2)): ["Inversor 4.1 (Sol Maior GD IV) parado das 09:10 às 09:15 (5 min)."],
    ("Lyon", _d(16)): ["Nenhum inversor parou. Estação solarimétrica do GD IV sem comunicação das 09:05 às 10:27 "
                       "(1 h 22)."],
    ("Lyon", _d(21)): ["Inversor 1.5 (Sol Maior GD I) parado das 09:10 às 09:15 (5 min)."],
    ("Lyon", _d(22)): ["Inversor 2.5 (Sol Maior GD II) parado das 09:10 às 09:15 (5 min).",
                       "Estação solarimétrica do GD IV sem comunicação das 16:29 às 17:29."],
    ("Lyon", _d(24)): ["Inversor 4.2 (Sol Maior GD IV) parado das 17:20 às 17:25 (5 min), perto do pôr do sol."],
    ("Lyon", _d(29)): ["Inversor 1.4 (Sol Maior GD I) parado das 09:40 às 09:45 (5 min)."],

    # Santo Anastácio (01/12/2026): a "parada" que a PV mostrava era do logger instável (ver `_STA_LEITURA`, abaixo)
    ("Santo Anastácio", _d(3)): ["Inversores sem comunicação até 08:42.", "<STA>"],
    ("Santo Anastácio", _d(9)): ["<STA>"],
    ("Santo Anastácio", _d(15)): ["<STA>"],

    ("Cambé", _d(21)): ["Entre 12:58 e 16:03, 10 inversores pararam um depois do outro, de 4 a 22 min cada: 1.2, 1.1, "
                        "1.3, 1.4, 1.5, 1.12, 1.11, 1.10, 1.16 (duas vezes) e 1.9."],
    ("Cambé", _d(23)): ["Entre 10:15 e 11:24, 6 inversores pararam um depois do outro, de 3 a 21 min cada: 1.15, 1.8, "
                        "1.14, 1.7, 1.13 e 1.6."],

    ("Pharma IV", _d(13)): ["Inversor 1.6 partiu às 08:40 e o 1.2 às 08:14 (os outros às 06:30).",
                            "Cinco dos 6 inversores zeraram das 11:23 às 11:25 e das 11:28 às 11:30."],
    ("Pharma IV", _d(15)): ["Inversor 1.6 partiu às 08:47 (os outros às 06:02)."],

    ("Sítio dos Nogueiras", _d(4)): ["Inversores 2.1 e 2.2 com quedas repetidas das 08:34 às 14:19, de 2 a 27 min cada "
                                     "(cerca de 1 h no 2.1 e 1 h 20 no 2.2).",
                                     "Inversores 2.4 e 3.1 com quedas de 2 a 5 min."],
    ("Sítio dos Nogueiras", _d(24)): ["Inversor 2.2 parado das 12:33 às 12:51, das 13:11 às 13:24 e das 14:06 às 14:14.",
                                      "Inversor 3.1 com 16 quedas de 2 min entre 08:52 e 13:56."],

    ("Pharma II", _d(29)): ["A usina partiu às 07:37 e o inversor 1.3 às 08:42, 1 h 05 depois dos outros."],

    ("Santo Antônio da Platina", _d(1)): ["Baixa isolação nos inversores até cerca de 09:30."],
    ("Santo Antônio da Platina", _d(29)): ["Partida tardia: a sub-usina 1 partiu às 08:00 e a 2 às 06:59.",
                                           "Inversor 1.1 partiu às 09:02 e os 1.2 e 1.13 às 08:40; os 2.1 e 2.5, cerca "
                                           "de 20 min depois dos outros."],

    ("Álvares Machado", _d(14)): ["Inversor 1.1 parado das 17:12 às 17:29 (17 min) e de novo a partir das 17:57, antes "
                                  "dos outros (18:16)."],
    ("Itajá", _d(14)): ["Inversor 2.1 parado das 10:34 às 11:19 (45 min)."],

    ("Ouro Branco III", _d(18)): ["Sem parada registrada: os 4 inversores geraram normalmente na PV Operation e no "
                                  "supervisório."],
    ("Ouro Branco V", _d(26)): ["Os 4 inversores zeraram das 11:32 às 11:34 (2 min), no mesmo minuto em que zeraram os "
                                "dos Ouro Branco I e II."],

    ("Ceilândia 1", _d(8)): ["SKID 2 inversor 4 parado das 17:12 às 17:33 (21 min) e SKID 2 inversor 2 das 17:04 às 17:08.",
                             "SKID 5 inversor 8 parado das 17:38 às 17:44 (6 min)."],
    ("Céu Azul", _d(1)): ["Seis inversores partiram tarde: o 3.1 às 08:59, o 1.5, o 2.5 e o 3.8 às 07:37, o 2.7 e o 2.8 "
                          "às 07:25 e o 1.2 às 06:35 (os outros entre 06:15 e 06:25)."],
    ("Guatambu", _d(5)): ["Inversor 2.5 partiu às 09:19 e o 3.1 às 07:58 (os outros às 06:08).",
                          "Inversor 1.3 desligou às 17:58, 19 min antes dos outros."],
    ("Junco", _d(23)): ["Inversor 1.1 parado das 15:20 às 15:34 (14 min)."],
    ("Nova Londrina", _d(27)): ["Nova Londrina 2, inversor 3: a PV Operation mostrou potência zerada entre 09:40 e 16:13, "
                                "com intermitência (cerca de 1 h 30 no total), mas o contador de energia do supervisório "
                                "mostra que ele gerou normalmente no dia (1.471 kWh, contra 1.470 kWh de mediana dos outros "
                                "inversores). A perda vem da leitura da PV: o inversor tem falha de comunicação em tratamento.",
                                "Estação solarimétrica sem comunicação das 10:03 às 10:38."],
    ("Primavera", _d(25)): ["Primavera 2, inversor 3, parado das 14:15 às 14:20 (5 min)."],
    ("Tanabi", _d(5)): ["13 inversores partiram de 40 min a 1 h depois dos outros (por volta de 06:10): 1.1, 1.2, 1.3, "
                        "1.6, 1.7 e 1.17 às 07:00–07:13; 1.11, 1.18, 2.12, 2.13, 2.15, 2.18 e 2.19 às 06:51–06:53.",
                        "Inversores 1.5, 1.7 e 2.3 parados das 17:16 às 17:35 (19 min)."],
    # 26/11/2026 (Ana: "insere este por favor e retira a parte de ETM"; o alarme das 17:2x conta até o fechamento das 17:30)
    ("São Bento do Una", _d(27)): ["Os 10 inversores ficaram com potência zerada a partir de 17:20–17:27, no fim da "
                                   "geração do dia, antes do fechamento da janela de disponibilidade (17:30)."],
}


# 26/11/2026, conferência comentário × disponibilidade: dias que já têm comentário (do COS), mas em que ele não explica a
# perda. O texto daqui vai DEPOIS do comentário do dia, sem tirar nada. Nova Londrina: a PV zera o inversor 3 da Nova
# Londrina 2 (NVL200-INVR1.3, falha de comunicação aberta desde março, OS 19685) e a perda da Thopen segue esse zero, mas o
# contador de energia do supervisório (coletor NOLOB, modbus 10) dá ao inversor a mesma energia dos outros, todo dia.
_LEIT = ("Nova Londrina 2, inversor 3: a PV Operation mostrou potência zerada {janela}, mas o contador de energia do "
         "supervisório mostra que ele gerou normalmente no dia ({kwh} kWh, contra {med} kWh de mediana dos outros inversores). "
         "A perda vem da leitura da PV: o inversor tem falha de comunicação em tratamento.")
COMPLEMENTOS = {
    ("Nova Londrina", _d(2)): ["Nova Londrina 2, inversor 3: a PV Operation mostrou potência zerada das 11:32 às 12:05 e das "
                               "12:42 às 12:57. O supervisório não tem leitura neste dia; é o inversor com falha de "
                               "comunicação em tratamento, que nos outros dias do mês gerou normalmente pelo contador de energia."],
    ("Nova Londrina", _d(3)): [_LEIT.format(janela="entre 10:22 e 12:44, com intermitência", kwh="1.367", med="1.369")],
    ("Nova Londrina", _d(7)): [_LEIT.format(janela="das 08:07 às 10:05, das 11:02 às 11:09 e das 16:32 às 17:00", kwh="2.015", med="2.039")],
    ("Nova Londrina", _d(17)): [_LEIT.format(janela="entre 07:40 e 13:23, com intermitência, e das 17:00 às 17:06", kwh="1.978", med="2.018")],
    ("Nova Londrina", _d(18)): [_LEIT.format(janela="entre 07:17 e 17:06, com intermitência", kwh="2.466", med="2.489")],
    ("Nova Londrina", _d(20)): [_LEIT.format(janela="entre 07:23 e 11:47 e das 15:00 às 15:41", kwh="2.404", med="2.430")],
    ("Nova Londrina", _d(21)): [_LEIT.format(janela="das 12:50 às 13:00, das 13:52 às 14:04 e das 15:49 às 16:08", kwh="1.146", med="1.152")],
    ("Nova Londrina", _d(22)): [_LEIT.format(janela="das 08:43 às 09:16", kwh="1.057", med="1.078")],
    ("Nova Londrina", _d(23)): [_LEIT.format(janela="das 11:14 às 11:24", kwh="1.238", med="1.270"),
                                "No fim da tarde, a geração caiu aos poucos com o tempo fechado, de cerca de 850 kW às 15:45 "
                                "até zerar às 17:15, sem desligamento; a PV registrou potência zerada nos inversores da "
                                "Nova Londrina 1 das 17:17 às 18:23."],
    ("Nova Londrina", _d(24)): [_LEIT.format(janela="entre 08:36 e 12:22, com intermitência", kwh="1.962", med="1.979")],
    ("Nova Londrina", _d(25)): [_LEIT.format(janela="das 15:55 às 16:06", kwh="959", med="944")],
    ("Nova Londrina", _d(26)): [_LEIT.format(janela="entre 07:26 e 17:14, com intermitência", kwh="2.493", med="2.570")],
    ("Mandaguaçu", _d(12)): ["Inversor 4.4 só partiu às 09:41, 2 h 25 depois dos outros (07:16), confirmado pelo "
                             "supervisório (09:45)."],
}


# ── Furtos de cabos de novembro/2026 (30/11/2026) ─────────────────────────────────────────────────────────────────────
# O dono, ao ver a Aparecida III no dashboard: "cadê as informações dos furtos? tá muito genérico". Os furtos estão na Ronda
# COS, mas como falha de string (OS 19693, 19765, 19955 na Aparecida 3; OS 20470 na Guaratinguetá 5), e a aberta de string
# fica fora do comentário do Nexus (nível 1, 25/11/2026); as duas abertas que entram (OS 19974 e 20035) vêm com o texto
# fixo "Inversor X desligado desde ..., em atendimento pelo COS". Cada texto daqui é o que as notas da equipe de campo
# dizem na Ronda COS (as strings furtadas por inversor), lidas em 30/11/2026. Inversor 1.N = o "Inversor N" da plataforma.
def _n(dia):
    return dt.date(2026, 11, dia)


_APR_16_17 = ("os inversores 1.4, 1.5 e 1.8 sem nenhuma string, o 1.7 sem 9 strings e o 1.3 sem uma string "
              "(OS 19693 e 19765)")
_APR_DEPOIS = ("Continuação: furto de cabos de strings de 16 a 20/11 nos outros inversores (OS 19693, 19765 e 19955): "
               "os inversores 1.1, 1.4, 1.5, 1.6 e 1.8 ficaram sem nenhuma string, o 1.7 perdeu 9 strings e o 1.3, uma "
               "string.")
_GTA = "12 strings furtadas no inversor 1.3, 16 no 1.4 e 1 no 1.5"
COMPLEMENTOS.update({
    ("Aparecida 3", _n(16)): ["Furto de cabos de strings nos inversores 1.5 e 1.7, com as strings zeradas desde 14:53 "
                              "(OS 19693)."],
    ("Aparecida 3", _n(17)): ["Novo furto de cabos de strings, identificado às 13:13 (OS 19765): os inversores 1.4, 1.5 e "
                              "1.8 ficaram sem nenhuma string (25 no 1.4 e 24 no 1.5 e no 1.8), o 1.7 perdeu 9 strings e o "
                              "1.3, uma string."],
    ("Aparecida 3", _n(18)): [f"Continuação: furto de cabos de strings de 16 e 17/11, em atendimento pelo COS: {_APR_16_17}."],
    ("Aparecida 3", _n(19)): ["Novo furto de cabos de strings, identificado às 08:26 (OS 19955): o inversor 1.1 ficou sem "
                              "nenhuma das 24 strings e o 1.6 perdeu 10 strings. Seguem em atendimento os furtos de 16 e "
                              f"17/11: {_APR_16_17}."],
    ("Aparecida 3", _n(20)): ["Novo furto no inversor 1.6, que ficou sem nenhuma das 24 strings (OS 19955). Seguem em "
                              "atendimento os furtos de 16 a 19/11: os inversores 1.1, 1.4, 1.5 e 1.8 sem nenhuma string, o "
                              "1.7 sem 9 strings e o 1.3 sem uma string (OS 19693, 19765 e 19955)."],
    **{("Aparecida 3", _n(d)): [_APR_DEPOIS] for d in range(21, 31)},
    ("Guaratinguetá V", _n(25)): [f"Furto de cabos de strings constatado em campo (OS 20470): {_GTA}."],
    **{("Guaratinguetá V", _n(d)): [f"Continuação: furto de cabos de strings de 25/11 (OS 20470), em atendimento pelo "
                                    f"COS: {_GTA}."] for d in range(26, 31)},
})

# A linha fixa do Nexus para a aberta, trocada pela que diz o que houve (só quando ela vem IGUAL; se o texto do Nexus mudar
# ou a ocorrência for normalizada com relato, fica o que vier)
_APR_1_2 = "Inversor 1.2 desligado desde 20/11 às 06:00 por furto de todas as 24 strings, em atendimento pelo COS (OS 20035)."
_CAZ_ETM_CONT = "Continuação: Perda de comunicação com a usina de 03/05 às 11:00 a 26/11 às 15:45."
_SBT_MPA_CONT = "Continuação: Manutenção programada de 14/11 às 14:55 a 20/11 às 20:52, intervenção planejada na usina. OS 19435."
_SBT_MPA_CONT_NOVO = "Continuação: Manutenção programada de 14/11 às 14:55 a 20/11 às 20:52. OS 19435."
TROCAS = {
    ("Aparecida 3", _n(19)): [("Inversor 1.7 desligado desde 19/11 às 08:26, em atendimento pelo COS.",
                               "Inversor 1.7 não voltou a operar no religamento da usina, às 08:26, sem alarme no "
                               "supervisório; em atendimento pelo COS (OS 19974).")],
    ("Aparecida 3", _n(20)): [("Inversor 1.2 desligado desde 20/11 às 06:00, em atendimento pelo COS.", _APR_1_2),
                               ("Continuação: Inversor 1.7 desligado desde 19/11 às 08:26, em atendimento pelo COS.",
                                "Continuação: Inversor 1.7 desligado desde 19/11 às 08:26; inversor queimado, chamado de garantia aberto com a Huawei (OS 19974).")],
    **{("Aparecida 3", _n(d)): [("Continuação: Inversor 1.2 desligado desde 20/11 às 06:00, em atendimento pelo COS.",
                                 "Continuação: " + _APR_1_2 ),
                                ("Continuação: Inversor 1.7 desligado desde 19/11 às 08:26, em atendimento pelo COS.",
                                 "Continuação: Inversor 1.7 desligado desde 19/11 às 08:26; inversor queimado, chamado de garantia aberto com a Huawei (OS 19974).")] for d in range(21, 31)},
    # 04/12/2026: Belo Jardim, novembro - todas as paradas do mes foram desligamento do QGBT (disjuntor
    # religado in loco, conforme as notas das OS), mas o relato do Nexus dizia so "falha em equipamento
    # da usina" nos dias 05, 06, 08 e 09/11. Troca so a linha do Nexus, sem tocar os outros comentarios do dia.
    ("Belo Jardim", _n(5)): [("Usina desligada de 05/11 às 11:37 a 05/11 às 12:20 (43 min). Causa: falha em equipamento da usina. A usina voltou a gerar em 05/11 às 12:20, religada no local pela equipe de campo. OS 18623.",
                               "Usina desligada de 05/11 às 11:37 a 05/11 às 12:20 (43 min). Causa: desligamento do QGBT. A usina voltou a gerar em 05/11 às 12:20, religada no local pela equipe de campo. OS 18623.")],
    ("Belo Jardim", _n(6)): [("Usina desligada de 06/11 às 14:15 a 06/11 às 14:28 (13 min). Causa: falha em equipamento da usina. A usina voltou a gerar em 06/11 às 14:28. OS 18761.",
                               "Usina desligada de 06/11 às 14:15 a 06/11 às 14:28 (13 min). Causa: desligamento do QGBT. A usina voltou a gerar em 06/11 às 14:28. OS 18761.")],
    ("Belo Jardim", _n(8)): [("Usina desligada de 08/11 às 12:15 a 08/11 às 13:00 (45 min). Causa: falha em equipamento da usina. A usina voltou a gerar em 08/11 às 13:00. OS 18886.",
                               "Usina desligada de 08/11 às 12:15 a 08/11 às 13:00 (45 min). Causa: desligamento do QGBT. A usina voltou a gerar em 08/11 às 13:00. OS 18886.")],
    ("Belo Jardim", _n(9)): [("Usina desligada de 09/11 às 12:06 a 09/11 às 13:01 (55 min). Causa: falha em equipamento da usina. A usina voltou a gerar em 09/11 às 13:01, religada no local pela equipe de campo. OS 19001.",
                               "Usina desligada de 09/11 às 12:06 a 09/11 às 13:01 (55 min). Causa: desligamento do QGBT. A usina voltou a gerar em 09/11 às 13:01, religada no local pela equipe de campo. OS 19001.")],
    # 04/12/2026: abertas de desligamento com a linha fixa do Nexus ("..., em atendimento pelo COS") sem nenhuma
    # informação — o dono: "esse em ATENDIMENTO PELO COS não é legal, cade as informações?". Cada texto novo é o
    # que as notas da Ronda COS dizem (causa, OS, proteção, estado). Só troca a linha quando ela vem IGUAL.
    **{("Vertentes", _n(d)): [("Continuação: Inversor 1.8 desligado desde 24/05 às 10:45, em atendimento pelo COS.",
                               "Continuação: Inversor 1.8 desligado desde 24/05 às 10:45 por comprometimento da isolação nas fases do inversor (OS original 7071).")] for d in range(1, 30)},
    ("Vertentes", _n(30)): [("Continuação: Inversor 1.8 desligado desde 24/05 às 10:45, em atendimento pelo COS.",
                             "Continuação: Inversor 1.8 desligado desde 24/05 às 10:45 por comprometimento da isolação nas fases do inversor (OS original 7071)."),
                            ("Usina desligada desde 30/11 às 08:00, em atendimento pelo COS.",
                             "Usina desligada desde 30/11 às 08:00 por subtensão (proteção 27). Chave-faca com sinais de chamuscamento, suspeita de curto-circuito; chamado da concessionária 115983. OS 20869.")],
    **{("Vertentes", dt.date(2026, 12, d)): [("Continuação: Inversor 1.8 desligado desde 24/05 às 10:45, em atendimento pelo COS.",
                                               "Continuação: Inversor 1.8 desligado desde 24/05 às 10:45 por comprometimento da isolação nas fases do inversor (OS original 7071)."),
                                              ("Continuação: Usina desligada desde 30/11 às 08:00, em atendimento pelo COS.",
                                               "Continuação: Usina desligada desde 30/11 às 08:00 por subtensão (proteção 27). Chave-faca com sinais de chamuscamento, suspeita de curto-circuito; chamado da concessionária 115983. OS 20869.")] for d in range(1, 32)},
    **{("Santarém", _n(d)): [("Continuação: Inversor 2.7 desligado desde 12/07 às 06:00, em atendimento pelo COS.",
                              "Continuação: Inversor 2.7 desligado desde 12/07 às 06:00, sem comunicação via Fusion; inversor inoperante, aguardando peça (OS 16958).")] for d in range(1, 31)},
    **{("Santarém", dt.date(2026, 12, d)): [("Continuação: Inversor 2.7 desligado desde 12/07 às 06:00, em atendimento pelo COS.",
                                              "Continuação: Inversor 2.7 desligado desde 12/07 às 06:00, sem comunicação via Fusion; inversor inoperante, aguardando peça (OS 16958).")] for d in range(1, 32)},
    **{("Ipixuna", _n(d)): [("Continuação: Inversor 1.4 desligado desde 17/10 às 06:45, em atendimento pelo COS.",
                             "Continuação: Inversor 1.4 desligado desde 17/10 às 06:45, em curto; chamado de garantia aberto, aguardando garantia (OS 16726).")] for d in range(1, 31)},
    **{("Ipixuna", dt.date(2026, 12, d)): [("Continuação: Inversor 1.4 desligado desde 17/10 às 06:45, em atendimento pelo COS.",
                                             "Continuação: Inversor 1.4 desligado desde 17/10 às 06:45, em curto; chamado de garantia aberto, aguardando garantia (OS 16726).")] for d in range(1, 32)},
    **{("AP. do Taboado", _n(d)): [("Continuação: Inversor 1.3 desligado desde 19/10 às 10:20, em atendimento pelo COS.",
                                    "Continuação: Inversor 1.3 desligado desde 19/10 às 10:20 (sem OS).")] for d in range(1, 31)},
    **{("AP. do Taboado", dt.date(2026, 12, d)): [("Continuação: Inversor 1.3 desligado desde 19/10 às 10:20, em atendimento pelo COS.",
                                                    "Continuação: Inversor 1.3 desligado desde 19/10 às 10:20 (sem OS).")] for d in range(1, 32)},
    **{("Aparecida do Taboado", _n(d)): [("Continuação: Inversor 1.3 desligado desde 19/10 às 10:20, em atendimento pelo COS.",
                                          "Continuação: Inversor 1.3 desligado desde 19/10 às 10:20 (sem OS).")] for d in range(1, 31)},
    **{("Aparecida do Taboado", dt.date(2026, 12, d)): [("Continuação: Inversor 1.3 desligado desde 19/10 às 10:20, em atendimento pelo COS.",
                                                          "Continuação: Inversor 1.3 desligado desde 19/10 às 10:20 (sem OS).")] for d in range(1, 32)},
    ("Guatambu", _n(14)): [("Inversor 4.6 desligado desde 14/11 às 06:00, em atendimento pelo COS.",
                            "Inversor 4.6 desligado desde 14/11 às 06:00 devido a danos causados; inversores 4.7 e 4.8 em operação (OS 19551).")],
    **{("Guatambu", _n(d)): [("Continuação: Inversor 4.6 desligado desde 14/11 às 06:00, em atendimento pelo COS.",
                              "Continuação: Inversor 4.6 desligado desde 14/11 às 06:00 devido a danos causados; inversores 4.7 e 4.8 em operação (OS 19551).")] for d in range(15, 31)},
    **{("Guatambu", dt.date(2026, 12, d)): [("Continuação: Inversor 4.6 desligado desde 14/11 às 06:00, em atendimento pelo COS.",
                                              "Continuação: Inversor 4.6 desligado desde 14/11 às 06:00 devido a danos causados; inversores 4.7 e 4.8 em operação (OS 19551).")] for d in range(1, 32)},
    ("Vargem Grande", _n(17)): [("Inversor 1.12 desligado desde 17/11 às 14:15, em atendimento pelo COS.",
                                 "Inversor 1.12 desligado desde 17/11 às 14:15; inversor retirado e enviado para o fabricante, aguardando um novo (OS 19885).")],
    **{("Vargem Grande", _n(d)): [("Continuação: Inversor 1.12 desligado desde 17/11 às 14:15, em atendimento pelo COS.",
                                   "Continuação: Inversor 1.12 desligado desde 17/11 às 14:15; inversor retirado e enviado para o fabricante, aguardando um novo (OS 19885).")] for d in range(18, 31)},
    **{("Vargem Grande", dt.date(2026, 12, d)): [("Continuação: Inversor 1.12 desligado desde 17/11 às 14:15, em atendimento pelo COS.",
                                                   "Continuação: Inversor 1.12 desligado desde 17/11 às 14:15; inversor retirado e enviado para o fabricante, aguardando um novo (OS 19885).")] for d in range(1, 32)},
    ("Céu Azul", _n(19)): [("Inversor 1.2 desligado desde 19/11 às 07:10, em atendimento pelo COS.",
                            "Inversor 1.2 desligado desde 19/11 às 07:10; cabos substituídos e strings reconectadas, inversor em monitoramento (OS 19951).")],
    **{("Céu Azul", _n(d)): [("Continuação: Inversor 1.2 desligado desde 19/11 às 07:10, em atendimento pelo COS.",
                              "Continuação: Inversor 1.2 desligado desde 19/11 às 07:10; cabos substituídos e strings reconectadas, inversor em monitoramento (OS 19951).")] for d in range(20, 31)},
    **{("Céu Azul", dt.date(2026, 12, d)): [("Continuação: Inversor 1.2 desligado desde 19/11 às 07:10, em atendimento pelo COS.",
                                              "Continuação: Inversor 1.2 desligado desde 19/11 às 07:10; cabos substituídos e strings reconectadas, inversor em monitoramento (OS 19951).")] for d in range(1, 32)},
    **{("Aparecida 3", dt.date(2026, 12, d)): [("Continuação: Inversor 1.7 desligado desde 19/11 às 08:26, em atendimento pelo COS.",
                                                 "Continuação: Inversor 1.7 desligado desde 19/11 às 08:26; inversor queimado, chamado de garantia aberto com a Huawei (OS 19974).")] for d in range(1, 32)},
    # Céu Azul: a falha de comunicação 03/05–26/11 é só da ETM (estação meteorológica),
    # não da usina — remover a linha em todos os dias do período (pedido do dono, 04/12/2026).
    ("Céu Azul", dt.date(2026, 5, 3)): [("Perda de comunicação com a usina de 03/05 às 11:00 a 26/11 às 15:45 (207 dias e 4 h), sem impacto na geração. Causa: falha no equipamento de comunicação local da usina. Em 26/11 às 15:45, a comunicação foi restabelecida.", "")],
    **{("Céu Azul", dt.date(2026, 5, d)): [(_CAZ_ETM_CONT, "")] for d in range(4, 32)},
    **{("Céu Azul", dt.date(2026, 6, d)): [(_CAZ_ETM_CONT, "")] for d in range(1, 31)},
    **{("Céu Azul", dt.date(2026, 7, d)): [(_CAZ_ETM_CONT, "")] for d in range(1, 32)},
    **{("Céu Azul", dt.date(2026, 8, d)): [(_CAZ_ETM_CONT, "")] for d in range(1, 32)},
    **{("Céu Azul", dt.date(2026, 9, d)): [(_CAZ_ETM_CONT, "")] for d in range(1, 31)},
    **{("Céu Azul", _d(d)): [(_CAZ_ETM_CONT, "")] for d in range(1, 32)},
    **{("Céu Azul", _n(d)): [(_CAZ_ETM_CONT, "")] for d in range(1, 27)},
    # São Bento V: a MPA (OS 19435) alega parada total de 14 a 20/11, mas a usina gerou
    # nesse período — as perdas reais foram o desligamento da concessionária em 16-17/11
    # (OS 19658) e a atuação de proteção em 18-19/11 (OS 19901). Remover a linha da MPA
    # em todos os dias do período (pedido do dono, 04/12/2026). As duas formas do relato
    # (a antiga, que o Nexus já guardou, e a nova, depois da correção do impacto) são
    # removidas; a que não estiver no dia é inerte. A chave "São Bento 5" é rede de
    # segurança, caso o 5080 use o nome da plataforma.
    ("São Bento V", _n(14)): [("Manutenção programada de 14/11 às 14:55 a 20/11 às 20:52 (6 dias e 5 h). A usina voltou a gerar em 20/11 às 20:52, ao término da intervenção. OS 19435.", ""), ("Manutenção programada de 14/11 às 14:55 a 20/11 às 20:52 (6 dias e 5 h). Normalizada em 20/11 às 20:52. OS 19435.", "")],
    **{("São Bento V", _n(d)): [(_SBT_MPA_CONT, ""), (_SBT_MPA_CONT_NOVO, "")] for d in range(15, 21)},
    ("São Bento 5", _n(14)): [("Manutenção programada de 14/11 às 14:55 a 20/11 às 20:52 (6 dias e 5 h). A usina voltou a gerar em 20/11 às 20:52, ao término da intervenção. OS 19435.", ""), ("Manutenção programada de 14/11 às 14:55 a 20/11 às 20:52 (6 dias e 5 h). Normalizada em 20/11 às 20:52. OS 19435.", "")],
    **{("São Bento 5", _n(d)): [(_SBT_MPA_CONT, ""), (_SBT_MPA_CONT_NOVO, "")] for d in range(15, 21)},
}


# ── Novembro: clima e leitura da PV (02/12/2026) ──────────────────────────────────────────────────────────────────
# Da conferência PV × Grid de novembro (planilha do Levi de 27/11 e as pendências de 01/12): o dia em que a PV contou
# como saída a baixa geração por clima (irradiância baixa na estação da usina; ou, sem estação, a queda de todos os
# inversores juntos no supervisório e as usinas vizinhas) ou a leitura do logger (o contador de energia do supervisório
# mostra que o inversor gerou) leva o texto depois do comentário do dia, sem tirar nada. O dono, em 01/12/2026: com o
# tempo fechado a geração cai, a usina está disponível, e isso deve ser comunicado. A Linhares em 16/11 saiu daqui em 03/12: a
# Thopen apontou e a nota da OS 19542 confirma desligamento (falha intermitente por tensão desbalanceada da rede), cadastrado.
COMPLEMENTOS.update({
    ('Altair', _n(2)): ['Baixa geração por clima, com a usina disponível (não foi parada). Das 13:00 às 15:10 a irradiância na usina ficou em 46–55 W/m² (máx. do dia 1.069) e os 40 inversores entraram em espera. A OS 18294 (falha de comunicação) registra o mesmo.'],
    ('Altair', _n(5)): ['Baixa geração por clima, com a usina disponível (não foi parada). Um inversor da Altair 4 das 14:46 às 16:54 com 16–49 W/m² (máx. 589). No supervisório ele gerou como os outros.'],
    ('Alto Paraná 1', _n(30)): ['Baixa geração por clima, com a usina disponível (não foi parada). Temporal na tarde de 30/11: no supervisório a usina caiu aos poucos, com todos os inversores juntos, de 1.364 kW às 14h para 10 kW às 16:30 e zerou às 16:45.'],
    ('Alto Paraná 2', _n(7)): ['Baixa geração provavelmente por clima, com a usina disponível (a usina não tem estação de irradiância). Temporal da tarde de 07/11 no Paraná: os 8 inversores zeraram das 14:59 às 15:57. A estação da usina não mede; nas vizinhas (Nova Londrina, Sarandi, Cambé) a irradiância caiu para 1–46 W/m² na mesma hora.'],
    ('Alto Paraná 2', _n(30)): ['Baixa geração por clima, com a usina disponível (não foi parada). Temporal na tarde de 30/11: no supervisório a usina caiu aos poucos de 943 kW às 14h para 8 kW às 16:30.'],
    ('Barretos', _n(2)): ["Baixa geração por clima, com a usina disponível (não foi parada). Chuva: das 14:03 às 15:44 a irradiância ficou em 15 W/m² (máx. 1.116). A OS 18299 diz 'standby devido chuvas'."],
    ('Barretos', _n(11)): ['Leitura da PV, não parada. A PV zerou 10 inversores das 08:30 às 14:51 com sol (710 W/m²), mas no supervisório eles geraram (78% ou mais da mediana). O COS registrou falta de comunicação (OS 19184 e 19268).'],
    ('Barretos', _n(12)): ['Leitura da PV, não parada. A PV zerou o SKID 2 das 08:30 às 11:28 com sol (680 W/m²), mas no supervisório os inversores geraram. O COS registrou falta de comunicação do SKID 2 (OS 19336).'],
    ('Belo Jardim', _n(5)): ['Baixa geração por clima, com a usina disponível (não foi parada). A parada das 11:37 às 12:20 está registrada (OS 18623). O resto é o fim da tarde: das 16:40 às 17:30 a irradiância caiu para 89 W/m² (máx. 1.067).'],
    ('Brodowski', _n(29)): ['Leitura da PV, não parada. Falta de comunicação dos inversores 1.1 a 1.8 e 1.10 (cabos de comunicação invertidos, OS 20838); a geração não parou, segundo a OS. A PV contou os 9 como geração zerada de 08:30 a 11:14.'],
    ('Caicó', _n(1)): ['A PV Operation mostrou inversores da Caicó 1.1 com geração zerada o dia todo, mas o contador de energia do supervisório mostra os 4 inversores gerando 85% ou mais da mediana: a cabine 1 estava sem comunicação (18/08 a 06/11). A perda vem da leitura da PV.'],
    ('Caicó', _n(2)): ['A PV Operation mostrou inversores da Caicó 1.1 com geração zerada o dia todo, mas o contador de energia do supervisório mostra os 4 inversores gerando 85% ou mais da mediana: a cabine 1 estava sem comunicação (18/08 a 06/11). A perda vem da leitura da PV.'],
    ('Caicó', _n(3)): ['A PV Operation mostrou inversores da Caicó 1.1 com geração zerada o dia todo, mas o contador de energia do supervisório mostra os 4 inversores gerando 85% ou mais da mediana: a cabine 1 estava sem comunicação (18/08 a 06/11). A perda vem da leitura da PV.'],
    ('Caicó', _n(4)): ['A PV Operation mostrou inversores da Caicó 1.1 com geração zerada o dia todo, mas o contador de energia do supervisório mostra os 4 inversores gerando 85% ou mais da mediana: a cabine 1 estava sem comunicação (18/08 a 06/11). A perda vem da leitura da PV.'],
    ('Caicó', _n(5)): ['A PV Operation mostrou inversores da Caicó 1.1 com geração zerada o dia todo, mas o contador de energia do supervisório mostra os 4 inversores gerando 85% ou mais da mediana: a cabine 1 estava sem comunicação (18/08 a 06/11). A perda vem da leitura da PV.'],
    ('Caicó', _n(6)): ['A PV Operation mostrou inversores da Caicó 1.1 com geração zerada o dia todo, mas o contador de energia do supervisório mostra os 4 inversores gerando 85% ou mais da mediana: a cabine 1 estava sem comunicação (18/08 a 06/11). A perda vem da leitura da PV.'],
    ('Cambé', _n(2)): ['Baixa geração por clima, com a usina disponível (não foi parada). A parada da noite está registrada até 08:40. Depois a geração ficou zerada até 12:07 por clima: irradiância de 55 W/m² (máx. do dia 201).'],
    ('Cambé', _n(5)): ['Baixa geração provavelmente por clima, com a usina disponível (a usina não tem estação de irradiância). Manhã escura: 5 inversores só partiram entre 09:19 e 09:40, com a usina gerando 6% da máxima do dia; no mesmo dia Sarandi e Sapopema também partiram tarde. Sem estação de irradiância.'],
    ('Cambé', _n(7)): ['Baixa geração provavelmente por clima, com a usina disponível (a usina não tem estação de irradiância). Temporal da tarde de 07/11: a usina zerou a partir das 15:46, gerando 6% da máxima na hora anterior. A estação da usina não mede; nas vizinhas, 1–31 W/m².'],
    ('Ceilândia 1', _n(11)): ['Baixa geração por clima, com a usina disponível (não foi parada). 5 inversores da Ceilândia 1.3 das 15:06 às 16:02 com 113 W/m² (máx. 913).'],
    ('Ceilândia 1', _n(25)): ['Baixa geração por clima, com a usina disponível (não foi parada). O inversor 3.7 está registrado (OS 20485). Os 8 inversores da Ceilândia 1.3 das 14:01 às 15:31 foram clima: 95 W/m² (máx. 1.131).'],
    ('Cidade Gaucha', _n(2)): ['Baixa geração por clima, com a usina disponível (não foi parada). O COS registrou 4 inversores offline a partir das 13:15 (OS 18298). A PV zerou 9 inversores das 13:10 às 17:30 com 30 W/m² (máx. 793): clima, usina disponível.'],
    ('Cidade Gaucha', _n(30)): ['Baixa geração por clima, com a usina disponível (não foi parada). Temporal na tarde de 30/11: no supervisório a usina caiu aos poucos de 2.259 kW às 14h para 18 kW às 15:30, com todos os inversores juntos.'],
    ('Colorado 2', _n(7)): ['Baixa geração por clima, com a usina disponível (não foi parada). Temporal: os 3 inversores das 15:25 às 15:40 sem luz (irradiância zero).'],
    ('Colorado 2', _n(19)): ['Baixa geração por clima, com a usina disponível (não foi parada). Um inversor das 16:25 às 16:45 com 78 W/m² (máx. 784).'],
    ('Céu Azul', _n(2)): ['Baixa geração provavelmente por clima, com a usina disponível (a usina não tem estação de irradiância). Dia muito escuro: a usina gerou no máximo 91 kW (menos de 10% de um dia de sol). O COS registrou os inversores 1.2 e 3.1 offline (OS 18284, com nota de clima); o 1.5 parou das 13:12 às 17:01 pelo mesmo motivo. Sem estação de irradiância.'],
    ('Céu Azul', _n(5)): ['Baixa geração provavelmente por clima, com a usina disponível (a usina não tem estação de irradiância). Manhã escura: às 08:30 a usina gerava 5% da máxima do dia, e 4 inversores só partiram entre 09:54 e 10:55. Sem estação de irradiância.'],
    ('Céu Azul', _n(7)): ['Baixa geração provavelmente por clima, com a usina disponível (a usina não tem estação de irradiância). Temporal de 07/11: os 24 inversores zeraram das 10:25 às 10:58 e das 11:11 às 11:31, e vários só voltaram à tarde; a usina gerou no máximo um terço do normal no dia. A OS 18818 tem nota de clima. Sem estação de irradiância.'],
    ('Diamantino', _n(28)): ['Baixa geração por clima, com a usina disponível (não foi parada). Fim do dia com pouca luz: no supervisório a geração caiu aos poucos (137 kW às 16:45, 48 kW às 17:00) e os inversores seguiram ligados até 17:00.'],
    ('Fernandópolis', _n(2)): ['Baixa geração provavelmente por clima, com a usina disponível (a usina não tem estação de irradiância). Temporal: das 14:33 às 17:30 o sensor marcou leitura negativa (sem luz) e, na hora anterior, 51 W/m² (máx. 956); a usina gerava 9% da máxima.'],
    ('Fernandópolis', _n(17)): ['Baixa geração provavelmente por clima, com a usina disponível (a usina não tem estação de irradiância). Temporal: das 13:50 às 16:14 o sensor marcou leitura negativa (sem luz) e, na hora anterior, 45 W/m² (máx. 1.065); a usina gerava 6% da máxima.'],
    ('Indaiatuba', _n(7)): ['Baixa geração por clima, com a usina disponível (não foi parada). Das 14:20 às 15:45 a irradiância ficou em 19 W/m² (máx. 926). A OS 18837 (falha de comunicação) tem nota de clima.'],
    ('Indaiatuba', _n(18)): ['Baixa geração por clima, com a usina disponível (não foi parada). O inversor 1.4 está registrado até 09:15 (OS 19822). O fim do dia (16:49–17:30) foi clima: 3–4 W/m².'],
    ('Jucurutu', _n(9)): ['Baixa geração provavelmente por clima, com a usina disponível (a usina não tem estação de irradiância). 2 inversores das 15:03 às 15:27 com a usina gerando 13% da máxima (dia nublado); no supervisório todos geraram. Sem estação de irradiância.'],
    ('Linhares', _n(10)): ['Baixa geração provavelmente por clima, com a usina disponível (a usina não tem estação de irradiância). Dia escuro (no máximo 40% da geração de um dia de sol) com quedas de 10 a 15 min. Sem estação de irradiância.'],
    ('Linhares', _n(12)): ['Baixa geração provavelmente por clima, com a usina disponível (a usina não tem estação de irradiância). Fim do dia: os 4 inversores zeraram às 17:00 com a usina gerando 2% da máxima. Sem estação de irradiância.'],
    ('Lyon', _n(15)): ['Baixa geração por clima, com a usina disponível (não foi parada). Fim da tarde: das 16:45 às 17:30 a irradiância ficou em 1–5 W/m² (máx. 1.405).'],
    ('Mandaguaçu', _n(30)): ['Baixa geração por clima, com a usina disponível (não foi parada). Temporal na tarde de 30/11: no supervisório a usina caiu aos poucos, com todos os inversores juntos, de 415 kW (Mandaguaçu 1) às 14h para 3 kW às 16h.'],
    ('Monte Aprazível', _n(2)): ['Baixa geração provavelmente por clima, com a usina disponível (a usina não tem estação de irradiância). A usina zerou das 12:30 às 15:10, com a geração da hora anterior abaixo de 1% da máxima, no mesmo temporal que parou a Altair (46–55 W/m², 13:00–15:10). Sem estação de irradiância.'],
    ('Nova Londrina', _n(1)): ['Baixa geração por clima, com a usina disponível (não foi parada). Fim do dia: as duas usinas zeraram às 17:12–17:16 com 0 W/m².', 'Nova Londrina 2, inversor 3: a PV Operation mostrou potência zerada, mas o contador de energia do supervisório mostra que ele gerou 90% ou mais da mediana dos outros inversores. A perda vem da leitura da PV: o inversor tem falha de comunicação em tratamento (OS 19685).'],
    ('Nova Londrina', _n(3)): ['Nova Londrina 2, inversor 3: a PV Operation mostrou potência zerada, mas o contador de energia do supervisório mostra que ele gerou 90% ou mais da mediana dos outros inversores. A perda vem da leitura da PV: o inversor tem falha de comunicação em tratamento (OS 19685).'],
    ('Nova Londrina', _n(4)): ['Nova Londrina 2, inversor 3: a PV Operation mostrou potência zerada, mas o contador de energia do supervisório mostra que ele gerou 90% ou mais da mediana dos outros inversores. A perda vem da leitura da PV: o inversor tem falha de comunicação em tratamento (OS 19685).'],
    ('Nova Londrina', _n(5)): ['Nova Londrina 2, inversor 3: a PV Operation mostrou potência zerada, mas o contador de energia do supervisório mostra que ele gerou 90% ou mais da mediana dos outros inversores. A perda vem da leitura da PV: o inversor tem falha de comunicação em tratamento (OS 19685).'],
    ('Nova Londrina', _n(6)): ['Nova Londrina 2, inversor 3: a PV Operation mostrou potência zerada, mas o contador de energia do supervisório mostra que ele gerou 90% ou mais da mediana dos outros inversores. A perda vem da leitura da PV: o inversor tem falha de comunicação em tratamento (OS 19685).'],
    ('Nova Londrina', _n(7)): ['Baixa geração por clima, com a usina disponível (não foi parada). Temporal: 14:03–15:03 com 31 W/m² (o COS registrou como parada, OS 18830 e 18832) e 16:31–17:30 com 1 W/m², nas duas usinas.', 'Nova Londrina 2, inversor 3: a PV Operation mostrou potência zerada, mas o contador de energia do supervisório mostra que ele gerou 90% ou mais da mediana dos outros inversores. A perda vem da leitura da PV: o inversor tem falha de comunicação em tratamento (OS 19685).'],
    ('Nova Londrina', _n(8)): ['Nova Londrina 2, inversor 3: a PV Operation mostrou potência zerada, mas o contador de energia do supervisório mostra que ele gerou 90% ou mais da mediana dos outros inversores. A perda vem da leitura da PV: o inversor tem falha de comunicação em tratamento (OS 19685).'],
    ('Nova Londrina', _n(9)): ['Nova Londrina 2, inversor 3: a PV Operation mostrou potência zerada, mas o contador de energia do supervisório mostra que ele gerou 90% ou mais da mediana dos outros inversores. A perda vem da leitura da PV: o inversor tem falha de comunicação em tratamento (OS 19685).'],
    ('Nova Londrina', _n(10)): ['Nova Londrina 2, inversor 3: a PV Operation mostrou potência zerada, mas o contador de energia do supervisório mostra que ele gerou 90% ou mais da mediana dos outros inversores. A perda vem da leitura da PV: o inversor tem falha de comunicação em tratamento (OS 19685).'],
    ('Nova Londrina', _n(14)): ['Nova Londrina 2, inversor 3: a PV Operation mostrou potência zerada, mas o contador de energia do supervisório mostra que ele gerou 90% ou mais da mediana dos outros inversores. A perda vem da leitura da PV: o inversor tem falha de comunicação em tratamento (OS 19685).'],
    ('Nova Londrina', _n(16)): ['Nova Londrina 2, inversor 3: a PV Operation mostrou potência zerada, mas o contador de energia do supervisório mostra que ele gerou 90% ou mais da mediana dos outros inversores. A perda vem da leitura da PV: o inversor tem falha de comunicação em tratamento (OS 19685).'],
    ('Nova Londrina', _n(17)): ['Nova Londrina 2, inversor 3: a PV Operation mostrou potência zerada, mas o contador de energia do supervisório mostra que ele gerou 90% ou mais da mediana dos outros inversores. A perda vem da leitura da PV: o inversor tem falha de comunicação em tratamento (OS 19685).'],
    ('Nova Londrina', _n(20)): ['Nova Londrina 2, inversor 3: a PV Operation mostrou potência zerada, mas o contador de energia do supervisório mostra que ele gerou 90% ou mais da mediana dos outros inversores. A perda vem da leitura da PV: o inversor tem falha de comunicação em tratamento (OS 19685).'],
    ('Nova Londrina', _n(26)): ['Nova Londrina 2, inversor 3: a PV Operation mostrou potência zerada, mas o contador de energia do supervisório mostra que ele gerou 90% ou mais da mediana dos outros inversores. A perda vem da leitura da PV: o inversor tem falha de comunicação em tratamento (OS 19685).'],
    ('Nova Londrina', _n(28)): ['Nova Londrina 2, inversor 3: a PV Operation mostrou potência zerada, mas o contador de energia do supervisório mostra que ele gerou 90% ou mais da mediana dos outros inversores. A perda vem da leitura da PV: o inversor tem falha de comunicação em tratamento (OS 19685).'],
    ('Nova Londrina', _n(29)): ['Nova Londrina 2, inversor 3: a PV Operation mostrou potência zerada, mas o contador de energia do supervisório mostra que ele gerou 90% ou mais da mediana dos outros inversores. A perda vem da leitura da PV: o inversor tem falha de comunicação em tratamento (OS 19685).'],
    ('Ouro Branco', _n(6)): ['Baixa geração por clima, com a usina disponível (não foi parada). Fim do dia: os inversores zeraram às 17:15–17:20 com 0–1 W/m².'],
    ('Paranavaí', _n(1)): ['Baixa geração provavelmente por clima, com a usina disponível (a usina não tem estação de irradiância). Fim da tarde: 3 inversores zeraram um a um de 16:54 às 17:30, como acontece com nuvem; a estação da usina não mede, e na Nova Londrina, ao lado, a irradiância era 0 W/m² às 17:16.'],
    ('Paranavaí', _n(30)): ['Baixa geração por clima, com a usina disponível (não foi parada). Temporal na tarde de 30/11: no supervisório a usina caiu de 471 kW às 14h para 5 kW às 15h, teve um repique e zerou às 16:15, com todos os inversores juntos.'],
    ('Pharma II', _n(7)): ['Baixa geração por clima, com a usina disponível (não foi parada). Temporal: das 15:31 às 17:30 a irradiância ficou em 2–7 W/m² (máx. 985).'],
    ('Pharma III', _n(7)): ['Baixa geração por clima, com a usina disponível (não foi parada). Temporal: das 15:31 às 17:30 a irradiância ficou em 2–7 W/m² (máx. 985).'],
    ('Pharma IV', _n(7)): ['Baixa geração por clima, com a usina disponível (não foi parada). Temporal: das 15:31 às 17:30 a irradiância ficou em 2–7 W/m² (máx. 985).'],
    ('Poconé 1', _n(18)): ['Baixa geração por clima, com a usina disponível (não foi parada). Manhã de chuva: das 08:30 às 09:02 a irradiância ficou em 5 W/m² (máx. 651) e os inversores só partiram entre 08:25 e 09:01. A OS 19824 (falha de comunicação) tem nota de clima.'],
    ('Primavera', _n(12)): ['Baixa geração provavelmente por clima, com a usina disponível (a usina não tem estação de irradiância). 2 inversores das 15:15 às 15:30 com a usina gerando 1% da máxima. Sem estação de irradiância.'],
    ('Rondonópolis', _n(12)): ['Baixa geração provavelmente por clima, com a usina disponível (a usina não tem estação de irradiância). Manhã escura: 4 inversores só partiram às 08:50, com a usina gerando 11% da máxima. Sem estação de irradiância.'],
    ('Santo Antonio da Platina', _n(7)): ['Baixa geração por clima, com a usina disponível (não foi parada). 2 inversores das 16:10 às 17:30 com 7 W/m² (máx. 982).'],
    ('Sapopema', _n(4)): ['Baixa geração por clima, com a usina disponível (não foi parada). Fim do dia: 3 inversores zeraram às 16:14 com 3 W/m² (máx. 958).'],
    ('Sapopema', _n(5)): ['Baixa geração provavelmente por clima, com a usina disponível (a usina não tem estação de irradiância). Manhã escura: 14 inversores só partiram às 08:40, com a usina gerando 0,2% da máxima; no supervisório a energia do dia foi normal em todos. Sem estação de irradiância.'],
    ('Sapopema', _n(7)): ['Baixa geração por clima, com a usina disponível (não foi parada). 5 inversores das 14:01 às 14:28 com 11 W/m² (máx. 786).'],
    ('Sarandi', _n(5)): ['Baixa geração provavelmente por clima, com a usina disponível (a usina não tem estação de irradiância). Manhã escura: os 40 inversores zeraram e voltaram aos poucos (07:26–08:23 e 08:28–09:26), como acontece com nuvem, e não de uma vez, como numa falta de energia; a usina gerava 3% da máxima. No mesmo dia Cambé e Sapopema partiram tarde. Sem estação de irradiância.'],
    ('Sarandi', _n(7)): ['Baixa geração por clima, com a usina disponível (não foi parada). Temporal: das 13:23 às 14:17 com 196 W/m² (antes, 409) e das 15:03 às 17:30 com 4 W/m² (máx. 922).'],
    ('São Bento do Una', _n(16)): ['Baixa geração por clima, com a usina disponível (não foi parada). Fim do dia: os 9 inversores zeraram às 17:18 com 0 W/m².'],
    ('Vertentes', _n(11)): ['Leitura da PV, não parada. A PV zerou os 10 inversores o dia todo com sol (640 W/m²), mas no supervisório 9 geraram normalmente; só o 1.8 está parado (aberto desde maio, OS 16495).'],
})

# ── Santo Anastácio: leitura da PV, não parada (01/12/2026) ───────────────────────────────────────────────────────────
# A PV zerava um ou dois inversores (1.1 e 1.3) por minutos a horas, quase todo dia. O dono, no Teams, em 30/11/2026: "O inversor
# teve geração, no entanto, o logger dessa usina tava apresentando uma instabilidade e sinalizava como se o inversor tivesse
# desligado" (o mesmo da Córrego do Sapucaia). O contador de energia do supervisório (coletor SAAN) confirma: nos dias
# abaixo, os 10 inversores geraram 90% ou mais da mediana (em 20 e 26/10 a PV dava o 1.1 e o 1.3 parados das 09:30 às
# 15:30, o que seria ~30%). Os 23 cadastros retroativos de outubro (25/11) eram esse artefato. O dia inteiro leva este
# texto, no lugar de qualquer outro (`SUBSTITUI`): o relato do COS desses dias vinha dos cadastros errados.
_STA_LEITURA = ("A PV Operation mostrou potência zerada em um ou dois inversores ao longo do dia, mas o contador de energia do "
                "supervisório mostra que os 10 inversores geraram normalmente (90% ou mais da mediana dos outros). O logger "
                "da usina estava com instabilidade e sinalizava os inversores como desligados: a perda vem da leitura da PV.")
for _k, _ls in COMENTARIOS.items():
    COMENTARIOS[_k] = [_STA_LEITURA if x == "<STA>" else x for x in _ls]
SUBSTITUI = {
    **{("Santo Anastácio", _d(d)): [_STA_LEITURA] for d in (19, 20, 21, 24, 26, 28, 31)},
    **{("Santo Anastácio", _n(d)): [_STA_LEITURA] for d in (1, 3, 4, 6, 7, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20,
                                                       27, 28, 29, 30)},   # 27 a 30/11: as pendências do Levi de 01/12
    # 03/12/2026: as 22 janelas por inversor da Ronda COS geravam 22 parágrafos na tabela do dia; o texto resume as quedas
    # mantendo os registros individuais no banco para o cálculo da disponibilidade.
    ("Linhares", _n(16)): [
        "Desligamentos intermitentes nos inversores 1.1 a 1.4 entre 07:30 e 14:25 "
        "(1.1: 5 quedas de 07:30 a 13:55; 1.2: 8 quedas de 07:45 a 14:25; "
        "1.3: 6 quedas de 07:30 a 13:45; 1.4: 7 quedas de 07:45 a 13:45). "
        "Causa: tensão desbalanceada na rede elétrica, com chamados abertos com a concessionária (OS 19542)."
    ],
    # 04/12/2026: Ouro Branco II, 28/11 - a OS 20796 foi apagada da plataforma, mas o comentario dela continua no
    # fato_comentario_dia do Nexus (o Andamento nao devolve ocorrencia apagada na API de normalizacoes, entao o Nexus
    # nunca fica sabendo da exclusao); a causa e os protocolos so existiam nela. O texto abaixo vale sozinho no dia.
    ("Ouro Branco II", _n(28)): [
        "Inversor 2.1, Inversor 2.6, Inversor 2.8 e Inversor 2.9 desligados de 28/11 às 09:40 a 28/11 às 15:05 "
        "(5 h 25 min). Causa: oscilação na rede da concessionária, que provocou falhas de subtensão e funcionamento "
        "intermitente dos inversores; foram abertos os protocolos nº 8009526126 e 8009527683."
    ],
    # 04/12/2026: o mesmo vale para as outras partes de Ouro Branco em 28/11 - a linha da OS 20796 apagada (que
    # cobria tambem PECN3, CABN4 e PECN5) e a da OS 20790 apagada (CABN4) continuam no comentario do Nexus.
    ("Ouro Branco III", _n(28)): [
        "Inversor 3.2 e Inversor 3.3 desligados de 28/11 às 08:20 a 28/11 às 15:05 "
        "(6 h 45 min). Causa: oscilação na rede da concessionária, que provocou falhas de subtensão e funcionamento "
        "intermitente dos inversores; foram abertos os protocolos nº 8009526126 e 8009527683."
    ],
    ("Ouro Branco IV", _n(28)): [
        "Cabine 4 desligada de 28/11 às 05:00 a 28/11 às 08:15 (3 h 15 min). Causa: oscilação na rede da "
        "concessionária, que provocou falhas de subtensão e funcionamento intermitente dos inversores; foram abertos os "
        "protocolos nº 8009526126 e 8009527683.",
        "Inversor 4.1 desligado de 28/11 às 10:05 a 28/11 às 14:15 (4 h 10 min).",
    ],
    ("Ouro Branco V", _n(28)): [
        "Inversor 5.1 e Inversor 5.2 desligados de 28/11 às 08:20 a 28/11 às 14:30 (6 h 10 min). Causa: "
        "oscilação na rede da concessionária, que provocou falhas de subtensão e funcionamento intermitente dos "
        "inversores; foram abertos os protocolos nº 8009526126 e 8009527683.",
        "Inversor 5.4 desligado de 28/11 às 09:25 a 28/11 às 11:55 (2 h 30 min).",
    ],
    # 04/12/2026: Belo Jardim 1, 01/11 - o relato do Nexus dizia so "Causa: falha em equipamento da usina";
    # a OS 18245 informa que foi desligamento do QGBT por temperatura do transformador.
    ("Belo Jardim", _n(1)): [
        "Usina desligada de 01/11 às 11:09 a 01/11 às 13:08 (1 h 59 min). Causa: desligamento do QGBT devido à "
        "temperatura do transformador. A usina voltou a gerar em 01/11 às 13:08, religada no local pela equipe de "
        "campo. OS 18245."
    ],
    # 04/12/2026: Segredo, 01/11 - o comentário do Nexus ("relé sinalizando disjuntor aberto, sem trip; 01/11")
    # vinha sem horário e sem solução; o dono pediu para tirar o comentário e deixar só a ocorrência, que foi
    # normalizada com religamento local. O texto abaixo vale sozinho no dia.
    ("Segredo", _n(1)): [
        "Inversor 1.3 desligado de 01/11 às 10:20 a 01/11 às 13:30 (3 h 10 min). Causa: relé sinalizando disjuntor "
        "aberto, sem trip. Normalizado com religamento local; voltou a gerar em 01/11 às 13:30.",
        "Inversor 1.4 desligado de 01/11 às 10:20 a 01/11 às 13:30 (3 h 10 min). Causa: relé sinalizando disjuntor "
        "aberto, sem trip. Normalizado com religamento local; voltou a gerar em 01/11 às 13:30.",
        "Inversor 1.5 desligado de 01/11 às 10:20 a 01/11 às 13:30 (3 h 10 min). Causa: relé sinalizando disjuntor "
        "aberto, sem trip. Normalizado com religamento local; voltou a gerar em 01/11 às 13:30.",
    ],
    # 04/12/2026: Ouro Branco III, 21 e 29/11 - o inversor 3.2 foi cadastrado retroativamente (ocorrências
    # 8ca23a79 e 8b2a76a7, sem OS), mas o comentário não apareceu no dashboard. O texto abaixo vale sozinho no dia.
    ("Ouro Branco III", _n(21)): [
        "Inversor 3.2 desligado de 21/11 às 09:05 a 21/11 às 13:05 (4 h 00 min). O Inversor 3.2 voltou a gerar em 21/11 às 13:05."
    ],
    ("Ouro Branco III", _n(29)): [
        "Inversor 3.2 desligado de 29/11 às 10:55 a 29/11 às 13:35 (2 h 40 min). O Inversor 3.2 voltou a gerar em 29/11 às 13:35."
    ],
    # 04/12/2026: Nova Iguaçu, 03 a 09/11 - os 3 desligamentos foram cadastrados retroativamente (ocorrências
    # c54b5818, bb2abb55 e b86baa46, sem OS), mas o comentário não apareceu no dashboard. O texto abaixo vale sozinho no dia.
    ("Nova Iguaçu", _n(3)): [
        "Usina desligada de 03/11 às 06:20 a 03/11 às 17:25 (11 h 05 min). A usina voltou a gerar em 03/11 às 17:25."
    ],
    ("Nova Iguaçu", _n(4)): [
        "Usina desligada de 04/11 às 20:25 a 05/11 às 08:45 (12 h 20 min). A usina voltou a gerar em 05/11 às 08:45."
    ],
    ("Nova Iguaçu", _n(5)): [
        "Continuação: Usina desligada de 04/11 às 20:25 a 05/11 às 08:45."
    ],
    ("Nova Iguaçu", _n(7)): [
        "Usina desligada de 07/11 às 15:00 a 09/11 às 12:25 (1 dia e 21 h). A usina voltou a gerar em 09/11 às 12:25."
    ],
    ("Nova Iguaçu", _n(8)): [
        "Continuação: Usina desligada de 07/11 às 15:00 a 09/11 às 12:25."
    ],
    ("Nova Iguaçu", _n(9)): [
        "Continuação: Usina desligada de 07/11 às 15:00 a 09/11 às 12:25."
    ],
}


def _chave(nome):
    s = unicodedata.normalize("NFKD", str(nome or "")).encode("ascii", "ignore").decode()
    s = " ".join(s.lower().split())
    return {"santo antonio do platina": "santo antonio da platina",   # os dois nomes do 5080
            "aparecida iii": "aparecida 3", "guaratingueta 5": "guaratingueta v"}.get(s, s)


_POR_USINA = {}
for (_u, _dia), _linhas in COMENTARIOS.items():
    _POR_USINA.setdefault(_chave(_u), {})[_dia] = list(_linhas)


_COMPL_POR_USINA = {}
for (_u, _dia), _linhas in COMPLEMENTOS.items():
    _COMPL_POR_USINA.setdefault(_chave(_u), {})[_dia] = list(_linhas)


def por_dia(nome, ano, mes):
    """{dia: [linhas]} da usina no mês; {} sem texto. Cópias (a tela pode mexer na lista)."""
    return {d: list(v) for d, v in (_POR_USINA.get(_chave(nome)) or {}).items() if (d.year, d.month) == (ano, mes)}


def complementos(nome, ano, mes):
    """{dia: [linhas]} que vão DEPOIS do comentário do dia (o do COS fica inteiro); {} sem texto."""
    return {d: list(v) for d, v in (_COMPL_POR_USINA.get(_chave(nome)) or {}).items() if (d.year, d.month) == (ano, mes)}


_TROCAS_POR_USINA = {}
for (_u, _dia), _pares in TROCAS.items():
    _TROCAS_POR_USINA.setdefault(_chave(_u), {})[_dia] = list(_pares)


def trocas(nome, ano, mes):
    """{dia: [(linha do Nexus, linha nova)]} da usina no mês; {} sem troca."""
    return {d: list(v) for d, v in (_TROCAS_POR_USINA.get(_chave(nome)) or {}).items() if (d.year, d.month) == (ano, mes)}


_SUBST_POR_USINA = {}
for (_u, _dia), _linhas in SUBSTITUI.items():
    _SUBST_POR_USINA.setdefault(_chave(_u), {})[_dia] = list(_linhas)


def substituicoes(nome, ano, mes):
    """{dia: [linhas]} que valem SOZINHAS no dia, no lugar de qualquer outro comentário; {} sem texto."""
    return {d: list(v) for d, v in (_SUBST_POR_USINA.get(_chave(nome)) or {}).items() if (d.year, d.month) == (ano, mes)}
