import { useCallback, useEffect, useImperativeHandle, useMemo, useRef, useState } from 'react'
import type { ReactNode, Ref } from 'react'
import { EditorContent, useEditor, useEditorState } from '@tiptap/react'
import type { Editor } from '@tiptap/react'
import { NodeSelection } from '@tiptap/pm/state'
import 'katex/dist/katex.min.css'
import { PolishPanel } from '../components/PolishPanel'
import { Button, Icon } from '../components/ui'
import { api, json, messageOf } from '../lib/api'
import { documentPath, STYLES } from '../lib/documents'
import type { DraftDocument, Issue, Reference, ReviewNotes, Source } from '../lib/documents'
import { ask, notify } from '../lib/feedback'
import { EXAMPLES } from '../lib/mermaid'
import type { CitationStyle } from '../lib/runs'
import { PageContext } from './context'
import { CiteDialog, HistoryDialog, LinkDialog, MathsDialog } from './dialogs'
import type { MathsTarget } from './dialogs'
import { requestOpen } from './open'
import { extensions } from './schema'
import { addBlock, sectionAt, sectionsOf } from './sections'
import { Toolbar } from './Toolbar'
import type { Insert } from './Toolbar'
import { SAVE_TEXT, useAutosave } from './useAutosave'

export type DraftHandle = { flush: () => Promise<boolean> }

type Props = {
  assignmentId: string
  initial: DraftDocument
  handle: Ref<DraftHandle>
  onPending: (pending: boolean) => void
  /** Requirements above the tools, and the next steps below them. */
  above: ReactNode
  below: ReactNode
}

function citedIn(editor: Editor): string {
  const ids = new Set<string>()
  editor.state.doc.descendants(node => { if (node.type.name === 'citation') ids.add(node.attrs.sourceId) })
  return [...ids].join(',')
}

export function DraftPage({ assignmentId, initial, handle, onPending, above, below }: Props) {
  const [author, setAuthor] = useState(initial.author)
  const [style, setStyle] = useState<CitationStyle>(initial.citation_style)
  const [sources, setSources] = useState<Source[]>(initial.sources)
  const [references, setReferences] = useState<Reference[]>([])
  const [review, setReview] = useState<ReviewNotes>(initial.review)
  const [notes, setNotes] = useState(initial.notes)
  const [dialog, setDialog] = useState<Insert | null>(null)
  const [maths, setMaths] = useState<MathsTarget | null>(null)
  const [request, setRequest] = useState('')
  const [job, setJob] = useState<'' | 'rewrite' | 'polish'>('')
  const picker = useRef<HTMLInputElement>(null)
  const page = useRef<Editor | null>(null)

  const { state, flush, changed, adopt } = useAutosave(assignmentId, initial, () => ({ content: page.current!.getJSON(), author, citation_style: style }))

  const addPictures = useCallback(async (files: File[], position?: number) => {
    for (const file of files) {
      const body = new FormData()
      body.append('file', file)
      try {
        const { src } = await api<{ src: string }>(`/assignments/${assignmentId}/pictures`, { method: 'POST', body }, 60_000)
        const block = { type: 'figureImage', attrs: { src, caption: file.name.replace(/\.\w+$/, '').replace(/[-_]+/g, ' ') } }
        if (!page.current) return
        if (position === undefined) addBlock(page.current, block)
        else page.current.chain().focus().insertContentAt(position, block).run()
      } catch (error) { notify.error(messageOf(error)) }
    }
  }, [assignmentId])
  const openMaths = useCallback((latex: string, position: number, block: boolean) => setMaths({ latex, position, block }), [])
  const plugins = useMemo(() => extensions(openMaths), [openMaths])

  const editor = useEditor({
    extensions: plugins,
    content: initial.content,
    textDirection: 'auto',
    editorProps: {
      attributes: { id: 'draft-page', role: 'textbox', 'aria-multiline': 'true', 'aria-label': 'Draft', spellcheck: 'true' },
      handlePaste: (_view, event) => {
        const files = Array.from(event.clipboardData?.files ?? []).filter(file => file.type.startsWith('image/'))
        if (files.length) void addPictures(files)
        return files.length > 0
      },
      handleDrop: (view, event, _slice, moved) => {
        const files = moved ? [] : Array.from(event.dataTransfer?.files ?? []).filter(file => file.type.startsWith('image/'))
        if (files.length) { event.preventDefault(); void addPictures(files, view.posAtCoords({ left: event.clientX, top: event.clientY })?.pos) }
        return files.length > 0
      },
      handleKeyDown: (view, event) => {
        const command = event.ctrlKey || event.metaKey
        if (command && event.key.toLowerCase() === 'k') { event.preventDefault(); setDialog('link'); return true }
        const { selection } = view.state
        if (event.key === 'Enter' && selection instanceof NodeSelection && ['inlineMath', 'blockMath'].includes(selection.node.type.name)) {
          openMaths(selection.node.attrs.latex, selection.from, selection.node.type.name === 'blockMath')
          return true
        }
        return false
      },
    },
    onUpdate: changed,
  }, [plugins])
  useEffect(() => { page.current = editor }, [editor])

  const { cited, words, sections, here } = useEditorState({
    editor,
    selector: ({ editor: current }) => {
      const all = sectionsOf(current.state.doc)
      return { cited: citedIn(current), words: current.storage.characterCount.words() as number, sections: all, here: sectionAt(all, current.state.selection.from) }
    },
  })

  useImperativeHandle(handle, () => ({ flush }), [flush])
  useEffect(() => { onPending(state !== 'saved') }, [state, onPending])
  useEffect(() => {
    let current = true
    const timer = window.setTimeout(() => {
      if (!cited) { setReferences([]); return }
      api<Reference[]>(`/assignments/${assignmentId}/references`, json('POST', { ids: cited.split(','), style })).then(next => { if (current) setReferences(next) }, () => undefined)
    }, 250)
    return () => { current = false; window.clearTimeout(timer) }
  }, [assignmentId, cited, style, sources])

  const context = useMemo(() => ({ sources, references, style }), [sources, references, style])

  /** Shows a copy the server has written in place of the page. */
  const show = (next: DraftDocument) => {
    adopt(next)
    editor.commands.setContent(next.content, { emitUpdate: false })
    setAuthor(next.author)
    setStyle(next.citation_style)
    setReview(next.review)
    setNotes(next.notes)
    setSources(next.sources)
  }
  const insert = (kind: Insert) => {
    if (kind === 'picture') picker.current?.click()
    else if (kind === 'table') {
      const cells = (type: string) => ({ type: 'tableRow', content: [1, 2, 3].map(() => ({ type, content: [{ type: 'paragraph' }] })) })
      const start = editor.state.selection.$from.depth ? editor.state.selection.$from : null
      const at = start && start.node(1).content.size ? start.after(1) : start ? start.before(1) : editor.state.selection.from
      addBlock(editor, { type: 'table', content: [cells('tableHeader'), cells('tableCell'), cells('tableCell')] })
      editor.commands.setTextSelection(at + 4)
    }
    else if (kind === 'maths') setMaths({ latex: '', position: null, block: false })
    else if (kind === 'diagram') {
      requestOpen()
      addBlock(editor, { type: 'mermaid', attrs: { code: EXAMPLES.flowchart.code, caption: '' } })
    } else setDialog(kind)
  }
  const goTo = (position: number) => {
    editor.chain().focus(position + 1).run()
    const target = editor.view.nodeDOM(position)
    if (target instanceof HTMLElement) target.scrollIntoView({ block: 'center', behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
  }

  const rewrite = async () => {
    if (!here) return
    setJob('rewrite')
    try {
      // The heading carries a name, so the section is found again even if it moves while the text is written.
      let id = here.id
      if (!id) {
        id = `own-${crypto.randomUUID().slice(0, 8)}`
        editor.view.dispatch(editor.state.tr.setNodeAttribute(here.headingPos, 'sectionId', id))
      }
      const find = () => sectionsOf(editor.state.doc).find(item => item.id === id)
      if (!(await flush())) throw new Error('Your draft has to be saved first. Try again once it is.')
      const before = find()
      if (!before) return
      const old = editor.state.doc.slice(before.from, before.to)
      const result = await api<{ nodes: object[]; review: ReviewNotes }>(`/assignments/${assignmentId}/sections/rewrite`, json('POST', { index: before.index, heading: before.heading, request }), 180_000)
      const now = find()
      if (!now) throw new Error('This section was removed while it was being rewritten, so nothing changed.')
      if (!editor.state.doc.slice(now.from, now.to).eq(old) && !(await ask({ title: 'Replace your new edits?', body: 'You changed this section while it was being rewritten.', action: 'Use the rewrite', cancel: 'Keep my edits' }))) return
      const place = find()!
      editor.chain().insertContentAt({ from: place.from, to: place.to }, result.nodes).run()
      setReview(result.review)
      setRequest('')
      notify.done('Section rewritten. Press Undo to bring back the old text.')
    } catch (error) { notify.error(messageOf(error)) } finally { setJob('') }
  }
  const dismiss = async (sectionId: string) => {
    try { setReview(await api<ReviewNotes>(`${documentPath(assignmentId)}/review/${encodeURIComponent(sectionId)}`, { method: 'DELETE' })) } catch (error) { notify.error(messageOf(error)) }
  }
  const dismissNotes = async () => {
    try { await api(`${documentPath(assignmentId)}/notes`, { method: 'DELETE' }); setNotes([]) } catch (error) { notify.error(messageOf(error)) }
  }
  const changeStyle = (next: CitationStyle) => { setStyle(next); changed() }

  const issues = (id: string | null): Issue[] => (id && review[id]?.issues) || []
  const others = sections.filter(item => item.id !== here?.id && issues(item.id).length > 0)

  return (
    <PageContext value={context}>
      <div className="with-margin" onKeyDown={event => {
        if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's' && !event.shiftKey) { event.preventDefault(); void flush() }
      }}>
        <div className="draft">
          <div className="draft-bar">
            <div className="draft-status">
              <span role="status">{SAVE_TEXT[state]}</span>
              <span>{words.toLocaleString('en')} words</span>
              <Button tone="quiet" icon="clock" onClick={() => setDialog('history')}>Versions</Button>
            </div>
            <Toolbar editor={editor} onInsert={insert} />
          </div>
          {state === 'conflict' && <p className="warn"><Icon name="alert" /><span>This draft was changed in another tab, so your latest edits here are not saved. Copy anything you need, then <button type="button" className="text-link" onClick={() => window.location.reload()}>reload the page</button>.</span></p>}
          <EditorContent editor={editor} className="page" />
          <input ref={picker} type="file" hidden accept="image/png,image/jpeg,image/gif,image/webp" multiple onChange={event => {
            const files = Array.from(event.currentTarget.files ?? [])
            event.currentTarget.value = ''
            void addPictures(files)
          }} />
        </div>
        <aside className="margin">
          <section className="margin-block section-panel">
            <h2>{here ? here.heading || 'Untitled section' : 'Section notes'}</h2>
            {here ? (
              <>
                {issues(here.id).length > 0 ? (
                  <><ul className="issues">{issues(here.id).map((issue, index) => <li key={index}>{issue.severity === 'must_fix' && <b>Check this: </b>}{issue.text}</li>)}</ul>
                    <Button tone="quiet" icon="check" onClick={() => void dismiss(here.id!)}>Mark as handled</Button></>
                ) : <p>No notes for this section.</p>}
                <label className="field"><span>What should change? <small>optional</small></span><textarea rows={2} maxLength={1000} value={request} onChange={event => setRequest(event.target.value)} /></label>
                <Button icon="pen" busy={job === 'rewrite'} disabled={!!job} onClick={() => void rewrite()}>{job === 'rewrite' ? 'Rewriting this section' : 'Rewrite this section'}</Button>
              </>
            ) : <p>Click inside a section to see its notes or have it rewritten.</p>}
            {others.length > 0 && <><h3>Notes on other sections</h3><ul className="issue-links">{others.map(item => <li key={item.index}><button type="button" className="text-link" onClick={() => goTo(item.headingPos)}>{item.heading}</button><small>{issues(item.id).length === 1 ? '1 note' : `${issues(item.id).length} notes`}</small></li>)}</ul></>}
            {notes.length > 0 && <><h3>About this draft</h3><ul className="issues">{notes.map((note, index) => <li key={index}>{note}</li>)}</ul><Button tone="quiet" icon="check" onClick={() => void dismissNotes()}>Mark as handled</Button></>}
          </section>
          <section className="margin-block">
            <h2>Details</h2>
            <label className="field"><span>Your name</span><input maxLength={160} value={author} onChange={event => { setAuthor(event.target.value); changed() }} /></label>
            <label className="field"><span>Reference style</span><select value={style} onChange={event => changeStyle(event.target.value as CitationStyle)}>{STYLES.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}</select></label>
          </section>
          {above}
          <PolishPanel assignmentId={assignmentId} disabled={!!job} before={flush} onBusy={busy => { setJob(busy ? 'polish' : ''); editor.setEditable(!busy) }} onPolished={show} />
          {below}
        </aside>
      </div>
      {dialog === 'link' && <LinkDialog editor={editor} onClose={() => setDialog(null)} />}
      {dialog === 'cite' && <CiteDialog assignmentId={assignmentId} sources={sources} onClose={() => setDialog(null)} onAdded={source => setSources(current => [...current, source])}
        onPick={id => {
          const { $from } = editor.state.selection
          const joined = /[^\s([]$/.test($from.parent.textBetween(0, $from.parentOffset))
          editor.chain().focus().insertContent([...(joined ? [{ type: 'text', text: ' ' }] : []), { type: 'citation', attrs: { sourceId: id } }]).run()
          setDialog(null)
        }} />}
      {dialog === 'history' && <HistoryDialog assignmentId={assignmentId} before={flush} onRestored={show} onClose={() => setDialog(null)} />}
      {maths && <MathsDialog editor={editor} target={maths} onClose={() => setMaths(null)} />}
    </PageContext>
  )
}
