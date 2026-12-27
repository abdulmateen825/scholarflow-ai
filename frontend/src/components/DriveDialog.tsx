import { useState } from 'react'
import type { FormEvent } from 'react'
import { api, json, messageOf } from '../lib/api'
import { notify } from '../lib/feedback'
import type { Assignment } from '../lib/types'
import { Button, Icon, Modal } from './ui'

type DriveFile = { id?: string; name?: string; title?: string }
type DriveResponse = DriveFile[] | { files?: DriveFile[]; results?: DriveFile[]; content?: DriveFile[] }

export function DriveDialog({ assignmentId, open, onClose, onAttached }: { assignmentId: string; open: boolean; onClose: () => void; onAttached: (assignment: Assignment) => void }) {
  const [query, setQuery] = useState('')
  const [files, setFiles] = useState<DriveFile[] | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState('')

  const search = async (event: FormEvent) => {
    event.preventDefault()
    setBusy('search')
    setError('')
    try {
      const found = await api<DriveResponse>(`/drive/files?query=${encodeURIComponent(query)}`, undefined, 60_000)
      const list = Array.isArray(found) ? found : found.files ?? found.results ?? found.content ?? []
      setFiles(list.filter(file => file.id))
    } catch (failure) {
      setFiles(null)
      setError(`${messageOf(failure)} You can also upload the file from your computer.`)
    } finally {
      setBusy('')
    }
  }
  const attach = async (id: string) => {
    setBusy(id)
    setError('')
    try {
      await api(`/assignments/${assignmentId}/attach-drive`, json('POST', { file_id: id }), 60_000)
      onAttached(await api<Assignment>(`/assignments/${assignmentId}`))
      notify.done('Drive file attached.')
      onClose()
    } catch (failure) {
      setError(messageOf(failure))
    } finally {
      setBusy('')
    }
  }

  return (
    <Modal open={open} onClose={onClose} title="Attach from Google Drive">
      <form className="drive-search" onSubmit={search}>
        <label className="search"><Icon name="search" /><span className="sr-only">Search your Drive</span>
          <input type="search" autoFocus maxLength={300} value={query} onChange={event => setQuery(event.target.value)} placeholder="Search by file name" />
        </label>
        <Button tone="primary" type="submit" busy={busy === 'search'}>Search</Button>
      </form>
      {error && <p className="form-error" role="alert"><Icon name="alert" />{error}</p>}
      {files && !files.length && <p>No files match. Try a shorter part of the name.</p>}
      {!!files?.length && (
        <ul className="files drive-files">
          {files.map(file => (
            <li key={file.id}><Icon name="file" /><span>{file.name || file.title || 'Untitled file'}</span>
              <Button busy={busy === file.id} disabled={!!busy} onClick={() => void attach(file.id!)}>Attach</Button></li>
          ))}
        </ul>
      )}
    </Modal>
  )
}
