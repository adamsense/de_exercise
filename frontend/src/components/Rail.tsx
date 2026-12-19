import { useRef } from 'react'
import type { SessionSummary } from '../types'
import { IPlus, IRail } from '../icons'

interface Props {
  sessions: SessionSummary[]
  current: string | null
  collapsed: boolean
  width: number
  onCollapse: (c: boolean) => void
  onWidth: (w: number) => void
  onPick: (id: string) => void
  onNew: () => void
}

const when = (iso: string) => {
  const d = new Date(iso), now = new Date()
  const days = Math.floor((now.getTime() - d.getTime()) / 864e5)
  return days < 1 && d.getDate() === now.getDate() ? 'Today' : days < 2 ? 'Yesterday' : d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

export function Rail({ sessions, current, collapsed, width, onCollapse, onWidth, onPick, onNew }: Props) {
  const ref = useRef<HTMLElement>(null)
  const drag = useRef(false)
  // Drag to resize; below 140px it snaps to the icon strip; double-click folds or unfolds.
  const move = (e: React.PointerEvent) => {
    if (!drag.current || !ref.current) return
    const x = e.clientX - ref.current.getBoundingClientRect().left
    if (x < 140) onCollapse(true)
    else { onCollapse(false); onWidth(Math.round(Math.min(400, Math.max(180, x)))) }
  }
  return (
    <>
      <nav ref={ref} className={`rail ${collapsed ? 'c' : ''}`} style={{ width }} aria-label="Sessions">
        <div className="rhead">
          <button className="ib" aria-label={collapsed ? 'Expand session list' : 'Collapse session list'}
            aria-expanded={!collapsed} onClick={() => onCollapse(!collapsed)}><IRail /></button>
          <div className="brand">Airport investment agent<small>Analyst workspace</small></div>
        </div>
        <button className="newb" onClick={onNew} title="New chat"><IPlus /><span>New chat</span></button>
        <div className="rlab">Recent</div>
        <ul className="slist">
          {sessions.map((s) => (
            <li key={s.id}>
              <button aria-current={s.id === current} title={s.title} onClick={() => onPick(s.id)}>
                <span className="ico">{s.title.slice(0, 2).toUpperCase()}</span>
                <span className="t">{s.title}<span className="d">{when(s.updated_at)}</span></span>
              </button>
            </li>
          ))}
        </ul>
        <div className="rfoot">Local, single user. Public FAA and BTS data.</div>
      </nav>
      <button className="rdiv" role="separator" aria-orientation="vertical"
        aria-label="Resize session list. Double-click to fold or unfold" aria-valuenow={collapsed ? 60 : width}
        onPointerDown={(e) => { drag.current = true; (e.target as HTMLElement).setPointerCapture(e.pointerId) }}
        onPointerMove={move} onPointerUp={() => { drag.current = false }}
        onDoubleClick={() => onCollapse(!collapsed)}
        onKeyDown={(e) => {
          if (e.key === 'Enter') onCollapse(!collapsed)
          if (e.key === 'ArrowRight') { if (collapsed) onCollapse(false); else onWidth(Math.min(400, width + 16)) }
          if (e.key === 'ArrowLeft' && !collapsed) { if (width - 16 < 140) onCollapse(true); else onWidth(width - 16) }
        }} />
    </>
  )
}
