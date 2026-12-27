import { useSyncExternalStore } from 'react'

function createStore<T>(initial: T) {
  let value = initial
  const listeners = new Set<() => void>()
  return {
    get: () => value,
    set: (next: T) => { value = next; listeners.forEach(listener => listener()) },
    subscribe: (listener: () => void) => { listeners.add(listener); return () => void listeners.delete(listener) },
  }
}

export type Toast = { id: number; tone: 'done' | 'error'; text: string }
const toasts = createStore<Toast[]>([])
let nextId = 1

export const dismissToast = (id: number) => toasts.set(toasts.get().filter(toast => toast.id !== id))

function push(tone: Toast['tone'], text: string) {
  const id = nextId++
  toasts.set([...toasts.get().filter(toast => toast.text !== text), { id, tone, text }].slice(-3))
  window.setTimeout(() => dismissToast(id), tone === 'done' ? 5000 : 12_000)
}

export const notify = {
  done: (text: string) => push('done', text),
  error: (text: string) => push('error', text),
}
export const useToasts = () => useSyncExternalStore(toasts.subscribe, toasts.get)

export type Question = { title: string; body: string; action: string; cancel?: string; danger?: boolean }
type Pending = Question & { answer: (yes: boolean) => void }
const question = createStore<Pending | null>(null)

export const ask = (next: Question) =>
  new Promise<boolean>(resolve => {
    question.get()?.answer(false)
    question.set({ ...next, answer: yes => { question.set(null); resolve(yes) } })
  })
export const useQuestion = () => useSyncExternalStore(question.subscribe, question.get)
