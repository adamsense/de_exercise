import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { MetricInfo, RankRow } from '../types'
import { PARTS, fmtMetric, fmtPct } from '../format'

interface Data { airports: RankRow[]; indexed_to_2019: Record<string, Record<string, number>>; enplanements: Record<string, Record<string, number>>; metric_info: Record<string, MetricInfo> }

const COLORS = ['var(--p1)', 'var(--p2)', 'var(--p4)', 'var(--der)']

// Rows: label, value getter, higher = more congested?
const ROWS: [string, (a: RankRow) => number | null | undefined, (v: number | null | undefined) => string, boolean][] = [
  ['Capacity pressure score', (a) => a.parts.capacity_pressure, (v) => (v == null ? '–' : v.toFixed(0)), true],
  ['Load factor', (a) => a.metrics.load_factor, (v) => fmtMetric(v, 'pct'), true],
  ['Departures 15+ min late', (a) => a.metrics.delayed_share, (v) => fmtMetric(v, 'pct'), true],
  ['Avg departure delay', (a) => a.avg_dep_delay_min, (v) => (v == null ? '–' : `${v.toFixed(1)} min`), true],
  ['Cancelled', (a) => a.cancelled_share, (v) => fmtPct(v, 1), true],
  ['Passengers 2025 vs 2019 (2019 = 100)', () => null, () => '', true],
]

export function CompareView({ data }: { data: Data }) {
  const aps = data.airports
  const years = Object.keys(data.indexed_to_2019[aps[0]?.iata] ?? {}).sort()
  const series = years.map((y) => ({ year: y, ...Object.fromEntries(aps.map((a) => [a.iata, data.indexed_to_2019[a.iata]?.[y]])) }))
  const grid = { gridTemplateColumns: `minmax(160px,1.4fr) ${aps.map(() => '1fr').join(' ')}` }
  return (
    <>
      <h2>{aps.map((a) => a.iata).join(' vs ')}: congestion signals</h2>
      <p className="note">2025 · ◆ marks the more congested airport on each line · BTS T-100, BTS on-time, FAA enplanements</p>
      <div className="cmp" style={grid}>
        <div />
        {aps.map((a) => <div key={a.iata} className="h">{a.iata}<div className="note" style={{ margin: 0, fontWeight: 400, fontSize: 12 }}>{a.name}</div></div>)}
        {ROWS.map(([label, get, fmt, up]) => {
          const isIdx = label.startsWith('Passengers')
          const vals = aps.map((a) => (isIdx ? data.indexed_to_2019[a.iata]?.['2025'] : get(a)) ?? null)
          const present = vals.filter((v): v is number => v != null)
          const best = present.length > 1 ? (up ? Math.max(...present) : Math.min(...present)) : null
          return [
            <div key={label} className="k">{label}</div>,
            ...vals.map((v, i) => <div key={label + i} className={v != null && v === best ? 'w' : ''}>{isIdx ? (v == null ? '–' : v.toFixed(0)) : fmt(v)}</div>),
          ]
        })}
        {PARTS.filter((p) => p.k !== 'capacity_pressure').map((p) => [
          <div key={p.k} className="k">{p.n} score</div>,
          ...aps.map((a) => <div key={p.k + a.iata}>{a.parts[p.k]?.toFixed(0) ?? '–'}</div>),
        ])}
      </div>
      <h2 style={{ fontSize: 17 }}>Passengers, indexed to 2019 = 100</h2>
      <p className="note">Indexed so airports of different size compare fairly · FAA enplanements CY2019 to CY2025</p>
      <div style={{ width: '100%', height: 280 }}>
        <ResponsiveContainer>
          <LineChart data={series} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
            <CartesianGrid stroke="var(--line)" vertical={false} />
            <XAxis dataKey="year" tick={{ fill: 'var(--sub)', fontSize: 12 }} stroke="var(--line)" />
            <YAxis tick={{ fill: 'var(--sub)', fontSize: 12 }} stroke="var(--line)" domain={['auto', 'auto']} />
            <ReferenceLine y={100} stroke="var(--sub)" strokeDasharray="4 3" />
            <Tooltip contentStyle={{ background: 'var(--bg)', border: '1px solid var(--line)' }} />
            <Legend />
            {aps.map((a, i) => <Line key={a.iata} type="monotone" dataKey={a.iata} stroke={COLORS[i]} strokeWidth={2.5} dot={{ r: 3 }} />)}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </>
  )
}
