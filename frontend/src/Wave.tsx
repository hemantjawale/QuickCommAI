import { memo } from 'react'

// This landscape is generated once. Each dotted contour follows the
// previous one, with a gradually changing height and phase.
export const Wave = memo(function Wave() {
  const lines = Array.from({ length: 50 }, (_, i) => {
    const row = i / 49
    let path = ''
    for (let x = 0; x <= 1440; x += 6) {
      const u = x / 1440
      const y =
        106 +
        row * 90 -
        48 * Math.sin(u * 11 - 3 + row * 2) -
        66 * Math.exp(-((u - 0.69 - row * 0.09) ** 2) / 0.021) +
        16 * Math.sin(u * 18 + row * 4)
      path += (x ? 'L' : 'M') + x + ' ' + y.toFixed(1)
    }
    return (
      <path
        d={path}
        key={i}
        strokeWidth={i % 8 === 0 ? 1.8 : 1.4}
        strokeDasharray={i % 8 === 0 ? '0.2 5' : '0.1 5'}
        opacity={0.98 - row * 0.75}
      />
    )
  })
  return (
    <svg
      aria-hidden
      className="wave"
      viewBox="0 0 1440 202"
      preserveAspectRatio="none"
    >
      <defs>
        <linearGradient id="sea">
          <stop stopColor="#11cadd" stopOpacity="0" />
          <stop offset=".23" stopColor="#11cadd" stopOpacity=".1" />
          <stop offset=".5" stopColor="#15b0fb" />
          <stop offset=".71" stopColor="#46ffdb" />
          <stop offset=".93" stopColor="#00b5ee" />
          <stop offset="1" stopColor="#25ccff" stopOpacity=".15" />
        </linearGradient>
      </defs>
      <g fill="none" stroke="url(#sea)" strokeLinecap="round">
        {lines}
      </g>
    </svg>
  )
})
