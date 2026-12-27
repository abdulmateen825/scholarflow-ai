import { useEffect, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { api, download, json, messageOf } from '../lib/api'
import { dueLabel } from '../lib/dates'
import { notify } from '../lib/feedback'
import type { Assignment, DraftVersion, FileFormat } from '../lib/types'
import { Button, DueMark, Icon, Modal, Segmented, Tick } from './ui'

type Result = { status: string; drive_web_link: string; classroom_link?: string }

/** Draws its tick once Classroom confirms. */
function HandedTick() {
  const [on, setOn] = useState(false)
  useEffect(() => { const frame = requestAnimationFrame(() => setOn(true)); return () => cancelAnimationFrame(frame) }, [])
  return <Tick on={on} delay={0.2} />
}

type Props = { assignment: Assignment; dirty: boolean; onCompleted: () => void }

export function HandIn({ assignment, dirty, onCompleted }: Props) {
  const polished = !!assignment.humanized_draft_json
  const [version, setVersion] = useState<DraftVersion>('original')
  const [format, setFormat] = useState<FileFormat>('docx')
  const [busy, setBusy] = useState<'' | 'download' | 'drive' | 'submit'>('')
  const [review, setReview] = useState(false)
  const [approved, setApproved] = useState(false)
  const [driveLink, setDriveLink] = useState('')
  const [result, setResult] = useState<Result | null>(null)
  const linked = !!assignment.classroom_coursework_id
  const filed = result?.status === 'submitted'
  const versionName = version === 'humanized' ? 'Polished version' : 'Original draft'

  const run = async (kind: 'download' | 'drive' | 'submit', action: () => Promise<void>) => {
    setBusy(kind)
    try { await action() } catch (error) { notify.error(messageOf(error)) } finally { setBusy('') }
  }
  const save = () => run('download', async () => {
    const name = assignment.title.replace(/[^\p{L}\p{N}_-]+/gu, '-').replace(/^-|-$/g, '') || 'assignment'
    await download(`/assignments/${assignment.id}/export/${format}?version=${version === 'humanized' ? 'polished' : 'original'}`, `${name}.${format}`)
    notify.done(`${format.toUpperCase()} downloaded.`)
  })
  const drive = () => run('drive', async () => {
    const saved = await api<Result>(`/assignments/${assignment.id}/save-to-drive`, json('POST', { format, version }), 90_000)
    setDriveLink(saved.drive_web_link)
    notify.done('Saved to the ScholarFlow AI folder in your Drive.')
  })
  const submit = () => run('submit', async () => {
    const sent = await api<Result>(`/assignments/${assignment.id}/approve-and-submit`, json('POST', { approved, format, version }), 90_000)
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
        <span>{versionName}, {format === 'docx' ? 'Word' : 'PDF'}</span>
        <DueMark item={assignment} />
      </aside>
      <div className="card hand-in-main">
        <AnimatePresence mode="wait" initial={false}>
          <motion.div key={result?.status ?? 'ready'} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.2 }} role="status">
            {filed ? <><h2>Handed in</h2><p>Google Classroom has your work. You can still open it there or save another copy below.</p></>
              : result ? <><h2>One step left in Classroom</h2><p>Your file is saved in Drive, but Google does not let ScholarFlow attach it to this assignment. Open the assignment in Classroom, attach the file and turn it in there.</p></>
              : <><h2>Choose what to send</h2><p>Exports use your last saved draft. Bold and italic marks are removed in the exported file.</p></>}
            {result?.classroom_link && <p><a className="text-link" href={result.classroom_link} target="_blank" rel="noreferrer">Open in Classroom <Icon name="external" size={16} /></a></p>}
          </motion.div>
        </AnimatePresence>
        {dirty && <p className="warn"><Icon name="alert" />Your draft has unsaved changes. Save it first to include them.</p>}
        <div className="choices">
          <Segmented<DraftVersion> label="Version" value={version} onChange={setVersion} options={[{ value: 'original', label: 'Original', disabled: !assignment.draft_json }, { value: 'humanized', label: 'Polished', disabled: !polished }]} />
          <Segmented<FileFormat> label="File type" value={format} onChange={setFormat} options={[{ value: 'docx', label: 'Word' }, { value: 'pdf', label: 'PDF' }]} />
        </div>
        <ul className="ways">
          <li><div><b>Download</b><small>Save a copy to this computer.</small></div><Button icon="download" busy={busy === 'download'} disabled={!!busy} onClick={() => void save()}>Download</Button></li>
          <li><div><b>Google Drive</b><small>{driveLink ? <a className="text-link" href={driveLink} target="_blank" rel="noreferrer">Open the saved file <Icon name="external" size={16} /></a> : 'Goes to a folder named ScholarFlow AI.'}</small></div><Button busy={busy === 'drive'} disabled={!!busy} onClick={() => void drive()}>Save to Drive</Button></li>
          <li><div><b>Google Classroom</b><small>{linked ? 'You approve it once more before it is turned in.' : 'Only available for assignments imported from Classroom.'}</small></div><Button tone="primary" disabled={!linked || !!busy || filed} onClick={() => setReview(true)}>{filed ? 'Handed in' : 'Review and hand in'}</Button></li>
        </ul>
      </div>
      <Modal open={review} onClose={() => { if (busy !== 'submit') setReview(false) }} title="Hand in this assignment?">
        <dl className="facts">
          <div><dt>Assignment</dt><dd>{assignment.title}</dd></div>
          <div><dt>Course</dt><dd>{assignment.course || 'Google Classroom'}</dd></div>
          <div><dt>Due</dt><dd>{dueLabel(assignment.due_date)}</dd></div>
          <div><dt>File</dt><dd>{versionName}, {format === 'docx' ? 'Word' : 'PDF'}</dd></div>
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
