import { useId, useRef, useState, type FormEvent } from 'react'
import { Link2 } from 'lucide-react'
import { SearchField } from '@/components/bui/SearchField'
import { Button } from '@/components/ui/button'
import { isGithubRepoUrl } from '@/lib/repo'

interface AddRepoFormProps {
  onAddUrl: (url: string) => Promise<void>
  /** Called after the repository was accepted. */
  onAdded?: () => void
  autoFocus?: boolean
}

export const URL_HINT = 'Enter a URL like https://github.com/owner/repo'

/** GitHub-URL form shared by the Add-repository dialog and the first-run state. */
export function AddRepoForm({ onAddUrl, onAdded, autoFocus }: AddRepoFormProps) {
  const id = useId()
  const [url, setUrl] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const errorId = `${id}-error`

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (pending) return
    if (!isGithubRepoUrl(url)) {
      setError(URL_HINT)
      input.current?.focus()
      return
    }
    setPending(true)
    setError(null)
    try {
      await onAddUrl(url.trim())
      setUrl('')
      onAdded?.()
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Could not add the repository.')
    } finally {
      setPending(false)
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)} noValidate className="flex flex-col gap-3">
      <div className="flex flex-col gap-1.5">
        <label htmlFor={`${id}-url`} className="text-sm font-medium">
          Repository URL
        </label>
        <SearchField
          ref={input}
          id={`${id}-url`}
          type="url"
          icon={Link2}
          value={url}
          onChange={(event) => {
            setUrl(event.target.value)
            setError(null)
          }}
          placeholder="https://github.com/owner/repo"
          aria-invalid={error !== null}
          aria-describedby={error ? errorId : undefined}
          autoComplete="off"
          autoFocus={autoFocus}
        />
        {error && (
          <p id={errorId} role="alert" className="text-sm text-red-ink">
            {error}
          </p>
        )}
      </div>
      <Button type="submit" disabled={pending}>
        {pending ? 'Adding…' : 'Add repository'}
      </Button>
    </form>
  )
}
