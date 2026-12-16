import { describe, expect, it } from 'vitest'
import { fileName, fileTypeLabel } from './fileType'

describe('fileTypeLabel', () => {
  it('uppercases the extension', () => {
    expect(fileTypeLabel('app/main.py')).toBe('PY')
  })

  it('truncates long extensions to three characters', () => {
    expect(fileTypeLabel('docs/readme.markdown')).toBe('MAR')
  })

  it('falls back for dotfiles and extensionless names', () => {
    expect(fileTypeLabel('.gitignore')).toBe('FILE')
    expect(fileTypeLabel('Makefile')).toBe('FILE')
    expect(fileTypeLabel('weird.')).toBe('FILE')
  })
})

describe('fileName', () => {
  it('returns the last segment', () => {
    expect(fileName('app/api/users.py')).toBe('users.py')
    expect(fileName('users.py')).toBe('users.py')
  })
})
