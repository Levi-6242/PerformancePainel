# -*- coding: utf-8 -*-
"""Remonta o pacote de falhas de um mês FORA do servidor, com as duas réguas das ocorrências sobre os mesmos insumos, e
diz o que mudou (a mesma conta do modo sombra do worker, `falhas_job.sombra`).

POR QUE EXISTE (auditoria das Ocorrências, 19/12/2026): o pacote do mês é remontado inteiro a cada volta e nada guardava
o que entrou na conta. Para provar uma régua nova era preciso estar no servidor. Agora há dois caminhos:

  1. os insumos que o worker guarda (GET /api/painel/falhas/insumos → falhas_insumos_AAAA-MM.json.gz):
       python tests/ferramentas/remonta_pacote.py --insumos falhas_insumos_2026-12.json.gz --saida pasta
  2. os registros de uma pasta (trk_eventos.json, perdas_strings.json, falhas_strings.json, paradas_book.json,
     falhas_2c_dias.json e o pacote do mês anterior), para um mês fechado:
       python tests/ferramentas/remonta_pacote.py --dados pasta --mes 2026-11 --saida pasta

A REDE FICA DESLIGADA: nada aqui chama fonte nenhuma (a API PV tem cota de 800/dia, a SunOp é paga). Sem a geração do
mês (caminho 2) a perda sai pelo padrão; o que se prova por ele é o ESTADO e a CLASSE, não o kWh.

Sai com código 1 se alguma invariante quebrar:
  - nenhum tracker-dia em duas classes;
  - nenhuma parada "em aberto" de tracker que ficou sem comunicação;
  - toda string e toda parada com estado, e o fim só no estado "voltou".
"""
import argparse
import gzip
import json
import os
import socket
import sys
import time
from datetime import datetime, timedelta

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _sem_rede():
    def nega(*a, **k):
        raise OSError("rede desligada na remontagem do pacote")
    socket.create_connection = nega
    socket.socket.connect = nega


def _le(caminho):
    try:
        if caminho.endswith(".gz"):
            with gzip.open(caminho, "rt", encoding="utf-8") as f:
                return json.load(f)
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _invariantes(pac, falhas_job):
    erros = []
    t, s = pac["trackers"], pac["strings"]
    visto = {}
    for _f, p, trk, dia, cls in t["dia_classe"]["rows"]:
        k = (p, trk, dia)
        if k in visto:
            erros.append(f"tracker-dia em duas classes: {k} = {visto[k]} e {cls}")
        visto[k] = cls
    cols = list(falhas_job.DESVIOS_COLS)
    i_g, i_c = cols.index("grau"), cols.index("classe")
    parado = {(str(r["plant_id"]), str(r["tracker"]), d[0]) for r in t["rows"] for d in r.get("dias") or []}
    for d in t.get("desvios") or []:
        if d[i_c] == "severo" and (d[1], d[3], d[5]) in parado:
            erros.append(f"parado e atraso severo no mesmo dia: {d[1]} {d[3]} {d[5]}")
        if d[i_c] not in falhas_job.CLASSE_ORDEM:
            erros.append(f"desvio sem classe: {d[1]} {d[3]} {d[5]} ({d[i_c]})")
    for r in t["rows"]:
        est = r.get("estado")
        if est not in ("em_aberto", "voltou", "sem_comunicacao", "sem_noticia"):
            erros.append(f"parada sem estado: {r['usina']} {r['tracker']} {r['inicio']}")
        if est == "em_aberto" and r.get("sem_com_desde"):
            erros.append(f"parada em aberto de tracker mudo: {r['usina']} {r['tracker']} {r['inicio']}")
        if bool(r.get("fim")) != (est == "voltou"):
            erros.append(f"fim e estado não batem: {r['usina']} {r['tracker']} {r['inicio']} ({est}, fim {r.get('fim')})")
    for e in s["episodios"]:
        est = e.get("estado")
        if est not in ("em_aberto", "voltou", "a_confirmar", "sem_noticia"):
            erros.append(f"queda sem estado: {e['usina']} {e['inversor']} {e['string']} {e['inicio']}")
        if bool(e.get("fim")) != (est == "voltou"):
            erros.append(f"fim e estado não batem: {e['usina']} {e['inversor']} {e['string']} ({est}, fim {e.get('fim')})")
        if est == "voltou" and e.get("voltou_tipo") != "leitura" and len(str(e["fim"])) > 10:
            erros.append(f"volta sem hora lida com hora: {e['usina']} {e['inversor']} {e['string']} {e['fim']}")
    return erros


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--insumos", help="falhas_insumos_AAAA-MM.json.gz baixado do servidor")
    ap.add_argument("--dados", help="pasta com os registros (cópia; nada é gravado nela)")
    ap.add_argument("--mes", help="AAAA-MM (com --dados)")
    ap.add_argument("--agora", help='"AAAA-MM-DD HH:MM" da montagem (padrão: o guardado_em dos insumos, ou o dia seguinte '
                                    "ao fim do mês às 12:00)")
    ap.add_argument("--bd", help="BD_Performance.xlsx de onde sai o cadastro (aba Equipamentos); padrão: o da pasta --dados. "
                                 "Com --insumos, o cadastro vem dos próprios insumos")
    ap.add_argument("--saida", required=True, help="pasta onde ficam os dois pacotes e o diff")
    a = ap.parse_args()
    if not a.insumos and not (a.dados and a.mes):
        ap.error("--insumos, ou --dados com --mes")
    _sem_rede()
    os.makedirs(a.saida, exist_ok=True)
    estado = os.path.abspath(a.dados or os.path.join(a.saida, "_estado"))
    os.makedirs(estado, exist_ok=True)
    os.environ["GRIDCO_DADOS_DIR"] = os.environ["GRIDCO_CACHE_DIR"] = estado
    # o cadastro sai de um arquivo, não da rede: sem isto a montagem pede a aba Equipamentos ao banco
    bd = a.bd or os.path.join(estado, "BD_Performance.xlsx")
    if os.path.exists(bd):
        os.environ["BD_PERF_PATH"] = os.path.abspath(bd)
    os.environ["BD_MEM"] = "0"
    os.environ.setdefault("ESTRUTURA_NEXUS", "0")
    os.environ.setdefault("ESTRUTURA_FONTE", "aba")
    sys.path.insert(0, os.path.join(RAIZ, "plataforma"))
    t0 = time.time()
    import app
    import falhas_job
    import sol
    print(f"app importado em {time.time() - t0:.0f} s", flush=True)
    app._falhas_ciclo_marca = lambda **k: None             # o estado do ciclo é do servidor: aqui não se grava

    def _so_o_lido(lido):
        """A 2C sem rede: o dia que os insumos trazem, e mais nenhum. O dia que falta LEVANTA, e a montagem fica com
        o achado guardado sem regravar nada. Devolver vazio fazia a montagem gravar "nenhuma string caída" por cima
        do achado do dia: em 19/12/2026 cada rodada esvaziava 5 dias da 2C na pasta de entrada (Ipixuna, Santa Luzia)."""
        def f(dia):
            if dia not in lido:
                raise RuntimeError("2C fora dos insumos (sem rede)")
            return lido[dia]
        return f

    if a.insumos:
        d = _le(a.insumos)
        if not d:
            sys.exit("insumos ilegíveis")
        ini, fim = d["ini"], d["fim"]
        agora = datetime.strptime(a.agora or d["guardado_em"][:16], "%Y-%m-%d %H:%M")
        ant = d.get("abertos_antes")
        lido = d.get("lido_2c") or {}
        if d.get("equipamentos"):                         # o cadastro do instante da montagem (a aba Equipamentos)
            import pandas as pd
            _cad = pd.DataFrame(d["equipamentos"])
            app._equipamentos_df = lambda: _cad
        if d.get("cache_2c") is not None:                 # o achado da 2C por dia fechado, que a montagem lê do disco
            with open(app._FALHAS_2C_PATH, "w", encoding="utf-8") as f:
                json.dump(d["cache_2c"], f)
        kw = dict(geracao=d.get("geracao") or {}, pv_dev=d.get("pv_dev"), mortas_curva=d.get("mortas_curva"),
                  str_store=d.get("str_store") or {}, trk_store=d.get("trk_store") or {}, book=d.get("book") or {},
                  abertos_antes=None if ant is None else
                  {k: {tuple(c): v for c, v in ant.get(k) or []} for k in ("strings", "trackers")},
                  desconsideradas={k: set(v) for k, v in (d.get("desconsideradas") or {}).items()},
                  trk_semcom={dia: set(v) for dia, v in (d.get("trk_semcom") or {}).items()},
                  os_string=d.get("os_string"), hist_2c=_so_o_lido(lido))
        origem = f"insumos de {d.get('guardado_em')} (commit {d.get('commit')})"
    else:
        ini = f"{a.mes}-01"
        prox = (datetime.strptime(f"{a.mes}-28", "%Y-%m-%d") + timedelta(days=4)).replace(day=1)
        fim = (prox - timedelta(days=1)).strftime("%Y-%m-%d")
        agora = datetime.strptime(a.agora, "%Y-%m-%d %H:%M") if a.agora else prox.replace(hour=12)
        ant_mes = (datetime.strptime(ini, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m")
        ant = _le(os.path.join(estado, f"falhas_{ant_mes}.json"))
        kw = dict(geracao={}, pv_dev=_le(os.path.join(estado, "falhas_pv_dev.json")),
                  mortas_curva=_le(os.path.join(estado, "falhas_strings.json")) or {},
                  str_store=_le(os.path.join(estado, "perdas_strings.json")) or {},
                  trk_store=_le(os.path.join(estado, "trk_eventos.json")) or {},
                  book=_le(os.path.join(estado, "paradas_book.json")) or {},
                  abertos_antes=app._falhas_abertos(ant) if ant else None, hist_2c=_so_o_lido({}))
        origem = f"registros de {estado} (sem a geração do mês: perda pelo padrão)"
    print(f"{ini} a {fim}, montagem em {agora:%d/%m/%Y %H:%M}; {origem}", flush=True)

    pacotes = {}
    for nome, regua in (("nova", falhas_job.REGUA_OCORR), ("antiga", falhas_job.REGUA_OCORR_ANTIGA)):
        t1 = time.time()
        pacotes[nome] = falhas_job.montar(app, sol, ini, fim, agora=agora, regua_ocorr=regua, log=lambda m: None, **kw)
        print(f"régua {nome}: {time.time() - t1:.0f} s", flush=True)
        with open(os.path.join(a.saida, f"pacote_{nome}.json"), "w", encoding="utf-8") as f:
            json.dump(pacotes[nome], f, ensure_ascii=False, separators=(",", ":"),
                      default=lambda o: sorted(o) if isinstance(o, (set, frozenset)) else str(o))
    diff = falhas_job.sombra(pacotes["nova"], pacotes["antiga"])
    erros = _invariantes(pacotes["nova"], falhas_job)
    diff["invariantes_quebradas"] = erros[:200]
    with open(os.path.join(a.saida, "sombra.json"), "w", encoding="utf-8") as f:
        json.dump(diff, f, ensure_ascii=False, indent=1)
    s, t = diff["strings"], diff["trackers"]
    print(json.dumps({"strings": {k: s[k] for k in ("quedas", "estados_nova", "perda_kwh", "mudancas", "so_na_antiga")},
                      "trackers": {k: t[k] for k in t if k not in ("classes_dia_nova",)}}, ensure_ascii=False, indent=1))
    print(f"invariantes quebradas: {len(erros)}")
    for e in erros[:15]:
        print("  -", e)
    sys.exit(1 if erros else 0)


if __name__ == "__main__":
    main()
