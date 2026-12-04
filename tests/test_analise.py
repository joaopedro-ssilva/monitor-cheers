from datetime import date, datetime, timedelta

from app.analise import Referencia, comparar, detectar_alertas, vendido_ate
from app.processamento import Lote, Snapshot

REGRAS_ALERTAS = {"meta_passo": 100, "meta_total": 300}


def snap(vendas: dict[int, int], minutos: int = 0, por_dia: dict | None = None) -> Snapshot:
    """Snapshot de teste: {id_do_lote: vendidos}. Lote 1 = 1º lote, lote 2 = 2º lote."""
    lotes = [Lote(id=i, categoria="PISTA ESTUDANTE", lote=f"{i}º LOTE PISTA", setor="PISTA",
                  tipo="ingresso", vendidos=q, entradas=0) for i, q in vendas.items()]
    return Snapshot(coletado_em=datetime(2026, 11, 20) + timedelta(minutes=minutos),
                    lotes=lotes, faturamento=0.0, vendas_por_dia=por_dia or {})


def test_primeira_coleta_nao_gera_alerta():
    assert detectar_alertas(None, snap({1: 50}), 10, REGRAS_ALERTAS) == []


def test_virada_de_lote():
    alertas = detectar_alertas(snap({1: 63, 2: 0}), snap({1: 63, 2: 1}, 10), 10, REGRAS_ALERTAS)
    assert len(alertas) == 1
    assert "Virada de lote" in alertas[0]
    assert "2º LOTE PISTA" in alertas[0]
    assert "1º LOTE PISTA fechou com 63" in alertas[0]


def test_primeiro_lote_da_categoria_e_abertura_nao_virada():
    alertas = detectar_alertas(snap({1: 0}), snap({1: 2}, 10), 10, REGRAS_ALERTAS)
    assert len(alertas) == 1
    assert "Começou a vender" in alertas[0]


def test_virada_com_mesmo_nome_ignorando_acento():
    from app.mensagens import alerta_virada
    anterior = Lote(1, "PISTA ANIVERSÁRIO", "PISTA ANIVERSARIO", "PISTA", "ingresso", 8, 0)
    novo = Lote(2, "PISTA ANIVERSÁRIO", "PISTA ANIVERSÁRIO", "PISTA", "ingresso", 1, 0)
    texto = alerta_virada(novo, anterior)
    assert "Novo lote de PISTA ANIVERSÁRIO" in texto


def test_pico_de_vendas():
    alertas = detectar_alertas(snap({1: 10}), snap({1: 30}, 10), 15, REGRAS_ALERTAS)
    assert any("Pico" in a and "+20" in a for a in alertas)


def test_sem_pico_abaixo_do_limite():
    assert detectar_alertas(snap({1: 10}), snap({1: 14}, 10), 15, REGRAS_ALERTAS) == []


def test_marco_e_meta():
    alertas = detectar_alertas(snap({1: 295}), snap({1: 302}, 10), 50, REGRAS_ALERTAS)
    assert any("300 ingressos" in a for a in alertas)
    assert any("META ATINGIDA" in a for a in alertas)


def test_total_caindo_nao_gera_alerta():
    # ex.: simulador reiniciado; nao pode disparar "virada" nem "pico" falsos
    assert detectar_alertas(snap({1: 200}), snap({1: 5}, 10), 1, REGRAS_ALERTAS) == []


# --- comparacao com evento de referencia ---------------------------------

REF = Referencia(
    nome="Anterior",
    data_evento=date(2026, 11, 27),
    total=100,
    vendas_por_dia={date(2026, 11, 25): 10, date(2026, 11, 26): 20, date(2026, 11, 27): 50},
)


def test_vendido_ate():
    # no fim do dia 24/11 (3 dias antes) ainda faltavam vender 10+20+50
    assert vendido_ate(REF, 3) == 20
    assert vendido_ate(REF, 1) == 50     # fim do dia 26/11
    assert vendido_ate(REF, 0) == 100    # fim do dia do evento


def test_comparar_usa_dias_completos():
    # Evento atual: hoje e 26/11 (falta 1 dia). Total 60, sendo 15 vendidos hoje.
    atual = snap({1: 60}, por_dia={"2026-11-26": 15})
    c = comparar(atual, REF, data_evento=date(2026, 11, 27), hoje=date(2026, 11, 26))
    assert c.dias_para_evento == 1
    assert c.atual_ate_ontem == 45           # 60 - 15 de hoje
    assert c.referencia_ate_ontem == 30      # anterior no fim do dia 25/11
    assert round(c.variacao_pct) == 50       # 45 vs 30 = +50%
    assert c.projecao == 150                 # 45 * 100 / 30


def test_comparar_evento_passado_ou_sem_referencia():
    atual = snap({1: 10})
    assert comparar(atual, REF, date(2026, 11, 27), date(2026, 11, 28)) is None
    assert comparar(atual, None, date(2026, 11, 27), date(2026, 11, 20)) is None
