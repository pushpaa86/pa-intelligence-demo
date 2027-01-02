import { useEffect, useRef, useState } from 'react'
import DataCheck from './DataCheck.jsx'
import Shop from './Shop.jsx'
import FileHistory from './FileHistory.jsx'

const day = (d) => new Date(`${d}T12:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })

async function base64(file) {
  const bytes = new Uint8Array(await file.arrayBuffer())
  let text = ''
  for (let i = 0; i < bytes.length; i += 32768) text += String.fromCharCode(...bytes.subarray(i, i + 32768))
  return btoa(text)
}

// What the API expects for a CSV or Excel file.
export const readFile = async (file) =>
  (/\.xlsx$/i.test(file.name) ? { xlsx: await base64(file) } : { csv: await file.text() })

export default function DataBar({ demo, call, busy, info, onChange }) {
  const input = useRef(null)
  const [options, setOptions] = useState({ sectors: [], examples: [] })
  const [sector, setSector] = useState('auto')
  const [business, setBusiness] = useState('') // their own word, when no sector fits
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(false)
  const [waiting, setWaiting] = useState(null) // a chosen file, until the person says add or replace
  const off = busy || loading

  useEffect(() => { call('/data/options').then(setOptions).catch(() => {}) }, []) // eslint-disable-line react-hooks/exhaustive-deps

  async function send(path, body) {
    setLoading(true)
    setError(null)
    try {
      onChange(await call(path, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      }))
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  async function pick(e) {
    const file = e.target.files[0]
    e.target.value = ''
    if (!file) return
    if (file.size > 10_000_000) return setError('The file is too large. Please keep it under 10 MB.')
    const body = { name: file.name.replace(/\.(csv|xlsx)$/i, ''), sector, business: sector === 'general' ? business.trim() : '', ...(await readFile(file)) }
    if (info && !info.sample) return setWaiting(body)
    send('/data/upload', body)
  }
  const choose = (add) => { send('/data/upload', { ...waiting, add }); setWaiting(null) }

  return (
    <section className="databar" aria-label="Data">
      <div className="databar-row">
        <div>
          <strong>{info?.name ?? 'No figures yet'}</strong>
          {info?.from && <span> {info.item_count} {info.items}, {info.weeks} weeks, {day(info.from)} to {day(info.to)}</span>}
        </div>
        {!demo && <div className="databar-buttons">
          {options.examples.length > 0 && <select aria-label="Try an example" value="" disabled={off} onChange={(e) => send('/data/sample', { which: e.target.value })}>
            <option value="" disabled>Try an example</option>
            {options.examples.map((x) => <option key={x.key} value={x.key}>{x.name}</option>)}
          </select>}
          <select aria-label="Type of organisation for the next upload" value={sector} disabled={off} onChange={(e) => setSector(e.target.value)}>
            <option value="auto">Any sector (work it out)</option>
            {options.sectors.map((s) => <option key={s.key} value={s.key}>{s.name}</option>)}
          </select>
          {sector === 'general' && <input type="text" aria-label="What is your shop or business?" placeholder="What is your business?" maxLength={60} value={business} disabled={off} onChange={(e) => setBusiness(e.target.value)} />}
          <input ref={input} type="file" accept=".csv,.xlsx,text/csv" onChange={pick} hidden aria-label="CSV or Excel file" />
          <button onClick={() => input.current.click()} disabled={off}>{loading ? 'Loading…' : 'Upload CSV or Excel'}</button>
        </div>}
      </div>
      {waiting && (
        <div className="choice" role="group" aria-label="What to do with the new file">
          <p><strong>{waiting.name}</strong>: add it to the figures already here, or replace them?</p>
          <div className="databar-buttons">
            <button className="primary" onClick={() => choose(true)} disabled={off}>Add these weeks</button>
            <button onClick={() => choose(false)} disabled={off}>Replace everything</button>
            <button onClick={() => setWaiting(null)} disabled={off}>Cancel</button>
          </div>
          <p className="mode">Adding keeps your older weeks. If a week is in both files, the new file is used. You can undo either one.</p>
        </div>
      )}
      {info && !demo && (
        <div className="databar-row settings">
          <label>Watching{' '}
            <select value={info.measure.key} disabled={off} onChange={(e) => send('/data/settings', { watch: e.target.value })}>
              {info.measures.map((m) => <option key={m.key} value={m.key}>{m.name}</option>)}
            </select>
          </label>
          <label>A rise is{' '}
            <select value={info.measure.good} disabled={off} onChange={(e) => send('/data/settings', { good: e.target.value })}>
              <option value="up">good news</option>
              <option value="down">bad news</option>
            </select>
          </label>
          <label className="check">
            <input type="checkbox" checked={info.private} disabled={off}
              onChange={(e) => send('/data/settings', { private: e.target.checked })} />
            Private: never send to an outside AI
          </label>
        </div>
      )}
      {demo && info && <p className="mode">Watching {info.measure.name.toLowerCase()}. A rise is {info.measure.good === 'up' ? 'good' : 'bad'} news here.</p>}
      {!demo && <Shop call={call} busy={off} onChange={onChange} />}
      {info && <DataCheck call={call} info={info} />}
      {!demo && <FileHistory call={call} busy={off} info={info} onChange={onChange} />}
      {info?.notes?.length > 0 && <p className="mode">{info.notes.join(' ')}</p>}
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  )
}
