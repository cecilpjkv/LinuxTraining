import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api.js'
import Terminal from './Terminal.jsx'
import './desk.css'

const mmss = ms => {
  const s = Math.abs(Math.trunc(ms / 1000)), h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60
  return `${ms < 0 ? '−' : ''}${h ? `${h}:${String(m).padStart(2, '0')}` : m}:${String(s % 60).padStart(2, '0')}`
}
const hhmm = s => new Date(s).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
const ticketStatus = { open: 'New', customer_reply: 'Client replied', answered: 'Answered', firing: 'Firing', acknowledged: 'Acknowledged', closed: 'Closed' }
const outcomes = { resolved: 'Solved', ended: 'Ended', missed: 'Missed', left: 'Client left', expired: 'Not finished', lab_failed: 'Does not count' }
export const Stars = ({ n }) => <span className="stars" role="img" aria-label={`${n} of 5 stars`}>{'★'.repeat(n)}<i>{'★'.repeat(5 - n)}</i></span>
export const Rating = ({ r }) => r ? <p className="rating"><Stars n={r.stars} /> “{r.comment}”</p> : null
export const outcomeLabel = o => outcomes[o] || o

// The time an item has left: first until the first response is due, then until the resolution is due.
function clockOf(i) {
  const start = new Date(i.arrives_at)
  return i.first_reply_at ? { start, end: new Date(i.due_at), what: 'to solve' } : { start, end: new Date(i.reply_due_at), what: i.kind === 'alert' ? 'to acknowledge' : 'to respond' }
}

function Fuse({ i, now }) {
  const { start, end, what } = clockOf(i)
  const left = end - now, share = Math.max(0, Math.min(1, left / (end - start)))
  const level = left < 0 ? 'over' : share < 0.25 ? 'low' : 'fine'
  return (
    <div className={`fuse ${level}`}>
      <div className="fuse-bar"><i style={{ width: `${left < 0 ? 100 : share * 100}%` }} /></div>
      <span>{left < 0 ? `${mmss(-left)} late ${what}` : `${mmss(left)} ${what}`}</span>
    </div>
  )
}

function Spark({ points }) {
  const xy = points.map((p, n) => `${(n / (points.length - 1)) * 100},${24 - p * 0.24}`).join(' ')
  return <svg className="spark" viewBox="0 0 100 24" preserveAspectRatio="none" aria-hidden="true"><polyline points={xy} /></svg>
}

function Monitoring({ hosts, onOpen }) {
  const bad = hosts.filter(h => h.state !== 'ok')
  return (
    <section className="monitoring" aria-label="Server monitoring">
      <header><h2>Monitoring</h2><span className="muted">{bad.length ? `${bad.length} of ${hosts.length} servers need attention` : `All ${hosts.length} servers OK`}</span></header>
      <div className="hosts">
        {hosts.map(h => (
          <button key={h.host} className={`host is-${h.state}${h.acknowledged ? ' acked' : ''}`} disabled={!h.item_id} onClick={() => onOpen(h.item_id)}
            title={h.item_id ? `${h.check}: ${h.output}` : h.output}>
            <b>{h.host}</b>
            <span className="host-state">{h.state === 'ok' ? 'OK' : h.acknowledged ? `${h.state}, acknowledged` : h.state}</span>
            <Spark points={h.cpu} />
            <span className="host-nums">CPU {h.cpu[h.cpu.length - 1]}% &nbsp; Mem {h.memory}% &nbsp; Disk {h.disk}%</span>
          </button>
        ))}
      </div>
    </section>
  )
}

function Queue({ items, selected, onOpen, now }) {
  const open = items.filter(i => i.status !== 'closed'), closed = items.filter(i => i.status === 'closed')
  return (
    <nav className="queue" aria-label="Tickets and alerts">
      <h2>Queue <span className="muted">{open.length} open</span></h2>
      {open.map(i => (
        <button key={i.id} className={`row p-${i.priority}${i.id === selected ? ' selected' : ''}${i.unread && i.id !== selected ? ' unread' : ''}`} onClick={() => onOpen(i.id)}>
          <span className="row-top"><span>{i.number}</span><span className={`prio p-${i.priority}`}>{i.priority}</span></span>
          <strong>{i.subject}</strong>
          <span className="row-sub"><span>{i.kind === 'alert' ? 'Alert' : i.kind === 'server' ? 'Ticket, server repair' : 'Ticket'}</span><span className={`st st-${i.status}`}>{ticketStatus[i.status]}</span></span>
          <Fuse i={i} now={now} />
        </button>
      ))}
      {!open.length && <p className="muted">Nothing in the queue right now.</p>}
      {closed.length > 0 && <h3 className="muted">Closed</h3>}
      {closed.map(i => (
        <button key={i.id} className={`row done${i.id === selected ? ' selected' : ''}`} onClick={() => onOpen(i.id)}>
          <span className="row-top"><span>{i.number}</span>{i.rating ? <Stars n={i.rating.stars} /> : <span>{outcomeLabel(i.outcome)}</span>}</span>{i.subject}
        </button>
      ))}
    </nav>
  )
}

export function Thread({ messages, client }) {
  const who = { customer: client, staff: 'Support', note: 'Internal note', system: 'System' }
  return (
    <ol className="thread">
      {messages.map(m => (
        <li key={m.id} className={m.sender}><header><b>{who[m.sender]}</b><time>{hhmm(m.at)}</time></header><p>{m.body}</p></li>
      ))}
    </ol>
  )
}

const noPaste = e => e.preventDefault()

function Server({ i, now, act, readOnly, visible }) {
  const [tab, setTab] = useState(0)
  const sv = i.server
  if (i.kind === 'steps') return null
  if (!sv) return i.status === 'closed' || readOnly ? null : (
    <div className="server-box">
      <p>{i.kind === 'alert' && i.status === 'firing' ? 'Acknowledge the alert, then open the server.' : 'Log in to the server and repair it there.'}</p>
      <button disabled={i.status === 'firing'} onClick={() => act(i, 'server')}>Open server</button>
    </div>
  )
  if (sv.status === 'queued') return <div className="server-box"><p>Waiting for a free server slot{sv.queue_position ? `, position ${sv.queue_position}` : ''}. This wait is not counted against you.</p></div>
  if (sv.status === 'provisioning') return <div className="server-box"><p>Starting the server, usually under a minute. Use the time for something else.</p></div>
  if (sv.status !== 'ready' || i.status === 'closed' || readOnly) return null
  const nodes = sv.nodes.length ? sv.nodes : ['']
  return (
    <div className="server-term">
      <div className="server-head">
        {nodes.length > 1 ? <div className="tabs">{nodes.map((n, k) => <button key={n} className={k === tab ? 'tab active' : 'tab'} onClick={() => setTab(k)}>{n}</button>)}</div> : <span>Server console</span>}
        <span>{mmss(new Date(sv.deadline_at) - now)} until the server is checked and removed</span>
      </div>
      {nodes.map((n, k) => <div key={n} hidden={k !== tab}><Terminal attemptId={i.attempt_id} node={n} enabled grabFocus={visible} /></div>)}
    </div>
  )
}

function Item({ i, now, act, draft, setDraft, readOnly, visible }) {
  const alert = i.kind === 'alert', closed = i.status === 'closed'
  const canClose = i.kind === 'steps' || (i.server && !['queued', 'provisioning'].includes(i.server.status))
  const send = async (action, extra) => { if (await act(i, action, { body: draft, ...extra })) setDraft('') }
  const finish = () => {
    const q = alert ? 'Close this alert? The server is checked and removed.' : i.kind === 'server' ? 'Send this as the solution? The server is checked and removed.' : 'Send this as the solution? The client reads it and may still ask something back.'
    if (window.confirm(q)) send('resolve')
  }
  return (
    <article className="item" hidden={!visible}>
      <header className="item-head">
        <div><h1>{i.subject}</h1>
          <p className="muted">{i.number}, {i.department}{i.customer_name && `, from ${i.customer_name}`}{i.client && `. ${i.client.replaceAll(' · ', ', ')}`}</p></div>
        {closed ? <span className="st">{outcomeLabel(i.outcome)}</span> : <Fuse i={i} now={now} />}
      </header>
      {alert && (
        <div className={`alert-box ${i.severity}`}>
          <p><b>{i.severity === 'critical' ? 'Critical' : 'Warning'}</b> {i.check} on {i.host}</p><code>{i.output}</code>
          {i.status === 'firing' && !readOnly && <button onClick={() => act(i, 'accept')}>Acknowledge</button>}
          {i.runbook && <><h3>What is known</h3><p className="pre">{i.runbook}</p></>}
        </div>
      )}
      {i.findings && (
        <details className="findings" open><summary>Findings for your reply</summary>
          <ul>{i.findings.map(f => <li key={f}>{f}</li>)}</ul></details>
      )}
      {i.second_issue && (
        <details className="findings" open><summary>Findings for the second problem: {i.second_issue.title}</summary>
          <ul>{i.second_issue.findings.map(f => <li key={f}>{f}</li>)}</ul></details>
      )}
      <Server i={i} now={now} act={act} readOnly={readOnly} visible={visible} />
      <Thread messages={i.messages} client={i.customer_name} />
      <Rating r={i.rating} />
      {!closed && !readOnly && (
        <form className="reply" onSubmit={e => e.preventDefault()}>
          <label>{alert ? 'Note for the handover: cause and fix' : `Reply to ${i.customer_name}`}
            <textarea rows={alert ? 3 : 6} value={draft} onChange={e => setDraft(e.target.value)} onPaste={noPaste} onDrop={noPaste} maxLength={8000}
              placeholder={alert ? 'What was wrong and what did you change?' : i.solution_sent ? 'Answer every question in the client’s message' : 'Send an update while you work, then the solution'} /></label>
          <div className="reply-actions">
            {!alert && <button className={i.solution_sent ? '' : 'secondary'} disabled={!draft.trim()} onClick={() => send('reply')}>{i.solution_sent ? 'Send reply' : 'Send update'}</button>}
            {!i.solution_sent && <button disabled={!draft.trim() || !canClose} onClick={finish}>{alert ? 'Close alert' : 'Send solution'}</button>}
            <button className="plain" disabled={!draft.trim()} onClick={() => send('reply', { internal: true })}>Save as note</button>
          </div>
          {i.solution_sent && i.status === 'answered' && <p className="muted">Solution sent. The ticket closes when the client has no more questions.</p>}
        </form>
      )}
    </article>
  )
}

function Chat({ i, now, act, draft, setDraft, readOnly, onHide }) {
  const end = useRef(null), n = i.messages.length
  useEffect(() => { if (end.current) end.current.scrollTop = end.current.scrollHeight }, [n])
  const owner = i.kind === 'owner', talking = i.status === 'active' || (owner && i.status !== 'closed')
  const closed = i.status === 'closed', ringing = i.status === 'ringing'
  const send = async () => { const body = draft.trim(); if (!body) return; setDraft(''); if (!(await act(i, 'reply', { body }))) setDraft(body) }
  const lastClient = [...i.messages].reverse().find(m => m.sender === 'customer')
  return (
    <section className={`chat ${i.kind} ${i.status}${i.outcome ? ` o-${i.outcome}` : ''}`} aria-label={`Chat with ${i.customer_name}`}>
      <header><b>{i.customer_name}</b>
        {closed ? <span>{outcomeLabel(i.outcome)}</span> : lastClient && i.status !== 'answered' && <span>{ringing ? 'calling for' : 'waiting'} {mmss(now - new Date(ringing ? i.arrives_at : lastClient.at))}</span>}
        {closed && !readOnly && <button className="plain" onClick={onHide}>Hide</button>}
        {i.status === 'active' && !readOnly && <button className="plain" onClick={() => window.confirm('End this chat? It is scored as it stands.') && act(i, 'resolve')}>End chat</button>}
      </header>
      {i.escalation && <p className="chat-about">{i.subject}</p>}
      {!closed && !i.escalation && <Fuse i={i} now={now} />}
      <ol ref={end} className="bubbles">{i.messages.map(m => <li key={m.id} className={m.sender}><p>{m.body}</p><time>{hhmm(m.at)}</time></li>)}</ol>
      <Rating r={i.rating} />
      {ringing && !readOnly && <button className="answer" onClick={() => act(i, 'accept')}>Answer chat</button>}
      {talking && !readOnly && (
        <form onSubmit={e => { e.preventDefault(); send() }}>
          <textarea rows={2} aria-label={`Message to ${i.customer_name}`} placeholder="Type a message" value={draft} maxLength={3000} onChange={e => setDraft(e.target.value)}
            onPaste={noPaste} onDrop={noPaste} onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send() } }} />
          <button disabled={!draft.trim()}>Send</button>
        </form>
      )}
    </section>
  )
}

const escalations = { billing: 'Billing', sales: 'Sales', decision: 'Decision', management: 'Management' }

function Escalate({ items, onSend }) {
  const empty = { category: 'billing', item_id: '', body: '' }
  const [f, setF] = useState(null)
  if (!f) return <button className="secondary" onClick={() => setF(empty)}>Escalate to the owner</button>
  const send = async e => { e.preventDefault(); if (await onSend({ ...f, item_id: Number(f.item_id) })) setF(null) }
  return (
    <form className="escalate" onSubmit={send}>
      <label>Escalation to<select value={f.category} onChange={e => setF({ ...f, category: e.target.value })}>
        {Object.entries(escalations).map(([k, v]) => <option key={k} value={k}>{k === 'management' ? 'Management' : `Owner, ${v.toLowerCase()}`}</option>)}</select></label>
      <label>About<select required value={f.item_id} onChange={e => setF({ ...f, item_id: e.target.value })}>
        <option value="">Choose a ticket or chat</option>{items.map(i => <option key={i.id} value={i.id}>{i.number}, {i.customer_name || i.subject}</option>)}</select></label>
      <label>What has to be decided?<textarea rows={4} required maxLength={4000} value={f.body} onPaste={noPaste} onDrop={noPaste} onChange={e => setF({ ...f, body: e.target.value })}
        placeholder="Client, what they want, numbers and dates" /></label>
      <div className="reply-actions"><button>Send escalation</button><button type="button" className="plain" onClick={() => setF(null)}>Cancel</button></div>
    </form>
  )
}

const isChat = i => i.kind === 'chat' || i.kind === 'owner'
let audio
function beep(freq) {
  try {
    audio ||= new AudioContext()
    const o = audio.createOscillator(), g = audio.createGain()
    o.frequency.value = freq; g.gain.setValueAtTime(0.08, audio.currentTime); g.gain.exponentialRampToValueAtTime(0.0001, audio.currentTime + 0.35)
    o.connect(g).connect(audio.destination); o.start(); o.stop(audio.currentTime + 0.35)
  } catch { /* no sound available */ }
}

export default function Desk({ s, reload, skew, offline, readOnly }) {
  const [now, setNow] = useState(Date.now() + skew.current)
  const [selected, setSelected] = useState(null)
  const [hidden, setHidden] = useState([])
  const [err, setErr] = useState('')
  const [sound, setSound] = useState(() => localStorage.getItem('desk-sound') !== 'off')
  const key = `desk-drafts-${s.id}`
  const [drafts, setDrafts] = useState(() => JSON.parse(sessionStorage.getItem(key) || '{}'))
  useEffect(() => { sessionStorage.setItem(key, JSON.stringify(drafts)) }, [key, drafts])
  useEffect(() => { const t = setInterval(() => setNow(Date.now() + skew.current), 1000); return () => clearInterval(t) }, [skew])

  const work = s.items.filter(i => !isChat(i))
  const chats = s.items.filter(i => isChat(i) && !hidden.includes(i.id) && !(readOnly && i.status === 'closed'))
    .sort((a, b) => !!b.escalation - !!a.escalation)  // your own escalations stay in view under the form
  const waiting = s.items.filter(i => ['open', 'customer_reply', 'ringing', 'firing'].includes(i.status)).length

  const act = async (i, action, body = {}) => {
    setErr('')
    try { await api(`/api/shifts/${s.id}/items/${i.id}/${action}`, { method: 'POST', body }); return true }
    catch (e) { setErr(e.message); return false }
    finally { reload() }
  }
  const escalate = async body => {
    setErr('')
    try { await api(`/api/shifts/${s.id}/escalate`, { method: 'POST', body }); return true }
    catch (e) { setErr(e.message); return false }
    finally { reload() }
  }
  const selectedItem = work.find(i => i.id === selected)
  // what is on the screen counts as read
  useEffect(() => { if (selectedItem?.unread && !readOnly) act(selectedItem, 'read') }, [selectedItem?.id, selectedItem?.unread]) // eslint-disable-line

  // a sound for every message, call or alert that arrives
  const incoming = useMemo(() => s.items.reduce((n, i) => n + i.messages.filter(m => m.sender === 'customer' || m.sender === 'system').length, 0), [s])
  const seen = useRef(incoming)
  useEffect(() => { if (incoming > seen.current && sound && !readOnly) beep(s.items.some(i => i.status === 'firing' || i.status === 'ringing') ? 880 : 520); seen.current = incoming }, [incoming]) // eslint-disable-line
  useEffect(() => { document.title = waiting ? `(${waiting}) Support desk` : 'Support desk'; return () => { document.title = 'Linux Training' } }, [waiting])

  const setDraft = id => v => setDrafts(d => ({ ...d, [id]: v }))
  const end = async () => {
    if (!window.confirm('End the shift now? Everything still open counts as not finished.')) return
    try { await api(`/api/shifts/${s.id}/end`, { method: 'POST' }) } catch (e) { setErr(e.message) }
    reload()
  }
  const noCopy = e => e.preventDefault()  // like the labs: tasks may not be copied into an AI chat
  const left = new Date(s.ends_at) - now
  return (
    <div className="desk no-copy" onCopy={noCopy} onCut={noCopy} onContextMenu={noCopy} onDragStart={noCopy}>
      <header className="desk-bar">
        <b className={left < 300000 ? 'time low' : 'time'}>{mmss(Math.max(0, left))}</b><span>left in your {s.profile_name} shift</span>
        <span className="desk-wait">{waiting ? `${waiting} waiting for you` : 'Nobody is waiting'}</span>
        {s.complaints?.length > 0 && <span className="desk-complaints" title={s.complaints.map(c => c.text).join('\n')}>{s.complaints.length} {s.complaints.length === 1 ? 'complaint' : 'complaints'} from the owner</span>}
        {(err || offline) && <span className="desk-err" role="alert">{err || 'Connection lost, trying again'}</span>}
        <span className="spacer" />
        {readOnly ? <span>You are watching. Only the technician can answer.</span> : <>
          <button className="plain" aria-pressed={sound} onClick={() => { localStorage.setItem('desk-sound', sound ? 'off' : 'on'); setSound(!sound) }}>Sound {sound ? 'on' : 'off'}</button>
          <button className="plain" onClick={end}>End shift</button></>}
      </header>
      <Monitoring hosts={s.hosts} onOpen={setSelected} />
      <div className="desk-cols">
        <Queue items={work} selected={selected} onOpen={setSelected} now={now} />
        <section className="workspace">
          {!selectedItem && <p className="empty">Choose a ticket or alert from the queue. The most urgent one is not always the oldest.</p>}
          {/* items with a running server stay mounted, so its console is not lost while you work on something else */}
          {work.filter(i => i.id === selected || (i.server?.status === 'ready' && i.status !== 'closed')).map(i => (
            <Item key={i.id} i={i} now={now} act={act} draft={drafts[i.id] || ''} setDraft={setDraft(i.id)} readOnly={readOnly} visible={i.id === selected} />
          ))}
        </section>
        <aside className="chats" aria-label="Live chats">
          <h2>Live chats <span className="muted">{chats.filter(c => c.status !== 'closed').length} open</span></h2>
          {!readOnly && <Escalate items={s.items.filter(i => i.kind !== 'owner')} onSend={escalate} />}
          {chats.map(i => <Chat key={i.id} i={i} now={now} act={act} draft={drafts[i.id] || ''} setDraft={setDraft(i.id)} readOnly={readOnly} onHide={() => setHidden([...hidden, i.id])} />)}
          {!chats.length && <p className="muted">No chats at the moment. A new one appears here.</p>}
        </aside>
      </div>
    </div>
  )
}
