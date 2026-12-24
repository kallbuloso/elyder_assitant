export default {
  connection: {
    connecting: 'Connecting',
    connected: 'Connected',
    reconnecting: 'Reconnecting',
    error: 'Disconnected'
  },
  banner: {
    reconnecting: 'Reconnecting…',
    reconnectingDetail: 'The conversation picks up where it left off once the connection is back.',
    error: 'Could not start.'
  },
  voice: {
    listening: 'Listening…',
    thinking: 'Thinking…',
    speaking: 'Speaking…'
  },
  hint: {
    idle: 'Tap the microphone or press {key} to talk',
    listening: 'Press {key} again when you are done',
    speaking: 'Talk over it to interrupt',
    keys: 'Enter sends · Shift+Enter new line · Space outside the field toggles the microphone',
    space: 'Space'
  },
  day: { today: 'Today', yesterday: 'Yesterday' },
  message: {
    byVoice: 'by voice',
    copy: 'Copy',
    copied: 'Copied'
  },
  facts: {
    consulted: '1 memory looked up | {n} memories looked up',
    forget: 'Forget',
    forgetThis: 'Forget: {fact}',
    sure: 'Delete forever?',
    delete: 'Delete',
    deleting: 'Deleting…',
    cancel: 'Cancel',
    close: 'Close',
    cardTitle: 'Delete this fact from memory?',
    cardNote: 'This can’t be undone. You can also answer “yes” or “no”.',
    stillInChat: 'The conversation still mentions it. To clear it: Settings → Assistant → Conversation.',
    expired: 'This request is already closed.',
    notSavedTitle: 'Nothing was saved to memory',
    notSaved: 'The assistant spoke of saving, but didn’t. To save something, say “remember that…”.',
    result: {
      deleted: 'Fact deleted from memory',
      gone: 'This fact was no longer in memory',
      failed: 'The fact was not deleted',
      unknown: 'Not sure if the fact was deleted'
    },
    reason: {
      unavailable: 'Sofias Memory is offline. Try again when it’s back.',
      noAnswer: 'Sofias Memory didn’t answer in time. You can try again.',
      rejected: 'Sofias Memory rejected the key.',
      notSupported: 'This Sofias Memory can’t delete facts.',
      notConfigured: 'The Sofias Memory connection isn’t set up.',
      changed: 'The memory connection changed. Ask the assistant again.',
      busy: 'It’s already being deleted.',
      other: 'The fact is still in memory.'
    }
  },
  composer: {
    placeholder: 'Message {name}…',
    send: 'Send',
    mic: 'Microphone',
    micTitle: 'Talk (Space)'
  },
  empty: {
    title: 'How can I help?',
    text: 'Talk or type to start. The conversation is kept between sessions.'
  },
  settings: {
    global: {
      themeSub: 'The theme changes when you apply.',
      languageSub: 'Screen and conversation. When you apply, the assistant reconnects and keeps the conversation.',
      audioSub: 'Microphone and speaker for the whole app.',
      switching: 'Switching language and reconnecting…',
      voiceMismatch: 'The current voice is from another language and may sound accented.',
      chooseVoice: 'Choose voice',
      mic: 'Microphone',
      speaker: 'Speaker',
      defaultDevice: 'System default',
      disconnected: '{name} (disconnected)',
      missingMic: 'The saved microphone is not connected; using the system default.',
      missingSpeaker: 'The saved speaker is not connected; using the system default.',
      level: 'Microphone level',
      levelNote: 'The level is from the microphone in use; apply to test the new one.',
      halfDuplex: 'Mute the microphone while the assistant speaks',
      halfDuplexHint: 'Keeps it from hearing its own voice through the speakers. With headphones, turn it off to interrupt by speaking.'
    },
    conversation: {
      title: 'Conversation on this computer',
      sub: 'Clearing deletes the messages here and starts fresh. Memories are not deleted and, if the conversation is on the server, it stays archived there.',
      clear: 'Clear conversation',
      confirmTitle: 'Clear the conversation?',
      confirmText: 'Messages disappear from the screen and the assistant starts fresh, without remembering this conversation. Memories are not deleted.',
      confirm: 'Clear',
      cancel: 'Cancel',
      cleared: 'Conversation cleared. The assistant started fresh.'
    },
    tabs: {
      theme: 'Theme',
      language: 'Language',
      audio: 'Audio',
      identity: 'Identity',
      voice: 'Voice',
      model: 'Model',
      conversation: 'Conversation',
      key: 'Key',
      memory: 'Sofias Memory'
    },
    pages: { global: 'Global', assistant: 'Assistant', connections: 'Connections' },
    pageSub: { global: 'Applies to the whole app.', assistant: 'Only for the assistant.', connections: 'Services the app uses. Each one tests and saves right away.' },
    title: 'Settings',
    open: 'Open settings',
    close: 'Close',
    guard: {
      title: 'Apply the changes in {page}?',
      text: 'Not applied yet: {list}.',
      stay: 'Keep editing',
      discard: 'Discard',
      apply: 'Apply'
    },
    memory: {
      title: 'Sofias Memory',
      sub: "The assistant's long-term memory. The facts you ask it to remember, the search questions and, if you turn it on in Assistant → Conversation, the conversation text leave this computer.",
      url: 'Address',
      urlPlaceholder: 'https://memory.example.com',
      urlHint: 'Use https://. http:// only works for localhost.',
      key: 'Key (X-API-Key)',
      keyPlaceholder: 'Paste the key here',
      keyKeep: 'Key saved in the Vault. Leave empty to keep it.',
      testSave: 'Test and save',
      testing: 'Testing…',
      saved: 'Sofias Memory connected. The assistant is already using it.',
      remove: 'Remove connection',
      removeTitle: 'Remove the connection?',
      removeText: 'The key leaves the Windows Vault and the assistant has no memory. Your memories stay in Sofias Memory.',
      removeConfirm: 'Remove',
      removed: 'Connection removed. The assistant has no memory now.',
      cancel: 'Cancel',
      state: {
        ok: 'Connected',
        unavailable: 'Offline',
        rejected: 'Key rejected',
        unsupported: 'Unsupported version',
        not_configured: 'Not configured'
      },
      down: 'Memory is unavailable. The assistant keeps talking without it.',
      back: 'Memory is back.',
      rejectedNote: 'Sofias Memory rejected the key. Change it in Settings → Connections.',
      reason: {
        invalid_url: 'Invalid address: use https:// (http:// only on localhost), with no user, password or parameters.',
        redirected: 'The server tried to redirect. Enter the final Sofias Memory address.',
        unavailable: 'Sofias Memory did not answer. Check the address and whether the server is up.',
        rejected: 'Sofias Memory rejected the key.',
        unsupported: 'This server does not offer Cognitive Memory v1.',
        invalid_key: 'Enter the Sofias Memory key (no spaces).'
      }
    },
    conversationSync: {
      title: 'Conversation in Sofias Memory',
      switch: 'Keep the conversation in Sofias Memory',
      hint: "The text of what is said (yours and the assistant's) goes to the server, and the conversation comes back from it if this computer loses the file. Audio never leaves.",
      needConnection: 'To use this, first set up the Sofias Memory connection.',
      openConnections: 'Open Connections',
      enableTitle: 'Keep the conversation on the server?',
      enableText:
        'The text of the current conversation and of the next messages goes to Sofias Memory. Turning it off later archives the conversation there; to delete it, use "Delete conversations from the server".',
      enableConfirm: 'Turn on',
      enabled: 'The conversation is being kept in Sofias Memory.',
      disabled: 'Sending is off. What was already sent stays in Sofias Memory, archived.',
      pending: 'No messages waiting to be sent. | 1 message waiting to be sent. | {n} messages waiting to be sent.',
      synced: 'Everything sent.',
      archivedPaused: 'The conversation was archived in Sofias Memory outside Elyder. Sending is paused: turn it off and on again to resume.',
      delete: 'Delete conversations from the server',
      deleteTitle: 'Delete the conversations from the server?',
      deleteText:
        "All of Elyder's conversations in Sofias Memory, archived ones included, are deleted forever. This can't be undone. The conversation on this computer stays, and sending is turned off.",
      deleteConfirm: 'Delete forever',
      deleted: 'Conversations deleted from the server: {n}. Sending is off.',
      deletePartial: "Deleted: {deleted}. Couldn't delete {failed}; try again.",
      reason: {
        not_configured: 'Set up the Sofias Memory connection first.',
        unsupported: "This Sofias Memory doesn't offer the Sessions contract. Update the server to keep the conversation.",
        unavailable: "Sofias Memory didn't respond. Try again when it's back.",
        rejected: 'Sofias Memory rejected the key.'
      }
    },
    key: {
      title: 'Gemini API key',
      saved: 'Key saved in Windows Credential Manager.',
      session: 'Key in use for this session only: Windows Credential Manager would not store it.',
      hidden: 'For safety, the key is never shown.',
      change: 'Change key',
      newKey: 'New key',
      placeholder: 'Paste the key here',
      testSave: 'Test and save',
      testing: 'Testing…',
      cancel: 'Cancel',
      changed: 'Key changed. The assistant is already using the new one.',
      remove: 'Remove key from this computer',
      removeTitle: 'Remove the key?',
      removeText: 'The key leaves Windows Credential Manager and the assistant turns off until you paste a key again.',
      removeConfirm: 'Remove',
      removed: 'Key removed.',
      get: 'Get a key in Google AI Studio'
    },
    setup: {
      title: 'Connect to Gemini',
      text: 'To talk, {name} needs a Gemini API key. It is kept in Windows Credential Manager, not in a file.',
      label: 'API key',
      ok: 'All set! You can talk or type.'
    },
    look: { dark: 'Dark', light: 'Light', system: 'System', hint: 'System follows the Windows theme.' },
    identity: {
      title: 'Identity',
      sub: 'What the assistant is called and what it calls you.',
      assistant: 'Assistant name',
      user: 'Your name',
      userPlaceholder: 'What it should call you (optional)',
      required: 'The assistant needs a name.'
    },
    voice: {
      title: 'Voice',
      tab: 'Voice',
      sub: 'Voices in {lang} plus the classic ones, which speak many languages.',
      search: 'Search by name or style…',
      all: 'All',
      female: 'Fem.',
      male: 'Male',
      anyPitch: 'Pitch',
      native: 'Native · {lang}',
      classic: 'Classic · many languages',
      default: 'Model default',
      defaultDesc: 'The voice the model uses when none is chosen.',
      listen: 'Listen',
      generating: 'Generating…',
      stop: 'Stop',
      none: 'No voices match these filters.',
      hint: 'Each voice’s first sample is generated with the current name and kept.',
      mismatch: 'The chosen voice is from another language and may sound accented.',
      showNative: 'Show voices for this language',
      nativeNeeds: 'Only work on {model}. You can listen, but not pick them with the current model.',
      unsupported: 'The chosen voice only works on {model}. With the current model the assistant would use the default voice.',
      useModel: 'Use {model}',
      other: 'Other language',
      loading: 'Loading voices…',
      gender: { female: 'female', male: 'male', neutral: 'neutral' },
      pitch: { low: 'Low', medium: 'Mid', high: 'High' },
      context: {
        'Enterprise Agent': 'customer service',
        'Conversational / Edu': 'conversation',
        'Content & Media': 'narration',
        'Growth & Marketing': 'advertising',
        'Wellness & Culture': 'wellness',
        'Entertainment & Gaming': 'entertainment',
        Conversational: 'conversation'
      }
    },
    model: {
      title: 'Model',
      sub: 'Live conversation models in your account.',
      recommended: 'recommended',
      preview: 'preview',
      nativeVoices: 'native voices',
      loading: 'Loading models…'
    },
    current: 'current',
    stale: 'Offline: showing the last saved list.',
    offline: 'Without the API key, voices and models can’t be listed.',
    retry: 'Try again',
    footer: {
      idle: 'No changes in {page}.',
      pending: '{n} change in {page}: {list}. | {n} changes in {page}: {list}.',
      reconnects: 'The assistant reconnects and keeps the conversation.',
      undo: 'Undo',
      apply: 'Apply',
      applying: 'Applying…'
    },
    applied: 'The assistant is using the new settings.',
    appliedGlobal: 'The general settings are now in effect.',
    failedGlobal: '{step} wasn’t applied: {error}. What came before is already in effect.',
    appliedTitle: 'Applied',
    failed: 'The new settings didn’t connect, so the previous ones were kept: {error}',
    failedTitle: 'Could not apply'
  }
}
