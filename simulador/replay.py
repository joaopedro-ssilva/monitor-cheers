"""
Replay: "reencena" as vendas de um evento passado em velocidade acelerada.

Entrada: dados/evento_exemplo.json, com
  - lotes: quanto cada lote vendeu no total e o preco;
  - vendas_por_dia: quantas vendas houve em cada dia.

Ideia: montamos uma fila com a ORDEM em que cada ingresso foi vendido. Dentro de
cada categoria os lotes vendem em ordem (1º, 2º, 3º...), e as categorias se
intercalam ao acaso. Depois, o relogio simulado diz quantas vendas ja aconteceram
(N); os vendidos de cada lote sao contados nos N primeiros itens da fila. Assim as
viradas de lote surgem naturalmente, igual na vida real.
"""

import random
import time
from collections import Counter, defaultdict, deque

from app.processamento import normalizar_nome


def montar_sequencia(lotes: list[dict], rnd: random.Random, correcoes: dict | None = None) -> list[int]:
    """Devolve a ordem de venda como lista de indices de lote."""
    filas = defaultdict(deque)
    for indice, lote in sorted(enumerate(lotes), key=lambda par: par[1]["id"]):
        filas[normalizar_nome(lote["categoria"], correcoes)].extend([indice] * lote["vendidos"])

    sequencia = []
    pendentes = [fila for fila in filas.values() if fila]   # ignora categorias sem vendas
    while pendentes:
        # categoria com mais ingressos restantes tem mais chance de vender agora
        fila = rnd.choices(pendentes, weights=[len(f) for f in pendentes])[0]
        sequencia.append(fila.popleft())
        if not fila:
            pendentes.remove(fila)
    return sequencia


def escalar_curva(quantidades: list[int], total: int) -> list[int]:
    """Ajusta a curva diaria para somar exatamente `total`, mantendo o formato."""
    soma = sum(quantidades)
    escalada = [round(q * total / soma) for q in quantidades]
    maior = escalada.index(max(escalada))
    escalada[maior] += total - sum(escalada)   # sobra do arredondamento vai pro maior dia
    return escalada


class Replay:
    def __init__(self, dados: dict, fator: float = 1.0, segundos_por_dia: float = 120,
                 correcoes: dict | None = None, semente: int = 7):
        self.nome = dados["nome"]
        self.segundos_por_dia = segundos_por_dia
        # fator > 1 simula um evento que vende mais que o de referencia
        self.lotes = [{**lote, "vendidos": round(lote["vendidos"] * fator)} for lote in dados["lotes"]]
        self.sequencia = montar_sequencia(self.lotes, random.Random(semente), correcoes)
        self.datas = [dia for dia, _ in dados["vendas_por_dia"]]
        self.curva = escalar_curva([q for _, q in dados["vendas_por_dia"]], len(self.sequencia))
        self.reiniciar()

    def reiniciar(self) -> None:
        self.inicio = time.monotonic()
        self.dias_adiantados = 0.0
        self.extras = Counter()   # vendas extras (pico forcado) por data
        self.falha = "nenhuma"

    # --- relogio simulado ---
    def dia_simulado(self) -> float:
        """0.5 = metade do primeiro dia de vendas; 3.0 = inicio do quarto dia."""
        return (time.monotonic() - self.inicio) / self.segundos_por_dia + self.dias_adiantados

    def data_atual(self) -> str:
        return self.datas[min(int(self.dia_simulado()), len(self.datas) - 1)]

    # --- vendas ---
    def vendas_por_dia(self) -> list[list]:
        """Formato do campo 'graphic' da Cheers: [[data, vendas], ...] ate o dia simulado."""
        dia = self.dia_simulado()
        inteiro, fracao = int(dia), dia - int(dia)
        resultado = []
        for i, (data, quantidade) in enumerate(zip(self.datas, self.curva)):
            if i < inteiro:
                vendidas = quantidade                  # dia que ja terminou
            elif i == inteiro:
                vendidas = int(quantidade * fracao)    # dia em andamento
            else:
                break                                  # futuro
            resultado.append([data, vendidas + self.extras[data]])

        # nunca vender mais do que existe na fila
        excesso = sum(q for _, q in resultado) - len(self.sequencia)
        if excesso > 0:
            resultado[-1][1] -= excesso
        return resultado

    def forcar_pico(self, quantidade: int) -> None:
        self.extras[self.data_atual()] += quantidade

    def dashboard(self) -> dict:
        """Resposta no MESMO formato do endpoint dashboard-info da Cheers."""
        grafico = self.vendas_por_dia()
        vendidas = sum(q for _, q in grafico)
        contagem = Counter(self.sequencia[:vendidas])
        ticket = [
            [l["id"], f"{l['categoria']}: {l['lote']}", contagem[i], 0, l["lote"], l["categoria"], None, None]
            for i, l in enumerate(self.lotes)
        ]
        return {
            "status": "Success",
            "message": "Ingressos contabilizados com sucesso",
            "ticket": ticket,
            "balance": float(sum(l["preco"] * contagem[i] for i, l in enumerate(self.lotes))),
            "graphic": grafico,
            "total_tickets": float(vendidas),
            "total_size": len(ticket),
        }

    def estado(self) -> dict:
        grafico = self.vendas_por_dia()
        return {
            "evento": self.nome,
            "dia_simulado": round(self.dia_simulado(), 2),
            "data_simulada": self.data_atual(),
            "vendidas": sum(q for _, q in grafico),
            "total_do_replay": len(self.sequencia),
            "falha_ativa": self.falha,
        }
