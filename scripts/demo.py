"""
Controle do simulador durante a apresentacao.

    py scripts/demo.py estado              mostra o relogio simulado e os totais
    py scripts/demo.py pico 40             vende 40 ingressos de uma vez (alerta de pico)
    py scripts/demo.py avancar 5           pula 5 dias de vendas
    py scripts/demo.py falha erro500       API devolve HTTP 500
    py scripts/demo.py falha timeout       API demora 30s (estoura o timeout)
    py scripts/demo.py falha token         API recusa o token (HTTP 401)
    py scripts/demo.py falha formato       API muda o formato do JSON
    py scripts/demo.py falha nenhuma       volta ao normal
    py scripts/demo.py reiniciar           recomeca do primeiro dia
"""

import json
import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    acao, argumento = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else None)

    base = os.getenv("SIMULADOR_URL", "http://127.0.0.1:8000").rstrip("/")
    cabecalhos = {"Authorization": f"Bearer {os.getenv('SIMULADOR_TOKEN', '')}"}

    rotas = {
        "estado": ("GET", "/admin/estado", {}),
        "pico": ("POST", "/admin/pico", {"quantidade": argumento or 30}),
        "avancar": ("POST", "/admin/avancar", {"dias": argumento or 1}),
        "falha": ("POST", "/admin/falha", {"modo": argumento or "nenhuma"}),
        "reiniciar": ("POST", "/admin/reiniciar", {}),
    }
    if acao not in rotas:
        sys.exit(__doc__)

    metodo, caminho, parametros = rotas[acao]
    try:
        resposta = requests.request(metodo, base + caminho, params=parametros, headers=cabecalhos, timeout=5)
    except requests.RequestException as erro:
        sys.exit(f"Simulador inacessivel em {base} ({erro.__class__.__name__}). Ele esta rodando?")
    print(f"HTTP {resposta.status_code}")
    print(json.dumps(resposta.json(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
