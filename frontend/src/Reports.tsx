import { useEffect, useState } from 'react'
import { ArrowUpRight, FileText, Search, BookOpenCheck } from 'lucide-react'
import { api } from './api'
import { Badge } from './Brand'

type Report = {
  company: string
  title: string
  period_end: string
  topics: string[]
  url: string
}
type Answer = {
  answer: string
  source: string
  model_review?: string
  verification?: string
  citations: { page: number; url: string; topic: string; period_end: string }[]
}

const verificationLabels: Record<string, string> = {
  company: 'Check the selected company',
  period: 'Period outside the index',
  claim: 'Ask for a metric',
  metric: 'No matching metric',
  citation: 'Source needs review',
}

export function Reports({ token }: { token: string }) {
  const [catalog, setCatalog] = useState<Report[]>([])
  const [company, select] = useState('Swiggy')
  const [question, edit] = useState('')
  const [reply, show] = useState<Answer>()
  const [error, fail] = useState('')
  const [busy, wait] = useState(false)
  useEffect(() => {
    api<Report[]>('reports', token)
      .then((data) => {
        if (!data.length) fail('No reports indexed yet.')
        setCatalog(data)
      })
      .catch((e: Error) => fail(e.message))
  }, [token])
  const report = catalog.find((r) => r.company === company) ?? catalog[0]
  if (!report) return <p role="status">{error || 'Loading reports…'}</p>

  async function ask(text: string) {
    edit(text)
    wait(true)
    show(undefined)
    fail('')
    try {
      show(
        await api<Answer>('reports/ask', token, {
          company: report.company,
          question: text,
        }),
      )
    } catch (e) {
      fail((e as Error).message)
    } finally {
      wait(false)
    }
  }

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        void ask(question)
      }}
    >
      <label>
        Company
        <select
          disabled={busy}
          value={report.company}
          onChange={(e) => {
            select(e.target.value)
            edit('')
            show(undefined)
            fail('')
          }}
        >
          {catalog.map((r) => (
            <option key={r.company}>{r.company}</option>
          ))}
        </select>
      </label>
      <div className="report-heading">
        <Badge name={report.company} size={36} />
        <div>
          <a href={report.url} target="_blank" rel="noreferrer">
            {report.title} <ArrowUpRight size={14} />
          </a>
          <small>Latest indexed period ending {report.period_end}</small>
        </div>
      </div>
      <label>
        Ask about a reported metric
        <input
          required
          disabled={busy}
          value={question}
          maxLength={300}
          placeholder="What was the latest revenue?"
          onChange={(e) => {
            edit(e.target.value)
            show(undefined)
            fail('')
          }}
        />
      </label>
      <div className="report-topics">
        {report.topics.map((topic) => (
          <button
            type="button"
            key={topic}
            disabled={busy}
            onClick={() => void ask(topic)}
          >
            {topic}
          </button>
        ))}
      </div>
      <button className="primary" disabled={busy || question.trim().length < 3}>
        <Search size={16} /> {busy ? 'Checking evidence…' : 'Search report'}
      </button>
      {error && <p role="alert">{error}</p>}
      {reply && (
        <section role="status" className="report-result">
          <div className="report-source">
            {reply.source === 'phase19' ? (
              <BookOpenCheck size={17} aria-hidden="true" />
            ) : (
              <FileText size={17} aria-hidden="true" />
            )}
            <strong>
              {reply.source === 'insufficient_evidence'
                ? (verificationLabels[reply.verification ?? ''] ??
                    'No supporting evidence')
                : reply.source === 'phase19'
                  ? 'Fine-tuned Qwen · Exact evidence match'
                  : reply.source === 'local_llm'
                    ? 'Local Qwen · Verified wording'
                    : 'Report summary'}
            </strong>
          </div>
          {reply.source === 'extractive' &&
            reply.model_review &&
            reply.model_review !== 'disabled' && (
              <small>
                {reply.model_review === 'unverified'
                  ? 'Qwen returned no exact match. Showing the indexed passage.'
                  : 'Showing the indexed passage without model review.'}
              </small>
            )}
          <p>{reply.answer}</p>
          {reply.citations[0]?.period_end && (
            <small>
              Period ended {reply.citations[0].period_end}
              {reply.verification === 'current_passage' && (
                <span className="citation-check">Citation checked</span>
              )}
            </small>
          )}
          {reply.citations.map((c) => (
            <a key={c.url} href={c.url} target="_blank" rel="noreferrer">
              {c.topic} · PDF page {c.page} <ArrowUpRight size={14} />
            </a>
          ))}
        </section>
      )}
      <small>
        Searches selected report summaries. Check the publication before using a
        figure.
      </small>
    </form>
  )
}
