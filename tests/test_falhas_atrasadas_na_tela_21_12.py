"""A linha de frescor da Sala diz quando as falhas do mês pararam de sair (21/12/2026).

Naquele dia o pacote ficou nas 13:00 até a noite e a tela mostrava a hora dele no mesmo cinza de sempre: ninguém soube."""
import os
import shutil
import subprocess

import pytest

NODE = shutil.which("node")
TELA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plataforma", "templates", "sala_controle.html")


@pytest.mark.skipif(not NODE, reason="sem node")
@pytest.mark.parametrize("em,agora,atrasada", [
    ("2026-12-21 13:00", "2026-12-21T14:20:00", False),
    ("2026-12-21 13:00", "2026-12-21T15:01:00", True),
    ("2026-12-21 13:00", "2026-12-21T18:15:00", True),
    ("2026-12-20 23:50", "2026-12-21T00:30:00", False),
])
def test_a_tela_diz_que_as_falhas_estao_atrasadas(em, agora, atrasada):
    with open(TELA, encoding="utf-8") as f:
        s = f.read()
    i = s.index("const FALHAS_VELHA_H")
    corpo = s[i:s.index("function desenhar() {", i)]
    js = ("const dm=x=>x.slice(8,10)+'/'+x.slice(5,7),esc=x=>x;" + corpo
          + f";console.log(falhasDe('{em}',new Date('{agora}')));console.log(falhasDe(''));")
    r = subprocess.run([NODE, "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr
    linha, vazia = r.stdout.split("\n")[:2]
    assert em[11:] in linha and ("(atrasadas)" in linha) is atrasada and ("--alerta" in linha) is atrasada
    assert vazia == ""
