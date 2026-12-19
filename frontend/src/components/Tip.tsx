import { useEffect, useState } from 'react'

/** One tooltip for the whole app: any element with data-tip="Kind|text" gets it on hover or focus. */
export function Tip() {
  const [tip, setTip] = useState<{ k: string; x: string; top: number; left: number } | null>(null)
  useEffect(() => {
    const show = (e: Event) => {
      const el = (e.target as HTMLElement)?.closest?.('[data-tip]') as HTMLElement | null
      if (!el) return
      const [k, ...rest] = (el.dataset.tip || '').split('|')
      const r = el.getBoundingClientRect()
      const top = r.bottom + 120 > innerHeight ? r.top - 90 : r.bottom + 6
      setTip({ k, x: rest.join('|'), top, left: Math.max(8, Math.min(innerWidth - 330, r.left)) })
    }
    const hide = (e: Event) => {
      if ((e.target as HTMLElement)?.closest?.('[data-tip]')) setTip(null)
    }
    const clear = () => setTip(null)
    document.addEventListener('mouseover', show)
    document.addEventListener('focusin', show)
    document.addEventListener('mouseout', hide)
    document.addEventListener('focusout', clear)
    document.addEventListener('scroll', clear, true)
    return () => {
      document.removeEventListener('mouseover', show)
      document.removeEventListener('focusin', show)
      document.removeEventListener('mouseout', hide)
      document.removeEventListener('focusout', clear)
      document.removeEventListener('scroll', clear, true)
    }
  }, [])
  if (!tip) return null
  return (
    <div className="tip" role="tooltip" style={{ top: tip.top, left: tip.left }}>
      {tip.k && <b>{tip.k}</b>}
      {tip.x}
    </div>
  )
}
