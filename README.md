# Elyder

Assistente de voz desktop: você fala ou digita, ele responde em voz e lembra da
conversa entre uma abertura e outra. A interface é uma conversa no centro, com o orb
de voz junto do campo de mensagem. A estrutura conversacional segue a do Jarvis, portada para os contratos daqui.

```text
microfone / texto ─► Assistant ─► VoiceProvider (Gemini Live) ─► alto-falante
                       │  │  ▲
                       │  │  └── recall_memory ─► MemoryProvider (fake → Sofias Memory)
                       │  └───── ConversationStore (data/conversation.json: turnos + handle)
                       ▼
                  HudBridge ─► window.hud.* ─► frontend/ (Vue 3 + Vite, dentro do pywebview)
```

## Rodar (Windows)

Use **Python 3.13**. O pywebview no Windows depende do pythonnet, e não confirmei suporte ao 3.14.

```powershell
py -3.13 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
cd frontend; npm install; npm run build; cd ..   # Node 20+, uma vez e a cada mudança na UI
py main.py
```

Digite e tecle Enter (Shift+Enter quebra linha), ou ligue o microfone no orb ou com
Espaço fora do campo; Espaço de novo quando terminar de falar.
Na primeira vez, a janela pede a chave da API do Gemini (aistudio.google.com/apikey).
Ela é testada e guardada no Cofre de Credenciais do Windows, não em arquivo. Dá para
trocar ou remover a chave depois, na aba **Chave** do painel.

### Configurações

A engrenagem no cabeçalho abre a janela de **Configurações**, organizada por dono:

- **Global** (o app inteiro):
  - **Tema:** escuro, claro ou o do Windows.
  - **Idioma:** português ou inglês, na tela e na conversa. O assistente reconecta
    (2 a 3 s) mantendo a conversa.
  - **Áudio:** microfone (com barra de nível do microfone em uso), alto-falante e
    "Silenciar o microfone enquanto o assistente fala". O aparelho é guardado pelo nome;
    se ele não estiver conectado, o app usa o padrão do sistema e avisa.
- **Assistente:**
  - **Identidade:** o nome do assistente e o seu;
  - **Voz:** vozes do idioma e as clássicas, com filtros e amostra ("Ouvir");
  - **Modelo:** modelos de conversa ao vivo da conta;
  - **Conversa:** **Limpar conversa** pede confirmação, apaga as mensagens e começa uma
    sessão do zero (as memórias ficam);
  - **Chave:** trocar (testa antes) ou remover a chave da API do Gemini.

Cada item tem o próprio **Desfazer/Aplicar**: nada muda antes de aplicar. Sair do item,
ou fechar a janela, com mudança pendente pergunta antes (continuar editando, descartar ou
aplicar). O Global aplica na ordem tema → áudio → idioma; se um passo falhar, o que veio
antes continua valendo. No Assistente, o assistente reconecta mantendo a conversa e, se a
configuração nova falhar, volta à anterior. Limpar conversa e trocar a chave agem na hora.

As vozes nativas (por idioma) só funcionam no modelo Gemini 4 Live; nos outros elas
aparecem desativadas, com um atalho para trocar de modelo.

As configurações ficam em `data/elyder.db` (SQLite) e a chave no Cofre do Windows
(ADR 0004). Não existe `.env`: tudo se ajusta pela tela. As flags de desenvolvedor
(`ELYDER_UI_DEV`, `ELYDER_UI_DEV_URL`, `ELYDER_LOG`, `ELYDER_DEBUG`) são variáveis de
ambiente do terminal, por exemplo `$env:ELYDER_LOG="DEBUG"; py main.py`.

O banco, o cache de vozes e modelos (24 h) e as amostras de voz (`data/cache/`,
`data/voice_samples/`) ficam fora do git.

### Mexer na interface

```powershell
cd frontend; npm run dev          # servidor do Vite em localhost:5173
```

Com `$env:ELYDER_UI_DEV=1` no terminal, `py main.py` abre a janela nesse servidor e cada
arquivo salvo aparece na hora. Aberto direto no navegador, o front roda em modo
demonstração (responde sozinho, sem Python). `npm run lint`, `npm run format` e
`npm test` (Vitest) ficam em `frontend/`.

## Estrutura

Organizada no estilo do Jarvis (pastas por responsabilidade), dentro do pacote `elyder`.

| Caminho | Papel |
|---|---|
| `main.py` | Ponto de entrada: carrega `Settings`, monta as peças, abre a janela. `--mic` testa o microfone. |
| `elyder/config.py` | Monta o `Settings`: preferências do banco (ou padrão), chave do Cofre e flags de dev das variáveis de ambiente. |
| `elyder/settings_db.py` | `data/elyder.db`: valida e grava as configurações. |
| `elyder/api_key.py` | Chave da API no Cofre do Windows (`keyring`): ler, guardar, apagar, testar. |
| `elyder/providers/gemini_catalog.py` | Lista modelos e vozes (com cache) e gera as amostras de voz. |
| `elyder/core/assistant.py` | Orquestrador e máquina de estados (idle → listening → thinking → speaking); texto, turnos e retomada. |
| `elyder/core/contracts.py` | Eventos de voz, `VoiceProvider`, `MemoryProvider`. Tudo trocável passa por aqui. |
| `elyder/core/action_loader.py` | Descobre `elyder/actions/*.py`, valida e despacha as ferramentas do modelo. |
| `elyder/core/prompt.py` + `prompts/system.<idioma>.md` | Instrução de sistema por idioma: identidade, data/hora e, sem handle, o histórico. |
| `elyder/core/audio.py` | Mic 16 kHz / alto-falante 24 kHz, PCM16, nível RMS. |
| `elyder/actions/` | Uma ação por arquivo (hoje: `recall_memory`). |
| `elyder/providers/gemini_live.py` | Único arquivo que conhece o SDK do Gemini. |
| `elyder/memory/conversation.py` | Conversa persistente: turnos e handle em `data/conversation.json`. |
| `elyder/memory/fake.py` + `data/memories.json` | Memória de exemplo até o Sofias Memory. O JSON é local (fora do git); sem ele, começa vazia. |
| `elyder/gui/bridge.py` | Python → JS numa thread própria; nível de áudio coalescido a ~25 Hz. |
| `elyder/gui/window.py` | Janela pywebview: carrega o build (ou o Vite em dev), ícone, API exposta ao JS e thread da voz. |
| `frontend/` | Interface em Vue 3 + Vite + Element Plus, com as convenções do breeze-element-plus (ADR 0002). |
| `frontend/src/bridge.js` | Recebe `window.hud.*` do Python e chama `window.pywebview.api.*`. |
| `frontend/src/Stores/chat.js` | Estado da tela (Pinia): mensagens, dias, voz, conexão. |
| `frontend/src/Stores/settings.js` | Configurações: aplicadas × pendentes, catálogo e amostras. |
| `frontend/src/Components/` | Um componente por peça: cabeçalho, mensagens, orb, campo, faixas de estado. |

## Ações (ferramentas do modelo)

Cada arquivo em `elyder/actions/` com um dicionário `TOOL` vira uma ferramenta, no mesmo
formato do Jarvis — sem mexer no orquestrador:

```python
def minha_acao(parameters, memory, hud):   # recebe só o contexto que declarar
    return {"resultado": "..."}            # dict ou texto; pode ser async

TOOL = {
    "name": "minha_acao",
    "description": "o que o modelo lê para decidir chamar",
    "parameters": {"type": "object", "properties": {...}, "required": [...]},
    "handler": minha_acao,
}
```

Arquivo com erro ou `TOOL` inválido é ignorado com aviso no log; o app sobe mesmo assim.
Contexto disponível: `memory`, `hud`, `conversation`. Handlers síncronos rodam numa
thread, então uma ação lenta não trava o áudio.

## Contrato da interface (`window.hud`)

`setState('idle'|'listening'|'thinking'|'speaking')`, `setLevel(0..1)`,
`chat(id, role, text, final, via)` (mesma id atualiza a mesma mensagem; `via` é
`voice` ou `text`), `setHistory([{role,text,ts,via}])`,
`setConnection('connecting'|'connected'|'reconnecting'|'error', detalhe)`,
`notify(tipo, texto, título)`. `transcript`, `setMemories`, `focus`, `recall` e
`dimRecall` ficaram do HUD antigo e hoje não fazem nada.

## Como a conversa continua depois de fechar

Igual ao Jarvis: o servidor manda handles de retomada, que ficam salvos com os turnos.
Ao abrir, se o handle ainda vale (~2 h), a sessão continua no servidor; se não houver
handle ou ele for recusado, a sessão nova recebe as últimas 24 mensagens no prompt,
marcadas como dado e não como instrução. A conversa fica em texto puro em
`data/conversation.json` (fora do git); apague o arquivo para começar do zero.

## Limitações conhecidas (de propósito, por enquanto)

- **Eco:** sem cancelamento de eco. Com "Silenciar o microfone enquanto o assistente
  fala" ligado (padrão), você não consegue interromper falando. Com fone, desligue em Configurações → Global → Áudio.
- **Nomes de aparelhos cortados:** o Windows (MME) corta os nomes em 31 caracteres.
- **Memória fake:** busca por palavras. Trocar por um adapter do Sofias Memory
  que implemente `all()` e `search()`.

## Testes

```powershell
pip install pytest
pytest -q
cd frontend; npm test; npm run lint:check
```
