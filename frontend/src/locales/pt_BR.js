export default {
  connection: {
    connecting: 'Conectando',
    connected: 'Conectado',
    reconnecting: 'Reconectando',
    error: 'Desconectado'
  },
  banner: {
    reconnecting: 'Reconectando…',
    reconnectingDetail: 'A conversa continua de onde parou assim que a conexão voltar.',
    error: 'Não foi possível iniciar.'
  },
  voice: {
    listening: 'Ouvindo…',
    thinking: 'Pensando…',
    speaking: 'Falando…'
  },
  hint: {
    idle: 'Toque no microfone ou pressione {key} para falar',
    listening: 'Pressione {key} de novo quando terminar',
    speaking: 'Fale por cima para interromper',
    keys: 'Enter envia · Shift+Enter quebra linha · Espaço fora do campo liga o microfone',
    space: 'Espaço'
  },
  day: { today: 'Hoje', yesterday: 'Ontem' },
  message: {
    byVoice: 'por voz',
    copy: 'Copiar',
    copied: 'Copiado'
  },
  facts: {
    consulted: '1 memória consultada | {n} memórias consultadas',
    forget: 'Esquecer',
    forgetThis: 'Esquecer: {fact}',
    sure: 'Apagar para sempre?',
    delete: 'Apagar',
    deleting: 'Apagando…',
    cancel: 'Cancelar',
    close: 'Fechar',
    cardTitle: 'Apagar este fato da memória?',
    cardNote: 'Não tem volta. Você também pode responder “sim” ou “não”.',
    stillInChat: 'A conversa ainda contém o assunto. Para limpar: Configurações → Assistente → Conversa.',
    expired: 'Este pedido já foi encerrado.',
    notSavedTitle: 'Nada foi guardado na memória',
    notSaved: 'O assistente falou em guardar, mas não guardou. Para guardar, diga “lembre que…”.',
    result: {
      deleted: 'Fato apagado da memória',
      gone: 'Este fato já não estava na memória',
      failed: 'O fato não foi apagado',
      unknown: 'Não sei se o fato foi apagado'
    },
    reason: {
      unavailable: 'O Sofias Memory está fora do ar. Tente de novo quando ele voltar.',
      noAnswer: 'O Sofias Memory não respondeu a tempo. Pode tentar de novo.',
      rejected: 'O Sofias Memory recusou a chave.',
      notSupported: 'Este Sofias Memory não permite apagar fatos.',
      notConfigured: 'A conexão com o Sofias Memory não está configurada.',
      changed: 'A conexão com a memória mudou. Pergunte de novo ao assistente.',
      busy: 'Ele já está sendo apagado.',
      other: 'O fato continua na memória.'
    }
  },
  composer: {
    placeholder: 'Escreva para {name}…',
    send: 'Enviar',
    mic: 'Microfone',
    micTitle: 'Falar (Espaço)'
  },
  empty: {
    title: 'Como posso ajudar?',
    text: 'Fale ou escreva para começar. A conversa fica salva entre uma abertura e outra.'
  },
  settings: {
    global: {
      themeSub: 'O tema muda ao aplicar.',
      languageSub: 'Tela e conversa. Ao aplicar, o assistente reconecta e mantém a conversa.',
      audioSub: 'Microfone e alto-falante do app inteiro.',
      switching: 'Trocando o idioma e reconectando…',
      voiceMismatch: 'A voz atual é de outro idioma e pode soar com sotaque.',
      chooseVoice: 'Escolher voz',
      mic: 'Microfone',
      speaker: 'Alto-falante',
      defaultDevice: 'Padrão do sistema',
      disconnected: '{name} (desconectado)',
      missingMic: 'O microfone salvo não está conectado; usando o padrão do sistema.',
      missingSpeaker: 'O alto-falante salvo não está conectado; usando o padrão do sistema.',
      level: 'Nível do microfone',
      levelNote: 'O nível é do microfone em uso; aplique para testar o novo.',
      halfDuplex: 'Silenciar o microfone enquanto o assistente fala',
      halfDuplexHint: 'Evita que ele ouça a própria voz nos alto-falantes. Com fone, desligue para poder interromper falando.'
    },
    conversation: {
      title: 'Conversa neste computador',
      sub: 'Limpar apaga as mensagens daqui e começa do zero. As memórias não são apagadas e, se a conversa estiver no servidor, lá ela fica arquivada.',
      clear: 'Limpar conversa',
      confirmTitle: 'Limpar a conversa?',
      confirmText: 'As mensagens somem da tela e o assistente começa do zero, sem lembrar desta conversa. As memórias não são apagadas.',
      confirm: 'Limpar',
      cancel: 'Cancelar',
      cleared: 'Conversa limpa. O assistente começou do zero.'
    },
    tabs: {
      theme: 'Tema',
      language: 'Idioma',
      audio: 'Áudio',
      identity: 'Identidade',
      voice: 'Voz',
      model: 'Modelo',
      conversation: 'Conversa',
      key: 'Chave',
      memory: 'Sofias Memory'
    },
    pages: { global: 'Global', assistant: 'Assistente', connections: 'Conexões' },
    pageSub: { global: 'Vale para o app inteiro.', assistant: 'Só do assistente.', connections: 'Serviços que o app usa. Cada um testa e salva na hora.' },
    title: 'Configurações',
    open: 'Abrir configurações',
    close: 'Fechar',
    guard: {
      title: 'Aplicar as mudanças em {page}?',
      text: 'Falta aplicar: {list}.',
      stay: 'Continuar editando',
      discard: 'Descartar',
      apply: 'Aplicar'
    },
    memory: {
      title: 'Sofias Memory',
      sub: 'A memória de longo prazo do assistente. Saem do computador os fatos que você pedir para lembrar, as perguntas de busca e, se você ligar em Assistente → Conversa, o texto da conversa.',
      url: 'Endereço',
      urlPlaceholder: 'https://memoria.exemplo.com',
      urlHint: 'Use https://. http:// só vale para localhost.',
      key: 'Chave (X-API-Key)',
      keyPlaceholder: 'Cole a chave aqui',
      keyKeep: 'Chave salva no Cofre. Deixe vazio para manter.',
      testSave: 'Testar e salvar',
      testing: 'Testando…',
      saved: 'Sofias Memory conectado. O assistente já está usando.',
      remove: 'Remover conexão',
      removeTitle: 'Remover a conexão?',
      removeText: 'A chave sai do Cofre do Windows e o assistente fica sem memória. As memórias continuam no Sofias Memory.',
      removeConfirm: 'Remover',
      removed: 'Conexão removida. O assistente está sem memória.',
      cancel: 'Cancelar',
      state: {
        ok: 'Conectado',
        unavailable: 'Fora do ar',
        rejected: 'Chave recusada',
        unsupported: 'Versão sem suporte',
        not_configured: 'Não configurado'
      },
      down: 'A memória está indisponível. O assistente segue conversando sem ela.',
      back: 'A memória voltou.',
      rejectedNote: 'O Sofias Memory recusou a chave. Troque-a em Configurações → Conexões.',
      reason: {
        invalid_url: 'Endereço inválido: use https:// (http:// só em localhost), sem usuário, senha ou parâmetros.',
        redirected: 'O servidor tentou redirecionar. Informe o endereço final do Sofias Memory.',
        unavailable: 'O Sofias Memory não respondeu. Confira o endereço e se o servidor está no ar.',
        rejected: 'A chave foi recusada pelo Sofias Memory.',
        unsupported: 'Este servidor não oferece a Cognitive Memory v1.',
        invalid_key: 'Informe a chave do Sofias Memory (sem espaços).'
      }
    },
    conversationSync: {
      title: 'Conversa no Sofias Memory',
      switch: 'Guardar a conversa no Sofias Memory',
      hint: 'O texto das falas (suas e do assistente) vai para o servidor e a conversa volta de lá se este computador perder o arquivo. Áudio nunca sai.',
      needConnection: 'Para usar, configure antes a conexão com o Sofias Memory.',
      openConnections: 'Abrir Conexões',
      enableTitle: 'Guardar a conversa no servidor?',
      enableText:
        'O texto da conversa atual e das próximas mensagens vai para o Sofias Memory. Desligar depois arquiva a conversa lá; para apagar, use "Apagar conversas do servidor".',
      enableConfirm: 'Ligar',
      enabled: 'A conversa está sendo guardada no Sofias Memory.',
      disabled: 'Envio desligado. O que já subiu continua no Sofias Memory, arquivado.',
      pending: 'Nenhuma mensagem aguardando envio. | 1 mensagem aguardando envio. | {n} mensagens aguardando envio.',
      synced: 'Tudo enviado.',
      archivedPaused: 'A conversa foi arquivada no Sofias Memory por fora do Elyder. Envio pausado: desligue e ligue de novo para retomar.',
      delete: 'Apagar conversas do servidor',
      deleteTitle: 'Apagar as conversas do servidor?',
      deleteText:
        'Todas as conversas do Elyder no Sofias Memory, inclusive as arquivadas, são apagadas para sempre. Não dá para desfazer. A conversa neste computador continua, e o envio fica desligado.',
      deleteConfirm: 'Apagar para sempre',
      deleted: 'Conversas apagadas do servidor: {n}. O envio está desligado.',
      deletePartial: 'Apagadas: {deleted}. Não deu para apagar {failed}; tente de novo.',
      reason: {
        not_configured: 'Configure a conexão com o Sofias Memory primeiro.',
        unsupported: 'Este Sofias Memory não oferece o contrato de Sessions. Atualize o servidor para guardar a conversa.',
        unavailable: 'O Sofias Memory não respondeu. Tente de novo quando ele voltar.',
        rejected: 'O Sofias Memory recusou a chave.'
      }
    },
    key: {
      title: 'Chave da API do Gemini',
      saved: 'Chave salva no Cofre de Credenciais do Windows.',
      session: 'Chave em uso só nesta sessão: o Cofre do Windows não aceitou guardá-la.',
      hidden: 'Por segurança, a chave não é mostrada.',
      change: 'Trocar chave',
      newKey: 'Nova chave',
      placeholder: 'Cole a chave aqui',
      testSave: 'Testar e salvar',
      testing: 'Testando…',
      cancel: 'Cancelar',
      changed: 'Chave trocada. O assistente já está usando a nova.',
      remove: 'Remover chave deste computador',
      removeTitle: 'Remover a chave?',
      removeText: 'A chave sai do Cofre do Windows e o assistente desliga até você colar uma chave de novo.',
      removeConfirm: 'Remover',
      removed: 'Chave removida.',
      get: 'Pegar uma chave no Google AI Studio'
    },
    setup: {
      title: 'Conectar ao Gemini',
      text: 'Para conversar, o {name} precisa de uma chave da API do Gemini. Ela fica guardada no Cofre de Credenciais do Windows, não em arquivo.',
      label: 'Chave da API',
      ok: 'Pronto! Pode falar ou escrever.'
    },
    look: { dark: 'Escuro', light: 'Claro', system: 'Sistema', hint: 'Sistema acompanha o tema do Windows.' },
    identity: {
      title: 'Identidade',
      sub: 'Como o assistente se chama e como trata você.',
      assistant: 'Nome do assistente',
      user: 'Seu nome',
      userPlaceholder: 'Como prefere ser chamado (opcional)',
      required: 'O assistente precisa de um nome.'
    },
    voice: {
      title: 'Voz',
      tab: 'Voz',
      sub: 'Vozes em {lang} e as clássicas, que falam vários idiomas.',
      search: 'Buscar por nome ou estilo…',
      all: 'Todas',
      female: 'Fem.',
      male: 'Masc.',
      anyPitch: 'Tom',
      native: 'Nativas · {lang}',
      classic: 'Clássicas · vários idiomas',
      default: 'Padrão do modelo',
      defaultDesc: 'A voz que o modelo usa quando nenhuma é escolhida.',
      listen: 'Ouvir',
      generating: 'Gerando…',
      stop: 'Parar',
      none: 'Nenhuma voz com esses filtros.',
      hint: 'A primeira amostra de cada voz é gerada com o nome atual e fica guardada.',
      mismatch: 'A voz escolhida é de outro idioma e pode soar com sotaque.',
      showNative: 'Ver vozes do idioma',
      nativeNeeds: 'Só funcionam no {model}. Dá para ouvir, mas não escolher com o modelo atual.',
      unsupported: 'A voz escolhida só funciona no {model}. Com o modelo atual, o assistente falaria com a voz padrão.',
      useModel: 'Usar o {model}',
      other: 'Outro idioma',
      loading: 'Carregando vozes…',
      gender: { female: 'feminina', male: 'masculina', neutral: 'neutra' },
      pitch: { low: 'Grave', medium: 'Médio', high: 'Agudo' },
      context: {
        'Enterprise Agent': 'atendimento',
        'Conversational / Edu': 'conversa',
        'Content & Media': 'narração',
        'Growth & Marketing': 'publicidade',
        'Wellness & Culture': 'bem-estar',
        'Entertainment & Gaming': 'entretenimento',
        Conversational: 'conversa'
      }
    },
    model: {
      title: 'Modelo',
      sub: 'Modelos de conversa ao vivo da sua conta.',
      recommended: 'recomendado',
      preview: 'prévia',
      nativeVoices: 'vozes nativas',
      loading: 'Carregando modelos…'
    },
    current: 'atual',
    stale: 'Sem conexão: mostrando a última lista salva.',
    offline: 'Sem a chave da API não dá para listar vozes e modelos.',
    retry: 'Tentar de novo',
    footer: {
      idle: 'Nenhuma mudança em {page}.',
      pending: '{n} mudança em {page}: {list}. | {n} mudanças em {page}: {list}.',
      reconnects: 'O assistente reconecta e mantém a conversa.',
      undo: 'Desfazer',
      apply: 'Aplicar',
      applying: 'Aplicando…'
    },
    applied: 'O assistente já está com a configuração nova.',
    appliedGlobal: 'As configurações gerais já estão valendo.',
    failedGlobal: '{step} não foi aplicado: {error}. O que veio antes já está valendo.',
    appliedTitle: 'Aplicado',
    failed: 'A configuração nova não conectou e a anterior foi mantida: {error}',
    failedTitle: 'Não deu para aplicar'
  }
}
