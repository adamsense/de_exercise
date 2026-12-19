import { fmtPct } from '../format'

interface Band { band: string; departures: number; departure_share: number; seat_share: number; passenger_share: number; long_haul: boolean }
interface Data { airport: string; year: number; long_haul_miles: number; long_haul_departure_share: number; total_departures: number; long_haul_passenger_share: number; total_passengers: number; bands: Band[]; top_long_haul_routes: { dest: string; country: string; distance_mi: number; departures: number }[] }

export function DistanceView({ data }: { data: Data }) {
  const max = Math.max(...data.bands.map((b) => b.departure_share), 0.01)
  return (
    <>
      <h2>{fmtPct(data.long_haul_departure_share, 1)} of {data.airport} departures fly over {data.long_haul_miles.toLocaleString()} miles, carrying {fmtPct(data.long_haul_passenger_share, 1)} of its passengers</h2>
      <p className="note">Share of {data.total_departures.toLocaleString()} scheduled passenger departures from {data.airport} by distance, {data.year} · passenger flights only, cargo and charter not counted · BTS T-100</p>
      <div className="bands" style={{ maxWidth: 600, marginTop: 16 }}>
        {data.bands.map((b) => (
          <div className="row" key={b.band}>
            <span style={{ fontSize: 14 }}>{b.band}</span>
            <span className="trk"><span style={{ width: `${(b.departure_share / max) * 100}%`, background: b.long_haul ? 'var(--p2)' : 'var(--p3)' }} /></span>
            <b data-tip={`Passengers and seats|${fmtPct(b.passenger_share, 1)} of passengers, ${fmtPct(b.seat_share, 1)} of seats; ${b.departures.toLocaleString()} departures`}>{fmtPct(b.departure_share, 1)}</b>
          </div>
        ))}
      </div>
      <p className="note" style={{ marginTop: 14 }}><span className="sw" style={{ background: 'var(--p2)' }} />Counted as long-haul. The threshold is an assumption; ask to change it.</p>
      {data.top_long_haul_routes.length > 0 && (
        <>
          <h2 style={{ fontSize: 17, marginTop: 20 }}>Long-haul routes</h2>
          <table style={{ maxWidth: 560 }}>
            <thead><tr><th>Destination</th><th>Country</th><th>Miles</th><th>Departures</th></tr></thead>
            <tbody>{data.top_long_haul_routes.map((r) => (
              <tr key={r.dest}><td>{r.dest}</td><td>{r.country}</td><td>{r.distance_mi.toLocaleString()}</td><td>{r.departures.toLocaleString()}</td></tr>
            ))}</tbody>
          </table>
        </>
      )}
    </>
  )
}
