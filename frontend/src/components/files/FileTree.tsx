import { useMemo, useState } from 'react'
import { ChevronRight, File, Folder, FolderOpen } from 'lucide-react'
import { GlideMenu } from '@/components/bui/GlideMenu'
import { SearchEmpty, SearchField } from '@/components/bui/SearchField'
import {
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarMenuSub,
  SidebarMenuSubButton,
  SidebarMenuSubItem,
} from '@/components/ui/sidebar'
import { buildTree, parentFolders, type TreeNode } from '@/lib/fileTree'
import { fuzzyRank, type FuzzyCandidate } from '@/lib/fuzzy'
import { cn } from '@/lib/utils'

const FILTER_RESULT_LIMIT = 100
/** Rows the glide highlight follows; hover is drawn by it, so the stock hover is cleared. */
const ROW = 'hover:bg-transparent data-active:bg-hover-2 data-active:text-ink'

interface FileTreeProps {
  /** Indexed files of the selected repo (folders are derived from their paths). */
  files: readonly FuzzyCandidate[]
  activePath: string | null
  onOpen: (path: string) => void
}

interface RowsProps {
  nodes: readonly TreeNode[]
  depth: number
  expanded: ReadonlySet<string>
  activePath: string | null
  onToggle: (path: string) => void
  onOpen: (path: string) => void
}

function FileRow({
  node,
  depth,
  active,
  onOpen,
}: {
  node: Extract<TreeNode, { kind: 'file' }>
  depth: number
  active: boolean
  onOpen: (path: string) => void
}) {
  const content = (
    <>
      <File aria-hidden="true" />
      <span className="min-w-0 flex-1 truncate text-left">{node.name}</span>
    </>
  )
  return depth === 0 ? (
    <SidebarMenuButton
      size="sm"
      data-menu-row
      className={ROW}
      isActive={active}
      aria-current={active ? 'true' : undefined}
      onClick={() => onOpen(node.path)}
    >
      {content}
    </SidebarMenuButton>
  ) : (
    <SidebarMenuSubButton
      size="sm"
      data-menu-row
      className={ROW}
      isActive={active}
      aria-current={active ? 'true' : undefined}
      render={
        <button type="button" className="w-full text-left" onClick={() => onOpen(node.path)} />
      }
    >
      {content}
    </SidebarMenuSubButton>
  )
}

function FolderRow({
  node,
  depth,
  open,
  onToggle,
}: {
  node: Extract<TreeNode, { kind: 'folder' }>
  depth: number
  open: boolean
  onToggle: (path: string) => void
}) {
  const Icon = open ? FolderOpen : Folder
  const content = (
    <>
      <Icon aria-hidden="true" />
      <span className="min-w-0 flex-1 truncate text-left">{node.name}</span>
      <ChevronRight
        aria-hidden="true"
        className={cn('ml-auto transition-transform', open && 'rotate-90')}
      />
    </>
  )
  return depth === 0 ? (
    <SidebarMenuButton
      size="sm"
      data-menu-row
      className={ROW}
      aria-expanded={open}
      onClick={() => onToggle(node.path)}
    >
      {content}
    </SidebarMenuButton>
  ) : (
    <SidebarMenuSubButton
      size="sm"
      data-menu-row
      className={ROW}
      render={
        <button
          type="button"
          className="w-full text-left"
          aria-expanded={open}
          onClick={() => onToggle(node.path)}
        />
      }
    >
      {content}
    </SidebarMenuSubButton>
  )
}

function TreeRows({ nodes, depth, expanded, activePath, onToggle, onOpen }: RowsProps) {
  const List = depth === 0 ? SidebarMenu : SidebarMenuSub
  const Item = depth === 0 ? SidebarMenuItem : SidebarMenuSubItem
  return (
    <List>
      {nodes.map((node) => (
        <Item key={node.path}>
          {node.kind === 'file' ? (
            <FileRow node={node} depth={depth} active={node.path === activePath} onOpen={onOpen} />
          ) : (
            <>
              <FolderRow
                node={node}
                depth={depth}
                open={expanded.has(node.path)}
                onToggle={onToggle}
              />
              {expanded.has(node.path) && (
                <TreeRows
                  nodes={node.children}
                  depth={depth + 1}
                  expanded={expanded}
                  activePath={activePath}
                  onToggle={onToggle}
                  onOpen={onOpen}
                />
              )}
            </>
          )}
        </Item>
      ))}
    </List>
  )
}

/** Collapsible "Files" group of the sidebar: the repo's indexed files as an expandable tree. */
export function FileTree({ files, activePath, onOpen }: FileTreeProps) {
  const [open, setOpen] = useState(true)
  const [expanded, setExpanded] = useState<ReadonlySet<string>>(new Set())
  const [revealedPath, setRevealedPath] = useState<string | null>(null)
  const [filter, setFilter] = useState('')
  const tree = useMemo(() => buildTree(files), [files])
  const query = filter.trim()
  const matches = useMemo(
    () => (query ? fuzzyRank(files, query).slice(0, FILTER_RESULT_LIMIT) : []),
    [files, query],
  )

  if (activePath !== revealedPath) {
    setRevealedPath(activePath)
    if (activePath) setExpanded((current) => new Set([...current, ...parentFolders(activePath)]))
  }

  const toggle = (path: string) =>
    setExpanded((current) => {
      const next = new Set(current)
      if (!next.delete(path)) next.add(path)
      return next
    })

  return (
    <SidebarGroup className="group-data-[collapsible=icon]:hidden">
      <SidebarGroupLabel
        render={<button type="button" />}
        aria-expanded={open}
        onClick={() => setOpen((current) => !current)}
        className="cursor-pointer text-ink-2 hover:bg-hover"
      >
        Files
        <ChevronRight
          aria-hidden="true"
          className={cn('ml-auto transition-transform', open && 'rotate-90')}
        />
      </SidebarGroupLabel>
      {open && (
        <SidebarGroupContent>
          <SearchField
            value={filter}
            onChange={(event) => setFilter(event.target.value)}
            placeholder="Filter files…"
            aria-label="Filter files"
            className="mb-2 h-7 text-xs"
          />
          {query ? (
            matches.length > 0 ? (
              <GlideMenu>
                <SidebarMenu>
                  {matches.map(({ item }) => (
                    <SidebarMenuItem key={item.path}>
                      <SidebarMenuButton
                        size="sm"
                        data-menu-row
                        className={ROW}
                        isActive={item.path === activePath}
                        aria-current={item.path === activePath ? 'true' : undefined}
                        onClick={() => onOpen(item.path)}
                      >
                        <File aria-hidden="true" />
                        <span className="min-w-0 flex-1 truncate text-left">{item.path}</span>
                      </SidebarMenuButton>
                    </SidebarMenuItem>
                  ))}
                </SidebarMenu>
              </GlideMenu>
            ) : (
              <SearchEmpty />
            )
          ) : (
            <GlideMenu>
              <TreeRows
                nodes={tree}
                depth={0}
                expanded={expanded}
                activePath={activePath}
                onToggle={toggle}
                onOpen={onOpen}
              />
            </GlideMenu>
          )}
        </SidebarGroupContent>
      )}
    </SidebarGroup>
  )
}
