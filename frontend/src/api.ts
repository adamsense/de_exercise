import type { ResultSet, SessionSummary, Turn } from './types'

async function json<T>(r: Response): Promise<T> {
  if (!r.ok) throw new Error((await r.text()) || r.statusText)
  return r.json() as Promise<T>
}

export const api = {
  health: () => fetch('/api/health').then((r) => json<{ model_problem: string | null; llm_model: string; sources: { id: string; as_of: string }[] }>(r)),
  sessions: () => fetch('/api/sessions').then((r) => json<SessionSummary[]>(r)),
  newSession: () => fetch('/api/sessions', { method: 'POST' }).then((r) => json<{ id: string; title: string }>(r)),
  session: (id: string) =>
    fetch(`/api/sessions/${id}`).then((r) => json<{ id: string; title: string; ui: any; turns: Turn[] }>(r)), // eslint-disable-line @typescript-eslint/no-explicit-any
  saveUi: (id: string, ui: unknown) =>
    fetch(`/api/sessions/${id}/ui`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(ui) }),
  result: (id: string) => fetch(`/api/results/${id}`).then((r) => json<ResultSet>(r)),
  rescore: (id: string, body: { weights?: Record<string, number>; exclude?: string[]; include_overrides?: boolean }) =>
    fetch(`/api/results/${id}/rescore`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
      .then((r) => json<{ data: any }>(r)), // eslint-disable-line @typescript-eslint/no-explicit-any
}

export type ChatEvent =
  | { type: 'progress'; node: string; label: string; detail: string }
  | { type: 'answer'; answer: import('./types').Answer; title: string; idx: number }
  | { type: 'error'; message: string }

/** POST a question and read the server-sent events as they arrive. */
export const ask = (sessionId: string, question: string, onEvent: (e: ChatEvent) => void) =>
  stream(`/api/sessions/${sessionId}/chat`, { question }, onEvent)

/** The analyst's answer to a paused turn: which web values to use. */
export const resume = (sessionId: string, accept: string[], onEvent: (e: ChatEvent) => void) =>
  stream(`/api/sessions/${sessionId}/resume`, { accept }, onEvent)

async function stream(url: string, body: unknown, onEvent: (e: ChatEvent) => void): Promise<void> {
  const r = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!r.ok || !r.body) throw new Error(await r.text())
  const reader = r.body.getReader()
  const dec = new TextDecoder()
  let buf = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buf += dec.decode(value, { stream: true })
    let i
    while ((i = buf.search(/\r?\n\r?\n/)) >= 0) {
      const block = buf.slice(0, i)
      buf = buf.slice(i).replace(/^\r?\n\r?\n/, '')
      const data = block.split(/\r?\n/).filter((l) => l.startsWith('data:')).map((l) => l.slice(5).trim()).join('\n')
      if (data) onEvent(JSON.parse(data))
    }
  }
}
