import type { ReactNode } from 'react'
import { linkTo } from '../lib/router'
import { useWorkspace } from '../lib/workspace'
import { Icon, Logo } from './ui'
import type { IconName } from './ui'

const PLACES: { to: string; label: string; icon: IconName }[] = [
  { to: '/app', label: 'Dashboard', icon: 'grid' },
  { to: '/app/assignments', label: 'Assignments', icon: 'file' },
  { to: '/app/notes', label: 'Notes', icon: 'pen' },
  { to: '/app/connections', label: 'Connections', icon: 'link' },
]

/** The ballpoint side rail, which becomes a bottom bar on phones. */
export function Shell({ path, children }: { path: string; children: ReactNode }) {
  const { account, syncing, sync } = useWorkspace()
  const active = PLACES.findLast(place => path === place.to || path.startsWith(`${place.to}/`))?.to
  const name = account.profile_name || 'Google account'
  return (
    <div className="desk">
      <a className="skip" href="#sheet">Skip to content</a>
      <header className="rail">
        <a className="logo-link" {...linkTo('/app')} aria-label="ScholarFlow dashboard"><Logo /></a>
        <nav aria-label="Workspace">
          {PLACES.map(place => (
            <a key={place.to} {...linkTo(place.to)} aria-current={place.to === active ? 'page' : undefined}><Icon name={place.icon} size={20} />{place.label}</a>
          ))}
          <button type="button" disabled={syncing} aria-busy={syncing || undefined} title="Sync Classroom" onClick={() => void sync()}>
            {syncing ? <span className="spinner" aria-hidden="true" /> : <Icon name="sync" size={20} />}{syncing ? 'Syncing' : <span>Sync<span className="sr-only"> Classroom</span></span>}
          </button>
        </nav>
        <a className="account" {...linkTo('/app/connections')} title={`Signed in as ${name}`}><span aria-hidden="true">{name[0].toUpperCase()}</span><b>{name}</b></a>
      </header>
      <main id="sheet" className="desk-page" tabIndex={-1}>{children}</main>
    </div>
  )
}
