# -*- coding: utf-8 -*-
"""O relatório de memória mede primeiro os caches grandes (Desempenho, 02/12/2026; auditoria de 02/11, achado 6).

O caso: o Raio-X de 02/12/2026 mostrou o worker em 5,1 GB e o relatório dele "parou no teto de tempo" sem nenhuma
variável: na ordem do sys.modules os 3 s acabavam antes dos caches grandes. Agora vêm primeiro os caches que o faxineiro
conhece (e os da lista fixa), depois as variáveis com mais itens, e só então o resto."""
import app


def test_mede_primeiro_os_conhecidos_e_depois_os_com_mais_itens(monkeypatch, tmp_path):
    medidos = []

    def tamanho(valor, vistos, prazo=None):
        medidos.append(id(valor))
        return 2 * 2**20
    grande = {i: i for i in range(5000)}
    monkeypatch.setattr(app, "_tamanho_estimado", tamanho)
    monkeypatch.setattr(app, "_RELATORIO_ESTADO", {})          # sem a medida que outro teste deixou
    monkeypatch.setattr(app, "_zz_grande_de_teste", grande, raising=False)
    monkeypatch.setattr(app, "_sunop_curva_cache", {"a": 1})
    rel = app._relatorio_memoria_worker(pasta=str(tmp_path), teto=10_000, arquivo="rel.json")
    conhecidos = {r[1] for r in app._JANITOR_REG} | set(app._RELATORIO_PRIMEIRO)
    nomes = [c["nome"].split(".", 1)[1] for c in rel["caches"]]
    # todos os conhecidos antes de qualquer outro
    primeiro_outro = next(i for i, n in enumerate(nomes) if n not in conhecidos)
    assert all(n in conhecidos for n in nomes[:primeiro_outro])
    assert not any(n in conhecidos for n in nomes[primeiro_outro:])
    # entre os outros, o de 5.000 itens vem antes dos menores
    outros = [c for c in rel["caches"][primeiro_outro:] if "itens" in c]
    # mais itens primeiro (na suíte inteira outro teste deixa no app uma variável com mais de 5.000, então não é a 1ª)
    assert [c["itens"] for c in outros] == sorted((c["itens"] for c in outros), reverse=True)
    assert any(c["nome"].endswith("_zz_grande_de_teste") and c["itens"] == 5000 for c in outros)
    assert medidos.index(id(app._sunop_curva_cache)) < medidos.index(id(grande))


def test_o_teto_de_tempo_corta_depois_dos_conhecidos(monkeypatch, tmp_path):
    relogio = {"t": 0.0}

    def tamanho(valor, vistos, prazo=None):
        relogio["t"] += 0.1
        return 2 * 2**20
    monkeypatch.setattr(app, "_tamanho_estimado", tamanho)
    monkeypatch.setattr(app, "_RELATORIO_ESTADO", {})          # sem a medida que outro teste deixou
    monkeypatch.setattr(app.time, "thread_time", lambda: relogio["t"])
    monkeypatch.setattr(app, "_RELATORIO_TETO_S", 0.25)
    monkeypatch.setattr(app, "_pv_trk_dia_cache", {"x": 1})
    rel = app._relatorio_memoria_worker(pasta=str(tmp_path), teto=50, arquivo="rel.json")
    # a 3ª passou do teto no meio: fica para a passada seguinte, e não pela metade (25/12/2026)
    assert rel["parcial"] and len(rel["caches"]) == 2
    conhecidos = {r[1] for r in app._JANITOR_REG} | set(app._RELATORIO_PRIMEIRO)
    assert all(c["nome"].split(".", 1)[1] in conhecidos for c in rel["caches"])


def test_o_relatorio_enxerga_objeto_com_atributos_e_slots():
    """09/12/2026: um Workbook do openpyxl (o BD_Thopen inteiro) contava como uns bytes; o relatório do web explicava
    ~360 MB dos 3,6 GB."""
    import openpyxl
    from app import _tamanho_estimado

    wb = openpyxl.Workbook()
    ws = wb.active
    for r in range(1, 401):
        for c in range(1, 11):
            ws.cell(row=r, column=c, value=f"valor {r}-{c}")
    assert _tamanho_estimado(wb, set()) > 200_000          # 4 mil células com texto

    class ComSlots:
        __slots__ = ("dado",)

        def __init__(self):
            self.dado = ["x" * 1000] * 50

    assert _tamanho_estimado(ComSlots(), set()) > 1000
