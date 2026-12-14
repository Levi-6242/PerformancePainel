# -*- coding: utf-8 -*-
"""O acompanhamento que SOBROU numa usina sem string fora tem de dar para zerar (Levi, 14/12/2026).

Com o print da lateral da Sala (AXIS: PEIII 3 fora e 3 em acompanhamento; PEII nenhuma fora e 2 em acompanhamento): "eu
não consigo editar as strings de acompanhamento quando não tem nenhuma string aberta, que eu queria trocar por 0 [...]
Libera aí pra eu editar".

A célula Ac. da usina só aceitava o clique com string fora agora (ou com mais de 2 h sem corrente no dia): as strings da
PEII voltaram, o 2 digitado ficou e não havia como tirar (a soma da fonte seguia em laranja por causa dele). Agora a
célula abre também quando há acompanhamento sobrando; como o teto do campo é o que está fora (nenhuma), o que se grava é
zero. A usina sem string fora e sem acompanhamento segue sem campo: não há o que acompanhar."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

import test_sala_fontes_em_tabela_10_12 as T

TPL = (Path(__file__).resolve().parent.parent / "plataforma" / "templates" / "sala_controle.html").read_text(encoding="utf-8")

DADOS = {"falhas_em": "2026-12-14 12:58:00", "novas": {"s": [], "t": []},
         "grupos": [{"id": "axis", "usinas": [T.U("PEIII", "atencao", sf=3, sa=3), T.U("PEII", sa=2), T.U("Linhares 1"), T.U("Marialva", sd=1, sa=1)]}]}


def _arvore(monkeypatch, pode=True):
    monkeypatch.setattr(T, "DADOS", DADOS)
    return T._arvore(abertos=("axis",), pode=pode)


def test_o_acompanhamento_sobrando_abre_para_zerar(monkeypatch):
    h = _arvore(monkeypatch)
    ac = T._usina(h, "PEII")["f"][2]
    assert T._cel(T._usina(h, "PEII")) == ["—", "2", "—", "—"]
    assert T._cls(ac) == ["ac", "ed"] and ac["a"].get("data-ac") == "1"
    assert ac["a"]["title"] == "Em acompanhamento: 2, e nenhuma string fora agora (sobrou de quando havia). Clique para zerar"


def test_o_resto_da_lateral_nao_muda(monkeypatch):
    h = _arvore(monkeypatch)
    assert T._usina(h, "PEIII")["f"][2]["a"]["title"] == "Em acompanhamento: 3 de 3 fora. Clique para mudar"
    assert T._usina(h, "Marialva")["f"][2]["a"]["title"] == "Em acompanhamento: 1 de 1 com mais de 2 h sem corrente hoje. Clique para mudar"
    vazia = T._usina(h, "Linhares 1")["f"][2]
    assert "ed" not in T._cls(vazia)                                          # sem string fora e sem acompanhamento: nada a editar
    assert T._cel(T._fonte(h, "axis")) == ["3", "6", "—", "—"]


def test_quem_so_le_nao_zera(monkeypatch):
    ac = T._usina(_arvore(monkeypatch, pode=False), "PEII")["f"][2]
    assert "ed" not in T._cls(ac) and "Clique" not in ac["a"]["title"]


def _muda(u, digitado, pode=True):
    """Roda o trecho REAL do `change` do campo (.aci) no node, com a usina `u` e o valor digitado."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    i = TPL.index('if (x.classList.contains("aci")) {')
    bloco = TPL[i:TPL.index("\n  if (x.dataset.sdiaCampo", i)]
    js = "\n".join([
        "const u = %s, S = {grava: [], toast: [], acomp: []}, PODE = %s, VKEY = {axis: 'sg'};" % (json.dumps(u), "true" if pode else "false"),
        "const todas = () => [u], desenhar = () => {}, toast = t => S.toast.push(t), poeAcomp = (z, v) => { z.sa = v; S.acomp.push(v); };",
        "const grava = (rota, corpo) => { S.grava.push([rota, corpo]); return Promise.resolve(); };",
        "const x = {value: %s, classList: {contains: c => c === 'aci'}, blur() {}, closest: () => ({dataset: {u: u.u, g: u.g}}), dataset: {}};" % json.dumps(digitado),
        "const troca = () => { " + bloco + "\n };",                           # o trecho sai por `return` quando não há o que gravar
        "(async () => { troca(); await new Promise(r => setTimeout(r, 0)); console.log(JSON.stringify(S)); })();"])
    p = subprocess.run([node, "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def _u(**k):
    return dict(T.U("PEII", **k), g="axis", pid="77")


def test_sem_string_fora_o_que_se_grava_e_zero():
    for digitado in ("0", "", "5", "2"):                                      # o teto é o que está fora: nenhuma
        s = _muda(_u(sa=2), digitado)
        assert s["grava"] == [["/api/state/tracking", {"key": "sg:77", "value": None}]] and s["acomp"] == [0]
        assert s["toast"] == ["Acompanhamento zerado: nenhuma string fora agora"]


def test_com_string_fora_segue_como_era():
    s = _muda(_u(sf=3, sa=3), "1")
    assert s["grava"] == [["/api/state/tracking", {"key": "sg:77", "value": 1}]] and s["toast"] == ["Em acompanhamento: 1 de 3 fora"]
    assert _muda(_u(sf=3, sa=3), "9")["grava"] == []                          # 9 vira 3, que já era: nada a gravar
    assert _muda(_u(sa=2), "0", pode=False)["grava"] == []                    # quem só lê não grava
