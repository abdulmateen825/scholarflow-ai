import { useSyncExternalStore } from 'react'
import type { MouseEvent } from 'react'
import { flushSync } from 'react-dom'

type Guard = (to: string) => boolean | Promise<boolean>

let guard: Guard | null = null
let current = window.location.pathname
const listeners = new Set<() => void>()

/** Registers a check that runs before leaving a screen, for example to protect unsaved edits. */
export function setLeaveGuard(next: Guard | null) {
  guard = next
}

function commit(path: string) {
  current = path
  flushSync(() => listeners.forEach(listener => listener()))
}

const reducedMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

type Options = { replace?: boolean; animate?: boolean }

export async function navigate(to: string, { replace = false, animate = true }: Options = {}) {
  if (to === current) return
  if (guard && !(await guard(to))) return
  const apply = () => {
    window.history[replace ? 'replaceState' : 'pushState']({}, '', to)
    commit(to)
    if (animate) window.scrollTo(0, 0)
  }
  if (animate && !reducedMotion() && 'startViewTransition' in document) document.startViewTransition(apply)
  else apply()
}

window.addEventListener('popstate', async () => {
  const to = window.location.pathname
  if (guard && !(await guard(to))) {
    window.history.pushState({}, '', current)
    return
  }
  commit(to)
})

const subscribe = (listener: () => void) => {
  listeners.add(listener)
  return () => void listeners.delete(listener)
}

export const usePath = () => useSyncExternalStore(subscribe, () => current)

/** Props for a real link that navigates in place but still opens in a new tab when asked. */
export const linkTo = (to: string, options?: Options) => ({
  href: to,
  onClick: (event: MouseEvent) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) return
    event.preventDefault()
    void navigate(to, options)
  },
})

let lastOpened = ''
export const wasLastOpened = (id: string) => id === lastOpened

/** Opens an assignment and lets its title travel from the list into the page heading. */
export const assignmentLink = (id: string) => ({
  href: `/app/assignments/${id}`,
  onClick: (event: MouseEvent<HTMLElement>) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) return
    event.preventDefault()
    document.querySelectorAll<HTMLElement>('[data-travels]').forEach(node => { node.style.viewTransitionName = '' })
    const title = event.currentTarget.querySelector<HTMLElement>('[data-travels]')
    if (title) title.style.viewTransitionName = 'assignment-title'
    lastOpened = id
    void navigate(`/app/assignments/${id}`)
  },
})
