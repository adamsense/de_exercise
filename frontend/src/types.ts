// Shapes returned by the API. Kept in one place so views and chat agree.

export type NoteKind = 'off' | 'der' | 'web' | ''

export interface Note { text: string; basis: string; kind: NoteKind }
export interface Chip { label: string; kind?: string; url?: string }
export interface ResultRef {
  id: string
  title: string
  kind: string | null
  action: 'open' | 'update' | 'highlight'
  replaces: string | null
}
export interface TraceStep { node: string; detail: string }

export interface Answer {
  scope: string
  paragraphs: string[]
  notes: Note[]
  chips: Chip[]
  results: ResultRef[]
  follow_ups: string[]
  trace: TraceStep[]
  reasoning?: Record<string, string>
  review: { status: 'passed' | 'flagged' | 'numbers_only' | 'failed' | 'skipped'; problems?: string[] }
  intent: string
  errors?: string[]
  run_id?: string
  pending?: Proposal[] // web values waiting for the analyst's yes or no
}

export interface Proposal {
  id: string; iata: string; metric: string; label: string; unit: string; value: number
  source_url: string; publisher: string; published: string; quote: string
}

export interface Turn { idx: number; question: string; answer?: Answer; progress?: TraceStep[]; error?: string }

export interface SessionSummary { id: string; title: string; updated_at: string }

export interface SourceRef { id: string; publisher: string; dataset: string; as_of: string; url: string; kind: string }

export interface MetricInfo { label: string; unit: 'pct' | 'usd' | 'ratio'; sources: string[]; kind: 'official' | 'derived' }

export interface RankRow {
  rank: number | null
  iata: string
  name: string
  city: string
  state: string
  lat: number
  lon: number
  hub: string
  score: number | null
  parts: Record<string, number | null>
  metrics: Record<string, number | null>
  metric_pcts: Record<string, number | null>
  missing_parts: string[]
  enplanements: { latest: number; base: number | null }
  connecting_share: number | null
  overridden: string[]
  avg_dep_delay_min?: number | null
  cancelled_share?: number | null
  departures?: number | null
}

export interface ResultSet {
  id: string
  kind: 'ranking' | 'comparison' | 'distance_bands' | string
  title: string
  params: Record<string, unknown>
  data: any // eslint-disable-line @typescript-eslint/no-explicit-any
  sources: SourceRef[]
}

export interface Tab {
  id: string // result set id currently shown
  kind: string
  title: string
  srcIdx: number // turn that created it
  pinned?: boolean
  updated?: boolean
  highlight?: string[]
  view?: 'table' | 'map'
}
