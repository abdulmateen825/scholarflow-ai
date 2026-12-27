import { useMemo, useState } from 'react'
import { AnimatePresence, LayoutGroup } from 'motion/react'
import { AssignmentRow } from '../components/AssignmentRow'
import { TermRuler } from '../components/TermRuler'
import { Button, Icon } from '../components/ui'
import { daysUntil } from '../lib/dates'
import { navigate } from '../lib/router'
import { useToday } from '../lib/today'
import type { Assignment } from '../lib/types'
import { useWorkspace } from '../lib/workspace'

const GROUPS = ['Overdue', 'Due this week', 'Later', 'No due date', 'Completed'] as const

function groupOf(item: Assignment): (typeof GROUPS)[number] {
  if (item.status === 'Completed') return 'Completed'
  if (!item.due_date) return 'No due date'
  const left = daysUntil(item.due_date)
  return left < 0 ? 'Overdue' : left <= 7 ? 'Due this week' : 'Later'
}

export function Assignments() {
  const { assignments, loading, loadError, refresh } = useWorkspace()
  useToday()
  const [query, setQuery] = useState('')
  const [course, setCourse] = useState('')
  const [status, setStatus] = useState('')

  const courses = useMemo(() => [...new Set(assignments.map(item => item.course).filter(Boolean))].sort(), [assignments])
  const needle = query.trim().toLowerCase()
  const matches = assignments
    .filter(item => (!course || item.course === course) && (!status || item.status === status)
      && (!needle || `${item.title} ${item.course}`.toLowerCase().includes(needle)))
    .sort((a, b) => (a.due_date ?? '9').localeCompare(b.due_date ?? '9'))
  const filtered = !!(needle || course || status)
  const clear = () => { setQuery(''); setCourse(''); setStatus('') }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Assignments</h1>
          <p>Every brief from Classroom and the ones you add yourself, sorted by due date.</p>
        </div>
        <Button tone="primary" icon="plus" onClick={() => void navigate('/app/assignments/new')}>New assignment</Button>
      </div>
      {loading ? <div className="loading" role="status">Loading your assignments</div>
        : loadError ? (
          <div className="empty"><h2>Your assignments did not load</h2><p>{loadError}</p><Button onClick={() => void refresh()}>Try again</Button></div>
        ) : !assignments.length ? (
          <div className="empty"><h2>No assignments yet</h2><p>Use Sync Classroom to import your coursework, or add one by hand.</p></div>
        ) : (
          <>
            <div className="filters" role="search">
              <label className="search"><Icon name="search" /><span className="sr-only">Search assignments</span>
                <input type="search" value={query} onChange={event => setQuery(event.target.value)} placeholder="Search by title or course" />
              </label>
              <label><span className="sr-only">Course</span>
                <select value={course} onChange={event => setCourse(event.target.value)}>
                  <option value="">All courses</option>
                  {courses.map(name => <option key={name}>{name}</option>)}
                </select>
              </label>
              <label><span className="sr-only">Status</span>
                <select value={status} onChange={event => setStatus(event.target.value)}>
                  <option value="">Any status</option><option>Not started</option><option>In progress</option><option>Completed</option>
                </select>
              </label>
              {filtered && <Button tone="quiet" onClick={clear}>Clear filters</Button>}
            </div>
            {!matches.length && <div className="empty"><h2>No assignments match</h2><p>Try a different search, or clear the filters to see all {assignments.length}.</p><Button onClick={clear}>Clear filters</Button></div>}
            <div className="stack"><LayoutGroup>
              {course && <TermRuler key={course} items={assignments.filter(item => item.course === course)} />}
              {GROUPS.map(group => {
                const items = matches.filter(item => groupOf(item) === group)
                if (!items.length) return null
                return (
                  <section key={group} className={`card group ${group === 'Overdue' ? 'late' : ''}`}>
                    <h2>{group === 'Overdue' && <Icon name="alert" />}{group} <span className="count">{items.length}</span></h2>
                    <ul className="rows"><AnimatePresence initial={false} mode="popLayout">{items.map(item => <AssignmentRow key={item.id} item={item} />)}</AnimatePresence></ul>
                  </section>
                )
              })}
            </LayoutGroup></div>
          </>
        )}
    </>
  )
}
