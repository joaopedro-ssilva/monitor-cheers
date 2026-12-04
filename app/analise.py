"""
Analise: compara coletas para gerar alertas e compara o evento atual com um evento passado.

Alertas (comparando a coleta anterior com a atual):
- virada de lote : um lote que tinha 0 vendas comecou a vender;
- pico de vendas : muitos ingressos vendidos desde a ultima coleta;
- marcos         : passou de 100, 200, 300... ingressos;
- meta           : atingiu o objetivo de vendas do evento.
"""

import json
import logging
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from app import mensagens
from app.processamento import Snapshot

log = logging.getLogger(__name__)


def detectar_alertas(anterior: Snapshot | None, atual: Snapshot, pico_minimo: int, regras: dict) -> list[str]:
    """Devolve a lista de mensagens de alerta (texto pronto para o Telegram)."""
    if anterior is None:
        return []   # primeira coleta: ainda nao ha com o que comparar

    if atual.total_geral < anterior.total_geral:
        # Total nao deveria diminuir. Acontece em estorno em massa ou simulador reiniciado.
        log.warning("Total caiu de %d para %d: ignorando alertas desta coleta",
                    anterior.total_geral, atual.total_geral)
        return []

    alertas = []

    # 1. Virada de lote
    vendidos_antes = {lote.id: lote.vendidos for lote in anterior.lotes}
    for lote in atual.lotes:
        if lote.tipo == "ingresso" and lote.vendidos > 0 and vendidos_antes.get(lote.id, 0) == 0:
            lote_anterior = _lote_anterior_da_categoria(atual, lote)
            alertas.append(mensagens.alerta_virada(lote, lote_anterior))

    # 2. Pico de vendas
    novos = atual.ingressos - anterior.ingressos
    if novos >= pico_minimo:
        minutos = (atual.coletado_em - anterior.coletado_em).total_seconds() / 60
        alertas.append(mensagens.alerta_pico(novos, minutos))

    # 3. Marcos (a cada N ingressos)
    passo = regras.get("meta_passo") or 0
    if passo and atual.ingressos // passo > anterior.ingressos // passo:
        alertas.append(mensagens.alerta_marco((atual.ingressos // passo) * passo))

    # 4. Meta do evento
    meta = regras.get("meta_total") or 0
    if meta and anterior.ingressos < meta <= atual.ingressos:
        alertas.append(mensagens.alerta_meta(meta))

    return alertas


def _lote_anterior_da_categoria(snapshot: Snapshot, lote):
    """O lote da mesma categoria criado logo antes deste (ex.: o 2º lote quando abre o 3º)."""
    candidatos = [l for l in snapshot.lotes
                  if l.categoria == lote.categoria and l.tipo == "ingresso" and l.id < lote.id]
    return max(candidatos, key=lambda l: l.id, default=None)


# ------------------------------------------------------------------
# Comparacao com um evento de referencia (evento passado)
# ------------------------------------------------------------------

@dataclass
class Referencia:
    nome: str
    data_evento: date
    total: int
    vendas_por_dia: dict[date, int]


@dataclass
class Comparacao:
    dias_para_evento: int
    atual_ate_ontem: int
    referencia_ate_ontem: int
    variacao_pct: float | None
    projecao: int | None
    referencia: Referencia


def carregar_referencia(caminho: Path | None) -> Referencia | None:
    if caminho is None or not caminho.exists():
        log.warning("Arquivo de referencia nao encontrado (%s): comparacao desativada", caminho)
        return None
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    vendas = {date.fromisoformat(dia): int(qtd) for dia, qtd in dados["vendas_por_dia"]}
    return Referencia(
        nome=dados["nome"],
        data_evento=date.fromisoformat(dados["data_evento"]),
        total=int(dados.get("total") or sum(vendas.values())),
        vendas_por_dia=vendas,
    )


def vendido_ate(ref: Referencia, dias_antes: int) -> int:
    """
    Quanto a referencia tinha vendido ao fim do dia que estava `dias_antes` dias antes do evento.
    Calcula pelo total menos o que foi vendido depois: funciona mesmo que o grafico
    da Cheers so traga os ultimos 30 dias.
    """
    vendido_depois = sum(qtd for dia, qtd in ref.vendas_por_dia.items()
                         if (ref.data_evento - dia).days < dias_antes)
    return ref.total - vendido_depois


def comparar(atual: Snapshot, ref: Referencia | None, data_evento: date, hoje: date | None) -> Comparacao | None:
    """
    Compara dias COMPLETOS (ate ontem) dos dois eventos, para ser justo:
    o dia de hoje ainda esta em andamento.
    """
    if ref is None or hoje is None:
        return None
    dias = (data_evento - hoje).days
    if dias < 0:
        return None   # evento ja passou

    atual_ate_ontem = atual.total_geral - atual.vendas_por_dia.get(hoje.isoformat(), 0)
    ref_ate_ontem = vendido_ate(ref, dias + 1)

    if ref_ate_ontem > 0:
        variacao = (atual_ate_ontem / ref_ate_ontem - 1) * 100
        projecao = round(atual_ate_ontem * ref.total / ref_ate_ontem)
    else:
        variacao = projecao = None

    return Comparacao(dias, atual_ate_ontem, ref_ate_ontem, variacao, projecao, ref)
