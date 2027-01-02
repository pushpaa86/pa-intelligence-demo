import { useEffect, useRef, useState } from 'react'
import { OtherBusiness, SECTORS } from './Business.jsx'
import { readFile } from './DataBar.jsx'

const KINDS = [...SECTORS, { key: 'auto', name: "I'm not sure", text: 'The team will work it out', example: 'shop' }]

// The first visit: two short steps, then the office.
export default function Start({ callIn, rooms, onGo }) {
  const [kind, setKind] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const title = useRef(null)
  const file = useRef(null)
  const room = (rooms.find((r) => r.key === 'practice') ?? rooms.find((r) => !['research', 'quality'].includes(r.key)))?.key
  useEffect(() => { if (kind) title.current?.focus() }, [kind])

  async function send(path, body) {
    setBusy(true)
    setError(null)
    try {
      await callIn(room, path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
      onGo(room, 'team')
    } catch (e) {
      setError(e.message)
      setBusy(false)
    }
  }
  async function pick(e) {
    const f = e.target.files[0]
    e.target.value = ''
    if (!f) return
    if (f.size > 10_000_000) { setError('The file is too large. Please keep it under 10 MB.'); return }
    send('/data/upload', { name: f.name.replace(/\.(csv|xlsx)$/i, ''), sector: kind.key, business: kind.business ?? '', ...(await readFile(f)) })
  }
  const choose = (k) => (k.key === 'social' ? onGo('social', 'data') : setKind(k))
  if (!kind) return (
    <section className="start">
      <p className="mode">Step 1 of 2</p>
      <h1>What kind of business is it?</h1>
      <p>This helps the team use the right words. You can change it later.</p>
      <div className="kinds">{KINDS.map((k) => <button key={k.name} onClick={() => choose(k)}><strong>{k.name}</strong>{k.text}</button>)}</div>
      <h2>Other</h2>
      <p>Not on the list? Type what your shop or business is.</p>
      <OtherBusiness onFound={(f) => choose({ key: f.sector, name: f.business, business: f.business })} />
    </section>
  )
  return (
    <section className="start">
      <p className="mode">Step 2 of 2</p>
      <h1 ref={title} tabIndex={-1}>Now give the team some numbers</h1>
      <p>You chose <strong>{kind.name}</strong>. <button className="plain" onClick={() => setKind(null)}>Change</button></p>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="two">
        {kind.example ? <div className="panel first"><h2>See an example first</h2><p>Best for a first look. Nothing to prepare, and nothing can go wrong.</p>
          <button className="primary" disabled={busy || room !== 'practice'} onClick={() => send('/data/sample', { which: kind.example })}>Show me the example</button></div>
          : <div className="panel first"><h2>Get a file to fill in</h2><p>It already has the right headings and a few made-up rows. Type your own numbers over them.</p>
            <a className="button primary" href={`/api/data/template/${kind.key}`} download>Download the file</a></div>}
        <div className="panel"><h2>Use my own file</h2><p>Excel or CSV. It needs a date, what was sold or done, and how many. At least 2 weeks, and 12 is better.</p>
          <input ref={file} type="file" accept=".csv,.xlsx,text/csv" onChange={pick} hidden aria-label="CSV or Excel file" />
          <button disabled={busy} onClick={() => file.current.click()}>{busy ? 'Loading…' : 'Choose a file'}</button></div>
      </div>
      <p>Dhara checks your file first. If something is missing, she tells you what to fix in plain words.</p>
    </section>
  )
}
