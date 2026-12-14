# Elyder

Assistente de voz desktop com HUD orbital e painel de conversa: você fala ou
digita, ele responde em voz, mostra no HUD quais memórias usou e lembra da conversa
entre uma abertura e outra. A estrutura conversacional segue a do Jarvis, portada para os contratos daqui.

```text
microfone / texto ─► Assistant ─► VoiceProvider (Gemini Live) ─► alto-falante
                       │  │  ▲
                       │  │  └── recall_memory ─► MemoryProvider (fake → Sofias Memory)
                       │  └───── ConversationStore (data/conversation.json: turnos + handle)
                       ▼
                  HudBridge ─► window.hud.* (ui/hud.html: HUD + painel de chat, pywebview)
```

## Rodar (Windows)

Use **Python 3.13**. O pywebview no Windows depende do pythonnet, e não confirmei suporte ao 3.14.

```powershell
py -3.13 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      # preencha GEMINI_API_KEY
py main.py
```

Digite no painel à direita e tecle Enter, ou ligue o microfone (botão MIC, espaço
fora do campo de texto ou duplo clique no núcleo).
Pergunte algo como *"o que falta pro lançamento do app?"*: o modelo chama
`recall_memory` e o HUD acende as memórias e as conexões com o score.

Abrir `ui/hud.html` direto no navegador mostra o HUD em modo simulação.

## Estrutura

Organizada no estilo do Jarvis (pastas por responsabilidade), dentro do pacote `elyder`.

| Caminho | Papel |
|---|---|
| `main.py` | Ponto de entrada: carrega `Settings`, monta as peças, abre a janela. `--mic` testa o microfone. |
| `elyder/config.py` | Lê o `.env` num `Settings` imutável. |
| `elyder/core/assistant.py` | Orquestrador e máquina de estados (idle → listening → thinking → speaking); texto, turnos e retomada. |
| `elyder/core/contracts.py` | Eventos de voz, `VoiceProvider`, `MemoryProvider`. Tudo trocável passa por aqui. |
| `elyder/core/action_loader.py` | Descobre `elyder/actions/*.py`, valida e despacha as ferramentas do modelo. |
| `elyder/core/prompt.py` + `prompts/system.md` | Instrução de sistema: identidade, data/hora e, sem handle, o histórico. |
| `elyder/core/audio.py` | Mic 16 kHz / alto-falante 24 kHz, PCM16, nível RMS. |
| `elyder/actions/` | Uma ação por arquivo (hoje: `recall_memory`). |
| `elyder/providers/gemini_live.py` | Único arquivo que conhece o SDK do Gemini. |
| `elyder/memory/conversation.py` | Conversa persistente: turnos e handle em `data/conversation.json`. |
| `elyder/memory/fake.py` + `data/memories.json` | Memória de exemplo até o Sofias Memory. O JSON é local (fora do git); sem ele, começa vazia. |
| `elyder/gui/bridge.py` | Python → JS numa thread própria; nível de áudio coalescido a ~25 Hz. |
| `elyder/gui/window.py` | Janela pywebview, API exposta ao JS e thread da voz. |
| `ui/hud.html` | Interface atual (será trocada pela de Vue em `frontend/`). |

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

## Contrato do HUD (`window.hud`)

`setState('idle'|'listening'|'thinking'|'speaking')`, `setLevel(0..1)`,
`transcript(role, text, final)`, `setMemories([{id,label,o,k,a}])`,
`focus(id)`, `recall([{from,to,score}])`, `dimRecall()`, `clearRecall()`,
`chat(id, role, text, final)` (mesma id atualiza a mesma mensagem), `setHistory([{role,text,ts}])`.

## Como a conversa continua depois de fechar

Igual ao Jarvis: o servidor manda handles de retomada, que ficam salvos com os turnos.
Ao abrir, se o handle ainda vale (~2 h), a sessão continua no servidor; se não houver
handle ou ele for recusado, a sessão nova recebe as últimas 24 mensagens no prompt,
marcadas como dado e não como instrução. A conversa fica em texto puro em
`data/conversation.json` (fora do git); apague o arquivo para começar do zero.

## Limitações conhecidas (de propósito, por enquanto)

- **Eco:** sem cancelamento de eco. Com `ELYDER_HALF_DUPLEX=1` o mic fica mudo
  enquanto o Elyder fala (você não consegue interromper). Com fone, use `0`.
- **Memória fake:** busca por palavras. Trocar por um adapter do Sofias Memory
  que implemente `all()` e `search()`.

## Testes

```powershell
pip install pytest
pytest -q
```
