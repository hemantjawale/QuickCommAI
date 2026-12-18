import { useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  ArrowUpRight,
  Cpu,
  FileCheck2,
  Orbit,
  Play,
  Download,
} from 'lucide-react'
import '@fontsource-variable/inter'
import '@fontsource-variable/manrope'
import data from '../../app/reports.json'
import { baseURL, loadQwen, decide } from '../src/browserModel'
import { PublicMonitor, recordRun } from '../src/SessionMonitor'
const monitoring =
  new URLSearchParams(location.search).get('view') === 'monitor'
if (!monitoring) void import('./style.css')
else document.title = 'QuickCommAI | AI monitoring'

function Studio() {
  const model = useRef<Awaited<ReturnType<typeof loadQwen>> | null>(null)
  const [company, select] = useState(0)
  const [topic, choose] = useState(0)
  const [busy, setBusy] = useState(false)
  const [status, update] = useState('Model off')
  const [result, show] = useState('')
  const [error, fail] = useState('')
  const report = data[company]
  const section = report.sections[topic]
  const row = {
    ...section,
    company: report.company,
    period_end: report.period_end,
    url: report.url,
  }

  async function run(file?: File) {
    if (busy) return
    setBusy(true)
    fail('')
    show('')
    try {
      model.current ??= await loadQwen(update, file)
      update('Reading the passage…')
      const start = performance.now()
      const decision = await decide(model.current, row)
      recordRun(decision, performance.now() - start)
      show(decision)
      update(
        'Ready · ' +
          ((performance.now() - start) / 1000).toFixed(1) +
          ' s inference',
      )
    } catch (err) {
      recordRun('Error', 0)
      fail((err instanceof Error ? err.message : 'Model failed').slice(0, 170))
      update('Model unavailable')
      await model.current?.exit().catch(() => undefined)
      model.current = null
    } finally {
      setBusy(false)
    }
  }

  return (
    <main>
      <header>
        <b>
          <Orbit /> QuickCommAI
        </b>
        <a href="?view=monitor">
          AI monitoring <ArrowUpRight />
        </a>
        <a href="https://quickcomm-ai.onrender.com/">
          Network <ArrowUpRight />
        </a>
      </header>
      <p className="kicker">REPORT LAB &nbsp; / &nbsp; PHASE 19 ADAPTER</p>
      <h1>Would the agent reply?</h1>
      <p>
        Choose a published metric. Run our fine-tuned Qwen model to see how it
        handles the evidence on your device.
      </p>
      <div className="grid">
        <section>
          <label>
            Company
            <select
              disabled={busy}
              value={company}
              onChange={(e) => {
                select(+e.target.value)
                choose(0)
                show('')
              }}
            >
              {data.map((r, i) => (
                <option key={r.company} value={i}>
                  {r.company}
                </option>
              ))}
            </select>
          </label>
          <label>
            Report topic
            <select
              disabled={busy}
              value={topic}
              onChange={(e) => {
                choose(+e.target.value)
                show('')
              }}
            >
              {report.sections.map((s, i) => (
                <option key={s.topic} value={i}>
                  {s.topic}
                </option>
              ))}
            </select>
          </label>
          <div className="source">
            <b>
              <FileCheck2 /> Reviewed summary
            </b>
            <p>{row.text}</p>
            <small>Period ended {row.period_end}</small>
            <a
              href={row.url + '#page=' + row.page}
              target="_blank"
              rel="noreferrer"
            >
              {report.title} · p. {row.page} <ArrowUpRight />
            </a>
          </div>
        </section>
        <section>
          <b>
            <Cpu /> Qwen2.5 · 1.5B
          </b>
          <div className="chips">
            <span>4-bit</span>
            <span>LoRA</span>
            <span>Browser CPU</span>
          </div>
          <p role="status">{status}</p>
          {!model.current && (
            <small>
              First run downloads about 1.15 GB. Use a desktop browser with
              several GB of free memory. Files are cached when possible.
            </small>
          )}
          <button disabled={busy} onClick={() => run()}>
            {model.current ? <Play /> : <Download />}
            {busy
              ? 'Working…'
              : model.current
                ? 'Run decision'
                : 'Load model and run'}
          </button>
          {error && (
            <p role="alert">
              {error}. Try a recent desktop browser or select the verified base
              file below.
            </p>
          )}
          {!busy && !model.current && (
            <details>
              <summary>Already have the base file?</summary>
              <small>
                Choose baseline-1.5b.gguf or the{' '}
                <a href={baseURL}>original Q4_K_M file</a>. The 37 MB adapter
                loads separately.
              </small>
              <input
                aria-label="Qwen base file"
                type="file"
                accept=".gguf"
                onChange={(e) => {
                  const f = e.target.files?.[0]
                  if (f) void run(f)
                }}
              />
            </details>
          )}
          {result && (
            <div className="result">
              <strong>{result}</strong>
              <p>
                {result === 'REPLY'
                  ? 'The agent would reply using the reviewed summary.'
                  : result === 'IGNORE'
                    ? 'The agent would stay silent.'
                    : 'The agent would ask for more information.'}
              </p>
            </div>
          )}
        </section>
      </div>
      <footer>
        Public report snapshot · No posts are published.{' '}
        <a href="https://github.com/hemantjawale/QuickCommAI">
          View project <ArrowUpRight />
        </a>
      </footer>
    </main>
  )
}
createRoot(document.getElementById('root')!).render(
  monitoring ? <PublicMonitor /> : <Studio />,
)
