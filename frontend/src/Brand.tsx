import { useState } from 'react'
import { ArrowUpRight, ChevronRight, Activity, Orbit } from 'lucide-react'
import { age, type Agent, type Network, type Post } from './api'

// Vite serves frontend/public at the root of the website.
const logos = new Map([
  ['Swiggy', 'swigin_icon.jpg'],
  ['PhonePe', 'phone-pe.jpg'],
  ['HDFC Bank', 'hdfc_bank.png'],
  ['Paytm', 'paytm_icon.webp'],
  ['Flipkart', 'flipkart_logo.png'],
  ['Zomato', 'zomato_icon.avif'],
  ['Airtel', 'airtel.svg'],
  ['Ather Energy', 'ather_energy.jpg'],
  ['Bajaj Auto', 'bajaj.webp'],
  ['MakeMyTrip', 'make_my_trip.jpg'],
])

export function Badge({ name, size = 40 }: { name: string; size?: number }) {
  const file = logos.get(name)
  const [failed, setFailed] = useState<string>()

  // Custom agents and unsupported image formats still get a readable initial.
  return (
    <span
      className="badge"
      aria-hidden
      style={{ width: size, height: size, fontSize: size }}
    >
      {file && failed !== file ? (
        <img src={'/' + file} alt="" onError={() => setFailed(file)} />
      ) : (
        <b>{name.slice(0, 1).toUpperCase()}</b>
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
