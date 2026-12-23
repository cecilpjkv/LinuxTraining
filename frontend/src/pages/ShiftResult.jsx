import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, fmtDate } from '../api.js'
import { outcomeLabel, Rating, Stars, Thread } from './Desk.jsx'
import { clock } from './ShiftHome.jsx'
import './desk.css'

const kinds = { steps: 'Steps tickets', server: 'Server tickets', chat: 'Live chats', alert: 'Alerts', owner: 'The owner' }
const Points = ({ rows }) => (
  <table className="points"><tbody>{rows.map(r => <tr key={r.label}><td>{r.label}</td><td className={r.points <= 0 && r.max > 0 ? 'bad' : r.points >= r.max ? 'ok' : ''}>{r.points} / {r.max}</td></tr>)}</tbody></table>
)

const verdict = c => (c.passed ? 'Passed' : c.percent >= 35 ? 'Partly' : 'Failed')
const complaintKinds = { handling: 'Ticket handling', escalation: 'Escalation', wording: 'Wording', delay: 'Overall delay' }

// The administrator marks a ticket, chat or alert as reviewed; the technician reads the comment.
function Review({ i, admin }) {
  const [saved, setSaved] = useState(i.review)
  const [text, setText] = useState(i.review?.comment || '')
  const [err, setErr] = useState('')
  const by = saved && <p className="muted small">Reviewed by {saved.by}, {fmtDate(saved.at)}</p>
  if (i.kind === 'owner' || (!admin && !saved)) return null
  if (!admin) return <><h3>Review</h3>{saved.comment && <p className="pre">{saved.comment}</p>}{by}</>
  const save = async e => {
    e.preventDefault(); setErr('')
    try { setSaved(await api(`/api/admin/work/${i.id}/review`, { method: 'PUT', body: { comment: text } })) } catch (x) { setErr(x.message) }
  }
  return (
    <form className="review" onSubmit={save}><h3>Your review</h3>
      <label>Comment for the technician<textarea rows={3} maxLength={2000} value={text} onChange={e => setText(e.target.value)} /></label>
      {err && <p className="error">{err}</p>}{by}
      <button className="small">{saved ? 'Update review' : 'Mark as reviewed'}</button>
    </form>
  )
}

function Detail({ i, admin, open }) {
  const r = i.result || {}
  return (
    <details className="card result-item" open={open} ref={el => { if (open && el && !el.dataset.shown) { el.dataset.shown = 1; el.scrollIntoView() } }}>
      <summary><span>{i.number}</span><b>{i.subject}</b><span>{i.rating ? <Stars n={i.rating.stars} /> : outcomeLabel(i.outcome)}</span><span>{i.score == null ? 'Not counted' : `${i.score}%`}</span></summary>
      <div className="result-cols">
        <div>
          {r.qa && <><h3>Internal QA</h3><table className="points"><tbody>{r.qa.map(c => <tr key={c.key}><td>{c.label}</td><td className={c.passed ? 'ok' : 'bad'}>{verdict(c)}, {c.percent}%</td></tr>)}</tbody></table></>}
          {i.rating && <><h3>Client’s rating</h3><Rating r={i.rating} />{i.rating.client && <p className="muted small">{i.rating.client}. Had to write again {i.rating.follow_ups} times.</p>}</>}
          <h3>How it was handled</h3>{r.timeliness && <Points rows={r.timeliness} />}
          {r.categories?.length > 0 && <><h3>Quality</h3><Points rows={r.categories} /></>}
          {r.breakdown?.length > 0 && <><h3>Server checks</h3><Points rows={r.breakdown.map(b => ({ label: b.label, points: b.points, max: b.max ?? 0 }))} /></>}
          {r.items?.length > 0 && <><h3>Expected in the final reply</h3><ul className="checks">{r.items.map((x, n) => <li key={n} className={x.passed ? 'ok' : 'bad'}>{x.passed ? 'Included' : 'Missing'}: {x.description}</li>)}</ul></>}
          {r.asks?.length > 0 && <><h3>Questions the client asked back</h3><ul className="checks">{r.asks.map((a, n) => <li key={n} className={a.percent ? 'ok' : 'bad'}>{a.percent ? `Answered (${a.percent}%)` : a.unapproved ? 'Decided without asking the owner' : 'Not answered'}: {a.question}{!a.percent && <div className="muted">Expected: {a.expected.join('; ')}</div>}</li>)}</ul></>}
          {r.info && <><h3>What the client had to be asked</h3><ul className="checks">{r.info.topics.map(t => <li key={t.label} className={t.asked ? 'ok' : t.needed ? 'bad' : 'muted'}>{t.asked ? 'Asked' : t.needed ? 'Not asked, but needed' : 'Not asked'}: {t.label}{!t.asked && t.needed && <div className="muted">The answer would have been: {t.answer}</div>}</li>)}</ul></>}
          {r.wording?.map(w => <div key={w.kind}><h3>{w.label} (−{w.deduction})</h3><ul className="checks">{w.found.map(x => <li key={x} className="bad">{x}</li>)}</ul></div>)}
          {(r.violations || []).map((v, n) => <p key={n} className="bad">{v.description} (−{v.deduction})</p>)}
          {r.issues?.length > 0 && <><h3>Language</h3><ul className="checks">{r.issues.map((x, n) => <li key={n}>{x.message}{x.excerpt && `: “${x.excerpt}”`}</li>)}</ul></>}
          {r.root_cause && <><h3>What was really wrong</h3><p>{r.root_cause}</p><p>{r.resolution}</p></>}
          {r.events?.length > 0 && <><h3>Chat steps</h3><ul className="checks">{r.events.map((e, n) => <li key={n} className={e.points < 0 ? 'bad' : ''}>{e.description}</li>)}</ul></>}
          {admin && i.attempt_id && <p><Link to={`/admin/attempts/${i.attempt_id}`}>Commands typed on the server</Link></p>}
        </div>
        <div><h3>Conversation</h3><Thread messages={i.messages} client={i.customer_name || 'Client'} /><Review i={i} admin={admin} /></div>
      </div>
    </details>
  )
}

const score = v => (v == null ? '—' : `${v}%`)
export const typingText = t => (t?.words ? `${t.words} words${t.speed ? `, ${t.speed} per minute` : ''}` : '—')

export function Advice({ a }) {
  const lists = [['What to improve', a.improve, 'Nothing stands out. Keep it up.'], ['Where to speed up', a.faster, 'You were fast enough everywhere.']]
  return <div className="advice">{lists.map(([title, rows, none]) => <section key={title}><h3>{title}</h3>{rows.length ? <ol>{rows.map(r => <li key={r}>{r}</li>)}</ol> : <p>{none}</p>}</section>)}</div>
}

export default function ShiftResult({ s, admin }) {
  const m = s.summary
  const picked = Number(useSearchParams()[0].get('item'))
  const pct = (a, b) => (b ? `${Math.round((100 * a) / b)}%` : '—')
  return (
    <>
      <section className="card">
        <h1>{s.profile_name} shift: {s.score == null ? 'not scored' : <span className={s.passed ? 'ok' : 'bad'}>{s.score}%, {s.passed ? 'passed' : 'not passed'}</span>}</h1>
        <p className="muted">{fmtDate(s.started_at)} to {fmtDate(s.ended_at)}, {s.end_reason}. The pass mark is {s.config.pass_score}%.</p>
        <div className="verdicts">
          <section><h2>Internal QA</h2><p className="figure">{s.score == null ? '—' : `${s.score}%`}</p>
            <table className="points"><tbody>{Object.entries(m.qa || {}).map(([k, c]) => <tr key={k}><td>{c.label}</td><td className={c.passed === c.count ? 'ok' : c.passed ? '' : 'bad'}>{c.passed} of {c.count}</td></tr>)}</tbody></table></section>
          <section><h2>Client rating</h2><p className="figure">{m.rating ? `${m.rating} of 5` : '—'}</p>
            <ul className="plain-list">{s.items.filter(i => i.rating).map(i => <li key={i.id}><Stars n={i.rating.stars} /> {i.customer_name}{i.rating.client && <span className="muted">, {i.rating.client.split(' ')[0].toLowerCase()}</span>}</li>)}</ul></section>
          <section><h2>Owner’s complaints</h2><p className="figure">{(m.complaints || []).length}</p>
            {m.complaints?.length ? <ul className="plain-list">{m.complaints.map((c, n) => <li key={n}><b>{complaintKinds[c.kind]}</b> {c.text}</li>)}</ul> : <p>Raymond has nothing to complain about.</p>}</section>
        </div>
        {m.advice && <Advice a={m.advice} />}
        <dl className="facts wide">
          {m.skills && <><dt>Analytical ability</dt><dd>{score(m.skills.analytical)}</dd><dt>Technical ability</dt><dd>{score(m.skills.technical)}</dd><dt>Typing</dt><dd>{typingText(m.skills.typing)}</dd></>}
          <dt>Solved</dt><dd>{m.resolved} of {m.items}</dd>
          <dt>Average first response</dt><dd>{clock(m.first_reply_seconds)}</dd>
          <dt>Responded in time</dt><dd>{pct(m.items - m.late_replies, m.items)}</dd>
          <dt>Solved in time</dt><dd>{pct(m.items - m.late_resolutions, m.items)}</dd>
          <dt>Most urgent first</dt><dd>{m.priority_choices ? `${m.priority_right} of ${m.priority_choices} choices` : 'Never had to choose'}</dd>
          <dt>Handled at the same time</dt><dd>up to {m.peak_parallel}</dd>
          {m.escalations > 0 && <><dt>Escalations</dt><dd>{m.escalations_right} of {m.escalations} were right and complete</dd></>}
          {m.unapproved > 0 && <><dt>Decided without the owner</dt><dd>{m.unapproved}</dd></>}
          <dt>Times a client had to chase</dt><dd>{m.nudges}</dd>
          <dt>Chats lost</dt><dd>{m.lost_chats}</dd>
          {m.cancelled > 0 && <><dt>Clients who cancelled</dt><dd>{m.cancelled}</dd></>}
        </dl>
        <table><thead><tr><th>Work</th><th>Solved</th><th>Score</th></tr></thead>
          <tbody>{Object.entries(m.kinds || {}).map(([k, v]) => <tr key={k}><td>{kinds[k]}</td><td>{v.resolved} of {v.count}</td><td>{v.score}%</td></tr>)}</tbody></table>
        <p><Link to={admin ? '/admin/shifts' : '/'}>{admin ? 'All shifts' : 'Start another shift'}</Link></p>
      </section>
      {s.items.map(i => <Detail key={i.id} i={i} admin={admin} open={i.id === picked} />)}
    </>
  )
}
