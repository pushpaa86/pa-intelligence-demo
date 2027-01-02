import { useEffect, useState } from 'react'
import App from './App.jsx'
import Logo from './Logo.jsx'

async function ask(path, body) {
  const res = await fetch(`/api/auth/${path}`, body && { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  const out = await res.json().catch(() => null)
  if (!res.ok || !out) throw new Error(typeof out?.detail === 'string' ? out.detail : 'Please fill in every box.')
  return out
}

const FORMS = {
  setup: { title: 'Set up your office', text: 'Make the first owner. The setup code is in the server log.', button: 'Create the owner', path: 'setup',
    boxes: [['code', 'Setup code', 'text', 'off'], ['name', 'Your name', 'text', 'name'], ['email', 'Email', 'email', 'username'], ['password', 'Password (10 characters or more)', 'password', 'new-password']] },
  signIn: { title: 'Sign in', text: 'Use the email and password for this office.', button: 'Sign in', path: 'sign-in',
    boxes: [['email', 'Email', 'email', 'username'], ['password', 'Password', 'password', 'current-password']] },
  change: { title: 'Choose your own password', text: 'The first password was only to let you in.', button: 'Save my password', path: 'password',
    boxes: [['now', 'The password you were given', 'password', 'current-password'], ['new', 'New password (10 characters or more)', 'password', 'new-password']] },
}

function Form({ kind, onDone }) {
  const f = FORMS[kind]
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  async function send(e) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await ask(f.path, Object.fromEntries(new FormData(e.target)))
      onDone()
    } catch (x) {
      setError(x.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <main className="gate">
      <Logo className="gate-logo" />
      <form onSubmit={send}>
        <h2>{f.title}</h2>
        <p>{f.text}</p>
        {f.boxes.map(([name, label, type, fill]) => (
          <label key={name}>{label}<input name={name} type={type} autoComplete={fill} required /></label>
        ))}
        {error && <p className="error" role="alert">{error}</p>}
        <button className="primary" disabled={busy}>{busy ? 'Please wait…' : f.button}</button>
      </form>
    </main>
  )
}

// Shows the office, or the sign-in page when signing in is switched on.
export default function Gate() {
  const [me, setMe] = useState(null)
  const look = () => ask('me').then(setMe).catch(() => setMe({ required: false }))
  useEffect(() => {
    look()
    window.addEventListener('signed-out', look)
    return () => window.removeEventListener('signed-out', look)
  }, [])
  if (!me) return null
  if (!me.required) return <App />
  if (me.setup) return <Form key="setup" kind="setup" onDone={look} />
  if (!me.person) return <Form key="signIn" kind="signIn" onDone={look} />
  if (me.person.must_change) return <Form key="change" kind="change" onDone={look} />
  return <App key={me.person.id} person={me.person} onSignOut={() => ask('sign-out', {}).then(look)} />
}
