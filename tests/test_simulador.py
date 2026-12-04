import json
from pathlib import Path

import yaml

from app.processamento import interpretar_dashboard
from simulador.replay import Replay

RAIZ = Path(__file__).resolve().parent.parent
DADOS = json.loads((RAIZ / "dados" / "evento_exemplo.json").read_text(encoding="utf-8"))
REGRAS = yaml.safe_load((RAIZ / "config.yaml").read_text(encoding="utf-8"))["classificacao"]


def test_replay_completo_reproduz_os_totais_do_evento():
    replay = Replay(DADOS, fator=1.0, correcoes=REGRAS["correcoes"])
    replay.dias_adiantados = 999          # pula para o fim das vendas
    resposta = replay.dashboard()

    assert resposta["total_tickets"] == DADOS["total"]
    vendidos_por_id = {linha[0]: linha[2] for linha in resposta["ticket"]}
    assert vendidos_por_id == {l["id"]: l["vendidos"] for l in DADOS["lotes"]}


def test_resposta_do_simulador_passa_pelo_mesmo_processamento_da_cheers():
    replay = Replay(DADOS, fator=1.15, correcoes=REGRAS["correcoes"])
    replay.dias_adiantados = 10.5
    snap = interpretar_dashboard(replay.dashboard(), REGRAS)
    assert snap.total_geral == sum(q for _, q in replay.vendas_por_dia())
    assert snap.ingressos > 0
    assert {"PISTA", "MEZANINO"} <= {setor for setor, _ in snap.ingressos_por("setor")}


def test_lotes_da_mesma_categoria_vendem_em_ordem():
    replay = Replay(DADOS, fator=1.0, correcoes=REGRAS["correcoes"])
    replay.dias_adiantados = 8
    snap = interpretar_dashboard(replay.dashboard(), REGRAS)
    # Se um lote ja vendeu, todos os lotes ANTERIORES da mesma categoria estao esgotados
    finais = {l["id"]: l["vendidos"] for l in DADOS["lotes"]}
    por_categoria = {}
    for lote in sorted(snap.lotes, key=lambda l: l.id):
        por_categoria.setdefault(lote.categoria, []).append(lote)
    for lotes in por_categoria.values():
        for anterior, seguinte in zip(lotes, lotes[1:]):
            if seguinte.vendidos > 0:
                assert anterior.vendidos == finais[anterior.id]


def test_pico_forcado_aumenta_vendas():
    replay = Replay(DADOS, fator=1.0, correcoes=REGRAS["correcoes"])
    replay.dias_adiantados = 5
    antes = replay.dashboard()["total_tickets"]
    replay.forcar_pico(30)
    assert replay.dashboard()["total_tickets"] == antes + 30
