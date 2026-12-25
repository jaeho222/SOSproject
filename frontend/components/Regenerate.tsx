"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { send, type Review } from "@/lib/api";
import { useSavedName } from "@/lib/name";

/** ⑦ 수정 제안을 반영한 이미지를 만들고 원본과 나란히 본다. */
export default function Regenerate({ review, ready }: { review: Review; ready: boolean }) {
  const router = useRouter();
  const name = useSavedName();
  const [pick, setPick] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const fixes = review.findings.filter((f) => f.suggestion).length;
  const made = review.regenerations.filter((r) => r.status === "done");
  const last = review.regenerations.at(-1);
  const working = last?.status === "queued" || last?.status === "running";
  if (!fixes || review.pages !== 1) return null;
  const shown = made[pick ?? made.length - 1];
  const decided = ["approved", "rejected"].includes(review.status);
  const next = review.versions.find((v) => v.revision === review.revision + 1);

  async function run(path: string, done?: (data: { id: string }) => void) {
    setBusy(true);
    setError("");
    try {
      const data = await send<{ id: string }>(path, { actor: name || "결재자" });
      if (done) done(data);
      else router.refresh();
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy(false);
  }

  if (decided && !made.length) return null;
  return (
    <section aria-labelledby="regen" className="sheet p-4">
      <h2 id="regen" className="text-lg font-bold">
        수정안 이미지
      </h2>
      <p className="mt-1">수정 제안 {fixes}건을 반영해 이미지 모델이 원본을 고쳐요. 새 문제가 생길 수 있어 다시 검수해야 해요.</p>
      {shown && (
        <div className="mt-3 grid grid-cols-2 gap-3">
          {[
            ["원본", `/api/reviews/${review.id}/pages/0`],
            [`수정안 ${(pick ?? made.length - 1) + 1}`, `/api/regenerations/${shown.id}/image`],
          ].map(([label, src]) => (
            <figure key={label}>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={src} alt={label} className="w-full border border-line" />
              <figcaption className="text-[13px] text-mute">{label}</figcaption>
            </figure>
          ))}
        </div>
      )}
      {made.length > 1 && (
        <div className="mt-2 flex gap-2" role="group" aria-label="수정안 고르기">
          {made.map((r, i) => (
            <button key={r.id} type="button" className="btn px-3 py-1 aria-pressed:bg-ink aria-pressed:text-sheet" aria-pressed={shown.id === r.id} onClick={() => setPick(i)}>
              {i + 1}
            </button>
          ))}
        </div>
      )}
      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2">
        {!decided && (
          <button type="button" className="btn" disabled={!ready || busy || working} onClick={() => run(`/reviews/${review.id}/regenerations`)}>
            {working ? "이미지를 만드는 중" : made.length ? "하나 더 만들기" : "수정안 만들기"}
          </button>
        )}
        {shown && (
          <a className="font-semibold underline underline-offset-4" href={`/api/regenerations/${shown.id}/image`} download={`수정안-${review.no}.jpg`}>
            내려받기
          </a>
        )}
        {shown && review.status === "revision_requested" && !next && (
          <button type="button" className="btn btn-main" disabled={busy} onClick={() => run(`/regenerations/${shown.id}/review`, (d) => router.push(`/reviews/${d.id}`))}>
            이 이미지로 다시 검수
          </button>
        )}
      </div>
      {!decided && !ready && <p className="mt-2 text-[13px] text-mute">이미지를 만들려면 OPENAI_API_KEY를 넣은 워커가 켜져 있어야 해요.</p>}
      {shown && review.status === "pending" && <p className="mt-2 text-[13px] text-mute">수정 요청을 하면 이 이미지를 다음 판으로 바로 올릴 수 있어요.</p>}
      {(error || last?.error) && (
        <p role="alert" className="mt-2 font-semibold text-pen">
          {error || last?.error}
        </p>
      )}
    </section>
  );
}
