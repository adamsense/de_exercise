import type { Answer, ResultRef } from '../types'
import { esc, fmtMetric, safeParagraph } from '../format'

const LEGEND = (
  <div className="klg">
    <span className="k-off"><span className="dot" />Official data</span>
    <span className="k-der"><span className="dot" />Derived or proxy</span>
    <span className="k-web"><span className="dot" />Web, unverified</span>
    <span>Colour set in code from each value's source type, not by the AI</span>
  </div>
)

interface Props {
  answer: Answer
  isLast: boolean
  onOpen: (r: ResultRef) => void
  onAsk: (q: string) => void
  onDecide?: (accept: string[]) => void
}

export function AnswerView({ answer: a, isLast, onOpen, onAsk, onDecide }: Props) {
  const review = a.review?.status
  return (
    <div className="m a">
      {a.scope && <p className="scope">{a.scope}</p>}
      {a.paragraphs.map((p, i) => (
        <p key={i} dangerouslySetInnerHTML={{ __html: safeParagraph(p, a.notes) }} />
      ))}
      {(a.chips.length > 0 || (review && review !== 'skipped')) && (
        <div className="chips" aria-label="Sources">
          {a.chips.map((c, i) =>
            c.url ? (
              <a key={i} className={`chip ${c.kind || ''}`} href={c.url} target="_blank" rel="noreferrer">{c.label}</a>
            ) : (
              <span key={i} className={`chip ${c.kind || ''}`}>{c.label}</span>
            ),
          )}
          {review === 'passed' && <span className="chip ok" data-tip="Reviewer|Every number was found in a tool result, and a second model checked the answer against the question.">✓ Reviewer checked</span>}
          {review === 'flagged' && <span className="chip flag" data-tip={`Reviewer flagged|${(a.review.problems || []).join(' · ')}`}>Reviewer flagged</span>}
          {review === 'numbers_only' && <span className="chip" data-tip="Reviewer|Every number was found in a tool result, but the second model check couldn't run.">Numbers checked only</span>}
          {review === 'failed' && <span className="chip flag" data-tip={`No answer|${(a.review.problems || []).join(' · ')}`}>Not reviewed: no answer</span>}
        </div>
      )}
      {a.notes.length > 0 && (
        <div className="lim">
          <h4>Assumptions and limits</h4>
          <ol>
            {a.notes.map((n, i) => (
              <li key={i} className={n.kind ? `k-${n.kind}` : ''}>
                {n.kind && <span className="dot" style={{ margin: '0 6px 0 0' }} />}
                {n.text}
              </li>
            ))}
          </ol>
          {a.notes.some((n) => n.kind) && LEGEND}
        </div>
      )}
      {a.errors && a.errors.length > 0 && <p className="err">Couldn't complete: {a.errors.join('; ')}</p>}
      {a.trace.length > 0 && (
        <details>
          <summary>How I got this</summary>
          <ol>
            {a.trace.map((t, i) => (
              <li key={i} className="step"><b>{t.node}:</b> {t.detail}</li>
            ))}
          </ol>
          {a.reasoning && (
            <ol style={{ listStyle: 'none', paddingLeft: 0 }}>
              {Object.entries(a.reasoning).map(([k, v]) => v && (
                <li key={k}><b>{k.replace('_', ' ')}:</b> <span dangerouslySetInnerHTML={{ __html: esc(v) }} /></li>
              ))}
            </ol>
          )}
        </details>
      )}
      {a.results.length > 0 && (
        <div className="opens">
          {a.results.map((r) => (
            <button key={r.id + r.action} onClick={() => onOpen(r)}>▸ {r.title}{r.action === 'update' ? ' (updated)' : ''}</button>
          ))}
        </div>
      )}
      {a.pending && a.pending.length > 0 && (
        <div className="hitl" role="group" aria-label="Web value waiting for your decision">
          <h4><span className="dot k-web" /> A web value could replace official data</h4>
          {a.pending.map((p) => (
            <div key={p.id} className="prop">
              <b>{p.iata} · {p.label}: {fmtMetric(p.value, p.unit)}</b>
              <q>{p.quote}</q>
              <a href={p.source_url} target="_blank" rel="noreferrer noopener">{p.publisher}, {p.published}</a>
            </div>
          ))}
          <p>Unverified. If you use it, it is marked red in the workspace and the official figure stays one click away.</p>
          <div className="row">
            <button className="btn primary" disabled={!isLast} onClick={() => onDecide?.(a.pending!.map((p) => p.id))}>Use it anyway</button>
            <button className="btn" disabled={!isLast} onClick={() => onDecide?.([])}>Keep official data</button>
          </div>
        </div>
      )}
      {isLast && !a.pending?.length && a.follow_ups.length > 0 && (
        <div className="next">
          <span>Try a follow-up</span>
          {a.follow_ups.map((q) => <button key={q} onClick={() => onAsk(q)}>{q}</button>)}
        </div>
      )}
    </div>
  )
}
