import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, fmtDate } from '../api.js'

export const clock = s => (s == null ? '—' : s < 60 ? `${Math.round(s)} s` : `${Math.floor(s / 60)} min ${Math.round(s % 60)} s`)
export const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`

export function ShiftScore({ s }) {
  if (s.status === 'active') return <span>In progress</span>
  if (s.status === 'grading') return <span className="muted">Being graded</span>
  if (s.score == null) return <span className="muted">Not scored</span>
  return <span className={s.passed ? 'ok' : 'bad'}>{s.score}% {s.passed ? 'pass' : 'fail'}</span>
}

export default function ShiftHome() {
  const [modes, setModes] = useState(null)
  const [shifts, setShifts] = useState([])
  const [training, setTraining] = useState(null)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const nav = useNavigate()
  useEffect(() => {
    api('/api/shifts/profiles').then(setModes).catch(e => setErr(e.message))
    api('/api/shifts/training').then(setTraining).catch(() => {})
    api('/api/shifts').then(setShifts).catch(() => {})
  }, [])
  const active = shifts.find(s => s.status === 'active')
  const start = async m => {
    setErr(''); setBusy(true)
    try { nav(`/shifts/${(await api('/api/shifts', { method: 'POST', body: { profile_id: m.id } })).id}`) }
    catch (e) { setErr(e.message); setBusy(false) }
  }
  return (
    <>
      {active && <section className="card highlight">Your {active.profile_name} shift is still running. <Link to={`/shifts/${active.id}`}>Back to the desk</Link></section>}
      <section className="card">
        <h1>Start a shift</h1>
        <p className="muted intro">Tickets, live chats and server alerts arrive while you work, and they do not wait for each other.
          Decide what comes first, keep every client informed, and finish before the time is up.</p>
        {training && <p>Your training profile is <b>{training.name}</b>. {training.description}</p>}
        {err && <p className="error">{err}</p>}
        <div className="modes">
          {modes?.map(m => (
            <article key={m.id} className="mode">
              <h3>{m.name}</h3>
              <p>{m.description}</p>
              <ul>
                <li>{plural(m.config.steps + m.config.server, 'ticket')}{m.config.server > 0 && `, ${m.config.server} with a server to repair`}</li>
                <li>{plural(m.config.chat + m.config.web_chats, 'live chat')}{m.config.web_chats > 0 && `, ${m.config.web_chats} with a broken website to repair`}</li>
                <li>{plural(m.config.alert, 'server alert')}</li>
                {m.config.owner > 0 && <li>{plural(m.config.owner, 'message')} from the owner</li>}
              </ul>
              <button disabled={busy || !!active} onClick={() => start(m)}>Start {m.config.minutes} minutes</button>
            </article>
          ))}
          {modes && !modes.length && <p className="muted">No mode is switched on. Ask an administrator.</p>}
        </div>
      </section>
      <section className="card">
        <h2>My shifts</h2>
        <table>
          <thead><tr><th>Shift</th><th>Mode</th><th>Started</th><th>Solved</th><th>Average first response</th><th>Score</th></tr></thead>
          <tbody>
            {shifts.map(s => (
              <tr key={s.id}><td><Link to={`/shifts/${s.id}`}>{s.id}</Link></td><td>{s.profile_name}</td><td>{fmtDate(s.started_at)}</td>
                <td>{s.summary.items != null ? `${s.summary.resolved} of ${s.summary.items}` : '—'}</td><td>{clock(s.summary.first_reply_seconds)}</td><td><ShiftScore s={s} /></td></tr>
            ))}
            {!shifts.length && <tr><td colSpan={6} className="muted">No shifts yet. Pick a mode above to start your first one.</td></tr>}
          </tbody>
        </table>
      </section>
    </>
  )
}
