import { lazy, Suspense, useCallback, useEffect, useState } from 'react'
import { MotionConfig } from 'motion/react'
import { Shell } from './components/Shell'
import { FeedbackHost } from './components/ui'
import { WorkspaceProvider } from './components/WorkspaceProvider'
import { api, messageOf } from './lib/api'
import { notify } from './lib/feedback'
import { navigate, usePath } from './lib/router'
import type { Account } from './lib/types'
import { Assignments } from './pages/Assignments'
import { Connections } from './pages/Connections'
import { Landing } from './pages/Landing'
import { Login } from './pages/Login'
import { NewAssignment } from './pages/NewAssignment'
import { NotFound, Unreachable } from './pages/NotFound'
import { Notes } from './pages/Notes'
import { Overview } from './pages/Overview'

// The editor and charts load separately so the first page stays light.
const loadAssignmentPage = () => import('./pages/AssignmentPage')
const AssignmentPage = lazy(() => loadAssignmentPage().then(module => ({ default: module.AssignmentPage })))

function screenFor(path: string) {
  if (path === '/app') return <Overview />
  if (path === '/app/assignments') return <Assignments />
  if (path === '/app/assignments/new') return <NewAssignment />
  if (path === '/app/notes') return <Notes />
  if (path === '/app/connections') return <Connections />
  // Polishing is part of the draft now, so its old address opens the draft.
  const match = path.match(/^\/app\/assignments\/([\w-]+)(?:\/(draft|polish|hand-in))?$/)
  if (match) return <AssignmentPage key={match[1]} id={match[1]} step={match[2] === 'hand-in' ? 'hand-in' : match[2] ? 'draft' : 'brief'} />
  return null
}

function Private({ path }: { path: string }) {
  const [account, setAccount] = useState<Account | null>(null)
  const [error, setError] = useState('')
  const check = useCallback(
    () => api<Account>('/auth/google/status')
      .then(status => {
        setError('')
        if (status.connected) setAccount(status)
        else void navigate('/login', { replace: true })
      })
      .catch(failure => setError(messageOf(failure))),
    [],
  )
  useEffect(() => { void check(); void loadAssignmentPage() }, [check])

  if (error) return <Unreachable message={error} onRetry={check} />
  if (!account) return <div className="booting" role="status">Opening your workspace</div>
  return (
    <WorkspaceProvider account={account}>
      <Shell path={path}>
        <Suspense fallback={<div className="loading" role="status">Opening the assignment</div>}>{screenFor(path) ?? <NotFound inside />}</Suspense>
      </Shell>
    </WorkspaceProvider>
  )
}

function App() {
  const path = usePath().replace(/(.)\/$/, '$1')

  useEffect(() => {
    const result = new URLSearchParams(window.location.search).get('google')
    if (!result) return
    window.history.replaceState({}, '', window.location.pathname)
    if (result === 'connected') {
      notify.done('Google account connected.')
      void navigate('/app', { replace: true })
    } else {
      notify.error('Google sign-in did not finish. Try again.')
      void navigate('/login', { replace: true })
    }
  }, [])

  return (
    <MotionConfig reducedMotion="user">
      {path === '/' ? <Landing />
        : path === '/login' ? <Login />
        : path === '/app' || path.startsWith('/app/') ? <Private path={path} />
        : <NotFound />}
      <FeedbackHost />
    </MotionConfig>
  )
}

export default App
