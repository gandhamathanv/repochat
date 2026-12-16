import { BookOpen } from 'lucide-react'
import { AddRepoForm } from './AddRepoForm'

interface NoRepoStateProps {
  /** True when repositories exist but none is selected. */
  hasRepos: boolean
  onAddUrl: (url: string) => Promise<void>
  onChooseZip: () => void
}

/** Main-area state while no repository is selected: add the first one, or pick one. */
export function NoRepoState({ hasRepos, onAddUrl, onChooseZip }: NoRepoStateProps) {
  if (hasRepos) {
    return (
      <div className="flex h-full items-center justify-center p-6 text-center">
        <p className="text-sm text-ink-2">Select a repository in the sidebar.</p>
      </div>
    )
  }
  return (
    <div className="flex h-full items-center justify-center p-6">
      <div className="flex w-full max-w-md flex-col gap-4">
        <span className="flex size-9 items-center justify-center rounded-control bg-brand text-sidebar-primary-foreground">
          <BookOpen className="size-5" aria-hidden="true" />
        </span>
        <div>
          <h2 className="text-lg font-semibold text-ink">Add a repository</h2>
          <p className="mt-1 text-sm text-ink-2">
            We index the code, then you can ask questions with cited sources.
          </p>
        </div>
        <AddRepoForm onAddUrl={onAddUrl} autoFocus />
        <button
          type="button"
          onClick={onChooseZip}
          className="w-fit rounded-control text-sm text-brand-ink underline-offset-4 hover:underline focus-visible:ring-2 focus-visible:ring-brand focus-visible:outline-none"
        >
          Upload a .zip instead
        </button>
      </div>
    </div>
  )
}
