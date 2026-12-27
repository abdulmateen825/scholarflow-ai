import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError, json } from '../lib/api'
import { documentPath } from '../lib/documents'
import type { DraftDocument } from '../lib/documents'

export type SaveState = 'saved' | 'dirty' | 'saving' | 'failed' | 'conflict'
export const SAVE_TEXT: Record<SaveState, string> = {
  saved: 'All changes saved', dirty: 'Saving soon', saving: 'Saving', failed: 'Not saved. Trying again', conflict: 'Changed in another tab',
}
const PAUSE = 1200
const RETRY = 8000

/** Saves the page shortly after typing stops, one request at a time, and never over a newer copy. */
export function useAutosave(assignmentId: string, initial: DraftDocument, read: () => Pick<DraftDocument, 'content' | 'author' | 'citation_style'>) {
  const [state, setState] = useState<SaveState>('saved')
  const reader = useRef(read)
  const box = useRef({ revision: initial.revision, edits: 0, saved: 0, timer: 0, running: null as Promise<boolean> | null, conflict: false })
  useEffect(() => { reader.current = read })

  const flush = useCallback(async (): Promise<boolean> => {
    const now = box.current
    window.clearTimeout(now.timer)
    while (now.running) await now.running
    if (now.conflict) return false
    if (now.edits === now.saved) return true
    const send = async () => {
      const edits = now.edits
      setState('saving')
      try {
        const saved = await api<DraftDocument>(documentPath(assignmentId), json('PUT', { ...reader.current(), revision: now.revision }), 45_000)
        now.revision = saved.revision
        now.saved = edits
        setState(now.edits === edits ? 'saved' : 'dirty')
        return true
      } catch (error) {
        now.conflict = error instanceof ApiError && error.status === 409
        setState(now.conflict ? 'conflict' : 'failed')
        if (!now.conflict) now.timer = window.setTimeout(() => void flush(), RETRY)
        return false
      } finally { now.running = null }
    }
    now.running = send()
    return (await now.running) && (now.edits === now.saved || flush())
  }, [assignmentId])

  const changed = useCallback(() => {
    const now = box.current
    now.edits += 1
    if (now.conflict) return
    setState(value => (value === 'saving' ? value : 'dirty'))
    window.clearTimeout(now.timer)
    now.timer = window.setTimeout(() => void flush(), PAUSE)
  }, [flush])

  /** Takes over a copy the server has just written, such as a restored version. */
  const adopt = useCallback((next: DraftDocument) => {
    const now = box.current
    window.clearTimeout(now.timer)
    Object.assign(now, { revision: next.revision, saved: now.edits, conflict: false })
    setState('saved')
  }, [])

  useEffect(() => { const now = box.current; return () => window.clearTimeout(now.timer) }, [])
  return { state, flush, changed, adopt }
}
