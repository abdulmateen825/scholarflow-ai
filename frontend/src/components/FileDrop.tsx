import { useState } from 'react'
import { notify } from '../lib/feedback'
import { Icon } from './ui'

const MAX = 15 * 1024 * 1024

export function FileDrop({ onFiles, busy = false }: { onFiles: (files: File[]) => void; busy?: boolean }) {
  const [over, setOver] = useState(false)
  const take = (list: FileList | null) => {
    const files = Array.from(list ?? [])
    const good = files.filter(file => /\.(pdf|docx)$/i.test(file.name) && file.size <= MAX)
    if (good.length < files.length) notify.error('Only PDF and DOCX files up to 15 MB can be attached. The others were skipped.')
    if (good.length) onFiles(good)
  }
  return (
    <label className={`drop ${over ? 'is-over' : ''}`}
      onDragOver={event => { event.preventDefault(); setOver(true) }}
      onDragLeave={() => setOver(false)}
      onDrop={event => { event.preventDefault(); setOver(false); if (!busy) take(event.dataTransfer.files) }}>
      <Icon name="upload" size={22} />
      <span><b>{busy ? 'Uploading and reading the text' : over ? 'Drop to attach' : 'Choose files or drop them here'}</b><small>PDF or DOCX, up to 15 MB each</small></span>
      <input type="file" accept=".pdf,.docx" multiple disabled={busy} onChange={event => { take(event.currentTarget.files); event.currentTarget.value = '' }} />
    </label>
  )
}
