import { Menu } from '@base-ui/react/menu'
import { Ellipsis, Moon, Sun } from 'lucide-react'
import { buttonVariants } from '@/components/ui/button'
import type { Theme } from '@/hooks/useTheme'

interface OverflowMenuProps {
  theme: Theme
  onToggleTheme: () => void
  /** Adds an "Open on GitHub" entry when set. */
  githubUrl: string | null
}

const ITEM =
  'flex w-full cursor-default items-center gap-2 rounded-control px-2 py-1.5 text-sm text-ink outline-none data-highlighted:bg-hover focus-visible:ring-2 focus-visible:ring-ring'

/** Small-screen home for the secondary header controls (theme, GitHub). Esc closes it. */
export function OverflowMenu({ theme, onToggleTheme, githubUrl }: OverflowMenuProps) {
  return (
    <Menu.Root>
      <Menu.Trigger
        aria-label="More options"
        className={buttonVariants({ variant: 'ghost', size: 'icon-sm' }) + ' sm:hidden'}
      >
        <Ellipsis />
      </Menu.Trigger>
      <Menu.Portal>
        <Menu.Positioner align="end" sideOffset={4} className="isolate z-50">
          <Menu.Popup className="min-w-44 rounded-lg bg-popover p-1 text-popover-foreground shadow-md ring-1 ring-foreground/10 outline-hidden">
            <Menu.Item className={ITEM} onClick={onToggleTheme}>
              {theme === 'dark' ? <Sun className="size-4" /> : <Moon className="size-4" />}
              Toggle theme
            </Menu.Item>
            {githubUrl && (
              <Menu.Item
                className={ITEM}
                render={<a href={githubUrl} target="_blank" rel="noreferrer noopener" />}
              >
                Open on GitHub
              </Menu.Item>
            )}
          </Menu.Popup>
        </Menu.Positioner>
      </Menu.Portal>
    </Menu.Root>
  )
}
