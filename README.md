# 🎟️ Monitor de Vendas Cheers → Telegram

Automação em Python que acompanha as vendas de ingressos de um evento na plataforma **Cheers** e manda alertas e resumos no **Telegram**: virada de lote, picos de venda, metas e comparação com o evento anterior.

> Trabalho final da disciplina **Automação e Programabilidade em Redes** (Prof. Me. Wagner Loch · UniSenac Pelotas).

---

## 1. Sobre o projeto e problema resolvido

Como produtor de eventos, durante a venda de ingressos eu abria o painel da Cheers **dezenas de vezes por dia** para responder perguntas que sempre se repetem:

- Quantos ingressos vendemos desde a última vez que olhei?
- O lote virou? Qual lote está à venda agora em cada categoria?
- Estamos vendendo mais ou menos que o evento anterior **no mesmo ponto**?

O painel não avisa nada: é preciso entrar, olhar e fazer as contas de cabeça. Além disso, a Cheers **não oferece API pública**.

**O que a automação faz:**

- consulta o painel sozinha a cada 10 minutos;
- limpa e interpreta os dados (separa ingressos pagos, cortesias e produtos, e corrige nomes de lotes);
- avisa no celular **só quando algo importa**: virada de lote, pico de vendas, marcos e meta atingida;
- manda um resumo periódico com a **comparação com o evento anterior** e a projeção de vendas;
- responde comandos na hora (`/status`, `/lotes`, `/hoje`).

**Ganho prático:** não preciso mais abrir o painel para saber como as vendas estão. A informação chega pronta e já interpretada ("+25% em relação ao evento anterior, projeção de ~980 vendas"), o que ajuda a decidir na hora quando virar lote, quando impulsionar posts e quando abrir um lote extra.

---

## 2. Arquitetura e fluxo de funcionamento

```mermaid
flowchart LR
    subgraph Gatilhos
        T1[⏱️ Agendador<br/>a cada N segundos]
        T2[💬 Comando no Telegram<br/>/status /lotes /hoje]
    end

    subgraph Fontes["Fonte de dados (HTTPS + Bearer Token)"]
        C[(API do painel Cheers<br/>dashboard-info)]
        S[(Simulador FastAPI<br/>mesmo formato JSON)]
    end

    subgraph Monitor["Monitor (Python)"]
        F[fonte.py<br/>GET + timeout + retentativas]
        P[processamento.py<br/>validação + normalização]
        A[analise.py<br/>alertas + comparação]
        M[mensagens.py<br/>formatação HTML]
    end

    DB[(SQLite<br/>histórico de coletas)]
    TG[📱 Telegram Bot API]

    T1 --> F
    T2 --> F
    F -- FONTE=cheers --> C
    F -- FONTE=simulador --> S
    F --> P --> A --> M --> TG
    P --> DB
    DB -. coleta anterior .-> A
    REF[[evento de referência<br/>JSON]] -.-> A
    CFG[[config.yaml<br/>metas e regras]] -.-> P
```

**Caminho dos dados (Gatilho → Processamento → Saída):**

1. **Gatilho:** o laço principal ([app/main.py](app/main.py)) dispara uma coleta a cada `coleta_segundos` e um resumo a cada `resumo_minutos`. Entre um e outro, fica escutando comandos do Telegram por *long polling*.
2. **Coleta:** [app/fonte.py](app/fonte.py) faz `GET /dashboard-info?event=<id>` com o cabeçalho `Authorization: Bearer <token>`, timeout de 10s e até 3 tentativas com *backoff* exponencial.
3. **Processamento:** [app/processamento.py](app/processamento.py) valida o JSON e transforma cada lote. A Cheers manda listas posicionais como `[284245, "...", 19, 12, "4º LOTE MEZANINO", "MEZANINO ESTUDANTE (OPEN FERNET...)"]`, que viram objetos limpos: categoria normalizada, setor (PISTA/MEZANINO) e tipo (ingresso, cortesia ou produto).
4. **Persistência:** cada coleta é salva no SQLite ([app/banco.py](app/banco.py)). Assim a comparação continua certa mesmo se o monitor reiniciar.
5. **Análise:** [app/analise.py](app/analise.py) compara a coleta atual com a anterior para gerar alertas e compara o evento atual com um evento passado, dia a dia.
6. **Saída:** [app/telegram.py](app/telegram.py) envia as mensagens formatadas pela Telegram Bot API.

### Por que existe um simulador?

A Cheers não tem API pública e nem sempre há um evento em venda para testar. Por isso o projeto separa a origem dos dados do resto. O [simulador](simulador/) é uma API em FastAPI que:

- responde **exatamente no mesmo formato JSON** do painel real, com a mesma autenticação Bearer;
- **reencena as vendas de um evento passado** em velocidade acelerada (1 dia ≈ 2 minutos), com viradas de lote acontecendo naturalmente;
- permite **provocar falhas** (HTTP 500, timeout, token expirado, formato alterado) e picos de venda durante a demonstração.

Trocar entre simulador e Cheers real é uma linha no `.env` (`FONTE=simulador` ou `FONTE=cheers`). O código de coleta e processamento é o mesmo nos dois casos.

### Estrutura do código

| Arquivo | Responsabilidade |
|---|---|
| [app/main.py](app/main.py) | Laço principal: agendamento, comandos, controle de falhas |
| [app/config.py](app/config.py) | Lê o `.env` (segredos) e o `config.yaml` (parâmetros) e valida tudo na partida |
| [app/fonte.py](app/fonte.py) | Requisição HTTP com autenticação, timeout e retentativas |
| [app/processamento.py](app/processamento.py) | Validação e transformação do JSON (normalização, classificação, agregação) |
| [app/analise.py](app/analise.py) | Regras de alerta e comparação com o evento de referência |
| [app/mensagens.py](app/mensagens.py) | Texto das mensagens (apresentação separada da lógica) |
| [app/telegram.py](app/telegram.py) | Envio de mensagens e leitura de comandos (só do chat autorizado) |
| [app/banco.py](app/banco.py) | Histórico em SQLite |
| [simulador/](simulador/) | API falsa da Cheers + reencenação das vendas |
| [scripts/demo.py](scripts/demo.py) | Controla o simulador na apresentação (pico, falhas, avançar dias) |
| [scripts/salvar_referencia.py](scripts/salvar_referencia.py) | Salva um evento real encerrado como referência para os próximos |
| [scripts/limpar_telegram.py](scripts/limpar_telegram.py) | Apaga a conversa com o bot (até 48h) para começar uma demonstração limpa |
| [tests/](tests/) | Testes automatizados (pytest) |

### Como o projeto atende aos requisitos da disciplina

| # | Requisito | Onde está |
|---|---|---|
| 1 | Motor de automação em Python | Todo o projeto: `requests`, `FastAPI`, `sqlite3` |
| 2 | 2+ integrações em rede | API HTTPS do painel Cheers (ou o simulador) + Telegram Bot API + banco SQLite |
| 3 | Manipulação de dados estruturados | JSON da API → validação, normalização (regex), classificação, agregação por setor e categoria, detecção de virada de lote e projeção. Regras em **YAML** (`config.yaml`) |
| 4 | Autenticação e credenciais | Bearer Token na Cheers e no simulador, token do bot do Telegram. Tudo no `.env` (fora do Git), com `.env.example` documentado |
| 5 | Gatilho e saída | Agendamento periódico + comandos via Telegram (*long polling*) → mensagens formatadas e registros no SQLite |
| 6 | Tratamento de erros | Timeout, 3 tentativas com *backoff*, tratamento separado de 401/403, 4xx e 5xx, validação do formato do JSON, alerta após N falhas seguidas e aviso quando volta ao normal |

---

## 3. Tecnologias e APIs utilizadas

- **Python 3.12+**
- **requests**: cliente HTTP (Cheers, Telegram)
- **FastAPI + Uvicorn**: servidor do simulador
- **PyYAML** e **python-dotenv**: configuração e segredos
- **SQLite** (`sqlite3`, já vem com o Python): histórico de coletas e alertas
- **pytest**: testes automatizados
- **Docker / Docker Compose**: execução contínua em servidor ou homelab
- **Protocolos:** HTTPS/REST, JSON, autenticação Bearer Token, *long polling*

**Serviços integrados**

| Serviço | Uso | Autenticação |
|---|---|---|
| Painel do organizador Cheers (`dashboard-info`) | Vendas por lote, faturamento, vendas por dia | `Authorization: Bearer <token de sessão>` |
| [Telegram Bot API](https://core.telegram.org/bots/api) | `sendMessage`, `getUpdates`, `setMyCommands` | Token do bot na URL |

> ⚠️ A API da Cheers usada aqui é a mesma que o próprio painel do organizador usa, mas não é documentada. O projeto acessa **somente os dados do próprio organizador, com a sua própria sessão**, uma vez a cada 10 minutos (o mesmo que deixar o painel aberto). Como ela pode mudar sem aviso, o processamento **valida o formato** da resposta e avisa no Telegram se algo mudar.

---

## 4. Pré-requisitos e como executar

**Pré-requisitos:** Python 3.12+ (ou Docker) e uma conta no Telegram.

### 4.1. Clonar e instalar

```bash
git clone https://github.com/joaopedro-ssilva/monitor-cheers.git
cd monitor-cheers

python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate

pip install -r requirements.txt
```

### 4.2. Criar o bot do Telegram

1. No Telegram, fale com o **@BotFather**, envie `/newbot` e escolha um nome. Ele te entrega o **token**.
2. Abra a conversa com o seu bot e envie `/start`.
3. Descubra o seu **chat id**: abra `https://api.telegram.org/bot<TOKEN>/getUpdates` no navegador e procure `"chat":{"id": ...}`.

### 4.3. Configurar o `.env`

```bash
cp .env.example .env
```

Preencha `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` e um `SIMULADOR_TOKEN` aleatório:

```bash
python -c "import secrets; print(secrets.token_urlsafe(24))"
```

Os parâmetros não secretos (intervalos, metas, setores) ficam no [config.yaml](config.yaml).

### 4.4. Rodar com o simulador (demonstração)

Em dois terminais:

```bash
# Terminal 1: API simulada
python -m simulador.servidor

# Terminal 2: monitor
python -m app.main
```

Para controlar a simulação:

```bash
python scripts/demo.py estado          # dia simulado e totais
python scripts/demo.py avancar 15      # pula 15 dias de vendas
python scripts/demo.py pico 40         # vende 40 ingressos de uma vez
python scripts/demo.py falha erro500   # API fora do ar (erro500 | timeout | token | formato)
python scripts/demo.py falha nenhuma   # volta ao normal
```

### 4.5. Rodar com a Cheers real

1. Entre no painel do organizador da Cheers e abra o DevTools (**F12**) → aba **Network** → filtro **Fetch/XHR**.
2. Recarregue a página e clique na requisição `dashboard-info?event=...`.
3. No `.env`, preencha:
   - `CHEERS_BASE_URL`: a *Request URL* sem o `/dashboard-info?event=...` do final;
   - `CHEERS_EVENT_ID`: o número que aparece em `event=`;
   - `CHEERS_AUTH_VALUE`: o valor do cabeçalho `Authorization` (`Bearer eyJ...`).
4. Troque `FONTE=cheers` no `.env`, ajuste o nome e a data do evento em `config.yaml` (`modos.cheers.evento`) e rode `python -m app.main`.

Quando o token de sessão expirar, o bot avisa no Telegram (🔑) e basta colar um novo no `.env`.

**Comparar com o evento anterior:** depois que um evento acabar, salve-o como referência:

```bash
python scripts/salvar_referencia.py --nome "La Noche Latina" --data 2026-11-27
```

Depois aponte `referencia:` no `config.yaml` para o arquivo gerado.

### 4.6. Rodar com Docker (servidor ou homelab)

```bash
docker compose up -d --build           # simulador + monitor
docker compose up -d --build monitor   # só o monitor (com FONTE=cheers)
docker compose logs -f monitor
```

O container reinicia sozinho se cair (`restart: unless-stopped`) e o banco fica em `./dados`.

### 4.7. Testes

```bash
pytest
```

---

## 5. Demonstração (resultados)

**Alertas e resumo recebidos no Telegram** (simulação, 4 dias antes do evento):

![Alertas e resumo no Telegram](docs/img/telegram-alertas.png)

<!-- Print da resiliencia (alerta de falha + recuperacao):
![Falha e recuperação](docs/img/falha.png)
-->

Exemplos das mensagens em texto:

**Resumo periódico** (simulação, 3 dias antes do evento):

```
📊 Resumo — Festa Latina (simulação)
⏳ Faltam 3 dias

🎟️ 497 ingressos pagos (+2 desde o último resumo)
🎁 10 cortesias · 🥤 18 produtos
💰 R$ 15.975,00 · ticket médio R$ 30,43
📍 PISTA 360 (72%) · MEZANINO 137 (28%)
🏆 PISTA ESTUDANTE 213 · MEZANINO ESTUDANTE 88 · PISTA FEMININO 57
🎯 Meta 900: 55%

📈 vs Festa Latina (exemplo): +25%
vendas totais até ontem (com cortesias e produtos): 508 agora × 408 no anterior
🔮 Projeção no ritmo do anterior: ~979 vendas
```

**Alertas:**

```
🔄 Virada de lote
PISTA FEMININO agora no 4º LOTE PISTA
3º LOTE PISTA fechou com 32 vendidos
```
```
🔥 Pico de vendas!
+42 ingressos em 16 s
```
```
🎯 Passou de 500 ingressos vendidos!
```

**Resiliência** (API fora do ar e depois de volta):

```
WARNING app.fonte: Tentativa 1/3 falhou: HTTP 500 (erro no servidor)
WARNING app.fonte: Tentativa 2/3 falhou: HTTP 500 (erro no servidor)
WARNING app.fonte: Tentativa 3/3 falhou: HTTP 500 (erro no servidor)
ERROR   monitor: Coleta falhou (3 seguida(s)): sem resposta apos 3 tentativas: HTTP 500
INFO    monitor: Coleta OK: 478 ingressos | R$ 15.170,00 | 1 alerta(s)
```
→ no Telegram: `⚠️ Não consigo acessar as vendas` e depois `✅ Coleta normalizada depois de 3 falha(s).`

**Validação com dados reais:** com `FONTE=cheers`, o monitor reproduz exatamente o total vendido, o faturamento e o ticket médio do painel de um evento real encerrado, e ainda separa ingressos pagos, cortesias e produtos (copos), divisão que o painel não mostra.

---

## 6. Melhorias futuras (roadmap)

- [ ] **Login automático na Cheers:** renovar o token de sessão sozinho com e-mail e senha do `.env`, sem colar o token manualmente.
- [ ] **Alertas de portaria no dia do evento:** usar o segundo número de cada lote (provavelmente os check-ins) para avisar "70% do público já entrou" e mostrar o ritmo de entrada por hora.
- [ ] **Servidor MCP:** expor os dados de vendas para assistentes de IA, para perguntar em linguagem natural ("quanto vendi do 2º lote de pista?").

---

## 🔒 Segurança

- Nenhum token ou senha no código: tudo no `.env`, que está no `.gitignore`.
- O bot só responde ao `TELEGRAM_CHAT_ID` configurado. Mensagens de qualquer outra pessoa são ignoradas e registradas no log.
- O token do Telegram faz parte da URL da API, então os logs **nunca** mostram URLs nem o texto completo das exceções de rede.
- O simulador compara tokens em tempo constante (`secrets.compare_digest`).
- Respostas reais da API (`amostras/`) e referências de eventos reais (`dados/referencias/`) ficam fora do Git. O `dados/evento_exemplo.json` versionado é **anonimizado**: nomes e ids trocados e quantidades com ±20% de variação.
