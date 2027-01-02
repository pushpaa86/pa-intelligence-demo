import { useState } from 'react'

// Every kind of business the app has words for. `example` is the example file that fits it, if there is one.
export const SECTORS = [
  { key: 'retail', name: 'Shop', text: 'Products and sales', example: 'shop' }, { key: 'transport', name: 'Taxi or transport', text: 'Trips, fares, late pickups', example: 'taxi' },
  { key: 'health', name: 'Clinic or hospital', text: 'Waiting times, appointments', example: 'hospital' }, { key: 'website', name: 'Website', text: 'Visits, baskets, orders', example: 'website' },
  { key: 'social', name: 'Instagram or YouTube', text: 'Reels, views, followers' }, { key: 'food', name: 'Restaurant or café', text: 'Takings, covers, waste' },
  { key: 'trades', name: 'Builder or trades', text: 'Jobs, quotes, late jobs' }, { key: 'office', name: 'Office or services', text: 'Fees, clients, unpaid invoices' },
  { key: 'beauty', name: 'Salon or barber', text: 'Bookings and no-shows' }, { key: 'gym', name: 'Gym or sports club', text: 'Members and check-ins' },
  { key: 'hotel', name: 'Hotel or lets', text: 'Nights, income, cancellations' }, { key: 'education', name: 'School or training', text: 'Enrolments and attendance' },
  { key: 'delivery', name: 'Delivery', text: 'Parcels, late and failed' }, { key: 'factory', name: 'Factory', text: 'Output, faults, stops' },
  { key: 'property', name: 'Estate agent', text: 'Viewings, lets, empty days' }, { key: 'charity', name: 'Charity', text: 'Donations, people helped' }, { key: 'farm', name: 'Farm', text: 'Harvest, income, losses' },
]
const list = (words) => words.map((w) => w.toLowerCase()).join(', ').replace(/, ([^,]*)$/, ' and $1')

// Type any business. The app says what it would watch, and gives a file to fill in.
export function OtherBusiness({ onFound, title = 'Another business? Tell us what it is' }) {
  const [text, setText] = useState('')
  const [found, setFound] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  async function look(e) {
    e.preventDefault()
    const business = text.trim()
    if (business.length < 2) return
    setBusy(true)
    setError(null)
    try {
      const res = await fetch('/api/data/business', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ business }) })
      if (!res.ok) throw new Error()
      const r = { ...(await res.json()), business }
      setFound(r)
    } catch {
      setError('That did not work. Please try again in a minute.')
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="other">
      <form className="other-box" onSubmit={look}>
        <input aria-label={title} placeholder="For example: bakery, dog grooming, museum" maxLength={60} value={text} onChange={(e) => { setText(e.target.value); setFound(null) }} />
        <button disabled={busy || text.trim().length < 2}>{onFound ? 'Use this' : 'Show me'}</button>
      </form>
      {error && <p className="error" role="alert">{error}</p>}
      <div aria-live="polite">{found && <Watch found={found} onFound={onFound} />}</div>
    </div>
  )
}

export function Watch({ found, onFound }) {
  const social = found.sector === 'social'
  return (
    <div className="panel">
      <h3>{found.business}</h3>
      <p>{found.known
        ? <>{!found.exact && <>This is closest to <strong>{found.label}</strong>. </>}The team would watch {list(found.watch)}{found.place && `, for each ${found.item} and ${found.place}`}.</>
        : <>We have no ready-made list for this one, and that is fine. The team can watch <strong>any number you count each week</strong>, such as sales, bookings, visitors or complaints.</>}</p>
      <div className="card-buttons">
        {onFound && <button className="primary" onClick={() => onFound(found)}>Carry on</button>}
        {!social && <a className="button" href={`/api/data/template/${found.sector}`} download>Get a file to fill in</a>}
      </div>
    </div>
  )
}
