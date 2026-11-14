import { useEffect, useState } from 'react'
import { API_BASE as SERVER_BASE } from '../src/api.js'

// 결재 화면 위쪽: 검사한 이미지 + 지적 위치를 번호 박스로 표시
// bbox 는 [ymin, xmin, ymax, xmax], 이미지 크기 대비 0~1000 비율 (③ 탐지 프롬프트와 같은 형식)
// 박스 번호 = 아래 세부 검토 결과의 번호. active 인 항목의 박스만 진하게.
const pct = (v) => `${Math.min(1000, Math.max(0, v)) / 10}%`

export default function UploadPreview({ documentId, findings, active, onSelect }) {
  const [pages, setPages] = useState(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let cancelled = false
    setPages(null)
    setFailed(false)
    fetch(`${SERVER_BASE}/api/uploads/${encodeURIComponent(documentId)}`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((data) => { if (!cancelled) setPages(data.pages ?? []) })
      .catch(() => { if (!cancelled) setFailed(true) })
    return () => { cancelled = true }
  }, [documentId])

  if (failed) {
    return <p className="preview-missing">검사한 이미지를 불러오지 못했습니다 (서버에 원본이 없을 수 있습니다).</p>
  }
  if (!pages) return <div className="preview-skeleton" aria-busy="true" />

  return (
    <div className="preview-pages">
      {pages.map(({ page, width, height }) => {
        const ratio = width && height ? width / height : 1
        // 이 쪽에 있는 박스들: [항목 번호, 위험도, bbox]
        const boxes = findings.flatMap((f, i) =>
          (f.locations ?? [])
            .filter((loc) => loc.page === page && Array.isArray(loc.bbox) && loc.bbox.length === 4)
            .map((loc) => ({ n: i, risk: f.risk_level, bbox: loc.bbox })),
        )
        return (
          <figure key={page} className="preview-page">
            <div
              className="preview-frame"
              style={{ aspectRatio: `${width || 1} / ${height || 1}`, width: `min(100%, calc(var(--preview-h, min(68vh, 620px)) * ${ratio}))` }}
            >
              <img
                src={`${SERVER_BASE}/api/uploads/${encodeURIComponent(documentId)}/pages/${page}`}
                alt={`검사한 이미지 ${page + 1}쪽`}
              />
              {boxes.map(({ n, risk, bbox: [y0, x0, y1, x1] }, k) => (
                <button
                  type="button"
                  key={`${n}-${k}`}
                  className={`preview-box risk-${risk}${active === n ? ' is-active' : ''}${active != null && active !== n ? ' is-dim' : ''}`}
                  style={{ top: pct(y0), left: pct(x0), height: pct(y1 - y0), width: pct(x1 - x0) }}
                  onClick={() => onSelect(n)}
                  aria-label={`${n + 1}번 검토 항목 위치`}
                >
                  <span className="preview-box-num">{n + 1}</span>
                </button>
              ))}
            </div>
            {pages.length > 1 && <figcaption>{page + 1}쪽</figcaption>}
          </figure>
        )
      })}
    </div>
  )
}
