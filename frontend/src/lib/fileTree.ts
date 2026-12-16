export interface TreeFolder {
  kind: 'folder'
  name: string
  /** Full path from the repo root, no trailing slash. */
  path: string
  children: TreeNode[]
}

export interface TreeFile {
  kind: 'file'
  name: string
  path: string
}

export type TreeNode = TreeFolder | TreeFile

function compareNodes(a: TreeNode, b: TreeNode): number {
  if (a.kind !== b.kind) return a.kind === 'folder' ? -1 : 1
  return a.name.localeCompare(b.name)
}

function sortDeep(nodes: TreeNode[]): TreeNode[] {
  for (const node of nodes) if (node.kind === 'folder') sortDeep(node.children)
  return nodes.sort(compareNodes)
}

/** Nested folders and files from flat repo-relative paths; folders first, then alphabetical. */
export function buildTree(files: readonly { path: string }[]): TreeNode[] {
  const root: TreeNode[] = []
  const folders = new Map<string, TreeFolder>()
  for (const { path } of files) {
    const segments = path.split('/')
    const name = segments.pop() ?? path
    let siblings = root
    for (let depth = 0; depth < segments.length; depth++) {
      const folderPath = segments.slice(0, depth + 1).join('/')
      let folder = folders.get(folderPath)
      if (!folder) {
        folder = {
          kind: 'folder',
          name: segments[depth] ?? folderPath,
          path: folderPath,
          children: [],
        }
        folders.set(folderPath, folder)
        siblings.push(folder)
      }
      siblings = folder.children
    }
    siblings.push({ kind: 'file', name, path })
  }
  return sortDeep(root)
}

/** Folder paths above a file path, outermost first: `a/b/c.py` gives `a`, `a/b`. */
export function parentFolders(path: string): string[] {
  const segments = path.split('/').slice(0, -1)
  return segments.map((_, index) => segments.slice(0, index + 1).join('/'))
}
