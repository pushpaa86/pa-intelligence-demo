import { useEffect, useState } from 'react'

const day = (d) => new Date(`${d}T12:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' })
const MARK = { better: ['high', 'Better'], worse: ['low', 'Worse'], steady: ['', 'Same'], few: ['', 'Too few to judge'], missing: ['', 'No figures'] }

// Netra's joined report: every connected source for one business, as the five steps a customer takes.
export default function Whole({ call, refresh, demo, canChange, onPage }) {
  const [r, setR] = useState(null)
  const [error, setError] = useState(null)
  useEffect(() => { let here = true; call('/whole').then((x) => { if (here) { setR(x); setError(null) } }).catch((e) => here && setError(e.message)); return () => { here = false } }, [refresh]) // eslint-disable-line react-hooks/exhaustive-deps
  if (error) return <p className="error" role="alert">{error}</p>
  if (!r) return null
  const choose = (p) => {
    const pages = r.pages.chosen.includes(p) ? r.pages.chosen.filter((x) => x !== p) : [...r.pages.chosen, p]
    setR({ ...r, pages: { ...r.pages, chosen: pages } }) // the tick shows at once; the report follows
    call('/whole/pages', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ pages }) }).then(setR).catch((e) => setError(e.message))
  }
  return (
    <section className="panel whole" aria-label="The whole business">
      <p className="mode">Netra, Manager. {r.sources} {r.sources === 1 ? 'source' : 'sources'} together{r.end && `, 4 weeks from ${day(r.start)} against the 4 weeks before`}.</p>
      <h2>{r.headline}</h2>
      {r.why && <p>{r.why}</p>}
      <p className="whole-next"><strong>Next step:</strong> {r.action}</p>
      <ol className="whole-steps">{r.steps.map((s) => (
        <li key={s.key} className={s.rows.length ? '' : 'none'}><h3>{s.name}</h3>
          {s.rows.length === 0 && <p className="mode">Nothing connected yet.</p>}
          {s.rows.map((x) => <div key={x.source + x.name}><strong>{x.name}</strong> <span className={`badge ${MARK[x.state][0]}`}>{MARK[x.state][1]}{x.pct != null && x.state !== 'steady' && ` ${x.pct > 0 ? '+' : ''}${x.pct}%`}</span><p className="mode">{x.text} {x.source}.</p></div>)}
        </li>))}</ol>
      <p className="mode">{r.note}</p>
      {r.kept_out && <p className="mode">{r.kept_out}</p>}
      {!demo && r.pages.have.length > 0 && <fieldset className="whole-pages"><legend>Which social pages are about this business?</legend>{r.pages.have.map((p) => <label key={p}><input type="checkbox" checked={r.pages.chosen.includes(p)} disabled={!canChange} onChange={() => choose(p)} /> {p}</label>)}</fieldset>}
      {!demo && r.steps.some((s) => !s.rows.length) && <button onClick={() => onPage('connect')}>Connect more</button>}
    </section>
  )
}
