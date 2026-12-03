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


@pytest.mark.parametrize("h,m", [(6, 30), (6, 59), (20, 0), (20, 29)])
def test_reinicia_no_horario_marcado(h, m):
    """Levi, 03/12/2026: "reinicie o worker sempre antes de iniciar [...] às 7 horas da manhã e às 8 horas da noite"."""
    motivo = worker.motivo_para_reciclar(5, datetime(2026, 12, 3, h, m), 100, critico_mb=6500)
    assert motivo and "marcado" in motivo


@pytest.mark.parametrize("h,m", [(6, 29), (7, 0), (12, 30), (14, 20), (19, 59), (20, 30), (3, 10)])
def test_fora_do_horario_marcado_nao_reinicia_abaixo_do_critico(h, m):
    """Às 14:20 de 03/12/2026 o worker reciclou no meio do expediente e a subida dele travou o banco."""
    assert worker.motivo_para_reciclar(5, datetime(2026, 12, 3, h, m), 6000, critico_mb=6500) is None


def test_o_que_acabou_de_subir_nao_reinicia_de_novo_no_horario():
    assert worker.motivo_para_reciclar(0.5, datetime(2026, 12, 3, 6, 45), 100, critico_mb=6500) is None


def test_no_critico_recicla_a_qualquer_hora():
    m = worker.motivo_para_reciclar(5, datetime(2026, 12, 3, 14, 20), 6500, critico_mb=6500)
    assert m and "crítico" in m
    assert worker.motivo_para_reciclar(5, datetime(2026, 12, 3, 14, 20), 6499, critico_mb=6500) is None


def test_o_critico_espera_o_minimo_no_ar():
    assert worker.motivo_para_reciclar(1.9, datetime(2026, 12, 3, 14, 20), 9000, critico_mb=6500) is None


def test_critico_zero_desliga_so_o_critico():
    assert worker.motivo_para_reciclar(5, datetime(2026, 12, 3, 14, 20), 9000, critico_mb=0) is None
    assert worker.motivo_para_reciclar(5, datetime(2026, 12, 3, 20, 0), 100, critico_mb=0)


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
