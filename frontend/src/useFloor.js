import { useEffect, useRef, useState } from 'react'
import { createOffice } from './officeScene.js'

const IDLE = { status: 'idle', data: null }
const wait = (ms) => new Promise((r) => setTimeout(r, ms))

// The scene and the agents of one support floor (research or quality).
export function useFloor(room, ids, { callIn, onRooms, setRunning }) {
  const start = Object.fromEntries(ids.map((id) => [id, IDLE]))
  const canvas = useRef(null)
  const office = useRef(null)
  const [team, setTeam] = useState({})
  const [sign, setSign] = useState(null)
  const [view, setView] = useState('work')
  const [agents, setAgents] = useState(start)
  const [error, setError] = useState(null)
  const [runs, setRuns] = useState(0)
  const set = (id, status, data = null) => setAgents((a) => ({ ...a, [id]: { status, data } }))

  useEffect(() => {
    callIn(room, '/team').then(({ agents: list, rooms, demo }) => {
      setTeam(Object.fromEntries(list.map((a) => [a.id, a])))
      setSign(rooms.find((r) => r.key === room))
      onRooms(rooms, demo)
    }).catch((e) => setError(e.message))
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!sign) return undefined
    office.current = createOffice(canvas.current, Object.keys(team), setView, sign)
    office.current.names(Object.fromEntries(Object.values(team).map((a) => [a.id, a.name])))
    return () => office.current.stop()
  }, [team, sign])

  // The character works for as long as the real request takes.
  async function work(id, speech, done, request) {
    set(id, 'working')
    office.current.working(id, speech)
    try {
      const [data] = await Promise.all([request(), wait(1800)])
      set(id, 'done', data)
      office.current.done(id, done)
      return data
    } catch (e) {
      set(id, 'error')
      office.current.error(id, 'I hit a problem')
      throw e
    }
  }

  // Calls everyone back, runs the jobs together, and reports the first problem.
  async function run(jobs) {
    canvas.current.scrollIntoView({ block: 'center' })
    setRunning(true)
    setError(null)
    setAgents(start)
    await office.current.gather()
    office.current.reset()
    office.current.board(null)
    const failed = (await Promise.allSettled(jobs.map((job) => job()))).find((r) => r.status === 'rejected')
    if (failed) setError(failed.reason.message)
    setRunning(false)
    setRuns((n) => n + 1)
  }

  const who = (id) => ({ name: team[id] ? `${team[id].name}, ${team[id].title}` : '', role: team[id]?.job, ...agents[id] })
  return { canvas, office, view, agents, error, runs, set, setError, reset: () => setAgents(start), work, run, who }
}
