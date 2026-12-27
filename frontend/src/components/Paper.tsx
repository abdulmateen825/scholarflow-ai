import type { ReactNode } from 'react'
import ReactMarkdown from 'react-markdown'
import type { AssignmentDraft, DraftReference } from '../lib/types'
import { SectionFigures } from './Figure'

function Citation({ reference, children }: { reference: DraftReference; children: ReactNode }) {
  return (
    <span className="cite">
      <a href={reference.url || undefined} target="_blank" rel="noreferrer" aria-label={`Source ${reference.id}: ${reference.title}`}>{children}</a>
      <span className="cite-card" aria-hidden="true"><b>{reference.title}</b><small>{hostOf(reference.url)}</small></span>
    </span>
  )
}

function hostOf(url: string) {
  try { return new URL(url).hostname.replace(/^www\./, '') } catch { return '' }
}

export function PaperBody({ text, references }: { text: string; references: DraftReference[] }) {
  const linked = text.replace(/\[(\d+)\](?!\()/g, (mark, id) => (references.some(item => item.id === Number(id)) ? `[${id}](#source-${id})` : mark))
  return (
    <ReactMarkdown components={{
      a: ({ href, children }) => {
        const reference = references.find(item => `#source-${item.id}` === href)
        return reference ? <Citation reference={reference}>{children}</Citation> : <a href={href} target="_blank" rel="noreferrer">{children}</a>
      },
    }}>{linked}</ReactMarkdown>
  )
}

export function References({ items }: { items: DraftReference[] }) {
  if (!items.length) return null
  return (
    <section className="references">
      <h3>References</h3>
      <ol>{items.map(item => <li key={item.id} value={item.id}>{item.url ? <a href={item.url} target="_blank" rel="noreferrer">{item.title}</a> : item.title}<small>{hostOf(item.url)}</small></li>)}</ol>
    </section>
  )
}

export function Paper({ draft, title }: { draft: AssignmentDraft; title: string }) {
  return (
    <article className="paper">
      <h2 className="paper-title">{title}</h2>
      {draft.author && <p className="paper-author">{draft.author}</p>}
      {draft.sections.map((section, index) => (
        <section key={index}>
          {section.heading && <h3>{section.heading}</h3>}
          <PaperBody text={section.body} references={draft.references} />
          <SectionFigures section={section} />
        </section>
      ))}
      <References items={draft.references} />
    </article>
  )
}
