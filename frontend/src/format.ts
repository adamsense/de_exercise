import type { MetricInfo, NoteKind } from './types'

export const PARTS = [
  { k: 'demand_growth', n: 'Demand growth', c: 'var(--p1)' },
  { k: 'capacity_pressure', n: 'Capacity pressure', c: 'var(--p2)' },
  { k: 'revenue_quality', n: 'Revenue quality', c: 'var(--p3)' },
  { k: 'feasibility', n: 'Feasibility', c: 'var(--p4)' },
] as const

export const DEFAULT_WEIGHTS: Record<string, number> = {
  demand_growth: 30, capacity_pressure: 35, revenue_quality: 20, feasibility: 15,
}

export const KIND_LABEL: Record<string, string> = {
  off: 'Official data', der: 'Derived or proxy', web: 'Web, unverified', '': '',
}

export const metricKind = (m?: MetricInfo): NoteKind => (m?.kind === 'derived' ? 'der' : 'off')

export const esc = (s: unknown) =>
  String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]!)

export function fmtMetric(v: number | null | undefined, unit?: string): string {
  if (v == null) return '–'
  if (unit === 'pct') return `${(v * 100).toFixed(1)}%`
  if (unit === 'usd') return v >= 1e6 ? `$${(v / 1e6).toFixed(1)}M` : `$${Math.round(v / 1e3)}k`
  if (unit === 'ratio') return v.toFixed(2)
  return String(v)
}

export const fmtPax = (n?: number | null) =>
  n == null ? '–' : n >= 1e6 ? `${(n / 1e6).toFixed(1)}M` : n >= 1e3 ? `${Math.round(n / 1e3)}k` : String(n)

export const fmtPct = (v?: number | null, d = 0) => (v == null ? '–' : `${(v * 100).toFixed(d)}%`)

/** Escape everything, then allow back only <b> and the {n:words} note markers. */
export function safeParagraph(text: string, notes: { kind: NoteKind; text: string }[]): string {
  let h = esc(text).replace(/&lt;(\/?)b&gt;/g, '<$1b>')
  h = h.replace(/\{(\d+):([^}]+)\}/g, (_, n, words) => {
    const note = notes[Number(n) - 1]
    if (!note) return words
    const tip = esc(`${KIND_LABEL[note.kind] || 'Note'}|${note.text}`)
    return `<span class="mk${note.kind ? ' k-' + note.kind : ''}" tabindex="0" data-tip="${tip}">${words}${note.kind ? '<span class="dot"></span>' : ''}<sup>${n}</sup></span>`
  })
  return h
}
