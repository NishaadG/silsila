import { useState } from 'react'
import results from '../../backend/results/simulation.json'

const SERIES = [
  { key: 'chains', name: 'Chains, repaired', colour: 'var(--series-1)' },
  { key: 'chains_without_repair', name: 'Chains, never repaired', colour: 'var(--series-2)' },
  { key: 'one_to_one', name: 'One-to-one giving', colour: 'var(--series-3)' },
] as const

const [W, H, L, R, T, B] = [520, 310, 40, 18, 16, 48]
const percent = (n: number) => `${Math.round(n * 100)}%`

function Lines({ measure, top, title }: { measure: 'warmer' | 'outside'; top: number; title: string }) {
  const [at, setAt] = useState<number | null>(null)
  const rows = results.rows
  const x = (i: number) => L + ((W - L - R) * i) / (rows.length - 1)
  const y = (v: number) => T + (H - T - B) * (1 - v / top)
  const value = (i: number, key: (typeof SERIES)[number]['key']) => rows[i][key][measure]

  return (
    <figure className="chart">
      <figcaption>{title}</figcaption>
      <div className="plot">
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${title}. The same numbers are in the table below.`} onPointerLeave={() => setAt(null)}>
          {[0, top / 4, top / 2, (top * 3) / 4, top].map((t) => (
            <g key={t}>
              <line x1={L} x2={W - R} y1={y(t)} y2={y(t)} className="grid" />
              <text x={L - 8} y={y(t) + 4} textAnchor="end">{t}</text>
            </g>
          ))}
          {rows.map((row, i) => (
            <text key={row.dropout} x={x(i)} y={H - B + 20} textAnchor="middle">{percent(row.dropout)}</text>
          ))}
          <text x={(L + W - R) / 2} y={H - 5} textAnchor="middle">of people drop out</text>
          {at !== null && <line x1={x(at)} x2={x(at)} y1={T} y2={H - B} className="cross" />}
          {SERIES.map((s) => (
            <g key={s.key}>
              <polyline points={rows.map((_, i) => `${x(i)},${y(value(i, s.key))}`).join(' ')} fill="none" stroke={s.colour} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
              {rows.map((_, i) => (
                <circle key={i} cx={x(i)} cy={y(value(i, s.key))} r={at === i ? 6 : 4.5} fill={s.colour} stroke="var(--paper)" strokeWidth="2" />
              ))}
            </g>
          ))}
          {rows.map((row, i) => (
            <rect
              key={row.dropout}
              x={x(i) - (W - L - R) / 6}
              y={0}
              width={(W - L - R) / 3}
              height={H - B}
              fill="transparent"
              tabIndex={0}
              aria-label={`${percent(row.dropout)} drop out`}
              onPointerEnter={() => setAt(i)}
              onFocus={() => setAt(i)}
              onBlur={() => setAt(null)}
            />
          ))}
        </svg>
        {at !== null && (
          <div className={`tip ${at > 1 ? 'left' : ''}`} style={{ left: `${(x(at) / W) * 100}%` }}>
            <strong>{percent(rows[at].dropout)} drop out</strong>
            {SERIES.map((s) => (
              <span key={s.key}>
                <i style={{ background: s.colour }} />
                <b>{value(at, s.key)}</b> {s.name}
              </span>
            ))}
          </div>
        )}
      </div>
    </figure>
  )
}

export function Results() {
  return (
    <div className="results">
      <ul className="legend">
        {SERIES.map((s) => (
          <li key={s.key}>
            <i style={{ background: s.colour }} />
            {s.name}
          </li>
        ))}
      </ul>
      <div className="charts">
        <Lines measure="warmer" top={120} title="People who got something warm (simulated)" />
        <Lines measure="outside" top={32} title="Of them, people sleeping or working outside (simulated)" />
      </div>
      <details>
        <summary>See the numbers as a table</summary>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Drop out</th>
                {SERIES.map((s) => (
                  <th key={s.key}>
                    {s.name}
                    <small>all / outside</small>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {results.rows.map((row) => (
                <tr key={row.dropout}>
                  <td>{percent(row.dropout)}</td>
                  {SERIES.map((s) => (
                    <td key={s.key}>
                      {row[s.key].warmer} / {row[s.key].outside}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  )
}
