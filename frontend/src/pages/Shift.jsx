import { useCallback, useEffect, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api } from '../api.js'
import { useAuth } from '../auth.jsx'
import Desk from './Desk.jsx'
import ShiftResult from './ShiftResult.jsx'

// One shift: the desk or one of its separate screens while it runs (read-only for an administrator who watches), the result afterwards.
export default function Shift() {
  const { id, view, item } = useParams()
  const { user } = useAuth()
  const [s, setS] = useState(null)
  const [err, setErr] = useState('')
  const skew = useRef(0) // server clock minus browser clock
  const last = useRef(0) // answers can overtake each other: only the newest request counts
  const load = useCallback(async () => {
    const n = ++last.current
    try {
      const r = await api(`/api/shifts/${id}`)
      if (n !== last.current) return
      skew.current = new Date(r.now) - Date.now()
      setS(r); setErr('')
    } catch (e) { if (n === last.current) setErr(e.message) }
  }, [id])
  useEffect(() => { load() }, [load])
  const running = !s || s.status !== 'completed'
  useEffect(() => {
    if (!running) return
    const t = setInterval(load, 2500)
    return () => clearInterval(t)
  }, [running, load])
  if (!s) return <p className={err ? 'error' : 'muted'}>{err || 'Loading…'}</p>
  if (s.status === 'active') return <Desk s={s} reload={load} skew={skew} offline={err} readOnly={user.role === 'admin'} view={view || 'desk'} itemId={Number(item) || null} />
  if (s.status === 'grading') return <section className="card"><h1>Shift over</h1><p>Your servers are being checked. The result appears here in a moment.</p></section>
  return <ShiftResult s={s} admin={user.role === 'admin'} />
}
