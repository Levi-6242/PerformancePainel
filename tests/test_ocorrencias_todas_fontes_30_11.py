# -*- coding: utf-8 -*-
"""As Ocorrências da Sala de controle em todas as fontes e o aviso da OS de string (30/11/2026). Levi: "eu quero essa parte de ocorrências em todas as fontes de dados [...] Tanto de tracker
quanto de string"; "citou 5 [strings] e só uma segue parada. Aí tem que ter algum disclaimer ali na sala de controle"."""
import os

import app


def _sala():
    return open(os.path.join(app._AQUI, "templates", "sala_controle.html"), encoding="utf-8").read()


def test_as_ocorrencias_valem_para_todas_as_fontes():
    html = _sala()
    assert "const temOc = true, ocs = ocorrenciasDe(u);" in html
    assert 'doScadaGrid(u) || SKEY[u.g] === "pg", ocs' not in html


def test_o_aviso_da_os_de_string_fica_embaixo_da_ocorrencia():
    html = _sala()
    assert "avisoOs(u, o) + (on ?" in html
    for frase in ("concluída, mas", "sem estar em nenhuma OS", "confira se a OS pode ser fechada",
                  "nenhuma OS de recomposição de string no mês"):
        assert frase in html
    # o inversor de dois níveis do Fracttal casa com o de um nível da fonte pelo último número (Aparecida 3: 1.3 = 3)
    assert 'ocNumInv(k.slice(u.u.length + 1)).split(".").pop() === ni' in html


