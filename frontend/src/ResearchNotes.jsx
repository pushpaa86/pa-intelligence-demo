const dates = (s) => s?.replace(/\d{4}-\d\d-\d\d/g, (d) =>
  new Date(`${d}T12:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' }))

const Notes = ({ notes = [] }) => notes.map((n) => <p className="mode" key={n}>{n}</p>)

export function SeasonNote({ note }) {
  const w = note.weather
  return (
    <div className="note">
      <p>{dates(note.summary)}</p>
      <p><strong>Coming up:</strong> {dates(note.plan)}</p>
      {w && <p className="mode">Weather in {note.town} that week: {w.rain_mm} mm of rain (usual {w.usual_rain_mm}) and {w.day_temp}°C by day (usual {w.usual_day_temp}).</p>}
      <Notes notes={note.notes} />
      <p className="mode">Sources: {note.sources.join('. ')}.</p>
    </div>
  )
}

export function SectorNote({ note }) {
  return (
    <div className="note">
      <p>{note.summary}</p>
      {note.sector_change_year != null && <p className="mode">Over a year, the official figure changed {note.sector_change_year > 0 ? '+' : ''}{note.sector_change_year}%.</p>}
      <Notes notes={note.notes} />
      {note.sources.map((s) => <p className="mode" key={s.url}>Source: <a href={s.url} target="_blank" rel="noreferrer">{s.name}</a></p>)}
    </div>
  )
}

export function VoiceNote({ note }) {
  return (
    <div className="note">
      <p>{note.summary}</p>
      <div className="mood" aria-hidden="true">
        {['positive', 'neutral', 'negative'].map((k) => <span key={k} className={k} style={{ width: `${note.share[k]}%` }} />)}
      </div>
      {note.complaints.length > 0 && (
        <>
          <p><strong>Complaints:</strong></p>
          <ul>{note.complaints.map((c) => <li key={c.theme}>{c.theme} ({c.reviews}){c.quote && <>: <q>{c.quote}</q></>}</li>)}</ul>
        </>
      )}
      {note.praise.length > 0 && <p><strong>People like:</strong> {note.praise.map((c) => `${c.theme} (${c.reviews})`).join(', ')}</p>}
      {note.fix && <p><strong>Fix first:</strong> {note.fix}</p>}
      {note.checked && <p className="mode">Checked against star ratings: right on {note.checked.right_pct}% of {note.checked.reviews} clear reviews.</p>}
      <Notes notes={note.notes} />
      <p className="mode">From: {note.name}.</p>
    </div>
  )
}
