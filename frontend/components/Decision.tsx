"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { send, type Review } from "@/lib/api";
import { saveName, useSavedName } from "@/lib/name";

const ACTIONS = [
  ["approved", "승인"],
  ["revision_requested", "수정 요청"],
  ["rejected", "반려"],
] as const;

export default function Decision({ review }: { review: Review }) {
  const router = useRouter();
  const saved = useSavedName();
  const [name, setName] = useState<string | null>(null);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const clean = review.overall === "특이 위험 미발견";

  async function act(action: string) {
    const reviewer = name ?? saved;
    if (!reviewer.trim()) return setError("결재자 이름을 적어 주세요.");
    if (!comment.trim() && (action !== "approved" || !clean)) {
      return setError(action === "approved" ? `'${review.overall}' 문서예요. 승인하는 이유를 적어 주세요.` : "무엇을 고쳐야 하는지 이유를 적어 주세요.");
    }
    setBusy(action);
    setError("");
    try {
      await send(`/reviews/${review.id}/decision`, { action, reviewer, comment, analysis_no: review.analysis_no });
      saveName(reviewer);
      router.refresh();
    } catch (e) {
      setError((e as Error).message);
      setBusy("");
    }
  }

  return (
    <section id="decision" aria-labelledby="decision-title" className="sheet scroll-mt-4 border-t-[3px] border-t-stamp p-4">
      <h2 id="decision-title" className="text-lg font-bold">
        결재
      </h2>
      <div className="mt-3 grid gap-3 sm:grid-cols-[11rem_1fr]">
        <label className="block text-[14px] font-semibold">
          결재자
          <input className="field mt-1 font-normal" value={name ?? saved} maxLength={40} autoComplete="name" onChange={(e) => setName(e.target.value)} />
        </label>
        <label className="block text-[14px] font-semibold">
          {clean ? "이유 (승인할 때는 비워도 돼요)" : "이유"}
          <textarea className="field mt-1 min-h-[44px] font-normal" rows={2} value={comment} maxLength={2000} onChange={(e) => setComment(e.target.value)} />
        </label>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {ACTIONS.map(([action, label]) => (
          <button key={action} type="button" className="btn min-w-24 border-stamp text-stamp" disabled={!!busy} onClick={() => act(action)}>
            {busy === action ? "저장하는 중" : label}
          </button>
        ))}
        <span className="text-[13px] text-mute">결정과 이유는 이력에 남고 고칠 수 없어요.</span>
      </div>
      {error && (
        <p role="alert" className="mt-3 font-semibold text-pen">
          {error}
        </p>
      )}
    </section>
  );
}
