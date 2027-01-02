import { useEffect, useRef, useState } from 'react'
import AgentCard from './AgentCard.jsx'
import DailyLog from './DailyLog.jsx'
import Scene from './Scene.jsx'
import { readFile } from './DataBar.jsx'
import { useFloor } from './useFloor.js'

const n = (v) => Math.round(v).toLocaleString('en-GB')
const day = (s) => new Date(s).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
const WORD = { clear: ['high', 'Clear'], maybe: ['medium', 'Maybe'], none: ['', 'No clear difference'] }
const KIND = { topic: 'Topic', length: 'Length', day: 'Day', time: 'Time', title: 'Caption' }
const RESULT = { doing: ['medium', 'Testing'], worked: ['high', 'It worked'], same: ['', 'No clear change'], worse: ['low', 'It did worse'] }
const post = (body) => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

function Test({ r, demo, busy, onTest }) {
  const t = r.test, s = r.suggestion
  if (t) return (
    <div className="report">
      <h3>{t.action} <span className={`badge ${RESULT[t.result][0]}`}>{RESULT[t.result][1]}</span></h3>
      <p>Started {day(t.started)}. {t.ready} of {t.needed} posts are ready to judge{t.made > t.ready && ` (${t.made - t.ready} more are too new or on another topic)`}.</p>
      {t.after != null && <p>Middle post since then: <strong>{n(t.after)} views</strong>. Before: {n(t.before)}.</p>}
      {t.result === 'doing' && <p className="mode">After {t.needed} posts, wait 2 days and add a new file. Then I compare.</p>}
      {!demo && <button disabled={busy} onClick={() => onTest(false)}>End this test</button>}
    </div>
  )
  return (
    <div className="report">
      <h3>{s.action}</h3>
      <p>{s.why}</p>
      {r.weak?.length > 0 && <p>Make fewer about {r.weak.map((w) => `"${w}"`).join(' and ')} for now: they clearly get fewer views.</p>}
      {!demo && !['more', 'open'].includes(s.kind) && <button className="primary" disabled={busy} onClick={() => onTest(true)}>Start this test</button>}
    </div>
  )
}

// Chitra's floor: one row for each post instead of one for each week.
export default function SocialFloor({ callIn, running, setRunning, onRooms, demo, part }) {
  const f = useFloor('social', ['social'], { callIn, onRooms, setRunning })
  const file = useRef(null)
  const [names, setNames] = useState([])
  const [platform, setPlatform] = useState('') // for the next file
  const [busy, setBusy] = useState(false)
  const [saved, setSaved] = useState(null)
  const r = f.agents.social.data
  const call = (path, options) => callIn('social', path, options)
  const fetchReport = async (which) => {
    const d = await call(`/social${which ? `?platform=${which}` : ''}`)
    setNames(d.platforms)
    return d.report
  }
  const load = (which) => fetchReport(which).then((x) => f.set('social', x ? 'done' : 'idle', x)).catch((e) => f.setError(e.message))
  useEffect(() => { load() }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const start = () => f.run([async () => {
    const d = await f.work('social', 'Studying every post', 'Found something!', () => fetchReport(r?.platform))
    if (d) f.office.current?.board({ title: n(d.middle), sub: 'Views, middle post' })
  }])
  async function change(job) {
    setBusy(true)
    setSaved(null)
    f.setError(null)
    try { await job() } catch (e) { f.setError(e.message) } finally { setBusy(false) }
  }
  async function pick(e) {
    const x = e.target.files[0]
    e.target.value = ''
    if (!x) return
    if (x.size > 10_000_000) { f.setError('The file is too large. Please keep it under 10 MB.'); return }
    change(async () => {
      const out = await call('/social/upload', post({ name: x.name.replace(/\.(csv|xlsx)$/i, ''), platform: platform || null, ...(await readFile(x)) }))
      setSaved(`${n(out.posts)} ${out.platform} posts added.`)
      await load(out.platform)
    })
  }
  const onTest = (go) => change(async () => { await call('/social/test', post({ platform: r.platform, start: go })); await load(r.platform) })
  const off = busy || running
  const rates = r?.rates ? Object.entries(r.rates).filter(([, x]) => x) : []
  const some = r?.topics?.some((t) => t.known > 0)
  return (
    <>
      <div hidden={part !== 'data'}>
        <h1>Your posts</h1>
        <p className="sub">Add the file that Instagram or YouTube gives you. Chitra reads it here. It is never sent to an outside AI.</p>
        {demo ? <p className="empty">This demo uses a made-up cooking page. Uploads are switched off here.</p> : (
          <div className="two">
            <div className="panel"><h2>Add a file</h2><p>CSV or Excel, one row for each post. It needs the date and the views. Topic, length, likes, saves and followers make the advice better.</p>
              <div className="databar-buttons">
                <select aria-label="Where the posts are from" value={platform} disabled={off} onChange={(e) => setPlatform(e.target.value)}><option value="">Work it out</option>{['Instagram', 'YouTube', 'TikTok', 'Facebook'].map((x) => <option key={x}>{x}</option>)}</select>
                <input ref={file} type="file" accept=".csv,.xlsx,text/csv" hidden onChange={pick} aria-label="Posts file" />
                <button className="primary" disabled={off} onClick={() => file.current.click()}>{busy ? 'Loading…' : 'Choose a file'}</button>
              </div>
              {saved && <p role="status"><strong>{saved}</strong></p>}</div>
            <div className="panel"><h2>Where to find it</h2><p><strong>Instagram:</strong> Meta Business Suite on a computer, then Insights, Content, Export data.</p><p><strong>YouTube:</strong> YouTube Studio, then Analytics, Advanced mode, the download arrow, CSV. Use the file called Table data.</p></div>
          </div>
        )}
        {f.error && <p className="error" role="alert">{f.error}</p>}
      </div>

      <div hidden={part !== 'team'}>
        <div className="controls">
          <button className="primary" onClick={start} disabled={off || !r}>{running ? 'Studying…' : 'Study my posts'}</button>
          {names.length > 1 && <label>Show <select value={r?.platform ?? ''} disabled={off} onChange={(e) => load(e.target.value)}>{names.map((x) => <option key={x}>{x}</option>)}</select></label>}
          {r && <span className="or">{r.name}, counted {day(r.counted)}</span>}
        </div>
        {f.error && <p className="error" role="alert">{f.error}</p>}
        {!r && !names.length && <p className="empty">There are no posts yet. Open <strong>Your data</strong> and add a file from Instagram or YouTube.</p>}
        <Scene canvas={f.canvas} office={f.office} view={f.view} label="Social media floor." />
        <div className="cards">
          <AgentCard {...f.who('social')} idle="Waiting for posts to study.">
            {r && <>
              <p><strong>{r.headline}</strong> Half of your posts get more than the middle one, and half get less.</p>
              <Test r={r} demo={demo} busy={off} onTest={onTest} />
              {r.next && <p>Next post: about half of your recent posts got between <strong>{n(r.next.low)} and {n(r.next.high)} views</strong>. I tested this kind of range on {r.next.tested} earlier posts, and {r.next.inside} landed inside. Views are hard to predict, so treat it as a guide.</p>}
              {rates.length > 0 && <p className="mode">On average: {rates.map(([k, x]) => `${x.value} ${x.name} for every ${x.per.toLocaleString('en-GB')} views`).join(', ')}.</p>}
            </>}
          </AgentCard>
        </div>
        {r?.settled > 0 && <>
          <section className="panel social-part"><h2>Your topics</h2>
            {r.topics.length ? <div className="scroll"><table><thead><tr><th scope="col">Topic</th><th scope="col">Posts</th><th scope="col">Middle post</th><th scope="col">Best post</th>{some && <><th scope="col">Likes per 100 views</th><th scope="col">New followers per 1,000 views</th></>}</tr></thead>
              <tbody>{r.topics.map((t) => <tr key={t.name}><th scope="row">{t.name}</th><td>{t.posts}</td><td>{n(t.middle)}</td><td>{n(t.best)}</td>{some && <><td>{t.likes ?? 'Not in file'}</td><td>{t.follows ?? 'Not in file'}</td></>}</tr>)}</tbody></table></div>
              : <p>Your file has no topics. Add a column called Topic, and I can tell you which one works best.</p>}
            {some && r.topics.some((t) => t.known < t.posts) && <p className="mode">Likes and followers are known for {r.topics.reduce((a, t) => a + t.known, 0)} of {r.topics.reduce((a, t) => a + t.posts, 0)} posts here.</p>}
          </section>
          <section className="panel social-part"><h2>What I compared</h2>
            <ul className="checks">{r.compared.filter((c) => c.verdict !== 'none').map((c) => <li key={c.kind + c.name}><span className={`badge ${WORD[c.verdict][0]}`}>{WORD[c.verdict][1]}</span>
              <div><strong>{KIND[c.kind]}: {c.name}</strong><p>{c.posts} posts, middle {n(c.middle)} views. The others: {n(c.middle_others)}. {c.note}</p></div></li>)}</ul>
            {r.compared.some((c) => c.verdict === 'none') && <details><summary>No clear difference ({r.compared.filter((c) => c.verdict === 'none').length})</summary><ul>{r.compared.filter((c) => c.verdict === 'none').map((c) => <li key={c.kind + c.name}>{KIND[c.kind]}: {c.name}, {n(c.middle)} against {n(c.middle_others)}</li>)}</ul></details>}
            <p className="mode">"Clear" means luck alone would almost never give a gap this big. It does not prove the cause, so test it. I left out {r.new} {r.new === 1 ? 'post' : 'posts'} under 2 days old{r.older > 0 && `, and ${r.older} older than 12 months`}.</p>
          </section>
          <section className="panel social-part"><h2>Your best posts</h2><ol>{r.top.map((t, i) => <li key={i}>{t.title}{t.topic && !t.title.startsWith(t.topic) && `, ${t.topic}`}: <strong>{n(t.views)} views</strong></li>)}</ol></section>
        </>}
        <DailyLog call={call} refresh={f.runs + (r ? 1 : 0)} />
      </div>
    </>
  )
}
