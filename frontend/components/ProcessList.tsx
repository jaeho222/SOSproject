"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { send, type Review, type Stage } from "@/lib/api";
import { SOURCE, STAGE, STAGE_STATUS } from "@/lib/labels";
import { useSavedName } from "@/lib/name";
import { MARK } from "@/lib/progress";

/** 단계별 기록. 결재 전이면 고른 단계부터 다시 분석할 수 있다. */
export default function ProcessList({ review, worker }: { review: Review; worker: boolean }) {
  const router = useRouter();
  const name = useSavedName() || "결재자";
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const open = review.status === "pending" || review.status === "failed";

  async function rerun(stage: Stage["key"]) {
    setBusy(true);
    setError("");
    try {
      await send(`/reviews/${review.id}/rerun`, { stage, actor: name });
      window.scrollTo({ top: 0 });
      router.refresh();
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy(false);
  }

  return (
    <>
      <ol className="process">
        {review.stages.map((s) => (
          <li key={s.key} className={`stage is-${s.key === "preprocess" && s.status === "failed" ? "error" : MARK[s.status]}`} style={{ color: "inherit" }}>
            <span className="stage-mark" aria-hidden="true" />
            <div>
              <strong>{STAGE[s.key]}</strong> {STAGE_STATUS[s.status]}
              <p>{[s.detail, s.error, s.seconds !== null && s.seconds >= 0.1 && `${s.seconds}초`, s.status !== "pending" && SOURCE[s.source]].filter(Boolean).join(" · ")}</p>
            </div>
            {open && worker && (review.status === "pending" || s.key === "preprocess") && (
              <button type="button" className="pill-button" disabled={busy} onClick={() => rerun(s.key)}><span><span className="sr-only">{STAGE[s.key]}, </span>여기부터 다시</span></button>
            )}
          </li>
        ))}
      </ol>
      {open && !worker && <p className="approval-meta">분석 서버가 꺼져 있어 다시 분석할 수 없습니다. docker compose up worker로 켭니다.</p>}
      {error && <p className="approval-warning" role="alert">{error}</p>}
    </>
  );
}
