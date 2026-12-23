import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api.js'
import { clock } from './ShiftHome.jsx'
import { Advice, typingText } from './ShiftResult.jsx'

const pct = v => (v == null ? '—' : `${v}%`)

// The last ten shift scores, oldest first.
function Trend({ scores }) {
  if (scores.length < 2) return <span className="muted">{scores.length ? pct(scores[0]) : '—'}</span>
  const x = n => 4 + (n / (scores.length - 1)) * 92, y = v => 26 - v * 0.22
  return (
    <svg className="trend" viewBox="0 0 100 30" role="img" aria-label={`Scores: ${scores.join(', ')}`}>
      <polyline points={scores.map((v, n) => `${x(n)},${y(v)}`).join(' ')} /><circle cx={x(scores.length - 1)} cy={y(scores[scores.length - 1])} r="3" />
    </svg>
  )
}

export default function AdminPerformance() {
  const [rows, setRows] = useState(null)
  const [modes, setModes] = useState([])
  const [trainings, setTrainings] = useState([])
  const [mode, setMode] = useState('')
  const [err, setErr] = useState('')
  const load = () => api(`/api/admin/performance${mode ? `?mode=${encodeURIComponent(mode)}` : ''}`).then(setRows).catch(e => setErr(e.message))
  useEffect(() => { load() }, [mode]) // eslint-disable-line
  useEffect(() => { api('/api/admin/shift-profiles').then(r => setModes(r.profiles)).catch(() => {}); api('/api/admin/training-profiles').then(r => setTrainings(r.profiles)).catch(() => {}) }, [])
  const assign = async (t, v) => {
    try { await api(`/api/admin/technicians/${t.id}/mode`, { method: 'PUT', body: { mode_id: v ? Number(v) : null } }); load() } catch (e) { setErr(e.message) }
  }
  const train = async (t, v) => {
    try { await api(`/api/admin/technicians/${t.id}/training`, { method: 'PUT', body: { training_id: v ? Number(v) : null } }); load() } catch (e) { setErr(e.message) }
  }
  const usual = trainings.find(p => p.is_default)
  return (
    <section className="card">
      <div className="row-between"><h1>Performance</h1>
        <div className="filters"><select aria-label="Mode" value={mode} onChange={e => setMode(e.target.value)}><option value="">All modes</option>{modes.map(m => <option key={m.id}>{m.name}</option>)}</select></div></div>
      {err && <p className="error">{err}</p>}
      <div className="scroll">
        <table>
          <thead><tr><th>Technician</th><th>Works in mode</th><th>Training profile</th><th>Shifts passed</th><th>QA score</th><th>Client rating</th><th>Owner’s complaints</th><th>Last shifts</th><th>Steps</th><th>Servers</th><th>Chats</th><th>Alerts</th><th>Owner</th>
            <th>First response</th><th>Responded in time</th><th>Solved in time</th><th>Most urgent first</th><th>Right escalations</th><th>Chased</th><th>Chats lost</th><th>Cancelled</th></tr></thead>
          <tbody>
            {rows?.map(t => (
              <tr key={t.id}>
                <td><Link to={`/admin/shifts?user=${t.id}`}>{t.technician}</Link><div className="muted small">{t.email}</div></td>
                <td><select aria-label={`Mode of ${t.technician}`} value={t.mode_id || ''} onChange={e => assign(t, e.target.value)}><option value="">Their choice</option>{modes.map(m => <option key={m.id} value={m.id}>{m.name}</option>)}</select></td>
                <td><select aria-label={`Training profile of ${t.technician}`} value={t.training_id || ''} onChange={e => train(t, e.target.value)}><option value="">{usual ? `${usual.name} (default)` : 'Default'}</option>{trainings.filter(p => !p.is_default || p.id === t.training_id).map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select></td>
                <td>{t.passed} of {t.shifts}</td><td><b>{pct(t.average)}</b></td><td>{t.rating ? `${t.rating} of 5` : '—'}</td><td title={`Ticket handling ${t.complaints.handling}, escalation ${t.complaints.escalation}, wording ${t.complaints.wording}, delay ${t.complaints.delay}`}>{t.shifts ? t.complaints.handling + t.complaints.escalation + t.complaints.wording + t.complaints.delay : '—'}</td><td><Trend scores={t.trend} /></td>
                <td>{pct(t.kinds.steps)}</td><td>{pct(t.kinds.server)}</td><td>{pct(t.kinds.chat)}</td><td>{pct(t.kinds.alert)}</td><td>{pct(t.kinds.owner)}</td>
                <td>{clock(t.first_reply_seconds)}</td><td>{pct(t.replies_on_time)}</td><td>{pct(t.resolved_on_time)}</td><td>{pct(t.right_order)}</td><td>{pct(t.escalations_right)}</td><td>{t.nudges}</td><td>{t.lost_chats}</td><td>{t.cancelled}</td>
              </tr>
            ))}
            {rows && !rows.length && <tr><td colSpan={21} className="muted">No technicians yet. They appear after their first login.</td></tr>}
          </tbody>
        </table>
      </div>
      {rows?.some(t => t.shifts > 0) && <>
        <h2>Internal QA and complaints</h2>
        <p className="muted">How many tickets, chats and alerts passed each check, and what the owner complained about.</p>
        <div className="scroll"><table>
          <thead><tr><th>Technician</th>{rows[0].qa.map(c => <th key={c.key}>{c.label}</th>)}<th>Complaints: ticket handling</th><th>Complaints: escalation</th><th>Complaints: wording</th><th>Complaints: overall delay</th></tr></thead>
          <tbody>{rows.filter(t => t.shifts > 0).map(t => <tr key={t.id}><td>{t.technician}</td>{t.qa.map(c => <td key={c.key}>{pct(c.percent)}</td>)}<td>{t.complaints.handling}</td><td>{t.complaints.escalation}</td><td>{t.complaints.wording}</td><td>{t.complaints.delay}</td></tr>)}</tbody>
        </table></div>
        <h2>Abilities, and what to work on</h2>
        <p className="muted">Analytical: asked for the right information, found the cause, took the most urgent work first. Technical: correct solutions and repaired servers. Pasted text does not count as typing.</p>
        {rows.filter(t => t.shifts > 0).map(t => (
          <article key={t.id} className="ability"><h3>{t.technician}</h3>
            <p>Analytical ability <b>{pct(t.skills.analytical)}</b>, technical ability <b>{pct(t.skills.technical)}</b>, typing <b>{typingText(t.skills.typing)}</b></p>
            <Advice a={t.advice} /></article>))}</>}
    </section>
  )
}
