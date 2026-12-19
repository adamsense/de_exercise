import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ask, resume } from './api'
import type { ResultRef, ResultSet, SessionSummary, Tab, Turn } from './types'
import { Rail } from './components/Rail'
import { Chat } from './components/Chat'
import { Workspace } from './components/Workspace'
import { Tip } from './components/Tip'
import type { RankingState } from './views/RankingView'

type Theme = 'light' | 'dark'
const initialTheme = (): Theme => (localStorage.getItem('aia-theme') as Theme) || 'light'

export default function App() {
  const [theme, setTheme] = useState<Theme>(initialTheme)
  const [railC, setRailC] = useState(false)
  const [railW, setRailW] = useState(248)
  const [chatW, setChatW] = useState(40)
  const [sessions, setSessions] = useState<SessionSummary[]>([])
  const [sid, setSid] = useState<string | null>(null)
  const [title, setTitle] = useState('New chat')
  const [turns, setTurns] = useState<Turn[]>([])
  const [tabs, setTabs] = useState<Tab[]>([])
  const [active, setActive] = useState<string | null>(null)
  const [results, setResults] = useState<Record<string, ResultSet>>({})
  const [live, setLive] = useState<Record<string, unknown>>({})
  const [rankStates, setRankStates] = useState<Record<string, RankingState>>({})
  const [busy, setBusy] = useState(false)
  const [modelProblem, setModelProblem] = useState<string | null>(null)
  const [flashIdx, setFlashIdx] = useState<number | null>(null)
  const [toast, setToast] = useState<string | null>(null)
  const mainRef = useRef<HTMLElement>(null)

  useEffect(() => {
    document.documentElement.dataset.ui = theme
    localStorage.setItem('aia-theme', theme)
  }, [theme])
  const refreshSessions = useCallback(() => api.sessions().then(setSessions).catch(() => {}), [])
  useEffect(() => {
    refreshSessions()
    api.health().then((h) => setModelProblem(h.model_problem)).catch(() => setToast('API not reachable. Is make dev running?'))
  }, [refreshSessions])
  useEffect(() => { if (toast) { const t = setTimeout(() => setToast(null), 3000); return () => clearTimeout(t) } }, [toast])

  // Save open tabs per session, so reopening a session restores its workspace.
  useEffect(() => {
    if (!sid) return
    const t = setTimeout(() => api.saveUi(sid, { tabs, active, chatW, rankStates }), 400)
    return () => clearTimeout(t)
  }, [sid, tabs, active, chatW, rankStates])

  const fetchResult = async (id: string) => {
    if (results[id]) return results[id]
    const rs = await api.result(id)
    setResults((r) => ({ ...r, [id]: rs }))
    return rs
  }

  const openResult = async (r: ResultRef, srcIdx: number, answerText = '') => {
    if (r.action === 'highlight') {
      const target = tabs.find((t) => t.id === r.id) ?? tabs.find((t) => t.kind === 'ranking')
      if (!target) return
      const rs = await fetchResult(target.id)
      const codes = new Set((rs.data.rows ?? []).map((x: { iata: string }) => x.iata))
      const hl = [...answerText.matchAll(/\b[A-Z]{3}\b/g)].map((m) => m[0]).filter((c) => codes.has(c))
      setTabs((ts) => ts.map((t) => ({ ...t, updated: false, highlight: t.id === target.id ? hl : undefined })))
      setActive(target.id)
      return
    }
    const rs = await fetchResult(r.id)
    setTabs((ts) => {
      const cleared = ts.map((t) => ({ ...t, updated: false, highlight: undefined }))
      if (cleared.some((t) => t.id === r.id)) return cleared
      const old = r.action === 'update' ? cleared.find((t) => t.id === r.replaces) : undefined
      if (old) return cleared.map((t) => (t === old ? { ...t, id: r.id, title: rs.title, updated: true, srcIdx } : t))
      if (cleared.length === 0) setRailC(true) // the workspace takes the room the session list had
      return [...cleared, { id: r.id, kind: rs.kind, title: rs.title, srcIdx, view: 'table' }]
    })
    setActive(r.id)
  }

  const send = async (q: string) => {
    if (busy) return
    setBusy(true)
    let id = sid
    try {
      if (!id) { id = (await api.newSession()).id; setSid(id) }
      const idx = turns.length
      setTurns((t) => [...t, { idx, question: q, progress: [] }])
      await ask(id, q, (ev) => {
        if (ev.type === 'progress') {
          setTurns((t) => t.map((x) => (x.idx === idx ? { ...x, progress: [...(x.progress ?? []), { node: ev.label, detail: ev.detail }] } : x)))
        } else if (ev.type === 'answer') {
          setTurns((t) => t.map((x) => (x.idx === idx ? { ...x, answer: ev.answer } : x)))
          setTitle(ev.title)
          const text = ev.answer.paragraphs.join(' ')
          ev.answer.results.forEach((r) => openResult(r, idx, text))
        } else {
          setTurns((t) => t.map((x) => (x.idx === idx ? { ...x, error: ev.message } : x)))
        }
      })
    } catch (e) {
      setToast(`Couldn't send: ${(e as Error).message.slice(0, 120)}`)
    } finally {
      setBusy(false)
      refreshSessions()
    }
  }

  // The analyst's yes or no on web values; the paused turn's answer is replaced by the final one.
  const decide = async (accept: string[]) => {
    if (busy || !sid) return
    const idx = turns[turns.length - 1].idx
    setBusy(true)
    setTurns((t) => t.map((x) => (x.idx === idx && x.answer ? { ...x, answer: { ...x.answer, pending: [] } } : x)))
    try {
      await resume(sid, accept, (ev) => {
        if (ev.type === 'answer') {
          setTurns((t) => t.map((x) => (x.idx === idx ? { ...x, answer: ev.answer } : x)))
          ev.answer.results.filter((r) => r.action === 'update').forEach((r) => openResult(r, idx, ''))
        } else if (ev.type === 'error') setToast(ev.message.slice(0, 160))
      })
    } catch (e) {
      setToast(`Couldn't apply your choice: ${(e as Error).message.slice(0, 120)}`)
    } finally {
      setBusy(false)
    }
  }

  const loadSession = async (id: string) => {
    if (busy) return
    const s = await api.session(id)
    setSid(id); setTitle(s.title); setTurns(s.turns)
    const ui = s.ui ?? {}
    setTabs(ui.tabs ?? []); setActive(ui.active ?? null); setRankStates(ui.rankStates ?? {}); setLive({})
    if (ui.chatW) setChatW(ui.chatW)
    for (const t of (ui.tabs ?? []) as Tab[]) fetchResult(t.id).catch(() => {})
    // Rankings re-weighted earlier come back with their saved weights.
    for (const [tid, st] of Object.entries((ui.rankStates ?? {}) as Record<string, RankingState>)) rescore(tid, st)
  }

  const newChat = () => {
    if (busy) return
    setSid(null); setTitle('New chat'); setTurns([]); setTabs([]); setActive(null); setLive({}); setRankStates({}); setRailC(false)
  }

  const rescoreTimer = useRef<Record<string, ReturnType<typeof setTimeout>>>({})
  const rescore = (id: string, s: RankingState) => {
    clearTimeout(rescoreTimer.current[id])
    rescoreTimer.current[id] = setTimeout(async () => {
      try {
        const out = await api.rescore(id, { weights: s.weights, exclude: s.exclude, include_overrides: s.includeOverrides })
        setLive((l) => ({ ...l, [id]: out.data }))
      } catch (e) { setToast((e as Error).message.slice(0, 120)) }
    }, 120)
  }

  const hasWs = tabs.length > 0
  const dragDiv = useRef(false)

  return (
    <div className="app">
      <Rail sessions={sessions} current={sid} collapsed={railC} width={railW} onCollapse={setRailC} onWidth={setRailW}
        onPick={loadSession} onNew={newChat} />
      <main ref={mainRef} className={`main ${hasWs ? 'ws' : ''}`}>
        <section className="chat" aria-label="Chat" style={hasWs ? { width: `${chatW}%` } : undefined}>
          <Chat title={title} turns={turns} busy={busy} theme={theme} modelProblem={modelProblem} flashIdx={flashIdx}
            onTheme={() => setTheme(theme === 'dark' ? 'light' : 'dark')} onAsk={send}
            onOpen={(r, idx) => openResult(r, idx, turns.find((t) => t.idx === idx)?.answer?.paragraphs.join(' '))}
            onDecide={decide} />
        </section>
        {hasWs && (
          <>
            <button className="div" role="separator" aria-orientation="vertical" aria-label="Resize chat and workspace"
              aria-valuemin={25} aria-valuemax={70} aria-valuenow={chatW}
              onPointerDown={(e) => { dragDiv.current = true; (e.target as HTMLElement).setPointerCapture(e.pointerId) }}
              onPointerMove={(e) => {
                if (!dragDiv.current || !mainRef.current) return
                const r = mainRef.current.getBoundingClientRect()
                setChatW(Math.round(Math.min(70, Math.max(25, ((e.clientX - r.left) / r.width) * 100))))
              }}
              onPointerUp={() => { dragDiv.current = false }}
              onKeyDown={(e) => {
                if (e.key === 'ArrowLeft') setChatW((w) => Math.max(25, w - 3))
                if (e.key === 'ArrowRight') setChatW((w) => Math.min(70, w + 3))
              }} />
            <Workspace tabs={tabs} active={active} results={results} live={live} rankStates={rankStates}
              onActivate={(id) => { setTabs((ts) => ts.map((t) => ({ ...t, updated: false }))); setActive(id) }}
              onClose={(id) => {
                const i = tabs.findIndex((t) => t.id === id)
                const rest = tabs.filter((t) => t.id !== id)
                setTabs(rest)
                if (active === id) setActive(rest[Math.max(0, i - 1)]?.id ?? null)
              }}
              onPin={(id) => {
                const t = tabs.find((x) => x.id === id)
                setTabs((ts) => ts.map((x) => (x.id === id ? { ...x, pinned: !x.pinned } : x)))
                setToast(t?.pinned ? 'Unpinned' : 'Pinned. It stays on the left and reopens with this session.')
              }}
              onView={(id, v) => setTabs((ts) => ts.map((t) => (t.id === id ? { ...t, view: v } : t)))}
              onShowQuestion={(idx) => { setFlashIdx(null); setTimeout(() => setFlashIdx(idx), 0) }}
              onRank={(id, s) => { setRankStates((r) => ({ ...r, [id]: s })); rescore(id, s) }} />
          </>
        )}
      </main>
      <Tip />
      {toast && <div className="toast" role="status">{toast}</div>}
    </div>
  )
}
