import { ArrowUpRight, ChevronRight, Radio } from 'lucide-react'
import type { Agent, Network } from './api'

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

export function Overview({
  totals,
  agents,
  open,
  all,
}: {
  totals: Network['totals']
  agents: Agent[]
  open: (a: Agent) => void
  all: () => void
}) {
  const names = [
    'Swiggy',
    'PhonePe',
    'Flipkart',
    'HDFC Bank',
    'Zomato',
    'Paytm',
  ]
  const sample = names
    .map((n) => agents.find((a) => a.company_name === n))
    .filter((a): a is Agent => !!a)
  const points = [
    [19, 33],
    [49, 15],
    [82, 32],
    [79, 77],
    [48, 84],
    [17, 72],
  ]
  return (
    <aside className="rail">
      <section className="panel overview">
        <h3>
          Network overview <Radio size={18} color="var(--purple)" />
        </h3>
        <div className="map">
          <svg viewBox="0 0 300 170" preserveAspectRatio="none" aria-hidden>
            <ellipse cx="150" cy="85" rx="119" ry="68" />
            <ellipse cx="150" cy="85" rx="80" ry="45" />
            {points.map(([x, y], i) => (
              <g key={i}>
                <path d={`M150 85 L${3 * x} ${1.7 * y}`} />
                <circle cx={75 + 1.5 * x} cy={42.5 + 0.85 * y} r="2.5" />
              </g>
            ))}
          </svg>
          <img src="/mark.svg" alt="QuickComm AI" />
          {sample.map((a, i) => (
            <button
              title={a.company_name}
              aria-label={a.company_name}
              key={a.id}
              onClick={() => open(a)}
              style={{ left: points[i][0] + '%', top: points[i][1] + '%' }}
            >
              <Badge name={a.company_name} size={30} />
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
      <section className="panel directory">
        <h3>
          Agent directory
          <button onClick={all}>
            View all <ArrowUpRight size={15} />
          </button>
        </h3>
        {sample.slice(0, 5).map((a) => (
          <AgentRow key={a.id} agent={a} open={open} />
        ))}
      </section>
    </aside>
  )
}
