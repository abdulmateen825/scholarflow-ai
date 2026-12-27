import { useEffect, useState } from 'react'
import { motion } from 'motion/react'
import { Button, Icon, Logo } from '../components/ui'
import { api, messageOf } from '../lib/api'
import { beginGoogleSignIn, PERMISSIONS } from '../lib/google'
import { linkTo, navigate } from '../lib/router'
import type { Account } from '../lib/types'

function GoogleMark() {
  return (
    <svg className="google-mark" viewBox="0 0 48 48" width="20" height="20" aria-hidden="true">
      <path fill="#4285F4" d="M43.6 24.5c0-1.4-.1-2.8-.4-4.1H24v7.8h11a9.4 9.4 0 0 1-4.1 6.2v5.1h6.6c3.9-3.6 6.1-8.8 6.1-15Z" />
      <path fill="#34A853" d="M24 44c5.5 0 10.1-1.8 13.5-4.9l-6.6-5.1c-1.8 1.2-4.1 2-6.9 2-5.3 0-9.8-3.6-11.4-8.4H5.8v5.3A20 20 0 0 0 24 44Z" />
      <path fill="#FBBC05" d="M12.6 27.6a12 12 0 0 1 0-7.2v-5.3H5.8a20 20 0 0 0 0 17.8l6.8-5.3Z" />
      <path fill="#EA4335" d="M24 12c3 0 5.7 1 7.8 3.1l5.9-5.9A19.7 19.7 0 0 0 24 4 20 20 0 0 0 5.8 15.1l6.8 5.3C14.2 15.6 18.7 12 24 12Z" />
    </svg>
  )
}

export function Login() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    api<Account>('/auth/google/status')
      .then(status => { if (status.connected) void navigate('/app', { replace: true }) })
      .catch(failure => setError(messageOf(failure)))
  }, [])
  const start = async () => {
    setBusy(true)
    setError('')
    try { await beginGoogleSignIn() } catch (failure) { setError(messageOf(failure)); setBusy(false) }
  }
  return (
    <div className="public">
      <header className="public-top"><a className="logo-link" {...linkTo('/')} aria-label="ScholarFlow home"><Logo /></a></header>
      <main className="login">
        <section>
          <h1>Sign in with your school Google account</h1>
          <p>ScholarFlow uses it to import coursework, save files to your Drive and hand in work you approve.</p>
          <Button className="btn-google" busy={busy} onClick={() => void start()}>{!busy && <GoogleMark />}Continue with Google</Button>
          {error && <p className="form-error" role="alert"><Icon name="alert" />{error}</p>}
        </section>
        <section className="login-list" aria-labelledby="ask-title">
          <h2 id="ask-title">What Google will ask you to allow</h2>
          <ul className="checks">
            {PERMISSIONS.map((permission, index) => (
              <motion.li key={permission.scope} className="is-on" initial={{ opacity: 0, x: 16 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.12 + index * 0.07, duration: 0.35 }}>
                <Icon name="check" /><span><b>{permission.name}</b><small>{permission.why}</small></span>
              </motion.li>
            ))}
          </ul>
        </section>
      </main>
    </div>
  )
}
