import { lazy, Suspense, useEffect, useState } from 'react'
import ReactDOM from 'react-dom/client'
import Safe from './Safe.jsx'
import Cord from './Cord.jsx'
import './style.css'

const Gate = lazy(() => import('./Gate.jsx'))
const Home = lazy(() => import('./Home.jsx'))
const SITE = import.meta.env.VITE_SITE === '1' // the public website starts on its front page; the private office starts in the app

function Pages() {
  const pick = (now) => ({ '#app': 'app', '#home': 'home' })[window.location.hash] ?? now // other links stay on the page they are on
  const [page, setPage] = useState(() => pick(SITE ? 'home' : 'app'))
  useEffect(() => {
    const look = () => setPage((now) => (window.location.hash === '' ? (SITE ? 'home' : 'app') : pick(now)))
    window.addEventListener('hashchange', look)
    return () => window.removeEventListener('hashchange', look)
  }, [])
  return page === 'home' ? <Home /> : <Gate />
}

ReactDOM.createRoot(document.getElementById('root')).render(
  <>
    <Safe><Suspense fallback={null}><Pages /></Suspense></Safe>
    <Cord />
  </>,
)
