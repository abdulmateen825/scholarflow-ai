import type { ReactNode } from 'react'
import { TermRuler } from '../components/TermRuler'
import { Button, Icon } from '../components/ui'
import { daysUntil, longDate } from '../lib/dates'
import { assignmentLink, linkTo, navigate } from '../lib/router'
import { useToday } from '../lib/today'
import type { Assignment } from '../lib/types'
import { useWorkspace } from '../lib/workspace'

const STATUS_ICON = { 'Not started': 'circle', 'In progress': 'pen', Completed: 'check' } as const
const SHOWN = 6

function dueWords(iso: string) {
  const left = daysUntil(iso)
  const day = longDate(iso)
  if (left < 0) return <>Due {day}, <span className="late-words">now {-left} {left === -1 ? 'day' : 'days'} late</span></>
  if (left === 0) return <>Due today, {day}</>
  return <>Due {left === 1 ? 'tomorrow' : `in ${left} days`}, {day}</>
}

function HandInNext({ item, open }: { item?: Assignment; open: number }) {
  if (!item) {
    return (
      <section className="card hand-next">
        <h1>Hand in next</h1>
        <h2>{open ? 'Nothing has a due date' : 'Everything is finished'}</h2>
        <p>{open ? 'Pick any assignment from the list below.' : 'Sync Classroom to look for new work, or add an assignment yourself.'}</p>
        <Button tone="primary" onClick={() => void navigate(open ? '/app/assignments' : '/app/assignments/new')}>{open ? 'See assignments' : 'New assignment'}</Button>
      </section>
    )
  }
  return (
    <section className="card hand-next">
      <h1>Hand in next</h1>
      <h2><span>{item.title}</span></h2>
      <p>{dueWords(item.due_date!)}</p>
      <Button tone="primary" onClick={() => void navigate(`/app/assignments/${item.id}`)}>Open assignment</Button>
    </section>
  )
}

function PlainList({ title, items, empty }: { title: string; items: Assignment[]; empty: ReactNode }) {
  return (
    <section className="card plain">
      <h2>{title}</h2>
      {!items.length ? <p>{empty}</p> : (
        <ul>
          {items.slice(0, SHOWN).map(item => (
            <li key={item.id}><a {...assignmentLink(item.id)}>
              <strong>{item.title}</strong>
              <span>{item.course || 'No course'}</span>
              <span className="state"><Icon name={STATUS_ICON[item.status]} size={16} />{item.status}</span>
            </a></li>
          ))}
        </ul>
      )}
      {items.length > SHOWN && <a className="plain-more" {...linkTo('/app/assignments')}>See all {items.length} in Assignments</a>}
    </section>
  )
}

export function Overview() {
  const { assignments, loading, loadError, refresh, sync, syncing } = useWorkspace()
  useToday()
  if (loading) return <div className="loading" role="status">Loading your assignments</div>
  if (loadError) {
    return (
      <div className="empty">
        <h1>Your assignments did not load</h1>
        <p>{loadError}</p>
        <Button tone="primary" onClick={() => void refresh()}>Try again</Button>
      </div>
    )
  }
  if (!assignments.length) {
    return (
      <div className="stack">
        <section className="card hand-next">
          <h1>Hand in next</h1>
          <h2>No assignments yet</h2>
          <p>Import your coursework from Google Classroom, or add an assignment yourself.</p>
          <div className="actions">
            <Button tone="primary" icon="sync" busy={syncing} onClick={() => void sync()}>Sync Classroom</Button>
            <Button icon="plus" onClick={() => void navigate('/app/assignments/new')}>New assignment</Button>
          </div>
        </section>
        <TermRuler items={assignments} />
      </div>
    )
  }

  const open = assignments.filter(item => item.status !== 'Completed')
  const dated = open.filter(item => item.due_date).sort((a, b) => a.due_date!.localeCompare(b.due_date!))
  const add = <a className="text-link" {...linkTo('/app/assignments/new')}>add an assignment</a>
  return (
    <div className="stack">
      <HandInNext item={dated[0]} open={open.length} />
      <TermRuler items={assignments} />
      <PlainList title="Overdue" items={dated.filter(item => daysUntil(item.due_date!) < 0)} empty="Nothing is late. Start on the next one coming up." />
      <PlainList title="Coming up" items={dated.filter(item => daysUntil(item.due_date!) >= 0)} empty={<>Nothing is due ahead. Sync Classroom to check for new work, or {add}.</>} />
      <PlainList title="No due date" items={open.filter(item => !item.due_date)} empty={<>Everything has a date. If you get a task without one, {add} and it will wait here.</>} />
    </div>
  )
}
