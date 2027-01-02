import { useEffect, useState } from 'react'

const when = (s) => new Date(s).toLocaleString('en-GB', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' })

// The connection to the owner's own shop. Shown only on that team's floor.
export default function Shop({ call, busy, onChange }) {
  const [s, setS] = useState(null)
  const [reading, setReading] = useState(false)
  const look = () => call('/shop').then(setS).catch(() => {})
  useEffect(() => { look() }, []) // eslint-disable-line react-hooks/exhaustive-deps
  if (!s?.floor) return null
  async function read() {
    setReading(true)
    try {
      setS(await call('/shop/refresh', { method: 'POST' }))
      onChange(await call('/data'))
    } catch (e) {
      await look()
      setS((now) => ({ ...now, problem: now?.problem ?? e.message }))
    } finally {
      setReading(false)
    }
  }
  if (!s.on) return <p className="mode shop">Your Shopify shop is not connected, so these figures are a copy. The steps are in docs/SHOPIFY.md.</p>
  return (
    <div className="databar-row shop">
      <p>
        <strong>Shopify is connected.</strong> {s.problem ? <span className="bad">{s.problem}</span> : s.said}
        {s.last && ` Last read on ${when(s.last)}.`} It only reads. It never changes the shop.
      </p>
      <button onClick={read} disabled={busy || reading}>{reading ? 'Reading…' : 'Read the shop now'}</button>
    </div>
  )
}
