# -*- coding: utf-8 -*-
"""O registro das falhas de strings (`falhas_strings.json`) na memória com um bloco por dia, e não aberto inteiro (27/12/2026).

O caso: a conta das falhas e os dois backfills abriam o arquivo inteiro e o seguravam até o fim. Com o registro de 01/09 a
03/12 (97 MB de texto) eram 4,6 milhões de objetos, 386 MB no PC, e +235 MB por mês; cada gravação levava 6 s de
processador, e o backfill da API PV grava a cada usina-dia. Aqui cada dia é o texto dele, comprimido: 5 MB nos mesmos 94
dias, e a gravação só copia o texto dos dias que não mudaram (0,3 s). O arquivo sai idêntico, byte a byte.

Lê-se como o dicionário {dia: {fonte: {pid: entrada}}} de sempre. O dia pedido é aberto na hora, e os `ABERTOS` últimos
ficam abertos (a montagem do mês pergunta pelo mesmo dia usina a usina). Quem lê recebe uma cópia: para mudar um dia,
`junta`. Prova: tests/test_falhas_dias_em_bloco_27_12.py."""
import json
import re
import zlib
from collections import OrderedDict
from collections.abc import Mapping

ABERTOS = 2
_ESPACO = re.compile(r"[ \t\r\n]*")


def _texto(dado) -> str:
    return json.dumps(dado, ensure_ascii=False)          # o mesmo formato do `_falhas_gravar`


class Dia:
    """Um dia fechado, para o `json_default`: só vira objeto quando a vez dele chega na gravação."""
    __slots__ = ("bloco",)

    def __init__(self, bloco):
        self.bloco = bloco

    def abre(self):
        return json.loads(zlib.decompress(self.bloco))


class DiasEmBloco(Mapping):
    def __init__(self, dados=None):
        self._blocos, self._abertos = {}, OrderedDict()
        for dia, v in (dados or {}).items():
            self._poe(dia, _texto(v))

    def _poe(self, dia, texto):
        self._blocos[dia] = zlib.compress(texto.encode("utf-8"), 1)
        self._abertos.pop(dia, None)

    @classmethod
    def ler(cls, caminho):
        """O registro do arquivo, um dia aberto por vez. None sem ele ou ilegível, como o `_falhas_ler`."""
        try:
            with open(caminho, encoding="utf-8") as f:
                txt = f.read()
            d, dec, pula = cls(), json.JSONDecoder(), lambda i: _ESPACO.match(txt, i).end()
            i = pula(0)
            if txt[i:i + 1] != "{":
                return None
            i = pula(i + 1)
            while txt[i:i + 1] != "}":
                dia, i = dec.raw_decode(txt, i)
                i = pula(i)
                if not isinstance(dia, str) or txt[i:i + 1] != ":":
                    return None
                ini = pula(i + 1)
                i = dec.raw_decode(txt, ini)[1]
                d._poe(dia, txt[ini:i])
                i = pula(i)
                if txt[i:i + 1] == ",":
                    i = pula(i + 1)
                    if txt[i:i + 1] == "}":              # vírgula sobrando: o json também recusa
                        return None
                elif txt[i:i + 1] != "}":
                    return None
            return d if pula(i + 1) == len(txt) else None
        except (OSError, ValueError):
            return None

    def gravar(self, caminho):
        """Escreve em `caminho` o mesmo texto que o `json.dump` do registro aberto escreveria."""
        with open(caminho, "w", encoding="utf-8") as f:
            f.write("{")
            for n, (dia, bloco) in enumerate(self._blocos.items()):
                f.write((", " if n else "") + _texto(dia) + ": ")
                f.write(zlib.decompress(bloco).decode("utf-8"))
            f.write("}")

    def junta(self, dia, fonte, usinas):
        """As usinas-dia novas de uma fonte, por cima das que o dia já tem."""
        aberto = Dia(self._blocos[dia]).abre() if dia in self._blocos else {}
        aberto.setdefault(fonte, {}).update(usinas)
        self._poe(dia, _texto(aberto))

    def dias_fechados(self):
        return {dia: Dia(b) for dia, b in self._blocos.items()}

    def __getitem__(self, dia):
        bloco = self._blocos[dia]                        # KeyError como no dicionário
        v = self._abertos.pop(dia, None)
        if v is None:
            v = Dia(bloco).abre()
        self._abertos[dia] = v
        while len(self._abertos) > ABERTOS:
            self._abertos.popitem(last=False)
        return v

    def __contains__(self, dia):
        return dia in self._blocos

    def __iter__(self):
        return iter(self._blocos)

    def __len__(self):
        return len(self._blocos)


def json_default(o, senao=None):
    """O `default` do `json.dump` para quem grava o registro dentro de outro dado: abre um dia de cada vez."""
    if isinstance(o, DiasEmBloco):
        return o.dias_fechados()
    if isinstance(o, Dia):
        return o.abre()
    if senao is not None:
        return senao(o)
    raise TypeError(f"{type(o).__name__} não vira JSON")
