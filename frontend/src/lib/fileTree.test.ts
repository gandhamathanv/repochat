import { describe, expect, it } from 'vitest'
import { buildTree, parentFolders, type TreeNode } from './fileTree'

const paths = (files: string[]) => files.map((path) => ({ path }))

function outline(nodes: readonly TreeNode[]): string[] {
  return nodes.flatMap((node) =>
    node.kind === 'folder'
      ? [`${node.name}/`, ...outline(node.children).map((l) => `  ${l}`)]
      : [node.name],
  )
}

describe('buildTree', () => {
  it('returns an empty tree for no files', () => {
    expect(buildTree([])).toEqual([])
  })

  it('nests folders and puts folders before files, each alphabetical', () => {
    const tree = buildTree(
      paths([
        'setup.py',
        'api/tokens.py',
        'README.md',
        'api/models/user.py',
        'tests/a.py',
        'api/app.py',
      ]),
    )
    expect(outline(tree)).toEqual([
      'api/',
      '  models/',
      '    user.py',
      '  app.py',
      '  tokens.py',
      'tests/',
      '  a.py',
      'README.md',
      'setup.py',
    ])
  })

  it('gives every node its full path', () => {
    const [api] = buildTree(paths(['api/models/user.py']))
    expect(api).toMatchObject({ kind: 'folder', name: 'api', path: 'api' })
    const models = api?.kind === 'folder' ? api.children[0] : undefined
    expect(models).toMatchObject({ path: 'api/models' })
    expect(models?.kind === 'folder' && models.children[0]).toEqual({
      kind: 'file',
      name: 'user.py',
      path: 'api/models/user.py',
    })
  })
})

describe('parentFolders', () => {
  it('lists ancestor folders outermost first, none for a root file', () => {
    expect(parentFolders('a/b/c.py')).toEqual(['a', 'a/b'])
    expect(parentFolders('README.md')).toEqual([])
  })
})
