import { createContext, useContext } from 'react'
import type { Account, Assignment } from './types'

export type Workspace = {
  account: Account
  assignments: Assignment[]
  loading: boolean
  loadError: string
  syncing: boolean
  refresh: () => Promise<void>
  sync: () => Promise<void>
  put: (assignment: Assignment) => void
  drop: (id: string) => void
}

export const WorkspaceContext = createContext<Workspace | null>(null)

export function useWorkspace(): Workspace {
  const value = useContext(WorkspaceContext)
  if (!value) throw new Error('useWorkspace must be used inside WorkspaceProvider')
  return value
}
