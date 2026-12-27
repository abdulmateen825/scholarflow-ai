import { useState } from 'react'
import { Button, Logo } from '../components/ui'
import { linkTo, navigate } from '../lib/router'

export function NotFound({ inside = false }: { inside?: boolean }) {
  const home = inside ? '/app' : '/'
  const body = (
    <div className="empty">
      <h1>This page does not exist</h1>
      <p>The address may be mistyped, or the page may have moved.</p>
      <Button tone="primary" onClick={() => void navigate(home)}>{inside ? 'Go to dashboard' : 'Go to the home page'}</Button>
    </div>
  )
  if (inside) return body
  return <div className="public"><header className="public-top"><a className="logo-link" {...linkTo('/')} aria-label="ScholarFlow home"><Logo /></a></header><main className="public-center">{body}</main></div>
}

export function Unreachable({ message, onRetry }: { message: string; onRetry: () => Promise<unknown> }) {
  const [busy, setBusy] = useState(false)
  return (
    <div className="public">
      <header className="public-top"><a className="logo-link" {...linkTo('/')} aria-label="ScholarFlow home"><Logo /></a></header>
      <main className="public-center"><div className="empty">
        <h1>Your workspace did not open</h1>
        <p>{message}</p>
        <Button tone="primary" busy={busy} onClick={() => { setBusy(true); void onRetry().finally(() => setBusy(false)) }}>Try again</Button>
      </div></main>
    </div>
  )
}
