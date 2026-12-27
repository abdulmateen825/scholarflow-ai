import { motion } from 'motion/react'
import { AssignmentRow } from '../components/AssignmentRow'
import { Button, Icon } from '../components/ui'
import { addDays, daysUntil, dueLabel, longDate, startOfToday } from '../lib/dates'
import { assignmentLink, navigate } from '../lib/router'
import type { Assignment } from '../lib/types'
import { useWorkspace } from '../lib/workspace'

const SPAN = 14
const plural = (count: number, noun: string) => `${count} ${noun}${count === 1 ? '' : 's'}`

function headline(overdue: Assignment[], upcoming: Assignment[]) {
  if (overdue.length === 1) return `${overdue[0].title} is overdue`
  if (overdue.length) return `${overdue.length} assignments are overdue`
  if (upcoming.length) return `${upcoming[0].title} is ${dueLabel(upcoming[0].due_date).toLowerCase()}`
  return 'Nothing is due in the next two weeks'
}

/** Each bar is the time left: it starts today and ends on the due date. */
function Runway({ items }: { items: Assignment[] }) {
  const today = startOfToday()
  const days = Array.from({ length: SPAN + 1 }, (_, index) => addDays(today, index))
  return (
    <section className="runway" aria-labelledby="runway-title">
      <h2 id="runway-title">Time left, next two weeks</h2>
      <div className="runway-grid">
        <div className="runway-days" aria-hidden="true">
          {days.map((day, index) => (
            <span key={index} className={day.getDay() % 6 === 0 ? 'is-weekend' : ''}>
              <small>{index === 0 && <span className="long">Today</span>}<span className={index === 0 ? 'short' : ''}>{day.toLocaleDateString('en', { weekday: 'short' }).slice(0, 2)}</span></small>
              {day.getDate()}
            </span>
          ))}
        </div>
        <ul>
          {items.map((item, index) => {
            const left = daysUntil(item.due_date!)
            return (
              <li key={item.id}>
                <a {...assignmentLink(item.id)} title={`${item.title}, due ${longDate(item.due_date!)}`}>
                  <span className="runway-label"><strong>{item.title}</strong><small>{dueLabel(item.due_date)}</small></span>
                  <span className="runway-track" aria-hidden="true">
                    <motion.span className="runway-bar" style={{ width: `${((left + 0.5) / (SPAN + 1)) * 100}%` }}
                      initial={{ scaleX: 0 }} animate={{ scaleX: 1 }}
                      transition={{ duration: 0.7, delay: 0.08 * index, ease: [0.2, 0.8, 0.2, 1] }} />
                  </span>
                </a>
              </li>
            )
          })}
        </ul>
      </div>
    </section>
  )
}

export function Overview() {
  const { assignments, loading, loadError, refresh, sync, syncing } = useWorkspace()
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
      <div className="empty">
        <h1>Add your first assignment</h1>
        <p>Import your coursework from Google Classroom, or type in a brief and attach the files that came with it.</p>
        <div className="actions">
          <Button tone="primary" icon="sync" busy={syncing} onClick={() => void sync()}>Sync Classroom</Button>
          <Button icon="plus" onClick={() => void navigate('/app/assignments/new')}>New assignment</Button>
        </div>
      </div>
    )
  }

  const open = assignments.filter(item => item.status !== 'Completed')
  const dated = open.filter(item => item.due_date).sort((a, b) => a.due_date!.localeCompare(b.due_date!))
  const overdue = dated.filter(item => daysUntil(item.due_date!) < 0)
  const upcoming = dated.filter(item => { const left = daysUntil(item.due_date!); return left >= 0 && left <= SPAN })
  const shown = new Set([...overdue, ...upcoming.slice(0, 8)].map(item => item.id))
  const rest = open.filter(item => !shown.has(item.id)).slice(0, 5)
  const working = open.filter(item => item.status === 'In progress').length
  const done = assignments.length - open.length

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{headline(overdue, upcoming)}</h1>
          <p>{plural(open.length, 'open assignment')}, {working} in progress and {done} completed.</p>
        </div>
        <Button tone="primary" icon="plus" onClick={() => void navigate('/app/assignments/new')}>New assignment</Button>
      </div>
      {overdue.length > 0 && (
        <section className="late" aria-labelledby="late-title">
          <h2 id="late-title"><Icon name="alert" /> Overdue</h2>
          <ul className="rows">{overdue.map(item => <AssignmentRow key={item.id} item={item} />)}</ul>
        </section>
      )}
      {upcoming.length > 0 && <Runway items={upcoming.slice(0, 8)} />}
      {rest.length > 0 && (
        <section>
          <h2>Also open</h2>
          <ul className="rows">{rest.map(item => <AssignmentRow key={item.id} item={item} />)}</ul>
        </section>
      )}
    </>
  )
}
