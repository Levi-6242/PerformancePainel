# -*- coding: utf-8 -*-
"""A válvula de memória do worker (Desempenho, 02/12/2026).

O caso: o Raio-X do Nexus em 02/12/2026 mostrou o worker de 3,1 GB às 16:20 para 4,5 GB e 0,8 GB no swap às 17:13, e
5,1 GB e 1,2 GB às 17:40, com a máquina de 14,9 GB trocando com o disco e o banco e o Nexus lentos juntos. De manhã ele
tinha ~21 h no ar: a reciclagem das 03h saía por `return`, que espera as threads de fundo (auditoria de 02/11, achado 10).
Agora ele se recicla também pela memória (fora das janelas da ronda e com um mínimo no ar) e sai já, com código de
falha, para o serviço o subir de volta."""
from datetime import datetime

import pytest

import worker


def test_recicla_pela_memoria_fora_da_ronda():
    assert worker.motivo_para_reciclar(3, datetime(2026, 12, 2, 20, 40), 6300, teto_mb=4500)
    assert "6300" in worker.motivo_para_reciclar(3, datetime(2026, 12, 2, 20, 40), 6300, teto_mb=4500)


def test_abaixo_do_teto_nao_recicla():
    assert worker.motivo_para_reciclar(5, datetime(2026, 12, 2, 20, 40), 4499, teto_mb=4500) is None
    assert worker.motivo_para_reciclar(5, datetime(2026, 12, 2, 20, 40), 4500, teto_mb=4500)   # no teto, recicla


def test_logo_depois_de_subir_nao_recicla_pela_memoria():
    """O backfill depois de subir também enche: sem o mínimo no ar, ele se reciclaria em laço."""
    assert worker.motivo_para_reciclar(1.9, datetime(2026, 12, 2, 20, 40), 9000, teto_mb=4500) is None


# 03/12/2026 é quarta-feira
@pytest.mark.parametrize("h,m", [(7, 0), (9, 30), (11, 59), (13, 30), (14, 20), (18, 59)])
def test_no_expediente_o_teto_espera_a_hora_quieta(h, m):
    """Às 14:20 de 03/12/2026 a válvula reciclou no meio do expediente e a subida do worker travou o banco por 6 min."""
    assert worker.motivo_para_reciclar(5, datetime(2026, 12, 3, h, m), 5000, teto_mb=4500, critico_mb=6500) is None


@pytest.mark.parametrize("dia,h,m", [(3, 12, 0), (3, 13, 29), (3, 19, 0), (3, 6, 59), (3, 23, 0), (5, 14, 0), (6, 10, 0)])
def test_no_almoco_de_noite_e_no_fim_de_semana_o_teto_recicla(dia, h, m):
    assert worker.motivo_para_reciclar(5, datetime(2026, 12, dia, h, m), 5000, teto_mb=4500, critico_mb=6500)


def test_no_critico_recicla_a_qualquer_hora():
    m = worker.motivo_para_reciclar(5, datetime(2026, 12, 3, 14, 20), 6500, teto_mb=4500, critico_mb=6500)
    assert m and "crítico" in m
    assert worker.motivo_para_reciclar(5, datetime(2026, 12, 3, 14, 20), 6499, teto_mb=4500, critico_mb=6500) is None


def test_o_critico_tambem_espera_o_minimo_no_ar():
    assert worker.motivo_para_reciclar(1, datetime(2026, 12, 3, 14, 20), 9000, teto_mb=4500, critico_mb=6500) is None


def test_teto_zero_desliga_a_valvula():
    assert worker.motivo_para_reciclar(5, datetime(2026, 12, 2, 20, 40), 9000, teto_mb=0) is None


def test_a_das_03h_segue():
    assert worker.motivo_para_reciclar(12, datetime(2026, 12, 3, 3, 10), 100, teto_mb=4500)
    assert worker.motivo_para_reciclar(11.9, datetime(2026, 12, 3, 3, 10), 100, teto_mb=4500) is None


def test_memoria_soma_o_residente_e_o_swap():
    status = "Name:\tpython\nVmRSS:\t 4718592 kB\nVmSwap:\t1048576 kB\nThreads:\t40\n"
    assert worker._memoria_mb(lambda: status) == 5632


def test_memoria_sem_proc_e_zero():
    def falha():
        raise OSError("sem /proc")
    assert worker._memoria_mb(falha) == 0


def test_sai_ja_com_codigo_de_falha(capsys):
    saidas = []
    worker._sair_para_reciclar("memória em 6300 MB", sair=saidas.append)
    assert saidas == [worker.SAIDA_PARA_RECICLAR] and worker.SAIDA_PARA_RECICLAR != 0
    assert "6300" in capsys.readouterr().out


def test_o_laco_usa_a_valvula(monkeypatch):
    chamadas = []
    monkeypatch.setattr(worker.time, "sleep", lambda s: None)
    monkeypatch.setattr(worker, "_memoria_mb", lambda: 9000)
    monkeypatch.setattr(worker, "motivo_para_reciclar", lambda horas, agora, mem: chamadas.append(mem) or "teste")

    class _Saiu(BaseException):
        pass

    def sair(motivo):
        raise _Saiu(motivo)
    monkeypatch.setattr(worker, "_sair_para_reciclar", sair)
    monkeypatch.setattr(worker.app, "_limita_arenas", lambda: False)
    monkeypatch.setattr(worker.app, "_carregar_estado_do_disco", lambda: None)
    monkeypatch.setattr(worker.app, "_iniciar_loops_de_fundo", lambda: None)
    with pytest.raises(_Saiu):
        worker.main()
    assert chamadas == [9000]
