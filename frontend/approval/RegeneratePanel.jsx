import { useEffect, useState } from 'react'
import { API_BASE } from '../src/api.js'

// ⑦ 수정 제안을 반영해 GPT 이미지 모델로 새 이미지를 만들고, 원본과 나란히 보여 준다.
// 만든 이미지는 '이 이미지로 다시 검사'로 첫 화면에 넘겨 같은 분석을 다시 돌린다.
export default function RegeneratePanel({ approvalId, documentId, findings }) {
  const fixes = (findings ?? []).filter((f) => f.suggestion?.trim())
  const [items, setItems] = useState([])        // 만든 이미지들 (최신이 앞)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [startedAt, setStartedAt] = useState(0)
  const [, setTick] = useState(0)

  const base = `${API_BASE}/api/approvals/${encodeURIComponent(approvalId)}/regenerations`

  useEffect(() => {
    let cancelled = false
    fetch(base)
      .then((r) => (r.ok ? r.json() : []))
      .then((list) => { if (!cancelled) setItems(Array.isArray(list) ? list : []) })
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
      if (!r.ok) throw new Error(typeof body.detail === 'string' ? body.detail : `이미지 생성 실패 (${r.status})`)
      setItems((prev) => [body, ...prev])
    } catch (e) {
      setError(e instanceof TypeError ? '서버에 연결하지 못했습니다. 잠시 뒤 다시 시도해 주세요.' : e.message)
    } finally {
      setBusy(false)
    }
  }

  if (!fixes.length) return null
  const latest = items[0]
  const elapsed = busy ? Math.floor((Date.now() - startedAt) / 1000) : 0

  return (
    <section className="approval-panel regen">
      <div className="regen-head">
        <div>
          <p className="approval-eyebrow">수정안 이미지</p>
          <h2>수정 제안대로 다시 만들기</h2>
          <p className="approval-meta">
            위 수정 제안 {fixes.length}개를 GPT 이미지 모델에 넘겨 원본을 고칩니다. 최대 2분 정도 걸립니다.
          </p>
        </div>
        <button type="button" className="regen-button" onClick={create} disabled={busy}>
          {busy ? `만드는 중 · ${elapsed}초` : latest ? '한 번 더 만들기' : '이미지 다시 만들기'}
        </button>
      </div>

      {error && <p className="approval-warning">{error}</p>}

      {latest && (
        <>
          <div className="regen-compare">
            <figure>
              <img src={`${API_BASE}/api/uploads/${encodeURIComponent(documentId)}/pages/0`} alt="원본 이미지" />
              <figcaption>원본</figcaption>
            </figure>
            <figure>
              <img src={`${API_BASE}${latest.url}`} alt="수정안 이미지" />
              <figcaption>수정안{items.length > 1 ? ` ${items.length}번째` : ''}</figcaption>
            </figure>
          </div>
          <div className="regen-actions">
            <a className="regen-button" href={`/?reanalyze=${encodeURIComponent(latest.url)}`}>이 이미지로 다시 검사</a>
            <a className="regen-link" href={`${API_BASE}${latest.url}`} download={`sos-수정안-${latest.file}`}>내려받기</a>
          </div>
          <p className="approval-meta">AI가 만든 수정안도 다시 검사해야 합니다. 새 문제가 생겼을 수 있습니다.</p>
        </>
      )}
    </section>
  )
}
