import { useEffect, useRef, useState } from 'react'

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
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(false)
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
    send('/data/upload', { name: file.name.replace(/\.(csv|xlsx)$/i, ''), sector, ...(await readFile(file)) })
  }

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
          <input ref={input} type="file" accept=".csv,.xlsx,text/csv" onChange={pick} hidden aria-label="CSV or Excel file" />
          <button onClick={() => input.current.click()} disabled={off}>{loading ? 'Loading…' : 'Upload CSV or Excel'}</button>
        </div>}
      </div>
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
      {info?.notes?.length > 0 && <p className="mode">{info.notes.join(' ')}</p>}
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  )
}
