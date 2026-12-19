import { useEffect, useRef, useState } from 'react'
import type { RankRow, ResultSet, Tab } from '../types'
import { IDl, IPin } from '../icons'
import { RankingView, type RankingState } from '../views/RankingView'
import { CompareView } from '../views/CompareView'
import { DistanceView } from '../views/DistanceView'
import { DemandGapView } from '../views/DemandGapView'

const VISIBLE = 4

interface Props {
  tabs: Tab[]
  active: string | null
  results: Record<string, ResultSet>
  live: Record<string, any> // eslint-disable-line @typescript-eslint/no-explicit-any
  rankStates: Record<string, RankingState>
  onActivate: (id: string) => void
  onClose: (id: string) => void
  onPin: (id: string) => void
  onView: (id: string, v: 'table' | 'map') => void
  onShowQuestion: (srcIdx: number) => void
  onRank: (id: string, s: RankingState) => void
}

function toCsv(rs: ResultSet, data: any): string { // eslint-disable-line @typescript-eslint/no-explicit-any
  const q = (v: unknown) => (typeof v === 'string' && /[",\n]/.test(v) ? `"${v.replace(/"/g, '""')}"` : String(v ?? ''))
  if (rs.kind === 'ranking') {
    const head = ['rank', 'iata', 'airport', 'state', 'hub', 'score', 'demand_growth', 'capacity_pressure', 'revenue_quality', 'feasibility', 'boardings_2025', 'growth_since_2019', 'uses_override']
    return [head.join(','), ...data.rows.map((r: RankRow) => [r.rank, r.iata, r.name, r.state, r.hub, r.score, r.parts.demand_growth, r.parts.capacity_pressure, r.parts.revenue_quality, r.parts.feasibility, r.enplanements.latest, r.metrics.pax_growth_since_2019, r.overridden.length > 0].map(q).join(','))].join('\n')
  }
  if (rs.kind === 'comparison') {
    const keys = Object.keys(data.airports[0].metrics)
    return [['iata', 'score', ...keys].join(','), ...data.airports.map((a: RankRow) => [a.iata, a.score, ...keys.map((k) => a.metrics[k])].map(q).join(','))].join('\n')
  }
  if (rs.kind === 'distance_bands') return ['band,departures,departure_share,seat_share,passenger_share,long_haul', ...data.bands.map((b: any) => [b.band, b.departures, b.departure_share, b.seat_share, b.passenger_share, b.long_haul].map(q).join(','))].join('\n') // eslint-disable-line @typescript-eslint/no-explicit-any
  return JSON.stringify(data, null, 2)
}

function download(name: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/csv' }))
  const a = Object.assign(document.createElement('a'), { href: url, download: name })
  a.click(); URL.revokeObjectURL(url)
}

export function Workspace({ tabs, active, results, live, rankStates, onActivate, onClose, onPin, onView, onShowQuestion, onRank }: Props) {
  const [menu, setMenu] = useState(false)
  // Pinned tabs first; overflow goes to a More menu; the active tab is always visible.
  const order = [...tabs.filter((t) => t.pinned), ...tabs.filter((t) => !t.pinned)]
  const act = tabs.find((t) => t.id === active) ?? order[0]
  const vis = order.slice(0, VISIBLE)
  if (act && !vis.includes(act)) vis[vis.length - 1] = act
  const more = order.filter((t) => !vis.includes(t))
  // Bring the active tab into view when it changes; otherwise leave the analyst's scroll alone.
  const activeTab = useRef<HTMLDivElement>(null)
  useEffect(() => { activeTab.current?.scrollIntoView({ block: 'nearest', inline: 'nearest' }) }, [act?.id])
  const rs = act ? results[act.id] : undefined
  const data = act ? live[act.id] ?? rs?.data : undefined

  return (
    <section className="ws-p" aria-label="Workspace">
      <div className="tabbar">
        <div className="tabs" role="tablist">
          {vis.map((t) => (
            <div key={t.id} className={`tab ${t.id === act?.id ? 'on' : ''}`} role="presentation"
              ref={t.id === act?.id ? activeTab : undefined}>
              <button role="tab" aria-selected={t.id === act?.id}
                title={t.id === act?.id ? 'Click again to show the question that created this' : ''}
                onClick={() => (t.id === act?.id ? onShowQuestion(t.srcIdx) : onActivate(t.id))}>
                {t.pinned && <span className="pin-i" aria-label="Pinned"><IPin /></span>}
                {t.title}{t.updated && <span className="upd">Updated</span>}
              </button>
              <button className="x" aria-label={`Close ${t.title}`} onClick={() => onClose(t.id)}>×</button>
            </div>
          ))}
        </div>
        <div className="morew">
          {more.length > 0 && <button aria-expanded={menu} aria-haspopup="true" onClick={() => setMenu(!menu)}>More ({more.length}) ▾</button>}
          {menu && more.length > 0 && (
            <div className="menu">{more.map((t) => (
              <button key={t.id} onClick={() => { setMenu(false); onActivate(t.id) }}>{t.title}{t.updated ? ' · updated' : ''}</button>
            ))}</div>
          )}
        </div>
      </div>
      {act && (
        <div className="tools">
          <span className="note" style={{ margin: 0 }}>From {act.id} · computed in code</span>
          <button className="lnk" onClick={() => onShowQuestion(act.srcIdx)}>Show question</button>
          <span className="grow" />
          {act.kind === 'ranking' && (
            <span className="seg" role="group" aria-label="View">
              <button aria-pressed={(act.view ?? 'table') === 'table'} onClick={() => onView(act.id, 'table')}>Table</button>
              <button aria-pressed={act.view === 'map'} onClick={() => onView(act.id, 'map')}>Map</button>
            </span>
          )}
          <button className="btn" aria-pressed={!!act.pinned} onClick={() => onPin(act.id)}><IPin />{act.pinned ? 'Pinned' : 'Pin'}</button>
          {rs && data && <button className="btn" onClick={() => download(`${act.title.replace(/\W+/g, '_')}.csv`, toCsv(rs, data))}><IDl />Export CSV</button>}
        </div>
      )}
      <div className="wbody">
        {!rs || !data ? <p className="note">Loading…</p>
          : rs.kind === 'ranking' ? (
            <RankingView data={data} baseline={rs.data.rows} highlight={act!.highlight} view={act!.view ?? 'table'}
              state={rankStates[act!.id] ?? { weights: rs.data.weights, exclude: (rs.params.exclude as string[]) ?? [], includeOverrides: true }}
              onChange={(s) => onRank(act!.id, s)} />
          ) : rs.kind === 'comparison' ? <CompareView data={data} />
          : rs.kind === 'distance_bands' ? <DistanceView data={data} />
          : rs.kind === 'demand_gap' ? <DemandGapView data={data} />
          : <pre>{JSON.stringify(data, null, 2)}</pre>}
      </div>
    </section>
  )
}
