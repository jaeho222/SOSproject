import { useEffect, useState } from 'react'
import { API_BASE } from '../src/api.js'

// ⑦ 수정 제안을 반영해 새 이미지를 만들고, 원본과 나란히 보여 준다.
// 만든 이미지는 '이 이미지로 다시 검사'로 첫 화면에 넘겨 같은 분석을 다시 돌린다.
export default function RegeneratePanel({ approvalId, documentId, findings }) {
  const fixes = (findings ?? []).filter((f) => f.suggestion?.trim())
  const [items, setItems] = useState([])        // 만든 이미지들 (오래된 것부터)
  const [pick, setPick] = useState(-1)          // 보고 있는 번호 (-1 = 최신)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [startedAt, setStartedAt] = useState(0)
  const [, setTick] = useState(0)

  const base = `${API_BASE}/api/approvals/${encodeURIComponent(approvalId)}/regenerations`

  useEffect(() => {
    let cancelled = false
    fetch(base)
      .then((r) => (r.ok ? r.json() : []))
      .then((list) => { if (!cancelled && Array.isArray(list)) setItems([...list].reverse()) })   // 서버는 최신이 앞
      .catch(() => {})
    return () => { cancelled = true }
  }, [base])

  // 만드는 동안 경과 시간을 1초마다 갱신
  useEffect(() => {
    if (!busy) return undefined
    const id = setInterval(() => setTick((n) => n + 1), 1000)
    return () => clearInterval(id)
  }, [busy])

  const create = async () => {
    if (busy) return
    setBusy(true)
    setError('')
    setStartedAt(Date.now())
    try {
      const r = await fetch(base, { method: 'POST' })
      const body = await r.json().catch(() => ({}))
      if (!r.ok) throw new Error(typeof body.detail === 'string' ? body.detail : `이미지를 만들지 못했습니다 (${r.status})`)
      setItems((prev) => [...prev, body])
      setPick(-1)
    } catch (e) {
      setError(e instanceof TypeError ? '서버에 연결하지 못했습니다. 잠시 뒤 다시 시도해 주세요.' : e.message)
    } finally {
      setBusy(false)
    }
  }

  if (!fixes.length) return null
  const shownIndex = pick < 0 ? items.length - 1 : pick
  const shown = items[shownIndex]
  const elapsed = busy ? Math.floor((Date.now() - startedAt) / 1000) : 0
  const original = `${API_BASE}/api/uploads/${encodeURIComponent(documentId)}/pages/0`

  // 아직 하나도 안 만들었을 때: 제목 + 한 줄 + 버튼 하나
  if (!shown && !busy) {
    return (
      <section className="approval-panel regen">
        <div className="regen-intro">
          <div>
            <h2>수정안 만들기</h2>
            <p className="approval-meta">수정 제안 {fixes.length}개를 반영해 이미지를 새로 만듭니다.</p>
          </div>
          <button type="button" className="regen-button" onClick={create}>만들기</button>
        </div>
        {error && <p className="approval-warning">{error}</p>}
      </section>
    )
  }

  return (
    <section className="approval-panel regen">
      <div className="regen-top">
        <h2>수정안</h2>
        {items.length > 1 && (
          <div className="regen-picker" role="tablist" aria-label="만든 수정안">
            {items.map((it, i) => (
              <button
                type="button"
                key={it.file}
                role="tab"
                aria-selected={i === shownIndex}
                className={i === shownIndex ? 'is-on' : ''}
                onClick={() => setPick(i)}
                disabled={busy}
              >
                {i + 1}
              </button>
            ))}
          </div>
        )}
      </div>

      <div className="regen-compare">
        <figure>
          <img src={original} alt="원본 이미지" />
          <figcaption>원본</figcaption>
        </figure>
        <figure>
          {busy ? (
            <div className="regen-skeleton" aria-busy="true" />
          ) : (
            <img key={shown.file} src={`${API_BASE}${shown.url}`} alt="수정안 이미지" />
          )}
          <figcaption>{busy ? `만드는 중 · ${elapsed}초` : '수정안'}</figcaption>
        </figure>
      </div>

      {error && <p className="approval-warning">{error}</p>}

      {shown && (
        <div className="regen-next">
          <a className="regen-button" href={`/?reanalyze=${encodeURIComponent(shown.url)}`}>이 이미지로 다시 검사</a>
          <p>수정안에도 새 문제가 생겼을 수 있어 다시 검사가 필요합니다.</p>
        </div>
      )}
      <div className="regen-links">
        <button type="button" onClick={create} disabled={busy}>{busy ? '만드는 중…' : '다시 만들기'}</button>
        {shown && (
          <>
            <span aria-hidden="true">·</span>
            <a href={`${API_BASE}${shown.url}`} download={`sos-수정안-${shown.file}`}>내려받기</a>
          </>
        )}
      </div>
    </section>
  )
}
