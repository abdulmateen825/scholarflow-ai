import { useCallback, useEffect, useRef, useState } from 'react'
import { motion } from 'motion/react'
import { DraftEditor } from '../components/DraftEditor'
import { DriveDialog } from '../components/DriveDialog'
import { FileDrop } from '../components/FileDrop'
import { HandIn } from '../components/HandIn'
import { Paper } from '../components/Paper'
import { PolishPanel } from '../components/PolishPanel'
import { Requirements } from '../components/Requirements'
import { RunProgress, RunStopped } from '../components/RunProgress'
import { Button, DueMark, Icon, WritingSheet } from '../components/ui'
import { api, filesBody, json, messageOf } from '../lib/api'
import { ask, notify } from '../lib/feedback'
import { linkTo, navigate, setLeaveGuard } from '../lib/router'
import { useRun } from '../lib/runs'
import type { CitationStyle } from '../lib/runs'
import type { Assignment, AssignmentDraft, AssignmentStatus } from '../lib/types'
import { useWorkspace } from '../lib/workspace'

type Step = 'brief' | 'draft' | 'polish' | 'hand-in'
const STEPS: { key: Step; label: string }[] = [
  { key: 'brief', label: 'Brief' }, { key: 'draft', label: 'Draft' }, { key: 'polish', label: 'Polish' }, { key: 'hand-in', label: 'Hand in' },
]

function useSeconds(running: boolean) {
  const [seconds, setSeconds] = useState(0)
  useEffect(() => {
    if (!running) return
    const started = Date.now()
    const timer = window.setInterval(() => setSeconds(Math.floor((Date.now() - started) / 1000)), 1000)
    return () => { window.clearInterval(timer); setSeconds(0) }
  }, [running])
  return seconds
}

function Attachment({ name }: { name: string }) {
  const link = name.match(/^(.*) \((https?:\/\/.+)\)$/)
  if (link) return <a className="text-link" href={link[2]} target="_blank" rel="noreferrer">{link[1]}</a>
  return <span>{name.startsWith('Google Drive: ') ? 'File from Google Drive' : name}</span>
}

function Stepper({ id, step, done }: { id: string; step: Step; done: Record<Step, boolean> }) {
  const position = STEPS.findIndex(item => item.key === step)
  return (
    <nav className="stepper" aria-label="Assignment steps">
      <span className="stepper-line" aria-hidden="true"><motion.span initial={false} animate={{ scaleX: position / (STEPS.length - 1) }} transition={{ type: 'spring', stiffness: 170, damping: 26 }} /></span>
      <ol>
        {STEPS.map((item, index) => (
          <li key={item.key}>
            <a {...linkTo(`/app/assignments/${id}${item.key === 'brief' ? '' : `/${item.key}`}`, { animate: false })} aria-current={item.key === step ? 'step' : undefined} className={index <= position ? 'is-reached' : ''}>
              <span className="stepper-dot" aria-hidden="true">{done[item.key] ? <Icon name="check" size={16} /> : index + 1}</span>{item.label}
            </a>
          </li>
        ))}
      </ol>
    </nav>
  )
}

export function AssignmentPage({ id, step }: { id: string; step: Step }) {
  const { put, drop } = useWorkspace()
  const [item, setItem] = useState<Assignment | null>(null)
  const [error, setError] = useState('')
  const [started, setStarted] = useState<AssignmentDraft | null>(null)
  const [revision, setRevision] = useState(0)
  const [request, setRequest] = useState('')
  const [style, setStyle] = useState<CitationStyle>('apa')
  const [job, setJob] = useState<'' | 'analyze' | 'draft' | 'polish' | 'upload'>('')
  const [dirty, setDirty] = useState(false)
  const [driveOpen, setDriveOpen] = useState(false)
  const seconds = useSeconds(job === 'polish')
  const alive = useRef(true)

  const accept = useCallback((next: Assignment) => { if (alive.current) setItem(next); put(next) }, [put])
  const load = useCallback(
    () => api<Assignment>(`/assignments/${id}`).then(next => { accept(next); setError('') }).catch(failure => setError(messageOf(failure))),
    [accept, id],
  )
  const drafted = useCallback(() => {
    void load().then(() => { setStarted(null); setDirty(false); setRevision(value => value + 1) })
    notify.done('Draft ready. Read it through before you use it.')
  }, [load])
  const { run: draftRun, start, resume } = useRun(id, drafted)
  useEffect(() => { alive.current = true; void load(); return () => { alive.current = false } }, [load])

  useEffect(() => {
    if (!dirty) return
    const warn = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', warn)
    setLeaveGuard(to => to.startsWith(`/app/assignments/${id}`) || ask({
      title: 'Leave without saving?', body: 'Your draft has changes that are not saved yet. Leaving will lose them.', action: 'Leave without saving', cancel: 'Keep editing', danger: true,
    }))
    return () => { window.removeEventListener('beforeunload', warn); setLeaveGuard(null) }
  }, [dirty, id])

  if (error) return <div className="empty"><h1>This assignment did not open</h1><p>{error}</p><div className="actions"><Button tone="primary" onClick={() => void load()}>Try again</Button><Button onClick={() => void navigate('/app/assignments')}>All assignments</Button></div></div>
  if (!item) return <div className="loading" role="status">Opening the assignment</div>

  const draft = item.draft_json ?? started
  const polished = item.humanized_draft_json
  const requirements = item.analysis_requirements ?? []
  const go = (next: Step) => void navigate(`/app/assignments/${id}${next === 'brief' ? '' : `/${next}`}`, { animate: false })

  const run = async (kind: typeof job, action: () => Promise<void>) => {
    setJob(kind)
    try { await action() } catch (failure) { notify.error(messageOf(failure)) } finally { setJob('') }
  }
  const upload = (files: File[]) => run('upload', async () => {
    accept(await api<Assignment>(`/assignments/${id}/upload`, filesBody(files), 120_000))
    notify.done(files.length === 1 ? 'File attached.' : `${files.length} files attached.`)
  })
  const analyze = () => run('analyze', async () => {
    const found = await api<{ configured: boolean; message: string }>('/assignments/analyze', json('POST', { assignment_id: id }), 60_000)
    await load()
    if (!found.configured || found.message) notify.error('The writing service did not answer, so requirements were copied line by line from the brief.')
  })
  const generate = async () => {
    if (draft && !(await ask({ title: 'Replace the current draft?', body: 'The new draft takes its place when it is ready. Your current text is kept as an earlier version.', action: 'Replace draft', cancel: 'Keep my draft', danger: true }))) return
    await run('draft', () => start(request, style))
  }
  const write = () => {
    setStarted({ title: item.title, author: '', sections: [{ heading: '', body: '', chart: null, image: null }], references: [] })
    setRevision(value => value + 1)
  }
  const saveDraft = async (next: AssignmentDraft) => {
    accept(await api<Assignment>(`/assignments/${id}/draft`, json('PUT', next), 60_000))
    notify.done(polished ? 'Draft saved. Polish it again to update the polished version.' : 'Draft saved.')
  }
  const setStatus = async (status: AssignmentStatus) => {
    try { accept(await api<Assignment>(`/assignments/${id}/status`, json('PATCH', { status }))) } catch (failure) { notify.error(messageOf(failure)) }
  }
  const remove = async () => {
    if (!(await ask({ title: 'Delete this assignment?', body: 'The brief, drafts and requirements will be removed for good. Files in your Drive are not touched.', action: 'Delete assignment', danger: true }))) return
    try {
      await api(`/assignments/${id}`, { method: 'DELETE' })
      setLeaveGuard(null)
      drop(id)
      notify.done('Assignment deleted.')
      void navigate('/app/assignments', { replace: true })
    } catch (failure) { notify.error(messageOf(failure)) }
  }

  const requestForm = (
    <section className="margin-block">
      <h2>{draft ? 'Write a new draft' : 'Draft from the brief'}</h2>
      <label className="field"><span>Anything to focus on <small>optional</small></span>
        <textarea rows={3} maxLength={5000} value={request} onChange={event => setRequest(event.target.value)} />
      </label>
      <label className="field"><span>Reference style</span>
        <select value={style} onChange={event => setStyle(event.target.value as CitationStyle)}><option value="apa">APA</option><option value="mla">MLA</option><option value="harvard">Harvard</option></select>
      </label>
      <Button tone={draft ? 'plain' : 'primary'} icon="pen" disabled={!!job} onClick={() => void generate()}>{draft ? 'Generate a new draft' : 'Generate draft'}</Button>
    </section>
  )

  return (
    <>
      <a className="back" {...linkTo('/app/assignments')}><Icon name="back" /> Assignments</a>
      <div className="card assignment-head">
      <div className="page-head">
        <div>
          <h1 style={{ viewTransitionName: 'assignment-title' }}>{item.title}</h1>
          <p>{item.course && <span>{item.course}</span>}<DueMark item={item} /></p>
        </div>
        <label className="status-select"><span>Status</span>
          <select value={item.status} onChange={event => void setStatus(event.target.value as AssignmentStatus)}><option>Not started</option><option>In progress</option><option>Completed</option></select>
        </label>
      </div>
      <Stepper id={id} step={step} done={{ brief: requirements.length > 0, draft: !!item.draft_json, polish: !!polished, 'hand-in': item.status === 'Completed' }} />
      </div>

      {step === 'brief' && (
        <div className="with-margin">
          <div className="stack">
            <section className="card brief">
              <h2>Instructions</h2>
              {item.description ? <div className="brief-text">{item.description}</div> : <p>This assignment has no written instructions. Attach the brief as a file so requirements can be read from it.</p>}
              {item.classroom_link && <p><a className="text-link" href={item.classroom_link} target="_blank" rel="noreferrer">Open in Classroom <Icon name="external" size={16} /></a></p>}
            </section>
            <section className="card">
              <h2>Files</h2>
              {item.attachment_names.length > 0 && <ul className="files">{item.attachment_names.map((name, index) => <li key={`${name}-${index}`}><Icon name="file" /><Attachment name={name} /></li>)}</ul>}
              <FileDrop busy={job === 'upload'} onFiles={files => void upload(files)} />
              <Button tone="quiet" icon="search" onClick={() => setDriveOpen(true)}>Attach from Google Drive</Button>
            </section>
            <section className="card danger-zone"><Button tone="quiet" icon="trash" onClick={() => void remove()}>Delete assignment</Button></section>
          </div>
          <aside className="margin">
            {requirements.length > 0 && <Requirements key={requirements.join()} id={id} items={requirements} summary={item.analysis_summary} />}
            <section className="margin-block">
              {!requirements.length && <><h2>Find the requirements</h2><p>Reads the instructions and attached files, then lists what your work has to cover.</p></>}
              <Button tone={requirements.length ? 'plain' : 'primary'} busy={job === 'analyze'} disabled={!!job} onClick={() => void analyze()}>{job === 'analyze' ? 'Reading the brief' : requirements.length ? 'Read the brief again' : 'Find requirements'}</Button>
              {requirements.length > 0 && <Button tone="primary" onClick={() => go('draft')}>{draft ? 'Go to the draft' : 'Start the draft'}</Button>}
            </section>
          </aside>
        </div>
      )}

      {/* The editor stays mounted so unsaved text survives a look at another step. */}
      <div hidden={step !== 'draft'}>
        {draftRun?.status === 'failed' && <RunStopped run={draftRun} busy={job === 'draft'} onResume={() => void run('draft', resume)} />}
        {draftRun?.status === 'running' ? (
          <RunProgress run={draftRun} />
        ) : draft ? (
          <div className="with-margin">
            <DraftEditor key={revision} draft={draft} onSave={saveDraft} onDirty={setDirty} />
            <aside className="margin">
              {requirements.length > 0 && <Requirements key={requirements.join()} id={id} items={requirements} />}
              {item.draft_json && <section className="margin-block"><h2>Next</h2><p>When the content is right, adjust the wording or go straight to handing in.</p><Button onClick={() => go('polish')}>Polish the wording</Button><Button tone="primary" onClick={() => go('hand-in')}>Hand in</Button></section>}
              {requestForm}
            </aside>
          </div>
        ) : (
          <div className="two-ways">
            {requestForm}
            <section className="margin-block"><h2>Write it yourself</h2><p>Open a blank page with sections, images and a live word count.</p><Button icon="plus" disabled={!!job} onClick={write}>Start a blank draft</Button></section>
          </div>
        )}
      </div>

      {step === 'polish' && (!item.draft_json ? (
        <div className="empty"><h2>Save a draft first</h2><p>Polishing works on a saved draft. Write or generate one, then come back here.</p><Button tone="primary" onClick={() => go('draft')}>Go to the draft</Button></div>
      ) : (
        <div className="with-margin">
          <div className="stack">
            {job === 'polish' ? <WritingSheet title="Polishing the wording" detail="Your original draft is kept as it is." seconds={seconds} />
              : polished ? (
                <>
                  {!polished.references.length && item.draft_json.references.length > 0 && <p className="warn"><Icon name="alert" />This version has no reference list. Your original draft keeps all {item.draft_json.references.length} references, so hand in the original if you need them.</p>}
                  <Paper draft={polished} title={item.title} />
                </>
              ) : <div className="empty"><h2>No polished version yet</h2><p>Choose a tone and polish your saved draft. The result appears here next to your original, which stays unchanged.</p></div>}
          </div>
          <aside className="margin">
            <PolishPanel assignmentId={id} again={!!polished} onBusy={busy => setJob(busy ? 'polish' : '')} onPolished={load} />
            {polished && <section className="margin-block"><Button icon="copy" onClick={() => void navigator.clipboard.writeText(polished.sections.map(section => `${section.heading}\n\n${section.body}`).join('\n\n')).then(() => notify.done('Polished text copied.'), () => notify.error('The text could not be copied. Select it and copy it by hand.'))}>Copy text</Button><Button tone="primary" onClick={() => go('hand-in')}>Hand in</Button></section>}
          </aside>
        </div>
      ))}

      {step === 'hand-in' && (item.draft_json
        ? <HandIn assignment={item} dirty={dirty} onCompleted={() => void setStatus('Completed')} />
        : <div className="empty"><h2>Nothing to hand in yet</h2><p>Save a draft first. Then you can download it, keep it in Drive or turn it in.</p><Button tone="primary" onClick={() => go('draft')}>Go to the draft</Button></div>)}

      <DriveDialog assignmentId={id} open={driveOpen} onClose={() => setDriveOpen(false)} onAttached={accept} />
    </>
  )
}
