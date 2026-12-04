"""
Carrega e valida a configuracao do monitor.

- Segredos (tokens, chat id) vem do arquivo .env, via variaveis de ambiente.
- Parametros nao secretos (intervalos, metas, regras) vem do config.yaml.
"""

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import yaml
from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent


class ErroConfiguracao(Exception):
    """Configuracao ausente ou invalida: o monitor nao deve nem comecar."""


@dataclass
class Config:
    fonte: str                  # "cheers" (real) ou "simulador"
    api_url: str                # URL base da API do painel
    api_cabecalho: str          # nome do cabecalho de autenticacao (ex.: Authorization)
    api_valor: str              # valor do cabecalho (ex.: "Bearer eyJ...")
    evento_id: str
    evento_nome: str
    evento_data: date
    coleta_segundos: int
    resumo_minutos: int
    pico_minimo: int
    caminho_banco: Path
    caminho_referencia: Path | None
    telegram_token: str
    telegram_chat_id: str
    classificacao: dict
    alertas: dict


def _obrigatoria(nome: str) -> str:
    """Le uma variavel de ambiente e falha com mensagem clara se estiver vazia."""
    valor = os.getenv(nome, "").strip()
    if not valor or valor.startswith(("seu_", "cole_", "troque_")):
        raise ErroConfiguracao(f"Defina a variavel {nome} no arquivo .env (veja o .env.example)")
    return valor


def carregar_config(caminho_yaml: Path = RAIZ / "config.yaml") -> Config:
    # load_dotenv nao sobrescreve variaveis que ja existem no ambiente
    # (assim o docker-compose pode forcar valores como FONTE e SIMULADOR_URL)
    load_dotenv(RAIZ / ".env")

    with open(caminho_yaml, encoding="utf-8") as arquivo:
        yml = yaml.safe_load(arquivo)

    fonte = os.getenv("FONTE", "simulador").strip().lower()
    if fonte not in yml["modos"]:
        raise ErroConfiguracao(f"FONTE='{fonte}' invalida. Use: {', '.join(yml['modos'])}")
    modo = yml["modos"][fonte]

    # Cada fonte tem a sua forma de autenticar
    if fonte == "cheers":
        api_url = _obrigatoria("CHEERS_BASE_URL")
        api_cabecalho = os.getenv("CHEERS_AUTH_HEADER", "Authorization")
        api_valor = _obrigatoria("CHEERS_AUTH_VALUE")
        evento_id = _obrigatoria("CHEERS_EVENT_ID")
    else:
        api_url = os.getenv("SIMULADOR_URL", "http://127.0.0.1:8000")
        api_cabecalho = "Authorization"
        api_valor = f"Bearer {_obrigatoria('SIMULADOR_TOKEN')}"
        evento_id = "demo"

    referencia = yml.get("referencia")
    return Config(
        fonte=fonte,
        api_url=api_url,
        api_cabecalho=api_cabecalho,
        api_valor=api_valor,
        evento_id=evento_id,
        evento_nome=modo["evento"]["nome"],
        evento_data=date.fromisoformat(str(modo["evento"]["data"])),
        coleta_segundos=int(modo["coleta_segundos"]),
        resumo_minutos=int(modo["resumo_minutos"]),
        pico_minimo=int(modo["pico_minimo"]),
        caminho_banco=RAIZ / modo["banco"],
        caminho_referencia=RAIZ / referencia if referencia else None,
        telegram_token=_obrigatoria("TELEGRAM_BOT_TOKEN"),
        telegram_chat_id=_obrigatoria("TELEGRAM_CHAT_ID"),
        classificacao=yml["classificacao"],
        alertas=yml["alertas"],
    )
