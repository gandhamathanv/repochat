import { useRef, useState, type DragEvent, type FormEvent } from 'react'
import { Upload } from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { MAX_ZIP_MB, validateZip } from '@/lib/repo'
import { AddRepoForm } from './AddRepoForm'

export type AddRepoTab = 'url' | 'zip'

interface AddRepoDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  onAddUrl: (url: string) => Promise<void>
  onUploadZip: (file: File) => Promise<void>
  /** Tab shown when the dialog opens; defaults to the GitHub URL tab. */
  initialTab?: AddRepoTab
}

export function AddRepoDialog({
  open,
  onOpenChange,
  onAddUrl,
  onUploadZip,
  initialTab = 'url',
}: AddRepoDialogProps) {
  const [file, setFile] = useState<File | null>(null)
  const [tab, setTab] = useState<string>(initialTab)
  const [wasOpen, setWasOpen] = useState(open)
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  const [dragging, setDragging] = useState(false)
  const fileInput = useRef<HTMLInputElement>(null)

  if (open !== wasOpen) {
    setWasOpen(open)
    if (open) {
      setTab(initialTab)
      setError(null)
    }
  }

  const pickFile = (picked: File | undefined) => {
    if (!picked) return
    const problem = validateZip(picked)
    setError(problem)
    setFile(problem ? null : picked)
  }

  const onDrop = (event: DragEvent) => {
    event.preventDefault()
    setDragging(false)
    pickFile(event.dataTransfer.files[0])
  }

  const submitZip = async (event: FormEvent) => {
    event.preventDefault()
    if (!file || pending) return
    setPending(true)
    setError(null)
    try {
      await onUploadZip(file)
      setFile(null)
      onOpenChange(false)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Could not add the repository.')
    } finally {
      setPending(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Add repository</DialogTitle>
          <DialogDescription>
            Paste a public GitHub URL or upload a .zip. Indexing progress shows in the sidebar.
          </DialogDescription>
        </DialogHeader>
        <Tabs
          value={tab}
          onValueChange={(value) => {
            setTab(String(value))
            setError(null)
          }}
        >
          <TabsList>
            <TabsTrigger value="url">GitHub URL</TabsTrigger>
            <TabsTrigger value="zip">Upload .zip</TabsTrigger>
          </TabsList>
          <TabsContent value="url" className="pt-3">
            <AddRepoForm onAddUrl={onAddUrl} onAdded={() => onOpenChange(false)} autoFocus />
          </TabsContent>
          <TabsContent value="zip" className="pt-3">
            <form onSubmit={(event) => void submitZip(event)} className="flex flex-col gap-3">
              <div
                onDragOver={(event) => {
                  event.preventDefault()
                  setDragging(true)
                }}
                onDragLeave={() => setDragging(false)}
                onDrop={onDrop}
                className={`flex flex-col items-center gap-2 rounded-lg border border-dashed p-6 text-center text-sm ${dragging ? 'border-primary bg-muted' : ''}`}
              >
                <Upload className="size-5 text-muted-foreground" aria-hidden="true" />
                <p>{file ? file.name : 'Drop a .zip here or'}</p>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => fileInput.current?.click()}
                >
                  Choose file
                </Button>
                <input
                  ref={fileInput}
                  type="file"
                  accept=".zip,application/zip"
                  className="sr-only"
                  aria-label="Zip file"
                  onChange={(event) => pickFile(event.target.files?.[0])}
                />
                <p className="text-xs text-muted-foreground">.zip only, ≤ {MAX_ZIP_MB} MB</p>
              </div>
              {error && (
                <p role="alert" className="text-sm text-red-ink">
                  {error}
                </p>
              )}
              <Button type="submit" disabled={!file || pending}>
                {pending ? 'Adding…' : 'Add repository'}
              </Button>
            </form>
          </TabsContent>
        </Tabs>
      </DialogContent>
    </Dialog>
  )
}
