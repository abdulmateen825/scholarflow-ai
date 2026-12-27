import { useEffect, useId, useRef } from 'react'
import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { daysUntil, dueLabel } from '../lib/dates'
import { dismissToast, useQuestion, useToasts } from '../lib/feedback'
import type { Assignment, AssignmentStatus } from '../lib/types'

const PATHS = {
  plus: 'M12 5v14M5 12h14',
  check: 'M5 12.5l4.5 4.5L19 7.5',
  close: 'M6 6l12 12M18 6L6 18',
  back: 'M19 12H5M11 6l-6 6 6 6',
  sync: 'M20 11a8 8 0 0 0-14.3-4L4 9M4 4v5h5M4 13a8 8 0 0 0 14.3 4L20 15M20 20v-5h-5',
  file: 'M14 3H6v18h12V7zM14 3v4h4M9 12h6M9 16h6',
  upload: 'M12 16V5M7.5 9.5L12 5l4.5 4.5M5 19h14',
  download: 'M12 5v11M7.5 11.5L12 16l4.5-4.5M5 19h14',
  image: 'M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4M15.5 9h.01',
  trash: 'M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13',
  search: 'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM16 16l4 4',
  pen: 'M4 20l1-4L16 5l3 3L8 19z',
  alert: 'M12 8v5M12 16.5h.01M12 3l9.5 17h-19z',
  copy: 'M9 9h11v11H9zM5 15H4V4h11v1',
  replay: 'M5 5v5h5M5.5 14a7 7 0 1 0 1-7L5 10',
  grid: 'M4 4h7v7H4zM13 4h7v4h-7zM13 11h7v9h-7zM4 14h7v6H4z',
  link: 'M10 14a4 4 0 0 0 5.7 0l3-3A4 4 0 0 0 13 5.300l-1 1M14 10a4 4 0 0 0-5.700 0l-3 3A4 4 0 0 0 11 18.700l1-1',
  clock: 'M12 20a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM12 8v4.500l3 1.500',
  circle: 'M12 19a7 7 0 1 0 0-14 7 7 0 0 0 0 14z',
  external: 'M13 5h6v6M19 5l-9 9M17 14v5H5V7h5',
} as const

export type IconName = keyof typeof PATHS

export function Icon({ name, size = 18 }: { name: IconName; size?: number }) {
  return (
    <svg className="icon" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  )
}

export function Logo() {
  return (
    <span className="logo">
      <svg width="26" height="30" viewBox="0 0 26 30" aria-hidden="true">
        <path d="M1 3a2 2 0 0 1 2-2h14l8 8v18a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2z" className="logo-sheet" />
        <path d="M17 1l8 8h-8z" className="logo-fold" />
        <path d="M6 13h11v4H6z" className="logo-mark" />
        <path d="M6 21.5h13" className="logo-line" strokeWidth="1.8" strokeLinecap="round" />
      </svg>
      <span className="logo-name">ScholarFlow</span>
    </span>
  )
}

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  tone?: 'primary' | 'plain' | 'quiet' | 'danger'
  icon?: IconName
  busy?: boolean
}

export function Button({ tone = 'plain', icon, busy = false, disabled, children, className = '', ...rest }: ButtonProps) {
  return (
    <button type="button" {...rest} className={`btn btn-${tone} ${className}`} disabled={disabled || busy} aria-busy={busy || undefined}>
      {busy ? <span className="spinner" aria-hidden="true" /> : icon && <Icon name={icon} />}
      {children}
    </button>
  )
}

/** A checkbox mark that is drawn like a pen stroke when it becomes true. */
export function Tick({ on, delay = 0 }: { on: boolean; delay?: number }) {
  return (
    <span className={`tick ${on ? 'is-on' : ''}`} aria-hidden="true">
      <svg viewBox="0 0 24 24" width="22" height="22" fill="none">
        <motion.path d="M5.5 12.5l4.5 4.8L19.5 5.5" stroke="currentColor" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round"
          initial={false} animate={{ pathLength: on ? 1 : 0, opacity: on ? 1 : 0 }}
          transition={{ pathLength: { duration: 0.32, delay: on ? delay : 0, ease: 'easeOut' }, opacity: { duration: 0.01, delay: on ? delay : 0 } }} />
      </svg>
    </span>
  )
}

export type ChipTone = 'neutral' | 'active' | 'success' | 'warning' | 'danger'

export function Chip({ tone, icon, children }: { tone: ChipTone; icon: IconName; children: ReactNode }) {
  return <span className={`chip chip-${tone}`}><Icon name={icon} size={15} />{children}</span>
}

export function StatusMark({ status }: { status: AssignmentStatus }) {
  if (status === 'Completed') return <Chip tone="success" icon="check">{status}</Chip>
  if (status === 'In progress') return <Chip tone="active" icon="pen">{status}</Chip>
  return <Chip tone="neutral" icon="circle">{status}</Chip>
}

/** The due date, raised to a chip once it is close or has passed. */
export function DueMark({ item }: { item: Pick<Assignment, 'status' | 'due_date'> }) {
  if (item.status === 'Completed' && item.due_date) return <>Finished</>
  const label = dueLabel(item.due_date)
  const left = item.due_date ? daysUntil(item.due_date) : Infinity
  if (left < 0) return <Chip tone="danger" icon="alert">{label}</Chip>
  if (left <= 1) return <Chip tone="warning" icon="clock">{label}</Chip>
  return <>{label}</>
}

type SegmentedProps<T extends string> = {
  label: string
  value: T
  options: { value: T; label: string; disabled?: boolean }[]
  onChange: (value: T) => void
}

export function Segmented<T extends string>({ label, value, options, onChange }: SegmentedProps<T>) {
  const id = useId()
  return (
    <fieldset className="segmented">
      <legend>{label}</legend>
      <div>
        {options.map(option => (
          <label key={option.value} className={value === option.value ? 'is-on' : ''}>
            {value === option.value && <motion.span className="segmented-marker" layoutId={id} transition={{ type: 'spring', stiffness: 500, damping: 38 }} />}
            <input type="radio" name={id} checked={value === option.value} disabled={option.disabled} onChange={() => onChange(option.value)} />
            <span>{option.label}</span>
          </label>
        ))}
      </div>
    </fieldset>
  )
}

export function Modal({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: string; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null)
  const id = useId()
  useEffect(() => {
    const dialog = ref.current
    if (open && dialog && !dialog.open) dialog.showModal()
    if (!open && dialog?.open) dialog.close()
  }, [open])
  return (
    <dialog ref={ref} className="modal" aria-labelledby={id}
      onCancel={event => { event.preventDefault(); onClose() }}
      onMouseDown={event => { if (event.target === event.currentTarget) onClose() }}>
      {open && (
        <div className="modal-body">
          <header>
            <h2 id={id}>{title}</h2>
            <button type="button" className="icon-btn" onClick={onClose} aria-label="Close"><Icon name="close" /></button>
          </header>
          {children}
        </div>
      )}
    </dialog>
  )
}

/** Hosts the confirmation dialog and the short messages shown after an action. */
export function FeedbackHost() {
  const toasts = useToasts()
  const question = useQuestion()
  return (
    <>
      <Modal open={!!question} onClose={() => question?.answer(false)} title={question?.title ?? ''}>
        <p>{question?.body}</p>
        <div className="actions">
          <Button onClick={() => question?.answer(false)}>{question?.cancel ?? 'Cancel'}</Button>
          <Button tone={question?.danger ? 'danger' : 'primary'} onClick={() => question?.answer(true)}>{question?.action}</Button>
        </div>
      </Modal>
      <div className="toasts" role="status">
        <AnimatePresence>
          {toasts.map(toast => (
            <motion.div key={toast.id} layout className={`toast toast-${toast.tone}`}
              initial={{ opacity: 0, x: 40 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 40 }}
              transition={{ type: 'spring', stiffness: 420, damping: 36 }}>
              <Icon name={toast.tone === 'done' ? 'check' : 'alert'} />
              <span>{toast.text}</span>
              <button type="button" className="icon-btn" onClick={() => dismissToast(toast.id)} aria-label="Dismiss message"><Icon name="close" size={16} /></button>
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
    </>
  )
}

/** A page that keeps writing itself while a long request is running. */
export function WritingSheet({ title, detail, seconds }: { title: string; detail: string; seconds: number }) {
  const lines = [62, 96, 91, 98, 70, 0, 48, 94, 97, 83]
  return (
    <div className="card writing" role="status">
      <div className="writing-page" aria-hidden="true">
        {lines.map((width, index) => (
          <span key={index} style={{ width: `${width}%`, animationDelay: `${index * 0.42}s` }} className={index === 0 || index === 6 ? 'is-heading' : ''} />
        ))}
      </div>
      <div>
        <h2>{title}</h2>
        <p>{detail}</p>
        <p className="writing-time" aria-hidden="true">{Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, '0')} so far</p>
      </div>
    </div>
  )
}
