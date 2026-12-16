import { useState } from 'react'
import { BookOpen, FileArchive, GitBranch, Plus, Search, Trash2 } from 'lucide-react'
import { GlideMenu } from '@/components/bui/GlideMenu'
import { SearchField } from '@/components/bui/SearchField'
import { TaskRows } from '@/components/bui/TaskRows'
import { Button } from '@/components/ui/button'
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuAction,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarRail,
  useSidebar,
} from '@/components/ui/sidebar'
import { FileTree } from '@/components/files/FileTree'
import type { FuzzyCandidate } from '@/lib/fuzzy'
import { ingestStages } from '@/lib/ingestStages'
import { isRepoActive } from '@/lib/repo'
import type { Repo } from '@/types/api'
import { RepoStatusBadge } from './RepoStatusBadge'

interface RepoSidebarProps {
  repos: readonly Repo[]
  selectedId: string | null
  loading: boolean
  error: string | null
  onSelect: (id: string) => void
  onDelete: (id: string) => Promise<void>
  onAdd: () => void
  /** Indexed files of the selected repo; the Files group shows only for a ready repo with files. */
  files?: readonly FuzzyCandidate[]
  activeFilePath?: string | null
  onOpenFile?: (path: string) => void
}

const SHORT_SHA_LENGTH = 7

function repoFacts(fileCount: number, commitSha: string | null): string | null {
  const parts: string[] = []
  if (fileCount > 0) parts.push(`${fileCount} ${fileCount === 1 ? 'file' : 'files'} indexed`)
  if (commitSha) parts.push(`commit ${commitSha.slice(0, SHORT_SHA_LENGTH)}`)
  return parts.length > 0 ? parts.join(' · ') : null
}

export function RepoSidebar({
  repos,
  selectedId,
  loading,
  error,
  onSelect,
  onDelete,
  onAdd,
  files = [],
  activeFilePath = null,
  onOpenFile,
}: RepoSidebarProps) {
  const { isMobile, setOpenMobile } = useSidebar()
  const [searching, setSearching] = useState(false)
  const [repoQuery, setRepoQuery] = useState('')
  const openFile = (path: string) => {
    if (isMobile) setOpenMobile(false)
    onOpenFile?.(path)
  }
  const query = repoQuery.trim().toLowerCase()
  const visibleRepos = query
    ? repos.filter((repo) => repo.name.toLowerCase().includes(query))
    : repos
  const selected = repos.find((repo) => repo.id === selectedId)
  const selectedReady = selected?.status === 'ready'
  const facts = selected && selectedReady ? repoFacts(files.length, selected.commit_sha) : null
  const [confirmingId, setConfirmingId] = useState<string | null>(null)
  const [deleteError, setDeleteError] = useState<string | null>(null)

  const confirmDelete = async (id: string) => {
    try {
      await onDelete(id)
      setDeleteError(null)
    } catch (caught) {
      setDeleteError(caught instanceof Error ? caught.message : 'Could not delete the repository.')
    } finally {
      setConfirmingId(null)
    }
  }

  return (
    <Sidebar collapsible="icon" aria-label="Repositories">
      <SidebarHeader className="gap-2">
        <div className="flex items-center gap-2 px-1 pt-1">
          <span className="flex size-7 shrink-0 items-center justify-center rounded-control bg-brand text-sidebar-primary-foreground">
            <BookOpen className="size-4" aria-hidden="true" />
          </span>
          <span className="flex-1 truncate text-sm font-semibold text-ink group-data-[collapsible=icon]:hidden">
            RepoChat
          </span>
        </div>
        <GlideMenu>
          <SidebarMenu>
            <SidebarMenuItem>
              <SidebarMenuButton
                data-menu-row
                tooltip="Add repository"
                onClick={onAdd}
                aria-label="Add repository"
                className="hover:bg-transparent"
              >
                <Plus aria-hidden="true" className="text-brand" />
                <span>Add repository</span>
              </SidebarMenuButton>
            </SidebarMenuItem>
          </SidebarMenu>
        </GlideMenu>
      </SidebarHeader>
      <SidebarContent>
        <SidebarGroup>
          <SidebarGroupLabel className="justify-between text-ink-2">
            Repositories
            <Button
              variant="ghost"
              size="icon-xs"
              aria-label="Search repositories"
              aria-pressed={searching}
              onClick={() => {
                setSearching((current) => !current)
                setRepoQuery('')
              }}
            >
              <Search />
            </Button>
          </SidebarGroupLabel>
          <SidebarGroupContent>
            {searching && (
              <div className="pb-2">
                <SearchField
                  value={repoQuery}
                  onChange={(event) => setRepoQuery(event.target.value)}
                  placeholder="Search repositories…"
                  aria-label="Search repositories"
                  autoFocus
                />
              </div>
            )}
            {(error ?? deleteError) && (
              <p role="alert" className="px-2 pb-2 text-xs text-red-ink">
                {error ?? deleteError}
              </p>
            )}
            <GlideMenu>
              <SidebarMenu>
                {visibleRepos.map((repo) => (
                  <RepoRow
                    key={repo.id}
                    repo={repo}
                    selected={repo.id === selectedId}
                    confirming={repo.id === confirmingId}
                    onSelect={() => onSelect(repo.id)}
                    onAskDelete={() => setConfirmingId(repo.id)}
                    onCancelDelete={() => setConfirmingId(null)}
                    onConfirmDelete={() => void confirmDelete(repo.id)}
                  />
                ))}
              </SidebarMenu>
            </GlideMenu>
            {query && visibleRepos.length === 0 && (
              <p role="status" className="px-2 text-xs text-ink-2">
                No repositories match
              </p>
            )}
            {!loading && repos.length === 0 && (
              <p className="px-2 text-sm text-ink-2 group-data-[collapsible=icon]:hidden">
                No repositories yet. Add a GitHub URL or upload a .zip to start asking questions.
              </p>
            )}
          </SidebarGroupContent>
        </SidebarGroup>
        {selectedReady && onOpenFile && files.length > 0 && (
          <FileTree files={files} activePath={activeFilePath} onOpen={openFile} />
        )}
      </SidebarContent>
      {facts && (
        <SidebarFooter>
          <p className="px-2 text-xs text-ink-3 group-data-[collapsible=icon]:hidden">{facts}</p>
        </SidebarFooter>
      )}
      <SidebarRail />
    </Sidebar>
  )
}

interface RepoRowProps {
  repo: Repo
  selected: boolean
  confirming: boolean
  onSelect: () => void
  onAskDelete: () => void
  onCancelDelete: () => void
  onConfirmDelete: () => void
}

function RepoRow({
  repo,
  selected,
  confirming,
  onSelect,
  onAskDelete,
  onCancelDelete,
  onConfirmDelete,
}: RepoRowProps) {
  const SourceIcon = repo.source === 'github' ? GitBranch : FileArchive

  if (confirming) {
    return (
      <SidebarMenuItem>
        <div
          role="group"
          aria-label={`Confirm deleting ${repo.name}`}
          className="flex flex-col gap-2 rounded-md border p-2"
        >
          <p className="text-sm">
            Delete <strong className="break-all">{repo.name}</strong>?
          </p>
          <div className="flex gap-2">
            <Button size="sm" variant="destructive" onClick={onConfirmDelete}>
              Delete
            </Button>
            <Button size="sm" variant="ghost" onClick={onCancelDelete}>
              Cancel
            </Button>
          </div>
        </div>
      </SidebarMenuItem>
    )
  }

  return (
    <SidebarMenuItem>
      <SidebarMenuButton
        isActive={selected}
        data-menu-row
        className="hover:bg-transparent data-active:bg-hover-2"
        tooltip={repo.name}
        onClick={onSelect}
        aria-current={selected ? 'true' : undefined}
      >
        <SourceIcon aria-label={repo.source} />
        <span className="min-w-0 flex-1 truncate">{repo.name}</span>
        <RepoStatusBadge repo={repo} />
      </SidebarMenuButton>
      {isRepoActive(repo.status) && (
        <TaskRows
          rows={ingestStages(repo.status)}
          activeDetail={`${Math.round(repo.progress * 100)}%`}
          className="px-3 pt-1 pb-2 group-data-[collapsible=icon]:hidden"
        />
      )}
      {repo.status === 'failed' && (
        <p className="px-3 pt-1 pb-2 text-xs break-words text-red-ink group-data-[collapsible=icon]:hidden">
          {repo.error ?? 'Ingestion failed.'}
        </p>
      )}
      <SidebarMenuAction
        showOnHover
        onClick={onAskDelete}
        aria-label={`Delete ${repo.name}`}
        className="top-1.5 right-1 bg-transparent"
      >
        <Trash2 />
      </SidebarMenuAction>
    </SidebarMenuItem>
  )
}
