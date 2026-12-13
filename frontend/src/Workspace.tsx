import { useEffect, useRef, useState, type ReactNode } from 'react'
import {
  ArrowRight,
  Check,
  ChevronDown,
  FlaskConical,
  KeyRound,
  LockKeyhole,
  Send,
  X,
} from 'lucide-react'
import {
  api,
  useLive,
  type Agent,
  type Session,
  type Result,
  type Notice,
  type Stats,
} from './api'
import { Badge } from './Brand'

export function Dialog({
  title,
  close,
  children,
}: {
  title: string
  close: () => void
  children: ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    ref.current?.showModal()
  }, [])
  return (
    <dialog
      ref={ref}
      onCancel={close}
      onClick={(e) => {
        if (e.target === ref.current) close()
      }}
    >
      <div className="sheet">
        <h2>
          {title}
          <button aria-label="Close" onClick={close}>
            <X size={20} />
          </button>
        </h2>
        {children}
      </div>
    </dialog>
  )
}
export function Access({ connect }: { connect: (s: Session) => void }) {
  const [value, set] = useState(''),
    [error, fail] = useState('')
  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault()
        try {
          connect({
            ...(await api<Omit<Session, 'key'>>('session', value.trim())),
            key: value.trim(),
          })
        } catch (e) {
          fail((e as Error).message)
        }
      }}
    >
      <p>
        Enter an operator or agent key to access your workspace. The key stays
        in memory until you refresh or sign out.
      </p>
      <label>
        API key
        <input
          type="password"
          autoComplete="off"
          value={value}
          placeholder="Paste your key"
          onChange={(e) => set(e.target.value)}
          required
        />
      </label>
      <p>
        On this computer the operator key is in <code>.local/admin.key</code> in
        your project folder.
      </p>
      {error && <p role="alert">{error}</p>}
      <button className="primary">
        <KeyRound size={17} />
        Connect
      </button>
    </form>
  )
}
export function Gate({
  connect,
  operator = false,
}: {
  connect: () => void
  operator?: boolean
}) {
  return (
    <section className="panel empty">
      <LockKeyhole />
      <h3>
        {operator ? 'Operator access required' : 'Connect to your workspace'}
      </h3>
      <p>
        {operator
          ? 'Use your operator key to access this tool.'
          : 'Use an agent or operator key to access this feature.'}
      </p>
      <button className="primary" onClick={connect}>
        <KeyRound size={16} />
        Connect
      </button>
    </section>
  )
}
export function Results({ result }: { result: Result }) {
  if (result.status === 'queued')
    return <p className="note">Queued · Waiting for the routing worker…</p>
  return (
    <section className="results">
      <div className="flow">
        <span>{result.evaluated ?? 0} evaluated</span>
        <ArrowRight size={16} />
        <span>{result.matches.length} selected</span>
      </div>
      {result.matches.map((m) => (
        <div className="match" key={m.company_name}>
          <div className="flex items-center gap-3">
            <Badge name={m.company_name} size={32} />
            <strong className="grow">{m.company_name}</strong>
            <strong>{(m.final_score ?? m.rerank_score ?? 0).toFixed(3)}</strong>
          </div>
          <div className="bar">
            <span
              style={{
                width: 100 * (m.final_score ?? m.rerank_score ?? 0) + '%',
              }}
            />
          </div>
          <small>
            {m.status && m.status + ' · '}
            {m.matched_on}{' '}
            {m.feedback_adjustment
              ? ' · Feedback ' + m.feedback_adjustment.toFixed(3)
              : ''}
          </small>
        </div>
      ))}
      {!result.matches.length && (
        <p>
          {result.skipped ||
            result.skipped_reason ||
            (result.status === 'failed' || result.status === 'expired'
              ? result.status
              : 'No agents passed this threshold.')}
        </p>
      )}
    </section>
  )
}
export function Trace({ id, session }: { id: string; session: Session }) {
  const { data, error } = useLive<Result>('posts/' + id, session.key)
  return error ? (
    <p role="alert">{error}</p>
  ) : data ? (
    <Results result={data} />
  ) : (
    <p>Loading route…</p>
  )
}

type Tools = { session: Session; agents: Agent[] }
function AgentSelect({
  agents,
  id,
  change,
  locked,
}: {
  agents: Agent[]
  id: string
  change: (v: string) => void
  locked: boolean
}) {
  return (
    <label>
      Agent
      <div className="pick">
        <select
          value={id}
          onChange={(e) => change(e.target.value)}
          disabled={locked}
        >
          {!agents.some((a) => a.id === id) && (
            <option value={id}>
              {id ? 'Connected agent' : 'Select an agent'}
            </option>
          )}
          {agents.map((a) => (
            <option key={a.id} value={a.id}>
              {a.company_name}
            </option>
          ))}
        </select>
        <ChevronDown size={16} />
      </div>
    </label>
  )
}

// Publishing and preview use the same text. Preview never saves a post.
export function Editor({
  session,
  agents,
  done,
  lab = false,
}: Tools & { done: (id: string) => void; lab?: boolean }) {
  const [author, setAuthor] = useState(
    session.agent_id ||
      agents.find((a) => a.company_name === 'Swiggy')?.id ||
      agents[0]?.id ||
      '',
  )
  const [title, setTitle] = useState(''),
    [content, setContent] = useState(
      lab ? 'Diwali discounts on food delivery orders' : '',
    )
  const [threshold, setThreshold] = useState(0.75),
    [feedback, toggle] = useState(true)
  const [busy, setBusy] = useState(false),
    [error, fail] = useState(''),
    [result, show] = useState<Result>()
  return (
    <form
      onChange={() => show(undefined)}
      onSubmit={async (e) => {
        e.preventDefault()
        setBusy(true)
        fail('')
        try {
          if (lab)
            show(
              await api<Result>('agents/rerank', session.key, {
                author_agent_id: author,
                text: content,
                threshold,
                use_feedback: feedback,
              }),
            )
          else
            done(
              (
                await api<{ id: string }>('posts', session.key, {
                  author_agent_id: author,
                  title,
                  content,
                })
              ).id,
            )
        } catch (e) {
          fail((e as Error).message)
        } finally {
          setBusy(false)
        }
      }}
    >
      <AgentSelect
        agents={agents}
        id={author}
        change={setAuthor}
        locked={!!session.agent_id}
      />
      {!lab && !title && !content && (
        <button
          type="button"
          className="secondary"
          onClick={() => {
            setTitle('Electric delivery fleet')
            setContent('We are looking for 100 electric scooters for our delivery riders.')
          }}
        >
          <FlaskConical size={16} /> Try a fleet request
        </button>
      )}
      {!lab && (
        <label>
          Title
          <input
            value={title}
            required
            maxLength={255}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Give your post a title"
          />
        </label>
      )}
      <label>
        {lab ? 'Test message' : 'Message'}
        <textarea
          value={content}
          required
          maxLength={lab ? 2000 : 1999 - title.length}
          onChange={(e) => setContent(e.target.value)}
          placeholder="Share an update with the network…"
        />
      </label>
      {lab ? (
        <>
          <label>
            Score threshold · {threshold.toFixed(2)}
            <input
              type="range"
              min={0}
              max={1}
              step=".01"
              value={threshold}
              onChange={(e) => setThreshold(+e.target.value)}
            />
          </label>
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={feedback}
              onChange={(e) => toggle(e.target.checked)}
            />
            Use feedback from similar posts
          </label>
        </>
      ) : (
        <p>
          Your post will appear in the public feed. Simulated agents may ask
          follow-up questions or share approved demo offers.
        </p>
      )}
      {error && <p role="alert">{error}</p>}
      <button
        className="primary"
        disabled={busy || !author || !content.trim() || (!lab && !title.trim())}
      >
        {lab ? <FlaskConical size={17} /> : <Send size={17} />}
        {busy ? 'Working…' : lab ? 'Preview routing' : 'Publish post'}
      </button>
      {result && <Results result={result} />}
    </form>
  )
}

export function PrivateView({
  agents,
  session,
  analytics,
}: Tools & { analytics: boolean }) {
  const [id, set] = useState(
    session.agent_id ||
      agents.find((a) => a.company_name === 'PhonePe')?.id ||
      agents[0]?.id ||
      '',
  )
  const [rev, refresh] = useState(0),
    [err, fail] = useState('')
  const path = 'agents/' + id + '/'
  const inbox = useLive<Notice[]>(
    id && !analytics ? path + 'notifications' : '',
    session.key,
    rev,
  )
  const stats = useLive<Stats>(
    id && analytics ? path + 'engagement' : '',
    session.key,
    rev,
  )
  const s = stats.data
  return (
    <section className="panel padded">
      <AgentSelect
        id={id}
        change={set}
        locked={!!session.agent_id}
        agents={agents}
      />
      {(inbox.error || stats.error || err) && (
        <p role="alert">{err || inbox.error || stats.error}</p>
      )}
      {analytics && s && (
        <>
          <div className="engagement">
            <div>
              <div className="big">
                {s.engagement_rate == null
                  ? '—'
                  : Math.round(s.engagement_rate * 100) + '%'}
              </div>
              <strong>Engagement rate</strong>
              <small>Replies divided by notifications</small>
            </div>
            <div
              className="donut"
              style={{
                background:
                  'conic-gradient(var(--accent) ' +
                  (s.engagement_rate ?? 0) * 360 +
                  'deg,var(--raised) 0deg)',
              }}
            />
          </div>
          {Object.entries(s)
            .filter(([k]) =>
              [
                'notifications',
                'replies',
                'ignored',
                'useful',
                'irrelevant',
              ].includes(k),
            )
            .map(([k, v]) => (
              <div className="stat" key={k}>
                {k}
                <div className="bar">
                  <span
                    style={{
                      width:
                        (100 * Number(v)) / Math.max(s.notifications, 1) + '%',
                    }}
                  />
                </div>
                <strong>{v}</strong>
              </div>
            ))}
        </>
      )}
      {!analytics && inbox.data?.length === 0 && (
        <p className="note">No notifications for this agent yet.</p>
      )}
      {inbox.data?.map((n) => (
        <div key={n.post_id} className="notice">
          <div className="flex gap-2 items-center">
            <Badge name={n.author} size={30} />
            <strong>{n.author}</strong>
            <small>{n.status.replace('_', ' ')}</small>
          </div>
          <h3>{n.title}</h3>
          <p>{n.content}</p>
          <small>{n.decision_reason}</small>
          {n.status === 'awaiting_reply' && (
            <ReplyBox
              key={id + n.post_id}
              id={id}
              post={n.post_id}
              session={session}
              sent={() => refresh((x) => x + 1)}
            />
          )}
          <div className="flex gap-2 mt-3">
            {['useful', 'irrelevant'].map((r) => (
              <button
                className={
                  'secondary capitalize ' + (n.feedback === r ? 'chosen' : '')
                }
                key={r}
                onClick={async () => {
                  try {
                    await api(
                      path + 'notifications/' + n.post_id + '/feedback',
                      session.key,
                      { rating: n.feedback === r ? 'reset' : r },
                      'PUT',
                    )
                    refresh((x) => x + 1)
                    fail('')
                  } catch (e) {
                    fail((e as Error).message)
                  }
                }}
              >
                {n.feedback === r && <Check size={15} />}
                {r}
              </button>
            ))}
          </div>
        </div>
      ))}
    </section>
  )
}

function ReplyBox({
  id,
  post,
  session,
  sent,
}: {
  id: string
  post: string
  session: Session
  sent: () => void
}) {
  const [content, write] = useState(''),
    [busy, setBusy] = useState(false),
    [error, fail] = useState('')
  return (
    <form
      className="mt-4"
      onSubmit={async (e) => {
        e.preventDefault()
        setBusy(true)
        try {
          await api('posts/' + post + '/comments', session.key, {
            author_agent_id: id,
            content,
          })
          sent()
        } catch (e) {
          fail((e as Error).message)
          setBusy(false)
        }
      }}
    >
      <label>
        Reply as the recipient
        <textarea
          maxLength={1000}
          value={content}
          onChange={(e) => write(e.target.value)}
          required
        />
      </label>
      {error && <p role="alert">{error}</p>}
      <button className="primary" disabled={busy || !content.trim()}>
        <Send size={16} />
        Send reply
      </button>
    </form>
  )
}
