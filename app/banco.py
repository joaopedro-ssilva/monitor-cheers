"""
Persistencia em SQLite: historico de coletas e de alertas enviados.

Guardar cada coleta permite:
- comparar a coleta atual com a anterior mesmo depois de reiniciar o monitor
  (sem repetir alertas que ja foram enviados);
- ter o historico completo de vendas para analises futuras.
"""

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from app.processamento import Snapshot

ESQUEMA = """
CREATE TABLE IF NOT EXISTS coletas (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    coletado_em  TEXT    NOT NULL,
    ingressos    INTEGER NOT NULL,
    faturamento  REAL    NOT NULL,
    dados        TEXT    NOT NULL          -- snapshot completo em JSON
);
CREATE TABLE IF NOT EXISTS alertas (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    enviado_em TEXT NOT NULL,
    texto      TEXT NOT NULL
);
"""


class Banco:
    def __init__(self, caminho: Path):
        caminho.parent.mkdir(parents=True, exist_ok=True)
        self.conexao = sqlite3.connect(caminho)
        self.conexao.executescript(ESQUEMA)

    def salvar_coleta(self, snap: Snapshot) -> None:
        with self.conexao:   # 'with' faz commit automatico (ou rollback se der erro)
            self.conexao.execute(
                "INSERT INTO coletas (coletado_em, ingressos, faturamento, dados) VALUES (?, ?, ?, ?)",
                (snap.coletado_em.isoformat(), snap.ingressos, snap.faturamento,
                 json.dumps(snap.to_dict(), ensure_ascii=False)),
            )

    def ultima_coleta(self) -> Snapshot | None:
        linha = self.conexao.execute("SELECT dados FROM coletas ORDER BY id DESC LIMIT 1").fetchone()
        return Snapshot.from_dict(json.loads(linha[0])) if linha else None

    def registrar_alerta(self, texto: str) -> None:
        with self.conexao:
            self.conexao.execute("INSERT INTO alertas (enviado_em, texto) VALUES (?, ?)",
                                 (datetime.now().isoformat(), texto))
