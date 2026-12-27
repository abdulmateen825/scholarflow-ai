import { useEffect, useState } from 'react'
import { Button, Chip } from '../components/ui'
import { api, messageOf } from '../lib/api'
import { ask, notify } from '../lib/feedback'
import { beginGoogleSignIn, PERMISSIONS } from '../lib/google'
import { navigate } from '../lib/router'
import { useWorkspace } from '../lib/workspace'

type Services = {
  integrations: { name: string; available: boolean }[]
  groq: { configured: boolean }
  humanizer: { configured: boolean }
  tavily: { configured: boolean }
}

function describe(services: Services) {
  const reach = (name: string) => services.integrations.some(item => item.name === name && item.available)
  return [
    { name: 'Drafting', on: services.groq.configured, yes: 'Reads briefs and writes first drafts.', no: 'Add a Groq or Gemini key on the server to draft with AI. You can still write drafts yourself.' },
    { name: 'Polishing', on: services.humanizer.configured, yes: 'Improves the wording of a draft inside the editor.', no: 'Polishing is turned off on this server.' },
    { name: 'Academic search', on: true, yes: services.tavily.configured ? 'Finds academic papers and web pages to cite.' : 'Finds academic papers to cite. Add a Tavily key on the server to include web pages.', no: '' },
    { name: 'Classroom import', on: true, yes: reach('Google Classroom') ? 'Imports coursework and due dates.' : 'Imports coursework through the standard Classroom connection.', no: '' },
    { name: 'Drive file search', on: reach('Google Drive'), yes: 'Finds and attaches files from your Drive.', no: 'Drive search is not answering for this account. Upload files from your computer instead.' },
  ]
}

export function Connections() {
  const { account, sync, syncing } = useWorkspace()
  const [services, setServices] = useState<Services | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const load = () => api<Services>('/integrations/', undefined, 60_000).then(value => { setServices(value); setError('') }).catch(failure => setError(messageOf(failure)))
  useEffect(() => { void load() }, [])

  const reconnect = async () => {
    setBusy(true)
    try { await beginGoogleSignIn() } catch (failure) { notify.error(messageOf(failure)); setBusy(false) }
  }
  const disconnect = async () => {
    if (!(await ask({ title: 'Disconnect Google?', body: 'You will be signed out. Your assignments and drafts stay on this server.', action: 'Disconnect', danger: true }))) return
    try {
      await api('/auth/google/disconnect', { method: 'POST' })
      void navigate('/login')
    } catch (failure) {
      notify.error(messageOf(failure))
    }
  }
  const scopes = new Set(account.scopes ?? [])

  return (
    <>
      <div className="page-head"><div>
        <h1>Connections</h1>
        <p>What ScholarFlow can reach, and what each part is used for.</p>
      </div></div>
      <div className="connections">
        <section className="card" aria-labelledby="google-title">
          <h2 id="google-title">Google account</h2>
          <p>Signed in as <b>{account.profile_name || 'your Google account'}</b>.</p>
          {account.auth_mode === 'env_token'
            ? <p>This server signs in with a fixed access token, so permissions cannot be listed here.</p>
            : (
              <ul className="checks">
                {PERMISSIONS.map(permission => {
                  const granted = scopes.has(permission.scope)
                  return <li key={permission.scope}><span><b>{permission.name}</b><small>{granted ? permission.why : 'Reconnect to allow it.'}</small></span><Chip tone={granted ? 'success' : 'warning'} icon={granted ? 'check' : 'alert'}>{granted ? 'Allowed' : 'Not allowed'}</Chip></li>
                })}
              </ul>
            )}
          <div className="actions">
            <Button icon="sync" busy={syncing} onClick={() => void sync()}>Sync Classroom</Button>
            <Button busy={busy} onClick={() => void reconnect()}>Reconnect</Button>
            <Button tone="quiet" onClick={() => void disconnect()}>Disconnect</Button>
          </div>
        </section>
        <section className="card" aria-labelledby="services-title">
          <h2 id="services-title">Services</h2>
          {error ? <><p>{error}</p><Button className="mt" onClick={() => void load()}>Try again</Button></>
            : !services ? <div className="loading" role="status">Checking each service</div>
            : <ul className="checks">{describe(services).map(item => <li key={item.name}><span><b>{item.name}</b><small>{item.on ? item.yes : item.no}</small></span><Chip tone={item.on ? 'success' : 'neutral'} icon={item.on ? 'check' : 'close'}>{item.on ? 'On' : 'Off'}</Chip></li>)}</ul>}
        </section>
      </div>
    </>
  )
}
