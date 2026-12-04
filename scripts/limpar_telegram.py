"""
Apaga as mensagens da conversa com o bot (as do bot e as suas), para comecar uma
demonstracao com o chat limpo.

    py scripts/limpar_telegram.py

Limite do Telegram: so e possivel apagar mensagens enviadas nas ultimas 48 horas.

Como funciona: numa conversa privada os ids das mensagens sao sequenciais. O script
envia uma mensagem temporaria para descobrir o id mais recente e apaga do 1 ate ele,
em blocos de 100 (deleteMessages ignora ids que nao existem mais).
"""

import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")


def main() -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        sys.exit("Defina TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID no .env")
    base = f"https://api.telegram.org/bot{token}"

    try:
        resposta = requests.post(f"{base}/sendMessage", json={"chat_id": chat_id, "text": "🧹 limpando..."}, timeout=10)
        ultimo_id = resposta.json()["result"]["message_id"]

        apagadas = 0
        for inicio in range(1, ultimo_id + 1, 100):
            ids = list(range(inicio, min(inicio + 100, ultimo_id + 1)))
            r = requests.post(f"{base}/deleteMessages", json={"chat_id": chat_id, "message_ids": ids}, timeout=15)
            if r.ok:
                apagadas += len(ids)
            else:
                print(f"Bloco {ids[0]}-{ids[-1]} recusado: {r.json().get('description')}")
    except (requests.RequestException, KeyError, ValueError) as erro:
        sys.exit(f"Falha ao falar com o Telegram ({erro.__class__.__name__})")

    print(f"Pronto: ids 1 a {ultimo_id} processados (mensagens com mais de 48h nao podem ser apagadas).")


if __name__ == "__main__":
    main()
