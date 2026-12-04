# Roteiro — Monitor de Vendas Cheers → Telegram

**Disciplina:** Automação e Programabilidade em Redes · Prof. Me. Wagner Loch
**Formato:** individual

## O problema

Sou produtor de eventos e vendo ingressos pela plataforma Cheers. Durante a venda, eu abria o painel dezenas de vezes por dia para saber quanto vendeu, se o lote virou e se estamos melhor ou pior que o evento anterior. A Cheers não tem API pública nem alertas.

## A solução

Um monitor em Python que consulta o painel a cada 10 minutos, interpreta os dados e avisa no Telegram só quando algo importa: virada de lote, pico de vendas, marcos e meta atingida. Ele também manda resumos periódicos com a comparação com o evento anterior e a projeção de vendas, e responde aos comandos `/status`, `/lotes` e `/hoje`.

Validado com dados reais: o total vendido, o faturamento e o ticket médio batem exatamente com o painel da Cheers de um evento encerrado.

## Arquitetura

```
Gatilho (agendador / comando)
   → GET /dashboard-info  (HTTPS + Bearer Token)   [Cheers real ou simulador]
   → validação e transformação do JSON              [processamento.py]
   → comparação com a coleta anterior (SQLite)      [analise.py]
   → mensagem formatada                             [Telegram Bot API]
```

Como não há evento em venda agora, o projeto inclui um **simulador** (FastAPI). Ele responde no mesmo formato JSON e com a mesma autenticação da Cheers, e reencena em velocidade acelerada as vendas de um evento passado (dados anonimizados). Trocar entre simulador e Cheers real é uma variável no `.env`.

## Requisitos da disciplina

| # | Requisito | Implementação |
|---|---|---|
| 1 | Python | Projeto todo em Python (requests, FastAPI, sqlite3) |
| 2 | 2+ integrações | API da Cheers (ou simulador) + Telegram Bot API + SQLite |
| 3 | Dados estruturados | JSON validado, normalizado (regex), classificado e agregado. Regras em YAML |
| 4 | Credenciais | Bearer Token e token do bot no `.env`, com `.env.example` documentado |
| 5 | Gatilho + saída | Agendamento periódico e comandos do Telegram → alertas no celular e registro no banco |
| 6 | Tratamento de erros | Timeout, 3 tentativas com backoff, 401/4xx/5xx tratados, validação do formato, alerta de falha e de recuperação |

## Live demo (2 min)

1. Simulador e monitor rodando, com o Telegram aberto na tela.
2. `demo.py avancar` → o relógio simulado pula para perto do evento → chega o resumo com a comparação "vs evento anterior".
3. `demo.py pico 40` → chega o alerta 🔥 de pico e a 🔄 virada de lote.
4. `demo.py falha erro500` → o log mostra as 3 tentativas → chega o alerta ⚠️ → `falha nenhuma` → ✅ recuperação.
5. Comando `/status` no Telegram → resposta na hora.

## Como executar

```bash
pip install -r requirements.txt
cp .env.example .env          # preencher token do bot e chat id
python -m simulador.servidor  # terminal 1
python -m app.main            # terminal 2
pytest                        # 28 testes automatizados
```

Instruções completas no [README](../README.md).
