import { useEffect, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { api, download, json, messageOf } from '../lib/api'
import { dueLabel } from '../lib/dates'
import { notify } from '../lib/feedback'
import { prepareExport } from '../lib/documents'
import type { Assignment, FileFormat } from '../lib/types'
import { Button, DueMark, Icon, Modal, Segmented, Tick } from './ui'

type Result = { status: string; drive_web_link: string; classroom_link?: string }

/** Draws its tick once Classroom confirms. */
function HandedTick() {
  const [on, setOn] = useState(false)
  useEffect(() => { const frame = requestAnimationFrame(() => setOn(true)); return () => cancelAnimationFrame(frame) }, [])
  return <Tick on={on} delay={0.2} />
}

type Way = { mode: 'none' | 'direct' | 'manual'; handed_in: boolean; classroom_link: string }
type Props = { assignment: Assignment; save: () => Promise<boolean>; onCompleted: () => void }
const FORMATS: Record<FileFormat, string> = { gdoc: 'Google Doc', docx: 'Word', pdf: 'PDF' }

export function HandIn({ assignment, save: saveDraft, onCompleted }: Props) {
  const [format, setFormat] = useState<FileFormat>('gdoc')
  const [busy, setBusy] = useState<'' | 'docx' | 'pdf' | 'drive' | 'submit'>('')
  const [review, setReview] = useState(false)
  const [approved, setApproved] = useState(false)
  const [driveLink, setDriveLink] = useState('')
  const [result, setResult] = useState<Result | null>(null)
  const linked = !!assignment.classroom_coursework_id
  const [way, setWay] = useState<Way | null>(null)
  const [checked, setChecked] = useState(!linked)
  const filed = result?.status === 'submitted' || !!way?.handed_in
  // Google allows direct hand-in only for coursework this app created, so ask before offering it.
  useEffect(() => {
    if (!linked) return
    let current = true
    api<Way>(`/assignments/${assignment.id}/hand-in`).then(next => { if (current) setWay(next) }, () => undefined).finally(() => { if (current) setChecked(true) })
    return () => { current = false }
  }, [assignment.id, linked])
  const manual = linked && checked && !filed && way?.mode !== 'direct'
  const classroomLink = result?.classroom_link || way?.classroom_link || assignment.classroom_link || ''

  const run = async (kind: 'docx' | 'pdf' | 'drive' | 'submit', action: () => Promise<void>) => {
    setBusy(kind)
    try {
      if (!(await saveDraft())) throw new Error('Your latest changes are not saved yet. Open the draft, wait for it to save, then try again.')
      await prepareExport(assignment.id)
      await action()
    } catch (error) { notify.error(messageOf(error)) } finally { setBusy('') }
  }
  const save = (type: 'docx' | 'pdf') => run(type, async () => {
    const name = assignment.title.replace(/[^\p{L}\p{N}_-]+/gu, '-').replace(/^-|-$/g, '') || 'assignment'
    await download(`/assignments/${assignment.id}/export/${type}`, `${name}.${type}`)
    notify.done(`${FORMATS[type]} file downloaded.`)
  })
  const drive = () => run('drive', async () => {
    const saved = await api<Result>(`/assignments/${assignment.id}/save-to-drive`, json('POST', { format }), 90_000)
    setDriveLink(saved.drive_web_link)
    notify.done(format === 'gdoc' ? 'Google Doc made in your ScholarFlow AI folder.' : 'Saved to the ScholarFlow AI folder in your Drive.')
  })
  const submit = () => run('submit', async () => {
    const sent = await api<Result>(`/assignments/${assignment.id}/approve-and-submit`, json('POST', { approved, format }), 90_000)
    setReview(false)
    setApproved(false)
    setDriveLink(sent.drive_web_link)
    setResult(sent)
    if (sent.status === 'submitted') onCompleted()
  })

  return (
    <div className="hand-in">
      <aside className={`card filing ${filed ? 'is-filed' : ''}`} aria-label="Hand-in status">
        {filed ? <HandedTick /> : <Icon name="file" size={34} />}
        <b>{filed ? 'Handed in' : 'Not handed in yet'}</b>
        <span>{FORMATS[format]}</span>
        <DueMark item={assignment} />
      </aside>
      <div className="card hand-in-main">
        <AnimatePresence mode="wait" initial={false}>
          <motion.div key={result?.status ?? 'ready'} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.2 }} role="status">
            {filed ? <><h2>Handed in</h2><p>Google Classroom has your work. You can still open it there or save another copy below.</p></>
              : <><h2>Choose what to send</h2><p>Every file has your headings, tables, pictures, diagrams, formulas and reference list.</p></>}
            {filed && classroomLink && <p><a className="text-link" href={classroomLink} target="_blank" rel="noreferrer">Open in Classroom <Icon name="external" size={16} /></a></p>}
          </motion.div>
        </AnimatePresence>
        <ul className="ways">
          <li><div><b>Download</b><small>Save a copy to this computer.</small></div><div className="way-pair"><Button icon="download" busy={busy === 'docx'} disabled={!!busy} onClick={() => void save('docx')}>Word</Button><Button icon="download" busy={busy === 'pdf'} disabled={!!busy} onClick={() => void save('pdf')}>PDF</Button></div></li>
        </ul>
        <div className="choices">
          <Segmented<FileFormat> label="Send to Google as" value={format} onChange={setFormat} options={[{ value: 'gdoc', label: 'Google Doc' }, { value: 'docx', label: 'Word' }, { value: 'pdf', label: 'PDF' }]} />
        </div>
        <ul className="ways">
          <li><div><b>Google Drive</b><small>{driveLink ? <a className="text-link" href={driveLink} target="_blank" rel="noreferrer">Open the saved file <Icon name="external" size={16} /></a> : 'Goes to a folder named ScholarFlow AI.'}</small></div><Button busy={busy === 'drive'} disabled={!!busy} onClick={() => void drive()}>{format === 'gdoc' ? 'Make a Google Doc' : 'Save to Drive'}</Button></li>
          {!manual && <li><div><b>Google Classroom</b><small>{linked ? 'You approve it once more before it is turned in.' : 'Only available for assignments imported from Classroom.'}</small></div><Button tone="primary" busy={!checked} disabled={!linked || !!busy || filed} onClick={() => setReview(true)}>{filed ? 'Handed in' : !checked ? 'Checking Classroom' : 'Review and hand in'}</Button></li>}
        </ul>
        {manual && (
          <section className="by-hand" aria-labelledby="by-hand">
            <h3 id="by-hand">Hand it in through Google Classroom</h3>
            <p>{way ? 'Google only lets the app that created an assignment attach work to it, so your teacher\u2019s assignments are handed in from Classroom itself.' : 'ScholarFlow could not check this assignment in Classroom, so hand it in from there.'}</p>
            <ol>
              <li><span><b>Save your work to Drive</b><small>{driveLink ? 'Done. It is in your ScholarFlow AI folder.' : 'Use the button above. It goes to your ScholarFlow AI folder.'}</small></span>{driveLink && <Icon name="check" />}</li>
              <li><span><b>Open the assignment</b><small>It opens in Google Classroom.</small></span>{classroomLink && <a className="btn btn-primary" href={classroomLink} target="_blank" rel="noreferrer">Open in Classroom <Icon name="external" /></a>}</li>
              <li><span><b>Attach your file</b><small>Under Your work, choose Add or create, then Google Drive, and pick {assignment.title}.</small></span></li>
              <li><span><b>Turn it in</b><small>Choose Turn in, then come back and mark it as finished here.</small></span><Button disabled={assignment.status === 'Completed'} onClick={onCompleted}>{assignment.status === 'Completed' ? 'Marked as finished' : 'I turned it in'}</Button></li>
            </ol>
          </section>
        )}
      </div>
      <Modal open={review} onClose={() => { if (busy !== 'submit') setReview(false) }} title="Hand in this assignment?">
        <dl className="facts">
          <div><dt>Assignment</dt><dd>{assignment.title}</dd></div>
          <div><dt>Course</dt><dd>{assignment.course || 'Google Classroom'}</dd></div>
          <div><dt>Due</dt><dd>{dueLabel(assignment.due_date)}</dd></div>
          <div><dt>File</dt><dd>{FORMATS[format]}</dd></div>
        </dl>
        <label className="approve"><input type="checkbox" checked={approved} onChange={event => setApproved(event.target.checked)} /><Tick on={approved} /><span>I have read this version and want to hand it in.</span></label>
        <div className="actions">
          <Button disabled={busy === 'submit'} onClick={() => setReview(false)}>Not yet</Button>
          <Button tone="primary" busy={busy === 'submit'} disabled={!approved} onClick={() => void submit()}>{busy === 'submit' ? 'Handing in' : 'Hand in'}</Button>
        </div>
      </Modal>
    </div>
  )
}
