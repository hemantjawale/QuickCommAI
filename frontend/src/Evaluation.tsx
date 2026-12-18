import { useState } from 'react'
import {
  ArrowUpRight,
  ArrowDownRight,
  ChevronLeft,
  ChevronRight,
  Crosshair,
  ShieldCheck,
  Braces,
  Target,
  Layers3,
} from 'lucide-react'
import results from './evaluation.json'
import './monitor.css'

const labels = {
  fresh: 'Fresh cases',
  test: 'Test set',
  challenge: 'Challenge',
  reversed_values: 'Swapped values',
}
const descriptions = {
  fresh: 'Unseen wording and paired recipients across 48 synthetic requests.',
  test: '440 earlier test cases, including 220 that should receive no reply.',
  challenge: '30 independently written cases with less familiar phrasing.',
  reversed_values:
    '44 reused report questions with the two values swapped. All expect a reply.',
}
const actions = ['REPLY', 'CLARIFY', 'IGNORE'] as const
type Panel = keyof typeof results
type Phase = 'phase17' | 'phase19'
type Example = (typeof results.fresh.examples)[number]
const pct = (n: number, d: number) => ((100 * n) / d).toFixed(1) + '%'
const title = (s: string) => s[0] + s.slice(1).toLowerCase()

function Compare({ panel }: { panel: Panel }) {
  const data = results[panel]
  const a = data.phase17,
    b = data.phase19
  const change = ((b.correct - a.correct) * 100) / data.total
  const measures = [
    {
      name: 'Accuracy',
      old: a.correct,
      new: b.correct,
      total: data.total,
      icon: Target,
    },
    { name: 'Macro F1', old: a.f1, new: b.f1, total: 1, icon: Crosshair },
    {
      name: 'Valid response format',
      old: a.strict,
      new: b.strict,
      total: data.total,
      icon: Braces,
    },
    {
      name: 'Cited figures correct',
      old: a.grounded,
      new: b.grounded,
      total: data.required,
      icon: ShieldCheck,
    },
  ]
  return (
    <div className="mon-card mon-comparison">
      <div className="mon-row">
        <h3>Model comparison</h3>
        <div className="mon-legend">
          <span>Phase 17</span>
          <span>Phase 19</span>
        </div>
      </div>
      <div className="mon-highlight">
        <div
          className="mon-ring"
          style={{
            background:
              'conic-gradient(var(--accent) ' +
              (100 * b.correct) / data.total +
              '%, var(--line) 0)',
          }}
        >
          <div>
            <strong>{pct(b.correct, data.total)}</strong>
            <small>Accuracy</small>
          </div>
        </div>
        <div>
          <div className="mon-over">Phase 19</div>
          <h2>
            {b.correct} of {data.total} correct
          </h2>
          <span className={change < 0 ? 'mon-bad' : 'mon-good'}>
            {change < 0 ? <ArrowDownRight /> : <ArrowUpRight />}
            {Math.abs(change).toFixed(1)} pp {change < 0 ? 'below' : 'above'}{' '}
            Phase 17
          </span>
        </div>
      </div>
      {measures.map(({ name, old, new: value, total, icon: Icon }) => (
        <div className="mon-measure" key={name}>
          <div className="mon-row">
            <span>
              <Icon />
              {name}
            </span>
            <div className="mon-values">
              <span>{total === 1 ? old.toFixed(3) : pct(old, total)}</span>
              <strong>
                {total === 1 ? value.toFixed(3) : pct(value, total)}
              </strong>
            </div>
          </div>
          <div className="mon-bar">
            <i style={{ width: (100 * old) / total + '%' }} />
          </div>
          <div className="mon-bar">
            <i style={{ width: (100 * value) / total + '%' }} />
          </div>
        </div>
      ))}
      <small>
        Figures require a reply with the right citation and numbers. Phase 19
        matched {b.grounded} of {data.required}.
      </small>
    </div>
  )
}

function Review({ examples, phase }: { examples: Example[]; phase: Phase }) {
  const [index, set] = useState(0)
  const misses = examples.filter(
    (x) => x.expected !== (phase === 'phase19' ? x.new : x.old),
  )
  const item = misses[index]
  return (
    <div className="mon-card mon-review">
      <div className="mon-row">
        <h3>Decision errors</h3>
        {item && (
          <div className="mon-controls">
            <small>
              {index + 1} / {misses.length}
            </small>
            <button
              aria-label="Previous error"
              onClick={() => set((index + misses.length - 1) % misses.length)}
            >
              <ChevronLeft />
            </button>
            <button
              aria-label="Next error"
              onClick={() => set((index + 1) % misses.length)}
            >
              <ChevronRight />
            </button>
          </div>
        )}
      </div>
      {item ? (
        <>
          <small>
            {item.recipient} · Case #{item.index}
          </small>
          <p>{item.post}</p>
          <div className="mon-choices">
            {[
              ['Expected', item.expected],
              ['Phase 17', item.old],
              ['Phase 19', item.new],
            ].map(([name, value]) => (
              <div key={name}>
                <small>{name}</small>
                <strong
                  className={value === item.expected ? 'mon-good' : 'mon-bad'}
                >
                  {title(value)}
                </strong>
              </div>
            ))}
          </div>
        </>
      ) : (
        <p>All decisions matched the expected labels for this set.</p>
      )}
    </div>
  )
}

function Breakdown({ panel }: { panel: Panel }) {
  const [phase, set] = useState<Phase>('phase19')
  const data = results[panel],
    score = data[phase]
  return (
    <div className="mon-stack">
      <div className="mon-card">
        <div className="mon-row">
          <h3>Decision matrix</h3>
          <div className="mon-switch">
            {(['phase17', 'phase19'] as const).map((p, i) => (
              <button key={p} aria-pressed={phase === p} onClick={() => set(p)}>
                {i ? 'Phase 19' : 'Phase 17'}
              </button>
            ))}
          </div>
        </div>
        <small>Expected in rows · Predicted in columns</small>
        <table className="mon-matrix" aria-label="Decision confusion matrix">
          <thead>
            <tr>
              <th />
              {actions.map((action) => (
                <th key={action}>{title(action)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {actions.map((expected) => (
              <tr key={expected}>
                <th scope="row">{title(expected)}</th>
                {actions.map((predicted) => {
                  const n = score.matrix[expected][predicted]
                  return (
                    <td
                      key={predicted}
                      className={
                        !n ? '' : expected === predicted ? 'hit' : 'miss'
                      }
                    >
                      {n}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
        <small>
          {score.unwanted} unwanted responses · {data.total - score.correct}{' '}
          decision errors
        </small>
      </div>
      <Review key={phase} phase={phase} examples={data.examples} />
    </div>
  )
}

export function Evaluation() {
  const [panel, select] = useState<Panel>('fresh')
  return (
    <div className="monitor">
      <div className="mon-row mon-heading">
        <div>
          <div className="mon-over">
            <Layers3 /> Offline evaluation · Qwen2.5 1.5B
          </div>
          <p>{descriptions[panel]}</p>
        </div>
        <select
          aria-label="Evaluation dataset"
          value={panel}
          onChange={(e) => select(e.target.value as Panel)}
        >
          {(Object.keys(labels) as Panel[]).map((k) => (
            <option key={k} value={k}>
              {labels[k]} · {results[k].total}
            </option>
          ))}
        </select>
      </div>
      <div className="mon-grid">
        <Compare panel={panel} />
        <Breakdown key={panel} panel={panel} />
      </div>
      <div className="mon-row mon-foot">
        <small>
          Saved synthetic benchmark · Same prompts for both adapters · pp =
          percentage points
        </small>
        <a
          href="https://github.com/hemantjawale/QuickCommAI/tree/main/benchmarks/llm/phase19"
          target="_blank"
          rel="noreferrer"
        >
          Results and methodology <ArrowUpRight />
        </a>
      </div>
    </div>
  )
}
