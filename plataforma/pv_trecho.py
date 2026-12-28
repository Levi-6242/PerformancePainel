# pv_trecho.py — o day_inverter da API PV lido só no trecho novo (22/12/2026).
#
# O day_inverter não aceita período: devolve sempre o dia inteiro da usina, e a tabela o pedia de 5 em 5 min. Às 22:49 de
# 21/12/2026 uma volta baixou 1.351 MB das 142 usinas em 26 min, com o worker em 5 GB, para usar no máximo DOIS registros
# de cada inversor: o último e o último com corrente (`build_summary` e `_pv_plant_inversores_busca`).
# A resposta vem do registro mais novo para o mais antigo (medido em 22/12: 20 de 20 usinas, nenhum fora de ordem). Então a
# tabela lê do começo até onde já tinha lido, com folga, e fecha a conexão. O que segura o dado:
#   - o corte recua até o inversor mais atrasado (dos que leram nas últimas ATRASADO_H), menos FOLGA_MIN;
#   - de INTEIRA_S em INTEIRA_S, na virada do dia e na 1ª leitura do processo, a usina é lida inteira; nessa hora a mesma
#     resposta diz o que o trecho teria dado, e a diferença vai para o diário (`diferentes`);
#   - usina que responder fora de ordem é lida inteira sempre, e a que divergir, pelo resto do dia.
# A v2 tem `init` e `end`, mas na cota histórica (200 mil por mês; a tabela pediria ~800 mil).
import codecs
import json
from datetime import datetime, timedelta

FOLGA_MIN = 15
ATRASADO_H = 3
INTEIRA_S = 3600
PEDACO = 65536                       # bytes por leitura do corpo


class NaoEhLista(Exception):
    """A API PV respondeu outra coisa (o erro dela é um dict). `corpo` = o JSON lido."""

    def __init__(self, corpo):
        super().__init__(str(corpo)[:160])
        self.corpo = corpo


def itens(pedacos):
    """Os elementos da lista JSON, um a um, conforme os bytes chegam. Resposta que não é lista → NaoEhLista; resposta cortada
    no meio → ValueError, como o `.json()`."""
    dec, utf, buf, pos, dentro = json.JSONDecoder(), codecs.getincrementaldecoder("utf-8")(), "", 0, False
    pedacos = iter(pedacos)
    for p in pedacos:
        buf, pos = buf[pos:] + utf.decode(p), 0
        if not dentro:
            buf = buf.lstrip()
            if not buf:
                continue
            if buf[0] != "[":
                raise NaoEhLista(json.loads(buf + "".join(utf.decode(x) for x in pedacos)))
            dentro, pos = True, 1
        while True:
            while pos < len(buf) and buf[pos] in " \t\r\n,":
                pos += 1
            if pos >= len(buf):
                break
            if buf[pos] == "]":
                for _ in pedacos:            # o resto do corpo: a conexão volta para o próximo pedido
                    pass
                return
            try:
                o, pos = dec.raw_decode(buf, pos)
            except ValueError:               # o registro continua no próximo pedaço
                break
            yield o
    raise ValueError("resposta da API PV cortada no meio" if dentro else "resposta vazia da API PV")


def _hora(ts):
    return datetime.fromisoformat(ts)


class _Ultimas:
    """O último registro e o último com corrente de cada inversor, na ordem em que apareceram."""

    def __init__(self, com_corrente):
        self.com_corrente, self.ult, self.ipv = com_corrente, {}, {}

    def poe(self, rec, ts):
        inv = rec.get("idefinversor")
        a = self.ult.get(inv)
        if a is None or ts > a[0]:
            self.ult[inv] = (ts, rec)
        a = self.ipv.get(inv)
        if (a is None or ts > a[0]) and self.com_corrente(rec):
            self.ipv[inv] = (ts, rec)

    def junta(self, antes):
        """Completa com o que a leitura anterior tinha e este trecho não trouxe."""
        for destino, origem in ((self.ult, antes.ult), (self.ipv, antes.ipv)):
            faltam = [(inv, v) for inv, v in origem.items() if inv not in destino]
            faltam.sort(key=lambda x: x[1][0], reverse=True)      # estável: o empate fica na ordem de antes
            destino.update(faltam)
        return self

    def registros(self):
        so_corrente = [v[1] for inv, v in self.ipv.items() if self.ult[inv][1] is not v[1]]
        return [v[1] for v in self.ult.values()] + so_corrente

    def resumo(self):
        """{inversor: (último, último com corrente)}, com a hora e os valores: é o que a conferência compara."""
        return {inv: (v, self.ipv.get(inv)) for inv, v in self.ult.items()}


class Guardado:
    """O que ficou da última leitura de uma usina. `lidas` = quantas vezes o processo já a leu inteira (quem chama conta)."""

    def __init__(self, ultimas, dia, inteira_ts, em_ordem=True, divergiu=False):
        self.ultimas, self.dia, self.inteira_ts, self.em_ordem, self.lidas = ultimas, dia, inteira_ts, em_ordem, 0
        self.divergiu = divergiu         # o trecho já errou nesta usina hoje: só a leitura inteira serve

    def corte(self):
        """Até que hora o trecho volta, ou "" (ler tudo)."""
        ts = [v[0] for v in self.ultimas.ult.values() if v[0]]
        if not ts or not self.em_ordem or self.divergiu:
            return ""
        try:
            limite = (_hora(max(ts)) - timedelta(hours=ATRASADO_H)).strftime("%Y-%m-%d %H:%M:%S")
            return (_hora(min(t for t in ts if t >= limite)) - timedelta(minutes=FOLGA_MIN)).strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            return ""


def le(pedacos, com_corrente, antes, agora, vale_s=INTEIRA_S, ve=None):
    """Lê o corpo do day_inverter. `antes` = o Guardado da usina (ou None). Devolve (registros, Guardado, conta), com
    conta = {"inteira", "conferida", "diferentes"}; `registros` = None quando a lista traz algo que não é registro (o
    chamador recebe a lista crua em `conta["crua"]`). `ve(registro, hora)` vê passar cada registro lido, também os que a
    tabela não usa: é de onde a curva de potência do dia se completa (`curva_dia.Coletor`, 27/12/2026)."""
    dia = agora.strftime("%Y-%m-%d")
    # na 1ª hora do dia a API PV ainda devolve o dia de ontem: o guardado dele não vale depois que ela vira
    mesmo_dia = antes is not None and antes.dia == dia and agora.hour > 0
    corte = antes.corte() if mesmo_dia else ""
    para = bool(corte) and agora.timestamp() - antes.inteira_ts < vale_s
    tudo, trecho = _Ultimas(com_corrente), _Ultimas(com_corrente)
    anterior, em_ordem, no_trecho, parou, crua = None, True, bool(corte), False, []
    for rec in itens(pedacos):
        if not isinstance(rec, dict):
            crua.append(rec)
            continue
        ts = rec.get("tsleitura_new") or ""
        if anterior is not None and ts > anterior:
            em_ordem = False                                # daqui em diante só a leitura inteira serve
        anterior = ts
        if corte and ts < corte:
            no_trecho = False
            if para and em_ordem:
                parou = True
                break
        if ve is not None:
            ve(rec, ts)
        if no_trecho:
            trecho.poe(rec, ts)
        tudo.poe(rec, ts)
    if crua:
        return None, antes, {"inteira": True, "conferida": False, "diferentes": [], "crua": crua}
    if parou:
        trecho.junta(antes.ultimas)
        return trecho.registros(), Guardado(trecho, dia, antes.inteira_ts), {"inteira": False, "conferida": False,
                                                                            "diferentes": []}
    diferentes = []
    if corte:
        a, b = trecho.junta(antes.ultimas).resumo(), tudo.resumo()
        diferentes = [inv for inv in {**a, **b} if a.get(inv) != b.get(inv)]
    divergiu = bool(diferentes) or (mesmo_dia and antes.divergiu)
    return tudo.registros(), Guardado(tudo, dia, agora.timestamp(), em_ordem, divergiu), {
        "inteira": True, "conferida": bool(corte), "diferentes": diferentes}
