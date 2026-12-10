# -*- coding: utf-8 -*-
"""O local da falha na tabela de chamados de tracker da Sala (Levi, 10/12/2026: "Na parte de trackers, abaixo fica os
trackers em chamados. E aí eu queria que criasse uma nova coluna com os motivos. Então, que é o local da falha").

O dado é do Nexus: a coluna `local_falha` do livro `nexus_chamados · fato_chamado` (o que a pessoa escolhe na tela de
Garantias, um ou mais de uma lista fechada, juntos por " + "; ou a carga do levantamento de 10/12/2026), com a linhagem
em `local_falha_por` ("tela" ou "levantamento"). A plataforma só lê e mostra; sem escolha, fica vazio (o componente da
marca nunca entra no lugar). Medido em 10/12: 129 dos 173 chamados de tracker em aberto com o local."""
import json
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

import pytest

import diag_tratamento as dt
import sala_chamados as sc

AGORA = datetime(2026, 12, 10, 15, 0)
SITE = "Thopen - Altair 1 - SP"
TPL = (Path(__file__).resolve().parent.parent / "plataforma" / "templates" / "sala_controle.html").read_text(encoding="utf-8")
DOIS = "TCU (controlador do tracker) + Motor / atuador"


def _ch(os_, code, **k):
    return dict({"os": os_, "codigo_ativo": code, "site_fracttal": SITE, "componente": "Estrutura Trackers",
                 "situacao": "aberto", "data_id_abertura": 20261201, "fabricante": "STI",
                 "status": "Aguardando retorno do Fabricante"}, **k)


CHAMADOS = (_ch(101, "ALT100-ETKR5.103", local_falha=DOIS, local_falha_por="levantamento"),
            _ch(102, "ALT100-ETKR1", local_falha="RSU", local_falha_por="tela"),
            _ch(103, "ALT100-ETKR2"))


def test_o_cabecalho_copiado_do_nexus_traz_o_local_no_fim():
    # a leitura do banco é por nome de coluna; a ordem é a do dono (`nexus/dados/fato_chamado.py`, CAB_CHAMADO)
    assert dt.CAB_CHAMADO[-2:] == ("local_falha", "local_falha_por")
    assert dt.CAB_CHAMADO[14:16] == ("status", "status_por") and len(dt.CAB_CHAMADO) == 18


def test_o_chamado_leva_o_local_e_de_onde_veio():
    itens = {x["os"]: x for x in sc.chamados_da_usina(CHAMADOS, sites=[SITE], agora=AGORA)}
    assert (itens[101]["local"], itens[101]["local_por"]) == (DOIS, "levantamento")
    assert (itens[102]["local"], itens[102]["local_por"]) == ("RSU", "tela")
    # ninguém escolheu: vazio. O componente da marca ("Estrutura Trackers") não entra no lugar
    assert (itens[103]["local"], itens[103]["local_por"]) == ("", "") and itens[103]["componente"] == "Estrutura Trackers"


class _Livro:
    def __init__(self, linhas):
        self._l = linhas

    def linhas(self):
        return self._l, False, "2026-12-10T15:00:00"


def _rota(monkeypatch, tmp_path, linhas):
    import app
    monkeypatch.setattr(app, "_dtr_chamados_livro", lambda: _Livro(linhas))
    monkeypatch.setattr(app, "_falhas_trk_nome_cadastro", lambda pid: "Altair 3 (75)")
    monkeypatch.setattr(app, "_trk_depara_usina", lambda f, n: {"usinas": ["Altair 3 (75)"], "usina_fracttal": SITE, "trackers": []})
    monkeypatch.setattr(app, "_trk_depara_carregar", lambda: {"por_usina": {}})
    monkeypatch.setattr(app, "_frac_fractall_map", lambda: {"altair 3 (75)": SITE})
    monkeypatch.setattr(app, "_falhas_os_trk_par", lambda f, pid, u, t: (None, "fora"))
    monkeypatch.setattr(app, "_SALA_CHAMADOS_TRK", sc.Ligacoes(str(tmp_path / "lig.json")))
    with app.app.test_client() as c:
        with c.session_transaction() as s:
            s["auth"] = True
        return c.get("/api/sala/chamados-trk?fonte=pv&pid=75&usina=Altair%203%20(75)&ids=TRK5").get_json()


def test_a_rota_entrega_o_local(monkeypatch, tmp_path):
    j = _rota(monkeypatch, tmp_path, [[c.get(k) for k in dt.CAB_CHAMADO] for c in CHAMADOS])
    assert j["ok"] and j["chamados_ok"]
    assert {x["os"]: (x["local"], x["local_por"]) for x in j["chamados"]} == {
        101: (DOIS, "levantamento"), 102: ("RSU", "tela"), 103: ("", "")}


def test_a_copia_do_livro_de_antes_da_coluna_nao_quebra(monkeypatch, tmp_path):
    # a cópia em disco gravada antes de 10/12 tem 16 valores por linha: o chamado aparece, sem o local, até a próxima leitura
    j = _rota(monkeypatch, tmp_path, [[c.get(k) for k in dt.CAB_CHAMADO[:16]] for c in CHAMADOS])
    assert j["ok"] and [(x["os"], x["local"]) for x in j["chamados"]] == [(101, ""), (102, ""), (103, "")]


def test_a_tabela_tem_a_coluna_entre_o_fabricante_e_a_situacao():
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    itens = sc.chamados_da_usina(CHAMADOS, sites=[SITE], agora=AGORA)
    i = TPL.index("function blocoChamadosTrk(ids) {")
    fim = '"</tbody></table></div></div>";'
    bloco = TPL[i:TPL.index(fim, i) + len(fim)] + "\n}"
    js = r"""
const esc = s => String(s == null ? "" : s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const nf = n => String(n), T = '<span class="zero">—</span>', HOJE = "2026-12-10", COR_CH = "blue", PODE = false;
let CHIDS; const escAberto = () => false, escCampo = () => "", chStatus = s => s;
const CHT = {d: {chamados_ok: true, lido_em: "2026-12-10T15:00:00", chamados: """ + json.dumps(itens) + r"""}};
""" + bloco + "\nconsole.log(JSON.stringify(blocoChamadosTrk(['TRK5'])));"
    p = subprocess.run([node, "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0, p.stderr
    html = json.loads(p.stdout)
    assert re.findall(r"<th[^>]*>([^<]*)</th>", html) == ["OS", "Ativo", "Fabricante", "Local da falha", "Situação",
                                                         "Aberto há", "Aberto em", "Tracker"]
    celulas = {}
    for tr in re.findall(r"<tr class=.*?</tr>", html, re.S):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        celulas[re.sub(r"<[^>]+>", "", tds[0])] = (tds[3], re.findall(r"<td[^>]*>", tr)[3])
    assert celulas["101"][0] == DOIS and "levantamento de 10/12/2026" in celulas["101"][1]
    assert celulas["102"][0] == "RSU" and "tela de Garantias do Nexus" in celulas["102"][1]
    # sem escolha: o traço, com o porquê na dica; nunca o componente
    assert re.sub(r"<[^>]+>", "", celulas["103"][0]) == "—" and "Ninguém escolheu" in celulas["103"][0]
    assert "Estrutura Trackers" not in celulas["103"][0]
