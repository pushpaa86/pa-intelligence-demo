import { useEffect, useState } from 'react'

const LABEL = { idle: 'Ready', working: 'Working', done: 'Done', error: 'Error' }
const label = (product, region) => (region === 'All' ? product : `${product}, ${region}`)
const signed = (n) => `${n > 0 ? '+' : ''}${n}%`

// Move a slider and see what it would do to the weekly figures. The sums are done by the API.
export default function WhatIf({ person, state, call, info, combos, picked, show }) {
  const [item, setItem] = useState('')
  const [amount, setAmount] = useState(0)
  const [price, setPrice] = useState(0)
  const [answer, setAnswer] = useState(null)
  const [error, setError] = useState(null)
  const m = info.measure

  useEffect(() => { setItem(''); setAmount(0); setPrice(0) }, [info])
  useEffect(() => { if (state.data) setItem(picked) }, [state.data]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    let live = true
    const [region, product] = item ? JSON.parse(item) : []
    const q = new URLSearchParams({ amount, price, ...(item && { region, product }) })
    const later = setTimeout(() => call(`/planner/what-if?${q}`)
      .then((r) => { if (live) { setAnswer(r); setError(null) } })
      .catch((e) => live && setError(e.message)), 120)
    return () => { live = false; clearTimeout(later) }
  }, [item, amount, price, info]) // eslint-disable-line react-hooks/exhaustive-deps

  const each = m.how === 'sum' ? ' a week' : ''
  const max = answer ? Math.max(answer.now, answer.then) || 1 : 1
  const worse = answer && answer.then !== answer.now && (answer.then > answer.now) === (m.good === 'down')
  const slider = (name, value, set) => (
    <label className="slider">
      <span>{name} <strong>{signed(value)}</strong></span>
      <input type="range" min="-50" max="50" step="1" value={value} onChange={(e) => set(Number(e.target.value))} />
    </label>
  )
  return (
    <section className={`whatif status-${state.status}`} aria-label="What if">
      <header>
        <div>
          <h2>What if?</h2>
          <p className="mode">{person.name}, {person.title}. {person.job}.</p>
        </div>
        <span className={`pill status-${state.status}`} role="status">{LABEL[state.status]}</span>
      </header>
      {state.data?.text && <p className="worth">{state.data.text}</p>}
      <div className="whatif-grid">
        <div>
          <label className="slider"><span>For</span>
            <select value={item} onChange={(e) => setItem(e.target.value)}>
              <option value="">Everything</option>
              {combos.map((c) => { const [r, p] = JSON.parse(c); return <option key={c} value={c}>{label(p, r)}</option> })}
            </select>
          </label>
          {slider(answer ? answer.word[0].toUpperCase() + answer.word.slice(1) : m.name, amount, setAmount)}
          {answer?.has_price && slider('Average price', price, setPrice)}
          <button onClick={() => { setAmount(0); setPrice(0) }} disabled={!amount && !price}>Start again</button>
        </div>
        {answer && (
          <div aria-live="polite">
            {[['Now', answer.now, ''], ['Then', answer.then, answer.then === answer.now ? '' : worse ? 'worse' : 'better']].map(([name, v, tone]) => (
              <div className="whatif-row" key={name}>
                <span>{name}</span>
                <div className="whatif-track"><i className={tone} style={{ width: `${Math.max(1, (v / max) * 100)}%` }} /></div>
                <strong>{show(v, m)}{each}</strong>
              </div>
            ))}
            <p>{answer.text}</p>
            {answer.balance && <p>{answer.balance}</p>}
            {item && answer.then !== answer.now && <p>Everything together would go from {show(answer.whole_now, m)} to {show(answer.whole_then, m)}{each}.</p>}
            <p className="mode">Now is the average of the latest {answer.weeks} {answer.weeks === 1 ? 'week' : 'weeks'}. {answer.warning}</p>
          </div>
        )}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  )
}
