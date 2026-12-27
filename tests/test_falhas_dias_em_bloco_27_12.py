# -*- coding: utf-8 -*-
"""O registro das falhas de strings com um bloco por dia (27/12/2026): o mesmo dado e o mesmo arquivo, sem abrir tudo."""
import gzip
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plataforma"))
import app  # noqa: E402
import dias_em_bloco as db  # noqa: E402

DADO = {"2026-11-02": {"pv": {"7": {"usina": "Usina São João \"A\"", "ts": 1.5e9, "mortas": [
            {"inversor": "INV 1", "string": "Ipv3", "saiu": "09:10", "trechos": [["09:10", None]], "sempre_zero": False}],
            "vivas": {"INV 1": 12}, "sombras": []}}, "pg": {}},
        "2026-11-01": {"sunop": {"A1": {"usina": "B, {x}: [y]", "ts": 2, "mortas": [], "vivas": {}, "sombras": []}}},
        "2026-11-03": {}}


@pytest.fixture
def arq(tmp_path, monkeypatch):
    p = tmp_path / "falhas_strings.json"
    p.write_text(json.dumps(DADO, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(app, "_FALHAS_STR_PATH", str(p))
    monkeypatch.setattr(app, "_FALHAS_MORTAS", {})
    return p


def test_le_como_o_dicionario(arq):
    d = db.DiasEmBloco.ler(str(arq))
    assert dict(d) == DADO and list(d) == list(DADO) and len(d) == 3 and bool(d)
    assert d.get("2026-01-01") is None and "2026-11-03" in d and "x" not in d
    with pytest.raises(KeyError):
        d["2026-01-01"]
    assert len(d._abertos) <= db.ABERTOS


def test_grava_o_mesmo_arquivo_byte_a_byte(arq, tmp_path):
    db.DiasEmBloco.ler(str(arq)).gravar(str(tmp_path / "b.json"))
    assert (tmp_path / "b.json").read_bytes() == arq.read_bytes()
    db.DiasEmBloco().gravar(str(tmp_path / "vazio.json"))
    assert (tmp_path / "vazio.json").read_text() == "{}"


@pytest.mark.parametrize("texto", ["", "[]", "{", '{"a": 1', '{"a": 1,}', '{"a": {}} x', '{"a" {}}', '{a: 1}', "null"])
def test_arquivo_ruim_nao_vira_registro(tmp_path, texto):
    p = tmp_path / "x.json"
    p.write_text(texto, encoding="utf-8")
    assert db.DiasEmBloco.ler(str(p)) is None
    assert db.DiasEmBloco.ler(str(tmp_path / "nao_existe.json")) is None


@pytest.mark.parametrize("texto", ["{}", ' { "a" : {"b": [1, 2]} ,\n "c":{} } '])
def test_espaco_e_quebra_de_linha_valem(tmp_path, texto):
    p = tmp_path / "x.json"
    p.write_text(texto, encoding="utf-8")
    assert dict(db.DiasEmBloco.ler(str(p))) == json.loads(texto)


def test_junta_o_que_a_regua_achou_igual_a_antes(arq, monkeypatch):
    """A conta de antes (abrir tudo, `setdefault`/`update`, `json.dump`) e a de agora dão o mesmo arquivo."""
    nova = {"usina": "Usina Nova", "ts": 3.25, "mortas": [{"trechos": [("10:00", "11:00")]}], "vivas": {"INV 1": 2}}
    monkeypatch.setattr(app, "FALHAS_INI", "2026-11-01")
    monkeypatch.setattr(app, "_FALHAS_MORTAS", {("pv", "2026-11-02"): {"7": nova, "8": nova}, ("axis", "2026-11-04"): {"9": nova},
                                                ("pv", "2026-10-31"): {"7": nova}})
    base = json.loads(arq.read_text(encoding="utf-8"))
    for (fonte, dia), us in app._FALHAS_MORTAS.items():
        if dia >= app.FALHAS_INI:
            base.setdefault(dia, {}).setdefault(fonte, {}).update(us)
    esperado = json.dumps(base, ensure_ascii=False)
    r = app._falhas_persistir_mortas()
    assert arq.read_text(encoding="utf-8") == esperado
    assert dict(r) == json.loads(esperado)
    assert not os.path.exists(str(arq) + ".tmp")


def test_sem_novidade_nao_regrava(arq):
    antes = arq.stat().st_mtime_ns
    assert dict(app._falhas_persistir_mortas()) == DADO
    assert arq.stat().st_mtime_ns == antes


def test_os_insumos_saem_iguais_aos_do_dicionario(arq, tmp_path, monkeypatch):
    monkeypatch.setattr(app, "_falhas_insumos_arquivo", lambda mes: str(tmp_path / f"{mes}.gz"))
    monkeypatch.setattr(app, "_falhas_insumos_pedido", lambda: str(tmp_path / "pedido"))
    monkeypatch.setattr(app, "_versao_plataforma", lambda: {})
    lidos = []
    for mes, reg in (("a", DADO), ("b", db.DiasEmBloco.ler(str(arq)))):
        assert app._falhas_insumos_guardar(mes, "i", "f", {"mortas_curva": reg, "book": {"x": {1: 2}}}, forcar=True)
        with gzip.open(tmp_path / f"{mes}.gz", "rt", encoding="utf-8") as f:
            d = json.load(f)
        lidos.append({k: v for k, v in d.items() if k not in ("mes", "guardado_em")})
    assert lidos[0] == lidos[1] and lidos[1]["mortas_curva"] == DADO
