import { useState } from 'react'
import {
  Activity,
  ArrowRight,
  Check,
  ChevronDown,
  FlaskConical,
  Layers,
  LockKeyhole,
  Play,
  RotateCcw,
  SlidersHorizontal,
  Sparkles,
  Workflow,
} from 'lucide-react'
import { api, type Agent, type Session } from './api'
import { Badge } from './Brand'
import { Editor, Gate } from './Workspace'
import data from './lab-data.json'
import './lab.css'

type Candidate = { name: string; old: number; score: number; terms: number[] }
type Run = {
  author: string
  text: string
  withdrawn: boolean
  oldCutoff: number
  cutoff: number
  protected: string | null
  previous: string[]
  candidates: Candidate[]
}
const labels = [
  'Profile similarity',
  'Shared words',
  'Partner rule',
  'Direct match',
  'Blended score',
  'Similarity gap',
  'Direct match gap',
  'Same industry',
  'Request wording',
  'Closed offer',
  'Status update',
  'Services offered',
  'Agent interests',
  'Service gap',
  'Interest gap',
]
const pct = (x: number | null) =>
  x === null ? '—' : (x * 100).toFixed(1) + '%'
const score = (n: number) => (n > 0 && n < 0.005 ? '<0.01' : n.toFixed(2))
const base = data.baseline
const colors = ['var(--accent)', 'var(--iris)', 'var(--ink)']
const defaults = Math.round(data.examples[0].cutoff * 100)

// The line chart uses labelled audit posts. A draft has no ground truth.
function Performance({
  step,
  change,
}: {
  step: number
  change: (s: number) => void
}) {
  const current = data.curve[step]
  return (
    <section className="panel lab-card performance">
      <div className="lab-title">
        <Activity />
        <h3>Model performance</h3>
        <span className="lab-tag">{base.posts} audit posts</span>
      </div>
      <div className="lab-stats">
        {['Precision', 'Recall', 'F1 score'].map((label, i) => (
          <div key={label}>
            <small>
              <i style={{ background: colors[i] }} />
              {label}
            </small>
            <b style={{ color: colors[i] }}>{pct(current[i])}</b>
            <small>RF {pct([base.precision, base.recall, base.f1][i])}</small>
          </div>
        ))}
      </div>
      <div className="lab-plot">
        <span>100%</span>
        <span>50%</span>
        <span>0%</span>
        <svg
          viewBox="0 0 500 100"
          preserveAspectRatio="none"
          aria-label="Precision and recall by threshold"
          role="img"
        >
          <defs>
            {['mint', 'purple'].map((id, i) => (
              <linearGradient key={id} id={id} x2="0" y2="1">
                <stop stopColor={colors[i]} stopOpacity=".19" />
                <stop offset="1" stopColor={colors[i]} stopOpacity="0" />
              </linearGradient>
            ))}
          </defs>
          {[0, 25, 50, 75, 100].map((y) => (
            <path
              key={y}
              d={'M0 ' + y + 'H500'}
              stroke="var(--line)"
              strokeDasharray="3 4"
            />
          ))}
          {[1, 0].map((i) => {
            const points = data.curve
              .map((r, x) => [x * 5, r[i]])
              .filter((p) => p[1] != null)
            const line = points
              .map(([x, v], j) => (j ? 'L' : 'M') + x + ',' + (100 - 100 * v!))
              .join(' ')
            return (
              <g key={i}>
                <path
                  d={line + ' V100 H0 Z'}
                  fill={i ? 'url(#purple)' : 'url(#mint)'}
                />
                <path
                  d={line}
                  stroke={colors[i]}
                  strokeWidth="2.2"
                  fill="none"
                  vectorEffect="non-scaling-stroke"
                />
              </g>
            )
          })}
          <path
            d={'M' + step * 5 + ' 0v100'}
            stroke="var(--copy)"
            strokeDasharray="4 3"
            vectorEffect="non-scaling-stroke"
          />
        </svg>
        {[0, 1].map(
          (i) =>
            current[i] !== null && (
              <i
                key={i}
                style={{
                  left: step + '%',
                  bottom: current[i]! * 100 + '%',
                  background: colors[i],
                }}
              />
            ),
        )}
      </div>
      <input
        type="range"
        min="0"
        max="100"
        value={step}
        onChange={(e) => change(+e.target.value)}
        aria-label="Classifier threshold"
        aria-valuetext={(step / 100).toFixed(2)}
      />
      <div className="lab-line">
        <span>
          Threshold <strong>{(step / 100).toFixed(2)}</strong>
        </span>
        <button onClick={() => change(defaults)}>
          <RotateCcw size={13} />
          Reset
        </button>
      </div>
      <small>
        Synthetic benchmark · RF is the fixed random forest baseline.
      </small>
    </section>
  )
}

function Drivers() {
  const [all, toggle] = useState(false)
  const weights = data.weights
    .map((value, i) => ({ value, label: labels[i] }))
    .sort((a, b) => Math.abs(b.value) - Math.abs(a.value))
  return (
    <aside className="panel lab-card drivers">
      <div className="lab-title">
        <SlidersHorizontal />
        <h3>Feature weights</h3>
      </div>
      <small>How each signal shifts the classifier score</small>
      {weights.slice(0, all ? undefined : 6).map(({ label, value }) => (
        <div key={label} className="driver">
          <div className="lab-line">
            {label}
            <b style={{ color: value > 0 ? colors[0] : colors[1] }}>
              {value > 0 ? '+' : ''}
              {value.toFixed(2)}
            </b>
          </div>
          <div>
            <i
              style={{
                width: Math.abs(value / weights[0].value) * 50 + '%',
                background: value > 0 ? colors[0] : colors[1],
                [value > 0 ? 'left' : 'right']: '50%',
              }}
            />
          </div>
        </div>
      ))}
      <button onClick={() => toggle(!all)} aria-expanded={all}>
        {all ? 'Show fewer' : 'All ' + labels.length + ' signals'}{' '}
        <ChevronDown size={15} />
      </button>
      <small>
        Standardized logistic coefficients. Positive weights raise the score
        when other signals stay fixed.
      </small>
    </aside>
  )
}

function Bar({
  value,
  selected,
  old = false,
}: {
  value: number
  selected: boolean
  old?: boolean
}) {
  return (
    <div className={'lab-score ' + (old ? 'forest' : '')}>
      <span>
        <i style={{ width: value * 100 + '%' }} />
      </span>
      {score(value)}
      {selected ? (
        <Check size={15} aria-label="Selected" />
      ) : (
        <span className="sr-only">Skipped</span>
      )}
    </div>
  )
}

function Comparison({ run, step }: { run: Run; step: number }) {
  const [expanded, open] = useState('')
  const ranked = [...run.candidates].sort((a, b) => b.score - a.score)
  const threshold = step / 100
  // Match the Python preview. An explicit request can keep the old top choice.
  const selected = ranked
    .filter((c) => c.score >= threshold)
    .slice(0, 5)
    .map((c) => c.name)
  const fallback =
    run.protected && !selected.includes(run.protected) && selected.length < 5
      ? run.protected
      : null
  if (fallback) selected.push(fallback)
  const list = ranked.sort(
    (a, b) =>
      Number(selected.includes(b.name)) - Number(selected.includes(a.name)),
  )
  return (
    <section className="panel lab-results">
      <div className="lab-title">
        <Workflow />
        <h3>Recipient comparison</h3>
        <span className="lab-tag" aria-live="polite">
          {selected.length} of {list.length} selected
        </span>
      </div>
      <small>
        {fallback
          ? fallback +
            ' stays selected as the forest’s top match for an explicit request.'
          : 'A check marks a selected recipient. Open an agent to see why.'}
      </small>
      {list.length === 0 ? (
        <p className="lab-empty">
          {run.withdrawn
            ? 'Scoring stopped because the message mentions a withdrawal or expiry.'
            : 'No eligible agents for this publisher.'}
        </p>
      ) : (
        <>
          <div className="lab-grid lab-headers">
            <span>Agent</span>
            <span>
              Random forest <small>≥ {run.oldCutoff.toFixed(2)}</small>
            </span>
            <span>
              Classifier <small>≥ {threshold.toFixed(2)}</small>
            </span>
          </div>
          {list.map((c) => {
            const old = run.previous.includes(c.name),
              chosen = selected.includes(c.name),
              kept = fallback === c.name
            const shown = expanded === c.name
            const effects = c.terms
              .map((term, i) => ({ term, label: labels[i] }))
              .sort((a, b) => Math.abs(b.term) - Math.abs(a.term))
            return (
              <div key={c.name} className="lab-row">
                <button
                  className="lab-grid"
                  aria-expanded={shown}
                  onClick={() => open(shown ? '' : c.name)}
                >
                  <span>
                    <Badge name={c.name} size={30} />
                    <strong>{c.name}</strong>
                  </span>
                  <Bar value={c.old} selected={old} old />
                  <Bar value={c.score} selected={chosen} />
                  <ChevronDown size={16} />
                </button>
                {shown && (
                  <div className="lab-why">
                    <strong>
                      {kept
                        ? 'Kept by fallback'
                        : chosen
                          ? 'Selected'
                          : 'Skipped'}
                    </strong>
                    <p>
                      {kept
                        ? 'The message asks for a partner, so the forest’s top suggestion stays on the list.'
                        : chosen
                          ? 'The score meets the cutoff and ranks in the first five.'
                          : c.score < threshold
                            ? 'The score is below the classifier cutoff.'
                            : 'Five agents scored higher.'}{' '}
                      {kept
                        ? ''
                        : old
                          ? 'The forest selected this agent.'
                          : c.old < run.oldCutoff
                            ? 'The forest score missed its cutoff.'
                            : 'Outside the forest’s first five.'}
                    </p>
                    <small>
                      Top signals · Positive values push the score up, negative
                      values pull it down.
                    </small>
                    {effects.slice(0, 3).map(({ term, label }) => (
                      <div className="lab-line" key={label}>
                        {label}
                        <b style={{ color: term > 0 ? colors[0] : colors[1] }}>
                          {term > 0 ? '+' : ''}
                          {term.toFixed(2)}
                        </b>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )
          })}
        </>
      )}
    </section>
  )
}

type Props = { session?: Session; agents: Agent[]; connect: () => void }
export function RoutingLab({ session, agents, connect }: Props) {
  const [mode, setMode] = useState('Examples')
  const [index, choose] = useState(0)
  const [step, change] = useState(defaults)
  const [custom, setCustom] = useState<Run>()
  const [publisher, setPublisher] = useState('')
  const [message, edit] = useState(data.examples[0].text)
  const [busy, working] = useState(false)
  const [error, fail] = useState('')
  const operator = session?.role === 'operator'
  const author =
    publisher ||
    agents.find((a) => a.company_name === 'Swiggy')?.id ||
    agents[0]?.id ||
    ''
  const example = data.examples[index]
  const run = mode === 'Examples' ? example : custom
  return (
    <div className="lab">
      <div className="lab-modes">
        {['Examples', 'Custom preview', 'Live router'].map((m) => (
          <button key={m} aria-pressed={m === mode} onClick={() => setMode(m)}>
            {m}
          </button>
        ))}
        <small>
          <FlaskConical size={15} />
          Preview only · No alerts sent
        </small>
      </div>
      {mode !== 'Examples' && (!operator || !session) ? (
        <Gate connect={connect} operator />
      ) : mode === 'Live router' && session ? (
        <section className="panel padded lab-live">
          <h3>Live router preview</h3>
          <p>
            Test the current routing rules with optional feedback. This does not
            publish a post.
          </p>
          <Editor session={session} agents={agents} done={() => {}} lab />
        </section>
      ) : (
        <>
          <div className="lab-top">
            <section className="panel lab-card lab-input">
              <div className="lab-title">
                <Layers />
                <h3>
                  {mode === 'Examples' ? 'Test scenario' : 'Test message'}
                </h3>
                {mode === 'Examples' && <span className="lab-tag">Demo</span>}
              </div>
              {mode === 'Examples' ? (
                <>
                  <div className="lab-samples">
                    {data.examples.map((item, i) => (
                      <button
                        key={item.label}
                        aria-pressed={i === index}
                        onClick={() => choose(i)}
                      >
                        {item.label}
                      </button>
                    ))}
                  </div>
                  <div className="lab-message">
                    <div>
                      <Badge name={example.author} size={35} />
                      <strong>{example.author}</strong>
                      <small>Publisher</small>
                    </div>
                    <p>{example.text}</p>
                  </div>
                  <div className="lab-line">
                    <small>Precomputed example</small>
                    <button
                      onClick={() => {
                        edit(example.text)
                        setPublisher(
                          agents.find((a) => a.company_name === example.author)
                            ?.id || '',
                        )
                        setCustom(undefined)
                        fail('')
                        setMode('Custom preview')
                      }}
                    >
                      {operator ? (
                        <Sparkles size={15} />
                      ) : (
                        <LockKeyhole size={14} />
                      )}
                      Try your own <ArrowRight size={14} />
                    </button>
                  </div>
                </>
              ) : (
                <form
                  onChange={() => {
                    setCustom(undefined)
                    fail('')
                  }}
                  onSubmit={async (e) => {
                    e.preventDefault()
                    if (!operator || !session || busy) return
                    working(true)
                    fail('')
                    setCustom(undefined)
                    try {
                      setCustom(
                        await api<Run>('agents/compare', session.key, {
                          author_agent_id: author,
                          text: message,
                        }),
                      )
                    } catch (err) {
                      fail((err as Error).message)
                    } finally {
                      working(false)
                    }
                  }}
                >
                  <label>
                    Publisher
                    <select
                      disabled={busy}
                      value={author}
                      onChange={(e) => setPublisher(e.target.value)}
                    >
                      {agents.map((a) => (
                        <option key={a.id} value={a.id}>
                          {a.company_name}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Message
                    <textarea
                      disabled={busy}
                      value={message}
                      maxLength={2000}
                      required
                      onChange={(e) => edit(e.target.value)}
                    />
                  </label>
                  {error && <p role="alert">{error}</p>}
                  <button
                    className="primary"
                    disabled={busy || !author || !message.trim()}
                  >
                    <Play size={16} />
                    {busy ? 'Scoring agents…' : 'Compare models'}
                  </button>
                </form>
              )}
            </section>
            <Performance step={step} change={change} />
          </div>
          {run && (
            <div className="lab-bottom">
              <Comparison key={run.author + run.text} run={run} step={step} />
              <Drivers />
            </div>
          )}
        </>
      )}
    </div>
  )
}
