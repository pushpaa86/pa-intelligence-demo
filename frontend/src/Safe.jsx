import { Component } from 'react'

// If a page breaks while it is being drawn, show a sentence instead of an empty screen, and keep a note of it.
export default class Safe extends Component {
  state = { broke: false }

  static getDerivedStateFromError() { return { broke: true } }

  componentDidCatch(error, info) {
    const part = /at (\w+)/.exec(info?.componentStack ?? '')?.[1] ?? 'unknown'
    let room = ''
    try { room = localStorage.getItem('room') ?? '' } catch { /* the note works without it */ }
    fetch('/api/faults/browser', {
      method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Room': room },
      body: JSON.stringify({ kind: /^[A-Za-z]{1,40}$/.test(error?.name) ? error.name : 'Error', place: `the ${part} part` }),
    }).catch(() => {})
  }

  render() {
    if (!this.state.broke) return this.props.children
    return (
      <main>
        <h1>PA Intelligence</h1>
        <p className="error" role="alert">This page broke while it was being drawn. Your figures are safe.</p>
        <button className="primary" onClick={() => window.location.reload()}>Open the page again</button>
      </main>
    )
  }
}
