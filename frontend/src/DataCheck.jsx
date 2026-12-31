import { useEffect, useState } from 'react'

const WORD = { high: 'Good data', medium: 'Use with care', low: 'Needs work' }

// Dhara's look at whether the figures can be trusted.
export default function DataCheck({ call, info }) {
  const [r, setR] = useState(null)
  useEffect(() => { call('/data/quality').then(setR).catch(() => setR(null)) }, [info]) // eslint-disable-line react-hooks/exhaustive-deps
  if (!r) return null
  return (
    <details className="history">
      <summary>Can this data be trusted? <span className={`badge ${r.level}`}>{WORD[r.level]}</span></summary>
      <p>{r.summary}</p>
      <ul className="checks">
        {[...r.checks].sort((a, b) => (a.status === 'pass') - (b.status === 'pass')).map((c) => (
          <li key={c.name}>
            <span className={`badge ${c.status === 'pass' ? 'high' : 'medium'}`}>{c.status === 'pass' ? 'Fine' : 'Look at this'}</span>
            <div><strong>{c.name}</strong><p>{c.detail}</p></div>
          </li>
        ))}
      </ul>
      <p className="mode">Checked by Dhara. She points at faults and never changes a figure.</p>
    </details>
  )
}
