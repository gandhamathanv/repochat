import { useMemo, useRef, useState } from 'react'
import { ChatComposer, type ChatComposerHandle } from '@/components/chat/ChatComposer'
import { ChatThread } from '@/components/chat/ChatThread'
import { SessionUsage } from '@/components/chat/SessionUsage'
import { AddRepoDialog, type AddRepoTab } from '@/components/repos/AddRepoDialog'
import { NoRepoState } from '@/components/repos/NoRepoState'
import { RepoSidebar } from '@/components/repos/RepoSidebar'
import { FileViewer } from '@/components/files/FileViewer'
import { SourcePanel } from '@/components/source/SourcePanel'
import { AppHeader } from '@/components/layout/AppHeader'
import { Sheet, SheetContent, SheetDescription, SheetTitle } from '@/components/ui/sheet'
import { SidebarInset, SidebarProvider } from '@/components/ui/sidebar'
import { TooltipProvider } from '@/components/ui/tooltip'
import { useChat } from '@/hooks/useChat'
import { useFileContent } from '@/hooks/useFileContent'
import { useRepoFiles } from '@/hooks/useRepoFiles'
import { useIngestStatus } from '@/hooks/useIngestStatus'
import { useRepos } from '@/hooks/useRepos'
import { useMediaQuery } from '@/hooks/useMediaQuery'
import { useSessionUsage } from '@/hooks/useSessionUsage'
import { useTheme } from '@/hooks/useTheme'
import { CONTEXT_WINDOW } from '@/lib/config'
import { sameFileHighlights, type HighlightRange } from '@/lib/highlights'
import type { Source } from '@/types/api'

const ASIDE_QUERY = '(min-width: 1024px)'

/** Repo-fact sources use paths like `<repo>`; they have no file to open. */
function isSyntheticPath(path: string): boolean {
  return path.startsWith('<')
}

function composerBlock(
  repoName: string | null,
  status: string | undefined,
  hasRepos: boolean,
): string | null {
  if (!repoName)
    return hasRepos ? 'Select a repository to start chatting.' : 'Add a repository first.'
  if (status === 'failed') return 'Indexing failed for this repository.'
  if (status !== 'ready') return 'Still indexing this repository…'
  return null
}

export default function App() {
  const repos = useRepos()
  const { theme, toggle } = useTheme()
  const wideScreen = useMediaQuery(ASIDE_QUERY)
  const [addOpen, setAddOpen] = useState(false)
  const [addTab, setAddTab] = useState<AddRepoTab>('url')
  const composer = useRef<ChatComposerHandle>(null)
  const [opened, setOpened] = useState<
    | { kind: 'source'; repoId: string; source: Source; highlights: HighlightRange[] }
    | { kind: 'file'; repoId: string; path: string }
    | null
  >(null)

  useIngestStatus(repos.repos, repos.replace)

  const repo = repos.repos.find((item) => item.id === repos.selectedId) ?? null
  const chat = useChat(repo?.id ?? null)
  const mentionCandidates = useRepoFiles(repo?.id ?? null, repo?.status === 'ready')
  const usages = useMemo(() => chat.turns.map((turn) => turn.usage), [chat.turns])
  const sessionUsage = useSessionUsage(repo?.id ?? null, usages)
  const panel = opened && opened.repoId === repo?.id ? opened : null
  const openSource = panel?.kind === 'source' ? panel.source : null
  const openFilePath = panel?.kind === 'file' ? panel.path : null
  const sourceFilePath = openSource && !isSyntheticPath(openSource.path) ? openSource.path : null
  const activePath = openFilePath ?? sourceFilePath
  const fileContent = useFileContent(repo?.id ?? null, activePath)
  const treeFiles = useMemo(
    () => mentionCandidates.filter((candidate) => candidate.kind === 'file'),
    [mentionCandidates],
  )
  const block = composerBlock(repo?.name ?? null, repo?.status, repos.repos.length > 0)

  const githubUrl = repo?.source === 'github' ? repo.url : null
  const closePanel = () => setOpened(null)
  const openAddDialog = (tab: AddRepoTab) => {
    setAddTab(tab)
    setAddOpen(true)
  }
  const panelOpen = panel !== null

  const askAboutFile = (path: string) => {
    composer.current?.insertMention(path, 'file')
    if (!wideScreen) closePanel()
  }

  const showSnippet = openSource !== null && fileContent.file === null
  const renderPanel = () =>
    showSnippet ? (
      <SourcePanel source={openSource} onClose={closePanel} />
    ) : activePath ? (
      <FileViewer
        key={`${activePath}:${openSource?.n ?? ''}`}
        path={activePath}
        file={fileContent.file}
        loading={fileContent.loading}
        error={fileContent.error}
        onClose={closePanel}
        onAsk={askAboutFile}
        highlights={panel?.kind === 'source' ? panel.highlights : undefined}
        focusN={openSource?.n}
      />
    ) : null

  return (
    <TooltipProvider>
      <SidebarProvider className="h-dvh overflow-hidden">
        <RepoSidebar
          repos={repos.repos}
          selectedId={repos.selectedId}
          loading={repos.loading}
          error={repos.error}
          onSelect={repos.select}
          onDelete={repos.remove}
          onAdd={() => openAddDialog('url')}
          files={treeFiles}
          activeFilePath={activePath}
          onOpenFile={(path) => repo && setOpened({ kind: 'file', repoId: repo.id, path })}
        />
        <SidebarInset className="min-w-0 overflow-hidden">
          <AppHeader
            repoName={repo?.name ?? null}
            commitSha={repo?.commit_sha ?? null}
            githubUrl={githubUrl}
            theme={theme}
            onToggleTheme={toggle}
            onNewChat={chat.reset}
            newChatDisabled={chat.turns.length === 0 || chat.streaming}
          >
            {repo && <SessionUsage usage={sessionUsage} contextWindow={CONTEXT_WINDOW} />}
          </AppHeader>
          <div className="flex min-h-0 flex-1">
            <div className="flex min-w-0 flex-1 flex-col">
              <div className="min-h-0 flex-1">
                {repo ? (
                  <ChatThread
                    turns={chat.turns}
                    canAsk={block === null && !chat.streaming}
                    onAsk={(question) => void chat.send(question)}
                    onOpenSource={(source, turnSources) =>
                      repo &&
                      setOpened({
                        kind: 'source',
                        repoId: repo.id,
                        source,
                        highlights: sameFileHighlights(source, turnSources),
                      })
                    }
                    onRetry={() => void chat.retry()}
                  />
                ) : (
                  <NoRepoState
                    hasRepos={repos.repos.length > 0}
                    onAddUrl={repos.addByUrl}
                    onChooseZip={() => openAddDialog('zip')}
                  />
                )}
              </div>
              <ChatComposer
                streaming={chat.streaming}
                disabledReason={block}
                mentionCandidates={mentionCandidates}
                onSend={(text, mentions) => void chat.send(text, mentions)}
                onStop={chat.stop}
                onAddRepository={() => openAddDialog('url')}
                composerRef={composer}
              />
            </div>
            {panelOpen && wideScreen && (
              <div
                className="w-[clamp(24rem,42vw,46rem)] shrink-0 border-l"
                onKeyDown={(event) => event.key === 'Escape' && closePanel()}
              >
                {renderPanel()}
              </div>
            )}
          </div>
        </SidebarInset>
      </SidebarProvider>
      {panelOpen && !wideScreen && (
        <Sheet open onOpenChange={(open) => !open && closePanel()}>
          <SheetContent
            side="right"
            showCloseButton={false}
            className="w-full gap-0 p-0 sm:max-w-md"
          >
            <SheetTitle className="sr-only">{showSnippet ? 'Source' : 'File'}</SheetTitle>
            <SheetDescription className="sr-only">
              {showSnippet ? 'Cited code in context' : 'Full file content'}
            </SheetDescription>
            {renderPanel()}
          </SheetContent>
        </Sheet>
      )}
      <AddRepoDialog
        open={addOpen}
        onOpenChange={setAddOpen}
        initialTab={addTab}
        onAddUrl={repos.addByUrl}
        onUploadZip={(file) => repos.upload(file)}
      />
    </TooltipProvider>
  )
}
