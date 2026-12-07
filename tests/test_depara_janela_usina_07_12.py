# -*- coding: utf-8 -*-
"""A janela "Ligar a..." do Nexus (Base > Metas e equipamentos) abre o De-para com ?janela=1&usina=<nome> (07/12/2026,
Levi: "Voce clica em ligar a e aparece uma janela pequena onde nao tem nem o nome da UFV filtrado"): o nome vai para a
busca da lista e a usina fica escolhida quando e o nome de UMA usina do cadastro; na janela a lista ocupa a altura."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

TPL = Path(__file__).resolve().parents[1] / "plataforma" / "templates" / "depara.html"


def test_a_usina_do_nexus_vai_para_a_busca_e_fica_escolhida():
    h = TPL.read_text(encoding="utf-8")
    assert "get('usina')" in h and "$('uBusca').value = doNexus;" in h
    assert "if(igual.length === 1){" in h and "SEL = igual[0].chave;" in h and "!atual()" in h
    assert "html.janela .plista{max-height:calc(100vh - 260px)" in h


@pytest.mark.skipif(not shutil.which("node"), reason="sem o node")
def test_os_scripts_da_tela_tem_sintaxe_valida(tmp_path):
    h = TPL.read_text(encoding="utf-8")
    for n, b in enumerate(re.findall(r"<script>(.*?)</script>", h, re.S)):
        f = tmp_path / f"b{n}.js"
        f.write_text(re.sub(r"\{%.*?%\}", "", b, flags=re.S), encoding="utf-8")
        r = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
        assert r.returncode == 0, (n, r.stderr[:500])
