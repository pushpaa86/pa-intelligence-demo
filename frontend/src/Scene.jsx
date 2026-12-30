// The office picture, with buttons for its two floors.
export default function Scene({ canvas, office, view, label }) {
  return (
    <>
      <div className="floors" role="group" aria-label="Part of the office">
        {[['work', 'Work floor'], ['break', 'Break floor']].map(([key, name]) => (
          <button key={key} aria-pressed={view === key} onClick={() => office.current?.floor(key)}>{name}</button>
        ))}
      </div>
      <canvas ref={canvas} className="office" role="img" aria-label={`${label} Each agent's status is shown in the cards below.`} />
    </>
  )
}
