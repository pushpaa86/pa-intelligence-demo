import { useState } from 'react'

const PORT = { postgres: 5432, mysql: 3306 }
const post = (body = {}) => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
const nice = (s) => s.replace(/_/g, ' ')

// Two steps: sign in to the database, then pick one table and the columns to follow.
export default function Database({ call, room, found, onFound, onDone, onClose }) {
  const [kind, setKind] = useState('postgres')
  const [port, setPort] = useState(PORT.postgres)
  const [table, setTable] = useState(found?.plan?.table ?? '')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const send = async (path, body) => {
    setBusy(true)
    setError(null)
    try { return await call(room, `/connect/database/${path}`, post(body)) } catch (e) { setError(e.message); return null } finally { setBusy(false) }
  }
  async function signIn(e) {
    e.preventDefault()
    const f = new FormData(e.target)
    const out = await send('login', { kind, host: f.get('host').trim(), port: Number(port), database: f.get('database').trim(), user: f.get('user').trim(), password: f.get('password') })
    if (out) onFound(out)
  }
  async function save(e) {
    e.preventDefault()
    const f = new FormData(e.target)
    const figures = t.numbers.map((c) => ({ column: c, how: f.get(`how ${c}`) })).filter((x) => x.how)
    if (await send('plan', { table, date: f.get('date'), item: f.get('item') || null, place: f.get('place') || null, figures, rows: f.get('rows') || null, replace: f.get('replace') === 'on' })) onDone()
  }
  const t = found?.tables.find((x) => x.id === table), old = found?.plan?.table === table ? found.plan : null
  const several = new Set(found?.tables.map((x) => x.schema)).size > 1
  const bottom = <>
    {error && <p className="error" role="alert">{error}</p>}
    <div className="databar-buttons"><button className="primary" disabled={busy || Boolean(found && !t)}>{busy ? 'Please wait…' : found ? 'Start reading' : 'Connect'}</button><button type="button" disabled={busy} onClick={onClose}>Close</button></div>
  </>
  if (!found) return (
    <form className="db-form" onSubmit={signIn} autoComplete="off">
      <h3>1. Sign in to the database</h3>
      <p className="mode">Use a read-only login made for this app. We keep it locked and delete it when you disconnect.</p>
      <label>Type<select value={kind} onChange={(e) => { setKind(e.target.value); setPort(PORT[e.target.value]) }}><option value="postgres">PostgreSQL</option><option value="mysql">MySQL or MariaDB</option></select></label>
      <label>Server address<input name="host" required maxLength={253} placeholder="db.example.com" /></label>
      <label>Port<input name="port" type="number" min="1" max="65535" required value={port} onChange={(e) => setPort(e.target.value)} /></label>
      <label>Database name<input name="database" required maxLength={120} /></label>
      <label>User name<input name="user" required maxLength={120} autoComplete="off" /></label>
      <label>Password<input name="password" type="password" maxLength={500} autoComplete="new-password" /></label>
      {bottom}
    </form>
  )
  const pick = (name, label, list, none) => <label>{label}<select name={name} defaultValue={old?.[name] ?? (none ? '' : list[0])}>{none && <option value="">{none}</option>}{list.map((c) => <option key={c} value={c}>{nice(c)}</option>)}</select></label>
  return (
    <form className="db-form" onSubmit={save}>
      <h3>2. Choose what to follow</h3>
      <p className="mode">We only read weekly totals, never single customers. Columns that look personal are not listed.</p>
      <label>Table<select value={table} onChange={(e) => setTable(e.target.value)} required><option value="" disabled>Please choose</option>{found.tables.map((x) => <option key={x.id} value={x.id}>{nice(several ? x.id : x.name)}</option>)}</select></label>
      {t && <div key={table} className="db-columns">
        {pick('date', 'Date', t.dates)}
        {pick('item', 'What is sold or done', t.words, 'Everything together')}
        {pick('place', 'Where', t.words, 'No place')}
        {t.numbers.length > 0 && <fieldset><legend>Figures</legend>{t.numbers.slice(0, 30).map((c) => <label key={c}>{nice(c)}
          <select name={`how ${c}`} aria-label={`Follow ${nice(c)}`} defaultValue={old?.figures.find((x) => x.column === c)?.how ?? ''}><option value="">Leave out</option><option value="sum">Total a week</option><option value="mean">Average a week</option></select></label>)}</fieldset>}
        <label>If each row is one order or booking, what should we call them?<input name="rows" maxLength={40} placeholder="Orders" defaultValue={old?.rows ?? ''} /></label>
        {found.replaces && <label className="db-check"><input type="checkbox" name="replace" /> Replace the figures here now ({found.replaces}). You can undo this in File history.</label>}
      </div>}
      {bottom}
    </form>
  )
}
