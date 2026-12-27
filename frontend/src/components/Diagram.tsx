import { useEffect, useState } from 'react'
import { draw } from '../lib/mermaid'
import { Icon } from './ui'

/** Draws Mermaid code. While someone types, the last good drawing stays until the new one is ready. */
export function Diagram({ code, label, wait = 0 }: { code: string; label: string; wait?: number }) {
  const [result, setResult] = useState<{ code: string; svg: string; error: string }>({ code: '', svg: '', error: '' })

  useEffect(() => {
    let current = true
    const timer = window.setTimeout(() => {
      draw(code).then(
        svg => { if (current) setResult({ code, svg, error: '' }) },
        (error: Error) => { if (current) setResult({ code, svg: '', error: error.message }) },
      )
    }, wait)
    return () => { current = false; window.clearTimeout(timer) }
  }, [code, wait])

  if (result.error && result.code === code) {
    return (
      <div className="diagram-error" role="status">
        <p><Icon name="alert" /><b>This diagram has a mistake in its code</b></p>
        <pre>{result.error}</pre>
      </div>
    )
  }
  if (!result.svg) return <div className="diagram-wait" role="status">Drawing the diagram</div>
  // Mermaid's strict mode cleans this markup before returning it.
  return <div className="diagram" role="img" aria-label={label || 'Diagram'} dangerouslySetInnerHTML={{ __html: result.svg }} />
}
