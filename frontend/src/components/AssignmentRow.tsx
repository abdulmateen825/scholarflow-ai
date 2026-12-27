import { motion } from 'motion/react'
import { daysUntil, dueLabel } from '../lib/dates'
import { assignmentLink, wasLastOpened } from '../lib/router'
import type { Assignment } from '../lib/types'
import { StatusMark } from './ui'

export function AssignmentRow({ item }: { item: Assignment }) {
  const overdue = item.status !== 'Completed' && !!item.due_date && daysUntil(item.due_date) < 0
  return (
    <motion.li layout="position" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
      transition={{ duration: 0.22, layout: { type: 'spring', stiffness: 460, damping: 42 } }}>
      <a className="row" {...assignmentLink(item.id)}>
        <span className="row-main">
          <strong data-travels style={wasLastOpened(item.id) ? { viewTransitionName: 'assignment-title' } : undefined}>{item.title}</strong>
          <small>{item.course || 'No course'}</small>
        </span>
        <StatusMark status={item.status} />
        <span className={`row-due ${overdue ? 'is-late' : ''}`}>{item.status === 'Completed' && item.due_date ? 'Finished' : dueLabel(item.due_date)}</span>
      </a>
    </motion.li>
  )
}
