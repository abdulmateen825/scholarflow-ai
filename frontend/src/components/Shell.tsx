import type { ReactNode } from 'react'
import { motion } from 'motion/react'
import { linkTo } from '../lib/router'
import { useWorkspace } from '../lib/workspace'
import { Button, Logo } from './ui'

const TABS = [
  { to: '/app', label: 'Overview' },
  { to: '/app/assignments', label: 'Assignments' },
  { to: '/app/notes', label: 'Notes' },
  { to: '/app/connections', label: 'Connections' },
]

export function Shell({ path, children }: { path: string; children: ReactNode }) {
  const { account, syncing, sync } = useWorkspace()
  const active = TABS.findLast(tab => path === tab.to || path.startsWith(`${tab.to}/`))?.to
  const name = account.profile_name || 'Google account'
  return (
    <div className="desk">
      <a className="skip" href="#sheet">Skip to content</a>
      <header className="desk-top">
        <a className="logo-link" {...linkTo('/app')} aria-label="ScholarFlow overview"><Logo /></a>
        <div className="desk-tools">
          <Button tone="quiet" icon="sync" busy={syncing} aria-label="Sync Classroom" onClick={() => void sync()}>
            {syncing ? 'Syncing' : <span>Sync<span className="long"> Classroom</span></span>}
          </Button>
          <a className="account" {...linkTo('/app/connections')} title={`Signed in as ${name}`}>
            <span aria-hidden="true">{name[0].toUpperCase()}</span>
            <b>{name}</b>
          </a>
        </div>
      </header>
      <nav className="tabs" aria-label="Workspace">
        {TABS.map(tab => (
          <a key={tab.to} {...linkTo(tab.to)} aria-current={active === tab.to ? 'page' : undefined}>
            {active === tab.to && <motion.span className="tab-paper" layoutId="tab" transition={{ type: 'spring', stiffness: 480, damping: 40 }} />}
            <span>{tab.label}</span>
          </a>
        ))}
      </nav>
      <main id="sheet" className="sheet" tabIndex={-1}>{children}</main>
    </div>
  )
}
