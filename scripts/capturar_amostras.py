"""
Captura amostras das respostas JSON da API interna da Cheers.

Uso unico, para conhecermos o formato dos dados antes de escrever o coletor.
Le as credenciais do .env e salva cada resposta em amostras/<nome>.json.
O token nunca e impresso na tela.

Executar a partir da raiz do projeto:
    py scripts/capturar_amostras.py
"""

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PASTA_AMOSTRAS = RAIZ / "amostras"

# Endpoints vistos na aba Network do painel. {event} e trocado pelo ID do evento.
ENDPOINTS = {
    "list-batch": "list-batch?event={event}",
    "dashboard-info": "dashboard-info?event={event}",
    "information-pdf": "information-pdf?event={event}",
    "list-custom-batches": "list-custom-batches?event={event}",
}


def ler_env(caminho: Path) -> dict:
    """Leitor minimo de .env (CHAVE=valor), sem dependencias externas."""
    if not caminho.exists():
        sys.exit("Arquivo .env nao encontrado. Copie o .env.example para .env e preencha.")
    valores = {}
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, valor = linha.split("=", 1)
        valores[chave.strip()] = valor.strip().strip('"').strip("'")
    return valores


def buscar(url: str, cabecalhos: dict) -> tuple[int, bytes]:
    """Faz o GET e devolve (status, corpo). Erros HTTP tambem devolvem o corpo."""
    requisicao = urllib.request.Request(url, headers=cabecalhos)
    try:
        with urllib.request.urlopen(requisicao, timeout=15) as resposta:
            return resposta.status, resposta.read()
    except urllib.error.HTTPError as erro:
        return erro.code, erro.read()


def main() -> None:
    env = ler_env(RAIZ / ".env")
    for chave in ("CHEERS_BASE_URL", "CHEERS_EVENT_ID", "CHEERS_AUTH_HEADER", "CHEERS_AUTH_VALUE"):
        if not env.get(chave) or "exemplo" in env[chave] or "cole_o" in env[chave]:
            sys.exit(f"Preencha {chave} no .env")

    base = env["CHEERS_BASE_URL"].rstrip("/")
    cabecalhos = {
        env["CHEERS_AUTH_HEADER"]: env["CHEERS_AUTH_VALUE"],
        "Accept": "application/json",
        "User-Agent": "Mozilla/5.0",
    }

    PASTA_AMOSTRAS.mkdir(exist_ok=True)
    for nome, caminho in ENDPOINTS.items():
        url = f"{base}/{caminho.format(event=env['CHEERS_EVENT_ID'])}"
        try:
            status, corpo = buscar(url, cabecalhos)
        except (urllib.error.URLError, TimeoutError) as erro:
            print(f"[FALHA] {nome}: {erro}")
            continue

        try:
            dados = json.loads(corpo)
            conteudo = json.dumps(dados, ensure_ascii=False, indent=2).encode("utf-8")
            extensao = "json"
        except (json.JSONDecodeError, UnicodeDecodeError):
            # Resposta nao e JSON (ex.: PDF binario): salva os bytes como vieram
            conteudo = corpo
            extensao = "pdf" if corpo.startswith(b"%PDF") else "bin"

        destino = PASTA_AMOSTRAS / f"{nome}.{extensao}"
        destino.write_bytes(conteudo)
        print(f"[{status}] {nome} -> {destino.relative_to(RAIZ)} ({len(corpo)} bytes)")


if __name__ == "__main__":
    main()
