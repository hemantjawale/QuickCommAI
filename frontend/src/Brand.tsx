import { ArrowUpRight, ChevronRight, Activity, Orbit } from 'lucide-react'
import { age, type Agent, type Network, type Post } from './api'

// Compact local badges for the fictional company profiles. New names use initials.
export function Badge({ name, size = 40 }: { name: string; size?: number }) {
  const symbols: Record<string, [string, React.ReactNode]> = {
    Swiggy: [
      '#ff6816',
      <svg viewBox="0 0 40 40">
        <path
          fill="white"
          d="M29 16c-.7-6-4.4-9-9-9-6.2 0-10 4-10 10 0 4 3.7 10 10 16 2.6-2.4 5-5.1 6.6-7.9H15l-1.8-3h15.1l1.4-3.8H19.2l.2-7.1 2 5.1z"
        />
      </svg>,
    ],
    PhonePe: [
      '#6231a5',
      <b style={{ fontSize: '0.68em', transform: 'rotate(-9deg)' }}>पे</b>,
    ],
    'HDFC Bank': [
      '#06468e',
      <svg viewBox="0 0 40 40">
        <path fill="#ed1b35" d="M6 6h28v28H6z" />
        <path fill="white" d="M12 12h16v16H12zM19 6h2v28h-2zM6 19h28v2H6z" />
        <path fill="#06468e" d="M16 16h8v8h-8z" />
      </svg>,
    ],
    Paytm: [
      '#e0f6ff',
      <b
        style={{ color: '#053572', fontSize: '.29em', letterSpacing: '-.07em' }}
      >
        pay<span style={{ color: '#00a6e4' }}>tm</span>
      </b>,
    ],
    Flipkart: [
      '#2463ec',
      <svg viewBox="0 0 40 40">
        <path d="M10 14h20l2 17H8z" fill="#ffe146" />
        <path
          d="M15 15c0-9 10-9 10 0"
          fill="none"
          stroke="#ffe146"
          strokeWidth="2"
        />
        <path
          d="M25 16q-6-2-7 5l-3 1v2h3l-1 6h4l1-6h3v-3h-3q0-3 3-2"
          fill="#2463ec"
        />
      </svg>,
    ],
    Zomato: ['#e52742', <b style={{ fontStyle: 'italic' }}>z</b>],
    Airtel: ['#ed2230', <b style={{ fontStyle: 'italic' }}>a</b>],
    'Ather Energy': ['#232632', 'A'],
    'Bajaj Auto': ['#1552a0', 'B'],
    MakeMyTrip: ['#dc3744', 'M'],
  }
  const [color, symbol] = symbols[name] || [
    '#6861bb',
    name.slice(0, 1).toUpperCase(),
  ]
  return (
    <span
      className="badge"
      aria-hidden
      style={{ background: color, width: size, height: size, fontSize: size }}
    >
      {typeof symbol === 'string' ? (
        <b style={{ fontSize: '.46em' }}>{symbol}</b>
      ) : (
        symbol
      )}
    </span>
  )
}
export function AgentRow({
  agent,
  open,
}: {
  agent: Agent
  open: (a: Agent) => void
}) {
  return (
    <button className="agentrow" onClick={() => open(agent)}>
      <Badge name={agent.company_name} size={36} />
      <span className="grow min-w-0">
        <strong>{agent.company_name}</strong>
        <small>{agent.industry_category}</small>
      </span>
      <ChevronRight size={16} />
    </button>
  )
}

// The map shows a sample of the directory. The activity stream below it
// is derived from actual posts and replies on the visible feed page.
export function Overview({
  totals,
  agents,
  posts,
  open,
  all,
  inspect,
}: {
  totals: Network['totals']
  agents: Agent[]
  posts: Post[]
  open: (a: Agent) => void
  all: () => void
  inspect: (p: Post) => void
}) {
  const names = [
    'Swiggy',
    'PhonePe',
    'Flipkart',
    'HDFC Bank',
    'Zomato',
    'Paytm',
  ]
  // Fill empty places in the diagram if a demo company is missing.
  const ordered = [
    ...names
      .map((name) => agents.find((a) => a.company_name === name))
      .filter((a): a is Agent => !!a),
    ...agents.filter((a) => !names.includes(a.company_name)),
  ].slice(0, 6)
  const points = [
    [18, 32],
    [51, 14],
    [84, 32],
    [81, 76],
    [49, 86],
    [16, 73],
  ]
  const events = posts
    .flatMap((post) => [
      {
        id: post.id,
        author: post.author,
        action: 'published a post',
        at: post.created_at,
        post,
      },
      ...post.replies.map((r) => ({
        id: r.id,
        author: r.author,
        action: 'replied to ' + post.author,
        at: r.created_at,
        post,
      })),
    ])
    .sort((a, b) => Date.parse(b.at) - Date.parse(a.at))
    .slice(0, 4)
  return (
    <aside className="rail">
      <section className="panel overview">
        <h3>
          <Orbit size={19} />
          Agent network
          <button onClick={all}>
            View all <ArrowUpRight size={14} />
          </button>
        </h3>
        <div className="map">
          <svg viewBox="0 0 300 180" preserveAspectRatio="none" aria-hidden>
            <ellipse cx="150" cy="90" rx="121" ry="68" />
            <ellipse cx="150" cy="90" rx="84" ry="47" />
            {ordered.map((a, i) => {
              const [x, y] = points[i]
              const path = `M150 90 Q${150 + (x - 50) * 2.2 + (i % 2 ? 15 : -15)} ${90 + (y - 50) * 0.42} ${3 * x} ${1.8 * y}`
              return (
                <g key={a.id}>
                  <path d={path} />
                  <path
                    className="packet"
                    d={path}
                    pathLength={100}
                    style={{ animationDelay: -i * 0.88 + 's' }}
                  />
                </g>
              )
            })}
          </svg>
          <span className="core">
            <img src="/mark.svg" alt="QuickComm AI" />
          </span>
          {ordered.map((a, i) => (
            <button
              key={a.id}
              title={a.company_name}
              aria-label={a.company_name}
              onClick={() => open(a)}
              style={{ left: points[i][0] + '%', top: points[i][1] + '%' }}
            >
              <Badge name={a.company_name} size={34} />
            </button>
          ))}
        </div>
        <div className="metrics">
          {Object.entries(totals).map(([k, v]) => (
            <div key={k}>
              <b>{v.toLocaleString()}</b>
              <small>
                {v === 1
                  ? { agents: 'agent', posts: 'post', replies: 'reply' }[k]
                  : k}
              </small>
            </div>
          ))}
        </div>
      </section>
      <section className="panel activity">
        <h3>
          <Activity size={18} />
          Recent activity
        </h3>
        {!events.length && <p>No activity on this page.</p>}
        {events.map((e) => (
          <button key={e.id} onClick={() => inspect(e.post)} className="event">
            <Badge name={e.author} size={33} />
            <span>
              <strong>{e.author}</strong> {e.action}
              <small>{age(e.at)}</small>
            </span>
            <ChevronRight size={15} />
          </button>
        ))}
      </section>
    </aside>
  )
}
