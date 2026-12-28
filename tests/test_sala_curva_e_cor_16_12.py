# -*- coding: utf-8 -*-
"""A curva que não chegou e a cor da usina, ditas para quem não é da Performance (Levi, 16/12/2026).

O caso: o Herbert abriu a Matão 2 (API PV, 10 inversores, 230 strings) no dia 14/12 e a Sala disse "Não consegui ler a
curva: a fonte não respondeu em 90 s; COS: não há logger desta usina no Monitoramento do COS", enquanto o portal da PV
Operation mostrava a curva do dia. Levi: "tem que ter a mensagem correta, até para as pessoas que não são da performance,
que não sabem muito o que está acontecendo, terem a informação clara do que aconteceu".

O porquê, no código: o dia passado da API PV sai do histórico dela (`custom_query`, com 120 s de prazo por consulta, e
uma por inversor na usina grande demais), e a tela desistia aos 90 s, com o recado para sempre e sem nova tentativa. O
servidor seguia montando e guardava o dia, mas nada voltava a pedir; e um segundo pedido abria OUTRA busca paga por cima
da primeira. Agora: uma montagem por chave no servidor (quem chega durante ela espera e leva a mesma resposta), a tela
pede de novo UMA vez dizendo que continua esperando, e o recado final diz o que houve, sem culpar a usina.

E: "aquelas cores ali do lado das usinas, verde, vermelho, laranja, eu gostaria que ao passar o mouse em cima da usina ou
em cima daquela bolinha, explicasse exatamente por que está naquela cor". A frase sai da régua do macro com os números
da linha (`sala_controle.cor_porque`). De passagem: a usina SEM PRODUÇÃO (Ibaté 2, 12 de 12 inversores parados, às 09:11)
saía com a bolinha VERDE, porque a tela não tinha cor para essa situação.
"""
import json
import os
import shutil
import subprocess
import threading
import time

import pytest

import sala_controle as S

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SALA = open(os.path.join(RAIZ, "plataforma", "templates", "sala_controle.html"), encoding="utf-8").read()
NODE = shutil.which("node")
sem_node = pytest.mark.skipif(not NODE, reason="node não instalado")


# ── a cor da usina: os casos de produção de 16/12/2026 09:11 ────────────────────────────────────────────────────────
def _u(st, causa, off=0, n=10, sf=0, **k):
    return dict({"status": st, "causa": causa, "inv_off": off, "qtd_inversores": n, "strings_faltando": sf}, **k)


@pytest.mark.parametrize("u, esperado", [
    (_u("critico", "1 inversor(es) parado(s) · 34 string(s) abaixo do esperado", off=1, n=5, sf=34),
     "Vermelho (crítico): 1 inversor parado de 5, com a usina gerando, e 34 strings abaixo do esperado."),      # Embu Guaçu 2
    (_u("critico", "5 string(s) abaixo do esperado", n=5, sf=5),
     "Vermelho (crítico): 5 strings abaixo do esperado agora (com 5 ou mais fica vermelho; de 1 a 4, laranja)."),  # Guatambu 2
    (_u("atencao", "3 string(s) abaixo do esperado", n=20, sf=3),
     "Laranja (atenção): 3 strings abaixo do esperado agora (com 5 ou mais fica vermelho)."),                      # Cambé
    (_u("atencao", "1 string(s) abaixo do esperado", n=8, sf=1),
     "Laranja (atenção): 1 string abaixo do esperado agora (com 5 ou mais fica vermelho)."),                       # Altair 5
    (_u("atencao", "Inversor 1.6 a 84 % do padrão de 102 % (-18 pp, 11/12) · 8 inversor(es) parado(s)", off=8, n=8),
     "Laranja (atenção): o Inversor 1.6 rendeu abaixo do padrão dele em 11/12: 84%, quando o normal dele é 102%; "
     "8 inversores parados agora."),                                                                                 # Céu Azul I
    (_u("critico", "Inversor 2.3 a 9 % do padrão de 102 % (-93 pp, ontem) · +2 inversor(es) abaixo do padrão"),
     "Vermelho (crítico): o Inversor 2.3 rendeu muito abaixo do padrão dele ontem: 9%, quando o normal dele é 102%; "
     "mais 2 inversores abaixo do padrão."),                                                                         # Barretos 2
    (_u("sem_producao", "Sem produção · 6/6 inversores parados", off=0, n=6),
     "Vermelho (sem produção): a usina está parada de dia, 6 de 6 inversores sem gerar."),                         # Boa Esperança do Sul 2
    (_u("sem_producao", "Sem produção · 12/12 inversores parados", off=12, n=12),
     "Vermelho (sem produção): a usina está parada de dia, 12 de 12 inversores sem gerar."),                       # Ibaté 2
    (_u("sem_producao", "Usina sem produção", off=None, n=50),
     "Vermelho (sem produção): a usina está gerando quase nada de dia."),                                          # Crateus
    (_u("sem_comm", "Telemetria parada (última leitura 2026-12-16 06:10:00)", ultima_leitura="2026-12-16 06:10:00"),
     "Lilás (sem comunicação): a última leitura chegou em 16/12 às 06:10, e passou de 2 h sem leitura nova enquanto "
     "as outras usinas seguem mandando."),
    (_u("sem_comm", "Sem comunicação", ultima_leitura="2026-11-30 07:45:00"),
     "Lilás (sem comunicação): a fonte não está mandando leitura desta usina; a última chegou em 30/11 às 07:45."),
    (_u("sem_comm", "A API PV deixou de listar esta usina · última leitura em 11/12 14:20", fora_da_fonte=True),
     "Lilás (sem comunicação): A API PV deixou de listar esta usina · última leitura em 11/12 14:20."),
    (_u("desligada", "Usina desligada · OS 22237"), "Cinza (desligada): Usina desligada · OS 22237."),
    (_u("ok", "Normal"), "Verde: tudo normal agora, nenhum inversor parado e nenhuma string abaixo do esperado."),
    (_u("ok", "Sem visão por string (combiner não exposta)"),
     "Verde: a fonte não mostra a corrente de cada string desta usina, então só os inversores são julgados, e nenhum "
     "está fora do padrão."),
    (_u("ok", "Baixa irradiância"),
     "Verde: pouca luz agora (nuvem, começo ou fim do dia); com pouca luz não se julga string nem inversor."),
    (_u("ok", "Sem sol na usina (fora da janela solar) — nada a julgar ao vivo"), "Verde: sem sol na usina agora; nada se julga ao vivo."),
    (_u("critico", "Baixa irradiância · 2 inversor(es) desligado(s)", off=2),
     "Vermelho (crítico): pouca luz agora, mas 2 inversor(es) desligado(s)."),
])
def test_a_cor_diz_o_que_a_decidiu_com_os_numeros_da_linha(u, esperado):
    assert S.cor_porque(u) == esperado


def test_a_frase_vai_em_cada_usina_e_em_cada_planta_da_entrada():
    ent = {"grupos": [{"fonte_id": "thopen-pv", "usinas": [
        _u("sem_producao", "Sem produção · 12/12 inversores parados", off=12, n=12, usina="Ibaté 2"),
        dict(_u("critico", "6 string(s) abaixo do esperado", sf=6, usina="Barretos"),
             partes=[_u("ok", "Normal", nome="Barretos 1"), _u("critico", "6 string(s) abaixo do esperado", sf=6, nome="Barretos 2")])]}]}
    us = S.com_cor_porque(ent)["grupos"][0]["usinas"]
    assert us[0]["cor_porque"].startswith("Vermelho (sem produção)")
    assert [p["cor_porque"][:8] for p in us[1]["partes"]] == ["Verde: t", "Vermelho"]
    assert S.com_cor_porque({"aquecendo": True, "grupos": []}) == {"aquecendo": True, "grupos": []}


def test_a_tela_pinta_a_usina_sem_producao_de_vermelho_e_mostra_a_frase_na_bolinha():
    assert ".pt.sem_producao{background:var(--critico)}" in SALA          # antes caía no verde do .pt
    assert 'sem_producao:"Sem produção"' in SALA and "sem_producao: 1" in SALA
    assert 'porque: x.cor_porque || ""' in SALA
    assert SALA.count('title="${esc(corDica(u))}"></span>') == 2        # a bolinha da lateral e a da tabela da visão geral


# ── a curva: o recado e a 2ª tentativa (no node, o código de verdade da tela) ───────────────────────────────────────
def _trecho(ini, fim):
    a = SALA.index(ini)
    return SALA[a:SALA.index(fim, a)]


def _node(script, tmp_path):
    arq = tmp_path / "t.js"
    arq.write_text(script, encoding="utf-8")
    r = subprocess.run([NODE, str(arq)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@sem_node
def test_a_curva_da_api_pv_que_passa_de_90_s_vai_de_novo_uma_vez_e_avisa_que_espera(tmp_path):
    js = """
const EM_FILA = ["sunop"]; let n = 0, avisos = 0;
const demora = () => { const t = new Error("a fonte não respondeu em 90 s"); t.demorou = true; return t; };
let pega = async (url, ms) => { n++; if (n === 1) throw demora(); return {inversores: [1]}; };
%s
(async () => {
  const a = await pedirCurva("pv", "/api/spv/usina/18746667?full=1&data=14/12/2026", () => avisos++);
  const n1 = n; n = 0; pega = async () => { n++; throw demora(); };
  let b = null; try { await pedirCurva("pv", "/api/spv/usina/18746667?full=1&data=14/12/2026", () => avisos++); } catch (e) { b = {demorou: !!e.demorou, s: e.segundos}; }
  const n2 = n; n = 0; pega = async () => { n++; throw new Error("a rota respondeu 500"); };
  let c = null; try { await pedirCurva("pv", "/api/spv/usina/1?full=1&data=14/12/2026", () => avisos++); } catch (e) { c = e.message; }
  console.log(JSON.stringify({a, n1, b, n2, c, n3: n, avisos}));
})();
""" % _trecho("function pedirCurva(", "\nconst CLI =")
    r = _node(js, tmp_path)
    assert r["a"] == {"inversores": [1]} and r["n1"] == 2            # passou dos 90 s: o 2º pedido trouxe a curva
    assert r["b"]["demorou"] and r["n2"] == 2 and r["b"]["s"] >= 0   # duas vezes sem resposta: desiste com o tempo
    assert r["c"] == "a rota respondeu 500" and r["n3"] == 1         # erro que não é demora não repete
    assert r["avisos"] == 2                                          # "continuo esperando" uma vez por espera longa


@sem_node
def test_o_recado_da_curva_diz_o_que_houve_para_quem_nao_e_da_performance(tmp_path):
    js = """
const NOME = {"thopen-pv": "Thopen · API PV", "athon": "Athon · SunOp"}, SKEY = {"thopen-pv": "pv", "athon": "sunop"};
const dm = d => d.slice(8, 10) + "/" + d.slice(5, 7);
const ehApiPv = (sk, pid) => sk === "pv";
%s
const u = {g: "thopen-pv", pid: 18746667}, cos = "COS: não há logger desta usina no Monitoramento do COS";
const t = new Error("a fonte não respondeu em 90 s"); t.demorou = true; t.segundos = 181;
console.log(JSON.stringify({
  demora: curvaErro(t, u, "2026-12-14", cos),
  outro: curvaErro(new Error("a rota respondeu 502"), u, "2026-12-14", ""),
  cos2: curvaErro(new Error("x"), u, "2026-12-14", "COS: o logger não tem leitura deste inversor neste dia"),
  sunop: curvaErro(Object.assign(new Error("y"), {demorou: true, segundos: 90}), {g: "athon", pid: 3}, "2026-12-14", "")}));
""" % _trecho("// O RECADO DA CURVA QUE NÃO VEIO", "\n// a curva por string do dia:")
    r = _node(js, tmp_path)
    assert r["demora"] == ("A curva de 14/12 não chegou a tempo: a leitura do dia na fonte desta usina (API PV) passou de "
                           "3 min, e a tela parou de esperar. Isso não quer dizer que a usina ficou sem dado: o servidor "
                           "segue buscando e guarda o dia quando ele chegar. Tente de novo em alguns minutos. Esta usina "
                           "não tem logger no Monitoramento do COS, então não há outra fonte para a curva.")
    assert "não respondeu" not in r["demora"] and "90 s" not in r["demora"]
    assert r["outro"] == "Não consegui ler a curva de 14/12 na fonte desta usina (API PV): a rota respondeu 502."
    assert r["cos2"].endswith("O Monitoramento do COS, a outra fonte da curva, também não serviu: o logger não tem "
                              "leitura deste inversor neste dia.")
    assert "passou de 90 s" in r["sunop"] and "guarda o dia" not in r["sunop"]   # só a API PV e o banco guardam o dia


def test_o_recado_da_curva_tem_o_tentar_de_novo_e_a_espera_dita():
    assert 'data-curvanovo="${esc(k)}">Tentar de novo</button>' in SALA
    assert 'denovoCurva(bruta, u.u + "|" + i.n + "|" + dia)' in SALA
    assert "ESPERA_CURVA[u.u + \"|\" + dia] ? " in SALA
    assert "if ((x = q(\"[data-curvanovo]\")))" in SALA


# ── o servidor: uma montagem da curva por chave (a 2ª espera a 1ª e não paga outra busca) ───────────────────────────
@pytest.fixture
def spv(monkeypatch):
    import app
    app.app.config["TESTING"] = True
    app._spv_cache.clear(); app._spv_feito.clear()
    chamadas = []

    def hist(idusina, token, data):
        chamadas.append(data)
        time.sleep(0.6)
        return [{"idefinversor": 1}], None
    monkeypatch.setattr(app, "_pv_token_for", lambda idu: "tok")
    monkeypatch.setattr(app, "_spv_nome_api", lambda idu: "")               # a lista de usinas da API, dublada
    monkeypatch.setattr(app, "_spv_day_records_hist", hist)
    monkeypatch.setattr(app, "_spv_payload_corrente",
                        lambda idu, tok, data, recs, full: {"idusina": idu, "data": data, "faltando": [],
                                                             "inversores": [{"id": 1, "nome": "Inversor 1.1"}]})
    monkeypatch.setattr(app, "_spv_completa_com_potencia", lambda *a, **k: None)
    yield app, chamadas
    app._spv_cache.clear(); app._spv_feito.clear()


def _dois_ao_mesmo_tempo(app, url):
    out = []

    def um():
        with app.app.test_client() as c:
            r = c.get(url)
            out.append((r.status_code, r.get_json()))
    ts = [threading.Thread(target=um) for _ in range(2)]
    ts[0].start(); time.sleep(0.15); ts[1].start()
    for t in ts:
        t.join(10)
    return out


def test_dois_pedidos_do_mesmo_dia_fazem_uma_busca_so_na_api_pv(spv):
    app, chamadas = spv
    out = _dois_ao_mesmo_tempo(app, "/api/spv/usina/18746667?full=1&data=14/12/2026")
    assert chamadas == ["14/12/2026"]                                  # a 2ª esperou a 1ª, sem 2ª busca paga
    assert [c for c, _ in out] == [200, 200] and all(j["inversores"][0]["nome"] == "Inversor 1.1" for _, j in out)
    assert out[0][1]["tempos"]["total_s"] >= 0.5 and "api_pv_s" in out[0][1]["tempos"]   # onde o tempo foi


def test_a_busca_que_falhou_nao_e_repetida_por_quem_esperava_por_ela(spv, monkeypatch):
    app, chamadas = spv

    def hist(idusina, token, data):
        chamadas.append(data)
        time.sleep(0.6)
        return [], "erro_rede"
    monkeypatch.setattr(app, "_spv_day_records_hist", hist)
    monkeypatch.setattr(app, "_spv_usina_historico",
                        lambda idu, tok, data, full: {"idusina": idu, "data": data, "inversores": [], "motivo": "erro_fonte"})
    out = _dois_ao_mesmo_tempo(app, "/api/spv/usina/18746667?full=1&data=14/12/2026")
    assert chamadas == ["14/12/2026"] and all(j["motivo_api"] == "erro_rede" for _, j in out)
    with app.app.test_client() as c:                                   # quem chega DEPOIS da falha tenta de novo
        c.get("/api/spv/usina/18746667?full=1&data=14/12/2026")
    assert chamadas == ["14/12/2026", "14/12/2026"]
