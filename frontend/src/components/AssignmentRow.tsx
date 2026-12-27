import { motion } from 'motion/react'
import { assignmentLink, wasLastOpened } from '../lib/router'
import type { Assignment } from '../lib/types'
import { DueMark, StatusMark } from './ui'

export function AssignmentRow({ item }: { item: Assignment }) {
  return (
    <motion.li layout="position" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
      transition={{ duration: 0.22, layout: { type: 'spring', stiffness: 460, damping: 42 } }}>
      <a className="row" {...assignmentLink(item.id)}>
        <span className="row-main">
          <strong data-travels style={wasLastOpened(item.id) ? { viewTransitionName: 'assignment-title' } : undefined}>{item.title}</strong>
          <small>{item.course || 'No course'}</small>
        </span>
        <StatusMark status={item.status} />
        <span className="row-due"><DueMark item={item} /></span>
      </a>
    </motion.li>
  )
}
