# -*- coding: utf-8 -*-
"""As ligações usina ↔ código ↔ Fracttal ↔ plant_id (30/11/2026). Levi: "arruma os códigos que não chegam à usina [...]
deixe essas ligações o mais clara possíveis". Os casos de novembro: a Aparecida do Taboado (o código da Info Geral com a
parte, ADT100-1, e a OS com a base, ADT100-INVR1.10), a Boa Esperança (a linha "1 e 2" da Info Geral), a Aparecida 3 (o
"Inversor 5" da fonte é o "1.5" do Fracttal), a Cambé (sem curva por string no mês), a Gravatá II (APOL-GVT200 no
Fracttal) e a Nova Iguaçu (sem código na Info Geral, THPN-NVI100 no Registro mestre do Nexus)."""
import app
from test_falhas_operacao_cliente import COD, PID, monta_os, os_str  # noqa: F401
from test_falhas_vincular_os import fr  # noqa: F401  (o dublê do Fracttal)

USINA = app._macro_usina_nome("Inhapi") or "Inhapi"


def _regua(inv="Inversor 3.3"):
    m = {"inversor": inv, "string": "Ipv4", "saiu": "07:00", "voltou": None, "min_morta": 600, "trechos": [["07:00", None]],
         "criterio": {"zerada": 600, "abaixo_das_vizinhas": 0}, "ini_producao": "06:30", "fim_producao": "17:30",
         "sempre_zero": False}
    return {"2026-10-02": {"pv": {PID: {"usina": "Inhapi", "ts": 0, "mortas": [m], "vivas": {inv: 22}}}}}


def test_o_codigo_com_a_parte_na_info_geral_casa_pela_base(monkeypatch):
    monkeypatch.setattr(app, "USINA_COD", {**app.USINA_COD, "inhapi": COD + "-1"})          # "INP100-1", como "ADT100-1"
    (o,) = monta_os([os_str("18629", "2026-10-02", prefixo=None, cit=(4,))], mortas=_regua())["strings_os"]
    assert (o["usina"], o["plant_id"]) == (USINA, PID)


def test_a_linha_que_junta_as_plantas_perde_para_a_parte(monkeypatch):
    monkeypatch.setattr(app, "USINA_COD", {**app.USINA_COD, "inhapi": COD + "-1", "inhapi 1 e 2": COD})
    monkeypatch.setattr(app, "INFO_GERAL", {**(app.INFO_GERAL or {}), "inhapi 1 e 2": {"usina": "Inhapi 1 e 2"}})
    (o,) = monta_os([os_str("18934", "2026-10-02", prefixo=None, cit=(4,))], mortas=_regua())["strings_os"]
    assert (o["usina"], o["plant_id"]) == (USINA, PID)


def test_o_inversor_de_um_nivel_da_o_plant_id_e_o_rotulo_segue_o_da_os(monkeypatch):
    monkeypatch.setattr(app, "USINA_COD", {**app.USINA_COD, "inhapi": COD})
    (o,) = monta_os([os_str("19693", "2026-10-02", inv="1.3", cit=(4,))], mortas=_regua("Inversor 3"))["strings_os"]
    assert o["plant_id"] == PID and o["inversor"].endswith("1.3")          # a chave publicada não muda


def test_a_usina_com_um_plant_id_so_da_o_plant_id_sem_curva_no_inversor(monkeypatch):
    monkeypatch.setattr(app, "USINA_COD", {**app.USINA_COD, "inhapi": COD})
    (o,) = monta_os([os_str("20260", "2026-10-02", inv="1.19", cit=(1,))], mortas=_regua())["strings_os"]
    assert o["plant_id"] == PID


def test_o_prefixo_do_cliente_vem_do_nexus_e_a_busca_acha_a_apolo(fr, monkeypatch):
    monkeypatch.setattr(app, "_nexus_codigos", lambda: {"prefixos": {"GVT200": ["APOL"], "IPX100": ["THPN", "2C"]},
                                                         "por_nome": {}})
    fr.ativos["APOL-GVT200-INVR1.5"] = 601
    assert app._frac_ativo("GVT200-INVR1.5")["code"] == "APOL-GVT200-INVR1.5"
    assert app._prefixo_unico_nexus("GVT200") == "APOL"
    assert app._prefixo_unico_nexus("IPX100") is None                       # a base de dois clientes nunca ganha prefixo daqui


def test_sem_codigo_na_info_geral_vale_o_do_registro_mestre(monkeypatch):
    monkeypatch.setattr(app, "_nexus_codigos", lambda: {"prefixos": {}, "por_nome": {"NOVA IGUACU": "NVI100"}})
    monkeypatch.setattr(app, "USINA_COD", {k: v for k, v in app.USINA_COD.items() if "iguacu" not in k})
    assert app._tk_str_cod_bruto_da_linha("Nova Iguaçu") == "NVI100"
