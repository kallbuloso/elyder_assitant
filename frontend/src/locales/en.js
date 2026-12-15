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
    quick: {
      menu: 'Theme, language and settings',
      theme: 'Theme',
      language: 'Language',
      switching: 'Switching language and reconnecting…',
      assistant: 'Assistant settings…',
      changed: 'The screen and the conversation are now in English.',
      voiceMismatch: 'The current voice is from another language and may sound accented.',
      chooseVoice: 'Choose voice',
      failed: 'Could not switch language: {error}'
    },
    tabs: { identity: 'Identity', voice: 'Voice', model: 'Model' },
    title: 'Assistant settings',
    open: 'Open settings',
    close: 'Close',
    source: { env: 'set in .env', environment: 'set in the environment' },
    look: { title: 'Appearance', sub: 'Changes right away.', dark: 'Dark', light: 'Light', system: 'System', hint: 'System follows the Windows theme.' },
    lang: { title: 'Language', sub: 'The screen changes now; the conversation changes when you apply.' },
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
      loading: 'Loading models…'
    },
    current: 'current',
    stale: 'Offline: showing the last saved list.',
    offline: 'Without the API key, voices and models can’t be listed.',
    retry: 'Try again',
    footer: {
      idle: 'Nothing to apply.',
      pending: '{n} change to apply. The assistant reconnects and keeps the conversation. | {n} changes to apply. The assistant reconnects and keeps the conversation.',
      undo: 'Undo',
      apply: 'Apply',
      applying: 'Applying…'
    },
    applied: 'The assistant is using the new settings.',
    appliedTitle: 'Applied',
    failed: 'The new settings didn’t connect, so the previous ones were kept: {error}',
    failedTitle: 'Could not apply'
  }
}
