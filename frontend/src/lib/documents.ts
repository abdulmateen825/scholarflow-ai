import type { JSONContent } from '@tiptap/react'
import { API, api, json } from './api'
import { draw, toPicture } from './mermaid'
import type { CitationStyle } from './runs'

export type Source = { id: string; title: string; authors: string[]; year: number | null; url: string; doi: string; container: string; kind: 'article' | 'web' }
export type Reference = { id: string; in_text: string; text: string; runs: { text: string; italic: boolean; url: string }[] }
export type Issue = { severity: 'must_fix' | 'note'; text: string }
export type ReviewNotes = Record<string, { issues?: Issue[] }>
export type DraftDocument = {
  content: JSONContent
  author: string
  citation_style: CitationStyle
  review: ReviewNotes
  notes: string[]
  revision: number
  updated_at: string
  sources: Source[]
}
export type Version = { id: number; reason: string; words: number; created_at: string }

export const STYLES: { value: CitationStyle; label: string }[] = [{ value: 'apa', label: 'APA' }, { value: 'mla', label: 'MLA' }, { value: 'harvard', label: 'Harvard' }]
export const documentPath = (id: string) => `/assignments/${id}/document`
/** Uploaded pictures are stored by path, so they keep working when the server's address changes. */
export const pictureUrl = (src: string) => (src.startsWith('/api/') ? API + src : src)

export const blankDocument = (title: string): JSONContent => ({
  type: 'doc',
  content: [
    { type: 'heading', attrs: { level: 1 }, content: [{ type: 'text', text: title }] },
    { type: 'heading', attrs: { level: 2 } },
    { type: 'paragraph' },
    { type: 'references' },
  ],
})

function diagramsIn(node: JSONContent): { code: string; caption: string }[] {
  if (node.type === 'mermaid') return node.attrs?.code?.trim() ? [{ code: node.attrs.code, caption: node.attrs.caption }] : []
  return (node.content ?? []).flatMap(diagramsIn)
}

/** Sends the server a drawing of every diagram. Stops with a clear message if one cannot be drawn. */
export async function prepareExport(assignmentId: string) {
  const saved = await api<DraftDocument | null>(documentPath(assignmentId))
  if (!saved) throw new Error('Save a draft first.')
  const items = []
  for (const { code, caption } of diagramsIn(saved.content)) {
    const svg = await draw(code).catch(() => { throw new Error(`The diagram "${caption || 'without a caption'}" has a mistake in its code. Fix or remove it in the draft, then export again.`) })
    items.push({ code, ...(await toPicture(svg)) })
  }
  // One at a time keeps each request small.
  for (const item of items) await api(`/assignments/${assignmentId}/diagrams`, json('POST', { items: [item] }), 60_000)
}
