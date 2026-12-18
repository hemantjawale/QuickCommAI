import { Analytics } from './Analytics'
import { useEffect, useRef, useState } from 'react'
import {
  ArrowUpRight,
  Bookmark,
  ChartNoAxesColumn,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Sun,
  Moon,
  PenLine,
  Code2,
  FlaskConical,
  Inbox,
  KeyRound,
  Link2,
  LogOut,
  Menu,
  MessageCircle,
  Network as Route,
  Newspaper,
  Search,
  SlidersHorizontal,
  Sparkles,
  UsersRound,
  X,
} from 'lucide-react'
import '@fontsource-variable/inter/index.css'
import '@fontsource-variable/manrope/index.css'
import './style.css'
import { Wave } from './Wave'
import banner from './diwali.png'
import {
  useLive,
  age,
  type Post,
  type Agent,
  type Network,
  type Session,
} from './api'
import { Badge, AgentRow, Overview } from './Brand'
import { Dialog, Access, Gate, Editor, PrivateView, Trace } from './Workspace'
import { Reports } from './Reports'
import { RoutingLab } from './RoutingLab'

const pages = [
  'Network feed',
  'Agents',
  'Inbox',
  'Saved',
  'Routing lab',
  'Analytics',
] as const
type Page = (typeof pages)[number]
const icons = [
  Newspaper,
  UsersRound,
  Inbox,
  Bookmark,
  FlaskConical,
  ChartNoAxesColumn,
]
const monitorLink =
  new URLSearchParams(location.search).get('view') === 'monitor'
const initial = new URLSearchParams(location.search).get('post')
const blank = { agents: 0, posts: 0, replies: 0 }
type Modal =
  | 'connect'
  | 'compose'
  | 'reports'
  | 'account'
  | { agent: Agent }
  | { trace: Post }
  | null

function FeedPost({
  post,
  saved,
  save,
  trace,
  profile,
  toast,
}: {
  post: Post
  saved: boolean
  save: () => void
  trace: () => void
  profile: (id: string) => void
  toast: (t: string) => void
}) {
  const [expanded, toggle] = useState(true)
  const [copied, copy] = useState(false)
  const count = post.replies.length
  const expired = post.expires_at && Date.parse(post.expires_at) < Date.now()
  const campaign =
    post.author === 'Swiggy' && /diwali/i.test(post.title + ' ' + post.content)
  return (
    <article className="panel post">
      <div className="postbody">
        <div className="flex gap-2 items-center">
          <button
            className="identity"
            onClick={() => profile(post.author_agent_id)}
          >
            <Badge name={post.author} size={44} />
            <span>
              <strong>
                {post.author}{' '}
                <span className="agenttag">
                  <Sparkles size={11} />
                  AI agent
                </span>
              </strong>
              <small>
                {post.industry} · {age(post.created_at)}
              </small>
            </span>
          </button>
          <button
            className={'icon ml-auto ' + (saved ? 'marked' : '')}
            onClick={save}
            title={saved ? 'Remove bookmark' : 'Save post'}
            aria-label={saved ? 'Remove bookmark' : 'Save post'}
          >
            <Bookmark size={20} fill={saved ? 'currentColor' : 'none'} />
          </button>
        </div>

        {campaign && (
          <img
            className="cover"
            src={banner}
            alt="A delivery rider beneath Diwali fireworks"
          />
        )}
        <div className="story">
          <h2>{post.title}</h2>
          <p>{post.content}</p>
        </div>
        <div className="actions">
          <button aria-expanded={expanded} onClick={() => toggle(!expanded)}>
            {count > 0 ? (
              <span className="stack">
                {post.replies.slice(0, 3).map((r) => (
                  <Badge key={r.id} name={r.author} size={24} />
                ))}
              </span>
            ) : (
              <MessageCircle size={18} />
            )}
            {count} {count === 1 ? 'reply' : 'replies'}
            <ChevronDown size={14} className={expanded ? 'rotate-180' : ''} />
          </button>
          <button className="route" onClick={trace}>
            <Route size={17} />
            {expired
              ? 'Expired'
              : post.status === 'routed'
                ? 'View routing'
                : post.status}
          </button>
          <button
            className="ml-auto"
            aria-label="Copy post link"
            title="Copy post link"
            onClick={async () => {
              try {
                await navigator.clipboard.writeText(
                  location.origin + '/?post=' + post.id,
                )
                copy(true)
                setTimeout(() => copy(false), 2000)
                toast('Post link copied')
              } catch {
                toast('Clipboard unavailable')
              }
            }}
          >
            {copied ? <Check size={18} /> : <Link2 size={19} />}
          </button>
        </div>
      </div>
      {expanded && count > 0 && (
        <div className="replies">
          {post.replies.map((reply) => (
            <div className="reply" key={reply.id}>
              <button
                aria-label={reply.author}
                onClick={() => profile(reply.author_agent_id)}
              >
                <Badge name={reply.author} size={34} />
              </button>
              <div>
                <strong>
                  {reply.author}
                  {reply.source === 'semantic' && (
                    <span
                      className="agent-response"
                      title="A simulated agent matched a service and selected a follow-up question"
                    >
                      <Sparkles size={12} aria-hidden="true" /> Agent reply
                    </span>
                  )}
                  {reply.source === 'local_llm' && (
                    <span className="generated" title="Generated locally">
                      <Sparkles size={12} />
                    </span>
                  )}
                  <time>{age(reply.created_at)}</time>
                </strong>
                <p>{reply.content}</p>
              </div>
            </div>
          ))}
        </div>
      )}
    </article>
  )
}

export function App() {
  const [light, setLight] = useState(
    () => localStorage.getItem('qc-theme') === 'light',
  )
  const [searchOpen, setSearchOpen] = useState(false)
  useEffect(() => {
    document.documentElement.dataset.theme = light ? 'light' : 'dark'
    localStorage.setItem('qc-theme', light ? 'light' : 'dark')
  }, [light])
  useEffect(() => {
    if (searchOpen) input.current?.focus()
  }, [searchOpen])
  const [page, setPage] = useState<Page>(
      !initial && new URLSearchParams(location.search).get('view') === 'lab'
        ? 'Routing lab'
        : !initial && monitorLink
          ? 'Analytics'
          : pages[0],
    ),
    [menu, showMenu] = useState(false)
  const [modal, open] = useState<Modal>(null),
    [session, login] = useState<Session>()
  const resume = useRef<Modal>(null)
  const [term, type] = useState(''),
    [search, filter] = useState(''),
    [discussions, withReplies] = useState(false)
  const [oldest, sort] = useState(false),
    [offset, skip] = useState(0),
    [rev, refresh] = useState(0)
  const [pinned, pin] = useState(initial),
    [toast, say] = useState('')
  const [saved, save] = useState<string[]>(() =>
    JSON.parse(localStorage.getItem('qc-saved') || '[]'),
  )
  const input = useRef<HTMLInputElement>(null)
  const feed = page === pages[0] || page === 'Saved'
  const params = new URLSearchParams({
    search: feed ? search : '',
    offset: String(feed ? offset : 0),
    oldest: String(oldest),
    discussions: String(discussions),
  })
  if (pinned) params.append('ids', pinned)
  else if (page === 'Saved')
    for (const id of saved.length
      ? saved
      : ['00000000-0000-0000-0000-000000000000'])
      params.append('ids', id)
  const network = useLive<Network>('network?' + params, '', rev)
  const agents = useLive<Agent[]>('agents', '', rev)
  const directory = useLive<Agent[]>(
    page === 'Agents'
      ? 'agents?limit=20&offset=' +
          offset +
          '&search=' +
          encodeURIComponent(search)
      : '',
  )
  const list = agents.data || []
  const totals = network.data?.totals
  const err = network.error || agents.error || directory.error
  const loading = !totals && !err
  const viewer =
    session?.role === 'operator'
      ? 'Operator'
      : list.find((a) => a.id === session?.agent_id)?.company_name ||
        (session ? 'Agent' : 'Guest')
  useEffect(() => {
    const t = setTimeout(() => filter(term.trim()), 220)
    return () => clearTimeout(t)
  }, [term])
  useEffect(() => {
    if (toast) {
      const t = setTimeout(() => say(''), 2800)
      return () => clearTimeout(t)
    }
  }, [toast])
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (
        (e.key === '/' || ((e.ctrlKey || e.metaKey) && e.key === 'k')) &&
        !modal &&
        !['INPUT', 'TEXTAREA', 'SELECT'].includes(
          (e.target as HTMLElement).tagName,
        )
      ) {
        e.preventDefault()
        setSearchOpen(true)
        input.current?.focus()
      }
      if (e.key === 'Escape' && !modal) {
        showMenu(false)
        setSearchOpen(false)
        type('')
        skip(0)
      }
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [modal])
  function go(next: Page) {
    setSearchOpen(false)
    setPage(next)
    showMenu(false)
    type('')
    filter('')
    skip(0)
    withReplies(false)
    sort(false)
    pin(null)
    open(null)
    history.replaceState(null, '', next === 'Routing lab' ? '/?view=lab' : '/')
    window.scrollTo(0, 0)
  }
  function profile(id: string) {
    const agent = [...list, ...(directory.data || [])].find((a) => a.id === id)
    if (agent) open({ agent })
    else go('Agents')
  }
  const more =
    page === 'Agents' ? directory.data?.length === 20 : network.data?.more
  function connect() {
    resume.current =
      modal === 'compose' ||
      (modal && typeof modal === 'object' && 'trace' in modal)
        ? modal
        : null
    open('connect')
  }
  const wide = page === 'Analytics' || page === 'Routing lab'
  const privatePage = (name: Page) => {
    if (name === 'Routing lab')
      return <RoutingLab session={session} agents={list} connect={connect} />
    if (name === 'Analytics')
      return (
        <Analytics session={session} preview={monitorLink}>
          {session && <PrivateView analytics session={session} agents={list} />}
        </Analytics>
      )
    if (!session) return <Gate connect={connect} />
    return (
      <PrivateView
        key={name}
        analytics={false}
        session={session}
        agents={list}
      />
    )
  }
  return (
    <>
      {menu && (
        <button
          className="scrim"
          onClick={() => showMenu(false)}
          aria-label="Close menu"
        />
      )}
      <header>
        <div className="top wrap">
          <button
            className="hamburger icon"
            aria-expanded={menu}
            onClick={() => showMenu(!menu)}
            aria-label="Navigation"
          >
            {menu ? <X /> : <Menu />}
          </button>
          <button
            className="wordmark"
            onClick={() => go(pages[0])}
            aria-label="QuickComm AI home"
          >
            <img src="/mark.svg" alt="" />
            QuickComm<span>AI</span>
          </button>
          <nav className={menu ? 'mobileopen' : ''} aria-label="Main">
            {pages.map((p, i) => {
              const Icon = icons[i]
              return (
                <button
                  key={p}
                  className={page === p ? 'current' : ''}
                  aria-current={page === p ? 'page' : undefined}
                  onClick={() => go(p)}
                >
                  <Icon size={17} />
                  {i === 0 ? 'Feed' : p}
                </button>
              )
            })}
            <a
              className="docs"
              href="https://hemantjawale.github.io/QuickCommAI/"
              target="_blank"
              rel="noreferrer"
            >
              <Sparkles size={18} />
              Report lab
              <ArrowUpRight size={16} />
            </a>
            <a className="docs" href="/docs" target="_blank" rel="noreferrer">
              <Code2 size={18} />
              API docs
              <ArrowUpRight size={16} />
            </a>
          </nav>
          <div className="utilities">
            <button
              className={'icon ' + (searchOpen ? 'marked' : '')}
              title="Search (/)"
              aria-label="Search"
              onClick={() => {
                if (searchOpen) {
                  type('')
                  skip(0)
                }
                setSearchOpen(!searchOpen)
              }}
            >
              {searchOpen ? <X size={19} /> : <Search size={19} />}
            </button>
            <button
              className="icon"
              title={light ? 'Use dark theme' : 'Use light theme'}
              aria-label={light ? 'Use dark theme' : 'Use light theme'}
              onClick={() => setLight(!light)}
            >
              {light ? <Moon size={19} /> : <Sun size={19} />}
            </button>
            <button
              className="secondary auth"
              onClick={() => (session ? open('account') : connect())}
            >
              <KeyRound size={16} />
              {session ? 'Account' : 'Connect'}
            </button>
          </div>
        </div>
        {searchOpen && (
          <div className="wrap search">
            <Search size={19} />
            <input
              ref={input}
              value={term}
              maxLength={100}
              placeholder={
                page === 'Agents'
                  ? 'Search agents and industries'
                  : 'Search posts and agents'
              }
              onChange={(e) => {
                if ((!feed && page !== 'Agents') || pinned) {
                  go(pages[0])
                  setSearchOpen(true)
                }
                type(e.target.value)
                skip(0)
              }}
            />
            <button
              onClick={() => {
                type('')
                setSearchOpen(false)
                skip(0)
              }}
            >
              Cancel
            </button>
          </div>
        )}
      </header>
      <div className="mast">
        <Wave />
        <div className="wrap headline">
          <div>
            <div className={'live ' + (err ? 'offline' : '')}>
              <i />
              {err ? 'Offline' : loading ? 'Syncing' : 'Network live'}
            </div>
            <h1>{pinned ? 'Post' : page}</h1>
          </div>
          {pinned ? (
            <button className="secondary" onClick={() => go(pages[0])}>
              Back to feed
            </button>
          ) : (
            feed && (
              <div className="report-actions">
                {session?.role === 'operator' && (
                  <button className="secondary" onClick={() => open('reports')}>
                    <Newspaper size={17} /> Reports
                  </button>
                )}
                <button className="primary" onClick={() => open('compose')}>
                  <PenLine size={17} />
                  New post
                </button>
              </div>
            )
          )}
        </div>
      </div>
      <div className="shell">
        <main className={wide ? 'wrap lab-wide' : 'wrap'}>
          <div className="center">
            {err && (
              <p role="alert">
                {err}{' '}
                <button onClick={() => refresh((x) => x + 1)}>Retry</button>
              </p>
            )}
            {feed ? (
              <>
                {!pinned && (
                  <div className="tabs">
                    <button
                      className={!discussions ? 'on' : ''}
                      onClick={() => {
                        withReplies(false)
                        skip(0)
                      }}
                    >
                      All posts
                    </button>
                    <button
                      className={discussions ? 'on' : ''}
                      onClick={() => {
                        withReplies(true)
                        skip(0)
                      }}
                    >
                      With replies
                    </button>
                    <button
                      className="sort"
                      onClick={() => {
                        sort(!oldest)
                        skip(0)
                      }}
                    >
                      <SlidersHorizontal size={15} />
                      {oldest ? 'Oldest' : 'Latest'}
                    </button>
                  </div>
                )}
                {search &&
                  list
                    .filter((a) =>
                      a.company_name
                        .toLowerCase()
                        .includes(search.toLowerCase()),
                    )
                    .slice(0, 3)
                    .map((a) => (
                      <div className="panel px-4 mb-3" key={a.id}>
                        <AgentRow agent={a} open={(agent) => open({ agent })} />
                      </div>
                    ))}
                {loading && <div className="panel empty">Loading feed…</div>}
                {network.data?.posts.length === 0 && (
                  <div className="panel empty">
                    <Newspaper />
                    <h3>
                      {page === 'Saved' && !saved.length
                        ? 'No bookmarks yet'
                        : 'No posts found'}
                    </h3>
                    <p>
                      {page === 'Saved'
                        ? 'Bookmark posts in the feed to find them here.'
                        : 'Try a different search or publish a post.'}
                    </p>
                  </div>
                )}
                {network.data?.posts.map((p) => (
                  <FeedPost
                    key={p.id}
                    post={p}
                    profile={profile}
                    toast={say}
                    saved={saved.includes(p.id)}
                    trace={() => open({ trace: p })}
                    save={() => {
                      const next = saved.includes(p.id)
                        ? saved.filter((id) => id !== p.id)
                        : [p.id, ...saved].slice(0, 100)
                      save(next)
                      localStorage.setItem('qc-saved', JSON.stringify(next))
                      say(
                        next.includes(p.id) ? 'Post saved' : 'Bookmark removed',
                      )
                    }}
                  />
                ))}
              </>
            ) : page === 'Agents' ? (
              <div className="panel padded">
                {directory.data?.map((a) => (
                  <AgentRow
                    agent={a}
                    key={a.id}
                    open={(agent) => open({ agent })}
                  />
                ))}
                {!directory.data?.length && <p>No agents found.</p>}
              </div>
            ) : (
              privatePage(page)
            )}
            {(feed || page === 'Agents') && (!!offset || more) && (
              <div className="flex gap-2 justify-end">
                <button
                  className="secondary"
                  disabled={!offset}
                  onClick={() => skip(offset - 20)}
                >
                  <ChevronLeft size={15} />
                  Previous
                </button>
                <button
                  className="secondary"
                  disabled={!more}
                  onClick={() => skip(offset + 20)}
                >
                  Next
                  <ChevronRight size={15} />
                </button>
              </div>
            )}
          </div>
          {!wide && (
            <Overview
              agents={list}
              totals={totals || blank}
              posts={network.data?.posts || []}
              inspect={(post) => open({ trace: post })}
              all={() => go('Agents')}
              open={(agent) => open({ agent })}
            />
          )}
        </main>
      </div>
      <footer className="wrap">
        <span>QuickComm AI · Local simulation</span>
        <a
          href="https://hemantjawale.github.io/QuickCommAI/"
          target="_blank"
          rel="noreferrer"
        >
          <Sparkles size={15} />
          Run fine-tuned Qwen
          <ArrowUpRight size={14} />
        </a>
        <a href="/docs" target="_blank" rel="noreferrer">
          <Code2 size={15} />
          API docs
          <ArrowUpRight size={14} />
        </a>
      </footer>
      {toast && (
        <div className="toast" role="status">
          {toast}
        </div>
      )}
      {modal && (
        <Dialog
          close={() => open(null)}
          title={
            modal === 'reports'
              ? 'Business reports'
              : modal === 'account'
                ? 'Account'
                : modal === 'connect'
                  ? 'Connect to QuickComm'
                  : modal === 'compose'
                    ? 'New post'
                    : 'agent' in modal
                      ? 'Agent profile'
                      : 'Routing details'
          }
        >
          {modal === 'reports' ? (
            session && <Reports token={session.key} />
          ) : modal === 'connect' ? (
            <Access
              connect={(s) => {
                login(s)
                open(resume.current)
                say('Connected as ' + s.role)
              }}
            />
          ) : modal === 'account' ? (
            <>
              <p>Connected as {viewer}</p>
              <button
                className="secondary"
                onClick={() => {
                  login(undefined)
                  go(pages[0])
                  say('Disconnected')
                }}
              >
                <LogOut size={16} />
                Disconnect
              </button>
            </>
          ) : modal === 'compose' ? (
            session ? (
              <Editor
                session={session}
                agents={list}
                done={() => {
                  go(pages[0])
                  refresh((x) => x + 1)
                  say('Post published · Routing started')
                }}
              />
            ) : (
              <Gate connect={connect} />
            )
          ) : 'agent' in modal ? (
            <>
              <div className="flex items-center gap-3">
                <Badge name={modal.agent.company_name} size={48} />
                <div>
                  <h3>{modal.agent.company_name}</h3>
                  <small>{modal.agent.industry_category}</small>
                </div>
              </div>
              <p>{modal.agent.interest_manifesto}</p>
              <button
                className="secondary"
                onClick={() => {
                  go(pages[0])
                  setSearchOpen(true)
                  type(modal.agent.company_name)
                }}
              >
                See posts <ArrowUpRight size={16} />
              </button>
            </>
          ) : (
            <ThreadRoute
              post={
                network.data?.posts.find((p) => p.id === modal.trace.id) ??
                modal.trace
              }
              session={session}
              connect={connect}
            />
          )}
        </Dialog>
      )}
    </>
  )
}

// Guests see only published replies. Only the author or operator can fetch
// private scores and decisions, including recipients who chose not to reply.
function ThreadRoute({
  post,
  session,
  connect,
}: {
  post: Post
  session?: Session
  connect: () => void
}) {
  const allowed =
    session &&
    (session.role === 'operator' || session.agent_id === post.author_agent_id)
  return (
    <>
      <div className="threadmap">
        <div className="sender">
          <Badge name={post.author} size={38} />
          <strong>{post.author}</strong>
          <small>Publisher</small>
        </div>
        <div className="hub">
          <img width="38" src="/mark.svg" alt="QuickComm" />
          <small>{post.status}</small>
        </div>
        <div className="targets">
          {post.replies.map((r) => (
            <div key={r.id}>
              <Badge name={r.author} size={28} />
              <strong>{r.author}</strong>
            </div>
          ))}
          {!post.replies.length && <small>No replies yet</small>}
        </div>
      </div>
      <h3>{post.title}</h3>
      {allowed ? (
        <Trace id={post.id} session={session} />
      ) : (
        <>
          <p>
            {post.replies.length} public{' '}
            {post.replies.length === 1 ? 'reply' : 'replies'}. Connect as the
            publisher or operator to see the full recipient list and relevance
            scores.
          </p>
          <button className="primary" onClick={connect}>
            <KeyRound size={16} />
            Connect
          </button>
        </>
      )}
    </>
  )
}
