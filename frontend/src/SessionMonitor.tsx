import { useState } from 'react'
import { Evaluation } from './Evaluation'
import { Activity, ArrowUpRight, Orbit } from 'lucide-react'

const key = 'quickcomm-monitor-23'
export type Run = { time: string; result: string; ms: number }
function read(): Run[] {
  try {
    const rows = JSON.parse(sessionStorage.getItem(key) || '[]')
    return Array.isArray(rows)
      ? rows
          .filter(
            (x) =>
              x &&
              typeof x.time === 'string' &&
              typeof x.result === 'string' &&
              Number.isFinite(x.ms),
          )
          .slice(0, 50)
      : []
  } catch {
    return []
  }
}

export function recordRun(result: string, ms: number) {
  try {
    sessionStorage.setItem(
      key,
      JSON.stringify(
        [{ time: new Date().toISOString(), result, ms }, ...read()].slice(
          0,
          50,
        ),
      ),
    )
  } catch {
    /* The lab keeps working when browser storage is unavailable. */
  }
}

function Session() {
  const [rows, show] = useState(read)
  const successes = rows.filter((x) => x.result !== 'Error')
  const timings = successes.map((r) => r.ms).sort((a, b) => a - b)
  const p95 = timings[Math.ceil(timings.length * 0.95) - 1]
  return (
    <div className="mon-card">
      <div className="mon-row">
        <h3>Browser inference</h3>
        {rows.length > 0 && (
          <button
            onClick={() => {
              sessionStorage.removeItem(key)
              show([])
            }}
          >
            Clear history
          </button>
        )}
      </div>
      <p>
        Last 50 attempts in this tab. Inference time excludes model downloads
        and loading.
      </p>
      <div className="mon-stats">
        {[
          ['Decisions', successes.length],
          ['Errors', rows.length - successes.length],
          [
            '95th percentile',
            p95 === undefined ? '—' : (p95 / 1000).toFixed(1) + ' s',
          ],
        ].map(([label, value]) => (
          <div key={label}>
            <small>{label}</small>
            <h2>{value}</h2>
          </div>
        ))}
      </div>
      {rows.length === 0 ? (
        <div className="mon-empty">
          <Activity />
          <p>No decisions yet in this tab.</p>
          <a href="./">
            Run the report lab <ArrowUpRight />
          </a>
        </div>
      ) : (
        rows.map((r, i) => (
          <div className="mon-row mon-event" key={i}>
            <small>{new Date(r.time).toLocaleTimeString()}</small>
            <b className={r.result === 'Error' ? 'mon-bad' : 'mon-good'}>
              {r.result}
            </b>
            <span>
              {r.result === 'Error' ? '—' : (r.ms / 1000).toFixed(1) + ' s'}
            </span>
          </div>
        ))
      )}
    </div>
  )
}

export function PublicMonitor() {
  const [session, set] = useState(false)
  return (
    <main className="mon-public monitor">
      <div className="mon-row mon-brand">
        <b>
          <Orbit /> QuickCommAI
        </b>
        <a href="./">
          Report lab <ArrowUpRight />
        </a>
      </div>
      <h1>AI monitoring</h1>
      <div className="mon-tabs">
        <button aria-pressed={!session} onClick={() => set(false)}>
          Model evaluation
        </button>
        <button aria-pressed={session} onClick={() => set(true)}>
          This browser session
        </button>
      </div>
      {session ? <Session /> : <Evaluation />}
    </main>
  )
}
