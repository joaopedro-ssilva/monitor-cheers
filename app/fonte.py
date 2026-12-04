"""
Coleta: busca o JSON do painel (Cheers real ou simulador) pela rede.

Resiliencia:
- timeout em toda requisicao (a automacao nunca fica travada esperando);
- ate 3 tentativas com espera crescente (2s, 4s) para falhas temporarias
  (queda de rede, timeout, erro 5xx do servidor);
- 401/403 (token expirado) e outros 4xx NAO sao repetidos: tentar de novo nao resolve.
"""

import logging
import time

import requests

from app.config import Config

log = logging.getLogger(__name__)

TENTATIVAS = 3
TIMEOUT_SEGUNDOS = 10


class ErroFonte(Exception):
    """Nao foi possivel obter os dados (rede, servidor fora do ar, resposta invalida)."""


class ErroAutenticacao(ErroFonte):
    """A API recusou o token (HTTP 401/403): provavelmente a sessao expirou."""


def buscar_dashboard(config: Config) -> dict:
    """Faz GET em /dashboard-info?event=<id> e devolve o JSON ja convertido em dict."""
    url = f"{config.api_url.rstrip('/')}/dashboard-info"
    cabecalhos = {config.api_cabecalho: config.api_valor, "Accept": "application/json"}

    motivo = ""
    for tentativa in range(1, TENTATIVAS + 1):
        try:
            resposta = requests.get(
                url, params={"event": config.evento_id}, headers=cabecalhos, timeout=TIMEOUT_SEGUNDOS
            )
        except (requests.Timeout, requests.ConnectionError) as erro:
            # Falha de rede: vale a pena tentar de novo
            motivo = f"falha de rede ({erro.__class__.__name__})"
        else:
            if resposta.status_code in (401, 403):
                raise ErroAutenticacao(f"HTTP {resposta.status_code}: token recusado pela API")
            if resposta.status_code >= 500:
                motivo = f"HTTP {resposta.status_code} (erro no servidor)"
            elif resposta.status_code != 200:
                raise ErroFonte(f"HTTP {resposta.status_code}: {resposta.text[:200]}")
            else:
                try:
                    return resposta.json()
                except ValueError as erro:
                    raise ErroFonte("a resposta nao e um JSON valido") from erro

        log.warning("Tentativa %d/%d falhou: %s", tentativa, TENTATIVAS, motivo)
        if tentativa < TENTATIVAS:
            time.sleep(2**tentativa)  # backoff exponencial: 2s, 4s

    raise ErroFonte(f"sem resposta apos {TENTATIVAS} tentativas: {motivo}")
