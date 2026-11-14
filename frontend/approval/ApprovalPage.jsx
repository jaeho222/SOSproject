
import { useState } from 'react'
import UploadPreview from './UploadPreview.jsx'
import RegeneratePanel from './RegeneratePanel.jsx'
import './approval.css'

// ⑤ Verdict와 ⑥ approvals 테이블을 결합한 테스트 데이터
const sampleApproval = {
  id: 'test-approval-001',
  status: 'pending',
  verdict_snapshot: {
    upload_id: 'test-upload-001',
    overall: '위험 후보',
    approver_summary: '광고 문구에서 차별적 표현이 발견되어 검토가 필요합니다.',
    model: 'test-model',
    effort: 'test',
    refused: false,
    findings: [
      {
        id: 'finding-001',
        status: '위험 후보',
        risk_level: 'high',
        confidence: 'medium',
        title: '차별적 표현 사용',
        problem: '특정 연령대를 배제하는 표현이 포함되어 있습니다.',
        explanation: '해당 광고 문구가 특정 연령층에 대한 부정적인 인식을 유발할 가능성이 있습니다.',
        evidence: [
          {
            id: 'source-001',
            title: '테스트용 검토 근거',
            source: '테스트 데이터',
          },
        ],
        locations: [
          {
            candidate_id: 'candidate-001',
            page: 0,
            bbox: [100, 200, 300, 700],
          },
        ],
        suggestion: '연령과 무관한 중립적인 표현으로 수정하세요.',
        notes: [],
      },
    ],
  },
}

const statusLabels = {
  pending: '결재 대기',
  approved: '승인 완료',
  rejected: '반려',
  revision_requested: '수정 요청',
}

const actionLabels = {
  approved: '승인',
  rejected: '반려',
  revision_requested: '수정 요청',
}

const riskLabels = {
  high: '높음',
  medium: '보통',
  low: '낮음',
}

export default function ApprovalPage({
  approval = sampleApproval,
  onDecision,
}) {
  const [comment, setComment] = useState('')
  const [message, setMessage] = useState('')
  const [processing, setProcessing] = useState(false)
  const [active, setActive] = useState(null)   // 이미지 박스 ↔ 세부 항목 강조
  const [opened, setOpened] = useState(() => new Set())   // '자세히'를 펼친 항목 번호

  const toggleOpen = (n) => setOpened((prev) => {
    const next = new Set(prev)
    if (next.has(n)) next.delete(n)
    else next.add(n)
    return next
  })

  // 이미지의 박스를 누르면 그 항목으로 부드럽게 내려간다
  const selectFinding = (n) => {
    setActive(n)
    document.getElementById(`finding-${n}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }

  const verdict = approval.verdict_snapshot
  const findings = verdict.findings ?? []
  const isPending = approval.status === 'pending'

  // 판정별 개수 (예: 위험 후보 1 · 추가 검토 필요 2)
  const counts = findings.reduce((m, f) => ({ ...m, [f.status]: (m[f.status] ?? 0) + 1 }), {})

  const handleDecision = async (action) => {
    if (!isPending || processing) return

    if (
      action !== 'approved' &&
      !comment.trim()
    ) {
      setMessage('반려 또는 수정 요청 시 사유를 입력해 주세요.')
      return
    }

    // API 연결 전에는 실제 DB 상태를 변경하지 않음
    if (!onDecision) {
      setMessage(
        `${actionLabels[action]} 요청 준비 완료! 백엔드 API 연결 후 실제 처리됩니다.`
      )
      return
    }

    setProcessing(true)
    setMessage('')

    try {
      await onDecision({
        approvalId: approval.id,
        action,
        comment: comment.trim(),
      })
      setMessage(`${actionLabels[action]} 처리가 완료되었습니다.`)
    } catch (error) {
      setMessage(error.message || '결재 처리에 실패했습니다.')
    } finally {
      setProcessing(false)
    }
  }

  return (
    <main className="approval-page has-dock">
      <a className="approval-home" href="/">
        <svg viewBox="0 0 16 16" aria-hidden="true" fill="none">
          <path d="M10 3 5 8l5 5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        처음으로
      </a>
      <a className="approval-logo" href="/" aria-label="SOS 첫 화면으로">
        <img src="/logo.png" alt="SOS" />
      </a>
      <div className="approval-container is-wide">
        <div className="approval-heading">
          <div>
            <h1>콘텐츠 검토 및 결재</h1>
            <p>AI 분석 결과를 확인하고 최종 결재를 진행하세요.</p>
          </div>
          <span className={`approval-status ${approval.status}`}>
            {statusLabels[approval.status] ?? approval.status}
          </span>
        </div>

        {/* 데스크톱: 왼쪽 이미지는 고정, 오른쪽 판결·항목만 스크롤 */}
        <div className="approval-layout">
          <aside className="approval-side">
            <section className="approval-panel approval-preview">
              <p className="approval-eyebrow">검토한 이미지</p>
              <UploadPreview
                documentId={verdict.upload_id}
                findings={findings}
                active={active}
                onSelect={selectFinding}
              />
              {findings.length > 0 && (
                <p className="approval-meta">번호 박스를 누르면 해당 항목으로 이동합니다.</p>
              )}
            </section>
          </aside>

          <div className="approval-main">
            <section className="approval-panel">
              <p className="approval-eyebrow">AI 판결</p>
              <h2 className="approval-overall">{verdict.overall}</h2>
              {findings.length > 0 && (
                <div className="approval-counts">
                  {Object.entries(counts).map(([status, n]) => (
                    <span key={status} className={`approval-count is-${verdictKey(status)}`}>{status} {n}</span>
                  ))}
                </div>
              )}
              <p className="approval-summary">{verdict.approver_summary}</p>

              {verdict.refused && (
                <p className="approval-warning">
                  AI 분석이 거부되었습니다. 판결 결과를 별도로 확인해 주세요.
                </p>
              )}
            </section>

            <section className="approval-findings">
              <h2>세부 검토 결과</h2>

              {findings.length === 0 ? (
                <div className="approval-panel">
                  검토 항목이 없습니다. 전체 판결 요약을 확인해 주세요.
                </div>
              ) : (
                findings.map((finding, index) => (
                  <FindingCard
                    key={finding.id ?? index}
                    finding={finding}
                    index={index}
                    active={active === index}
                    open={opened.has(index)}
                    onToggle={() => toggleOpen(index)}
                    onHover={(on) => setActive(on ? index : null)}
                  />
                ))
              )}
            </section>

            {approval.id && verdict.upload_id && (
              <RegeneratePanel approvalId={approval.id} documentId={verdict.upload_id} findings={findings} />
            )}
          </div>
        </div>
      </div>

      {/* 최종 결재: 어디까지 내렸든 바로 누를 수 있게 화면 아래 고정 */}
      <section className="approval-dock" aria-label="최종 결재">
        <div className="approval-dock-inner">
          {isPending ? (
            <>
              <label className="approval-sr" htmlFor="approval-comment">결재 의견</label>
              <textarea
                id="approval-comment"
                value={comment}
                onChange={(event) => setComment(event.target.value)}
                placeholder="결재 의견 (반려 · 수정 요청 시 필수)"
                rows={1}
                disabled={processing}
              />
              <div className="approval-actions">
                <button
                  type="button"
                  className="approval-button approve"
                  disabled={processing}
                  onClick={() => handleDecision('approved')}
                >
                  승인
                </button>
                <button
                  type="button"
                  className="approval-button reject"
                  disabled={processing}
                  onClick={() => handleDecision('rejected')}
                >
                  반려
                </button>
                <button
                  type="button"
                  className="approval-button revision"
                  disabled={processing}
                  onClick={() => handleDecision('revision_requested')}
                >
                  수정 요청
                </button>
              </div>
            </>
          ) : (
            <p className="approval-dock-done">
              <span className={`approval-status ${approval.status}`}>
                {statusLabels[approval.status] ?? approval.status}
              </span>
              <span className="approval-dock-note">
                {[approval.reviewer_id, approval.comment].filter(Boolean).join(' · ') || '결재가 끝났습니다.'}
              </span>
              <a className="approval-next" href="/">새 이미지 검사하기</a>
            </p>
          )}
        </div>
        {message && (
          <p className="approval-message" role="status">
            {message}
          </p>
        )}
      </section>
    </main>
  )
}

// 판정 문구 → 색 (README 의 세 가지 판결)
function verdictKey(status) {
  if (status === '위험 후보') return 'risk'
  if (status === '추가 검토 필요') return 'review'
  return 'clear'
}

// 세부 항목 카드: 기본은 제목 · 문제 요약 · 수정 제안만, 설명 · 근거는 '자세히'
function FindingCard({ finding, index, active, open, onToggle, onHover }) {
  const bodyId = `finding-more-${index}`
  return (
    <article
      className={`approval-panel approval-finding${active ? ' is-active' : ''}`}
      id={`finding-${index}`}
      onMouseEnter={() => onHover(true)}
      onMouseLeave={() => onHover(false)}
    >
      <div className="approval-finding-top">
        <div>
          <span className={`approval-finding-status is-${verdictKey(finding.status)}`}>
            {finding.status}
          </span>
          <h3>
            <span className={`approval-finding-num risk-${finding.risk_level}`}>{index + 1}</span>
            {finding.title}
          </h3>
        </div>
        <span className={`approval-risk risk-${finding.risk_level}`}>
          위험도 {riskLabels[finding.risk_level] ?? finding.risk_level}
        </span>
      </div>

      <div className="approval-detail">
        <strong>문제 요약</strong>
        <p>{finding.problem}</p>
      </div>

      {finding.suggestion && (
        <div className="approval-suggestion">
          <strong>수정 제안</strong>
          <p>{finding.suggestion}</p>
        </div>
      )}

      <button
        type="button"
        className={`approval-more${open ? ' is-open' : ''}`}
        aria-expanded={open}
        aria-controls={bodyId}
        onClick={onToggle}
      >
        {open ? '접기' : '자세히 (설명 · 근거)'}
        <svg viewBox="0 0 16 16" aria-hidden="true" fill="none">
          <path d="m4 6 4 4 4-4" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>

      {open && (
        <div className="approval-more-body" id={bodyId}>
          <div className="approval-detail">
            <strong>상세 설명</strong>
            <p>{finding.explanation}</p>
          </div>

          <div className="approval-detail">
            <strong>검토 근거</strong>
            {finding.evidence?.length ? (
              finding.evidence.map((source, i) => (
                <p key={source.id ?? i}>
                  {source.title}
                  {source.source && ` · ${source.source}`}
                </p>
              ))
            ) : (
              <p>확인된 근거 없음</p>
            )}
          </div>

          <p className="approval-meta">
            AI 확신 수준: {riskLabels[finding.confidence] ?? finding.confidence}
          </p>
        </div>
      )}
    </article>
  )
}
