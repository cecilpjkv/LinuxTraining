import { useEffect, useState } from 'react'
import { api } from '../api.js'

export default function AdminModes() {
  const [d, setD] = useState(null)
  const [f, setF] = useState(null) // the mode being edited
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const load = pick => api('/api/admin/shift-profiles').then(r => { setD(r); setF(r.profiles.find(p => p.id === pick) || r.profiles[0] || null) }).catch(e => setErr(e.message))
  useEffect(() => { load() }, [])
  if (!d) return <p className="muted">{err || 'Loading…'}</p>
  const pick = p => { setF(p); setMsg(''); setErr('') }
  const defaults = Object.fromEntries(d.fields.map(x => [x.key, x.default]))
  const set = (k, v) => setF({ ...f, config: { ...f.config, [k]: v } })
  const save = async e => {
    e.preventDefault(); setErr(''); setMsg('')
    try {
      const body = { name: f.name, description: f.description, enabled: f.enabled, config: f.config }
      const r = await api(f.id ? `/api/admin/shift-profiles/${f.id}` : '/api/admin/shift-profiles', { method: f.id ? 'PUT' : 'POST', body })
      await load(r.id); setMsg('Saved. Shifts that are already running keep their old values.')
    } catch (x) { setErr(x.message) }
  }
  const remove = async () => {
    if (!window.confirm(`Delete the mode ${f.name}? Finished shifts keep their results.`)) return
    try { await api(`/api/admin/shift-profiles/${f.id}`, { method: 'DELETE' }); load() } catch (x) { setErr(x.message) }
  }
  const groups = [...new Set(d.fields.map(x => x.group))]
  return (
    <div className="modes-page">
      <nav className="card mode-list">
        <h1>Modes</h1>
        {d.profiles.map(p => <button key={p.id} className={f?.id === p.id ? '' : 'secondary'} onClick={() => pick(p)}>{p.name}{!p.enabled && ' (off)'}</button>)}
        <button className="add" onClick={() => pick({ name: '', description: '', enabled: true, config: { ...(f?.config || defaults) } })}>Add a mode</button>
      </nav>
      {f && (
        <form className="card" onSubmit={save}>
          <div className="form-grid">
            <label>Name<input value={f.name} maxLength={80} required onChange={e => setF({ ...f, name: e.target.value })} /></label>
            <label className="span2">Description<input value={f.description} maxLength={300} onChange={e => setF({ ...f, description: e.target.value })} /></label>
          </div>
          <label className="check"><input type="checkbox" checked={f.enabled} onChange={e => setF({ ...f, enabled: e.target.checked })} />Technicians can start this mode</label>
          {groups.map(g => (
            <fieldset key={g}><legend>{g}</legend>
              <div className="form-grid">
                {d.fields.filter(x => x.group === g).map(x => (
                  <label key={x.key}>{x.label}
                    {x.choices ? <select value={f.config[x.key]} onChange={e => set(x.key, e.target.value)}>{x.choices.map(c => <option key={c}>{c}</option>)}</select>
                      : <input type="number" min={x.min} max={x.max} required value={f.config[x.key]} onChange={e => set(x.key, e.target.value)} />}
                    {x.help && <span className="muted small">{x.help}</span>}
                  </label>
                ))}
              </div>
            </fieldset>
          ))}
          {err && <p className="error">{err}</p>}{msg && <p className="ok">{msg}</p>}
          <div className="actions-row"><button>Save mode</button>{f.id && <button type="button" className="danger" onClick={remove}>Delete mode</button>}</div>
        </form>
      )}
    </div>
  )
}
