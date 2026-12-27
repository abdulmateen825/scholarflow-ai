import { useCallback, useEffect, useRef, useState } from 'react'
import { API, api, json } from './api'

export type CitationStyle = 'apa' | 'mla' | 'harvard'
export type Run = {
  id: string
  status: 'running' | 'failed' | 'done'
  progress: { stage?: number; stages?: string[]; message?: string }
  error: string
  created_at: string
}

/** Follows the drafting run of one assignment, including one that was started before this page opened. */
export function useRun(assignmentId: string, onDone: () => void) {
  const [run, setRun] = useState<Run | null>(null)
  const finished = useRef(onDone)
  useEffect(() => { finished.current = onDone })
  const id = run?.status === 'running' ? run.id : ''

  useEffect(() => { void api<Run | null>(`/assignments/${assignmentId}/runs/latest`).then(setRun, () => undefined) }, [assignmentId])

  useEffect(() => {
    if (!id) return
    // The browser reconnects by itself, and the server repeats the latest state each time.
    const events = new EventSource(`${API}/api/v1/runs/${id}/events`)
    events.onmessage = event => {
      const next: Run = JSON.parse(event.data)
      setRun(next)
      if (next.status === 'running') return
      events.close()
      if (next.status === 'done') finished.current()
    }
    return () => events.close()
  }, [id])

  const start = useCallback(async (prompt: string, style: CitationStyle) => setRun(await api<Run>(`/assignments/${assignmentId}/runs`, json('POST', { prompt, citation_style: style }))), [assignmentId])
  const resume = useCallback(async () => { if (run) setRun(await api<Run>(`/runs/${run.id}/resume`, { method: 'POST' })) }, [run])
  return { run, start, resume }
}
