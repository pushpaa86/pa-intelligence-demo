import { useEffect, useState } from 'react'

const when = (s) => new Date(s).toLocaleString('en-GB', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' })

// Shown only when the app itself broke. It checks again after each run, when the floor changes and every five minutes.
export default function Faults({ callIn, room, canHide, refresh }) {
  const [list, setList] = useState([])
  useEffect(() => {
    const look = () => callIn(room, '/faults').then((r) => setList(r.faults)).catch(() => {})
    look()
    const timer = setInterval(look, 300000)
    return () => clearInterval(timer)
  }, [refresh]) // eslint-disable-line react-hooks/exhaustive-deps
  if (!list.length) return null
  const times = list.reduce((n, f) => n + f.times, 0)
  const hide = () => callIn(room, '/faults/seen', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ids: list.map((f) => f.id) }) })
    .then((r) => setList(r.faults)).catch(() => {})
  return (
    <section className="error faults" role="alert">
      <p><strong>The app hit a problem {times === 1 ? 'once' : `${times} times`}.</strong> Your figures are safe. Send these lines to whoever looks after the app.</p>
      <ul>{list.map((f) => <li key={f.id}>{f.floor}: {f.doing} stopped with {f.kind} at {f.place}. {f.times > 1 ? `${f.times} times, last on` : 'On'} {when(f.last)}.</li>)}</ul>
      {canHide && <button onClick={hide}>Hide until it happens again</button>}
    </section>
  )
}
