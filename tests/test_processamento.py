from datetime import datetime

import pytest

from app.processamento import (ErroFormato, classificar_tipo, identificar_setor,
                               interpretar_dashboard, normalizar_nome)

REGRAS = {
    "setores": ["PISTA", "MEZANINO"],
    "produtos": ["COPO"],
    "cortesias": ["CORTESIA"],
    "correcoes": {"FEMINO": "FEMININO"},
}


def resposta(ticket, balance=100.0, graphic=None):
    """Monta uma resposta no formato do dashboard-info da Cheers."""
    return {"status": "Success", "message": "ok", "ticket": ticket, "balance": balance,
            "graphic": graphic or [["2026-11-27", 3]], "total_tickets": float(sum(t[2] for t in ticket))}


@pytest.mark.parametrize("entrada, esperado", [
    ("MEZANINO FEMINO (OPEN FERNET E CORONA ATÉ 00H30)", "MEZANINO FEMININO"),
    ("MEZANINO FEMININO (OPEN FERNET E CORONA ATÉ 00H30) (Cópia)", "MEZANINO FEMININO"),
    ("Pista aniversário", "PISTA ANIVERSÁRIO"),
    ("  PISTA   ESTUDANTE ", "PISTA ESTUDANTE"),
    ("MEZANINO FEMININO", "MEZANINO FEMININO"),   # a correcao nao estraga a palavra certa
])
def test_normalizar_nome(entrada, esperado):
    assert normalizar_nome(entrada, REGRAS["correcoes"]) == esperado


def test_classificacao():
    assert classificar_tipo("COPO PERSONALIZADO - 550ML", REGRAS) == "produto"
    assert classificar_tipo("MEZANINO CORTESIA", REGRAS) == "cortesia"
    assert classificar_tipo("PISTA ESTUDANTE", REGRAS) == "ingresso"
    assert identificar_setor("LOTE HORA PISTA", REGRAS) == "PISTA"
    assert identificar_setor("COPO PERSONALIZADO", REGRAS) == "OUTROS"


def test_interpretar_dashboard_agrega_e_separa_tipos():
    dados = resposta([
        [1, "x", 10, 0, "1º LOTE PISTA", "PISTA ESTUDANTE", None, None],
        [2, "x", 5, 0, "1º LOTE MEZANINO (OPEN)", "MEZANINO FEMINO (OPEN)", None, None],
        [3, "x", 2, 0, "MEZANINO CORTESIA", "MEZANINO CORTESIA", None, None],
        [4, "x", 7, 0, "COPO", "COPO PERSONALIZADO", None, None],
    ], balance=420.0)
    snap = interpretar_dashboard(dados, REGRAS, agora=datetime(2026, 11, 27))

    assert snap.total_geral == 24          # igual ao painel
    assert snap.ingressos == 15            # so ingressos pagos
    assert snap.total("cortesia") == 2
    assert snap.total("produto") == 7
    assert snap.ingressos_por("setor") == [("PISTA", 10), ("MEZANINO", 5)]
    assert snap.lotes[1].categoria == "MEZANINO FEMININO"
    assert snap.ticket_medio == pytest.approx(420 / 24)


def test_lote_atual_e_o_mais_recente_que_vendeu():
    dados = resposta([
        [10, "x", 63, 0, "1º LOTE PISTA", "PISTA ESTUDANTE", None, None],
        [20, "x", 12, 0, "2º LOTE PISTA", "PISTA ESTUDANTE", None, None],
        [30, "x", 0, 0, "3º LOTE PISTA", "PISTA ESTUDANTE", None, None],
    ])
    atuais = interpretar_dashboard(dados, REGRAS).lotes_atuais()
    assert [l.lote for l in atuais] == ["2º LOTE PISTA"]


@pytest.mark.parametrize("dados", [
    {"status": "Error", "message": "Token inválido"},
    {"status": "Success", "message": "ok", "tickets_v2": []},          # API mudou de formato
    {"status": "Success", "ticket": [[1, "x"]], "balance": 0, "graphic": []},  # linha curta
    ["nao", "e", "objeto"],
])
def test_formato_invalido_gera_erro_claro(dados):
    with pytest.raises(ErroFormato):
        interpretar_dashboard(dados, REGRAS)


def test_snapshot_ida_e_volta_pelo_banco():
    from app.processamento import Snapshot
    snap = interpretar_dashboard(resposta([[1, "x", 3, 1, "L", "PISTA ESTUDANTE", None, None]]), REGRAS)
    assert Snapshot.from_dict(snap.to_dict()) == snap
