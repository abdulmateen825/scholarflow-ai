type Metrics = { burstiness_score:number; avg_sentence_length:number; filler_phrases_found:string[]; paragraphs_rewritten:number; paragraphs_skipped:number; citations_preserved:number; protected_tokens_preserved:number }

export function HumanizerMetricsBadge({ before, after }: { before:Metrics; after:Metrics }) {
  const tokenRate = before.protected_tokens_preserved ? Math.round(after.protected_tokens_preserved / before.protected_tokens_preserved * 100) : 100
  return <div className="humanizer-metrics" aria-live="polite">
    <div><small>Rhythm / burstiness</small><strong>{before.burstiness_score.toFixed(1)} → {after.burstiness_score.toFixed(1)}</strong></div>
    <div><small>Clichés removed</small><strong>{Math.max(0,before.filler_phrases_found.length-after.filler_phrases_found.length)}</strong></div>
    <div><small>Citations &amp; numbers preserved</small><strong>{tokenRate}%</strong></div>
    <small>{before.paragraphs_rewritten} paragraphs polished · {before.paragraphs_skipped} unchanged</small>
  </div>
}
