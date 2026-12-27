import { useEffect, useState } from 'react'
import { motion } from 'motion/react'
import { api, json, messageOf } from '../lib/api'
import { notify } from '../lib/feedback'
import type { DraftDocument } from '../lib/documents'
import { Button } from './ui'

const TONES = [
  { value: 'natural_student', name: 'Natural', help: 'Clear student voice with varied sentences.' },
  { value: 'concise_academic', name: 'Concise', help: 'Tighter academic prose, less repetition.' },
  { value: 'conversational', name: 'Conversational', help: 'Easier to read, still fit for coursework.' },
] as const

type Metrics = { burstiness_score: number; opener_diversity_score: number; avg_sentence_length: number; filler_phrases_found: string[] }
type Result = { document: DraftDocument; changed: number; paragraphs: number; before: Metrics; after: Metrics }

const ROWS: { name: string; read: (metrics: Metrics) => string }[] = [
  { name: 'Words per sentence', read: metrics => metrics.avg_sentence_length.toFixed(0) },
  { name: 'Variation in sentence length', read: metrics => metrics.burstiness_score.toFixed(1) },
  { name: 'Different sentence openings', read: metrics => `${Math.round(metrics.opener_diversity_score * 100)}%` },
  { name: 'Stock phrases', read: metrics => String(metrics.filler_phrases_found.length) },
]

type Props = { assignmentId: string; disabled: boolean; before: () => Promise<boolean>; onBusy: (busy: boolean) => void; onPolished: (next: DraftDocument) => void }

export function PolishPanel({ assignmentId, disabled, before, onBusy, onPolished }: Props) {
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
      if (!(await before())) throw new Error('Your draft has to be saved first. Try again once it is.')
      const next = await api<Result>(`/assignments/${assignmentId}/document/polish`, json('POST', { tone, style_sample: sample.trim() || null, personal_notes: notes.trim() || null }), 240_000)
      setResult(next)
      onPolished(next.document)
      notify.done(next.changed ? `${next.changed} of ${next.paragraphs} paragraphs reworded. The earlier wording is in Versions.` : 'Nothing was changed.')
    } catch (error) {
      notify.error(messageOf(error))
    } finally {
      setBusy(false)
      onBusy(false)
    }
  }

  return (
    <details className="margin-block margin-fold">
      <summary>Polish the wording</summary>
      <p>Rewords the draft in place. Citations, numbers and key terms stay as they are, and the earlier wording is kept in Versions.</p>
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
      <Button busy={busy} disabled={!ready || disabled} onClick={() => void polish()}>{busy ? 'Polishing' : 'Polish draft'}</Button>
      {ready === false && <p className="hint">Polishing is not available on this server right now.</p>}
      {result && (
        <motion.table className="metrics" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>
          <caption>What changed</caption>
          <thead><tr><th scope="col">Measure</th><th scope="col">Before</th><th scope="col">After</th></tr></thead>
          <tbody>{ROWS.map(row => <tr key={row.name}><th scope="row">{row.name}</th><td>{row.read(result.before)}</td><td>{row.read(result.after)}</td></tr>)}</tbody>
        </motion.table>
      )}
    </details>
  )
}
