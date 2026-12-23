import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { plural } from './ShiftHome.jsx'

export default function AdminTraining() {
  const [d, setD] = useState(null)
  const [f, setF] = useState(null) // the profile being edited
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const load = id => api('/api/admin/training-profiles').then(r => { setD(r); setF(r.profiles.find(p => p.id === id) || r.profiles[0]) }).catch(e => setErr(e.message))
  useEffect(() => { load() }, [])
  if (!d) return <p className="muted">{err || 'Loading…'}</p>
  const pick = p => { setF(p); setMsg(''); setErr('') }
  const saved = d.profiles.find(p => p.id === f.id)
  const toggle = k => setF({ ...f, subjects: f.subjects.includes(k) ? f.subjects.filter(x => x !== k) : [...f.subjects, k] })
  const chosen = d.subjects.filter(x => f.subjects.includes(x.key))
  const sum = k => chosen.reduce((n, x) => n + x[k], 0)
  const save = async e => {
    e.preventDefault(); setErr(''); setMsg('')
    try {
      const body = { name: f.name, description: f.description, subjects: f.subjects, is_default: f.is_default }
      const r = await api(f.id ? `/api/admin/training-profiles/${f.id}` : '/api/admin/training-profiles', { method: f.id ? 'PUT' : 'POST', body })
      await load(r.id); setMsg('Saved. Shifts that are already running keep their work.')
    } catch (x) { setErr(x.message) }
  }
  const remove = async () => {
    if (!window.confirm(`Delete the training profile ${f.name}? Its technicians go back to the default one.`)) return
    try { await api(`/api/admin/training-profiles/${f.id}`, { method: 'DELETE' }); load() } catch (x) { setErr(x.message) }
  }
  return (
    <div className="modes-page">
      <nav className="card mode-list">
        <h1>Training</h1>
        {d.profiles.map(p => <button key={p.id} className={f.id === p.id ? '' : 'secondary'} onClick={() => pick(p)}>{p.name}{p.is_default && ' (default)'}</button>)}
        <button className="add" onClick={() => pick({ name: '', description: '', subjects: [], is_default: false })}>Add a profile</button>
      </nav>
      <form className="card" onSubmit={save}>
        <p className="muted">A training profile decides what the work is about. The mode decides how much of it there is and how hard it gets.</p>
        <div className="form-grid">
          <label>Name<input value={f.name} maxLength={80} required onChange={e => setF({ ...f, name: e.target.value })} /></label>
          <label className="span2">Description<input value={f.description} maxLength={300} onChange={e => setF({ ...f, description: e.target.value })} /></label>
        </div>
        <fieldset><legend>Subjects</legend>
          <div className="scroll"><table>
            <thead><tr><th>Subject</th><th>Tickets</th><th>Live chats</th><th>Lab servers</th></tr></thead>
            <tbody>{d.subjects.map(x => (
              <tr key={x.key}><td><label className="check"><input type="checkbox" checked={f.subjects.includes(x.key)} onChange={() => toggle(x.key)} />{x.label}</label></td>
                <td>{x.tickets}</td><td>{x.chats}</td><td>{x.servers || 'none'}</td></tr>))}</tbody>
          </table></div>
          <p>{chosen.length ? `${plural(chosen.length, 'subject')} with ${plural(sum('tickets'), 'ticket')} and ${plural(sum('chats'), 'live chat')}.` : 'Choose at least one subject.'}
            {chosen.length > 0 && !sum('servers') && ' These subjects have no lab server, so servers to repair come from all subjects.'}</p>
        </fieldset>
        <label className="check"><input type="checkbox" checked={f.is_default} disabled={saved?.is_default} onChange={e => setF({ ...f, is_default: e.target.checked })} />Default for every technician without a profile of their own</label>
        <p className="muted small">Give a technician their own profile on the Performance page.</p>
        {err && <p className="error">{err}</p>}{msg && <p className="ok">{msg}</p>}
        <div className="actions-row"><button disabled={!chosen.length}>Save profile</button>{f.id && !saved?.is_default && <button type="button" className="danger" onClick={remove}>Delete profile</button>}</div>
      </form>
    </div>
  )
}
