import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, fmtDate } from '../api.js'
import { clock, plural, ShiftScore } from './ShiftHome.jsx'

export default function AdminShifts() {
  const [rows, setRows] = useState(null)
  const [err, setErr] = useState('')
  const [q] = useSearchParams()
  const user = q.get('user')
  const load = () => api(`/api/admin/shifts${user ? `?user_id=${user}` : ''}`).then(setRows).catch(e => setErr(e.message))
  useEffect(() => { load(); const t = setInterval(load, 5000); return () => clearInterval(t) }, [user]) // eslint-disable-line
  if (!rows) return <p className="muted">{err || 'Loading…'}</p>
  const end = async s => {
    if (!window.confirm(`End the shift of ${s.technician}? Everything still open counts as not finished.`)) return
    try { await api(`/api/admin/shifts/${s.id}/end`, { method: 'POST' }); load() } catch (e) { setErr(e.message) }
  }
  const live = rows.filter(s => s.status === 'active'), done = rows.filter(s => s.status !== 'active')
  return (
    <>
      <section className="card">
        <h1>Running shifts</h1>
        {err && <p className="error">{err}</p>}
        <table>
          <thead><tr><th>Technician</th><th>Mode</th><th>Ends</th><th>In hand</th><th>Waiting for an answer</th><th></th></tr></thead>
          <tbody>
            {live.map(s => (
              <tr key={s.id}><td>{s.technician}<div className="muted small">{s.email}</div></td><td>{s.profile_name}</td><td>{fmtDate(s.ends_at)}</td>
                <td>{plural(s.live.tickets, 'ticket')}, {plural(s.live.chats, 'chat')}, {plural(s.live.alerts, 'alert')}</td><td className={s.live.waiting > 2 ? 'bad' : ''}>{s.live.waiting}</td>
                <td className="actions"><Link to={`/shifts/${s.id}`}>Watch</Link><button className="small danger" onClick={() => end(s)}>End shift</button></td></tr>
            ))}
            {!live.length && <tr><td colSpan={6} className="muted">Nobody is on shift.</td></tr>}
          </tbody>
        </table>
      </section>
      <section className="card">
        <h2>Finished shifts{user && <> of {rows[0]?.technician || 'this technician'} <Link className="small" to="/admin/shifts">show everybody</Link></>}</h2>
        <table>
          <thead><tr><th>Shift</th><th>Technician</th><th>Mode</th><th>Started</th><th>Solved</th><th>First response</th><th>Chased</th><th>Client rating</th><th>Score</th></tr></thead>
          <tbody>
            {done.map(s => (
              <tr key={s.id}><td><Link to={`/shifts/${s.id}`}>{s.id}</Link></td><td>{s.technician}</td><td>{s.profile_name}</td><td>{fmtDate(s.started_at)}</td>
                <td>{s.summary.items != null ? `${s.summary.resolved} of ${s.summary.items}` : '—'}</td><td>{clock(s.summary.first_reply_seconds)}</td><td>{s.summary.nudges ?? '—'}</td><td>{s.summary.rating ? `${s.summary.rating} of 5` : '—'}</td><td><ShiftScore s={s} /></td></tr>
            ))}
            {!done.length && <tr><td colSpan={9} className="muted">No finished shifts yet.</td></tr>}
          </tbody>
        </table>
      </section>
    </>
  )
}
