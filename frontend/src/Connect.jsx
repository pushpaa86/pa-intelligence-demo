import { useEffect, useState } from 'react'
import Database from './Database.jsx'

const when = (s) => new Date(s).toLocaleString('en-GB', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' })
const post = (body = {}) => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
const BACK = {
  cancelled: 'You stopped the sign-in, so nothing was connected.',
  expired: 'The sign-in took too long or was opened in another browser. Please press Connect again.',
  permission: 'One of the boxes was left unticked, so we cannot read the figures. Please connect again and allow every item.',
  failed: 'The sign-in did not work. Please try again in a few minutes.',
}
const ICON = {
  instagram: <><rect x="4" y="7" width="16" height="12" rx="3" /><circle cx="12" cy="13" r="3" /><path d="M9 7l1-2h4l1 2" /></>,
  youtube: <><rect x="3" y="5" width="18" height="14" rx="4" /><path d="M10.5 9.5v5l4-2.5z" /></>,
  reviews: <path d="M12 4l2.4 5 5.6.7-4.1 3.8 1.1 5.5-5-2.8-5 2.8 1.1-5.5L4 9.7 9.600 9z" />,
  website: <><circle cx="12" cy="12" r="8" /><path d="M4 12h16M12 4c3 3 3 13 0 16M12 4c-3 3-3 13 0 16" /></>,
  database: <><ellipse cx="12" cy="6" rx="7" ry="2.5" /><path d="M5 6v12c0 1.4 3 2.5 7 2.5s7-1.1 7-2.5V6M5 12c0 1.4 3 2.5 7 2.5s7-1.1 7-2.5" /></>,
  shop: <><path d="M5 8h14l-1 12H6z" /><path d="M9 10V7a3 3 0 016 0v3" /></>,
}
const Icon = ({ name }) => <svg className="link-icon" viewBox="0 0 24 24" aria-hidden="true">{ICON[name]}</svg>

// What came back in the address after signing in with Google or Instagram. Read once, then removed.
export function cameBack() {
  const q = new URLSearchParams(window.location.search)
  if (!q.has('connect')) return null
  window.history.replaceState(null, '', `${window.location.pathname}${window.location.hash}`)
  return { word: q.get('connect'), key: q.get('with') }
}

function Row({ x, demo, off, busy, canChange, onConnect, onRead, onPlace, onSeen, onForget, onSetUp, children }) {
  const [sure, setSure] = useState(false)
  const c = x.connection
  const good = c && !c.problem && c.last
  const ask = `${x.name}${x.floor ? ` for ${x.floor}` : ''}`
  return (
    <section className="panel link" aria-label={x.name}>
      <Icon name={x.key} />
      <div className="link-text">
        <h2>{x.name} {c && <span className={`badge ${good ? 'high' : c.problem ? 'low' : 'medium'}`}>{good ? 'Connected' : c.problem ? 'Needs you' : 'Not read yet'}</span>}</h2>
        {!c && <><p>{x.reads}.</p><p className="mode">You need: {x.needs}</p></>}
        {c && <>
          <p>{c.account && <strong>{c.account}. </strong>}{c.problem ? <span className="bad">{c.problem}</span> : c.said}</p>
          {c.alert && <p className="link-alert"><strong>{c.alert}</strong> {canChange && <button className="plain" disabled={off} onClick={() => onSeen(x)}>Done</button>}</p>}
          {c.places.length > 0 && <label className="link-place">Read{' '}
            <select value={c.place ?? ''} disabled={off || !canChange} onChange={(e) => onPlace(x, e.target.value)}>
              <option value="" disabled>Please choose</option>{c.places.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select></label>}
          <p className="mode">{c.last ? `Last read on ${when(c.last)}. ` : ''}Read again every {x.hours === 1 ? 'hour' : `${x.hours} hours`} while the app is open.</p>
        </>}
        {!x.room && <p className="mode">Please choose a business at the top first.</p>}
        {x.room && !demo && !x.ready && !c && x.key !== 'database' && <p className="mode">Not switched on yet. The app must first be registered with {x.key === 'instagram' ? 'Meta' : 'Google'}. The steps are in docs/CONNECT.md.</p>}
        {x.room && x.ready && x.replaces && <p className="mode">This will replace the {x.name} file you added before.</p>}
        {sure && <div className="choice"><p>Disconnect {ask}? {x.kind === 'weekly' ? `Your team's figures stay.${x.key === 'website' ? ' Visits kept beside them are deleted.' : ''}` : `The ${x.kind} it brought will be deleted.`}</p>
          <div className="databar-buttons"><button className="primary" disabled={off} onClick={() => { setSure(false); onForget(x) }}>Yes, disconnect</button><button onClick={() => setSure(false)}>Keep it</button></div></div>}
        {children}
      </div>
      {canChange && <div className="link-buttons">
        {(!c || c.problem?.includes('connect again')) && <button className="primary" aria-label={`Connect ${ask}`} disabled={off || demo || !x.ready || !x.room || !x.allowed} onClick={() => onConnect(x)}>{busy === x.key ? 'Opening…' : 'Connect'}</button>}
        {c && <button disabled={off || !x.ready} aria-label={`Read ${ask} now`} onClick={() => onRead(x)}>{busy === x.key ? 'Reading…' : 'Read now'}</button>}
        {c && x.key === 'database' && <button disabled={off} onClick={() => onSetUp(x)}>Change</button>}
        {c && !sure && <button className="plain" disabled={off} aria-label={`Disconnect ${ask}`} onClick={() => setSure(true)}>Disconnect</button>}
      </div>}
    </section>
  )
}

// Every account a business can connect, so nobody has to send files.
export default function Connect({ callIn, room, running, canChange, back, onBack, onChange, onPage }) {
  const [d, setD] = useState(null)
  const [busy, setBusy] = useState(null)
  const [error, setError] = useState(null)
  const [said, setSaid] = useState(null)
  const [db, setDb] = useState(null) // the database form: null, or { found } once signed in
  const look = () => callIn(room, '/connect').then((x) => { setD(x); return x })

  async function change(x, job) {
    setBusy(x.key)
    setError(null)
    setSaid(null)
    try { await job() } catch (e) { setError(`${x.name}: ${e.message}`) } finally {
      await look().catch((e) => setError(e.message))
      setBusy(null)
    }
  }
  const read = (x) => change(x, async () => { await callIn(x.room, `/connect/${x.key}/refresh`, post()); setSaid(`${x.name} is connected and up to date.`); onChange(x.room) })

  useEffect(() => { setDb(null) }, [room])
  useEffect(() => { // back from Google or Instagram: say how it went, and read straight away
    let here = true
    look().then((x) => {
      if (!here || !back) return
      onBack()
      const it = x.connections.find((k) => k.key === back.key)
      if (back.word !== 'ok') setError(BACK[back.word] ?? BACK.failed)
      else if (it?.connection) read(it)
    }).catch((e) => here && setError(e.message))
    return () => { here = false }
  }, [room]) // eslint-disable-line react-hooks/exhaustive-deps

  if (!d) return error ? <p className="error" role="alert">{error}</p> : null
  const off = running || Boolean(busy)
  const act = {
    onSetUp: (x) => change(x, async () => setDb({ found: await callIn(x.room, '/connect/database/tables', post()) })),
    onConnect: (x) => x.key === 'database' ? setDb({ found: null }) : change(x, async () => { window.location.assign((await callIn(x.room, `/connect/${x.key}/start`, post({ address: window.location.origin }))).go); await new Promise((r) => setTimeout(r, 5000)) }),
    onRead: read,
    onPlace: (x, place) => change(x, async () => { await callIn(x.room, `/connect/${x.key}/place`, post({ place })); onChange(x.room) }),
    onSeen: (x) => change(x, () => callIn(x.room, `/connect/${x.key}/seen`, post())),
    onForget: (x) => change(x, async () => { setSaid((await callIn(x.room, `/connect/${x.key}`, { method: 'DELETE' })).said); onChange(x.room) }),
  }
  const part = (title, keys, extra) => (
    <><h2 className="link-title">{title}</h2>{d.connections.filter((x) => keys.includes(x.key)).map((x) => <Row key={`${x.key}${x.room}`} {...{ x, off, busy, canChange, demo: d.demo }} {...act}>{x.key === 'database' && db && canChange && <Database key={db.found ? 'pick' : 'login'} call={callIn} room={x.room} found={db.found} onFound={(found) => { setDb({ found }); look() }} onClose={() => setDb(null)} onDone={() => { setDb(null); setSaid(`${x.name} is connected and up to date.`); onChange(x.room); look() }} />}</Row>)}{extra}</>
  )
  const s = d.shop
  return (
    <>
      <h1>Connect your business</h1>
      <p className="sub">Press Connect and sign in once. The team then reads your figures by itself, so you do not need to send files.</p>
      {d.demo && <p className="empty">This is how it looks. Connecting is switched off in the demo.</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {said && <p className="link-said" role="status"><strong>{said}</strong></p>}
      {part('Social media', ['instagram', 'youtube'])}
      {part('Customers and website', ['reviews', 'website'], s && (
        <section className="panel link" aria-label="Shopify shop"><Icon name="shop" />
          <div className="link-text"><h2>Shopify shop {s.on && <span className={`badge ${s.problem ? 'low' : 'high'}`}>{s.problem ? 'Needs you' : 'Connected'}</span>}</h2>
            <p>{s.on ? s.problem ?? s.said : 'Weekly visits, baskets, checkouts and orders by country.'}</p>
            {!s.on && <p className="mode">Not switched on yet. The shop&apos;s keys are needed first. The steps are in docs/SHOPIFY.md.</p>}</div>
          {s.on && <div className="link-buttons"><button onClick={() => onPage('data')}>Open</button></div>}
        </section>))}
      {part('Sales and daily work', ['database'])}
      <p className="mode link-next">Planned next: Square tills, Google Sheets, Xero and QuickBooks. For anything else, add a file.</p>
      <section className="panel link-safe"><h2>Your accounts stay yours</h2>
        <ul><li>For Google and Instagram, you sign in on their own page. We never see that password.</li><li>A database login is kept locked. Ask for one that can only read.</li><li>We only read. We never post, reply or change anything.</li><li>You can disconnect at any time.</li></ul>
        <p>No online account? <button className="plain" onClick={() => onPage('data')}>Add a file instead</button></p>
      </section>
    </>
  )
}
