const LABEL = { idle: 'Idle', working: 'Working', done: 'Done', error: 'Error' }

export default function AgentCard({ name, role, status, data, idle, children }) {
  return (
    <section className={`agent-card status-${status}`} aria-label={name}>
      <header>
        <div>
          <h2>{name}</h2>
          <p className="role">{role}</p>
        </div>
        <span className={`pill status-${status}`} role="status">{LABEL[status]}</span>
      </header>
      {data ? children : idle && <p className="mode">{idle}</p>}
      {data?.confidence && <span className={`badge ${data.confidence}`}>{data.confidence} confidence</span>}
      {data?.mode && <p className="mode">{data.mode}</p>}
    </section>
  )
}
