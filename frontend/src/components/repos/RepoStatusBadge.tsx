import { CheckCircle2, CircleX, Loader2 } from 'lucide-react'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import type { Repo } from '@/types/api'

const STAGE_LABEL: Record<string, string> = {
  queued: 'Queued',
  fetching: 'Fetching',
  parsing: 'Parsing',
  embedding: 'Embedding',
}

export function RepoStatusBadge({ repo }: { repo: Pick<Repo, 'status' | 'progress' | 'error'> }) {
  if (repo.status === 'ready') {
    return (
      <span className="flex items-center gap-1 text-xs text-green" aria-label="Ready">
        <CheckCircle2 className="size-3.5" aria-hidden="true" />
      </span>
    )
  }
  if (repo.status === 'failed') {
    const reason = repo.error ?? 'Ingestion failed.'
    return (
      <Tooltip>
        <TooltipTrigger
          render={<span tabIndex={0} />}
          className="flex items-center gap-1 text-xs text-red-ink"
          aria-label={`Failed: ${reason}`}
        >
          <CircleX className="size-3.5" aria-hidden="true" />
          Failed
        </TooltipTrigger>
        <TooltipContent>{reason}</TooltipContent>
      </Tooltip>
    )
  }
  const percent = Math.round(repo.progress * 100)
  return (
    <span
      className="flex items-center gap-1 text-xs text-brand-ink"
      role="status"
      aria-label={`${STAGE_LABEL[repo.status] ?? repo.status} ${percent}%`}
    >
      <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />
    </span>
  )
}
