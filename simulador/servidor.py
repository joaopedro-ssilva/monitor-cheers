"""
Servidor do simulador (FastAPI):  py -m simulador.servidor

Imita a API do painel da Cheers:
    GET /dashboard-info?event=...      (exige  Authorization: Bearer <SIMULADOR_TOKEN>)

E oferece rotas de controle para a demonstracao ao vivo (mesmo token):
    GET  /admin/estado                 relogio simulado e totais
    POST /admin/pico?quantidade=30     forca um pico de vendas agora
    POST /admin/falha?modo=erro500     simula falhas: erro500 | timeout | token | formato | nenhuma
    POST /admin/avancar?dias=3         adianta o relogio simulado
    POST /admin/reiniciar              volta ao primeiro dia de vendas
"""

import asyncio
import json
import logging
import os
import secrets
from pathlib import Path
from typing import Literal

import yaml
from dotenv import load_dotenv
from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse

from simulador.replay import Replay

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")
log = logging.getLogger("simulador")

ARQUIVO = Path(os.getenv("SIMULADOR_DADOS", RAIZ / "dados" / "evento_exemplo.json"))
# mesmas correcoes de nomes do monitor, para agrupar as categorias do mesmo jeito
CORRECOES = yaml.safe_load((RAIZ / "config.yaml").read_text(encoding="utf-8"))["classificacao"]["correcoes"]
replay = Replay(
    json.loads(ARQUIVO.read_text(encoding="utf-8")),
    fator=float(os.getenv("SIMULADOR_FATOR", "1.15")),
    segundos_por_dia=float(os.getenv("SIMULADOR_SEGUNDOS_POR_DIA", "120")),
    correcoes=CORRECOES,
)

app = FastAPI(title="Simulador do painel Cheers")


def token_valido(authorization: str | None) -> bool:
    token = os.getenv("SIMULADOR_TOKEN", "")
    if not token or not authorization:
        return False
    # compare_digest evita ataques de tempo (comparacao em tempo constante)
    return secrets.compare_digest(authorization, f"Bearer {token}")


def erro(status: int, mensagem: str) -> JSONResponse:
    """Erros no mesmo formato que a Cheers usa."""
    return JSONResponse(status_code=status, content={"status": "Error", "message": mensagem})


@app.get("/dashboard-info")
async def dashboard_info(event: str | None = None, authorization: str | None = Header(default=None)):
    if not token_valido(authorization) or replay.falha == "token":
        return erro(401, "Token inválido ou expirado")
    if not event:
        return erro(400, "Parâmetro event é obrigatório")
    if replay.falha == "erro500":
        return erro(500, "Erro interno simulado")
    if replay.falha == "timeout":
        await asyncio.sleep(30)   # mais que o timeout do coletor (10s)
    if replay.falha == "formato":
        return {"status": "Success", "message": "API mudou de formato", "tickets_v2": []}
    return replay.dashboard()


# ------------------------------------------------------------------
# Rotas de controle da demonstracao
# ------------------------------------------------------------------

def exigir_token(authorization: str | None = Header(default=None)) -> None:
    if not token_valido(authorization):
        raise HTTPException(status_code=401, detail="Token inválido")


admin = APIRouter(prefix="/admin", dependencies=[Depends(exigir_token)])


@admin.get("/estado")
def estado():
    return replay.estado()


@admin.post("/pico")
def pico(quantidade: int = 30):
    replay.forcar_pico(quantidade)
    return {"ok": True, "pico": quantidade, **replay.estado()}


@admin.post("/falha")
def falha(modo: Literal["nenhuma", "erro500", "timeout", "token", "formato"]):
    replay.falha = modo
    return {"ok": True, **replay.estado()}


@admin.post("/avancar")
def avancar(dias: float = 1.0):
    replay.dias_adiantados += dias
    return {"ok": True, **replay.estado()}


@admin.post("/reiniciar")
def reiniciar():
    replay.reiniciar()
    return {"ok": True, **replay.estado()}


app.include_router(admin)


if __name__ == "__main__":
    import uvicorn

    if not os.getenv("SIMULADOR_TOKEN"):
        raise SystemExit("Defina SIMULADOR_TOKEN no .env")
    uvicorn.run(app, host=os.getenv("SIMULADOR_HOST", "127.0.0.1"), port=int(os.getenv("SIMULADOR_PORTA", "8000")))
