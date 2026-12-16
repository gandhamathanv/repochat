import { describe, expect, it } from 'vitest'
import { isGithubRepoUrl, validateZip } from './repo'

describe('isGithubRepoUrl', () => {
  it.each([
    'https://github.com/owner/repo',
    'https://github.com/owner/repo.git',
    ' https://github.com/o-w/re.po/ ',
  ])('accepts %s', (value) => expect(isGithubRepoUrl(value)).toBe(true))

  it.each([
    'http://github.com/owner/repo',
    'https://gitlab.com/owner/repo',
    'https://github.com/owner',
    'https://github.com/owner/repo/tree/main',
    'github.com/owner/repo',
    '',
  ])('rejects %s', (value) => expect(isGithubRepoUrl(value)).toBe(false))
})

describe('validateZip', () => {
  it('rejects non-zip and oversized files', () => {
    expect(validateZip({ name: 'a.tar', size: 1 })).toMatch(/zip/)
    expect(validateZip({ name: 'a.zip', size: 51 * 1024 * 1024 })).toMatch(/50 MB/)
    expect(validateZip({ name: 'A.ZIP', size: 1024 })).toBeNull()
  })
})
