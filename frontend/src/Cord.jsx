import { useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'

const LOOKS = [['clay', 'Clay and white'], ['cream', 'Warm cream'], ['coffee', 'Dark coffee']]
const REST = 58 // how far the handle hangs, in pixels
const calm = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

// A cord like the one on a lamp. Pull it (or tap it, or press Enter) and the app changes colour.
export default function Cord() {
  const [look, setLook] = useState(() => Math.max(0, LOOKS.findIndex(([k]) => k === document.documentElement.dataset.colour)))
  const [say, setSay] = useState('')
  const knob = useRef(null)
  const line = useRef(null)
  const word = useRef(null)
  const at = useRef({ x: 0, y: 0, vx: 0, vy: 0, hold: null, frame: 0, skip: false, timer: 0 }).current

  function place() {
    const edge = window.innerWidth < 720 ? 32 : 36, length = REST + at.y, top = 150 - edge
    line.current.setAttribute('d', `M${top} -4Q${top + at.x * 0.15} ${length * 0.55} ${top + at.x} ${length + 6}`)
    knob.current.style.transform = `translate(${at.x - edge + 26}px, ${length}px) rotate(${-at.x * 0.25}deg)`
    word.current.style.transform = `translateY(${length + 13}px)`
  }
  function swing() {
    at.vx = (at.vx - at.x * 0.055) * 0.955
    at.vy = (at.vy - at.y * 0.16) * 0.84
    at.x += at.vx
    at.y += at.vy
    if (Math.abs(at.x) + Math.abs(at.y) + Math.abs(at.vx) + Math.abs(at.vy) < 0.08) at.x = at.y = at.vx = at.vy = 0
    else at.frame = requestAnimationFrame(swing)
    place()
  }
  function letGo() {
    cancelAnimationFrame(at.frame)
    if (calm()) { at.x = at.y = at.vx = at.vy = 0; place() } else swing()
  }
  useEffect(() => {
    place()
    window.addEventListener('resize', place)
    return () => { window.removeEventListener('resize', place); cancelAnimationFrame(at.frame); clearTimeout(at.timer) }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  function next() {
    const to = (look + 1) % LOOKS.length, [key, name] = LOOKS[to]
    const change = () => flushSync(() => {
      document.documentElement.dataset.colour = key
      setLook(to)
      setSay(name)
    })
    try { localStorage.setItem('colour', key) } catch { /* remembering it is only a convenience */ }
    clearTimeout(at.timer)
    at.timer = setTimeout(() => setSay(''), 1800)
    if (calm() || !document.startViewTransition) { change(); return }
    const box = knob.current.getBoundingClientRect(), x = box.left + 26, y = box.top + 34
    const far = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y))
    document.startViewTransition(change).ready.then(() => document.documentElement.animate( // the colour spreads from the cord
      { clipPath: [`circle(0 at ${x}px ${y}px)`, `circle(${far}px at ${x}px ${y}px)`] },
      { duration: 600, easing: 'cubic-bezier(.3,.7,.2,1)', pseudoElement: '::view-transition-new(root)' })).catch(() => {})
  }

  const down = (e) => {
    at.hold = { x: e.clientX - at.x, y: e.clientY - at.y, far: 0 }
    at.vx = at.vy = 0
    knob.current.setPointerCapture(e.pointerId)
    cancelAnimationFrame(at.frame)
  }
  const move = (e) => {
    if (!at.hold) return
    const dx = e.clientX - at.hold.x, dy = e.clientY - at.hold.y
    at.x = Math.max(-90, Math.min(14, dx * 0.8))
    at.y = dy < 0 ? dy * 0.15 : 130 * (1 - Math.exp(-dy / 130)) // it gets harder to pull
    at.hold.far = Math.max(at.hold.far, Math.hypot(dx, dy))
    place()
  }
  const up = (e) => {
    if (!at.hold) return
    at.skip = at.hold.far > 6 // a pull is not also a tap
    at.hold = null
    if (e.type === 'pointerup' && at.y > 38) next()
    letGo()
  }
  const tap = () => {
    if (at.skip) { at.skip = false; return }
    if (!calm()) { at.vy = 22; at.vx = -2 }
    letGo()
    next()
  }
  return (
    <div className="cord">
      <svg className="string" aria-hidden="true"><path ref={line} /></svg>
      <button ref={knob} type="button" aria-label={`Change colours. Now: ${LOOKS[look][1]}.`} title="Pull to change colours"
        onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up} onClick={tap}>
        <svg viewBox="0 0 52 60" aria-hidden="true">
          <rect x="22" y="2" width="8" height="16" rx="4" fill="var(--cord)" />
          <circle cx="26" cy="34" r="17" fill="var(--dot)" />
          <circle cx="20" cy="28" r="4.5" fill="#fff" opacity=".35" />
        </svg>
      </button>
      <p ref={word} role="status" style={{ opacity: say ? 1 : 0 }}>{say || LOOKS[look][1]}</p>
    </div>
  )
}
