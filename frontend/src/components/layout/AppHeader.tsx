import { SquarePen } from 'lucide-react'
import type { ReactNode } from 'react'
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from '@/components/ui/breadcrumb'
import { Button, buttonVariants } from '@/components/ui/button'
import { Separator } from '@/components/ui/separator'
import { SidebarTrigger } from '@/components/ui/sidebar'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import type { Theme } from '@/hooks/useTheme'
import { OverflowMenu } from './OverflowMenu'
import { ThemeToggle } from './ThemeToggle'

function GithubMark() {
  return (
    <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
      <path d="M12 .5C5.65.5.5 5.65.5 12c0 5.08 3.29 9.39 7.86 10.91.58.1.79-.25.79-.56v-2c-3.2.7-3.87-1.37-3.87-1.37-.52-1.33-1.28-1.69-1.28-1.69-1.04-.71.08-.7.08-.7 1.15.08 1.76 1.18 1.76 1.18 1.03 1.76 2.69 1.25 3.35.96.1-.74.4-1.25.73-1.54-2.55-.29-5.24-1.28-5.24-5.69 0-1.26.45-2.28 1.18-3.09-.12-.29-.51-1.46.11-3.05 0 0 .97-.31 3.17 1.18a11 11 0 0 1 5.76 0c2.2-1.49 3.17-1.18 3.17-1.18.62 1.59.23 2.76.11 3.05.74.81 1.18 1.83 1.18 3.09 0 4.42-2.7 5.4-5.27 5.68.41.36.78 1.06.78 2.14v3.17c0 .31.21.67.8.56A11.5 11.5 0 0 0 23.5 12C23.5 5.65 18.35.5 12 .5Z" />
    </svg>
  )
}

const SHORT_SHA_LENGTH = 7

interface AppHeaderProps {
  repoName: string | null
  /** Full commit sha the repo was indexed at. */
  commitSha: string | null
  /** Shown as a GitHub link; pass null for non-GitHub repositories. */
  githubUrl: string | null
  theme: Theme
  onToggleTheme: () => void
  onNewChat: () => void
  /** True when there is nothing to clear or an answer is streaming. */
  newChatDisabled: boolean
  /** Usage meter slot, shown before the controls. */
  children?: ReactNode
}

function CommitSha({ sha, githubUrl }: { sha: string; githubUrl: string | null }) {
  const label = `Indexed at commit ${sha.slice(0, SHORT_SHA_LENGTH)}`
  const className =
    'rounded-control font-mono text-xs text-ink-2 outline-none focus-visible:ring-2 focus-visible:ring-ring'
  const link = githubUrl ? (
    <a href={`${githubUrl}/commit/${sha}`} target="_blank" rel="noreferrer noopener" />
  ) : (
    <span tabIndex={0} />
  )
  return (
    <Tooltip>
      <TooltipTrigger
        render={link}
        aria-label={label}
        className={`${className} ${githubUrl ? 'hover:text-ink hover:underline' : ''}`}
      >
        {sha.slice(0, SHORT_SHA_LENGTH)}
      </TooltipTrigger>
      <TooltipContent>{label}</TooltipContent>
    </Tooltip>
  )
}

export function AppHeader({
  repoName,
  commitSha,
  githubUrl,
  theme,
  onToggleTheme,
  onNewChat,
  newChatDisabled,
  children,
}: AppHeaderProps) {
  return (
    <header className="sticky top-0 z-10 flex h-14 shrink-0 items-center gap-2 border-b bg-background px-3">
      <SidebarTrigger />
      <Separator orientation="vertical" className="data-vertical:h-4 data-vertical:self-auto" />
      <Breadcrumb className="min-w-0">
        <BreadcrumbList className="flex-nowrap">
          <BreadcrumbItem className="min-w-0">
            <BreadcrumbPage className="truncate">{repoName ?? 'RepoChat'}</BreadcrumbPage>
          </BreadcrumbItem>
          {commitSha && (
            <>
              <BreadcrumbSeparator className="hidden sm:block" />
              <BreadcrumbItem className="hidden sm:inline-flex">
                <CommitSha sha={commitSha} githubUrl={githubUrl} />
              </BreadcrumbItem>
            </>
          )}
        </BreadcrumbList>
      </Breadcrumb>
      <div className="ml-auto flex items-center gap-1">
        {children}
        <Button
          variant="ghost"
          size="sm"
          aria-label="New chat"
          disabled={newChatDisabled}
          onClick={onNewChat}
        >
          <SquarePen />
          <span className="hidden sm:inline">New chat</span>
        </Button>
        <span className="hidden items-center gap-1 sm:flex">
          <ThemeToggle theme={theme} onToggle={onToggleTheme} />
          {githubUrl && (
            <a
              href={githubUrl}
              target="_blank"
              rel="noreferrer noopener"
              aria-label="Open on GitHub"
              className={buttonVariants({ variant: 'ghost', size: 'icon-sm' })}
            >
              <GithubMark />
            </a>
          )}
        </span>
        <OverflowMenu theme={theme} onToggleTheme={onToggleTheme} githubUrl={githubUrl} />
      </div>
    </header>
  )
}
