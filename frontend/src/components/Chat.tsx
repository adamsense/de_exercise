import { useEffect, useRef, useState } from 'react'
import type { ResultRef, Turn } from '../types'
import { AnswerView } from './AnswerView'
import { IMic, IMoon, ISend, ISun } from '../icons'

const STARTERS: [string, string][] = [
  ['Which airports in New England are strong candidates for terminal expansion?', 'Ranking and map'],
  ['Compare LA and Santa Ana airport congestion levels.', 'Side-by-side comparison'],
  ['What is the percentage of long haul flights out of Anchorage airport?', 'Quick lookup'],
  ['What is the unmet flight demand in SFO airport and why?', 'Explanation with sources'],
]

interface Props {
  title: string
  turns: Turn[]
  busy: boolean
  theme: 'light' | 'dark'
  modelProblem: string | null
  flashIdx: number | null
  onTheme: () => void
  onAsk: (q: string) => void
  onOpen: (r: ResultRef, srcIdx: number) => void
  onDecide: (accept: string[]) => void
}

// Browser speech-to-text (Chrome, Edge, Safari). It only fills the box; the analyst still sends.
type SR = { start(): void; stop(): void; lang: string; interimResults: boolean; onresult: (e: any) => void; onend: () => void; onerror: () => void } // eslint-disable-line @typescript-eslint/no-explicit-any
const SpeechRec = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition // eslint-disable-line @typescript-eslint/no-explicit-any

export function Chat({ title, turns, busy, theme, modelProblem, flashIdx, onTheme, onAsk, onOpen, onDecide }: Props) {
  const [q, setQ] = useState('')
  const [listening, setListening] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const ta = useRef<HTMLTextAreaElement>(null)
  const rec = useRef<SR | null>(null)

  useEffect(() => { box.current?.scrollTo({ top: box.current.scrollHeight }) }, [turns])
  useEffect(() => {
    if (flashIdx == null) return
    const el = box.current?.querySelector(`[data-mi="${flashIdx}"]`)
    if (!el) return
    el.scrollIntoView({ block: 'center', behavior: 'smooth' })
    el.classList.remove('flash'); void (el as HTMLElement).offsetWidth; el.classList.add('flash')
  }, [flashIdx])

  const send = (text = q) => {
    if (!text.trim() || busy) return
    onAsk(text.trim()); setQ('')
    if (ta.current) ta.current.style.height = 'auto'
  }
  const mic = () => {
    if (!SpeechRec) return
    if (listening) { rec.current?.stop(); return }
    const r: SR = new SpeechRec()
    r.lang = 'en-US'; r.interimResults = true
    r.onresult = (e) => setQ(Array.from(e.results as ArrayLike<any>).map((x: any) => x[0].transcript).join('')) // eslint-disable-line @typescript-eslint/no-explicit-any
    r.onend = () => { setListening(false); ta.current?.focus() }
    r.onerror = () => setListening(false)
    rec.current = r; r.start(); setListening(true)
  }

  return (
    <>
      <div className="ctop">
        <h1>{title}</h1>
        {modelProblem && <span className="warn" data-tip={`Setup|${modelProblem} Fix .env and restart make dev.`}>Model not set up</span>}
        <button className="ib" onClick={onTheme} aria-label={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}>
          {theme === 'dark' ? <ISun /> : <IMoon />}
        </button>
      </div>
      <div className="msgs" ref={box}>
        {turns.length === 0 ? (
          <div className="col empty">
            <h2>Which airports are worth modernizing?</h2>
            <p>Ask in plain words. I rank and compare US airports on demand growth, capacity pressure, revenue quality and feasibility, and show the numbers and sources behind every answer.</p>
            <div className="starters">
              {STARTERS.map(([s, h]) => (
                <button key={s} onClick={() => send(s)}>{s}<small>{h}</small></button>
              ))}
            </div>
          </div>
        ) : (
          <div className="col">
            {turns.map((t, i) => (
              <div key={t.idx}>
                <div className="m u" data-mi={t.idx}><div>{t.question}</div></div>
                {t.answer ? (
                  <AnswerView answer={t.answer} isLast={i === turns.length - 1 && !busy}
                    onOpen={(r) => onOpen(r, t.idx)} onAsk={send} onDecide={onDecide} />
                ) : t.error ? (
                  <div className="m err">{t.error}</div>
                ) : (
                  <div className="m"><ul className="think">
                    {(t.progress?.length ? t.progress : [{ node: 'Starting', detail: '' }]).map((p, j) => (
                      <li key={j}>{p.node}{p.detail ? `: ${p.detail}` : '…'}</li>
                    ))}
                  </ul></div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
      <div className="comp">
        <div className="col">
          <form className="box" onSubmit={(e) => { e.preventDefault(); send() }}>
            <label htmlFor="q" style={{ position: 'absolute', left: -9999 }}>Ask the agent</label>
            <textarea id="q" ref={ta} rows={1} value={q} placeholder={listening ? 'Listening…' : 'Ask about US airports…'}
              onChange={(e) => { setQ(e.target.value); e.target.style.height = 'auto'; e.target.style.height = e.target.scrollHeight + 'px' }}
              onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() } }} />
            {SpeechRec && (
              <button type="button" className={`ib mic ${listening ? 'on' : ''}`} onClick={mic}
                aria-label={listening ? 'Stop listening' : 'Speak your question'} aria-pressed={listening}><IMic /></button>
            )}
            <button type="submit" className="ib send" aria-label="Send" disabled={busy || !q.trim()}><ISend /></button>
          </form>
          <div className="hint">Scores are computed in code from public data. The agent explains them; it doesn't invent them.</div>
        </div>
      </div>
    </>
  )
}
