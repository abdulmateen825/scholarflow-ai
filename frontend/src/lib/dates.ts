const DAY = 86_400_000

const parse = (iso: string) => new Date(`${iso}T00:00:00`)

export function startOfToday(): Date {
  const now = new Date()
  return new Date(now.getFullYear(), now.getMonth(), now.getDate())
}

export const daysUntil = (iso: string) => Math.round((parse(iso).getTime() - startOfToday().getTime()) / DAY)

export const addDays = (date: Date, days: number) =>
  new Date(date.getFullYear(), date.getMonth(), date.getDate() + days)

export const shortDate = (iso: string) =>
  parse(iso).toLocaleDateString('en', { weekday: 'short', month: 'short', day: 'numeric' })

export const longDate = (iso: string) =>
  parse(iso).toLocaleDateString('en', { weekday: 'long', month: 'long', day: 'numeric' })

/** "Due today", "Due in 3 days", "4 days overdue". */
export function dueLabel(iso: string | null): string {
  if (!iso) return 'No due date'
  const days = daysUntil(iso)
  if (days === 0) return 'Due today'
  if (days === 1) return 'Due tomorrow'
  if (days === -1) return '1 day overdue'
  if (days < 0) return `${-days} days overdue`
  if (days < 15) return `Due in ${days} days`
  return `Due ${shortDate(iso)}`
}
