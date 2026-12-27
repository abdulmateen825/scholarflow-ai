import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { daysUntil, longDate, startOfToday } from '../lib/dates'
import { assignmentLink } from '../lib/router'
import { insideTerm, placeLabels, shortName, termAround, ticksOf } from '../lib/term'
import type { Assignment } from '../lib/types'
import { Icon } from './ui'

const ROW = 44, HEAD = 34, BODY = 52, LATE_GAP = 7
// The late line draws itself once per page load, not on every visit.
let lineDrawn = false

const plural = (count: number, noun: string) => `${count} ${noun}${count === 1 ? '' : 's'}`

export function TermRuler({ items }: { items: Assignment[] }) {
  const sheet = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  const [draws] = useState(() => !lineDrawn)
  useEffect(() => { lineDrawn = true }, [])
  useLayoutEffect(() => {
    const node = sheet.current!
    const measure = () => setWidth(node.clientWidth)
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(node)
    return () => observer.disconnect()
  }, [])

  const today = startOfToday()
  const term = termAround(items, today)
  const { months, weeks } = ticksOf(term)
  const dated = items.filter(item => item.due_date)
  const pins = dated.filter(item => insideTerm(term, item.due_date!)).sort((a, b) => a.due_date!.localeCompare(b.due_date!))
  const outside = dated.filter(item => item.status !== 'Completed').length - pins.filter(item => item.status !== 'Completed').length
  const isLate = (item: Assignment) => item.status !== 'Completed' && daysUntil(item.due_date!) < 0
  const names = pins.map(item => shortName(item.title))
  const places = placeLabels(pins.map((item, index) => ({ x: term.position(item.due_date!) * width, width: names[index].length * 8.6 + (item.status === 'Completed' ? 52 : 34) })), width)
  const late = pins.filter(isLate)
  const rows = Math.max(1, ...places.map(place => place.row + 1))
  const lateBand = 14 + late.length * LATE_GAP
  const height = HEAD + rows * ROW + lateBand + BODY
  const now = term.position(today)
  const span = `${term.start.toLocaleDateString('en', { month: 'long', year: 'numeric' })} to ${new Date(term.end.getTime() - 1).toLocaleDateString('en', { month: 'long', year: 'numeric' })}`

  return (
    <section className="card ruler" aria-labelledby="ruler-title">
      <h2 id="ruler-title">{span}</h2>
      <p className="sr-only">
        A ruler of due dates. Today is {today.toLocaleDateString('en', { weekday: 'long', month: 'long', day: 'numeric' })}.
        {` ${plural(pins.length, 'dated assignment')}, ${late.length} overdue`}{pins.length ? ', listed from earliest to latest.' : '.'}
      </p>
      <div ref={sheet} className="ruler-sheet" style={{ height }}>
        <div aria-hidden="true">
          <div className="ruler-body">
            {months.map(date => <i key={date.getTime()} className="tick-mark tick-month" style={{ left: `${(term.position(date) - 0.5 / term.length) * 100}%` }}><span>{date.toLocaleDateString('en', { month: 'short' })}</span></i>)}
            {weeks.map(date => <b key={date.getTime()} className="tick-mark" style={{ left: `${(term.position(date) - 0.5 / term.length) * 100}%` }} />)}
          </div>
          <span className="today-mark" style={{ left: `calc(${now * 100}% - 1px)` }} />
          <span className="today-word" style={now > 0.85 ? { right: 0 } : now < 0.1 ? { left: 0 } : { left: `${now * 100}%`, translate: '-50%' }}>Today</span>
          {width > 0 && pins.map((item, index) => {
            const x = term.position(item.due_date!)
            const lateIndex = late.indexOf(item)
            const foot = lateIndex < 0 ? height - BODY : height - BODY - 8 - lateIndex * LATE_GAP
            const top = height - BODY - lateBand - places[index].row * ROW - ROW / 2
            const kind = lateIndex >= 0 ? 'is-late' : item.status === 'Completed' ? 'is-done' : ''
            return (
              <span key={item.id}>
                <span className="pin-stem" style={{ left: `${x * 100}%`, top, height: foot - top }} />
                {lateIndex >= 0 && <span className={`late-line ${draws ? 'draws' : ''}`} style={{ left: `${x * 100}%`, width: `${(now - x) * 100}%`, top: foot - 1 }} />}
                <span className={`pin-head ${kind}`} style={{ left: `${x * 100}%`, top: foot }} />
              </span>
            )
          })}
        </div>
        {width > 0 && (
          <ol className="pins">
            {pins.map((item, index) => {
              const overdue = isLate(item)
              const done = item.status === 'Completed'
              const state = overdue ? `${plural(-daysUntil(item.due_date!), 'day')} late` : done ? 'completed' : item.status.toLowerCase()
              return (
                <li key={item.id}>
                  <a {...assignmentLink(item.id)} className={overdue ? 'is-late' : done ? 'is-done' : ''} title={`${item.title}, due ${longDate(item.due_date!)}`}
                    aria-label={[item.title, item.course, `due ${longDate(item.due_date!)}`, state].filter(Boolean).join(', ')}
                    style={{ left: places[index].left, top: height - BODY - lateBand - places[index].row * ROW - ROW }}>
                    <span>
                      {overdue && <svg className="circle" viewBox="0 0 100 40" preserveAspectRatio="none" aria-hidden="true"><path vectorEffect="non-scaling-stroke" strokeLinecap="round" d="M58 3C30 0 3 7 2 20c-1 13 24 18 50 17 27-1 47-7 46-19C97 7 72 1 40 5" /></svg>}
                      {done && <Icon name="check" size={15} />}{names[index]}
                    </span>
                  </a>
                </li>
              )
            })}
          </ol>
        )}
      </div>
      {!pins.length && <p className="ruler-note">No due dates yet. Sync Classroom, or add an assignment with a date, and it will be pinned here.</p>}
      {outside > 0 && <p className="ruler-note">{plural(outside, 'open assignment')} {outside === 1 ? 'is' : 'are'} due outside these months. See the full list in Assignments.</p>}
    </section>
  )
}
