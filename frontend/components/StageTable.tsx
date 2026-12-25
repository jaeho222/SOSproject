"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { send, type Review, type Stage } from "@/lib/api";
import { SOURCE, STAGE, STAGE_STATUS } from "@/lib/labels";
import { useSavedName } from "@/lib/name";

const problem = (s: Stage) => ["failed", "degraded", "waiting"].includes(s.status);

/** 단계별 기록. 결재 전이면 고른 단계부터 다시 돌릴 수 있다. */
export default function StageTable({ review, worker }: { review: Review; worker: boolean }) {
  const router = useRouter();
  const name = useSavedName();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const canRerun = review.status === "pending" || review.status === "failed";

  async function rerun(stage: Stage["key"]) {
    setBusy(true);
    setError("");
    try {
      await send(`/reviews/${review.id}/rerun`, { stage, actor: name || "결재자" });
      router.refresh();
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy(false);
  }

  return (
    <>
      <ol className="divide-y divide-line border-y border-line" aria-live={review.status === "analyzing" ? "polite" : undefined}>
        {review.stages.map((s) => (
          <li key={s.key} className="grid grid-cols-[8.5rem_1fr_auto] items-start gap-x-3 py-2.5 text-[14px]">
            <span className="font-semibold">{STAGE[s.key]}</span>
            <span>
              <span className={problem(s) ? "font-bold" : ""}>{STAGE_STATUS[s.status]}</span>
              {s.seconds !== null && s.seconds >= 0.1 && `, ${s.seconds}초`}
              {s.detail && <span className="block">{s.detail}</span>}
              {s.error && <span className="block">{s.error}</span>}
              {!["pending", "running"].includes(s.status) && <span className="block text-[13px] text-mute">{SOURCE[s.source]}</span>}
            </span>
            {canRerun && (review.status === "pending" || s.key === "preprocess") && (
              <button type="button" className="text-[13px] font-semibold underline underline-offset-4 disabled:no-underline disabled:opacity-70" disabled={busy || !worker} onClick={() => rerun(s.key)}>
                <span className="sr-only">{STAGE[s.key]}, </span>여기부터 다시
              </button>
            )}
          </li>
        ))}
      </ol>
      {canRerun && !worker && <p className="mt-2 text-[13px] text-mute">워커가 꺼져 있어 다시 검수할 수 없어요. docker compose up worker로 켜 주세요.</p>}
      {error && (
        <p role="alert" className="mt-2 font-semibold text-pen">
          {error}
        </p>
      )}
    </>
  );
}
