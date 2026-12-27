import { useSyncExternalStore } from 'react'

function subscribe(listener: () => void) {
  const timer = window.setInterval(listener, 60_000)
  document.addEventListener('visibilitychange', listener)
  return () => { window.clearInterval(timer); document.removeEventListener('visibilitychange', listener) }
}

/** Redraws a page that shows days left when the date changes while it is open. */
export const useToday = () => useSyncExternalStore(subscribe, () => new Date().toDateString())
