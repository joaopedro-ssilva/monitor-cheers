"""
Ponto de entrada do monitor:  py -m app.main

Laco principal (agendador):
    a cada `coleta_segundos` -> coleta na API, processa, salva no banco, envia alertas
    a cada `resumo_minutos`  -> envia o resumo periodico
    entre um e outro         -> escuta comandos do Telegram (/status, /lotes, /hoje)

Fluxo de dados:  Gatilho (tempo/comando) -> API (JSON) -> processamento -> SQLite -> Telegram
"""

import logging
import time
from datetime import date

from app import analise, fonte, mensagens
from app.banco import Banco
from app.config import Config, ErroConfiguracao, carregar_config
from app.processamento import ErroFormato, Snapshot, interpretar_dashboard
from app.telegram import Telegram

log = logging.getLogger("monitor")


class Monitor:
    def __init__(self, config: Config, banco: Banco, telegram: Telegram):
        self.config = config
        self.banco = banco
        self.telegram = telegram
        self.referencia = analise.carregar_referencia(config.caminho_referencia)

        # Retoma do ponto em que parou: a ultima coleta salva vira a "anterior"
        self.ultimo: Snapshot | None = banco.ultima_coleta()
        self.no_ultimo_resumo: Snapshot | None = self.ultimo

        # Controle de falhas (para nao "quebrar em silencio" nem mandar alerta repetido)
        self.falhas_seguidas = 0
        self.alerta_falha_enviado = False

    # ---------------------------------------------------------------
    def rodar(self) -> None:
        self.telegram.registrar_comandos()
        self.telegram.enviar(mensagens.inicio(self.config))

        proxima_coleta = time.monotonic()
        proximo_resumo = time.monotonic() + self.config.resumo_minutos * 60

        while True:
            agora = time.monotonic()
            if agora >= proxima_coleta:
                self.coletar()
                proxima_coleta = agora + self.config.coleta_segundos
            if agora >= proximo_resumo:
                self.enviar_resumo()
                proximo_resumo = agora + self.config.resumo_minutos * 60

            # Espera ate o proximo evento agendado, atendendo comandos nesse meio tempo
            espera = min(proxima_coleta, proximo_resumo) - time.monotonic()
            for comando in self.telegram.receber_comandos(espera=int(max(1, min(espera, 30)))):
                self.responder(comando)

    # ---------------------------------------------------------------
    def coletar(self) -> None:
        """Uma rodada completa: API -> processamento -> banco -> alertas."""
        try:
            dados = fonte.buscar_dashboard(self.config)
            atual = interpretar_dashboard(dados, self.config.classificacao)
        except fonte.ErroAutenticacao as erro:
            self._registrar_falha(erro, autenticacao=True)
            return
        except (fonte.ErroFonte, ErroFormato) as erro:
            self._registrar_falha(erro)
            return
        except Exception as erro:   # rede de seguranca: erro inesperado nao derruba o monitor
            log.exception("Erro inesperado na coleta")
            self._registrar_falha(erro)
            return

        if self.alerta_falha_enviado:
            self.telegram.enviar(mensagens.coleta_recuperada(self.falhas_seguidas))
        self.falhas_seguidas = 0
        self.alerta_falha_enviado = False

        self.banco.salvar_coleta(atual)
        alertas = analise.detectar_alertas(self.ultimo, atual, self.config.pico_minimo, self.config.alertas)
        # Todos os alertas da mesma coleta vao numa unica mensagem (uma notificacao so no celular)
        if alertas and self.telegram.enviar("\n\n".join(alertas)):
            for alerta in alertas:
                self.banco.registrar_alerta(alerta)

        log.info("Coleta OK: %d ingressos | %s | %d alerta(s)",
                 atual.ingressos, mensagens.brl(atual.faturamento), len(alertas))
        self.ultimo = atual

    def _registrar_falha(self, erro: Exception, autenticacao: bool = False) -> None:
        self.falhas_seguidas += 1
        log.error("Coleta falhou (%d seguida(s)): %s", self.falhas_seguidas, erro)

        # Token expirado avisa na hora; falha de rede espera N tentativas (pode ser passageira)
        limite = 1 if autenticacao else self.config.alertas["falhas_para_alertar"]
        if self.falhas_seguidas >= limite and not self.alerta_falha_enviado:
            self.telegram.enviar(mensagens.falha_coleta(erro, self.falhas_seguidas, autenticacao))
            self.alerta_falha_enviado = True

    # ---------------------------------------------------------------
    def hoje(self) -> date | None:
        """
        No modo real, 'hoje' e a data do computador.
        No simulador o tempo e acelerado, entao 'hoje' e o ultimo dia que aparece nos dados.
        """
        if self.config.fonte != "simulador":
            return date.today()
        if self.ultimo is None or not self.ultimo.vendas_por_dia:
            return None
        return date.fromisoformat(max(self.ultimo.vendas_por_dia))

    def _comparacao(self):
        return analise.comparar(self.ultimo, self.referencia, self.config.evento_data, self.hoje())

    def enviar_resumo(self) -> None:
        if self.ultimo is None:
            return
        self.telegram.enviar(mensagens.resumo(self.ultimo, self.no_ultimo_resumo,
                                              self._comparacao(), self.config))
        self.no_ultimo_resumo = self.ultimo

    def responder(self, comando: str) -> None:
        log.info("Comando recebido: /%s", comando)
        if comando in ("start", "ajuda", "help"):
            self.telegram.enviar(mensagens.ajuda())
            return
        if comando == "status":
            self.coletar()   # dado fresco na hora do pedido

        if self.ultimo is None:
            self.telegram.enviar("Ainda não tenho dados: a primeira coleta não deu certo.")
        elif comando == "status":
            self.telegram.enviar(mensagens.resumo(self.ultimo, None, self._comparacao(),
                                                  self.config, titulo="Status"))
        elif comando == "lotes":
            self.telegram.enviar(mensagens.lotes(self.ultimo))
        elif comando == "hoje":
            self.telegram.enviar(mensagens.hoje(self.ultimo, self.hoje()))
        else:
            self.telegram.enviar(f"Comando desconhecido: /{comando}\n\n" + mensagens.ajuda())


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    try:
        config = carregar_config()
    except ErroConfiguracao as erro:
        raise SystemExit(f"Erro de configuracao: {erro}")

    log.info("Iniciando monitor | fonte=%s | evento=%s", config.fonte, config.evento_nome)
    telegram = Telegram(config.telegram_token, config.telegram_chat_id)
    monitor = Monitor(config, Banco(config.caminho_banco), telegram)
    try:
        monitor.rodar()
    except KeyboardInterrupt:
        log.info("Encerrado pelo usuario")
        telegram.enviar("🔴 Monitor encerrado.")


if __name__ == "__main__":
    main()
