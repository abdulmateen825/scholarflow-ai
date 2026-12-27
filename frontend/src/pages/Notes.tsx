import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { Button, Icon } from '../components/ui'
import { api, json, messageOf } from '../lib/api'
import { ask, notify } from '../lib/feedback'

type Note = { id: string; content: string; category: string; updated_at: string }

export function Notes() {
  const [notes, setNotes] = useState<Note[] | null>(null)
  const [error, setError] = useState('')
  const [content, setContent] = useState('')
  const [category, setCategory] = useState('')
  const [filter, setFilter] = useState('')
  const [saving, setSaving] = useState(false)

  const load = () => api<Note[]>('/memories/').then(items => { setNotes(items); setError('') }).catch(failure => setError(messageOf(failure)))
  useEffect(() => { void load() }, [])

  const save = async (event: FormEvent) => {
    event.preventDefault()
    setSaving(true)
    try {
      const note = await api<Note>('/memories/', json('POST', { content, category: category.trim() || 'general' }))
      setNotes(current => [note, ...(current ?? [])])
      setContent('')
      setFilter('')
    } catch (failure) {
      notify.error(messageOf(failure))
    } finally {
      setSaving(false)
    }
  }

  const remove = async (note: Note) => {
    if (!(await ask({ title: 'Delete this note?', body: 'It will be removed for good.', action: 'Delete note', danger: true }))) return
    try {
      await api(`/memories/${note.id}`, { method: 'DELETE' })
      setNotes(current => (current ?? []).filter(item => item.id !== note.id))
    } catch (failure) {
      notify.error(messageOf(failure))
    }
  }

  const topics = [...new Set((notes ?? []).map(note => note.category))].sort()
  const active = topics.includes(filter) ? filter : ''
  const visible = (notes ?? []).filter(note => !active || note.category === active)

  return (
    <>
      <div className="page-head"><div>
        <h1>Notes</h1>
        <p>Keep lecture points, feedback and reminders here. Notes are for your own reference and are not added to drafts.</p>
      </div></div>
      <form className="note-form" onSubmit={save}>
        <label className="field"><span>Note</span>
          <textarea required rows={3} maxLength={10000} value={content} onChange={event => setContent(event.target.value)} />
        </label>
        <div className="note-form-row">
          <label className="field"><span>Topic <small>optional</small></span>
            <input maxLength={80} value={category} onChange={event => setCategory(event.target.value)} list="topics" />
            <datalist id="topics">{topics.map(topic => <option key={topic} value={topic} />)}</datalist>
          </label>
          <Button tone="primary" type="submit" busy={saving} disabled={!content.trim()}>Save note</Button>
        </div>
      </form>
      {error ? <div className="empty"><h2>Your notes did not load</h2><p>{error}</p><Button onClick={() => void load()}>Try again</Button></div>
        : !notes ? <div className="loading" role="status">Loading your notes</div>
        : !notes.length ? <div className="empty"><h2>No notes yet</h2><p>Write the first one above. Give it a topic to find it faster later.</p></div>
        : (
          <>
            {topics.length > 1 && (
              <div className="topics" role="group" aria-label="Show notes by topic">
                {['', ...topics].map(topic => <button type="button" key={topic} aria-pressed={active === topic} onClick={() => setFilter(topic)}>{topic || 'All topics'}</button>)}
              </div>
            )}
            <ul className="note-grid">
              <AnimatePresence mode="popLayout" initial={false}>
                {visible.map(note => (
                  <motion.li key={note.id} layout initial={{ opacity: 0, y: -22, rotate: -1.5 }} animate={{ opacity: 1, y: 0, rotate: 0 }} exit={{ opacity: 0, scale: 0.94 }} transition={{ type: 'spring', stiffness: 380, damping: 34 }}>
                    <header><b>{note.category}</b><button type="button" className="icon-btn" aria-label="Delete note" onClick={() => void remove(note)}><Icon name="trash" size={16} /></button></header>
                    <p>{note.content}</p>
                    <small>{new Date(note.updated_at).toLocaleDateString('en', { month: 'long', day: 'numeric', year: 'numeric' })}</small>
                  </motion.li>
                ))}
              </AnimatePresence>
            </ul>
          </>
        )}
    </>
  )
}
