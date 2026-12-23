import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, fmtDate } from '../api.js'
import { outcomeLabel } from './Desk.jsx'
import { clock } from './ShiftHome.jsx'

const types = { ticket: 'Ticket', chat: 'Chat', alert: 'Alert' }

// Every ticket, chat and alert the technicians handled, to open and review.
export default function AdminWork() {
  const [rows, setRows] = useState(null)
  const [people, setPeople] = useState([])
  const [f, setF] = useState({ user_id: '', kind: '', reviewed: '' })
  const [err, setErr] = useState('')
  useEffect(() => { api('/api/admin/performance').then(setPeople).catch(() => {}) }, [])
  useEffect(() => {
    let current = true
    const q = new URLSearchParams(Object.entries(f).filter(([, v]) => v))
    api(`/api/admin/work?${q}`).then(r => current && (setRows(r), setErr(''))).catch(e => current && setErr(e.message))
    return () => { current = false }
  }, [f])
  const pick = k => e => setF({ ...f, [k]: e.target.value })
  return (
    <section className="card">
      <div className="row-between"><h1>Reviews</h1>
        <div className="filters">
          <select aria-label="Technician" value={f.user_id} onChange={pick('user_id')}><option value="">All technicians</option>{people.map(p => <option key={p.id} value={p.id}>{p.technician}</option>)}</select>
          <select aria-label="Type" value={f.kind} onChange={pick('kind')}><option value="">Tickets, chats and alerts</option><option value="ticket">Tickets</option><option value="chat">Chats</option><option value="alert">Alerts</option></select>
          <select aria-label="Review" value={f.reviewed} onChange={pick('reviewed')}><option value="">Reviewed or not</option><option value="false">Not reviewed yet</option><option value="true">Reviewed</option></select>
        </div></div>
      <p className="muted">Open one to read the whole conversation, the scores and the commands typed on the server, and to leave a comment for the technician.</p>
      {err && <p className="error">{err}</p>}
      <div className="scroll"><table>
        <thead><tr><th>Type</th><th>Subject</th><th>Technician</th><th>Mode</th><th>Arrived</th><th>First response</th><th>Outcome</th><th>Client rating</th><th>Score</th><th>Review</th></tr></thead>
        <tbody>
          {rows?.map(w => (
            <tr key={w.id}><td>{types[w.type]}{w.server && <div className="muted small">with server</div>}</td><td><Link to={`/shifts/${w.shift_id}?item=${w.id}`}>{w.number} {w.subject}</Link></td>
              <td>{w.technician}</td><td>{w.mode}</td><td>{fmtDate(w.arrives_at)}</td><td>{clock(w.first_reply_seconds)}</td><td>{outcomeLabel(w.outcome)}</td>
              <td>{w.rating ? `${w.rating} of 5` : '—'}</td><td>{w.score == null ? '—' : `${w.score}%`}</td>
              <td>{w.review ? <>Reviewed<div className="muted small">{w.review.comment}</div></> : 'Not yet'}</td></tr>
          ))}
          {rows && !rows.length && <tr><td colSpan={10} className="muted">Nothing here. Work shows up when a shift is finished.</td></tr>}
        </tbody>
      </table></div>
    </section>
  )
}
