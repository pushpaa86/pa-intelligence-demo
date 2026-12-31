import { useEffect, useState } from 'react'

const ROLE = { owner: 'Owner: everything, on every floor', editor: 'Editor: can upload and change figures', viewer: 'Viewer: can look and run the team' }

// Only an owner sees this: who may come in, and to which floors.
export default function People({ callIn, rooms, me }) {
  const [people, setPeople] = useState([])
  const [error, setError] = useState(null)
  const [role, setRole] = useState('viewer')
  const [sure, setSure] = useState(null)
  const send = (path, method, body) => callIn('', `/auth/people${path}`, { method, headers: { 'Content-Type': 'application/json' }, ...(body && { body: JSON.stringify(body) }) })
    .then((r) => { setPeople(r.people); setError(null); return true }).catch((e) => { setError(e.message); return false })
  useEffect(() => { send('', 'GET') }, []) // eslint-disable-line react-hooks/exhaustive-deps

  async function add(e) {
    e.preventDefault()
    const form = e.target, data = new FormData(form)
    const ok = await send('', 'POST', { name: data.get('name'), email: data.get('email'), password: data.get('password'), role, floors: data.getAll('floors') })
    if (ok) form.reset()
  }
  const flip = (p, key) => send(`/${p.id}`, 'POST', { role: p.role, floors: p.floors.includes(key) ? p.floors.filter((f) => f !== key) : [...p.floors, key] })
  return (
    <details className="people">
      <summary>People and access</summary>
      <ul>
        {people.map((p) => (
          <li key={p.id}>
            <div>
              <strong>{p.name}</strong> {p.email}{p.id === me.id && ' (you)'}{p.must_change && <span className="mode"> Has not signed in yet.</span>}
              {p.role !== 'owner' && <div className="floors-allowed">{rooms.map((r) => (
                <label key={r.key}><input type="checkbox" checked={p.floors.includes(r.key)} onChange={() => flip(p, r.key)} /> {r.name}</label>
              ))}</div>}
            </div>
            <div className="databar-buttons">
              <select aria-label={`Role of ${p.name}`} value={p.role} onChange={(e) => send(`/${p.id}`, 'POST', { role: e.target.value, floors: p.floors })}>
                {Object.keys(ROLE).map((r) => <option key={r} value={r}>{r[0].toUpperCase() + r.slice(1)}</option>)}
              </select>
              {p.id !== me.id && (sure === p.id
                ? <><button className="primary" onClick={() => { send(`/${p.id}`, 'DELETE'); setSure(null) }}>Yes, remove</button><button onClick={() => setSure(null)}>Cancel</button></>
                : <button onClick={() => setSure(p.id)}>Remove</button>)}
            </div>
          </li>
        ))}
      </ul>
      <form onSubmit={add}>
        <h3>Let someone in</h3>
        <label>Name<input name="name" required maxLength={80} autoComplete="off" /></label>
        <label>Email<input name="email" type="email" required autoComplete="off" /></label>
        <label>First password (they must change it)<input name="password" type="password" required minLength={10} autoComplete="new-password" /></label>
        <label>Role<select value={role} onChange={(e) => setRole(e.target.value)}>{Object.entries(ROLE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        {role !== 'owner' && <fieldset><legend>Floors</legend>{rooms.map((r) => <label key={r.key}><input type="checkbox" name="floors" value={r.key} /> {r.name}</label>)}</fieldset>}
        <p className="mode">The Research and Quality floors show work from every team, so give those only to people who may see all of it.</p>
        <button className="primary">Give access</button>
      </form>
      {error && <p className="error" role="alert">{error}</p>}
    </details>
  )
}
