import type { Evidence, Finding } from "@/lib/api";
import { RISK, verdictKey } from "@/lib/labels";
import EvidenceItem from "./EvidenceItem";

type Props = { finding: Finding; evidence: Map<string, Evidence>; index: number; active: boolean; open: boolean; onToggle: () => void; onHover: (on: boolean) => void };

// 세부 항목 카드: 기본은 제목 · 문제 요약 · 수정 제안만, 설명 · 근거는 '자세히'
export default function FindingCard({ finding: f, evidence, index, active, open, onToggle, onHover }: Props) {
  const bodyId = `finding-more-${index}`;
  return (
    <article
      className={`approval-panel approval-finding${active ? " is-active" : ""}`}
      id={`finding-${index}`}
      tabIndex={-1}
      onMouseEnter={() => onHover(true)}
      onMouseLeave={() => onHover(false)}
    >
      <div className="approval-finding-top">
        <div>
          <span className={`approval-finding-status is-${verdictKey(f.status)}`}>{f.status}</span>
          <h3>
            <span className={`approval-finding-num risk-${f.risk_level}`}>{index + 1}</span>
            {f.title}
          </h3>
        </div>
        <span className={`approval-risk risk-${f.risk_level}`}>위험도 {RISK[f.risk_level]}</span>
      </div>

      <div className="approval-detail">
        <strong>문제 요약</strong>
        <p>{f.problem}</p>
      </div>

      {f.suggestion && (
        <div className="approval-suggestion">
          <strong>수정 제안</strong>
          <p>{f.suggestion}</p>
        </div>
      )}

      <button type="button" className={`approval-more${open ? " is-open" : ""}`} aria-expanded={open} aria-controls={bodyId} onClick={onToggle}>
        {open ? "접기" : f.evidence.length ? `자세히 (설명 · 근거 ${f.evidence.length}건)` : "자세히 (설명 · 근거)"}
        <Chevron />
      </button>

      <div className="approval-more-body" id={bodyId} hidden={!open}>
        <div className="approval-detail">
          <strong>상세 설명</strong>
          <p>{f.explanation}</p>
        </div>
        <div className="approval-detail">
          <strong>검토 근거</strong>
          {f.evidence.length ? f.evidence.map((e) => <EvidenceItem key={e.id} evidence={evidence.get(e.id)!} />) : <p>확인된 근거 없음. 사람이 직접 확인해야 합니다.</p>}
        </div>
        <p className="approval-meta">{[`AI 확신 수준: ${RISK[f.confidence]}`, ...f.notes].join(" · ")}</p>
      </div>
    </article>
  );
}

export function Chevron() {
  return (
    <svg viewBox="0 0 16 16" aria-hidden="true" fill="none">
      <path d="m4 6 4 4 4-4" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
