type Metrics = { burstiness_score:number; opener_diversity_score:number; avg_sentence_length:number; filler_phrases_found:string[]; paragraphs_rewritten:number; paragraphs_skipped:number; citations_preserved:number; protected_tokens_preserved:number }

export function HumanizerMetricsBadge({ before, after }: { before:Metrics; after:Metrics }) {
  return <div className="humanizer-metrics" aria-live="polite">
    <div><small>Rhythm / burstiness</small><strong>{before.burstiness_score.toFixed(1)} -&gt; {after.burstiness_score.toFixed(1)}</strong></div>
    <div><small>Sentence Variety / Opener Diversity</small><strong>{before.opener_diversity_score.toFixed(2)} -&gt; {after.opener_diversity_score.toFixed(2)}</strong></div>
    <div><small>Cliches removed</small><strong>{Math.max(0,before.filler_phrases_found.length-after.filler_phrases_found.length)}</strong></div>
    <div><small>Citations preserved</small><strong>{after.citations_preserved}</strong></div>
    <small>{before.paragraphs_rewritten} paragraphs polished - {before.paragraphs_skipped} unchanged</small>
  </div>
}
