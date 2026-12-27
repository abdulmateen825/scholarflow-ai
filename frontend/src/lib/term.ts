import { startOfToday } from './dates'
import type { Assignment } from './types'

const DAY = 86_400_000
const at = (iso: string) => new Date(`${iso}T00:00:00`)
const month = (date: Date, shift = 0) => new Date(date.getFullYear(), date.getMonth() + shift, 1)
const days = (from: Date, to: Date) => Math.round((to.getTime() - from.getTime()) / DAY)

export type Term = { start: Date; end: Date; length: number; position: (date: Date | string) => number }

/**
 * The app stores no term dates, so the ruler covers whole months around today and all open dated work:
 * at least four months, and at most eleven back and six ahead.
 */
export function termAround(items: Assignment[], today = startOfToday()): Term {
  const dates = items.filter(item => item.due_date && item.status !== 'Completed').map(item => at(item.due_date!)).sort((a, b) => a.getTime() - b.getTime())
  const latest = (a: Date, b: Date) => (a > b ? a : b)
  const earliest = (a: Date, b: Date) => (a < b ? a : b)
  const start = latest(month(earliest(dates[0] ?? today, today)), month(today, -11))
  const wanted = earliest(month(latest(dates[dates.length - 1] ?? today, today), 1), month(today, 7))
  const end = latest(wanted, month(start, 4))
  const length = days(start, end)
  return { start, end, length, position: date => (days(start, typeof date === 'string' ? at(date) : date) + 0.5) / length }
}

export const insideTerm = (term: Term, iso: string) => at(iso) >= term.start && at(iso) < term.end

/** Every month start, and every Monday between them. */
export function ticksOf(term: Term) {
  const months: Date[] = []
  for (let date = term.start; date < term.end; date = month(date, 1)) months.push(date)
  const weeks: Date[] = []
  for (let index = 0; index < term.length; index += 1) {
    const date = new Date(term.start.getFullYear(), term.start.getMonth(), term.start.getDate() + index)
    if (date.getDay() === 1 && date.getDate() !== 1) weeks.push(date)
  }
  return { months, weeks }
}

/** The opening words of a title, short enough to sit on the ruler. */
export function shortName(title: string) {
  const opening = title.trim().split(/[:;,(\u2013\u2014]/)[0].trim()
  let name = ''
  for (const word of (opening.length > 2 ? opening : title.trim()).split(/\s+/)) {
    if (name && `${name} ${word}`.length > 20) break
    name = name ? `${name} ${word}` : word
  }
  return name.replace(/\s+(and|of|the|on|in|for|to|a|an)$/i, '').slice(0, 22)
}

/** Stacks labels so that none overlap. Later dates sit lower, so a stem never runs through another label. Gives each its left edge in pixels and its row, counted up from the ruler. */
export function placeLabels(labels: { x: number; width: number }[], total: number) {
  const rows: [number, number][][] = []
  return labels.toReversed().map(({ x, width }) => {
    const left = Math.max(0, Math.min(x - 12, total - width))
    // One above the highest row it would touch.
    const row = rows.findLastIndex(taken => taken.some(([from, to]) => left < to && left + width > from)) + 1
    if (row === rows.length) rows.push([])
    rows[row].push([left, left + width])
    return { left, row }
  }).toReversed()
}
