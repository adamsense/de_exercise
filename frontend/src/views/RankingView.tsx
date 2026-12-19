import { useMemo, useState } from 'react'
import { createColumnHelper, flexRender, getCoreRowModel, getSortedRowModel, useReactTable, type SortingState } from '@tanstack/react-table'
import type { MetricInfo, RankRow } from '../types'
import { DEFAULT_WEIGHTS, PARTS, fmtMetric, fmtPax, fmtPct, metricKind } from '../format'
import { MapView } from './MapView'

export interface RankingState { weights: Record<string, number>; exclude: string[]; includeOverrides: boolean }

interface Props {
  data: { label: string; rows: RankRow[]; weights: Record<string, number>; metric_info: Record<string, MetricInfo>; universe_size: number; not_found?: string[] }
  baseline: RankRow[] // rows as first computed, to show rank movement
  state: RankingState
  highlight?: string[]
  view: 'table' | 'map'
  onChange: (s: RankingState) => void
}

const PART_METRICS: Record<string, string[]> = {
  demand_growth: ['pax_growth_since_2019'],
  capacity_pressure: ['load_factor', 'delayed_share'],
  revenue_quality: ['long_haul_seat_share', 'intl_seat_share', 'hub_size'],
  feasibility: ['aip_grants_5y_usd', 'top_airline_seat_share'],
}

const col = createColumnHelper<RankRow>()

function Bar({ v, c, mark }: { v: number | null; c: string; mark?: string }) {
  if (v == null) return <span className="bar"><span className="cell-mk k-der" data-tip="Missing data|No data for this part. Its weight is spread over the other parts.">–<span className="dot" /></span></span>
  return (
    <span className="bar">
      {mark ? <span className="cell-mk k-web" data-tip={`Uses your override|${mark}`}>{v.toFixed(0)}<span className="dot" /></span> : v.toFixed(0)}
      <s><i style={{ width: `${v}%`, background: c }} /></s>
    </span>
  )
}

function ScorePop({ row, weights, onClose, at }: { row: RankRow; weights: Record<string, number>; onClose: () => void; at: { x: number; y: number } }) {
  const live = PARTS.filter((p) => row.parts[p.k] != null)
  const tot = live.reduce((s, p) => s + (weights[p.k] || 0), 0) || 1
  return (
    <div className="pop" style={{ left: Math.min(at.x, innerWidth - 360), top: Math.min(at.y, innerHeight - 260) }} role="dialog" aria-label={`Score for ${row.iata}`}>
      <h4>{row.iata} score {row.score?.toFixed(1)} <button className="lnk" style={{ float: 'right' }} onClick={onClose}>Close</button></h4>
      <p className="note" style={{ margin: '0 0 6px' }}>Weighted sum of part scores (percentiles vs {''}all US commercial airports), computed in code.</p>
      <table><tbody>
        {PARTS.map((p) => (
          <tr key={p.k}><td>{p.n}</td><td>{row.parts[p.k]?.toFixed(1) ?? 'missing'}</td>
            <td>× {row.parts[p.k] == null ? 0 : (((weights[p.k] || 0) / tot) * 100).toFixed(0)}%</td></tr>
        ))}
      </tbody></table>
      <p style={{ margin: '6px 0 0' }}><code>= {live.map((p) => `${row.parts[p.k]!.toFixed(1)}×${(((weights[p.k] || 0) / tot) * 100).toFixed(0)}%`).join(' + ')} = {row.score?.toFixed(1)}</code></p>
      {row.missing_parts.length > 0 && <p className="note" style={{ margin: '6px 0 0' }}>Missing: {row.missing_parts.join(', ')}; weights rescaled.</p>}
    </div>
  )
}

export function RankingView({ data, baseline, state, highlight, view, onChange }: Props) {
  const [sel, setSel] = useState<string | null>(highlight?.[0] ?? null)
  const [sorting, setSorting] = useState<SortingState>([])
  const [pop, setPop] = useState<{ row: RankRow; x: number; y: number } | null>(null)
  const w = state.weights
  const sum = Object.values(w).reduce((a, b) => a + b, 0) || 1
  const baseRank = useMemo(() => Object.fromEntries(baseline.map((r) => [r.iata, r.rank])), [baseline])
  const anyOverride = data.rows.some((r) => r.overridden.length) || !state.includeOverrides
  const mi = data.metric_info

  const columns = useMemo(() => [
    col.accessor('rank', {
      header: 'Rank', cell: (c) => {
        const r = c.row.original, mv = r.rank != null && baseRank[r.iata] != null ? baseRank[r.iata]! - r.rank : 0
        return <>{r.rank}{mv !== 0 && <span className={`mv ${mv > 0 ? 'up' : 'dn'}`} aria-label={`${mv > 0 ? 'up' : 'down'} ${Math.abs(mv)} from the first ranking`}>{mv > 0 ? '▲' : '▼'}{Math.abs(mv)}</span>}</>
      },
    }),
    col.accessor('iata', {
      header: 'Airport', cell: (c) => {
        const r = c.row.original
        return <><b>{r.iata}{r.overridden.length > 0 && <span className="badge" title="Uses your override">Override</span>}</b><span>{r.name}, {r.state} · {r.hub === 'N' ? 'nonhub' : `${r.hub} hub`}</span></>
      },
    }),
    col.accessor('score', {
      header: () => <span className="cell-mk k-der" data-tip="Derived or proxy|Investment score, 0 to 100: a stated proxy for renovation profit potential, not profit. Weighted sum of four parts, computed in code.">Score<span className="dot" /></span>,
      cell: (c) => <button className="lnk tot" style={{ textDecoration: 'none' }} aria-label="Show score calculation"
        onClick={(e) => { e.stopPropagation(); setPop({ row: c.row.original, x: e.clientX, y: e.clientY + 12 }) }}>{c.getValue()?.toFixed(1) ?? '–'}</button>,
    }),
    ...PARTS.map((p) => col.accessor((r) => r.parts[p.k], {
      id: p.k, header: p.n,
      cell: (c) => {
        const r = c.row.original
        const ov = r.overridden.filter((m) => PART_METRICS[p.k].includes(m))
        return <Bar v={c.getValue() as number | null} c={p.c} mark={ov.length ? `${ov.join(', ')} uses a web value you accepted (unverified). Untick "Include my overrides" to see the official-only score.` : undefined} />
      },
    })),
    col.accessor((r) => r.enplanements.latest, { id: 'pax', header: 'Boardings 2025', cell: (c) => fmtPax(c.getValue()) }),
    col.accessor((r) => r.metrics.pax_growth_since_2019, {
      id: 'growth', header: 'Growth vs 2019',
      cell: (c) => {
        const r = c.row.original, v = c.getValue()
        if (v == null) return <span className="cell-mk k-der" data-tip="Derived or proxy|No growth figure: fewer than 10,000 boardings in 2019, so a percentage would be noise.">–<span className="dot" /></span>
        const small = (r.enplanements.base ?? 0) < 100_000
        return small ? <span className="cell-mk k-der" data-tip={`Derived or proxy|High growth from a small base (${fmtPax(r.enplanements.base)} to ${fmtPax(r.enplanements.latest)} boardings).`}>{fmtPct(v)}<span className="dot" /></span> : fmtPct(v)
      },
    }),
    col.accessor('connecting_share', {
      header: () => <span className="cell-mk k-der" data-tip="Derived or proxy|Share of boardings that are connections, from the BTS 10% ticket sample, 2025 Q2. Shown for context, not scored: connecting passengers spend in the terminal but skip parking and ground transport.">Connecting<span className="dot" /></span>,
      cell: (c) => fmtPct(c.getValue()),
    }),
  ], [baseRank])

  const table = useReactTable({ data: data.rows, columns, state: { sorting }, onSortingChange: setSorting, getCoreRowModel: getCoreRowModel(), getSortedRowModel: getSortedRowModel() })

  return (
    <>
      <h2>{data.label} ranking</h2>
      <p className="note">
        {data.rows.length} airports · score 0 to 100 against all {data.universe_size} US primary commercial airports · a stated proxy for profit potential
        {state.exclude.length > 0 && <> · excluded: {state.exclude.join(', ')} <button className="lnk" onClick={() => onChange({ ...state, exclude: [] })}>Undo</button></>}
        {data.not_found?.length ? <> · no data for {data.not_found.join(', ')}</> : null}
      </p>
      <div className="weights">
        {PARTS.map((p) => (
          <div key={p.k}>
            <label htmlFor={`w-${p.k}`}><span><span className="sw" style={{ background: p.c }} />{p.n}</span><span>{Math.round(((w[p.k] ?? 0) / sum) * 100)}%</span></label>
            <input type="range" id={`w-${p.k}`} min={0} max={100} value={w[p.k] ?? 0}
              onChange={(e) => onChange({ ...state, weights: { ...w, [p.k]: Number(e.target.value) } })} />
          </div>
        ))}
        <div className="wfoot">
          <span>Re-ranks instantly in code. No AI call.</span>
          <span>
            {anyOverride && (
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, marginRight: 14 }}>
                <input type="checkbox" checked={state.includeOverrides} onChange={(e) => onChange({ ...state, includeOverrides: e.target.checked })} /> Include my overrides
              </label>
            )}
            <button className="lnk" onClick={() => onChange({ ...state, weights: { ...DEFAULT_WEIGHTS } })}>Reset weights</button>
          </span>
        </div>
      </div>
      {view === 'map' ? (
        <MapView rows={data.rows} onPick={(c) => setSel(c)} selected={sel} />
      ) : (
        <div className="scroll">
          <table>
            <thead>{table.getHeaderGroups().map((hg) => (
              <tr key={hg.id}>{hg.headers.map((h) => (
                <th key={h.id} aria-sort={h.column.getIsSorted() === 'asc' ? 'ascending' : h.column.getIsSorted() === 'desc' ? 'descending' : undefined}>
                  <button onClick={h.column.getToggleSortingHandler()}>{flexRender(h.column.columnDef.header, h.getContext())}{{ asc: ' ↑', desc: ' ↓' }[h.column.getIsSorted() as string] ?? ''}</button>
                </th>
              ))}</tr>
            ))}</thead>
            <tbody>
              {table.getRowModel().rows.map((row) => {
                const r = row.original
                return [
                  <tr key={r.iata} className={`r ${sel === r.iata ? 'sel' : ''} ${highlight?.includes(r.iata) ? 'flash' : ''}`} tabIndex={0}
                    aria-expanded={sel === r.iata} onClick={() => setSel(sel === r.iata ? null : r.iata)}
                    onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setSel(sel === r.iata ? null : r.iata) } }}>
                    {row.getVisibleCells().map((c) => (
                      <td key={c.id} className={c.column.id === 'rank' ? 'rk' : c.column.id === 'iata' ? 'apt' : ''}>{flexRender(c.column.columnDef.cell, c.getContext())}</td>
                    ))}
                  </tr>,
                  sel === r.iata && (
                    <tr key={r.iata + '-b'} className="brk"><td colSpan={row.getVisibleCells().length}>
                      <div className="g">
                        {PARTS.map((p) => (
                          <div key={p.k}>
                            <b>{p.n}: {r.parts[p.k]?.toFixed(0) ?? 'missing'}</b>
                            {PART_METRICS[p.k].map((m) => (
                              <div className="mrow" key={m}>
                                <span className={`cell-mk k-${r.overridden.includes(m) ? 'web' : metricKind(mi[m])}`}
                                  data-tip={`${mi[m]?.kind === 'derived' ? 'Derived from official data' : 'Official data'}|${mi[m]?.label}. Source: ${mi[m]?.sources.join(', ')}. Percentile among US commercial airports: ${r.metric_pcts[m]?.toFixed(0) ?? '–'}.`}>
                                  {mi[m]?.label ?? m}<span className="dot" />
                                </span>
                                <span>{fmtMetric(r.metrics[m], mi[m]?.unit)}</span>
                              </div>
                            ))}
                          </div>
                        ))}
                      </div>
                      <p style={{ margin: '10px 0 0' }}><button className="lnk" onClick={(e) => { e.stopPropagation(); onChange({ ...state, exclude: [...state.exclude, r.iata] }) }}>Remove {r.iata} from this ranking</button></p>
                    </td></tr>
                  ),
                ]
              })}
            </tbody>
          </table>
        </div>
      )}
      <div className="legend"><span>Click a row for its breakdown, a score for its calculation.</span><span>▲▼ = change from the first ranking.</span><span>Dotted values carry a caveat; point at them to read it.</span></div>
      <div className="klg">
        <span className="k-off"><span className="dot" />Official data</span><span className="k-der"><span className="dot" />Derived or proxy</span><span className="k-web"><span className="dot" />Web, unverified</span>
        <span>Colour set in code from each value's source type, not by the AI</span>
      </div>
      {pop && <ScorePop row={pop.row} weights={w} at={pop} onClose={() => setPop(null)} />}
    </>
  )
}
