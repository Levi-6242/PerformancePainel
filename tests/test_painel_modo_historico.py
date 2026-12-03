# -*- coding: utf-8 -*-
"""Modo histórico do painel (Levi, 14/09/2026): usinas SEM fonte ao vivo entram na parede e ganham
um diagnóstico histórico. Trava os marcadores das duas telas + o endpoint de tickets. A régua da
disponibilidade por inversor (cascata da cabine) tem teste próprio em test_disp_por_inversor.py."""
import pathlib

import app

RAIZ = pathlib.Path(app.__file__).resolve().parents[1]
APP = (RAIZ / "plataforma" / "app.py").read_text(encoding="utf-8")
DISP = (RAIZ / "plataforma" / "disponibilidade.py").read_text(encoding="utf-8")


def test_endpoint_tickets_trackers_existe():
    assert '@app.route("/api/g/tickets-trackers")' in APP
    assert "def api_g_tickets_trackers():" in APP
    assert '"tem_ticket": bool(nums) or bool(tu)' in APP


def test_disponibilidade_emite_por_inversor():
    assert "def _disp_por_inversor(" in DISP
    assert "\"inversores\": disp_inv.get(u, [])" in DISP
