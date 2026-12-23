import { useEffect, useState } from 'react'
import { api } from '../api.js'

export default function AdminSettings() {
  const [s, setS] = useState(null)
  const [vals, setVals] = useState({})
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  useEffect(() => { api('/api/admin/settings').then(r => { setS(r); setVals(r.values) }).catch(e => setErr(e.message)) }, [])
  if (!s) return <p className="muted">{err || 'Loading…'}</p>
  const save = async e => {
    e.preventDefault(); setErr(''); setMsg('')
    try { const r = await api('/api/admin/settings', { method: 'PUT', body: vals }); setVals(r.values); setMsg('Saved') } catch (x) { setErr(x.message) }
  }
  return (
    <form className="card" onSubmit={save}>
      <h1>Settings</h1>
      <h2>Resources</h2>
      <p className="muted">A test starts only when the number of active tests is below the maximum and the resource weight still fits;
        otherwise it waits in the queue. Changes apply to labs created from now on.</p>
      <div className="form-grid">
        {s.fields.filter(f => !f.switch).map(f => (
          <label key={f.key}>{f.label}<input type="number" step={f.type === 'float' ? '0.1' : '1'} min={f.min} max={f.max}
            value={vals[f.key]} onChange={e => setVals({ ...vals, [f.key]: e.target.value })} /></label>
        ))}
      </div>
      <h2>Support desk</h2>
      {s.fields.filter(f => f.switch).map(f => (
        <label key={f.key} className="check"><input type="checkbox" checked={!!Number(vals[f.key])} onChange={e => setVals({ ...vals, [f.key]: e.target.checked ? 1 : 0 })} />{f.label}</label>
      ))}
      <p className="muted small">Switched off, technicians cannot copy tickets and chats or paste into their replies, so they write the answers themselves instead of using ChatGPT.
        A change reaches running shifts within seconds. The server consoles always block copying.</p>
      {err && <p className="error">{err}</p>}{msg && <p className="ok">{msg}</p>}
      <button>Save</button>
    </form>
  )
}
