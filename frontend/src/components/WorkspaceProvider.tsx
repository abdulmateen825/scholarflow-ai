import { useCallback, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { api, messageOf } from '../lib/api'
import { notify } from '../lib/feedback'
import type { Account, Assignment } from '../lib/types'
import { WorkspaceContext } from '../lib/workspace'

export function WorkspaceProvider({ account, children }: { account: Account; children: ReactNode }) {
  const [assignments, setAssignments] = useState<Assignment[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [syncing, setSyncing] = useState(false)

  const refresh = useCallback(
    () => api<Assignment[]>('/assignments/')
      .then(items => { setAssignments(items); setLoadError('') })
      .catch(error => setLoadError(messageOf(error)))
      .finally(() => setLoading(false)),
    [],
  )
  useEffect(() => { void refresh() }, [refresh])

  const sync = useCallback(async () => {
    setSyncing(true)
    try {
      const { imported, updated } = await api<{ imported: number; updated: number }>('/classroom/sync', { method: 'POST' }, 120_000)
      await refresh()
      notify.done(imported || updated
        ? `Classroom synced. ${imported} new, ${updated} updated.`
        : 'Classroom synced. There is no coursework to import.')
    } catch (error) {
      notify.error(messageOf(error))
    } finally {
      setSyncing(false)
    }
  }, [refresh])

  const put = useCallback((next: Assignment) => setAssignments(items =>
    items.some(item => item.id === next.id) ? items.map(item => (item.id === next.id ? next : item)) : [next, ...items]), [])
  const drop = useCallback((id: string) => setAssignments(items => items.filter(item => item.id !== id)), [])

  const value = useMemo(
    () => ({ account, assignments, loading, loadError, syncing, refresh, sync, put, drop }),
    [account, assignments, loading, loadError, syncing, refresh, sync, put, drop],
  )
  return <WorkspaceContext value={value}>{children}</WorkspaceContext>
}
