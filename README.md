# Elyder

Assistente de voz desktop: você fala ou digita, ele responde em voz e lembra da
conversa entre uma abertura e outra. A interface é uma conversa no centro, com o orb
de voz junto do campo de mensagem. A estrutura conversacional segue a do Jarvis, portada para os contratos daqui.

```text
microfone / texto ─► Assistant ─► VoiceProvider (Gemini Live) ─► alto-falante
                       │  │  ▲
                       │  │  └── recall_memory / remember_fact / correct_fact / forget_fact ─► MemoryRouter ─► Sofias Memory (ou sem memória)
                       │  └───── ConversationStore (data/conversation.json: turnos + handle)
                       │              └── SessionSync ─► Sofias Memory Session (com a chave da conversa ligada)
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
    sessão do zero (as memórias ficam). A chave **Guardar a conversa no Sofias Memory**
    (desligada por padrão; pede confirmação; exige a conexão) manda o texto das falas para uma
    Session por conversa. Com ela ligada, o servidor é a fonte: o arquivo local vira cópia e
    fila, o que não subiu vai depois, e a conversa volta do servidor se o arquivo sumir.
    Desligar arquiva a Session; **Apagar conversas do servidor** apaga de verdade todas as do
    Elyder (só com servidor que anuncia `sessions.delete`). Exige um Sofias Memory com
    `contracts.sessions == "1"`;
  - **Chave:** trocar (testa antes) ou remover a chave da API do Gemini.
- **Conexões:**
  - **Sofias Memory:** endereço e chave da memória de longo prazo. **Testar e salvar** só
    grava se o servidor oferecer a Cognitive Memory v1; a chave vai só para o Cofre do
    Windows (entrada própria) e nunca volta para a tela. **Remover** apaga a chave do Cofre
    e o assistente fica sem memória. Conexões não tem Desfazer/Aplicar: cada aba age na hora.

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
| `elyder/actions/` | Uma ação por arquivo (hoje: `recall_memory`, `remember_fact`, `correct_fact` e `forget_fact`). |
| `elyder/providers/gemini_live.py` | Único arquivo que conhece o SDK do Gemini. |
| `elyder/memory/conversation.py` | Conversa persistente: turnos e handle em `data/conversation.json`. |
| `elyder/memory/sofias.py` | Cliente do Sofias Memory (Cognitive Memory v1): sem redirecionamento, prazo total, chave protegida, pausa depois de falha. |
| `elyder/memory/connection.py` | Conexão: endereço no banco, chave no Cofre, testa antes de salvar e troca a memória em uso. |
| `elyder/memory/session_sync.py` | Conversa como Session no Sofias Memory: fila em ordem, reconciliação ao abrir, restauração, arquivar e apagar. |
| `elyder/memory/old_conversations.py` | Conversas antigas: listar, ler e apagar uma, só as que o app listou. |
| `elyder/memory/router.py` + `none.py` | A memória em uso (troca sem reconectar) e o "sem memória". |
| `elyder/memory/fake.py` | Memória de exemplo, só para os testes. |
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
Contexto disponível: `memory`, `hud`, `conversation` e `turn` (o turno atual, visto pelo
app). Handlers síncronos rodam numa thread, então uma ação lenta não trava o áudio. Uma
exceção nunca chega ao modelo como texto: ele recebe só um código e uma frase segura. Para
dar um motivo ao modelo, levante `ActionError(code, message)` com texto seu.

### Corrigir e esquecer fatos

- **Corrigir:** "na verdade, prefiro café com açúcar". O fato é trocado na hora, e o assistente
  diz o antes e o depois. O servidor guarda a versão antiga como histórico.
- **Esquecer:** "esqueça que eu gosto de café". O assistente lê o fato e só apaga depois do seu
  "sim". Não tem volta. As versões antigas do fato encontradas também são apagadas.
- Quando mais de um fato combina, ele pergunta qual.
- Só entram fatos que falam do assunto pedido. Se nenhum fala, ele diz que não encontrou, em vez
  de oferecer o mais parecido. Use uma palavra do fato: "esqueça o café".
- Esquecer **não** apaga a conversa em que o assunto apareceu, nem backups do servidor. Para a
  conversa, use Configurações → Assistente → Conversa.
- Quem garante o pedido e a confirmação é o app (`elyder/core/fact_edit.py`), pela sua fala ou
  pelo seu clique, não o modelo.

### Memórias na tela

- **Memórias consultadas:** embaixo da resposta, "2 memórias consultadas" abre a lista do que a
  busca trouxe. É o que foi consultado, não necessariamente o que o assistente usou.
- **Esquecer na lista:** cada fato tem **Esquecer**, que pede um segundo clique.
- **Cartão de apagar:** ao pedir para esquecer, um cartão mostra o texto exato do fato, com
  **Apagar** e **Cancelar**. O "sim" por voz também vale; só o primeiro conta. O cartão fecha se
  você mudar de assunto ou limpar a conversa.
- A tela só apaga fatos que o app mostrou (`elyder/core/fact_desk.py`). As listas não são
  gravadas: somem ao fechar o app.
- **Aviso "Nada foi guardado na memória":** aparece quando o assistente diz que guardou algo e o app
  não gravou nada naquele turno.
- O assistente não vê o clique e pode ainda citar o fato, pelo histórico da conversa.

### Conversas antigas

O ícone de histórico, ao lado da engrenagem, lista as conversas que foram enviadas ao Sofias Memory,
da mais nova para a mais velha e sem a atual. Clicar abre a conversa só para leitura; nada muda na
conversa atual, e o assistente não recebe o texto. **Apagar** remove uma conversa do servidor para
sempre, com um segundo clique; os fatos guardados na memória continuam. O título é o começo da sua
primeira mensagem. A hora é a de chegada ao servidor: mensagens enviadas com atraso mostram a hora
do envio. (`elyder/memory/old_conversations.py`)

## Contrato da interface (`window.hud`)

`setState('idle'|'listening'|'thinking'|'speaking')`, `setLevel(0..1)`,
`chat(id, role, text, final, via)` (mesma id atualiza a mesma mensagem; `via` é
`voice` ou `text`), `setHistory([{role,text,ts,via}])`,
`setConnection('connecting'|'connected'|'reconnecting'|'error', detalhe)`,
`notify(tipo, texto, título)`, `setMemoryState('ok'|'unavailable'|'rejected'|'unsupported'|'not_configured')`
(avisa uma vez por mudança), `setConversationSync({enabled, pending, paused, …})` (Slice 09),
`addRecall(id, [{id, text}])` (memórias consultadas para a mensagem `id`), `factGone(id)` (some de
todas as listas), `setForgetCard({id, text, state, reason} | null)`, `notSaved()` (Slice 11).
`transcript`, `setMemories`, `focus`, `recall` e
`dimRecall` ficaram do HUD antigo e hoje não fazem nada.

## Como a conversa continua depois de fechar

Igual ao Jarvis: o servidor manda handles de retomada, que ficam salvos com os turnos.
Ao abrir, se o handle ainda vale (~2 h), a sessão continua no servidor; se não houver
handle ou ele for recusado, a sessão nova recebe as últimas 24 mensagens no prompt,
marcadas como dado e não como instrução. A conversa fica em texto puro em
`data/conversation.json` (fora do git); apague o arquivo para começar do zero. Com a conversa
no Sofias Memory ligada, apagar o arquivo traz a conversa de volta do servidor: use "Limpar
conversa" para começar do zero.

## Limitações conhecidas (de propósito, por enquanto)

- **Eco:** sem cancelamento de eco. Com "Silenciar o microfone enquanto o assistente
  fala" ligado (padrão), você não consegue interromper falando. Com fone, desligue em Configurações → Global → Áudio.
- **Nomes de aparelhos cortados:** o Windows (MME) corta os nomes em 31 caracteres.
- **Memória só com pedido:** o assistente guarda um fato só quando você pede ("lembre
  que…", "guarda isso"). Quem garante é o app, pela sua fala no turno, e não o prompt. Se a
  transcrição chegar atrasada, ele pergunta se pode guardar; um "sim" no turno seguinte
  confirma.
- **Sem lista de todas as memórias:** a tela mostra só as consultadas em cada resposta, e só
  enquanto o app está aberto.
- **Conversa em uma máquina só:** a conversa no Sofias Memory supõe um computador. Duas
  máquinas na mesma conversa podem embaralhar a ordem das mensagens.

## Testes

```powershell
pip install pytest
pytest -q
cd frontend; npm test; npm run lint:check
```
