import { fmtPct } from '../format'

type Signal = 'load_factor' | 'delayed_share' | 'pax_minus_seat_growth'
interface Data {
  airport: string; name: string; base_year: number; year: number; verdict: string
  signals: Record<string, number | null>; percentiles: Record<Signal, number | null>; high_signals: Signal[]
}

// Kind decides the marker colour: official figures green, derived (computed in code) amber.
const ROWS: { key: Signal; label: string; kind: 'off' | 'der'; value: (s: Data['signals'], d: Data) => string; tip: string }[] = [
  { key: 'load_factor', label: 'Load factor', kind: 'der', value: (s) => fmtPct(s.load_factor), tip: 'Passengers ÷ seats, BTS T-100' },
  { key: 'delayed_share', label: 'Delayed departures', kind: 'off', value: (s) => fmtPct(s.delayed_share), tip: 'Share 15+ min late, BTS on-time, reporting carriers' },
  { key: 'pax_minus_seat_growth', label: 'Passengers vs seats', kind: 'der',
    value: (s) => (s.pax_growth == null || s.seat_growth == null ? '–' : `${fmtPct(s.pax_growth, 1)} vs ${fmtPct(s.seat_growth, 1)}`),
    tip: 'Growth since base year, passengers against seats; passengers growing faster suggests demand outpacing supply' },
]

export function DemandGapView({ data }: { data: Data }) {
  return (
    <>
      <h2>{data.airport}: {data.verdict} signs of unmet demand</h2>
      <p className="note">{data.name} · each signal's percentile among US commercial airports · {data.year} vs {data.base_year} · estimated from proxies, not measured</p>
      <div className="bands" style={{ maxWidth: 640, marginTop: 16 }}>
        {ROWS.map((r) => {
          const p = data.percentiles[r.key]
          const high = data.high_signals.includes(r.key)
          return (
            <div className="row" key={r.key} style={{ gridTemplateColumns: '170px 1fr 130px' }}>
              <span style={{ fontSize: 14 }} data-tip={`${r.label}|${r.tip}`}>{r.label}<span className={`dot k-${r.kind}`} /></span>
              <span className="trk" data-tip={`Percentile|${p == null ? 'no data' : `${p.toFixed(0)} of 100`}`}>
                <span style={{ width: `${p ?? 0}%`, background: high ? 'var(--p2)' : 'var(--p3)' }} />
              </span>
              <b>{r.value(data.signals, data)}</b>
            </div>
          )
        })}
      </div>
      <p className="note" style={{ marginTop: 14 }}><span className="sw" style={{ background: 'var(--p2)' }} />At or above the 75th percentile: points to unmet demand. Two or more make a strong signal.</p>
    </>
  )
}
