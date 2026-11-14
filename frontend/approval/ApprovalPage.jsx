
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

  // 이미지의 박스를 누르면 그 항목으로 부드럽게 내려간다
  const selectFinding = (n) => {
    setActive(n)
    document.getElementById(`finding-${n}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }

  const verdict = approval.verdict_snapshot
  const findings = verdict.findings ?? []
  const isPending = approval.status === 'pending'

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
    <main className="approval-page">
      <a className="approval-home" href="/">
        <svg viewBox="0 0 16 16" aria-hidden="true" fill="none">
          <path d="M10 3 5 8l5 5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        처음으로
      </a>
      <a className="approval-logo" href="/" aria-label="SOS 첫 화면으로">
        <img src="/logo.png" alt="SOS" />
      </a>
      <div className="approval-container">
        <div className="approval-heading">
          <div>
            <h1>콘텐츠 검토 및 결재</h1>
            <p>AI 분석 결과를 확인하고 최종 결재를 진행하세요.</p>
          </div>
          <span className={`approval-status ${approval.status}`}>
            {statusLabels[approval.status] ?? approval.status}
          </span>
        </div>

        <section className="approval-panel">
          <p className="approval-eyebrow">AI 판결</p>
          <div className="approval-result-heading">
            <h2>{verdict.overall}</h2>
            <span>{findings.length}건의 검토 항목</span>
          </div>
          <p className="approval-summary">{verdict.approver_summary}</p>
          <p className="approval-meta">업로드 ID: {verdict.upload_id}</p>

          {verdict.refused && (
            <p className="approval-warning">
              AI 분석이 거부되었습니다. 판결 결과를 별도로 확인해 주세요.
            </p>
          )}
        </section>

        <section className="approval-panel approval-preview">
          <p className="approval-eyebrow">검토한 이미지</p>
          <UploadPreview
            documentId={verdict.upload_id}
            findings={findings}
            active={active}
            onSelect={selectFinding}
          />
          {findings.length > 0 && (
            <p className="approval-meta">번호 박스는 아래 검토 항목의 위치입니다. 박스를 누르면 해당 항목으로 이동합니다.</p>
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
              <article
                className={`approval-panel approval-finding${active === index ? ' is-active' : ''}`}
                key={finding.id}
                id={`finding-${index}`}
                onMouseEnter={() => setActive(index)}
                onMouseLeave={() => setActive(null)}
              >
                <div className="approval-finding-top">
                  <div>
                    <span className="approval-finding-status">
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

                <div className="approval-detail">
                  <strong>상세 설명</strong>
                  <p>{finding.explanation}</p>
                </div>

                <div className="approval-detail">
                  <strong>발견 위치</strong>
                  {(() => {
                    // 후보 아이디 대신 '이미지의 N번 박스'로 알려 준다
                    const boxed = (finding.locations ?? []).filter((l) => Array.isArray(l.bbox))
                    if (!boxed.length) return <p>위치 정보 없음 (이미지 전체를 기준으로 판단)</p>
                    const pages = [...new Set(boxed.map((l) => l.page).filter((p) => typeof p === 'number'))]
                    return (
                      <p>
                        이미지의 {index + 1}번 박스 · {boxed.length}곳
                        {pages.length > 0 && ` · ${pages.map((p) => `${p + 1}쪽`).join(', ')}`}
                      </p>
                    )
                  })()}
                </div>

                <div className="approval-detail">
                  <strong>검토 근거</strong>
                  {finding.evidence?.length ? (
                    finding.evidence.map((source) => (
                      <p key={source.id}>
                        {source.title}
                        {source.source && ` · ${source.source}`}
                      </p>
                    ))
                  ) : (
                    <p>확인된 근거 없음</p>
                  )}
                </div>

                {finding.suggestion && (
                  <div className="approval-suggestion">
                    <strong>수정 제안</strong>
                    <p>{finding.suggestion}</p>
                  </div>
                )}

                <p className="approval-meta">
                  AI 확신 수준: {riskLabels[finding.confidence] ?? finding.confidence}
                </p>
              </article>
            ))
          )}
        </section>

        {approval.id && verdict.upload_id && (
          <RegeneratePanel approvalId={approval.id} documentId={verdict.upload_id} findings={findings} />
        )}

        <section className="approval-panel approval-decision">
          <h2>최종 결재</h2>
          <p>AI 결과를 참고하여 사람이 최종 판단합니다.</p>

          <label htmlFor="approval-comment">결재 의견</label>
          <textarea
            id="approval-comment"
            value={comment}
            onChange={(event) => setComment(event.target.value)}
            placeholder="검토 의견을 입력하세요. 반려 및 수정 요청 시 필수입니다."
            rows={4}
            disabled={!isPending || processing}
          />

          <div className="approval-actions">
            <button
              type="button"
              className="approval-button approve"
              disabled={!isPending || processing}
              onClick={() => handleDecision('approved')}
            >
              승인
            </button>
            <button
              type="button"
              className="approval-button reject"
              disabled={!isPending || processing}
              onClick={() => handleDecision('rejected')}
            >
              반려
            </button>
            <button
              type="button"
              className="approval-button revision"
              disabled={!isPending || processing}
              onClick={() => handleDecision('revision_requested')}
            >
              수정 요청
            </button>
          </div>

          {message && (
            <p className="approval-message" role="status">
              {message}
            </p>
          )}
          {!isPending && <a className="approval-next" href="/">새 이미지 검사하기</a>}
        </section>
      </div>
    </main>
  )
}
