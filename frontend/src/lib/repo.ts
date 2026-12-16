/** Mirrors the backend pattern: https://github.com/owner/repo */
const GITHUB_URL = /^https:\/\/github\.com\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+?(\.git)?\/?$/

export const MAX_ZIP_MB = 50

export function isGithubRepoUrl(value: string): boolean {
  return GITHUB_URL.test(value.trim())
}

export function isZipFile(file: Pick<File, 'name'>): boolean {
  return file.name.toLowerCase().endsWith('.zip')
}

export function isRepoActive(status: string): boolean {
  return status !== 'ready' && status !== 'failed'
}

/** Returns an error message for an unusable zip, or null. */
export function validateZip(file: Pick<File, 'name' | 'size'>): string | null {
  if (!isZipFile(file)) return 'Only .zip files are supported.'
  if (file.size > MAX_ZIP_MB * 1024 * 1024) return `File is larger than ${MAX_ZIP_MB} MB.`
  return null
}
