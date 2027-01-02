// The senior data analyst's one page: four numbers, two charts, and what to do next.
// All words and figures come from the API, already checked. Nothing is worked out here.
const LABEL = { idle: 'Idle', working: 'Working', done: 'Done', error: 'Error' }
const day = (d, month = 'long') => new Date(`${d}T12:00`).toLocaleDateString('en-GB', { day: 'numeric', month })
const words = (s) => s?.replace(/\d{4}-\d\d-\d\d/g, (d) => day(d))
const signed = (n) => `${n > 0 ? '+' : ''}${n}%`
const TONE = { better: 'Better', worse: 'Worse' }

function Tile({ label, value, change, tone, note }) {
  return (
    <div className="tile">
      <span className="tile-label">{label}</span>
      <strong>{value}</strong>
      {change != null && <span className={`delta ${tone}`}>{change > 0 ? '▲' : change < 0 ? '▼' : ''} {signed(change)} {TONE[tone]}</span>}
      <span className="tile-note">{note}</span>
    </div>
  )
}

function Weeks({ series, forecast, show, name }) {
  const all = [...series.map((w) => ({ ...w, name: day(w.date, 'short') })), ...(forecast == null ? [] : [{ value: forecast, name: 'Next', next: true }])]
  const max = Math.max(...all.map((w) => w.value)) || 1
  const top = series.reduce((a, b) => (b.value > a.value ? b : a)), low = series.reduce((a, b) => (b.value < a.value ? b : a))
  // Label the forecast, the highest and the lowest week, unless two labels would sit on top of each other.
  const labelled = []
  for (const i of [forecast == null ? -1 : all.length - 1, series.indexOf(top), series.indexOf(low)]) {
    if (i >= 0 && !labelled.some((j) => Math.abs(i - j) < 2 && Math.abs(all[i].value - all[j].value) / max < 0.14)) labelled.push(i)
  }
  return (
    <div className="weeks" role="img" aria-label={`${name} each week: ${all.map((w) => `${w.name} ${show(w.value)}`).join(', ')}`}>
      {all.map((w, i) => (
        <div className="week" key={w.name + i} tabIndex={0} data-tip={`${w.next ? 'Next week, forecast' : `Week of ${day(w.date)}`}: ${show(w.value)}`}>
          <span className="week-value">{labelled.includes(i) ? show(w.value, false) : '\u00a0'}</span>
          <div className={w.next ? 'week-bar next' : 'week-bar'} style={{ height: `${Math.max(1, (w.value / max) * 110)}px` }} />
          <span className="week-name">{all.length <= 7 || (all.length - 1 - i) % 2 === 0 ? w.name : '\u00a0'}</span>
        </div>
      ))}
    </div>
  )
}

function Moves({ moves, show, each }) {
  const max = Math.max(...moves.map((x) => Math.abs(x.change))) || 1
  return (
    <ul className="moves">
      {moves.map((x) => (
        <li key={x.name} title={`${x.name}: ${x.change < 0 ? 'down' : 'up'} ${show(Math.abs(x.change))}${each} (${signed(x.pct)})`}>
          <span className="move-name">{x.name}</span>
          <span className="move-track"><i className={`${x.change < 0 ? 'down' : 'up'} ${x.tone}`} style={{ width: `${(Math.abs(x.change) / max) * 50}%` }} /></span>
          <span className="move-value">{x.change < 0 ? '−' : '+'}{show(Math.abs(x.change), false)} <small>({signed(x.pct)})</small></span>
        </li>
      ))}
    </ul>
  )
}

export default function Report({ person, state, show }) {
  const { status, data: r } = state
  const each = r?.measure.how === 'sum' ? ' a week' : ''
  const say = (v, unit) => show(v, r.measure, unit)
  const save = () => {
    const title = document.title
    document.title = `Report ${r.source} ${r.totals.to}`.replace(/[^\w ().-]/g, ' ') // the name offered for the PDF
    window.print()
    document.title = title
  }
  return (
    <section className={`page status-${status}`} aria-label="Report and dashboard">
      <header>
        <div>
          <h2>{r ? `${r.measure.name}: report and dashboard` : 'Report and dashboard'}</h2>
          <p className="mode">
            {person ? `By ${person.name}, ${person.title}` : ''}
            {r && ` for ${r.source}. ${day(r.totals.from)} to the week of ${new Date(`${r.totals.to}T12:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })}.`}
          </p>
        </div>
        <div className="page-actions">
          {r && <button onClick={save}>Save as PDF</button>}
          <span className={`pill status-${status}`} role="status">{LABEL[status]}</span>
        </div>
      </header>
      {!r && <p className="mode">{status === 'error' ? 'The report was not released. The reason is shown above.' : "No report yet. Go to your team and start today's review. When the figures are checked, the report appears here."}</p>}
      {r && (
        <>
          <p className="headline">{r.headline}</p>
          {r.detail && <p>{r.detail}</p>}
          <div className="tiles">{r.tiles.map(({ key, ...t }) => <Tile key={key} {...t} />)}</div>
          <div className="charts">
            <figure>
              <figcaption>{r.measure.name} each week, and next week&apos;s forecast</figcaption>
              <Weeks series={r.totals.series} forecast={r.forecast.forecast} show={say} name={r.measure.name} />
              <p>{words(r.weekly_note)}</p>
            </figure>
            <figure>
              <figcaption>What went up or down{each && ', average a week'}</figcaption>
              {r.moves.length > 0 && <>
                <Moves moves={r.moves} show={say} each={each} />
                <p className="key"><i className="better" /> Better <i className="worse" /> Worse</p>
              </>}
              <p>{r.moves_note} {r.unrecorded}</p>
            </figure>
          </div>
          <div className="findings">
            <div><h3>What the team looked into{r.about && `: ${r.about}`}</h3><p>{words(r.why)}</p></div>
            <div><h3>What to do next</h3><ul>{r.next.map((x) => <li key={x}>{x}</li>)}</ul>{r.worth && <p>{r.worth.worth}</p>}</div>
            <div><h3>How sure we are <span className={`badge ${r.sure.level}`}>{r.sure.level} confidence</span></h3><p>{r.sure.text}</p></div>
          </div>
          <details className="no-print">
            <summary>See the weekly figures as a table</summary>
            <div className="scroll"><table className="steps"><thead><tr><th>Week starting</th><th>{r.measure.name}</th></tr></thead>
              <tbody>{r.totals.series.map((w) => <tr key={w.date}><th scope="row">{day(w.date)}</th><td>{say(w.value)}</td></tr>)}</tbody></table></div>
          </details>
          <p className="mode">
            Satya checked {r.figures_checked} figures on this page against the data. {r.left_out} {r.sample && 'This is example data. '}{r.private && 'Private: please share with care. '}The final decision is yours.
          </p>
        </>
      )}
    </section>
  )
}
