import { useCallback, useEffect, useRef, useState } from 'react'
import AgentCard from './AgentCard.jsx'
import DailyLog from './DailyLog.jsx'
import DataBar from './DataBar.jsx'
import Ask from './Ask.jsx'
import Customers from './Customers.jsx'
import Connect, { cameBack } from './Connect.jsx'
import ActionCard from './ActionCard.jsx'
import People from './People.jsx'
import Faults from './Faults.jsx'
import Today from './Today.jsx'
import QualityFloor from './QualityFloor.jsx'
import Report from './Report.jsx'
import ResearchFloor from './ResearchFloor.jsx'
import SocialFloor from './SocialFloor.jsx'
import Scene from './Scene.jsx'
import WhatIf from './WhatIf.jsx'
import Whole from './Whole.jsx'
import Welcome from './Welcome.jsx'
import Logo from './Logo.jsx'
import { SeasonNote, SectorNote, VoiceNote } from './ResearchNotes.jsx'
import { createOffice } from './officeScene.js'

const IDLE = { status: 'idle', data: null }
const START = { manager: IDLE, data: IDLE, investigator: IDLE, forecaster: IDLE, checker: IDLE, decision: IDLE, marketer: IDLE, operations: IDLE, analyst: IDLE, planner: IDLE }
const MIN_VISIBLE_MS = 1400 // replies can take milliseconds; hold each step long enough to see

// A figure the way a person would write it: £1,234, 48 trips, 18.2 days.
function show(n, m, unit = true) {
  const places = (d) => ({ minimumFractionDigits: d, maximumFractionDigits: d })
  if (m.unit === '£') return `£${n.toLocaleString('en-GB', places(m.how === 'sum' ? 0 : 2))}`
  const whole = m.how === 'sum' && (Math.abs(n) >= 10 || Number.isInteger(n))
  const text = n.toLocaleString('en-GB', places(whole ? 0 : 1))
  return unit && m.unit ? `${text} ${m.unit}` : text
}
const signed = (n) => `${n > 0 ? '+' : ''}${n}`
const shortDates = (s) => s?.replace(/\d{4}-(\d\d)-(\d\d)/g, (d) =>
  new Date(`${d}T12:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' }))
const label = (product, region) => (region === 'All' ? product : `${product}, ${region}`)
const wait = (ms) => new Promise((r) => setTimeout(r, ms))

async function callIn(room, path, options = {}) {
  let res
  try {
    res = await fetch(`/api${path}`, { ...options, headers: { ...options.headers, 'X-Room': room } })
  } catch {
    throw new Error('Could not reach the API. Is the backend running?')
  }
  const body = await res.json().catch(() => null)
  if (res.status === 401) window.dispatchEvent(new Event('signed-out'))
  if (!res.ok || !body) {
    throw Object.assign(new Error(typeof body?.detail === 'string' ? body.detail : `The API returned an error (${res.status}).`), { status: res.status })
  }
  return body
}

function Chart({ series, m }) {
  const max = Math.max(...series.map((s) => s.value)) || 1
  return (
    <div className="chart" role="img"
      aria-label={`${m.name} each week: ${series.map((s) => `${s.date} ${show(s.value, m)}`).join(', ')}`}>
      {series.map((s, i) => (
        <div className="col" key={s.date}>
          <span>{series.length <= 5 || i === 0 || i === series.length - 1 ? show(s.value, m, false) : '\u00a0'}</span>
          <div className="bar" style={{ height: `${Math.max(0, s.value / max) * 80}px` }} />
          <span>{series.length <= 5 || i === 0 || i === series.length - 1 ? `${s.date.slice(8)}/${s.date.slice(5, 7)}` : '\u00a0'}</span>
        </div>
      ))}
    </div>
  )
}

const PAGES = [['today', 'Today'], ['ask', 'Ask'], ['team', 'Your team'], ['report', 'Report'], ['whatif', 'What if?'], ['customers', 'Customers'], ['data', 'Your data'], ['connect', 'Connect']]

export default function App({ person, onSignOut }) {
  const [room, setRoom] = useState(() => {
    let last = 'practice'
    try { last = localStorage.getItem('room') || last } catch { /* only a convenience */ }
    return person && !person.floors.includes(last) ? person.floors[0] : last
  })
  const [rooms, setRooms] = useState([])
  const [demo, setDemo] = useState(false)
  const [running, setRunning] = useState(false)
  const change = (key) => {
    try { localStorage.setItem('room', key) } catch { /* remembering the room is only a convenience */ }
    setRoom(key)
  }
  const known = (list, isDemo) => {
    setRooms(list)
    setDemo(isDemo)
    if (!list.some((r) => r.key === room)) change(list[0].key) // a floor that is not in this building
  }
  const [back, setBack] = useState(cameBack) // from signing in with Google or Instagram
  const [page, setPage] = useState(back ? 'connect' : null) // which page of the app is open
  const [fresh, setFresh] = useState(0) // a connection brought new figures, so the floors are read again
  const [ask, setAsk] = useState(null) // an item sent here from the Today page
  const [question, setQuestion] = useState(null) // typed on the Today page
  const support = ['research', 'quality'].includes(room)
  const social = room === 'social'
  const now = page ?? (demo ? 'team' : 'today')
  const go = (key, to) => {
    if (key && key !== room) change(key)
    setPage(to)
    window.scrollTo(0, 0)
  }
  const shared = { callIn, running, setRunning, onRooms: known }
  const office = { ...shared, page: now, onPage: (to) => go(null, to) }
  return (
    <>
      <header className="top">
        <div className="top-in">
          <div className="top-row">
            {demo ? <a className="home-link" href="#home" aria-label="PA Intelligence, front page"><Logo /></a> : <Logo />}
            {rooms.length > 0 && !['today', 'team'].includes(now) && (
              <select aria-label="Business or floor" value={room} disabled={running} onChange={(e) => change(e.target.value)}>
                {rooms.map((r) => <option key={r.key} value={r.key}>{r.name}</option>)}
              </select>
            )}
            {person && <p className="who">{person.name} <button onClick={onSignOut}>Sign out</button></p>}
          </div>
          <nav className="tabs" aria-label="Pages">
            {PAGES.filter(([key]) => !demo || key !== 'today').map(([key, name]) => (
              <button key={key} aria-current={key === now ? 'page' : undefined} onClick={() => go(null, key)}>{name}</button>
            ))}
          </nav>
        </div>
      </header>
      <main>
        {demo && now === 'team' && <div className="view"><Welcome /></div>}
        {rooms.length > 0 && !demo && <Faults callIn={callIn} room={room} canHide={person?.role !== 'viewer'} refresh={`${room}${running}`} />}
        {rooms.length > 0 && !demo && (
          <div className="view" hidden={now !== 'today'}>
            <Today callIn={callIn} room={support || social ? rooms[0].key : room} rooms={rooms} running={running} shown={now === 'today'}
              onGo={go} onAsk={(to, q) => { setQuestion({ room: to, q }); go(to, 'ask') }} onLook={(card) => { setAsk({ room: card.room, item: JSON.stringify([card.region, card.product]) }); go(card.room, 'team') }} />
          </div>
        )}
        <div className="view" hidden={now !== 'team'}>
          <h1>Your team</h1>
          <p className="sub">They find what changed in your weekly figures, check their own numbers and suggest one next step. You make the final decision.</p>
          <nav className="rooms" aria-label="Floors">
            {rooms.map((r) => (
              <button key={r.key} aria-pressed={r.key === room} disabled={running} onClick={() => change(r.key)}>
                <strong><b className="floor-number">{r.floor}</b>{r.name}</strong><span>{r.about}</span>
              </button>
            ))}
          </nav>
        </div>
        {support && ['ask', 'report', 'whatif', 'customers', 'data'].includes(now) && <div className="view"><p className="empty">This floor helps the other teams, so it has no figures of its own. Please choose a business at the top.</p></div>}
        {social && ['ask', 'report', 'whatif', 'customers'].includes(now) && <div className="view"><p className="empty">Chitra works with posts, not weekly figures. Her findings are on <strong>Your team</strong>, and you add files on <strong>Your data</strong>.</p></div>}
        {rooms.length > 0 && now === 'connect' && <div className="view"><Connect callIn={callIn} room={room} running={running} canChange={person?.role !== 'viewer'} back={back} onBack={() => setBack(null)} onChange={() => setFresh((n) => n + 1)} onPage={(to) => go(null, to)} /></div>}
        <div key={fresh} className={support || social ? 'view' : undefined} hidden={(support && now !== 'team') || (social && !['team', 'data'].includes(now))}>
          {room === 'research'
            ? <ResearchFloor {...shared} rooms={rooms} demo={demo} />
            : room === 'quality'
              ? <QualityFloor {...shared} />
              : social ? <SocialFloor {...shared} demo={demo} part={now} />
              : <Office key={room} room={room} demo={demo} canChange={person?.role !== 'viewer'} ask={ask?.room === room ? ask : null} onAsked={() => setAsk(null)} question={question?.room === room ? question.q : null} onQuestion={() => setQuestion(null)} onItem={(x) => { setAsk({ room, item: JSON.stringify([x.region, x.product]) }); go(null, 'team') }} {...office} />}
        </div>
        {person?.role === 'owner' && <div className="view" hidden={now !== 'data'}><People callIn={callIn} rooms={rooms} me={person} /></div>}
      </main>
    </>
  )
}

function Office({ room, demo, canChange, running, setRunning, onRooms, page, onPage, ask, onAsked, question, onQuestion, onItem }) {
  const call = useCallback((path, options) => callIn(room, path, options), [room])
  const canvas = useRef(null)
  const office = useRef(null)
  const [team, setTeam] = useState({})
  const [runs, setRuns] = useState(0)
  const [combos, setCombos] = useState([])
  const [info, setInfo] = useState(null) // the loaded data, its words and the figure being watched
  const [task, setTask] = useState('')
  const [agents, setAgents] = useState(START)
  const [error, setError] = useState(null)
  const [empty, setEmpty] = useState(false)
  const [floor, setFloor] = useState('work')
  const [sign, setSign] = useState(null)
  const [marks, setMarks] = useState(null) // how earlier forecasts turned out
  const [notes, setNotes] = useState(null) // what the research floor found for this item
  const asked = useRef(0)

  const loadCombos = () =>
    call('/analysis/items').then(({ items }) => {
      const seen = items.map((r) => JSON.stringify([r.region, r.product]))
      setCombos(seen)
      setTask((t) => (seen.includes(t) ? t : seen[0] ?? ''))
    }).catch((e) => setError(e.message))

  useEffect(() => {
    call('/team').then(({ agents: list, rooms, demo: isDemo }) => {
      setTeam(Object.fromEntries(list.map((a) => [a.id, a])))
      setSign(rooms.find((r) => r.key === room))
      onRooms(rooms, isDemo)
    }).catch((e) => setError(e.message))
    call('/data').then((d) => { setInfo(d); loadCombos() })
      .catch((e) => (e.status === 404 ? setEmpty(true) : setError(e.message)))
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { if (info) call('/forecasts/marked').then(setMarks).catch(() => {}) }, [info, runs]) // eslint-disable-line react-hooks/exhaustive-deps

  function newData(next) {
    setInfo(next)
    setEmpty(false)
    setNotes(null)
    office.current.reset()
    office.current.board(null)
    setAgents(START)
    setError(null)
    loadCombos()
  }

  useEffect(() => {
    if (!Object.keys(team).length) return undefined
    office.current = createOffice(canvas.current, Object.keys(team), setFloor, sign)
    office.current.names(Object.fromEntries(Object.values(team).map((a) => [a.id, a.name])))
    return () => office.current.stop()
  }, [team])

  const has = (...keys) => keys.every((k) => info?.measures.some((x) => x.key === k))
  const hasSteps = Boolean(team.marketer) && has('visits', 'baskets', 'checkouts', 'orders')
  const hasTrips = Boolean(team.operations) && has('trips')
  const set = (id, status, data = null) => setAgents((a) => ({ ...a, [id]: { status, data } }))

  // The character works for as long as its real request takes.
  async function work(id, speech, done, request) {
    set(id, 'working')
    office.current.working(id, speech)
    try {
      const [data] = await Promise.all([request(), wait(MIN_VISIBLE_MS)])
      set(id, 'done', data)
      office.current.done(id, done(data))
      return data
    } catch (e) {
      set(id, 'error')
      office.current.error(id, 'I hit a problem')
      throw e
    }
  }

  // Netra checks everything, then gives the team the most urgent one.
  async function review() {
    await start(async (floor) => {
      let checked
      const found = await work('manager', 'Checking everything', (d) => (!d.pick ? 'Nothing big enough' : d.pick.status === 'better' ? 'Good news to study!' : 'Found one!'),
        () => call('/manager/review'))
      if (found.pick) {
        const { region, product } = found.pick
        setTask(JSON.stringify([region, product]))
        await floor.handOff('manager', 'data')
        checked = await solve(floor, region, product)
      }
      if (hasSteps) {
        await floor.handOff('manager', 'marketer')
        await work('marketer', 'Finding where people stop', () => 'One thing to try!', () => call('/specialist/marketer/plan'))
      }
      if (hasTrips) {
        await floor.handOff('manager', 'operations')
        await work('operations', 'Checking cancelled and late', () => 'One thing to check!', () => call('/specialist/operations/plan'))
      }
      await finish(floor, checked)
    })
  }

  // Last of all, the analyst turns the checked work into one page.
  async function finish(floor, found = {}) {
    if (!team.analyst) return
    call('/whole?log=true').catch(() => {}) // Netra's joined report. It is shown on the Report page, and never stops the review
    await floor.handOff('manager', 'analyst')
    await work('analyst', 'Finishing the report', () => 'Report is ready!', () => call('/analyst/report', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(found),
    }))
  }

  // The person agrees to an action, or says how it went.
  async function act(agent, step, body = {}) {
    setError(null)
    setRunning(true)
    try {
      set(agent, 'done', await call(`/specialist/${agent}/${step}`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      }))
    } catch (e) {
      setError(e.message)
    } finally {
      setRunning(false)
      setRuns((n) => n + 1)
    }
  }
  const sellTo = async (target) => {
    try {
      setInfo(await call('/data/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ target }) }))
      set('marketer', 'done', await call('/specialist/marketer/plan'))
    } catch (e) {
      setError(e.message)
    }
  }

  async function start(job) {
    canvas.current.scrollIntoView({ block: 'center' }) // so you can watch them work
    setNotes(null)
    asked.current += 1
    setRunning(true)
    setError(null)
    setAgents(START)
    await office.current.gather()
    office.current.reset()
    office.current.board(null)
    try {
      await job(office.current)
    } catch (e) {
      setError(e.message)
    } finally {
      setRunning(false)
      setRuns((n) => n + 1)
    }
  }

  async function solve(floor, region, product) {
    const query = `?${new URLSearchParams({ region, product })}`
    const post = (body) => ({
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    })
    const figures = await work('data', 'Getting figures', () => 'Got them!', () => call(`/analysis/figures${query}`))
    floor.board({ pct: figures.pct_change, bad: figures.got_worse, name: info.measure.name, values: figures.weekly_series.map((w) => w.value) })

    const results = await Promise.allSettled([
      floor.handOff('data', 'investigator').then(() =>
        work('investigator', 'Looking for clues', () => 'Found it!', () => call(`/analysis/investigate${query}`))),
      floor.handOff('data', 'forecaster').then(() =>
        work('forecaster', 'Drawing the trend', (d) => (d.forecast == null ? 'Too little data' : show(d.forecast, info.measure, false)),
          () => call(`/analysis/forecast${query}`))),
    ])
    const failed = results.find((r) => r.status === 'rejected')
    if (failed) throw failed.reason
    let [investigation, forecast] = results.map((r) => r.value)

    const toDecision = floor.handOff('forecaster', 'decision')
    const inspect = async () => {
      await floor.handOff('investigator', 'checker')
      return work('checker', 'Checking figures', (d) => (d.passed ? 'All correct!' : 'Found a problem'),
        () => call('/analysis/check', post({ region, product, investigation })))
    }
    let check = await inspect()
    if (!check.passed) { // sent back once to be corrected
      await floor.handOff('checker', 'investigator')
      const again = `${query}&${new URLSearchParams(check.problems.map((p) => ['untraced', p]))}`
      investigation = await work('investigator', 'Correcting it', () => 'Fixed it!', () => call(`/analysis/investigate${again}`))
      check = await inspect()
    }
    await Promise.all([toDecision, floor.handOff('checker', 'decision')])
    const decision = await work('decision', 'Weighing it up', () => 'Decided!',
      () => call('/analysis/decide', post({ region, product, investigation, forecast })))

    await floor.handOff('decision', 'manager')
    const report = await call('/manager/report', post({ region, product, decision, check }))
    setAgents((a) => ({ ...a, manager: { status: 'done', data: { ...a.manager.data, report } } }))
    floor.done('manager', 'Report ready!')
    askResearch(query)
    if (team.planner) {
      await floor.handOff('manager', 'planner')
      await work('planner', 'Asking what if', (d) => (d.suggestion ? 'Worth fixing!' : 'All good here'), () => call(`/planner/worth${query}`))
    }
    return { region, product, investigation, decision }
  }

  // The research floor adds what was happening outside. The team does not wait for it.
  async function askResearch(query) {
    const mine = asked.current
    const [season, sector, voice] = (await Promise.allSettled(
      [`/research/season${query}`, `/research/sector${query}`, '/research/reviews'].map((p) => call(p)),
    )).map((r) => r.value)
    if (mine === asked.current) setNotes({ season, sector, voice })
  }

  const runTask = (item = task) => {
    const [region, product] = JSON.parse(item)
    return start(async (floor) => finish(floor, await solve(floor, region, product)))
  }

  // Sent here from the Today page: start on that item as soon as the team is in the room.
  useEffect(() => {
    if (!ask || running || !info || !office.current || !combos.length) return
    onAsked()
    if (!combos.includes(ask.item)) return
    setTask(ask.item)
    runTask(ask.item)
  }, [ask, info, combos, team]) // eslint-disable-line react-hooks/exhaustive-deps

  const who = (id, fallback) => ({
    name: team[id] ? `${team[id].name}, ${team[id].title}` : fallback, role: team[id]?.job, ...agents[id],
  })
  const m = info?.measure
  const each = m?.how === 'sum' ? ' a week' : ''
  const { manager, data, investigator, forecaster, checker, decision, marketer, operations } = agents
  return (
    <>
      <div className="view" hidden={page !== 'data'}>
        <h1>Your data</h1>
        <p className="sub">Add a new week, see earlier versions and keep a backup.</p>
        <DataBar demo={demo} call={call} busy={running} info={info} onChange={newData} />
      </div>
      {error && <p className="error view" role="alert">{error}</p>}

      <div className="view" hidden={page !== 'report'}>
        {page === 'report' && <Whole call={call} refresh={runs} demo={demo} canChange={canChange} onPage={onPage} />}
        {team.analyst && <Report person={team.analyst} state={agents.analyst} show={show} />}
        {agents.analyst.status === 'idle' && <div className="card-buttons"><button className="primary" onClick={() => onPage('team')}>Go to your team</button></div>}
      </div>

      <div className="view" hidden={page !== 'ask'}>
        {team.answerer && <Ask person={team.answerer} call={call} info={info} empty={empty && !info} running={running} office={office} Chart={Chart} first={question} onFirst={onQuestion}
          onDone={() => setRuns((n) => n + 1)} onLook={onItem} onPage={onPage} />}
      </div>

      <div className="view" hidden={page !== 'whatif'}>
        {team.planner && info && combos.length > 0
          ? <WhatIf person={team.planner} state={agents.planner} call={call} info={info} combos={combos} picked={task} show={show} />
          : <p className="empty">Add some figures first. Then you can ask what would happen if they changed.</p>}
      </div>

      {page === 'customers' && <div className="view"><Customers call={call} room={room} demo={demo} running={running} canChange={canChange} /></div>}

      <div className="view" hidden={page !== 'team'}>
      {info && <p className="mode">Working on <strong>{info.name}</strong>{info.weeks && `, ${info.weeks} weeks`}. <button className="plain" onClick={() => onPage('data')}>Change the data</button></p>}
      <div className="controls">
        <button className="primary" onClick={review} disabled={running || !task || !info}>
          {running ? 'Agents working…' : "Start today's review"}
        </button>
        <span className="or">or ask about</span>
        <select aria-label="Ask about" value={task} onChange={(e) => setTask(e.target.value)} disabled={running}>
          {combos.map((c) => {
            const [r, p] = JSON.parse(c)
            return <option key={c} value={c}>{label(p, r)}</option>
          })}
        </select>
        <button onClick={() => runTask()} disabled={running || !task || !info}>Give task</button>
      </div>

      {empty && !info && <div className="empty"><p>This team has no figures yet.</p><button className="primary" onClick={() => onPage('data')}>Add a file</button></div>}

      <Scene canvas={canvas} office={office} view={floor} label="Virtual office." />

      {agents.analyst.data && <div className="ready"><p><strong>The report is ready.</strong> {agents.analyst.data.headline}</p><button className="primary" onClick={() => onPage('report')}>Open the report</button></div>}

      <div className="cards">
        <AgentCard {...who('manager', 'Manager')}>
          {manager.data?.report && (
            <div className="report">
              <h3>{manager.data.report.headline}</h3>
              <p>{manager.data.report.needs_you}</p>
              <p className="mode">
                {manager.data.report.confidence} confidence. {manager.data.report.figures} The decision is yours.
              </p>
            </div>
          )}
          {manager.data?.counts && (
            <>
              <p>
                {manager.data.checked} checked: {manager.data.counts.urgent} urgent, {manager.data.counts.watch} to watch,{' '}
                {manager.data.counts.steady} steady, {manager.data.counts.better} better.{' '}
                {manager.data.skipped > 0 && `${manager.data.skipped} had too little to compare. `}{manager.data.reason}
              </p>
              {manager.data.problems.length > 1 && (
                <ol>
                  {manager.data.problems.map((f) => (
                    <li key={`${f.product}|${f.region}`}>
                      {label(f.product, f.region)}: {signed(f.pct_change)}% ({f.change < 0 ? 'down' : 'up'} {show(Math.abs(f.change), m)}{each})
                    </li>
                  ))}
                </ol>
              )}
            </>
          )}
        </AgentCard>
        <AgentCard {...who('data', 'Data')}>
          <p>
            <strong>{signed(data.data?.pct_change)}%</strong> from {m && show(data.data?.average_before ?? 0, m)} to{' '}
            {m && show(data.data?.average_now ?? 0, m)}{each} on average.
            {data.data?.weeks_missing > 0 && ` ${data.data.weeks_missing} ${data.data.weeks_missing === 1 ? 'week has' : 'weeks have'} no usable figure.`}
          </p>
          {data.data && m && <Chart series={data.data.weekly_series} m={m} />}
        </AgentCard>
        <AgentCard {...who('investigator', 'Investigator')}>
          <p>{shortDates(investigator.data?.explanation)}</p>
        </AgentCard>
        <AgentCard {...who('forecaster', 'Forecaster')}>
          <p>
            {forecaster.data?.forecast == null
              ? forecaster.data?.reason
              : <>Next week: <strong>{show(forecaster.data.forecast, m)}</strong>. {forecaster.data.warning}
                {forecaster.data.tested_on_weeks > 0 && <span className="mode"> Method: {forecaster.data.method}. Tested on {forecaster.data.tested_on_weeks} past weeks, it was out by {forecaster.data.average_miss_pct}% on average.</span>}</>}
          </p>
          {marks && (marks.checked > 0
            ? <>
              <p className="mode">My record: {marks.checked} earlier {marks.checked === 1 ? 'forecast has' : 'forecasts have'} now been marked{marks.miss_pct != null && <>, out by <strong>{marks.miss_pct}%</strong> overall</>}.</p>
              <ul className="track">{marks.latest.slice(0, 3).map((x) => <li key={x.week + x.region + x.product}>{shortDates(x.week)}, {label(x.product, x.region)}: I said {show(x.forecast, m)}, it was {show(x.real, m)}.</li>)}</ul>
            </>
            : <p className="mode">I keep this forecast and mark it when you add the real week.</p>)}
        </AgentCard>
        <AgentCard {...who('checker', 'Checker')}>
          <p>
            {checker.data?.passed
              ? `All ${checker.data.figures_checked} figures match the data.`
              : `Could not trace: ${checker.data?.problems.join(', ')}.`}
          </p>
        </AgentCard>
        <AgentCard {...who('decision', 'Decision')}>
          <p>{decision.data?.recommendation}</p>
          {decision.data?.key_risk && <p className="mode">Risk: {decision.data.key_risk}</p>}
        </AgentCard>
        {team.marketer && <AgentCard {...who('marketer', 'Marketing')} idle={hasSteps ? null : 'Not needed for this data. Works with weekly website visits, baskets, checkouts and orders.'}>
          {marketer.data?.suggestion && <ActionCard demo={demo} plan={marketer.data} busy={running} act={(...a) => act('marketer', ...a)} sellTo={sellTo} />}
        </AgentCard>}
        {team.operations && <AgentCard {...who('operations', 'Operations')} idle={hasTrips ? null : 'Not needed for this data. Works with weekly trips, cancelled trips and late pickups.'}>
          {operations.data?.suggestion && <ActionCard demo={demo} plan={operations.data} busy={running} act={(...a) => act('operations', ...a)} />}
        </AgentCard>}
      </div>
      {notes && (
        <section className="research-notes">
          <h2>From the research floor</h2>
          {notes.season && <div><h3>Ritu, Season and Events</h3><SeasonNote note={notes.season} /></div>}
          {notes.sector && <div><h3>Khoj, Sector Research</h3><SectorNote note={notes.sector} /></div>}
          {notes.voice && <div><h3>Bhavna, Customer Voice</h3><VoiceNote note={notes.voice} /></div>}
        </section>
      )}
      <DailyLog call={call} refresh={runs} />

      <p className="foot">Looks at the latest 12 weeks. Changes compare the average of the latest 4 weeks with the 4 weeks before (fewer if the history is short).</p>
      </div>
    </>
  )
}
