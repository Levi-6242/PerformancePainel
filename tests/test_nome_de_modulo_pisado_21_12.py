"""Um apelido de módulo não pode ser reaproveitado no mesmo arquivo (21/12/2026).

O caso: em 12/12 o `app.py` ganhou `import inicio_performance as _ip` 16 mil linhas abaixo de `import inv_padrao as _ip`. O
Python não reclama, o apelido passa a ser o do segundo, e a régua de padrão por inversor falhou calada por 10 dias."""
import ast
import glob
import os

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARQUIVOS = sorted(glob.glob(os.path.join(RAIZ, "plataforma", "*.py")) + glob.glob(os.path.join(RAIZ, "thopen", "*.py")))


def _origens(corpo, out):
    """{nome: [de onde ele vem]} do nível do módulo, entrando em if/try/with (a reserva `= None` do import não conta)."""
    for n in corpo:
        if isinstance(n, ast.Import):
            for a in n.names:
                topo = a.name.split(".")[0]
                out.setdefault(a.asname or topo, set()).add(f"import {a.name if a.asname else topo}")
        elif isinstance(n, ast.ImportFrom):
            for a in n.names:
                out.setdefault(a.asname or a.name, set()).add(f"from {n.module} import {a.name}")
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out.setdefault(n.name, set()).add(f"def na linha {n.lineno}")
        for k in ("body", "orelse", "finalbody"):
            if isinstance(n, (ast.If, ast.Try, ast.With)):
                _origens(getattr(n, k, None) or [], out)
        for h in getattr(n, "handlers", None) or []:
            _origens(h.body, out)
    return out


def test_o_teste_pega_o_caso():
    achado = _origens(ast.parse("import inv_padrao as _ip\nimport os\nimport os.path\nimport inicio_performance as _ip\n").body, {})
    assert len(achado["_ip"]) == 2 and len(achado["os"]) == 1


@pytest.mark.parametrize("arq", ARQUIVOS, ids=os.path.basename)
def test_nenhum_nome_do_modulo_tem_duas_origens(arq):
    with open(arq, encoding="utf-8-sig") as f:
        achado = _origens(ast.parse(f.read()).body, {})
    assert {k: sorted(v) for k, v in achado.items() if len(v) > 1} == {}
