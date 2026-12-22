import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import en from '../src/locales/en'
import ptBR from '../src/locales/pt_BR'

const flat = (o, prefix = '') => Object.entries(o).flatMap(([k, v]) => (v && typeof v === 'object' ? flat(v, `${prefix}${k}.`) : [prefix + k]))
const keys = { pt_BR: new Set(flat(ptBR)), en: new Set(flat(en)) }

const src = join(process.cwd(), 'src')
const files = readdirSync(src, { recursive: true })
  .map(String)
  .filter((f) => /\.(vue|js)$/.test(f) && !f.includes('locales'))
// textos fixos com cara de chave ('settings.conversation.clear'), em t(...) direto ou num ternário
const roots = Object.keys(ptBR).join('|')
const used = files.flatMap((f) => [...readFileSync(join(src, f), 'utf8').matchAll(new RegExp(`'((?:${roots})(?:\\.\\w+)+)'`, 'g'))].map((m) => m[1]))

describe('Textos da interface', () => {
  it('toda chave usada na tela existe em português e em inglês', () => {
    expect(used).toContain('settings.conversation.confirmTitle')
    for (const lang of Object.keys(keys)) expect([lang, used.filter((k) => !keys[lang].has(k))]).toEqual([lang, []])
  })

  it('os dois idiomas têm as mesmas chaves', () => {
    expect([...keys.en].sort()).toEqual([...keys.pt_BR].sort())
  })
})
