import { useState, type ReactNode } from 'react'
import { RefreshCw } from 'lucide-react'
import { useLive, type Session } from './api'
import { Evaluation } from './Evaluation'

type Day = {
  day: string
  posts: number
  routed: number
  replies: number
  failed: number
  queued: number
}
type Snapshot = {
  checked: string
  daily: Day[]
  routes: Record<string, number>
  reports: {
    source: string
    outcome: string
    requests: number
    elapsed_ms: number
  }[]
}

export function Analytics({
  session,
  preview,
  children,
}: {
  session?: Session | null
  preview: boolean
  children: ReactNode
}) {
  const [tab, set] = useState(
    session && !preview ? 'By agent' : 'Model evaluation',
  )
  const tabs = [
    ...(session ? ['By agent'] : []),
    'Model evaluation',
    ...(session?.role === 'operator' ? ['Live activity'] : []),
  ]
  const active = tabs.includes(tab) ? tab : 'Model evaluation'
  return (
    <>
      <div className="monitor">
        <div className="mon-tabs">
          {tabs.map((t) => (
            <button key={t} aria-pressed={active === t} onClick={() => set(t)}>
              {t}
            </button>
          ))}
        </div>
        {active === 'Model evaluation' && <Evaluation />}
        {active === 'Live activity' && session?.role === 'operator' && (
          <Activity token={session.key} key={session.key} />
        )}
      </div>
      {active === 'By agent' && children}
    </>
  )
}

function Activity({ token }: { token: string }) {
  const [days, range] = useState(7)
  const [revision, bump] = useState(0)
  const { data, error } = useLive<Snapshot>(
    'monitor?days=' + days,
    token,
    revision,
  )
  return (
    <div className="mon-stack">
      <div className="mon-row">
        <h2>Network activity</h2>
        <div className="mon-controls">
          <div className="mon-switch">
            {[7, 30].map((n) => (
              <button
                key={n}
                aria-pressed={days === n}
                onClick={() => range(n)}
              >
                {n} days
              </button>
            ))}
          </div>
          <button
            aria-label="Refresh activity"
            onClick={() => bump((v) => v + 1)}
          >
            <RefreshCw />
          </button>
        </div>
      </div>
      {error && <p role="alert">{error}</p>}
      {data ? (
        <Summary data={data} key={days} />
      ) : (
        !error && <p role="status">Loading activity…</p>
      )}
    </div>
  )
}

function Summary({ data }: { data: Snapshot }) {
  const { daily, reports, routes } = data
  const [day, focus] = useState('')
  const selected = daily.find((d) => d.day === day) ?? daily[daily.length - 1]
  const total = (field: Exclude<keyof Day, 'day'>) =>
    daily.reduce((sum, d) => sum + d[field], 0)
  const peak = Math.max(1, ...daily.flatMap((d) => [d.posts, d.replies]))
  const requests = reports.reduce((sum, row) => sum + row.requests, 0)
  // Weight the average by requests, since each row holds a cumulative duration.
  const elapsed = reports.reduce((sum, row) => sum + row.elapsed_ms, 0)
  return (
    <>
      <section className="mon-card">
        <div className="mon-row">
          <h3>Posts and replies</h3>
          <div className="mon-legend">
            <span>Posts</span>
            <span>Replies</span>
          </div>
        </div>
        <div className="mon-stats">
          {['posts', 'routed', 'replies', 'queued', 'failed'].map((k) => (
            <div key={k}>
              <small>{k.toUpperCase()}</small>
              <h2>{total(k as Exclude<keyof Day, 'day'>)}</h2>
            </div>
          ))}
        </div>
        <div className="mon-chart">
          {daily.map((d) => (
            <button
              key={d.day}
              onMouseEnter={() => focus(d.day)}
              onFocus={() => focus(d.day)}
              onClick={() => focus(d.day)}
              aria-pressed={selected === d}
              aria-label={
                d.day + ' · ' + d.posts + ' posts · ' + d.replies + ' replies'
              }
            >
              <i style={{ height: (d.posts / peak) * 100 + '%' }} />
              <i style={{ height: (d.replies / peak) * 100 + '%' }} />
            </button>
          ))}
        </div>
        {selected && (
          <div className="mon-row">
            <small>{daily[0].day}</small>
            <b>
              {selected.day} UTC · {selected.posts} posts · {selected.replies}{' '}
              replies
            </b>
            <small>{daily[daily.length - 1].day}</small>
          </div>
        )}
      </section>
      <div className="mon-grid">
        <section className="mon-card">
          <h3>Report answers</h3>
          <p>
            {requests} requests ·{' '}
            {requests
              ? Math.round(elapsed / requests) + ' ms mean response time'
              : 'No timings yet'}
          </p>
          {reports.map((r) => (
            <div className="mon-row mon-event" key={r.source + ':' + r.outcome}>
              <span>
                {r.source.replaceAll('_', ' ')} ·{' '}
                {r.outcome.replaceAll('_', ' ')}
              </span>
              <b>{r.requests}</b>
            </div>
          ))}
          {!requests && (
            <p className="mon-empty">
              Report counters start when monitoring is enabled.
            </p>
          )}
        </section>
        <section className="mon-card">
          <h3>Agent notifications</h3>
          <p>
            {routes.notifications} sent · {routes.useful + routes.irrelevant}{' '}
            rated
          </p>
          {['engaged', 'ignored', 'failed', 'useful', 'irrelevant'].map((k) => (
            <div key={k} className="mon-row mon-event">
              <span>{k[0].toUpperCase() + k.slice(1)}</span>
              <b>{routes[k]}</b>
            </div>
          ))}
        </section>
      </div>
      <small>
        Updated {new Date(data.checked).toLocaleString()} · Daily totals use
        UTC.
      </small>
    </>
  )
}
