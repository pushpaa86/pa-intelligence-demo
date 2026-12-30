import { useEffect, useRef, useState } from 'react'
import AgentCard from './AgentCard.jsx'
import DailyLog from './DailyLog.jsx'
import { SeasonNote, SectorNote, VoiceNote } from './ResearchNotes.jsx'
import { readFile } from './DataBar.jsx'
import Scene from './Scene.jsx'
import { useFloor } from './useFloor.js'

// The research team looks outside one business at a time: holidays, weather, official figures and reviews.
export default function ResearchFloor({ callIn, rooms, running, setRunning, onRooms, demo }) {
  const f = useFloor('research', ['season', 'voice', 'sector'], { callIn, onRooms, setRunning })
  const { agents, error, setError, who } = f
  const input = useRef(null)
  const teams = rooms.filter((r) => !['research', 'quality'].includes(r.key))
  const [chosen, setTarget] = useState(null)
  const target = chosen ?? teams[0]?.key
  const [topic, setTopic] = useState(null)
  const ask = (path, options) => callIn(target, path, options)

  useEffect(() => {
    if (!target) return undefined
    let current = true
    setTopic(null)
    f.reset()
    setError(null)
    ask('/research/topic').then((t) => current && setTopic(t)).catch((e) => current && setError(e.message))
    return () => { current = false }
  }, [target]) // eslint-disable-line react-hooks/exhaustive-deps

  function start() {
    const jobs = []
    if (topic.pick) {
      const query = `?${new URLSearchParams({ region: topic.pick.region, product: topic.pick.product })}`
      jobs.push(() => f.work('season', 'Checking the calendar', 'Found the week!', () => ask(`/research/season${query}`)))
      jobs.push(() => f.work('sector', 'Reading ONS figures', 'Compared it!', () => ask(`/research/sector${query}`)))
    }
    if (topic.reviews) jobs.push(() => f.work('voice', 'Reading reviews', 'I hear them!', () => ask('/research/reviews')))
    f.run(jobs)
  }

  async function send(path, body) {
    setError(null)
    try {
      await ask(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
      setTopic(await ask('/research/topic'))
      f.set('voice', 'idle')
    } catch (e) {
      setError(e.message)
    }
  }
  async function pick(e) {
    const file = e.target.files[0]
    e.target.value = ''
    if (!file) return
    if (file.size > 10_000_000) { setError('The file is too large. Please keep it under 10 MB.'); return }
    send('/research/reviews', { name: file.name.replace(/\.(csv|xlsx)$/i, ''), ...(await readFile(file)) })
  }

  return (
    <>
      <div className="databar">
        <div className="databar-buttons">
          <label>Research for{' '}
            <select value={target ?? ''} disabled={running} onChange={(e) => setTarget(e.target.value)}>
              {teams.map((r) => <option key={r.key} value={r.key}>{r.name}</option>)}
            </select>
          </label>
          {!demo && <button onClick={() => input.current.click()} disabled={running}>Upload reviews</button>}
          <input ref={input} type="file" accept=".csv,.xlsx,text/csv" onChange={pick} hidden aria-label="Reviews file" />
          {!demo && target === 'practice' && <button onClick={() => send('/research/reviews/sample', {})} disabled={running}>Use example reviews</button>}
        </div>
        {topic && (
          <p>
            {topic.pick ? <>Topic: <strong>{topic.pick.label}</strong>, {topic.measure.toLowerCase()} {topic.pick.pct_change > 0 ? '+' : ''}{topic.pick.pct_change}%.</> : 'Nothing changed enough to research.'}
            {' '}{topic.reviews ? <>Reviews: {topic.reviews}.</> : 'No reviews yet.'}
          </p>
        )}
        <p className="mode">Private figures and reviews stay in the app. Only a town&apos;s position and dates are sent, to look up the weather.</p>
      </div>

      <div className="controls">
        <button className="primary" onClick={start} disabled={running || !(topic?.pick || topic?.reviews)}>
          {running ? 'Agents working…' : 'Start research'}
        </button>
      </div>
      {error && <p className="error" role="alert">{error}</p>}

      <Scene canvas={f.canvas} office={f.office} view={f.view} label="Research floor." />

      <div className="cards three">
        <AgentCard {...who('season')}>{agents.season.data && <SeasonNote note={agents.season.data} />}</AgentCard>
        <AgentCard {...who('voice')} idle={topic && !topic.reviews ? demo ? 'No reviews for this example. The clothes website has some.' : 'Waiting for reviews. Upload a file with a review column, and a rating column if you have one.' : null}>
          {agents.voice.data && <VoiceNote note={agents.voice.data} />}
        </AgentCard>
        <AgentCard {...who('sector')}>{agents.sector.data && <SectorNote note={agents.sector.data} />}</AgentCard>
      </div>
      <DailyLog call={(path) => callIn('research', path)} refresh={f.runs} />
    </>
  )
}
