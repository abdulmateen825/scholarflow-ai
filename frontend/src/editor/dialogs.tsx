import { useEffect, useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { EditorContent, useEditor } from '@tiptap/react'
import type { Editor, JSONContent } from '@tiptap/react'
import katex from 'katex'
import { Button, Modal, Segmented } from '../components/ui'
import { api, json, messageOf } from '../lib/api'
import { documentPath } from '../lib/documents'
import type { DraftDocument, Source, Version } from '../lib/documents'
import { notify } from '../lib/feedback'
import { extensions } from './schema'
import { addBlock } from './sections'

export type MathsTarget = { latex: string; position: number | null; block: boolean }

export function LinkDialog({ editor, onClose }: { editor: Editor; onClose: () => void }) {
  const [url, setUrl] = useState<string>(editor.getAttributes('link').href ?? '')
  const [error, setError] = useState('')
  const apply = (event: FormEvent) => {
    event.preventDefault()
    const address = /^[a-z]+:/i.test(url.trim()) ? url.trim() : `https://${url.trim()}`
    if (!/^(https?:\/\/[^\s.]+\.\S+|mailto:\S+@\S+)$/i.test(address)) return setError('Enter a full web address, such as https://example.org.')
    const chain = editor.chain().focus().extendMarkRange('link')
    if (editor.state.selection.empty && !editor.isActive('link')) chain.insertContent({ type: 'text', text: url.trim(), marks: [{ type: 'link', attrs: { href: address } }] }).run()
    else chain.setLink({ href: address }).run()
    onClose()
  }
  return (
    <Modal open onClose={onClose} title="Link">
      <form className="stack" onSubmit={apply}>
        <label className="field"><span>Web address</span><input autoFocus inputMode="url" value={url} onChange={event => setUrl(event.target.value)} aria-invalid={!!error} aria-describedby={error ? 'link-error' : undefined} /></label>
        {error && <p id="link-error" role="alert">{error}</p>}
        <div className="actions">
          {editor.isActive('link') && <Button onClick={() => { editor.chain().focus().extendMarkRange('link').unsetLink().run(); onClose() }}>Remove link</Button>}
          <Button type="submit" tone="primary">Save link</Button>
        </div>
      </form>
    </Modal>
  )
}

export function MathsDialog({ editor, target, onClose }: { editor: Editor; target: MathsTarget; onClose: () => void }) {
  const [latex, setLatex] = useState(target.latex)
  const [place, setPlace] = useState<'inline' | 'block'>(target.block ? 'block' : 'inline')
  const drawn = useMemo(() => {
    try { return { html: katex.renderToString(latex || '\\;', { displayMode: place === 'block' }), error: '' } } catch (error) { return { html: '', error: messageOf(error).replace(/^KaTeX parse error: /, '') } }
  }, [latex, place])
  const apply = (event: FormEvent) => {
    event.preventDefault()
    const chain = editor.chain().focus(), value = latex.trim()
    if (target.position !== null) {
      if (target.block) chain.updateBlockMath({ latex: value, pos: target.position }).run()
      else chain.updateInlineMath({ latex: value, pos: target.position }).run()
    } else if (place === 'block') addBlock(editor, { type: 'blockMath', attrs: { latex: value } })
    else chain.insertContent({ type: 'inlineMath', attrs: { latex: value } }).run()
    onClose()
  }
  return (
    <Modal open onClose={onClose} title="Formula">
      <form className="stack" onSubmit={apply}>
        {target.position === null && <Segmented<'inline' | 'block'> label="Place" value={place} onChange={setPlace} options={[{ value: 'inline', label: 'In the sentence' }, { value: 'block', label: 'On its own line' }]} />}
        <label className="field"><span>LaTeX</span><textarea autoFocus rows={3} spellCheck={false} value={latex} placeholder="\frac{a}{b}" onChange={event => setLatex(event.target.value)} /></label>
        <div className="maths-preview" role="status" aria-label="Preview">{drawn.error ? <p>{drawn.error}</p> : <span dangerouslySetInnerHTML={{ __html: drawn.html }} />}</div>
        <div className="actions"><Button type="submit" tone="primary" disabled={!latex.trim() || !!drawn.error}>Save formula</Button></div>
      </form>
    </Modal>
  )
}

const EMPTY_SOURCE = { title: '', authors: '', year: '', url: '', container: '' }

export function CiteDialog({ assignmentId, sources, onPick, onAdded, onClose }: { assignmentId: string; sources: Source[]; onPick: (id: string) => void; onAdded: (source: Source) => void; onClose: () => void }) {
  const [search, setSearch] = useState('')
  const [adding, setAdding] = useState(!sources.length)
  const [form, setForm] = useState(EMPTY_SOURCE)
  const [busy, setBusy] = useState(false)
  const found = sources.filter(item => `${item.id} ${item.title} ${item.authors.join(' ')} ${item.year ?? ''}`.toLowerCase().includes(search.trim().toLowerCase()))
  const field = (name: keyof typeof EMPTY_SOURCE) => ({ value: form[name], onChange: (event: { target: { value: string } }) => setForm(current => ({ ...current, [name]: event.target.value })) })
  const add = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    try {
      const source = await api<Source>(`/assignments/${assignmentId}/sources`, json('POST', {
        title: form.title, authors: form.authors.split(/[;\n]/).map(name => name.trim()).filter(Boolean), year: form.year ? Number(form.year) : null,
        url: form.url.trim(), container: form.container.trim(), kind: form.container.trim() ? 'article' : 'web',
      }))
      onAdded(source)
      onPick(source.id)
    } catch (error) { notify.error(messageOf(error)) } finally { setBusy(false) }
  }
  return (
    <Modal open onClose={onClose} title={adding ? 'Add a source' : 'Cite a source'}>
      {adding ? (
        <form className="stack" onSubmit={event => void add(event)}>
          <label className="field"><span>Title</span><input autoFocus required minLength={2} maxLength={400} {...field('title')} /></label>
          <label className="field"><span>Authors <small>separate with a semicolon</small></span><input placeholder="Ada Khan; Li Wei" {...field('authors')} /></label>
          <div className="field-pair">
            <label className="field"><span>Journal or book <small>optional</small></span><input maxLength={300} {...field('container')} /></label>
            <label className="field"><span>Year</span><input inputMode="numeric" pattern="[0-9]{4}" title="A year with four digits" {...field('year')} /></label>
          </div>
          <label className="field"><span>Web address <small>optional</small></span><input type="url" placeholder="https://" {...field('url')} /></label>
          <div className="actions">{sources.length > 0 && <Button onClick={() => setAdding(false)}>Back to the list</Button>}<Button type="submit" tone="primary" busy={busy}>Add and cite</Button></div>
        </form>
      ) : (
        <div className="stack">
          <label className="field"><span>Search your sources</span><input autoFocus type="search" value={search} onChange={event => setSearch(event.target.value)} /></label>
          <ul className="source-list">
            {found.map(item => <li key={item.id}><button type="button" onClick={() => onPick(item.id)}><b>[{item.id}] {item.title}</b><small>{[item.authors.slice(0, 3).join(', '), item.year, item.container].filter(Boolean).join(', ')}</small></button></li>)}
            {!found.length && <li className="hint">No source matches this search.</li>}
          </ul>
          <div className="actions"><Button icon="plus" onClick={() => setAdding(true)}>Add a source</Button></div>
        </div>
      )}
    </Modal>
  )
}

const when = (value: string) => new Date(value).toLocaleString('en', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })

function Preview({ content }: { content: JSONContent }) {
  const page = useEditor({ extensions: extensions(() => undefined), content, editable: false, editorProps: { attributes: { 'aria-label': 'Earlier version', tabindex: '0' } } }, [content])
  return <EditorContent editor={page} className="page version-page" />
}

export function HistoryDialog({ assignmentId, before, onRestored, onClose }: { assignmentId: string; before: () => Promise<boolean>; onRestored: (next: DraftDocument) => void; onClose: () => void }) {
  const [items, setItems] = useState<Version[] | null>(null)
  const [open, setOpen] = useState<{ id: number; content: JSONContent } | null>(null)
  const [busy, setBusy] = useState(false)
  const path = `${documentPath(assignmentId)}/versions`
  useEffect(() => { api<Version[]>(path).then(setItems, error => { notify.error(messageOf(error)); onClose() }) }, [path, onClose])
  const show = async (id: number) => { try { setOpen(await api(`${path}/${id}`)) } catch (error) { notify.error(messageOf(error)) } }
  const restore = async () => {
    if (!open) return
    setBusy(true)
    try {
      await before()
      onRestored(await api<DraftDocument>(`${path}/${open.id}/restore`, { method: 'POST' }))
      notify.done('Earlier version restored. The text it replaced is in the history too.')
      onClose()
    } catch (error) { notify.error(messageOf(error)) } finally { setBusy(false) }
  }
  return (
    <Modal open onClose={onClose} title="Earlier versions" wide>
      {!items ? <p role="status">Loading versions</p> : !items.length ? <p>There are no earlier versions yet. One is kept every ten minutes while you write, and before each new draft.</p> : (
        <div className="history">
          <ul>{items.map(item => <li key={item.id}><button type="button" aria-pressed={open?.id === item.id} onClick={() => void show(item.id)}><b>{when(item.created_at)}</b><small>{item.reason}, {item.words.toLocaleString('en')} words</small></button></li>)}</ul>
          <div>{open ? <><Preview content={open.content} /><div className="actions"><Button tone="primary" busy={busy} onClick={() => void restore()}>Restore this version</Button></div></> : <p className="hint">Choose a version to read it.</p>}</div>
        </div>
      )}
    </Modal>
  )
}
