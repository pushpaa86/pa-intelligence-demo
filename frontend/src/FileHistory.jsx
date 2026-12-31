import { useEffect, useRef, useState } from 'react'

const when = (t) => new Date(t).toLocaleString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })

// Earlier versions of this floor's figures, and a backup of the whole office.
export default function FileHistory({ call, busy, info, onChange }) {
  const [data, setData] = useState({ versions: [], last_backup: null })
  const [waiting, setWaiting] = useState(null) // a chosen backup file, until the person confirms
  const [message, setMessage] = useState(null)
  const [error, setError] = useState(null)
  const [working, setWorking] = useState(false)
  const input = useRef(null)
  const off = busy || working
  const post = (path, body = {}) => call(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  const load = () => call('/history').then(setData).catch((e) => setError(e.message))
  useEffect(() => { load() }, [info]) // eslint-disable-line react-hooks/exhaustive-deps

  async function run(job) {
    setWorking(true)
    setError(null)
    setMessage(null)
    try {
      await job()
    } catch (e) {
      setError(e.message)
    } finally {
      setWorking(false)
    }
  }
  const back = (version) => run(async () => onChange(await post('/history/back', { version })))
  const download = () => run(async () => {
    const all = await post('/history/backup')
    const link = document.createElement('a')
    link.href = URL.createObjectURL(new Blob([JSON.stringify(all)], { type: 'application/json' }))
    link.download = `PA Intelligence backup ${all.made.slice(0, 10)}.json`
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 10000)
    setMessage('Backup downloaded. It holds private figures, so keep it somewhere safe and do not share it.')
    load()
  })
  async function pick(e) {
    const file = e.target.files[0]
    e.target.value = ''
    if (!file) return
    setMessage(null)
    try {
      setWaiting({ name: file.name, body: JSON.parse(await file.text()) })
      setError(null)
    } catch {
      setError('This is not a PA Intelligence backup file.')
    }
  }
  const restore = () => run(async () => {
    const { body } = waiting
    setWaiting(null)
    await post('/history/restore', body)
    window.location.reload() // every floor has changed
  })
  const [now, before] = data.versions
  return (
    <details className="history">
      <summary>File history and backup</summary>
      {before && <p><button onClick={() => back(before.id)} disabled={off}>Undo the last change</button> <span className="mode">{now.note}</span></p>}
      {data.versions.length > 0 && (
        <ul>
          {data.versions.map((v) => (
            <li key={v.id}>
              <span><strong>{when(v.made)}</strong> {v.note} <span className="mode">({v.weeks} weeks)</span></span>
              {v.current ? <span className="badge high">In use now</span> : <button onClick={() => back(v.id)} disabled={off}>Use this one</button>}
            </li>
          ))}
        </ul>
      )}
      <h3>Backup of the whole office</h3>
      <p className="mode">{data.last_backup ? `Last downloaded: ${when(data.last_backup)}.` : 'No backup has been downloaded yet.'} It covers every floor, with reviews and the daily log.</p>
      <div className="databar-buttons">
        <button onClick={download} disabled={off}>Download a backup</button>
        <input ref={input} type="file" accept=".json,application/json" onChange={pick} hidden aria-label="Backup file" />
        <button onClick={() => input.current.click()} disabled={off}>Restore a backup</button>
      </div>
      {waiting && (
        <div className="choice">
          <p><strong>{waiting.name}</strong> will replace the figures on every floor. The figures you have now stay in each floor&apos;s history.</p>
          <div className="databar-buttons">
            <button className="primary" onClick={restore} disabled={off}>Yes, restore it</button>
            <button onClick={() => setWaiting(null)} disabled={off}>Cancel</button>
          </div>
        </div>
      )}
      {message && <p>{message}</p>}
      {error && <p className="error" role="alert">{error}</p>}
    </details>
  )
}
