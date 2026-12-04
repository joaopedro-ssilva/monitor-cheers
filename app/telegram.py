"""
Integracao com a Telegram Bot API (HTTPS + token do bot).

- enviar()            : POST sendMessage (saida dos alertas e resumos)
- receber_comandos()  : GET getUpdates com long polling (entrada dos comandos /status etc.)

Seguranca:
- so obedece ao chat configurado em TELEGRAM_CHAT_ID: mensagens de qualquer
  outra pessoa que encontrar o bot sao ignoradas;
- o token faz parte da URL da API, entao NUNCA registramos a URL nem o texto
  completo das excecoes do requests no log (eles conteriam o token).
"""

import logging
import time

import requests

log = logging.getLogger(__name__)

COMANDOS = {
    "status": "Resumo completo agora",
    "lotes": "Lote atual de cada categoria",
    "hoje": "Vendas de hoje",
    "ajuda": "Lista de comandos",
}


class Telegram:
    def __init__(self, token: str, chat_id: str):
        self._base = f"https://api.telegram.org/bot{token}"
        self.chat_id = str(chat_id)
        self._offset = None   # id da proxima atualizacao a ler (evita ler a mesma mensagem 2x)

    def enviar(self, texto: str) -> bool:
        """Envia uma mensagem. Devolve False em caso de falha, mas nunca derruba o monitor."""
        corpo = {"chat_id": self.chat_id, "text": texto, "parse_mode": "HTML",
                 "disable_web_page_preview": True}
        for _ in range(2):
            try:
                resposta = requests.post(f"{self._base}/sendMessage", json=corpo, timeout=10)
            except requests.RequestException as erro:
                log.error("Telegram inacessivel (%s)", erro.__class__.__name__)
                return False
            if resposta.status_code == 429:   # limite de envio: o Telegram diz quanto esperar
                espera = resposta.json().get("parameters", {}).get("retry_after", 5)
                log.warning("Telegram pediu para esperar %ss", espera)
                time.sleep(espera)
                continue
            if not resposta.ok:
                log.error("Telegram recusou a mensagem (HTTP %s): %s",
                          resposta.status_code, resposta.text[:200])
                return False
            return True
        return False

    def registrar_comandos(self) -> None:
        """Cadastra os comandos no menu '/' do bot."""
        lista = [{"command": c, "description": d} for c, d in COMANDOS.items()]
        try:
            requests.post(f"{self._base}/setMyCommands", json={"commands": lista}, timeout=10)
        except requests.RequestException as erro:
            log.warning("Nao foi possivel registrar os comandos (%s)", erro.__class__.__name__)

    def receber_comandos(self, espera: int) -> list[str]:
        """
        Long polling: a requisicao fica aberta ate `espera` segundos aguardando mensagens.
        Isso serve ao mesmo tempo como 'pausa' do laco principal e como resposta
        instantanea quando o usuario manda um comando.
        """
        parametros = {"timeout": espera, "allowed_updates": '["message"]'}
        if self._offset is not None:
            parametros["offset"] = self._offset
        try:
            resposta = requests.get(f"{self._base}/getUpdates", params=parametros, timeout=espera + 10)
            resposta.raise_for_status()
            atualizacoes = resposta.json().get("result", [])
        except (requests.RequestException, ValueError) as erro:
            log.warning("Falha ao buscar comandos do Telegram (%s)", erro.__class__.__name__)
            time.sleep(espera)   # evita repetir a falha em loop sem pausa
            return []

        comandos = []
        for atualizacao in atualizacoes:
            self._offset = atualizacao["update_id"] + 1
            mensagem = atualizacao.get("message") or {}
            chat = str(mensagem.get("chat", {}).get("id"))
            if chat != self.chat_id:
                log.warning("Mensagem de chat nao autorizado (%s) ignorada", chat)
                continue
            texto = (mensagem.get("text") or "").strip()
            if texto.startswith("/"):
                # "/status@meu_bot argumento" -> "status"
                comandos.append(texto.split()[0].split("@")[0].lstrip("/").lower())
        return comandos
