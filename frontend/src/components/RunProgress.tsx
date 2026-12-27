import { useEffect, useState } from 'react'
import type { Run } from '../lib/runs'
import { Button, Icon } from './ui'

function useElapsed(since: string) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => { const timer = window.setInterval(() => setNow(Date.now()), 1000); return () => window.clearInterval(timer) }, [])
  const seconds = Math.max(0, Math.floor((now - Date.parse(since)) / 1000))
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
}

/** The steps of a draft, ticked off as the server finishes them. */
export function RunProgress({ run }: { run: Run }) {
  const elapsed = useElapsed(run.created_at)
  const { stage = 0, stages = [], message = 'Starting' } = run.progress
  return (
    <section className="card run" aria-labelledby="run-title">
      <h2 id="run-title">Writing your draft</h2>
      <p role="status">{message}</p>
      <ol className="run-steps">
        {stages.map((name, index) => (
          <li key={name} className={index < stage ? 'is-done' : index === stage ? 'is-now' : ''} aria-current={index === stage ? 'step' : undefined}>
            {index < stage ? <Icon name="check" /> : index === stage ? <span className="spinner" aria-hidden="true" /> : <Icon name="circle" />}
            {name}
          </li>
        ))}
      </ol>
      <p className="hint">{elapsed} so far. Free writing services limit how fast this goes, so allow several minutes. You can leave this page, and your saved draft stays as it is until the new one is ready.</p>
    </section>
  )
}

export function RunStopped({ run, busy, onResume }: { run: Run; busy: boolean; onResume: () => void }) {
  return (
    <section className="card run" role="alert">
      <h2>The draft stopped part way</h2>
      <p>{run.error}</p>
      <p className="hint">Finished steps are kept and your saved draft has not changed.</p>
      <div className="actions"><Button tone="primary" icon="replay" busy={busy} onClick={onResume}>Continue the draft</Button></div>
    </section>
  )
}
