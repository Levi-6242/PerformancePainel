# -*- coding: utf-8 -*-
"""scadaGridco — o supervisório da Automação Grid Co. como fonte de strings (06/10/2026).

Levi: "OS para tempo real e histórico das UFVs da Green Yellow", com as usinas "separe green yellow e sal energia",
"igual às outras fontes" e histórico "só até 45 dias" (é o que a API guarda). Documento da Automação: "API do
scadaGridco — como puxar os dados". Só GET, cabeçalho `X-API-Key`, JSON; sem token ou com token errado ela responde
302 para o login.

Duas famílias de leitura (MQTT e Modbus), uma fonte por cliente:
- **GreenYellow** chega por gateway MQTT: `/api/mqtt/<usina>` (último pacote de cada inversor) e `/api/telemetria`
  (histórico, ~1 registro por minuto por inversor). Ponto de string no gateway antigo `string_current_NN`, no novo
  `string_N_current`.
- **Sal Energia** é Modbus: `/api/inversores/<usina>` (leitura atual) e `/api/dados/string` (histórico de 5 min, uma
  linha por string). Em 06/10/2026 as cinco estavam com `read_error: TimeoutError` desde pelo menos 17/09 — o
  supervisório não lê os inversores, e a usina aparece sem comunicação, que é o que ela está para ele. O nome dos campos
  Modbus foi conferido na Boa Esperança do Sul, Modbus e lendo (`string_NN_i`, `active_power_w`, `daily_energy_kwh`).
- **Apolo** (29/10/2026) chega pelo mesmo gateway MQTT da GreenYellow: a Rio do Peixe I e II, a Gravatá II e a Iramaia
  II, na lista abaixo com o de-para; usina nova do cliente entra pela descoberta.
- **Trackers** (03/11/2026): `/api/trackers/<usina>` (o agora) e `/api/trackers/<usina>/historico` (a curva do dia), por
  usina — ver a seção "Trackers" abaixo.

Regras da Automação que este módulo segura: uma chamada por vez (o mesmo servidor opera as usinas, lendo relés e
inversores em tempo real — `_LOCK`), busca incremental (`apos_ts`), `communication_fault` 192 = leitura boa, nulo não é
zero e lacuna é sem comunicação. `data_hora` é a hora local das usinas (UTC−3, o Nordeste não tem horário de verão) e
`ts` é epoch. O token mora no tokens.txt (`SCADAGRIDCO_URL`, `SCADAGRIDCO_TOKEN`), nunca no código.

Puro onde dá (leitura dos pacotes, curva, de-para): a rede entra só por `get()`.
"""
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from datas import ler_data

import requests

import compacto

TZ = timezone(timedelta(hours=-3))
COM_OK = 192                     # communication_fault da leitura boa (28 = ruim)
TIMEOUT_S = 60
LIMITE = 5000                    # registros por página (a doc pede 5.000 a 20.000)

# ── Usinas e de-para dos inversores ─────────────────────────────────────────────────────────────────────────────────
# id = a chave da usina no scadaGridco; usina = o nome do cadastro (aba Equipamentos/Info Geral do BD_Performance).
# `inversores` = {equipamento do scadaGridco: inversor do cadastro}. Na GreenYellow ele foi fechado POR VALOR, a energia do
# dia de cada equipamento contra o kWh diário da aba de 27 a 30/09/2026: na Irecê 2 a ordem NÃO é a do cadastro (o 4 é
# o Inversor 1.8, o 7 é o 1.4); o 7 bateu em 3 dos 4 dias ao centésimo, e no 29/09 o contador dele amanheceu com o
# valor da véspera. A Demerval Lobão tem só a UG 01 no scadaGridco (12 de 20 inversores, 3.246 de 5.410 kWp): o 1 a 12
# batem com o Inversor 1.1 a 1.12. Desde 04/11/2026 a UG 02 também vem (ver `apelidos`, abaixo).
# Sal Energia: `None` = pela ORDEM do cadastro (slave 1 = o 1º inversor). PROVISÓRIO: sem uma leitura sequer não há
# como fechar por valor — confirmar quando o supervisório voltar a ler os inversores.
FONTES = {
    "greenyellow": {
        "rotulo": "GreenYellow",
        "via": "mqtt",
        "usinas": [
            # O SUPERVISÓRIO RENOMEOU os inversores de "N" para "inversor-NN" (Demerval em 04/11/2026, Irecê 2 em 05/11) e
            # o de-para, que esperava "N", não casava com nenhum: as duas saíam com ZERO inversor no tempo real (Levi,
            # 17/11/2026: "As strings de demerval e irece 2 não estão aparecendo?"). `apelidos` = {nome no supervisório:
            # a chave do equipamento AQUI}: a chave continua "N" de propósito, porque é por ela que estão guardadas as
            # strings trancadas, o acompanhamento e o de-para decidido na tela. Na mesma troca a UG 02 da Demerval
            # passou a vir ("inversor-NN-12", 8 inversores): entra PELA ORDEM (= Inversor 2.N), como o coletor e a
            # recoleta já fazem desde 17/11 (Levi: "pode botar agora"), sem histórico para fechar pelo valor.
            {"id": "dermeval_lobao", "usina": "Demerval Lobao",
             "inversores": {**{str(i): f"Inversor 1.{i}" for i in range(1, 13)},
                            **{f"inversor-{i:02d}-12": f"Inversor 2.{i}" for i in range(1, 9)}},
             "apelidos": {f"inversor-{i:02d}": str(i) for i in range(1, 13)}, "apelidos_desde": "2026-11-04",
             "provisorio": "Demerval Lobão: a UG 02 (inversor-NN-12 = Inversor 2.N) entra pela ordem, sem histórico "
                           "para fechar pelo valor"},
            # Irecê 2: ORDEM NATURAL desde 01/10/2026 (10/10 por valor em 01, 05 e 09/10, contra o que a equipe digitou).
            # O de-para de 27-30/09 (4 = 1.8, 7 = 1.4...) só batia em setembro: em outubro a aba segue a ordem natural, e
            # é ela que o coletor da GreenYellow grava desde 13/10 (coleta API PV/src/coletar_greenyellow.py).
            {"id": "irece_2", "usina": "Irece 2",
             "inversores": {str(i): f"Inversor 1.{i}" for i in range(1, 11)},
             "apelidos": {f"inversor-{i:02d}": str(i) for i in range(1, 11)}, "apelidos_desde": "2026-11-05"},
            # Macaíba (10/11/2026, Levi: "Em greenyellow também temos macaíba"). A descoberta não a achava: o supervisório
            # a chama "Macaíba" e o cadastro "Macaiba 1". 15 equipamentos inversor ("1" a "15", 24 entradas string_N_current,
            # 14 com corrente cada) contra 15 no cadastro (1.1 a 1.8 na UG 01, 2.1 a 2.7 na UG 02, 14 strings todos).
            # PROVISÓRIO, pela ORDEM: todos com as mesmas 14 strings, o padrão não separa; fechar pelo valor (a energia do
            # dia de cada equipamento contra o kWh da aba) quando houver dia em comum.
            {"id": "macaiba", "usina": "Macaiba 1",
             "inversores": {**{str(i): f"Inversor 1.{i}" for i in range(1, 9)},
                            **{str(e): f"Inversor 2.{n}" for n, e in enumerate(range(9, 16), start=1)}},
             "provisorio": "Macaíba: de-para pela ordem (1 a 8 = UG 01, 9 a 15 = UG 02); todos com 14 strings, o padrão "
                           "não separa; fechar pelo valor"},
        ],
    },
    "salenergia": {
        "rotulo": "Sal Energia",
        "via": "modbus",
        "usinas": [
            {"id": "salvales", "usina": "Aquiraz 1 (Salvales)", "inversores": None},
            {"id": "carosa", "usina": "Aquiraz 2 (Carosa)", "inversores": None},
            {"id": "sunpower", "usina": "Cascavel (Sunpower)", "inversores": None},
            {"id": "hortina", "usina": "Quixadá 1 (Hortina)", "inversores": None},
            {"id": "vitesse", "usina": "Quixadá 2 (Vitesse)", "inversores": None},
        ],
    },
    # Apolo (29/10/2026, Levi: "As API que tem as mesmas UFVs da GreenYellow também soltou Rio do Peixe 1 e 2 que é da
    # Apolo, traga para o tempo real"). Gateway MQTT como a GreenYellow; usina nova do cliente "Apolo" na Info Geral entra
    # pela descoberta. A Rio do Peixe I e II (rio_do_peixe_1_2) manda 20 equipamentos inversor ("1" a "20", 28 entradas
    # string_N_current cada), 3 relés e 96 trackers, sem estação; o cadastro tem 20 inversores em quatro grupos de cinco (1.1
    # a 4.5, 384 strings). O equipamento N é o N-ésimo do cadastro, o mesmo de-para da recoleta e do coletor
    # (`recoleta_fontes/scada.py`), que bateu ao centavo com o export do supervisório da Apolo (12, 14, 17 e 24/11/2026).
    # O SUPERVISÓRIO A RENUMEROU: em 29/10 eram 21 equipamentos, com o 15 cópia do 14 (315 de 316 minutos iguais) e de fora
    # daqui; em novembro (achado em 26/11/2026) a cópia saiu, o 16 a 21 viraram 15 a 20, e o histórico foi renumerado junto
    # (em 14/11 o nº de série e as strings de cada um já respondem pelo número novo). Até 28/12/2026 o tempo real seguiu no
    # número velho: 19 inversores e 364 strings (o 3.5 sumido, sem curva nem ocorrência) e o 4.1 a 4.5 com o nome do vizinho,
    # o que mandaria a OS para o equipamento errado. A chave aqui segue a VELHA do 16 em diante (`apelidos`, como na
    # Demerval): é nela que estão as 176 strings trancadas e as decisões da tela do De-para (17/11/2026). Trocar a chave
    # deixaria duas strings boas do 4.3 trancadas e dez entradas sem placa do 3.5 acusadas. Sem `apelidos_desde`, porque o
    # dia velho também responde pelo número novo.
    "apolo": {
        "rotulo": "Apolo",
        "via": "mqtt",
        "usinas": [
            {"id": "rio_do_peixe_1_2", "usina": "Rio do Peixe I e II",
             "inversores": {str(e): f"Inversor {i // 5 + 1}.{i % 5 + 1}"
                            for i, e in enumerate([*range(1, 15), *range(16, 22)])},
             "apelidos": {str(n): str(n + 1) for n in range(15, 21)}},
            # Gravatá II e Iramaia II (10/11/2026, Levi: "Usinas da Apolo no tempo real, na nossa API já temos Iramaia e
            # Gravata, por gentileza inserir"). A descoberta não as achava pelo nome: o supervisório escreve "Gravata II
            # Apolo" e "Iramaia II apolo". 10 equipamentos inversor cada ("1" a "10", 28 entradas string_N_current), sem
            # estação. Equipamento N = Inversor 1.N: é a numeração do SmartLogger (InverterNN = 1.N, conferida contra o BD
            # em 21 de 21 dias de outubro) e o padrão das strings com corrente bate com o cadastro (Gravatá 20/20/18/18/18/
            # 18/20/20/20/20; Iramaia 18 em todos).
            {"id": "gravata_ii_apolo", "usina": "Gravatá II",
             "inversores": {str(i): f"Inversor 1.{i}" for i in range(1, 11)}},
            {"id": "iramaia_ii_apolo", "usina": "Iramaia II",
             "inversores": {str(i): f"Inversor 1.{i}" for i in range(1, 11)}},
        ],
    },
}


# Axis pelo scadaGridco (11/11/2026, Levi: "Foi incluída Marialva no ScadaGridCo, pode inserir em Axis do tempo real").
# A Axis da SunOp está sem token de API desde julho; a Marialva (cliente Axis na Info Geral) passou a chegar pelo gateway
# MQTT do supervisório, com 8 inversores ("1" a "8", 28 entradas string_N_current) contra 8 no cadastro (1.1 a 1.8, 17/18
# strings). Equipamento N = Inversor 1.N, PROVISÓRIO pela ordem (como na Gravatá e na Iramaia); conferir pelo valor quando
# houver dia em comum com o BD. Ela aparece na aba e no card da AXIS do tempo real (as rotas /api/axis/* juntam esta fonte),
# não num card próprio.
FONTES["axisscada"] = {
    "rotulo": "Axis",
    "via": "mqtt",
    "usinas": [
        {"id": "marialva", "usina": "Marialva", "inversores": {str(i): f"Inversor 1.{i}" for i in range(1, 9)},
         "provisorio": "Marialva: de-para pela ordem (equipamento N = Inversor 1.N); fechar pelo valor"},
        # Linhares 1, 08/12/2026 (Levi: "Inclua Linhares da Axis na sala de controle!"). O supervisório escreve "Linhares"
        # e o cadastro "Linhares 1": a descoberta não casa, e ela fica na lista fixa (como a Macaíba). Pela ordem, como a
        # Marialva: o BD_Performance da Linhares 1 parou em 24/11 e o histórico do supervisório começa em ~25/11, sem dia em
        # comum para fechar pelo valor (`athon_depara_valor.casar` quando houver). O que já confere: as strings por grupo,
        # o 1 a 4 com 17 e o 5 a 10 com 16, como o cadastro (1.1 a 1.4 e 1.5 a 1.10).
        {"id": "linhares", "usina": "Linhares 1", "inversores": {str(i): f"Inversor 1.{i}" for i in range(1, 11)},
         "provisorio": "Linhares 1: de-para pela ordem (equipamento N = Inversor 1.N; as strings batem por grupo, 17 no 1 a 4 e 16 no 5 a 10); fechar pelo valor quando o BD tiver dia depois de 24/11"},
    ],
}


# Athon pelo scadaGridco, com a SunOp de RESERVA (25/11/2026, Levi: "no SCADA da Grid agora tem as usinas da ATHON. Eu
# gostaria que todos os gráficos de string fossem puxados desses dados da API do SCADA da Grid. E caso caia, aí vai ter de
# backup a API ali do SunOp"; e "a gente já tem o de para do SunOp, vai ter que ter o de para do SCADA da Grid, para tá
# batendo a informação de string esperada e tudo mais"). Não é uma aba nova: o app.py lê o scadaGridco NO LUGAR do
# last_values e do histórico da SunOp (`_athon_sg_valores`, `_athon_sg_hist`), com os pathnames dela ("CPP100.INV_3.I_PV7"),
# e tudo o que a Athon tem (as esperadas do cadastro, as strings trancadas, os tickets, o acompanhamento) segue pela chave
# de sempre. O caminho: equipamento do supervisório → inversor do cadastro (aqui) → INV_N da SunOp (EQUIP_NAMES).
# O DE-PARA É PELO VALOR: a energia do dia de cada equipamento (daily_active_energy no fim do dia) contra o kWh do dia de
# cada inversor na aba do BD_Performance, em 23 e 24/11/2026, ao centavo nos dois dias. CPP100 14 de 14 e SMP100 20 de 20
# (= a ordem da SunOp); TIM200 20 de 20, com o 5 = Inversor 2.4 e o 8 = Inversor 2.1 (FORA da ordem da SunOp); MAB200 47
# de 50 pelo valor e os três desligados nos dois dias (11, 19 e 26 no 23/11) pela ordem, que bateu nos outros 47.
# JCD100 entrou em 07/12/2026 (Levi: "No SCADA gridco já temos 6 usinas no tempo real, o que falta para adicionarmos na
# sala de controle?"): 18 de 20 ao centavo em 04, 05 e 06/12/2026, com o 19 = Inversor 9.2 e o 20 = Inversor 9.1 (fora da
# ordem da SunOp, como em 23/11). O 13 e o 14 vão PELA ORDEM (6.3 e 6.4) porque o BD_Performance não serve de régua para
# eles: desde junho/2026 a aba repete no 6.3 o kWh do 6.1 e no 6.4 o do 6.2, ao centavo, todo dia; no supervisório os
# dois geram com valor próprio (1.461,4 e 1.455,6 kWh em 05/12). Era o "14 não fecha" de 25/11.
# Ficam na SunOp, por ora: MRO100 (o supervisório tem 22 equipamentos para os 25 inversores do cadastro; o 1 a 12 nunca
# tiveram leitura boa, communication_fault 28, e faltam o 1.11, 1.12 e 1.13; pedido à Automação em 07/12/2026. Os 10 que
# leem já casam ao centavo em 04-06/12: 13=1.1, 14=1.3, 15=1.5, 16=1.6, 17=1.7, 18=1.9, 19=1.10, 20=1.8, 21=1.4, 22=1.2),
# TIM100 (19 equipamentos para 50, sem dado) e MAB100, MTS100 e MTS200 (fora do supervisório). Entram quando fecharem
# pelo valor: `python plataforma/athon_depara_valor.py MRO100 --bd <BD_Performance.xlsx>` diz se a usina está pronta e
# devolve o bloco para colar aqui (Levi, 07/12/2026: "já preparo todo o background para a gente só executar").
FONTES["athonscada"] = {
    "rotulo": "Athon",
    "via": "mqtt",
    "usinas": [
        # "trackers": "ordem" = os trackers também vêm daqui, o N do supervisório é o TRK_N da SunOp (09/12/2026, conferido
        # nos travados: `app._athon_sg_trk_cfg`). A JCD100 só tem 60 dos 119: fica na SunOp.
        # "trackers": {equipamento do supervisório: N do TRK_N} = o de-para escrito, quando não é pela ordem. TIM200
        # (10/12/2026), RODADA: o supervisório começa pelo tracker 46 da SunOp (o equipamento 1 é o TRK_46, o 66 o
        # TRK_111, o 67 o TRK_1 e o 111 o TRK_45). Fechado pelas paradas que a SunOp já tinha dado (`trk_eventos.json`),
        # contra a curva de lá em 5 dias de 24/11 a 02/12: 15 de 18 paradas no mesmo tracker pela regra e 4 de 18 pela
        # ordem; "parado" o dia inteiro, 19 de 21 contra 2 de 21.
        {"id": "cpp_100", "usina": "CPP100", "trackers": "ordem",
         "inversores": {str(i): f"Inversor {(i + 1) // 2}.{2 - i % 2}" for i in range(1, 15)}},
        {"id": "smp_100", "usina": "SMP100", "trackers": "ordem",
         "inversores": {"1": "Inversor 1.1", "2": "Inversor 1.2", "3": "Inversor 1.3", "4": "Inversor 1.4",
                        "5": "Inversor 2.1", "6": "Inversor 2.2", "7": "Inversor 3.1", "8": "Inversor 3.2",
                        "9": "Inversor 3.3", "10": "Inversor 3.4", "11": "Inversor 4.1", "12": "Inversor 4.2",
                        "13": "Inversor 5.1", "14": "Inversor 5.2", "15": "Inversor 6.1", "16": "Inversor 6.2",
                        "17": "Inversor 7.1", "18": "Inversor 7.2", "19": "Inversor 7.3", "20": "Inversor 7.4"}},
        {"id": "tim_200", "usina": "TIM200", "trackers": {str(n + 66 if n <= 45 else n - 45): n for n in range(1, 112)},
         "inversores": {"1": "Inversor 1.1", "2": "Inversor 1.2", "3": "Inversor 1.3", "4": "Inversor 1.4",
                        "5": "Inversor 2.4", "6": "Inversor 2.2", "7": "Inversor 2.3", "8": "Inversor 2.1",
                        "9": "Inversor 3.1", "10": "Inversor 3.2", "11": "Inversor 3.3", "12": "Inversor 3.4",
                        "13": "Inversor 4.1", "14": "Inversor 4.2", "15": "Inversor 4.3", "16": "Inversor 4.4",
                        "17": "Inversor 5.1", "18": "Inversor 5.2", "19": "Inversor 5.3", "20": "Inversor 5.4"}},
        {"id": "mab_200", "usina": "MAB200",
         "inversores": {str(i): f"Inversor {(i - 1) // 10 + 1}.{(i - 1) % 10 + 1}" for i in range(1, 51)},
         "provisorio": "MAB200: 11, 19 e 26 desligados em 23/11/2026, pela ordem (os outros 47 fecharam pelo valor)"},
        {"id": "jcd_100", "usina": "JCD100",
         "inversores": {"1": "Inversor 1.1", "2": "Inversor 1.2", "3": "Inversor 2.1", "4": "Inversor 2.2",
                        "5": "Inversor 3.1", "6": "Inversor 3.2", "7": "Inversor 4.1", "8": "Inversor 4.2",
                        "9": "Inversor 5.1", "10": "Inversor 5.2", "11": "Inversor 6.1", "12": "Inversor 6.2",
                        "13": "Inversor 6.3", "14": "Inversor 6.4", "15": "Inversor 7.1", "16": "Inversor 7.2",
                        "17": "Inversor 8.1", "18": "Inversor 8.2", "19": "Inversor 9.2", "20": "Inversor 9.1"},
         "provisorio": "JCD100: 13 e 14 pela ordem (o BD_Performance repete o 6.1 e o 6.2 no 6.3 e no 6.4 desde junho/2026; os outros 18 fecharam pelo valor em 04, 05 e 06/12/2026)"},
    ],
}


# Usinas DESCOBERTAS na API (11/10/2026, Levi: "Na API que está puxando as UFVs da GreenYellow não está aparecendo todas
# as UFVs"): a lista acima era fixa, e o supervisório já tinha a Castelo do Piauí (16 inversores) e a "Cedro 1 e 2" (20)
# lendo. O app classifica cada usina de `/api/usinas` pelo CLIENTE do cadastro (Info Geral) e pendura aqui as que não estão
# acima ({fonte: [cfg]}); `ATUALIZAR` (o app) relê a lista do disco quando o worker a troca. Numa usina do cadastro que o
# supervisório junta com outra (a Cedro 1 e a Cedro 2 são a "cedro"), a chave da usina é própria ("cedro_1") e o id do
# supervisório vai em "scada".
EXTRAS = {}
ATUALIZAR = None


def usinas(fonte):
    """As usinas da fonte: a lista fixa acima e as descobertas na API."""
    if ATUALIZAR:
        try:
            ATUALIZAR()
        except Exception:                                    # noqa: BLE001 — sem a lista nova, vale a que já está
            pass
    return list(FONTES[fonte]["usinas"]) + list(EXTRAS.get(fonte) or [])


def usina_cfg(fonte, pid):
    return next((u for u in usinas(fonte) if u["id"] == str(pid)), None)


def scada_id(fonte, pid):
    """O id da usina NO SUPERVISÓRIO (o da URL): o da chave, menos na usina do cadastro que ele junta com outra."""
    cfg = usina_cfg(fonte, pid) or {}
    return cfg.get("scada") or str(pid)


def via(fonte, pid):
    cfg = usina_cfg(fonte, pid) or {}
    return cfg.get("via") or FONTES[fonte]["via"]


def _apelidos(fonte, pid) -> dict:
    return (usina_cfg(fonte, pid) or {}).get("apelidos") or {}


def equip_interno(fonte, pid, nome) -> str:
    """O nome do equipamento no supervisório → a chave dele aqui (a mesma, menos na usina com `apelidos`)."""
    return _apelidos(fonte, pid).get(str(nome), str(nome))


def equip_no_supervisorio(fonte, pid, equip) -> str:
    """A chave do equipamento aqui → o nome que o supervisório usa HOJE (o que vai na pergunta à API)."""
    return next((n for n, e in _apelidos(fonte, pid).items() if e == str(equip)), str(equip))


def rotulo_na_fonte(fonte, pid, equip) -> str:
    """"INV 15": o equipamento como as telas do De-para o mostram, com o número que ele tem HOJE no supervisório. Na Rio do
    Peixe a chave daqui é outra (o 15 de lá é o "16"): mostrar a chave faria alguém trocar os inversores de novo."""
    n = equip_no_supervisorio(fonte, pid, equip)
    return f"INV {n if n.isdigit() else equip}"


_RX_EQUIP = re.compile(r"^\D*?(\d+)(?:\D+(\d+))?\s*$")


def grupo_e_numero(equip):
    """'inversor-03' → (1, 3); 'inversor-03-12' → (2, 3): o supervisório põe o 2º grupo de inversores (a 2ª UG, ou a
    2ª usina que ele junta) com o sufixo do endereço ('-12'). Número puro ('4') → (1, 4). Sem número → None."""
    m = _RX_EQUIP.match(str(equip or ""))
    if not m:
        return None
    return (2 if m.group(2) else 1), int(m.group(1))


def mapa_pelo_nome(equips, cadastro, grupo=None, alvo_grupo=None):
    """{equipamento: inversor do cadastro} PELO NOME do equipamento (provisório: sem dia em comum com o BD para fechar
    pelo valor). `grupo` = só os equipamentos desse grupo (a Cedro 1 é o 1º, a Cedro 2 o 2º); `alvo_grupo` = o grupo do
    nome no cadastro (as duas Cedro chamam os inversores de "Inversor 1.x"). Equipamento sem par no cadastro fica de
    fora; se sobrar algum, devolve {} (vale a ordem do cadastro, com o aviso de sempre)."""
    nomes = {(ordem_par(n)): n for n in cadastro}
    out = {}
    for e in equips:
        gn = grupo_e_numero(e)
        if gn is None or (grupo and gn[0] != grupo):
            continue
        alvo = nomes.get(((alvo_grupo or gn[0]), gn[1]))
        if not alvo:
            return {}
        out[str(e)] = alvo
    return out if len(set(out.values())) == len(out) else {}


def descobrir(getter=None):
    """[{id, nome, via, inv_total, equipamentos}] de todas as usinas do supervisório: `/api/usinas` (todas, com o total
    de inversores) e `/api/mqtt` (as do gateway MQTT, com o nome e os equipamentos). 2 chamadas."""
    getter = getter or get
    todas = getter("/api/usinas") or {}
    mq = {u.get("usina"): u for u in ((getter("/api/mqtt") or {}).get("usinas") or []) if u.get("usina")}
    out = []
    for uid, st in sorted(todas.items()):
        u = mq.get(uid) or {}
        eqs = [str(e.get("equipamento") or e.get("indice")) for e in (u.get("equipamentos") or []) if e.get("tipo") == "inverter"]
        out.append({"id": uid, "nome": u.get("nome") or uid.replace("_", " "), "via": "mqtt" if uid in mq else "modbus",
                    "inv_total": (st or {}).get("inv_total"), "equipamentos": eqs})
    return out


def ordem_par(nome):
    """"Inversor 1.10" → (1, 10), depois do 1.9; "INV 03" → (3, 0)."""
    m = re.search(r"(\d+)\.(\d+)", str(nome or ""))
    if m:
        return (int(m.group(1)), int(m.group(2)))
    n = re.search(r"(\d+)", str(nome or ""))
    return (int(n.group(1)), 0) if n else (9999, 0)


# De-para decidido na tela (De-para de equipamentos da plataforma, 11/10/2026): o app pendura aqui quem devolve
# {nº do equipamento: inversor} da usina; o decidido vence o mapa abaixo e a ordem do cadastro (vazio = vale o daqui).
SOBREPOR = None


def nome_inversor(cfg, equip, cadastro_ordem=()):
    """O inversor do cadastro para o equipamento do scadaGridco. Sem de-para fechado (Sal Energia), o N-ésimo do
    cadastro em ordem natural; sem cadastro, o rótulo da fonte. O decidido na tela (SOBREPOR) vem antes de tudo."""
    sob = SOBREPOR(cfg) if SOBREPOR else None
    if sob and sob.get(str(equip)):
        return sob[str(equip)]
    mapa = cfg.get("inversores")
    if mapa:
        return mapa.get(str(equip))
    if cfg.get("scada"):
        return None                                          # usina que o supervisório junta: só o de-para dela é dela
    try:
        n = int(re.search(r"(\d+)", str(equip)).group(1))
    except (AttributeError, ValueError):
        return None
    ordem = sorted(cadastro_ordem, key=ordem_par)
    return ordem[n - 1] if 0 < n <= len(ordem) else None


# ── Cliente ─────────────────────────────────────────────────────────────────────────────────────────────────────────
class SemAcesso(RuntimeError):
    """Sem token, token recusado (302 para o login) ou endereço não configurado."""


_LOCK = threading.Lock()         # uma chamada por vez, a regra da Automação (o servidor também opera as usinas)
_SESSAO = requests.Session()


def configurado() -> bool:
    return bool(os.environ.get("SCADAGRIDCO_URL", "").strip() and os.environ.get("SCADAGRIDCO_TOKEN", "").strip())


def get(rota, params=None, timeout=TIMEOUT_S):
    """GET na API, em série com as outras chamadas do processo. 302 = token recusado (a API manda para o login)."""
    base = os.environ.get("SCADAGRIDCO_URL", "").strip().rstrip("/")
    token = os.environ.get("SCADAGRIDCO_TOKEN", "").strip()
    if not base or not token:
        raise SemAcesso("scadaGridco sem SCADAGRIDCO_URL/SCADAGRIDCO_TOKEN no tokens.txt")
    with _LOCK:
        r = _SESSAO.get(base + rota, headers={"X-API-Key": token}, params=params or {}, timeout=timeout,
                        allow_redirects=False)
    if r.status_code in (301, 302, 303, 401, 403):
        raise SemAcesso(f"scadaGridco recusou o token (HTTP {r.status_code})")
    r.raise_for_status()
    return r.json()


# ── Leitura atual ───────────────────────────────────────────────────────────────────────────────────────────────────
_RX_STRING = (re.compile(r"^string_current_(\d+)$"), re.compile(r"^string_(\d+)_current$"),
              re.compile(r"^string_(\d+)_i$"))


def strings_de(pontos) -> dict:
    """{nº da string: corrente (A) ou None} dos pontos de um inversor, nos três jeitos de escrever."""
    out = {}
    for k, v in (pontos or {}).items():
        for rx in _RX_STRING:
            m = rx.match(str(k))
            if m:
                out[int(m.group(1))] = float(v) if isinstance(v, (int, float)) else None
                break
    return out


def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def leitura_mqtt(eq) -> dict:
    """Um equipamento de `/api/mqtt/<usina>` → leitura normalizada. Leitura ruim (communication_fault ≠ 192, `stale`
    ou `falha_comunicacao`) não traz valor: lacuna é sem comunicação, não zero."""
    m = eq.get("measurements") or {}
    ok = eq.get("communication_fault") == COM_OK and not eq.get("stale") and not eq.get("falha_comunicacao")
    eday = _num(m.get("total_daily_energy"))
    if eday is None:
        eday = _num(m.get("daily_active_energy"))
    return {"equip": str(eq.get("equipamento") or eq.get("indice")), "ts": _num(eq.get("ts")), "ok": ok,
            "pot_kw": _num(m.get("active_power")) if ok else None,
            "eday": eday if ok else None,
            # a Rio do Peixe (Apolo, 29/10/2026) escreve a temperatura do inversor como `temperature_internal`
            "temp": _num(m.get("temperature_current", m.get("temperature_internal"))) if ok else None,
            "serial": m.get("serial_number"),
            "strings": strings_de(m) if ok else {}}


def leitura_modbus(unit) -> dict:
    """Um inversor de `/api/inversores/<usina>` → leitura normalizada (potência em W na fonte, kW aqui)."""
    m = unit.get("measurements") or {}
    ok = not unit.get("read_error") and not unit.get("stale") and bool(m)
    pw = _num(m.get("active_power_w"))
    ts = _num(unit.get("updated_at"))
    return {"equip": str(unit.get("slave_id")), "ts": ts if ts else None, "ok": ok,
            "pot_kw": pw / 1000.0 if ok and pw is not None else None,
            "eday": _num(m.get("daily_energy_kwh")) if ok else None,
            "temp": _num(m.get("internal_temperature_c")) if ok else None,
            "serial": m.get("serial_number"),
            "strings": strings_de(m) if ok else {}}


def leituras(fonte, pid) -> list:
    """A leitura atual de todos os inversores da usina (1 chamada)."""
    sid = scada_id(fonte, pid)
    if via(fonte, pid) == "mqtt":
        d = get(f"/api/mqtt/{sid}")
        ap = _apelidos(fonte, pid)
        out = [leitura_mqtt(e) for e in (d.get("equipamentos") or []) if e.get("tipo") == "inverter"]
        for x in out:
            x["equip"] = ap.get(x["equip"], x["equip"])      # o nome novo do supervisório → a chave de sempre
        return out
    d = get(f"/api/inversores/{sid}")
    return [leitura_modbus(u) for u in (d.get("units") or [])]


def ts_local(ts) -> str:
    """epoch → 'AAAA-MM-DD HH:MM:SS' na hora das usinas (a da `ultima_leitura` das outras fontes)."""
    return datetime.fromtimestamp(ts, TZ).strftime("%Y-%m-%d %H:%M:%S") if ts else None


def hoje() -> str:
    return datetime.now(TZ).strftime("%Y-%m-%d")


# ── Trackers (03/11/2026) ───────────────────────────────────────────────────────────────────────────────────────────
# Levi, 03/11/2026, com a doc nova da Automação para os rastreadores: "já adapta para a plataforma". Os rastreadores
# chegam por MQTT, um equipamento por tracker (tipo `tracker`; o supervisório também aceita `tracker_ncu`, `tcu` e
# `rsu`), e a API dá duas leituras prontas, por usina:
# - `/api/trackers/<usina>`: o AGORA de cada um (posicao_atual, posicao_alvo, sem_comunicacao, stale, alarmes, ts). Usina
#   sem tracker responde `total` 0 (Demerval Lobão, Irecê 2, as cinco da Sal Energia): 0,01 a 0,2 s.
# - `/api/trackers/<usina>/historico?dia=&passo=`: o dia reamostrado, `instantes` (epoch), `alvo` (UM vetor da usina) e
#   `posicao` de cada tracker, nulo onde não houve leitura. Uma chamada por usina e dia (medido em 03/11/2026, passo 15:
#   Cedro 68 trackers 2,6 a 17 s, Ipixuna do Pará 122 em 11 s, Rio do Peixe 96 em 14 s, Castelo do Piauí 128 em 26 s; o
#   passo 5 custa o mesmo: 20, 17 e 26 s).
# PASSO DE 5 MIN, e não os 15 da curva da SunOp (TRK_CURVA_PERIODO do app.py): medido em 03/11/2026 às 09:50, a mesma régua
# sobre o `/historico` de passo 1, 5 e 15 deu os MESMOS parados com 1 e 5 nas três usinas (Castelo 84, Cedro 0, Rio do
# Peixe 1) e 96 na Castelo com 15 — o balde de 15 min guarda só a última leitura (não a média, como a SunOp), e 12
# trackers que mexem pouco viravam "zero o dia todo" (o sensor morto da régua). O histórico de hoje é pedido de novo a
# cada 15 min (`HistoricoTrackers.TTL_HOJE`); o que chega no meio vem pelo agora. O valor de cada instante é a ÚLTIMA
# leitura do balde [instante, instante + passo): na Araputanga de 02/11/2026 (passo 15), contra a curva da API PV dos
# mesmos 59 trackers (mesma ordem), a diferença média por tracker foi 3,56° com o rótulo da API e 0,57° com o ponto no
# FIM do balde — é onde ele fica aqui (`curvas_historico`).
# A NCU agregada da Rio do Peixe (29/10/2026: 1 `tracker_ncu` com o ângulo da central) não existe mais: o supervisório
# manda os 96 trackers do campo, e o equipamento "1" agora é o tracker 1.
TIPOS_TRACKER = ("tracker", "tracker_ncu", "tcu", "rsu")
TRK_PASSO_MIN = 5
# O ÂNGULO QUE NÃO É ÂNGULO (27/12/2026). O supervisório mandou −1,9e43 graus para alguns trackers da Castelo do Piauí (169 de
# 23 mil leituras no dia, todas de tracker sem comunicação): a escala do gráfico da Sala ia inteira para esse número e as
# 128 curvas viravam uma linha reta; na conta, o lixo escondia tracker parado e entrava na média. Fora de ±90° a leitura não
# veio (None), nunca zero nem o limite. O corte é o do ângulo possível, e não o do batente (±55° ou ±60°): há leitura de
# verdade além dele (59,9° na Tucano 2; 81,3° num tracker travado da Alto Paraná 2).
ANG_MAX = 90.0


def angulo(v):
    """O ângulo de um tracker em graus, ou None quando não veio ou não cabe num tracker (fora de ±90°, NaN, infinito)."""
    v = _num(v)
    return v if v is not None and -ANG_MAX <= v <= ANG_MAX else None


def _dt_local(ts):
    """epoch → datetime local SEM fuso (o formato das curvas de tracker das outras fontes)."""
    return datetime.fromtimestamp(ts, TZ).replace(tzinfo=None)


def trackers_agora(fonte, pid, getter=None) -> list:
    """O agora de cada tracker da usina (1 chamada): [{equip, atual, alvo, sem_comunicacao, alarmes, ts}]. O
    `sem_comunicacao` junta o da API e o `stale` (leitura velha): os dois são "não sei onde ele está agora"."""
    getter = getter or get
    d = getter(f"/api/trackers/{scada_id(fonte, pid)}") or {}
    out = []
    for t in d.get("trackers") or []:
        out.append({"equip": str(t.get("equipamento") or t.get("indice")),
                    "atual": angulo(t.get("posicao_atual")), "alvo": angulo(t.get("posicao_alvo")),
                    "sem_comunicacao": bool(t.get("sem_comunicacao") or t.get("stale")),
                    "alarmes": [str(a) for a in (t.get("alarmes") or [])], "ts": _num(t.get("ts"))})
    return out


def curvas_historico(d, passo=TRK_PASSO_MIN, ate=None) -> dict:
    """A resposta do `/historico` → {equip: {"atual": [(datetime, °)], "alvo": [(datetime, °)]}}. O ponto vai no FIM do
    balde (instante + passo), que é quando a leitura foi feita; o balde em curso não passa de `ate` (epoch, o agora), e o
    último do dia fica em 23:59 do MESMO dia (no 00:00 do dia seguinte, o gráfico de vários dias, que classifica o último
    dia, veria um dia novo de um ponto só). Nulo fica fora (nulo não é zero). O alvo é o da usina, o mesmo em todos."""
    inst = list((d or {}).get("instantes") or [])
    passo_s = 60 * int((d or {}).get("passo_min") or passo)

    def quando(ts):
        ini, fim = _dt_local(ts), _dt_local(min(ts + passo_s, ate) if ate is not None else ts + passo_s)
        return fim if fim.date() == ini.date() else ini.replace(hour=23, minute=59, second=0, microsecond=0)
    tempos = [quando(ts) if isinstance(ts, (int, float)) else None for ts in inst]
    alvo = [(t, angulo(v)) for t, v in zip(tempos, (d or {}).get("alvo") or []) if t is not None and angulo(v) is not None]
    out = {}
    for x in (d or {}).get("trackers") or []:
        eq = str(x.get("equipamento") or x.get("indice"))
        atual = [(t, angulo(v)) for t, v in zip(tempos, x.get("posicao") or []) if t is not None and angulo(v) is not None]
        out[eq] = {"atual": atual, "alvo": alvo}
    return out


def trackers_historico(fonte, pid, dia, getter=None, ate=None) -> dict:
    """As curvas do dia (≤ 45 dias atrás) de todos os trackers da usina: 1 chamada."""
    getter = getter or get
    d = getter(f"/api/trackers/{scada_id(fonte, pid)}/historico", {"dia": dia, "passo": TRK_PASSO_MIN})
    return curvas_historico(d, ate=ate)


class HistoricoTrackers:
    """O `/historico` de cada usina e dia guardado: o de hoje por 15 min (a Castelo leva 26 s na fila de uma chamada por
    vez do supervisório; entre um e outro, o ponto novo vem pelo agora), o de dia passado por 6 h. Pela chave do
    SUPERVISÓRIO: a Cedro 1 e a Cedro 2 são a mesma usina para ele, uma chamada só."""
    TTL_HOJE = 15 * 60
    TTL_PASSADO = 6 * 3600

    def __init__(self):
        self._d = {}
        self._lock = threading.Lock()

    def curvas(self, fonte, pid, dia, getter=None, agora=None):
        agora = time.time() if agora is None else agora
        k = (fonte, scada_id(fonte, pid), dia)
        e_hoje = dia >= hoje()
        with self._lock:
            ent = self._d.get(k)
        if ent and agora - ent["ts"] < (self.TTL_HOJE if e_hoje else self.TTL_PASSADO):
            return ent["curvas"]
        cur = trackers_historico(fonte, pid, dia, getter=getter, ate=agora if e_hoje else None)
        with self._lock:
            self._d[k] = {"ts": agora, "curvas": cur}
            for kk in [kk for kk, v in self._d.items() if kk[2] != hoje() and agora - v["ts"] > self.TTL_PASSADO]:
                self._d.pop(kk, None)
        return cur


def junta_agora(curvas, agora_lst) -> dict:
    """As curvas do histórico + o ponto do agora de cada tracker que lê (o balde em curso do histórico só chega no passo
    seguinte). O ponto entra no instante da leitura, e só se for depois do último do histórico; o tracker sem
    comunicação não ganha ponto (o ângulo dele é velho). Tracker que o agora lista e o histórico não entra sem curva (a
    análise o marca sem comunicação). Não muda `curvas`."""
    out = {eq: {"atual": list(c.get("atual") or []), "alvo": list(c.get("alvo") or [])} for eq, c in (curvas or {}).items()}
    for t in agora_lst or []:
        c = out.setdefault(t["equip"], {"atual": [], "alvo": []})
        if t.get("sem_comunicacao") or t.get("ts") is None or t.get("atual") is None:
            continue
        quando = _dt_local(t["ts"]).replace(second=0, microsecond=0)
        if not c["atual"] or quando > c["atual"][-1][0]:
            c["atual"].append((quando, t["atual"]))
            if t.get("alvo") is not None and (not c["alvo"] or quando > c["alvo"][-1][0]):
                c["alvo"] = c["alvo"] + [(quando, t["alvo"])]
    return out


# ── Curva do dia ────────────────────────────────────────────────────────────────────────────────────────────────────
def curva_mqtt(registros) -> dict:
    """Registros de `/api/telemetria` de UM inversor → {"strings": {n: [(HH:MM, A)]}, "pot": [(HH:MM, kW)],
    "ultimo_ts": ts}. Só leitura boa (192); ponto nulo fica fora (nulo não é zero)."""
    strings, pot, ultimo = {}, [], None
    for x in registros or []:
        ts = _num(x.get("ts"))
        if ts is not None:
            ultimo = ts if ultimo is None else max(ultimo, ts)
        if x.get("communication_fault") != COM_OK:
            continue
        hhmm = str(x.get("data_hora") or "")[11:16]
        if not hhmm:
            continue
        p = x.get("pontos") or {}
        for n, v in strings_de(p).items():
            if v is not None:
                strings.setdefault(n, []).append((hhmm, v))
        pk = _num(p.get("active_power"))
        if pk is not None:
            pot.append((hhmm, pk))
    return {"strings": strings, "pot": pot, "ultimo_ts": ultimo}


def curva_modbus(registros) -> dict:
    """Registros de `/api/dados/string` de UM inversor (uma linha por string a cada 5 min) → o formato da curva_mqtt."""
    strings, ultimo = {}, None
    for x in registros or []:
        ts = _num(x.get("ts"))
        if ts is not None:
            ultimo = ts if ultimo is None else max(ultimo, ts)
        v = _num(x.get("current_a"))
        hhmm = str(x.get("data_hora") or "")[11:16]
        if v is None or not hhmm or x.get("string_num") is None:
            continue
        strings.setdefault(int(x["string_num"]), []).append((hhmm, v))
    return {"strings": strings, "pot": [], "ultimo_ts": ultimo}


def junta(antes, novo) -> dict:
    """Curva guardada + o pedaço incremental (apos_ts): só acrescenta, o pedaço é todo depois do último ponto."""
    if not antes:
        return novo
    s = {n: list(v) for n, v in (antes.get("strings") or {}).items()}
    for n, v in (novo.get("strings") or {}).items():
        s.setdefault(n, []).extend(v)
    ult = [t for t in (antes.get("ultimo_ts"), novo.get("ultimo_ts")) if t is not None]
    return {"strings": s, "pot": list(antes.get("pot") or []) + list(novo.get("pot") or []),
            "ultimo_ts": max(ult) if ult else None}


def _paginas(rota, params, getter):
    regs, apos = [], params.get("apos_ts")
    base = {k: v for k, v in params.items() if k != "apos_ts"}
    for _ in range(50):                                      # teto: 50 × 5.000 = um mês de um inversor, nunca chega
        p = dict(base, limit=LIMITE)
        if apos is not None:
            p["apos_ts"] = apos
        d = getter(rota, p)
        regs.extend(d.get("registros") or [])
        apos = d.get("proximo_apos_ts")
        if not apos:
            break
    return regs


# ── A estação (ETM) da usina (11/11/2026) ───────────────────────────────────────────────────────────────────────────
# Levi: "GreenYellow e Apolo não estão mostrando ETM, tá certo isso??". O supervisório manda a estação como o equipamento
# `weather` do gateway MQTT (POA, GHI, POA traseira e chuva), e a plataforma não lia: as abas de ETM dessas fontes ficavam
# vazias. A Castelo do Piauí, a Cedro (4 estações), a Demerval Lobão, a Irecê 2 e a Macaíba têm; a Apolo (Rio do Peixe,
# Gravatá II, Iramaia II) não tem estação na API, e a Sal Energia é Modbus sem leitura. O histórico vem do /api/telemetria
# com `tipo=weather` (o mesmo de 1 em 1 minuto dos inversores); o "-" do ponto sem sensor é sem leitura, nunca zero.
TIPOS_ESTACAO = ("weather",)


def estacoes(fonte, pid, getter=None) -> list:
    """Os equipamentos de estação da usina no supervisório (1 pedido); Modbus não tem estação na API."""
    if via(fonte, pid) != "mqtt":
        return []
    getter = getter or get
    d = getter(f"/api/mqtt/{scada_id(fonte, pid)}") or {}
    return [str(e.get("equipamento") or e.get("indice")) for e in (d.get("equipamentos") or [])
            if e.get("tipo") in TIPOS_ESTACAO]


def _hora_do_registro(r):
    if isinstance(r.get("ts"), (int, float)):
        return _dt_local(r["ts"])
    try:
        return ler_data(str(r.get("data_hora") or "")[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def clima_do_ponto(p) -> dict:
    """O clima de UMA leitura da estação, no formato do `app._etm_clima`: {"ar", "modulo" (°C), "vento" (m/s), "chove" (o sensor
    de chuva), "acum" (mm no contador), "pluv" (o número do pluviômetro)}. O supervisório e o banco da Thopen usam os mesmos
    nomes de ponto. Só número vale: o ponto que a estação não tem vem "-" ou "0" em texto (GreenYellow, 13/10/2026)."""
    ar, acum = _num(p.get("air_temperature")), _num(p.get("accumulated_rain"))
    return {"ar": _num(p.get("ambient_temperature")) if ar is None else ar, "modulo": _num(p.get("module_temperature")),
            "vento": _num(p.get("wind_speed")), "chove": _num(p.get("rain_signal")), "acum": acum,
            "pluv": _num(p.get("hourly_accumulated_rain")) if acum is None else acum}


def serie_estacao(registros) -> dict:
    """{"serie": [(hora, poa, ghi)], "poari": [(hora, poa traseira)], "chuva": bool, "temp_modulo": [(hora, °C)],
    "temp_ar": [(hora, °C)], "clima": [(hora, clima_do_ponto)]}: a série no formato do diagnóstico da ETM das outras fontes
    (`_diagnostico_etm`). `chuva` = o pluviômetro mandou algum número no dia.

    As temperaturas entraram para o gêmeo digital (30/11/2026, Levi: "começa com Irecê 2 e CPP100, com o aviso"): sem a
    do módulo o esperado dele usa 25 °C fixos e sai alto ao meio-dia. O `weather` do supervisório pode mandar
    `module_temperature` e a do ar (`air_temperature`; a lista da Sala de controle chama `ambient_temperature`): a etm-01
    da Araputanga manda as duas desde 26/11/2026; a GreenYellow, pela doc de 11/11, só POA, GHI, POA traseira e chuva.
    Vem o que a estação mandar; sem o ponto, a lista fica vazia (nulo não é zero).

    `clima` (27/12/2026, a aba "Usina" da ficha) traz também a leitura SEM irradiância: na Cedro o vento, o ar e o módulo são
    de uma estação só deles (`estacao-temp`), que as outras listas pulam."""
    out = {"serie": [], "poari": [], "chuva": False, "temp_modulo": [], "temp_ar": [], "clima": []}
    for r in sorted(registros, key=lambda r: r.get("ts") or 0):
        if r.get("communication_fault") not in (None, COM_OK):
            continue                                     # leitura ruim do gateway: lacuna, não zero
        h = _hora_do_registro(r)
        p = r.get("pontos") or r.get("measurements") or {}
        if h is None:
            continue
        out["clima"].append((h, clima_do_ponto(p)))
        poa, ghi = _num(p.get("irradiance_poa")), _num(p.get("irradiance_ghi"))
        if poa is None and ghi is None:
            continue
        out["serie"].append((h, poa, ghi))
        out["poari"].append((h, _num(p.get("irradiance_poa_rear"))))
        tm = _num(p.get("module_temperature"))
        ta = _num(p.get("air_temperature"))
        ta = _num(p.get("ambient_temperature")) if ta is None else ta
        if tm is not None:
            out["temp_modulo"].append((h, tm))
        if ta is not None:
            out["temp_ar"].append((h, ta))
        if _num(p.get("accumulated_rain")) is not None or _num(p.get("hourly_accumulated_rain")) is not None:
            out["chuva"] = True
    return out


def etm_do_dia(fonte, pid, dia=None, getter=None) -> list:
    """[{estacao, serie, poari, chuva}] de cada estação da usina no dia (um pedido de lista + as páginas de cada uma)."""
    getter = getter or get
    dia = dia or hoje()
    out = []
    for e in estacoes(fonte, pid, getter):
        regs = _paginas("/api/telemetria", {"usina": scada_id(fonte, pid), "desde": dia, "ate": dia, "tipo": "weather",
                                            "equipamento": e}, getter)
        s = serie_estacao([r for r in regs if str(r.get("equipamento")) == e and r.get("tipo", "weather") == "weather"])
        out.append(dict(s, estacao=e))
    return out


def curva_inversor(fonte, pid, equip, dia, apos_ts=None, getter=None) -> dict:
    """A curva de UM inversor num dia (≤ 45 dias atrás: é o que a API guarda). Um inversor por pedido: a usina inteira
    de uma vez são 19 MB e 22 s (Irecê 2, 06/10/2026); um inversor, 2,5 MB e 0,5 s."""
    getter = getter or get
    sid = scada_id(fonte, pid)
    if via(fonte, pid) == "mqtt":
        # pelo NOME do equipamento: o `indice` só filtra quem tem nome numérico ("1"); na Cedro, "inversor-01" com
        # indice=1 voltava vazio (11/10/2026). Na Demerval e na Irecê os dois dão o mesmo (1.433 e 1.430 registros)
        def busca(nome):
            regs = _paginas("/api/telemetria", {"usina": sid, "desde": dia, "ate": dia, "tipo": "inverter",
                                                "equipamento": nome, "apos_ts": apos_ts}, getter)
            return curva_mqtt([r for r in regs if str(r.get("equipamento")) == nome])
        # o nome na pergunta vai pela DATA da troca (`apelidos_desde`): o registro de antes dela está gravado com o
        # nome antigo, o de depois com o novo, e o dia da troca tem um pedaço de cada
        nome, desde = equip_no_supervisorio(fonte, pid, equip), (usina_cfg(fonte, pid) or {}).get("apelidos_desde")
        if nome == str(equip) or not desde or dia > desde:
            return busca(nome)
        if dia < desde:
            return busca(str(equip))
        return junta(busca(str(equip)), busca(nome)) if apos_ts is None else busca(nome)
    regs = _paginas(f"/api/dados/string", {"usina": sid, "desde": dia, "ate": dia, "slave_id": int(equip),
                                           "apos_ts": apos_ts}, getter)
    return curva_modbus([r for r in regs if str(r.get("slave_id")) == str(equip)])


class CurvasDoDia:
    """A curva de hoje de cada inversor, buscada aos pedaços (`apos_ts`): a 1ª busca traz o dia até agora, as
    seguintes só o que chegou depois. Dia passado é fixo: guardado inteiro por `TTL_PASSADO`. Cada curva fica num bloco só
    da memória (`compacto`, 25/12/2026: eram 281 MB em pontos soltos no worker), e quem lê recebe a de sempre."""
    TTL_HOJE = 300
    TTL_PASSADO = 6 * 3600

    def __init__(self):
        self._d = {}                                         # (fonte, pid, equip, dia) → {"ts", "curva": o bloco}
        self._lock = threading.Lock()

    def curva(self, fonte, pid, equip, dia, getter=None, agora=None):
        agora = time.time() if agora is None else agora
        k = (fonte, str(pid), str(equip), dia)
        with self._lock:
            ent = self._d.get(k)
        e_hoje = dia >= hoje()
        if ent and agora - ent["ts"] < (self.TTL_HOJE if e_hoje else self.TTL_PASSADO):
            return compacto.abre(ent["curva"])
        antes = compacto.abre(ent["curva"]) if (ent and e_hoje) else None
        apos = antes.get("ultimo_ts") if antes else None
        novo = curva_inversor(fonte, pid, equip, dia, apos_ts=apos, getter=getter)
        cur = junta(antes, novo) if apos is not None else novo
        bloco = compacto.guarda(cur)
        with self._lock:
            self._d[k] = {"ts": agora, "curva": bloco}
            for kk in [kk for kk, v in self._d.items() if kk[3] != hoje() and agora - v["ts"] > self.TTL_PASSADO]:
                self._d.pop(kk, None)
        return cur

    def guardada(self, fonte, pid, equip, dia):
        """A curva que JÁ está guardada, sem ir à rede (None se não há). Quem só persiste o que a varredura acabou de
        ler (o gêmeo digital, 30/11/2026) não pode gerar pedido ao supervisório, nem com a cópia vencida."""
        with self._lock:
            ent = self._d.get((fonte, str(pid), str(equip), dia))
        return compacto.abre(ent["curva"]) if ent else None
