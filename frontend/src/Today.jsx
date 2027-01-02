import { useEffect, useState } from 'react'
import Start from './Start.jsx'

const WEEK = 7 * 24 * 3600 * 1000
const day = (s) => new Date(`${s}T12:00`).toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })
const plain = (s) => s.replace(/\d{4}-(\d\d)-(\d\d)/g, (d) => new Date(`${d}T12:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' }))
const MARK = { better: ['high', 'Better'], worse: ['low', 'Worse'], same: ['', 'Steady'], small: ['', 'Too small to say'] }
const TAG = { act: 'Act now', watch: 'Watch', good: 'Good news' }

function Spark({ series, tone }) {
  if (series.length < 2) return null
  const low = Math.min(...series), span = Math.max(...series) - low || 1
  const points = series.map((v, i) => [(i / (series.length - 1)) * 124, 34 - ((v - low) / span) * 30])
  const colour = tone === 'worse' ? 'var(--worse)' : tone === 'better' ? 'var(--better)' : 'var(--same)'
  return (
    <svg viewBox="-4 -2 134 42" aria-hidden="true">
      <polyline fill="none" stroke={colour} strokeWidth="3" strokeLinejoin="round" strokeLinecap="round" points={points.map((p) => p.map((n) => n.toFixed(1)).join()).join(' ')} />
      <circle cx={points.at(-1)[0]} cy={points.at(-1)[1]} r="4" fill={colour} />
    </svg>
  )
}

function Card({ card, busy, onLook, onHide }) {
  const [open, setOpen] = useState(false)
  return (
    <article className={`panel ${card.kind}`}>
      <div className="card-top"><span className={`tag ${card.kind}`}>{TAG[card.kind]}</span><span>{card.floor}</span></div>
      <h2>{card.title}</h2>
      <p>{card.text}</p>
      <div className="card-buttons">
        {card.kind !== 'good' && <button className={card.kind === 'act' ? 'primary' : ''} disabled={busy} onClick={() => onLook(card)}>Look into it</button>}
        <button className={card.kind === 'act' ? '' : 'plain'} aria-expanded={open} onClick={() => setOpen(!open)}>{open ? 'Hide how we got this' : 'How did we get this?'}</button>
        {card.kind === 'watch' && <button className="plain" onClick={() => onHide(card.id)}>Hide for 7 days</button>}
      </div>
      {open && <ol className="how">{card.how.map((x) => <li key={x}>{plain(x)}</li>)}</ol>}
    </article>
  )
}

const saved = () => { try { return JSON.parse(localStorage.getItem('hidden')) || {} } catch { return {} } }

// The first page of the day: what needs a person, across every floor, before choosing where to go.
export default function Today({ callIn, room, rooms, running, shown, onGo, onLook, onAsk }) {
  const [q, setQ] = useState('')
  const [about, setAbout] = useState('')
  const [t, setT] = useState(null)
  const [error, setError] = useState(null)
  const [copied, setCopied] = useState('')
  const [hidden, setHidden] = useState(saved)
  useEffect(() => {
    if (!running && shown) callIn(room, '/today').then((r) => { setT(r); setError(null) }).catch((e) => setError(e.message))
  }, [room, running, shown]) // eslint-disable-line react-hooks/exhaustive-deps
  if (error) return <p className="error" role="alert">{error}</p>
  if (!t) return <p className="sub">Getting this morning&apos;s page…</p>
  if (!t.floors.length) return <Start callIn={callIn} rooms={rooms} onGo={onGo} />

  const away = (id) => Date.now() - (hidden[id] ?? 0) < WEEK
  const keep = (next) => {
    setHidden(next)
    try { localStorage.setItem('hidden', JSON.stringify(next)) } catch { /* only a convenience */ }
  }
  const hide = (id) => keep({ ...Object.fromEntries(Object.entries(hidden).filter(([k]) => away(k))), [id]: Date.now() })
  const cards = t.cards.filter((c) => c.kind !== 'watch' || !away(c.id))
  const gone = t.cards.filter((c) => c.kind === 'watch' && away(c.id))
  const todo = t.needs.filter((n) => !n.card)
  const main = cards.filter((c) => c.kind !== 'good'), good = cards.filter((c) => c.kind === 'good')
  const copy = () => navigator.clipboard.writeText(plain(t.text)).then(() => setCopied('Copied'), () => setCopied('Your browser did not allow copying'))
  return (
    <>
      <div className="today-top">
        <div>
          <p>{t.hello}. {day(t.date)}</p>
          <h1>{t.summary}</h1>
          <p>{main[0] ? `Start with ${main[0].floor}.` : 'No figure got clearly worse.'}</p>
        </div>
        <button onClick={() => onGo(room, 'connect')}>Connect your business</button>
      </div>
      <section className="numbers" aria-label="Main numbers">
        {t.floors.map((f) => (
          <div className="panel number" key={f.room}>
            <span>{f.name}{f.number && `, ${f.number.name.toLowerCase()}`}</span>
            {f.number && <>
              <div><strong>{f.number.value}</strong><Spark series={f.number.series} tone={f.tone} /></div>
              <em className={f.tone}>{f.number.change ?? MARK[f.tone][1]}</em> <span>{f.number.weeks > 1 ? `Latest ${f.number.weeks} weeks` : 'Latest week'}</span>
            </>}
          </div>
        ))}
      </section>
      <form className="ask-box" aria-label="Ask about your numbers" onSubmit={(e) => { e.preventDefault(); if (q.trim()) { onAsk(about || main[0]?.room || t.floors[0].room, q.trim()); setQ('') } }}>
        {t.floors.length > 1 && <select aria-label="About which business" value={about || main[0]?.room || t.floors[0].room} onChange={(e) => setAbout(e.target.value)}>{t.floors.map((f) => <option key={f.room} value={f.room}>{f.name}</option>)}</select>}
        <input aria-label="Ask about your numbers" placeholder="Ask about your numbers" maxLength={300} value={q} onChange={(e) => setQ(e.target.value)} />
        <button className="primary" disabled={!q.trim()}>Ask</button>
      </form>
      <div className="today-cols">
        <div className="today-main">
          {main.map((c) => <Card key={c.id} card={c} busy={running} onLook={onLook} onHide={hide} />)}
          {!main.length && <section className="panel"><h2>Nothing got clearly worse</h2><p>The team compared every item. You can still ask them about any of them.</p></section>}
          {gone.length > 0 && <p>{gone.length} hidden for 7 days. <button className="plain" onClick={() => keep(Object.fromEntries(Object.entries(hidden).filter(([k]) => !gone.some((c) => c.id === k))))}>Show again</button></p>}
          <section className="panel">
            <h2>Every business in one line</h2>
            <ul className="floor-lines">{t.floors.map((f) => (
              <li key={f.room}><span className={`badge ${MARK[f.tone][0]}`}>{MARK[f.tone][1]}</span><strong>{f.name}.</strong> {plain(f.line)}</li>
            ))}</ul>
            <button className="plain" onClick={copy}>Copy as text</button> {copied}
            <p className="mode">Example files are left out.</p>
          </section>
        </div>
        <div className="today-side">
          {todo.length > 0 && (
            <section className="panel">
              <h2>Also to do</h2>
              <ul className="todo">{todo.map((n) => (
                <li key={n.floor + n.text}>
                  <div><strong>{n.floor}</strong><br />{plain(n.text)}</div>
                  {(n.room || /backup/.test(n.text)) && <button disabled={running} onClick={() => onGo(n.room ?? t.floors[0].room, n.page ?? (n.room === 'quality' ? 'team' : 'data'))}>Open</button>}
                </li>
              ))}</ul>
            </section>
          )}
          {good.map((c) => <Card key={c.id} card={c} busy={running} onLook={onLook} onHide={hide} />)}
        </div>
      </div>
    </>
  )
}
