import { useEffect, useRef, useState } from 'react'
import { Answer } from './Ask.jsx'
import { OtherBusiness, SECTORS, Watch } from './Business.jsx'
import Logo from './Logo.jsx'
import { createOffice, portrait } from './officeScene.js'
import './home.css'

const TEAM = ['data', 'investigator', 'checker', 'manager', 'forecaster', 'decision', 'operations', 'planner', 'analyst', 'answerer']
const PEOPLE = [
  ['manager', 'Netra', 'Manager', 'Checks every figure and picks what matters most'], ['data', 'Dhara', 'Data', 'Cleans your file and never fills a gap with a guess'],
  ['investigator', 'Anvesha', 'Investigator', 'Finds where and when it changed'], ['forecaster', 'Bhavi', 'Forecaster', 'Projects next week and keeps a record of her misses'],
  ['checker', 'Satya', 'Checker', 'Works out the figures again before you see them'], ['decision', 'Nirnaya', 'Decision', 'Suggests one next step'],
  ['planner', 'Kalpana', 'What-if Planner', 'Shows what a change would do before you try it'], ['answerer', 'Uttara', 'Questions', 'Answers what you type, from your figures only'],
  ['social', 'Chitra', 'Social Media', 'Studies your reels and videos and suggests one test'],
  ['analyst', 'Pushpanjali', 'Senior Data Analyst', 'Puts it all on one page'], ['tester', 'Pariksha', 'Quality Tester', 'Tests the whole team every day'],
]
const FITS = [['shop', 'Shops', 'Which product is falling, and since when'], ['taxi', 'Taxi and transport', 'Fares, cancelled trips and late pickups'],
  ['hospital', 'Clinics', 'Waiting times and missed appointments'], ['online', 'Websites', 'Where visitors stop before they buy'], ['social', 'Instagram and YouTube', 'Which reels to make next']]
const wait = (ms) => new Promise((r) => setTimeout(r, ms))

function openApp(room) {
  if (room) try { localStorage.setItem('room', room) } catch { /* it then opens on the first business */ }
  window.location.hash = 'app'
}

// The team's real order of work on the taxi example, played again and again. The figures are the ones the app gives.
async function replay(o, going) {
  const step = async (id, doing, done, ms = 1500) => {
    if (!going()) return
    o.working(id, doing)
    await wait(ms)
    if (going()) o.done(id, done)
  }
  const carry = (a, b) => (going() ? o.handOff(a, b) : null)
  while (going()) {
    o.board(null)
    await wait(1200)
    await step('manager', 'Checking everything', 'Found one!')
    await carry('manager', 'data')
    await step('data', 'Getting figures', 'Got them!')
    if (going()) o.board({ pct: -33.1, bad: true, name: 'Fares', values: [5315, 5468, 5246, 5188, 5365, 5112, 5741, 5534, 3837, 3562, 3490, 3671] })
    await Promise.all([carry('data', 'investigator')?.then(() => step('investigator', 'Looking for clues', 'Found it!')), carry('data', 'forecaster')?.then(() => step('forecaster', 'Drawing the trend', 'Next week ready'))])
    await carry('investigator', 'checker')
    await step('checker', 'Checking figures', 'All correct!')
    await carry('checker', 'decision')
    await step('decision', 'Weighing it up', 'Decided!')
    await carry('decision', 'analyst')
    await step('analyst', 'Finishing the report', 'Report is ready!')
    await wait(2600)
  }
}

function LiveOffice() {
  const canvas = useRef(null)
  const [playing, setPlaying] = useState(() => !window.matchMedia('(prefers-reduced-motion: reduce)').matches)
  useEffect(() => {
    let on = true
    const o = createOffice(canvas.current, TEAM, () => {}, { floor: 2, name: 'Taxi company' }, { breaks: false })
    o.names(Object.fromEntries([...PEOPLE.map(([id, name]) => [id, name]), ['operations', 'Gati']]))
    if (playing) replay(o, () => on)
    else setTimeout(() => o.stop(), 300) // one still picture
    return () => { on = false; o.stop() }
  }, [playing])
  return (
    <figure className="home-office">
      <canvas ref={canvas} className="office" role="img" aria-label="The virtual office. Each agent sits at a named desk and carries work to the next one." />
      <figcaption>A replay of the team working on the taxi example. <button className="plain" onClick={() => setPlaying(!playing)}>{playing ? 'Pause' : 'Play'}</button></figcaption>
    </figure>
  )
}

function Face({ id }) {
  const canvas = useRef(null)
  useEffect(() => { portrait(canvas.current, id) }, [id])
  return <canvas ref={canvas} className="face" aria-hidden="true" />
}

// A real question to the real team, on example figures.
function TryIt() {
  const [ideas, setIdeas] = useState(null)
  const [text, setText] = useState('')
  const [item, setItem] = useState(null)
  const [busy, setBusy] = useState(false)
  const call = async (path, body) => {
    const res = await fetch(`/api${path}`, { method: body ? 'POST' : 'GET', headers: { 'Content-Type': 'application/json', 'X-Room': 'taxi' }, body: body && JSON.stringify(body) })
    const out = await res.json().catch(() => null)
    if (!res.ok || !out) throw new Error(typeof out?.detail === 'string' ? out.detail : 'The team could not be reached. Please try again in a minute.')
    return out
  }
  useEffect(() => { call('/ask/ideas').then((r) => setIdeas(r.private ? null : r)).catch(() => {}) }, [])
  async function ask(question) {
    if (!question.trim() || busy) return
    setText('')
    setBusy(true)
    setItem({ q: question.trim() })
    try {
      const r = await call('/ask', { question: question.trim() })
      setItem({ q: question.trim(), r: { ...r, series: [], look: null, page: null } })
    } catch (e) {
      setItem({ q: question.trim(), error: e.message })
    } finally {
      setBusy(false)
    }
  }
  if (!ideas) return null
  return (
    <section id="ask" className="home-band">
      <div className="home-in">
        <h2>Ask it something now</h2>
        <p className="lead">Uttara will answer from this example: {ideas.name}. If the figures cannot tell, she says so.</p>
        <form className="ask-box" onSubmit={(e) => { e.preventDefault(); ask(text) }}>
          <input aria-label="Your question" placeholder="Type a question, or press one below" maxLength={300} value={text} onChange={(e) => setText(e.target.value)} />
          <button className="primary" disabled={busy || !text.trim()}>Ask</button>
        </form>
        <div className="chips">{ideas.ideas.map((x) => <button key={x} disabled={busy} onClick={() => ask(x)}>{x}</button>)}</div>
        <div aria-live="polite">{item && <Answer item={item} busy={busy} onAsk={ask} />}</div>
      </div>
    </section>
  )
}

// More kinds of business than there are examples for.
function MoreSectors() {
  const [found, setFound] = useState(null)
  const show = async (s) => {
    const res = await fetch('/api/data/business', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ business: s.name }) }).catch(() => null)
    if (res?.ok) setFound({ ...(await res.json()), business: s.name, exact: true })
  }
  return (
    <div className="home-more-sectors">
      <h3>Also ready for</h3>
      <div className="chips">{SECTORS.filter((s) => !s.example && s.key !== 'social').map((s) => <button key={s.key} aria-pressed={found?.business === s.name} onClick={() => show(s)}>{s.name}</button>)}</div>
      <div aria-live="polite">{found && <Watch found={found} />}</div>
      <h3>Other</h3>
      <p>Not on the list? Type what your shop or business is.</p>
      <OtherBusiness />
    </div>
  )
}

// The website's front page. The app itself opens at #app.
export default function Home() {
  const top = useRef(null)
  useEffect(() => { window.scrollTo(0, 0) }, [])
  const to = (id) => (e) => { e.preventDefault(); document.getElementById(id)?.scrollIntoView({ behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }) }
  return (
    <div className="home" ref={top}>
      <header className="home-head">
        <div className="home-in">
          <Logo />
          <nav aria-label="Main">
            <a href="#how" onClick={to('how')}>How it works</a><a href="#team" onClick={to('team')}>The team</a><a href="#fits" onClick={to('fits')}>Your business</a>
            <button onClick={() => openApp()}>Open the app</button>
          </nav>
        </div>
      </header>
      <main>
        <section className="home-hero home-in">
          <h1>Many numbers.<br />One clear answer.</h1>
          <p className="lead">Add your weekly figures. A team of agents finds what changed, checks its own work and suggests one next step.</p>
          <div className="home-buttons"><button className="primary" onClick={() => openApp('taxi')}>Try it with an example</button><button onClick={to('how')}>See how it works</button></div>
          <LiveOffice />
        </section>

        <section id="how" className="home-in home-part">
          <h2>From file to answer in three steps</h2>
          <ol className="home-steps">
            <li><h3>Add your file</h3><p>Excel or CSV, with a date and a number for each week. Dhara checks it for gaps and mistakes.</p></li>
            <li><h3>The team gets to work</h3><p>They compare every product and place, find where it changed and test a forecast for next week.</p></li>
            <li><h3>You get one next step</h3><p>In plain words, with how sure the team is. You always make the final decision.</p></li>
          </ol>
          <article className="home-answer">
            <p><span className="tag act">Act now</span> Taxi company, made-up example</p>
            <h3>Heathrow transfers lost £1,798 a week</h3>
            <p>They fell from £5,438 to £3,640 a week. The biggest fall was in the week of 23 November. The price stayed the same, so it came from fewer trips.</p>
            <p className="home-next"><strong>Next step:</strong> check driver availability and booking problems at Heathrow.</p>
            <button onClick={() => openApp('taxi')}>Watch the team find this</button>
          </article>
        </section>

        <TryIt />

        <section id="team" className="home-in home-part">
          <h2>Meet the team behind the answer</h2>
          <p className="lead">Each agent has one job, so you can always see who did what.</p>
          <ul className="home-team">{PEOPLE.map(([id, name, title, job]) => <li key={id}><Face id={id} /><div><strong>{name}</strong><span>{title}</span><p>{job}</p></div></li>)}</ul>
          <p className="home-more">Five more help with marketing, transport, seasons, customer reviews and official sector figures.</p>
        </section>

        <section className="home-band">
          <div className="home-in">
            <h2>Built to be checked</h2>
            <ul className="home-facts">
              <li><h3>Every figure is traced</h3><p>Separate code works the numbers out again from your file. If one does not match, the report is held back.</p></li>
              <li><h3>It says &quot;I don&apos;t know&quot;</h3><p>Small numbers, missing weeks and weak forecasts are marked. The figures show where and when, never a made-up reason.</p></li>
              <li><h3>Tested on public data</h3><p>Choosing a forecast method for each business made the typical miss 22% smaller than a straight line, over 647 real weekly series.</p></li>
            </ul>
          </div>
        </section>

        <section id="fits" className="home-in home-part">
          <h2>Made for any business with numbers</h2>
          <ul className="home-fits">{FITS.map(([room, name, text]) => <li key={room}><div><h3>{name}</h3><p>{text}</p></div><button onClick={() => openApp(room)} aria-label={`Try the ${name.toLowerCase()} example`}>Try it</button></li>)}</ul>
          <MoreSectors />
        </section>
      </main>
      <footer className="home-foot">
        <div className="home-in">
          <div><Logo /><p>A project by Pushpanjali Mamidakula. This website uses made-up and public figures only.</p></div>
          <div className="home-links"><a href="https://pushpaa86.github.io">Portfolio</a><a href="https://www.linkedin.com/in/pushpanjali-mamidakula">LinkedIn</a><button onClick={() => openApp('taxi')}>Try it with an example</button></div>
        </div>
      </footer>
    </div>
  )
}
