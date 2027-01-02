import { useEffect, useRef, useState } from 'react'

const SURE = { high: 'Straight from your figures', medium: 'Fairly sure', low: 'Not very sure' }

export function Answer({ item, Chart, busy, onAsk, onLook, onWhatIf }) { // also used on the website's front page
  const { q, r, error } = item
  const forecast = r?.kind === 'forecast' && r.sure === 'high' ? 'Tested well on past weeks' : null
  return (
    <article className="answer">
      <h2>{q}</h2>
      {!r && !error && <p className="mode">Uttara is looking…</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {r && <>
        <p className="answer-text">{r.answer}</p>
        {r.notes.map((n) => <p key={n} className="mode">{n}</p>)}
        {r.choices.length > 0 && <div className="chips">{r.choices.map((c) => <button key={c} disabled={busy} onClick={() => onAsk(c)}>{c}</button>)}</div>}
        {r.rows.length > 0 && (
          <div className="scroll"><table className="answer-rows">
            <caption>{r.rows_title}</caption>
            <tbody>{r.rows.map((x) => <tr key={x.name}><th scope="row">{x.name}</th><td>{x.value}</td><td>{x.note}{x.tone && ` ${x.tone}`}</td></tr>)}</tbody>
          </table></div>
        )}
        {r.series.length > 1 && <figure><figcaption>{r.about}, each week</figcaption><Chart series={r.series} m={r.measure} /></figure>}
        {(r.look || r.page === 'whatif') && <div className="card-buttons">
          {r.look && <button className="primary" disabled={busy} onClick={() => onLook(r.look)}>Look into it</button>}
          {r.page === 'whatif' && <button onClick={onWhatIf}>Try it with sliders</button>}
        </div>}
        <p className="mode">
          {r.sure && <span className={`badge ${r.sure}`}>{forecast ?? SURE[r.sure]}</span>}
          {r.checked > 0 && ` Satya worked out ${r.checked} ${r.checked === 1 ? 'figure' : 'figures'} again, and ${r.checked === 1 ? 'it matches' : 'they all match'}.`}
        </p>
      </>}
    </article>
  )
}

// Type a question, get an answer from the checked figures. Nothing typed here is kept.
export default function Ask({ person, call, info, empty, running, office, Chart, first, onFirst, onDone, onLook, onPage }) {
  const [text, setText] = useState('')
  const [items, setItems] = useState([])
  const [ideas, setIdeas] = useState([])
  const [busy, setBusy] = useState(false)
  const box = useRef(null)
  useEffect(() => {
    setItems([])
    if (info) call('/ask/ideas').then((r) => setIdeas(r.ideas)).catch(() => setIdeas([]))
  }, [info]) // eslint-disable-line react-hooks/exhaustive-deps

  async function ask(q) {
    if (!q.trim() || busy) return
    const id = Date.now()
    const put = (more) => setItems((all) => all.map((x) => (x.id === id ? { ...x, ...more } : x)))
    setItems((all) => [{ id, q: q.trim() }, ...all].slice(0, 20))
    setText('')
    setBusy(true)
    if (!running) office.current?.working('answerer', 'Finding the answer')
    try {
      const r = await call('/ask', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ question: q.trim() }) })
      put({ r })
      if (!running) office.current?.done('answerer', r.kind === 'not sure' ? 'I will not guess' : 'Answered!')
    } catch (e) {
      put({ error: e.message })
      if (!running) office.current?.error('answerer', 'I hit a problem')
    } finally {
      setBusy(false)
      onDone()
    }
  }
  useEffect(() => { // a question typed on the Today page
    if (first && info) { onFirst(); ask(first) }
  }, [first, info]) // eslint-disable-line react-hooks/exhaustive-deps

  if (empty) return <p className="empty">Add some figures first. Then you can ask about them.</p>
  return (
    <>
      <h1>Ask about your numbers</h1>
      <p className="sub">{person.name} answers from your checked figures only. If they cannot tell, she says so.</p>
      <form className="ask-box" onSubmit={(e) => { e.preventDefault(); ask(text); box.current.focus() }}>
        <input ref={box} aria-label="Your question" placeholder={ideas[0] ? `For example: ${ideas[0]}` : 'Type your question'} maxLength={300} value={text} onChange={(e) => setText(e.target.value)} />
        <button className="primary" disabled={busy || !text.trim() || !info}>Ask</button>
      </form>
      {ideas.length > 0 && <div className="chips" aria-label="Questions to try">{ideas.map((x) => <button key={x} disabled={busy} onClick={() => ask(x)}>{x}</button>)}</div>}
      <div aria-live="polite">
        {items.map((x) => <Answer key={x.id} item={x} Chart={Chart} busy={busy || running} onAsk={ask} onLook={onLook} onWhatIf={() => onPage('whatif')} />)}
      </div>
      <p className="foot">{info && `Answers come from ${info.name}. `}Uttara uses built-in rules, no outside AI. Your questions are not saved.</p>
    </>
  )
}
