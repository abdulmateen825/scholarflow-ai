import { useState } from 'react'
import type { FormEvent } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { FileDrop } from '../components/FileDrop'
import { Button, Icon } from '../components/ui'
import { api, filesBody, json, messageOf } from '../lib/api'
import { longDate } from '../lib/dates'
import { notify } from '../lib/feedback'
import { linkTo, navigate } from '../lib/router'
import type { Assignment } from '../lib/types'
import { useWorkspace } from '../lib/workspace'

export function NewAssignment() {
  const { account, assignments, put } = useWorkspace()
  const [form, setForm] = useState({ title: '', course: '', due_date: '', description: '' })
  const [files, setFiles] = useState<File[]>([])
  const [saving, setSaving] = useState(false)
  const set = (key: keyof typeof form) => (event: { target: { value: string } }) => setForm(current => ({ ...current, [key]: event.target.value }))
  const courses = [...new Set(assignments.map(item => item.course).filter(Boolean))]

  const save = async (event: FormEvent) => {
    event.preventDefault()
    setSaving(true)
    let created: Assignment
    try {
      created = await api<Assignment>('/assignments/', json('POST', { ...form, due_date: form.due_date || null }))
    } catch (error) {
      notify.error(messageOf(error))
      setSaving(false)
      return
    }
    try {
      if (files.length) created = await api<Assignment>(`/assignments/${created.id}/upload`, filesBody(files), 120_000)
      notify.done('Assignment saved.')
    } catch (error) {
      notify.error(`The assignment was saved, but its files were not attached. ${messageOf(error)}`)
    }
    put(created)
    void navigate(`/app/assignments/${created.id}`, { replace: true })
  }

  return (
    <>
      <a className="back" {...linkTo('/app/assignments')}><Icon name="back" /> Assignments</a>
      <div className="create">
        <form onSubmit={save}>
          <h1>New assignment</h1>
          <label className="field"><span>Title</span>
            <input required maxLength={200} value={form.title} onChange={set('title')} />
          </label>
          <div className="field-pair">
            <label className="field"><span>Course <small>optional</small></span>
              <input maxLength={160} value={form.course} onChange={set('course')} list="known-courses" />
              <datalist id="known-courses">{courses.map(course => <option key={course} value={course} />)}</datalist>
            </label>
            <label className="field"><span>Due date <small>optional</small></span>
              <input type="date" value={form.due_date} onChange={set('due_date')} />
            </label>
          </div>
          <label className="field"><span>Instructions <small>optional</small></span>
            <textarea rows={8} maxLength={20000} value={form.description} onChange={set('description')} aria-describedby="brief-help" />
            <small id="brief-help">Paste the full brief and the rubric. Requirements are read from this text and from attached files.</small>
          </label>
          <div className="field"><span>Files <small>optional</small></span>
            <FileDrop onFiles={next => setFiles(current => [...current, ...next])} />
            <ul className="files">
              <AnimatePresence initial={false}>
                {files.map((file, index) => (
                  <motion.li key={`${file.name}-${file.lastModified}-${index}`} initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }}>
                    <Icon name="file" /><span>{file.name}</span>
                    <button type="button" className="icon-btn" aria-label={`Remove ${file.name}`} onClick={() => setFiles(current => current.filter((_, position) => position !== index))}><Icon name="close" size={16} /></button>
                  </motion.li>
                ))}
              </AnimatePresence>
            </ul>
          </div>
          <div className="actions">
            <Button tone="primary" type="submit" busy={saving}>{saving ? 'Saving' : 'Save assignment'}</Button>
            <Button onClick={() => void navigate('/app/assignments')}>Cancel</Button>
          </div>
        </form>
        <aside className="cover-wrap" aria-hidden="true">
          <motion.div className="cover" initial={{ rotate: 0, y: 24, opacity: 0 }} animate={{ rotate: 1.2, y: 0, opacity: 1 }} transition={{ type: 'spring', stiffness: 160, damping: 20 }}>
            <p>{form.course || <i style={{ width: '46%' }} />}</p>
            <div className="cover-title">{form.title || <><i style={{ width: '90%' }} /><i style={{ width: '64%' }} /></>}</div>
            <p>{account.profile_name || <i style={{ width: '34%' }} />}</p>
            <p>{form.due_date ? `Due ${longDate(form.due_date)}` : <i style={{ width: '40%' }} />}</p>
            {files.length > 0 && <motion.span key={files.length} className="cover-clip" initial={{ y: -14 }} animate={{ y: 0 }}>{files.length} {files.length === 1 ? 'file' : 'files'}</motion.span>}
          </motion.div>
        </aside>
      </div>
    </>
  )
}
