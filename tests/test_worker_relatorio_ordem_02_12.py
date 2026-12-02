# -*- coding: utf-8 -*-
"""O relatório de memória mede primeiro os caches grandes (Desempenho, 02/12/2026; auditoria de 02/11, achado 6).

O caso: o Raio-X de 02/12/2026 mostrou o worker em 5,1 GB e o relatório dele "parou no teto de tempo" sem nenhuma
variável: na ordem do sys.modules os 3 s acabavam antes dos caches grandes. Agora vêm primeiro os caches que o faxineiro
conhece (e os da lista fixa), depois as variáveis com mais itens, e só então o resto."""
import app


def test_mede_primeiro_os_conhecidos_e_depois_os_com_mais_itens(monkeypatch, tmp_path):
    medidos = []

    def tamanho(valor, vistos):
        medidos.append(id(valor))
        return 2 * 2**20
    grande = {i: i for i in range(5000)}
    monkeypatch.setattr(app, "_tamanho_estimado", tamanho)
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
    assert outros[0]["nome"].endswith("_zz_grande_de_teste") and outros[0]["itens"] == 5000
    assert medidos.index(id(app._sunop_curva_cache)) < medidos.index(id(grande))


def test_o_teto_de_tempo_corta_depois_dos_conhecidos(monkeypatch, tmp_path):
    relogio = {"t": 0.0}

    def tamanho(valor, vistos):
        relogio["t"] += 0.1
        return 2 * 2**20
    monkeypatch.setattr(app, "_tamanho_estimado", tamanho)
    monkeypatch.setattr(app.time, "monotonic", lambda: relogio["t"])
    monkeypatch.setattr(app, "_RELATORIO_TETO_S", 0.25)
    monkeypatch.setattr(app, "_pv_trk_dia_cache", {"x": 1})
    rel = app._relatorio_memoria_worker(pasta=str(tmp_path), teto=50, arquivo="rel.json")
    assert rel["parcial"] and len(rel["caches"]) == 3
    conhecidos = {r[1] for r in app._JANITOR_REG} | set(app._RELATORIO_PRIMEIRO)
    assert all(c["nome"].split(".", 1)[1] in conhecidos for c in rel["caches"])
