import { useEffect } from 'react'
import AgentCard from './AgentCard.jsx'
import DailyLog from './DailyLog.jsx'
import Scene from './Scene.jsx'
import { useFloor } from './useFloor.js'

const WORD = { pass: 'Passed', warn: 'Look at this', fail: 'Failed' }
const ORDER = { fail: 0, warn: 1, pass: 2 }
const when = (s) => new Date(s).toLocaleString('en-GB', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' })

// Pariksha gives the other agents files whose right answer is known.
export default function QualityFloor({ callIn, running, setRunning, onRooms }) {
  const f = useFloor('quality', ['tester'], { callIn, onRooms, setRunning })
  const report = f.agents.tester.data
  const show = (r) => f.office.current?.board({ title: `${r.count.pass} passed`, sub: r.count.fail ? `${r.count.fail} failed` : r.count.warn ? `${r.count.warn} to look at` : 'All good', bad: r.count.fail > 0 })

  useEffect(() => { // the first visit each day runs the tests; later visits show that report
    callIn('quality', '/quality/report').then((r) => f.set('tester', 'done', r)).catch((e) => f.setError(e.message))
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const start = () => f.run([async () => show(await f.work('tester', 'Testing everyone', 'Report ready!',
    () => callIn('quality', '/quality/run', { method: 'POST' })))])

  return (
    <>
      <div className="controls">
        <button className="primary" onClick={start} disabled={running}>{running ? 'Testing…' : 'Test the team now'}</button>
        <span className="or">She also tests once a day, the first time this floor is opened.</span>
      </div>
      {f.error && <p className="error" role="alert">{f.error}</p>}
      <Scene canvas={f.canvas} office={f.office} view={f.view} label="Quality floor." />

      <div className="cards">
        <AgentCard {...f.who('tester')} idle="Getting today's report.">
          {report && (
            <>
              <p><strong>{report.summary}</strong></p>
              <ul className="checks">
                {[...report.checks].sort((a, b) => ORDER[a.status] - ORDER[b.status]).map((c) => (
                  <li key={c.name}>
                    <span className={`badge ${{ pass: 'high', warn: 'medium', fail: 'low' }[c.status]}`}>{WORD[c.status]}</span>
                    <div><strong>{c.name}</strong><p>{c.detail}</p></div>
                  </li>
                ))}
              </ul>
              <p className="mode">Tested on {when(report.when)}.</p>
              {report.history.length > 1 && (
                <details>
                  <summary>Earlier reports ({report.history.length - 1})</summary>
                  <ul>{report.history.slice(1).map((h) => <li key={h.when}>{when(h.when)}: {h.pass} passed, {h.warn} to look at, {h.fail} failed</li>)}</ul>
                </details>
              )}
            </>
          )}
        </AgentCard>
      </div>
      <DailyLog call={(path) => callIn('quality', path)} refresh={f.runs + (report ? 1 : 0)} />
    </>
  )
}
