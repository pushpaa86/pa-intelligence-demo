import { useEffect, useRef, useState } from 'react'
import { readFile } from './DataBar.jsx'

const n = (v) => v.toLocaleString('en-GB')
const day = (d) => new Date(`${d}T12:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
const post = (body = {}) => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
const PICK = ['slipping', 'stopped', 'once'] // the groups worth writing to

// Who buys again, who is slipping away and what sells together, from one file of orders.
export default function Customers({ call, room, demo, running, canChange }) {
  const [d, setD] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const file = useRef(null)
  useEffect(() => { let here = true; call('/customers').then((x) => here && setD(x)).catch((e) => here && setError(e.message)); return () => { here = false } }, []) // eslint-disable-line react-hooks/exhaustive-deps
  async function change(job) {
    setBusy(true)
    setError(null)
    try { setD(await job()) } catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  function pick(e) {
    const f = e.target.files[0]
    e.target.value = ''
    if (!f) return
    if (f.size > 10_000_000) { setError('The file is too large. Please keep it under 10 MB, or choose a shorter period.'); return }
    change(async () => call('/customers/upload', post({ name: f.name.replace(/\.(csv|xlsx)$/i, ''), ...(await readFile(f)) })))
  }
  async function list(g) {
    setError(null)
    try {
      const res = await fetch(`/api/customers/list/${g.key}`, { headers: { 'X-Room': room } })
      if (!res.ok) throw new Error('The list could not be made. Please try again.')
      const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(await res.blob()), download: `${g.key}-customers.csv` })
      a.click()
      setTimeout(() => URL.revokeObjectURL(a.href), 1000)
    } catch (e) { setError(e.message) }
  }
  const off = busy || running
  const r = d?.study
  const most = r?.groups.length ? Math.max(...r.groups.map((g) => g.customers)) : 1
  return (
    <>
      <h1>Customers</h1>
      <p className="sub">Who buys again, who is slipping away, and which products sell together.</p>
      {!demo && canChange && d && <div className="databar"><div className="databar-row">
        <p>{r ? <><strong>{r.name}</strong><span> {n(r.orders)} orders, {day(r.from)} to {day(r.to)}</span></> : 'Add a file of orders. It needs an order number, a date, and a customer or a product.'}</p>
        <div className="databar-buttons">
          {d.example && <button disabled={off} onClick={() => change(() => call('/customers/sample', post()))}>Try an example</button>}
          <input ref={file} type="file" accept=".csv,.xlsx,text/csv" hidden onChange={pick} aria-label="Orders file" />
          <button className="primary" disabled={off} onClick={() => file.current.click()}>{busy ? 'Working…' : r ? 'Add a newer file' : 'Choose a file'}</button>
          {r && <button className="plain" disabled={off} onClick={() => change(() => call('/customers', { method: 'DELETE' }))}>Delete this</button>}
        </div></div>
        <p className="mode">In Shopify: Orders, Export. Names and emails are turned into codes, and the file is not kept. Only order numbers and group totals are saved.</p></div>}
      {demo && r && <p className="mode">{r.name}, {n(r.orders)} orders.</p>}
      {demo && d && !r && <p className="empty">The customer example is on the Online gift shop. Please choose it at the top.</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {r && <>
        <section className="panel whole" aria-label="What to do">
          <p className="mode">Pushpanjali, Senior Data Analyst</p>
          <h2>{r.headline}</h2>
          {r.repeat != null && <p>Counted from the {n(r.settled)} customers who have had time to return.</p>}
          <p className="whole-next"><strong>Next step:</strong> {r.action}</p>
          {r.ready && <p className="mode">Only write to people who agreed to hear from you.</p>}
        </section>
        {r.groups.length > 0 && <section className="panel social-part"><h2>Your customer groups</h2>
          <p>{r.gaps >= 20 ? `3 in 4 repeat orders come within ${r.late} days, so after ${r.late} days a customer counts as late.` : `There are too few repeat orders to learn your rhythm, so we use ${r.late} days for now.`}</p>
          <div className="scroll"><table className="groups"><thead><tr><th scope="col">Group</th><th scope="col">Customers</th>{r.money && <th scope="col">Share of sales</th>}<th scope="col">Bought again last time</th><th scope="col" aria-label="List" /></tr></thead>
            <tbody>{r.groups.map((g) => <tr key={g.key}><th scope="row">{g.name}<span className="mode">{g.what}</span></th>
              <td><strong>{n(g.customers)}</strong><i className="group-bar" style={{ width: `${Math.max(2, (g.customers / most) * 100)}%` }} /></td>
              {r.money && <td>{g.money_share}%</td>}
              <td>{g.again ? `${g.again.share}% of ${n(g.again.of)}` : 'Too few to say'}</td>
              <td>{PICK.includes(g.key) && <button onClick={() => list(g)} aria-label={`Get the list: ${g.name}`}>Get list</button>}</td></tr>)}</tbody></table></div>
          <p className="mode">"Bought again last time" looks at who was in each group {r.late} days before the end of the file, and counts who ordered in the days since. Nobody wrote to them because of this report. The list gives each customer's last order number, split into Write and Wait, so you can see whether writing works.</p>
        </section>}
        {r.pairs && <section className="panel social-part"><h2>Sold together</h2>
          {r.pairs.pairs.length ? <><ul className="pairs">{r.pairs.pairs.map((p) => <li key={p.a + p.b}><strong>{p.a}</strong> and <strong>{p.b}</strong><p>{p.share}% of orders with {p.a} also had {p.b}. In all orders, {p.usual}% had it. Together in {n(p.orders)} orders, {p.times} times what luck gives.</p></li>)}</ul>
            <p className="mode">{n(r.pairs.found)} {r.pairs.found === 1 ? 'pair' : 'pairs'} passed the test out of {n(r.pairs.tried)} tried. Show them side by side or try them as a set, then see if sales rise.</p></>
            : <p>No two products are bought together more often than luck would give.</p>}
          {r.pairs.bulk > 0 && <p className="mode">{n(r.pairs.bulk)} very large orders (more than 40 products) were left out here.</p>}
        </section>}
        {(r.unknown > 0 || r.notes.length > 0) && <p className="mode">{r.unknown > 0 && `${n(r.unknown)} orders had no customer, so they are not in the groups. `}{r.notes.join(' ')}</p>}
      </>}
    </>
  )
}
