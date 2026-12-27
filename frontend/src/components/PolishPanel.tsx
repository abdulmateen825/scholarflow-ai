import { useEffect, useState } from 'react'
import { motion } from 'motion/react'
import { api, json, messageOf } from '../lib/api'
import { notify } from '../lib/feedback'
import type { AssignmentDraft } from '../lib/types'
import { Button } from './ui'

const TONES = [
  { value: 'natural_student', name: 'Natural', help: 'Clear student voice with varied sentences.' },
  { value: 'concise_academic', name: 'Concise', help: 'Tighter academic prose, less repetition.' },
  { value: 'conversational', name: 'Conversational', help: 'Easier to read, still fit for coursework.' },
] as const

type Metrics = { burstiness_score: number; opener_diversity_score: number; avg_sentence_length: number; filler_phrases_found: string[] }
type Result = { configured: boolean; refined_draft: AssignmentDraft | null; before_metrics: Metrics; after_metrics: Metrics; message: string }

const ROWS: { name: string; read: (metrics: Metrics) => string }[] = [
  { name: 'Words per sentence', read: metrics => metrics.avg_sentence_length.toFixed(0) },
  { name: 'Variation in sentence length', read: metrics => metrics.burstiness_score.toFixed(1) },
  { name: 'Different sentence openings', read: metrics => `${Math.round(metrics.opener_diversity_score * 100)}%` },
  { name: 'Stock phrases', read: metrics => String(metrics.filler_phrases_found.length) },
]

type Props = { assignmentId: string; again: boolean; onBusy: (busy: boolean) => void; onPolished: () => Promise<void> }

export function PolishPanel({ assignmentId, again, onBusy, onPolished }: Props) {
  const [ready, setReady] = useState<boolean | null>(null)
  const [tone, setTone] = useState<(typeof TONES)[number]['value']>('natural_student')
  const [sample, setSample] = useState('')
  const [notes, setNotes] = useState('')
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<Result | null>(null)

  useEffect(() => {
    api<{ enabled: boolean; configured: boolean }>('/humanizer/status').then(status => setReady(status.enabled && status.configured)).catch(() => setReady(false))
  }, [])

  const polish = async () => {
    setBusy(true)
    onBusy(true)
    try {
      const next = await api<Result>('/humanizer/refine', json('POST', {
        assignment_id: assignmentId, tone, style_sample: sample.trim() || null, personal_notes: notes.trim() || null, save_to_assignment: true,
      }), 120_000)
      if (next.configured) {
        setResult(next)
        await onPolished()
        notify.done('Polished version saved. Your original draft is unchanged.')
      } else notify.error('The draft could not be polished this time. Your original is unchanged.')
    } catch (error) {
      notify.error(messageOf(error))
    } finally {
      setBusy(false)
      onBusy(false)
    }
  }

  return (
    <section className="margin-block">
      <h2>{again ? 'Polish again' : 'Polish the draft'}</h2>
      <p>Rewrites the wording of your saved draft. Citations, numbers and key terms are kept as they are.</p>
      <fieldset className="tones">
        <legend>Tone</legend>
        {TONES.map(option => (
          <label key={option.value} className={tone === option.value ? 'is-on' : ''}>
            <input type="radio" name="tone" checked={tone === option.value} onChange={() => setTone(option.value)} />
            <span><b>{option.name}</b><small>{option.help}</small></span>
          </label>
        ))}
      </fieldset>
      <details>
        <summary>Match your own writing</summary>
        <label className="field"><span>A paragraph you wrote</span><textarea rows={4} maxLength={1500} value={sample} onChange={event => setSample(event.target.value)} /></label>
        <label className="field"><span>Class notes to work in</span><textarea rows={4} maxLength={3000} value={notes} onChange={event => setNotes(event.target.value)} /></label>
      </details>
      <Button tone="primary" busy={busy} disabled={!ready} onClick={() => void polish()}>{busy ? 'Polishing' : again ? 'Polish again' : 'Polish draft'}</Button>
      {ready === false && <p className="hint">Polishing is not available on this server right now.</p>}
      {result && (
        <motion.table className="metrics" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>
          <caption>What changed</caption>
          <thead><tr><th scope="col">Measure</th><th scope="col">Before</th><th scope="col">After</th></tr></thead>
          <tbody>{ROWS.map(row => <tr key={row.name}><th scope="row">{row.name}</th><td>{row.read(result.before_metrics)}</td><td>{row.read(result.after_metrics)}</td></tr>)}</tbody>
        </motion.table>
      )}
    </section>
  )
}
