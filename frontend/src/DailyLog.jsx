import { useEffect, useState } from 'react'

export default function DailyLog({ call, refresh }) {
  const [day, setDay] = useState('')
  const [log, setLog] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    let current = true
    call(`/team/log${day ? `?day=${day}` : ''}`)
      .then((l) => { if (current) { setLog(l); setError(null) } })
      .catch((e) => { if (current) setError(e.message) })
    return () => { current = false }
  }, [day, refresh]) // eslint-disable-line react-hooks/exhaustive-deps

  if (error) return <p className="error" role="alert">{error}</p>
  if (!log) return null
  return (
    <section className="log">
      <div className="log-head">
        <h2>Daily log</h2>
        <label>Day <input type="date" value={day || log.date} onChange={(e) => setDay(e.target.value)} /></label>
      </div>
      <div className="scroll">
        <table>
          <thead><tr><th>Agent</th><th>Assigned to</th><th>Must not</th><th>Done</th><th>Failed</th><th>Last task</th></tr></thead>
          <tbody>
            {log.agents.map((a) => (
              <tr key={a.id}>
                <th scope="row">{a.name}</th><td>{a.job}</td><td>{a.must_not}</td>
                <td>{a.done}</td><td className={a.failed ? 'bad' : ''}>{a.failed}</td><td>{a.last_task ?? 'None yet'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {log.runs.length > 0 && (
        <details>
          <summary>Every task that day ({log.runs.length}{log.runs.length === 100 ? ', latest 100' : ''})</summary>
          <div className="scroll">
            <table>
              <thead><tr><th>Time</th><th>Agent</th><th>Task</th><th>Result</th><th>Confidence</th><th>Took</th></tr></thead>
              <tbody>
                {log.runs.map((r, i) => (
                  <tr key={i}>
                    <td>{r.time}</td><td>{r.name}</td><td>{r.task}</td>
                    <td className={r.status === 'failed' ? 'bad' : ''}>{r.status}</td><td>{r.confidence ?? ''}</td><td>{r.ms} ms</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </section>
  )
}
