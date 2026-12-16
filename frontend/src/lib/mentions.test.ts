import { describe, expect, it } from 'vitest'
import {
  addMention,
  buildCandidates,
  findMentionToken,
  insertMention,
  pruneMentions,
} from './mentions'

describe('findMentionToken', () => {
  it('finds an @ at the start of the text', () => {
    expect(findMentionToken('@tok', 4)).toEqual({ start: 0, query: 'tok' })
    expect(findMentionToken('@', 1)).toEqual({ start: 0, query: '' })
  })

  it('finds an @ after whitespace, including a newline', () => {
    expect(findMentionToken('why @api/tok', 12)).toEqual({ start: 4, query: 'api/tok' })
    expect(findMentionToken('a\n@x', 4)).toEqual({ start: 2, query: 'x' })
  })

  it('does not trigger inside an email-like word', () => {
    expect(findMentionToken('a@b', 3)).toBeNull()
    expect(findMentionToken('mail me@example.com', 19)).toBeNull()
  })

  it('only considers the text up to the caret', () => {
    expect(findMentionToken('@tokens rest', 4)).toEqual({ start: 0, query: 'tok' })
  })

  it('ends at whitespace', () => {
    expect(findMentionToken('@tok then', 9)).toBeNull()
    expect(findMentionToken('no mention', 10)).toBeNull()
  })
})

describe('insertMention', () => {
  it('replaces the token with "@path " and moves the caret after it', () => {
    const token = { start: 4, query: 'tok' }
    const result = insertMention('why @tok now', token, 8, { kind: 'file', path: 'api/tokens.py' })
    expect(result).toEqual({ text: 'why @api/tokens.py  now', caret: 19 })
  })
})

describe('pruneMentions / addMention', () => {
  const file = { kind: 'file', path: 'api/tokens.py' } as const
  const folder = { kind: 'folder', path: 'api' } as const

  it('keeps mentions whose @path text is still a whole word', () => {
    expect(pruneMentions('see @api/tokens.py and @api', [file, folder])).toEqual([file, folder])
  })

  it('drops mentions whose text was deleted or edited', () => {
    expect(pruneMentions('see @api/token and @api', [file, folder])).toEqual([folder])
    expect(pruneMentions('see @api/tokens.pyx', [file])).toEqual([])
    expect(pruneMentions('x@api', [folder])).toEqual([])
  })

  it('does not add the same mention twice', () => {
    expect(addMention([file], { ...file })).toEqual([file])
    expect(addMention([file], folder)).toEqual([file, folder])
  })
})

describe('buildCandidates', () => {
  it('derives every ancestor folder with summed chunk counts', () => {
    const candidates = buildCandidates([
      { path: 'api/models/user.py', language: 'python', chunk_count: 2 },
      { path: 'api/tokens.py', language: 'python', chunk_count: 3 },
      { path: 'README.md', language: null, chunk_count: 1 },
    ])
    const folders = candidates.filter((c) => c.kind === 'folder')
    expect(folders).toEqual([
      { path: 'api', kind: 'folder', chunkCount: 5, language: null },
      { path: 'api/models', kind: 'folder', chunkCount: 2, language: null },
    ])
    expect(candidates.filter((c) => c.kind === 'file')).toHaveLength(3)
  })
})
