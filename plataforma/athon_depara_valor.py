# -*- coding: utf-8 -*-
"""O de-para de uma usina da Athon no scadaGridco PELO VALOR, pronto para colar em `scadagridco.FONTES["athonscada"]`.

Levi, 07/12/2026: "bora usar o que a gente tem completo por hora [...] já preparo todo o background para a gente só
executar". A JCD100 entrou nesse dia; a MRO100 espera a Automação (o supervisório tem 22 equipamentos para os 25 do
cadastro e o 1 a 12 nunca leram). Quando ela religar, é rodar isto e colar o que sai.

A regra é a de 25/11/2026: a energia do dia de cada equipamento (daily_active_energy no fim do dia) contra o kWh do dia de
cada inversor na aba da usina no BD_Performance, ao centavo, em mais de um dia. Um equipamento só casa quando, em TODOS os
dias com dado, um único inversor fica na tolerância e é o mesmo. O BD que repete uma coluna em outra (a JCD100 tem o 6.3
igual ao 6.1 e o 6.4 igual ao 6.2 desde junho/2026) deixa os dois equipamentos ambíguos: a saída diz, e o que sobra vai
pela ordem só se alguém decidir (como na MAB200 e na JCD100).

Só leitura. Uso (a partir da raiz do repositório):
    python plataforma/athon_depara_valor.py MRO100 --bd "<caminho do BD_Performance.xlsx>" [--dias 2026-12-04 2026-12-05]
O BD é copiado para uma pasta temporária antes de abrir (o OneDrive e o Excel não ficam presos). O token do supervisório
vem do tokens.txt da raiz (SCADAGRIDCO_URL, SCADAGRIDCO_TOKEN) ou do ambiente.
"""
import argparse
import datetime as dt
import io
import os
import re
import shutil
import sys
import tempfile
import time

TOL_KWH = 0.05          # "ao centavo": o supervisório e o BD arredondam diferente na 2ª casa


def sid_de(usina: str) -> str:
    """MRO100 -> mro_100 (o id da usina no supervisório)."""
    m = re.match(r"^([A-Za-z]+)\s*(\d+)$", usina.strip())
    return f"{m.group(1).lower()}_{m.group(2)}" if m else usina.strip().lower()


def casar(energia: dict, bd: dict, tol: float = TOL_KWH) -> dict:
    """energia = {dia: {equip: kWh}} do supervisório; bd = {dia: {inversor: kWh}} do BD_Performance.

    Devolve {"mapa": {equip: inversor}, "ambiguos": {equip: [inversores]}, "sem_par": [equip], "sem_dado": [equip],
    "inversores_livres": [inversor], "bd_repete": [[inv, inv]]}."""
    equips = sorted({e for d in energia.values() for e in d}, key=_ordem)
    invs = sorted({i for d in bd.values() for i in d}, key=_ordem)
    cand, sem_dado = {}, []
    for eq in equips:
        dias = [d for d in energia if energia[d].get(eq) is not None and bd.get(d)]
        if not dias:
            sem_dado.append(eq)
            continue
        c = None
        for d in dias:
            v = energia[d][eq]
            perto = {i for i, kwh in bd[d].items() if kwh is not None and abs(kwh - v) <= tol}
            c = perto if c is None else c & perto
        cand[eq] = c or set()
    # o inversor que é o único par de um equipamento sai dos candidatos dos outros (uma volta basta: o caso real é o BD
    # que repete uma coluna, e aí os dois ficam ambíguos de verdade)
    unicos = {next(iter(c)) for c in cand.values() if len(c) == 1}
    mapa, ambiguos, sem_par = {}, {}, []
    for eq, c in cand.items():
        if len(c) > 1:
            c = c - unicos or c
        if len(c) == 1:
            mapa[eq] = next(iter(c))
        elif c:
            ambiguos[eq] = sorted(c, key=_ordem)
        else:
            sem_par.append(eq)
    usados = list(mapa.values())
    dup = {i for i in usados if usados.count(i) > 1}
    for eq in [e for e, i in mapa.items() if i in dup]:          # dois equipamentos no mesmo inversor: nenhum vale
        ambiguos[eq] = [mapa.pop(eq)]
    repete = []
    for a_i, a in enumerate(invs):
        for b in invs[a_i + 1:]:
            ds = [d for d in bd if bd[d].get(a) is not None and bd[d].get(b) is not None and bd[d][a]]
            if ds and all(abs(bd[d][a] - bd[d][b]) <= tol for d in ds):
                repete.append([a, b])
    return {"mapa": dict(sorted(mapa.items(), key=lambda kv: _ordem(kv[0]))), "ambiguos": ambiguos, "sem_par": sem_par,
            "sem_dado": sem_dado, "inversores_livres": [i for i in invs if i not in mapa.values()], "bd_repete": repete}


def _ordem(s):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", str(s))]


def linha_config(usina: str, mapa: dict) -> str:
    """O bloco para colar na lista de `scadagridco.FONTES["athonscada"]["usinas"]`."""
    corpo = ", ".join(f'"{e}": "{i}"' for e, i in mapa.items())
    return f'{{"id": "{sid_de(usina)}", "usina": "{usina}",\n "inversores": {{{corpo}}}}},'


# ── leitura (fora do casar, para o teste não precisar de rede) ──────────────────────────────────────────────────────

def _tokens(raiz):
    p = os.path.join(raiz, "tokens.txt")
    if not os.path.exists(p):
        return
    for ln in io.open(p, encoding="utf-8"):
        ln = ln.strip()
        if ln.startswith("SCADAGRIDCO_") and "=" in ln:
            k, v = ln.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _bd(caminho, aba, dias):
    import openpyxl
    tmp = os.path.join(tempfile.mkdtemp(prefix="bd_perf_"), "BD_Performance.xlsx")
    shutil.copy2(caminho, tmp)
    wb = openpyxl.load_workbook(tmp, read_only=True, data_only=True)
    rows = wb[aba].iter_rows(values_only=True)
    cab = None
    for r in rows:
        if r and "Data" in [str(c) for c in r if c is not None]:
            cab = [str(c) if c is not None else "" for c in r]
            break
    i_d = cab.index("Data")
    out = {}
    for r in rows:
        d = r[i_d] if i_d < len(r) else None
        if isinstance(d, dt.datetime) and d.date().isoformat() in dias:
            out[d.date().isoformat()] = {c: float(r[i]) for i, c in enumerate(cab)
                                        if c.startswith("Inversor ") and i < len(r) and isinstance(r[i], (int, float))}
    wb.close()
    return out


def _energia(sg, sid, dias):
    from datetime import timedelta, timezone
    brt = timezone(timedelta(hours=-3))
    equips = [str(e["equipamento"]) for e in (sg.get(f"/api/mqtt/{sid}") or {}).get("equipamentos") or []
              if e.get("tipo") == "inverter"]
    out = {}
    for dia in dias:
        t = dt.datetime.fromisoformat(dia + "T22:30:00").replace(tzinfo=brt).timestamp()
        out[dia] = {}
        for eq in equips:
            d = {}
            for tent in range(4):
                try:
                    d = sg.get("/api/telemetria", {"usina": sid, "desde": dia, "ate": dia, "tipo": "inverter",
                                                   "equipamento": eq, "apos_ts": t, "limit": 200})
                    break
                except Exception:                              # noqa: BLE001 — o supervisório oscila: tenta de novo
                    time.sleep(3 * (tent + 1))
            vals = [sg._num((r.get("pontos") or {}).get("daily_active_energy")) for r in d.get("registros") or []
                    if str(r.get("equipamento")) == eq and r.get("communication_fault") == sg.COM_OK]
            vals = [v for v in vals if v is not None]
            out[dia][eq] = max(vals) if vals else None
            time.sleep(0.2)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("usina", help="a aba do BD_Performance e o nome da usina no cadastro (ex.: MRO100)")
    ap.add_argument("--bd", required=True, help="caminho do BD_Performance.xlsx")
    ap.add_argument("--dias", nargs="+", help="dias AAAA-MM-DD (padrão: os 3 dias antes de hoje)")
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    aqui = os.path.dirname(os.path.abspath(__file__))
    _tokens(os.path.dirname(aqui))
    sys.path.insert(0, aqui)
    import scadagridco as sg
    hoje = dt.date.today()
    dias = a.dias or [(hoje - dt.timedelta(days=n)).isoformat() for n in (3, 2, 1)]
    bd = _bd(a.bd, a.usina, set(dias))
    energia = _energia(sg, sid_de(a.usina), dias)
    r = casar(energia, bd)
    n_inv = len({i for d in bd.values() for i in d})
    print(f"{a.usina} em {', '.join(dias)}: {len(r['mapa'])} de {n_inv} inversores do BD casados pelo valor")
    for k, rot in (("sem_dado", "equipamentos sem leitura boa no supervisório"), ("sem_par", "equipamentos sem par no BD"),
                   ("ambiguos", "equipamentos ambíguos"), ("inversores_livres", "inversores do BD sem equipamento"),
                   ("bd_repete", "colunas do BD iguais em todos os dias (o BD repete uma na outra)")):
        if r[k]:
            print(f"  {rot}: {r[k]}")
    pronto = len(r["mapa"]) == n_inv and not r["ambiguos"]
    print("PRONTA para entrar (cola o bloco abaixo na lista e roda os testes):" if pronto else
          "AINDA NÃO entra: a usina vai inteira ou não vai (ver o topo de scadagridco.FONTES['athonscada']). O bloco "
          "abaixo é o que já fechou.")
    print(linha_config(a.usina, r["mapa"]))
    return 0 if pronto else 1


if __name__ == "__main__":
    sys.exit(main())
