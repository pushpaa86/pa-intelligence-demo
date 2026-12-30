import { useState } from 'react'

const RESULT = { worked: 'Worked', missed: 'Did not work' }
const day = (d) => new Date(`${d}T12:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' })

// What a marketing or operations agent found, and the one action to try next.
export default function ActionCard({ demo, plan, busy, act, sellTo }) {
  const [note, setNote] = useState('')
  const { suggestion: s, active, table } = plan
  const finish = (outcome) => { act('finish', { outcome, note }); setNote('') }
  return (
    <>
      {plan.places && (
        <label className="sell-to">Sell first to{' '}
          <select value={plan.place} disabled={busy || demo} onChange={(e) => sellTo(e.target.value)}>
            {plan.places.map((p) => <option key={p}>{p}</option>)}
          </select>
        </label>
      )}
      <div className="scroll">
        <table className="steps">
          <thead><tr>{table.head.map((h) => <th key={h}>{h}</th>)}</tr></thead>
          <tbody>
            {table.rows.map(([name, ...cells]) => (
              <tr key={name}><th scope="row">{name}</th>{cells.map((x, i) => <td key={i}>{x}</td>)}</tr>
            ))}
          </tbody>
        </table>
      </div>
      {active ? (
        <div className="report">
          <h3>You are trying this now</h3>
          <p>{active.action}</p>
          <p className="mode">Started {day(active.started)}. When you know, tell me how it went:</p>
          <label className="note">What did you learn?
            <input type="text" maxLength={500} value={note} disabled={busy} onChange={(e) => setNote(e.target.value)} />
          </label>
          <div className="databar-buttons">
            <button onClick={() => finish('worked')} disabled={busy}>It worked</button>
            <button onClick={() => finish('missed')} disabled={busy}>It did not work</button>
          </div>
        </div>
      ) : (
        <div className="report">
          <h3>{s.title}</h3>
          <p>{s.why}</p>
          <p><strong>Try this week:</strong> {s.action}</p>
          <p className="mode">Aim: {s.aim}.</p>
          {!demo && <button onClick={() => act('start')} disabled={busy}>I will do this</button>}
        </div>
      )}
      {plan.warnings.map((w) => <p className="mode" key={w}>{w}</p>)}
      {plan.history.length > 0 && (
        <details>
          <summary>What you have tried ({plan.history.length})</summary>
          <ul>{plan.history.map((e) => <li key={e.id}><strong>{RESULT[e.status]}:</strong> {e.action}{e.note && ` You noted: ${e.note}`}</li>)}</ul>
        </details>
      )}
    </>
  )
}
