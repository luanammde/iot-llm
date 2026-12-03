# Sistema IoT Inteligente com Agente LLM

Projeto da Unidade III (IoT). Integra **Home Assistant + MQTT + WhatsApp + um agente LLM com ferramentas (tool calling)**. O usuário conversa em linguagem natural pelo WhatsApp ("Tá quente aí? Liga o ventilador se passar de 28°"), o agente consulta os sensores reais, decide quais ferramentas chamar e age dentro de limites de segurança. As regras críticas (alerta de 30 °C) ficam em automações determinísticas do Home Assistant, sem depender do modelo.

## O que o sistema faz

- **Sensor virtual** publica temperatura e umidade em MQTT, com 4 cenários: `normal`, `onda_calor`, `queda_umidade`, `falha_sensor`. Também simula os atuadores (ventilador, lâmpada, bomba); ligar o ventilador reduz a temperatura.
- **Dashboard no Home Assistant** com 3 telas: visão geral (gauges), controles (dispositivos e cenário) e histórico (3 h e 24 h).
- **Automações fixas (sem LLM):** temperatura ≥ 30 °C e falha do sensor geram alerta no WhatsApp.
- **Bot WhatsApp** (Node.js, `whatsapp-web.js`): ponte entre WhatsApp e MQTT (`bot/entrada` e `bot/saida`).
- **Agente LLM** (Python + Ollama) com 5 ferramentas e camada de segurança.
- **Desafios de criatividade:** resumo diário inteligente (18h ou `/resumo`) e análise comparativa de modelos (Hermes 3 8B vs Qwen 2.5 7B).

## Arquitetura

```mermaid
flowchart LR
    S["Sensor virtual<br/>(Python)"] -- "MQTT casa/..." --> B[("Broker Mosquitto<br/>(add-on do HA)")]
    B <--> HA["Home Assistant<br/>dashboard, histórico, automações"]
    HA -- "bot/saida (alertas)" --> B
    B <-- "bot/entrada / bot/saida" --> BOT["Bot WhatsApp<br/>(Node.js)"]
    BOT <--> WA(("WhatsApp"))
    B <-- "bot/entrada / bot/saida<br/>casa/+/set, casa/+/state" --> AG["Agente (Python)<br/>tools + segurança + auditoria"]
    AG <-- "tool calling" --> LLM["Ollama<br/>Hermes 3 / Qwen 2.5"]
    AG -- "API REST (histórico)" --> HA
```

| Componente | Onde roda | Função |
|---|---|---|
| Home Assistant + Mosquitto | VM (UTM) | Broker, entidades, dashboard, histórico, automações |
| `simulador/sensor.py` | Mac | Sensor e atuadores virtuais, cenários |
| `bot/index.js` | Mac | Ponte WhatsApp ⇄ MQTT (sem lógica de decisão) |
| `agente/agent.py` | Mac | Interpreta mensagens, chama ferramentas, responde |
| Ollama | Mac | Executa o modelo de linguagem localmente |

### Tópicos MQTT

| Tópico | Quem publica | Para quê |
|---|---|---|
| `casa/sala/temperatura`, `casa/sala/umidade` | Simulador | Leituras |
| `casa/sensor/status` | Simulador | `online` / `offline` (disponibilidade) |
| `casa/<dispositivo>/set` | HA, agente | Comando `ON` / `OFF` |
| `casa/<dispositivo>/state` | Simulador (retained) | Estado atual |
| `casa/simulador/cenario` e `/set` | Simulador / HA | Cenário ativo |
| `bot/entrada` | Bot | Mensagem recebida do WhatsApp |
| `bot/saida` | HA, agente | Mensagem a ser enviada pelo WhatsApp |

## Estrutura do repositório

```
.
├── agente/            agent.py (agente + ferramentas + segurança), comparar_modelos.py
├── bot/               index.js (ponte WhatsApp ⇄ MQTT), package.json
├── simulador/         sensor.py (sensor e atuadores virtuais)
├── homeassistant/     dashboard.yaml, automations.yaml (exportados)
├── docs/              comparacao_modelos.md, documento técnico
├── requirements.txt   dependências Python
└── .env.example       modelo das variáveis de ambiente
```

## Pré-requisitos

- Home Assistant OS (usei numa VM no UTM, rede *Shared Network*) com o add-on **Mosquitto broker** e a integração **MQTT**.
- Um usuário no HA para o MQTT (ex.: `mqtt_user`) e um **token de acesso de longa duração** (Perfil → Segurança).
- Python 3.10+ e Node.js 18+.
- [Ollama](https://ollama.com) com um modelo que suporte tool calling:
  ```bash
  ollama pull qwen2.5:7b      # modelo padrão (melhor resultado na comparação)
  ollama pull hermes3:8b      # alternativa
  ```
- Google Chrome instalado (o bot usa o Chrome do sistema se existir; senão o Chromium do Puppeteer).

## Instalação

```bash
git clone <URL_DO_REPOSITORIO> iot-llm && cd iot-llm

# Python
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# Node
cd bot && npm install && cd ..

# Configuração
cp .env.example .env     # edite com seus valores (o .env NÃO é versionado)
```

Variáveis do `.env`:

| Variável | Descrição |
|---|---|
| `MQTT_HOST`, `MQTT_PORT` | IP da VM do HA e porta do Mosquitto (1883) |
| `MQTT_USER`, `MQTT_PASS` | Usuário e senha do MQTT (usuário criado no HA) |
| `AUTHORIZED` | ID(s) do WhatsApp autorizado(s), separados por vírgula (veja abaixo) |
| `HA_URL`, `HA_TOKEN` | URL do HA (com porta 8123) e token de longa duração |
| `MODEL` | Modelo do Ollama (`qwen2.5:7b` ou `hermes3:8b`) |
| `HORA_RESUMO` | Hora do resumo diário (`HH:MM`, padrão `18:00`) |
| `MAX_MSG_MIN` | Limite de mensagens por minuto por usuário no agente (padrão 5) |

### Configurar o Home Assistant

1. Importe `homeassistant/dashboard.yaml`: *Configurações → Painéis → Adicionar painel → Editor de configuração bruto*.
2. Crie as automações de `homeassistant/automations.yaml` (*Automações → Editar em YAML*). **Troque o ID de destino** `5584999999999@c.us` pelo seu `AUTHORIZED`.
3. Rode o simulador uma vez: as entidades aparecem sozinhas por **MQTT Discovery**. Confira os `entity_id` em *Configurações → Entidades*; se forem diferentes, ajuste o dashboard, as automações e o dicionário `SENSORES` em `agente/agent.py`.

## Execução (cada item em um terminal)

```bash
# 1. Ollama aberto (app na barra de menu) e VM do HA ligada

# 2. Simulador
source venv/bin/activate && cd simulador && python sensor.py

# 3. Bot do WhatsApp
cd bot && node index.js

# 4. Agente
source venv/bin/activate && cd agente && python agent.py
```

### Descobrir o ID do WhatsApp (`AUTHORIZED`)

O bot funciona **no chat "Mensagem para você"** (conversa consigo mesmo) da conta que escaneou o QR Code. Só mensagens enviadas por essa conta nesse chat chegam ao agente.

1. Deixe `AUTHORIZED=` vazio e rode `node index.js`. Escaneie o QR (*WhatsApp → Aparelhos conectados*).
2. No WhatsApp, abra o chat com você mesmo e envie "oi".
3. O terminal mostra `[DESCOBERTA] Seu ID de chat próprio é: ...`. Copie esse valor (pode ser `@c.us` ou `@lid`) para `AUTHORIZED` no `.env` e reinicie o bot.

## Como usar

**Comandos diretos (não passam pelo LLM, funcionam mesmo com o modelo fora do ar):**

| Comando | Ação |
|---|---|
| `/status` | Últimas leituras e estado dos dispositivos |
| `/ligar <dispositivo>` / `/desligar <dispositivo>` | Dispositivos: `ventilador`, `lampada`, `bomba` |
| `/resumo` | Gera o resumo do dia sob demanda |

**Linguagem natural (agente LLM), exemplos:**

- "Tá quente aí? Liga o ventilador se passar de 28°"
- "Como foi a temperatura nas últimas 3 horas?"
- "Me avisa quando a umidade cair abaixo de 40%"
- "O que está ligado em casa?"
- "Liga a bomba por 5 minutos" → pede confirmação; responda `SIM` em até 60 s

### Ferramentas do agente

| Ferramenta | O que faz | Fonte dos dados |
|---|---|---|
| `ler_sensor(nome)` | Temperatura ou umidade atual (recusa dado com mais de 30 s) | MQTT |
| `consultar_historico(sensor, horas)` | Média, mínimo, máximo e tendência | API REST do HA |
| `controlar_dispositivo(nome, acao, minutos)` | Liga/desliga ventilador, lâmpada ou bomba | Publica em `casa/<nome>/set` |
| `criar_alerta(sensor, condicao, valor)` | Limiar personalizado (acima/abaixo), salvo em `alertas.json` | Vigia em segundo plano |
| `listar_dispositivos()` | Estado dos dispositivos | `casa/+/state` (retained) |

## Segurança e boas práticas

| Medida | Implementação |
|---|---|
| Números autorizados | O bot só aceita mensagens enviadas pela própria conta no chat próprio (`fromMe` + `AUTHORIZED`) e só envia para IDs autorizados; o agente filtra de novo (`AUTH`) e **audita** tentativas bloqueadas. Mensagens de outros números são descartadas e logadas como `[IGNORADO]` |
| Allowlist de ações | O agente só executa as 5 ferramentas de `FUNCS`; nomes de dispositivos e sensores vêm de dicionários fixos; **os tópicos MQTT são montados pelo código** (`casa/{nome}/set`), o modelo nunca escolhe o tópico |
| Confirmação | Ações sensíveis (ligar a bomba) exigem `SIM` em 60 s. A confirmação é tratada **pelo código**, não pelo LLM |
| Limites | Bomba: máximo de 10 min (timer do agente) e failsafe de 15 min no próprio dispositivo; no máximo `MAX_MSG_MIN` mensagens/min por usuário (agente) e 8 mensagens/min enviadas (bot) |
| Log de auditoria | `agente/audit.jsonl`: quem pediu, o pedido, a ferramenta e os argumentos que o modelo escolheu, e o resultado |
| Fallback | Se o LLM falhar (timeout de 90 s), o agente avisa e os comandos `/` continuam; as automações do HA seguem independentes |
| Segredos | `.env`, `.wwebjs_auth/` e logs estão no `.gitignore`; só `.env.example` é versionado |

### Aviso sobre o `whatsapp-web.js`

É uma biblioteca **não oficial**: automatiza o WhatsApp Web e pode violar os termos de uso, com risco de bloqueio do número. Mitigações adotadas: uso apenas do chat próprio, limite de envio, prevenção de loop (mensagens do bot começam com 🤖 ou ⚠️ e são ignoradas na entrada) e pasta de sessão fora do Git. Em produção, o recomendado é a API oficial (WhatsApp Business Platform) e um número dedicado.

## Desafios de criatividade

1. **Resumo diário inteligente:** às 18h (`HORA_RESUMO`) o agente busca o histórico de 24 h no HA e pede ao LLM, **sem ferramentas**, um resumo de 3 a 4 frases. Se o modelo falhar, envia os números crus. Também disponível por `/resumo`.
2. **Análise comparativa de modelos:** `agente/comparar_modelos.py` roda 15 comandos em dois modelos e confere se a ferramenta e os argumentos escolhidos estão corretos.

```bash
cd agente && python comparar_modelos.py hermes3:8b qwen2.5:7b
```

| Modelo | Acertos | Tempo médio |
|---|---|---|
| hermes3:8b | 12/15 | 1,7 s |
| qwen2.5:7b | 13/15 | 1,5 s |

Os dois erraram os pedidos de dispositivos inexistentes ("Liga o ar condicionado"). Isso não vira ação, porque a allowlist em `executar()` e `controlar_dispositivo()` rejeita nomes fora da lista: o erro é do modelo, mas a segurança está no código. O Hermes também errou o exemplo central do enunciado ("Tá quente aí?"), o que pesou na escolha do Qwen como padrão. Detalhes em `docs/comparacao_modelos.md`.

## Limitações

- Sensor simulado (não há hardware físico).
- Modelos de 7–8B às vezes erram a escolha da ferramenta; a validação no código impede ações inválidas, mas a resposta pode ficar confusa.
- Autenticação baseada no chat próprio do WhatsApp; não há PIN ou segundo fator.
- A comparação de modelos usa 15 casos e mede só a primeira chamada de ferramenta.

## Uso responsável de IA

Utilizei assistentes de IA (Claude e Gemini) de forma pontual como apoio técnico nas etapas de maior complexidade de integração e sintaxe específica do projeto. O suporte foi concentrado na implementação da ponte em Node.js com a biblioteca não oficial whatsapp-web.js, envolvendo a configuração do Puppeteer com o Chrome local, o tratamento de eventos assíncronos (message_create), a identificação do chat próprio (@lid) e o controle de prevenção de loops. Além da estruturação do esquema JSON de function calling do Ollama e da formatação visual da documentação em Markdown. Toda a arquitetura desacoplada via MQTT, a configuração do Home Assistant e do broker Mosquitto, a modelagem dos cenários de simulação, a definição das camadas de segurança determinísticas (allowlists, confirmação em código, limites de taxa/tempo e log de auditoria), a bateria de testes, a análise comparativa entre os modelos (hermes3:8b e qwen2.5:7b) foram conduzidos e validados por mim.