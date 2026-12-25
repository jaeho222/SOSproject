"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { send, type Review } from "@/lib/api";
import { STATUS } from "@/lib/labels";
import { saveName, useSavedName } from "@/lib/name";

const ACTIONS = [
  ["approved", "승인", "approve"],
  ["rejected", "반려", "reject"],
  ["revision_requested", "수정 요청", "revision"],
] as const;

/** 최종 결재: 어디까지 내렸든 바로 누를 수 있게 화면 아래 고정 */
export default function Dock({ review }: { review: Review }) {
  const router = useRouter();
  const saved = useSavedName();
  const [name, setName] = useState<string | null>(null);
  const [comment, setComment] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const clean = review.overall === "특이 위험 미발견";
  const decided = review.events.findLast((e) => e.action === review.status);
  const next = review.versions.find((v) => v.revision === review.revision + 1);

  async function decide(action: string) {
    const reviewer = (name ?? saved).trim();
    if (!reviewer) return setMessage("결재자 이름을 입력해 주세요.");
    if (action !== "approved" && !comment.trim()) return setMessage("반려 또는 수정 요청 시 사유를 입력해 주세요.");
    if (action === "approved" && !clean && !comment.trim()) return setMessage(`'${review.overall}' 문서를 승인하려면 사유를 입력해 주세요.`);
    setBusy(true);
    setMessage("");
    try {
      await send(`/reviews/${review.id}/decision`, { action, reviewer, comment, analysis_no: review.analysis_no });
      saveName(reviewer);
      router.refresh();
    } catch (e) {
      setMessage((e as Error).message);
    }
    setBusy(false);
  }

  if (review.status === "analyzing" || review.status === "failed") return null;
  return (
    <section className="approval-dock" aria-label="최종 결재">
      <div className="approval-dock-inner">
        {review.status === "pending" ? (
          <>
            <div className="dock-fields">
              <label className="approval-sr" htmlFor="reviewer">결재자</label>
              <input id="reviewer" value={name ?? saved} maxLength={40} autoComplete="name" placeholder="결재자" disabled={busy} onChange={(e) => setName(e.target.value)} />
              <label className="approval-sr" htmlFor="approval-comment">결재 의견</label>
              <textarea
                id="approval-comment"
                value={comment}
                maxLength={2000}
                rows={1}
                disabled={busy}
                placeholder={clean ? "결재 의견 (반려 · 수정 요청 시 필수)" : "결재 의견 (필수)"}
                onChange={(e) => setComment(e.target.value)}
              />
            </div>
            <div className="approval-actions">
              {ACTIONS.map(([action, label, style]) => (
                <button key={action} type="button" className={`approval-button ${style}`} disabled={busy} onClick={() => decide(action)}>{label}</button>
              ))}
            </div>
          </>
        ) : (
          <p className="approval-dock-done">
            <span className={`approval-status ${review.status}`}>{STATUS[review.status]}</span>
            <span className="approval-dock-note">{[decided?.actor, decided?.comment].filter(Boolean).join(" · ")}</span>
            {review.status === "revision_requested" && !next
              ? <Link className="approval-next" href={`/new?from=${review.id}`}>고친 파일 올리기</Link>
              : <Link className="approval-next" href="/">새 이미지 검사하기</Link>}
          </p>
        )}
      </div>
      {message && <p className="approval-message is-error" role="alert">{message}</p>}
    </section>
  );
}
