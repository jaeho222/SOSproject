"use client";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { send, type Review } from "@/lib/api";
import { useSavedName } from "@/lib/name";

// ⑦ 수정 제안을 반영해 새 이미지를 만들고, 원본과 나란히 보여 준다.
// 수정 요청을 한 뒤에는 만든 이미지를 다음 판으로 올려 첫 화면에서 같은 분석을 다시 돌린다.
export default function RegeneratePanel({ review, ready }: { review: Review; ready: boolean }) {
  const router = useRouter();
  const name = useSavedName() || "결재자";
  const [pick, setPick] = useState(-1);   // 보고 있는 번호 (-1 = 최신)
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [now, setNow] = useState(0);

  const fixes = review.findings.filter((f) => f.suggestion?.trim()).length;
  const items = review.regenerations.filter((r) => r.status === "done");
  const last = review.regenerations.at(-1);
  const making = last?.status === "queued" || last?.status === "running";
  const busy = sending || making;
  const open = review.status === "pending" || review.status === "revision_requested";
  const next = review.versions.some((v) => v.revision === review.revision + 1);
  const index = pick < 0 ? items.length - 1 : pick;
  const shown = items[index];

  // 만드는 동안 경과 시간을 1초마다 갱신
  useEffect(() => {
    if (!making) return undefined;
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, [making]);

  async function run<T>(path: string, then: (data: T) => void) {
    setSending(true);
    setError("");
    try {
      then(await send<T>(path, { actor: name }));
    } catch (e) {
      setError((e as Error).message);
    }
    setSending(false);
  }
  const create = () => run(`/reviews/${review.id}/regenerations`, () => { setPick(-1); router.refresh(); });
  const again = () => run<{ id: string }>(`/regenerations/${shown.id}/review`, (d) => router.push(`/?review=${d.id}`));

  if (!fixes || review.pages !== 1 || (!open && !shown)) return null;
  const problem = error || (making ? "" : last?.error);

  // 아직 하나도 안 만들었을 때: 제목 + 한 줄 + 버튼 하나
  if (!shown && !making) {
    return (
      <section className="approval-panel regen">
        <div className="regen-intro">
          <div>
            <h2>수정안 만들기</h2>
            <p className="approval-meta">
              {ready ? `수정 제안 ${fixes}개를 반영해 이미지를 새로 만듭니다.` : "이미지를 만드는 키(OPENAI_API_KEY)를 넣은 분석 서버가 켜져 있어야 만들 수 있습니다."}
            </p>
          </div>
          {ready && <button type="button" className="regen-button" disabled={busy} onClick={create}>만들기</button>}
        </div>
        {problem && <p className="approval-warning" role="alert">{problem}</p>}
      </section>
    );
  }

  const elapsed = last && now ? Math.max(0, Math.floor((now - Date.parse(last.created_at)) / 1000)) : 0;
  return (
    <section className="approval-panel regen">
      <div className="regen-top">
        <h2>수정안</h2>
        {items.length > 1 && (
          <div className="regen-picker" role="group" aria-label="만든 수정안">
            {items.map((r, i) => (
              <button type="button" key={r.id} aria-pressed={i === index} className={i === index ? "is-on" : ""} onClick={() => setPick(i)} disabled={busy}>{i + 1}</button>
            ))}
          </div>
        )}
      </div>

      <div className="regen-compare">
        <figure>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={`/api/reviews/${review.id}/pages/0`} alt="원본 이미지" />
          <figcaption>원본</figcaption>
        </figure>
        <figure>
          {making ? (
            <div className="regen-skeleton" aria-busy="true" />
          ) : (
            // eslint-disable-next-line @next/next/no-img-element
            <img key={shown.id} src={`/api/regenerations/${shown.id}/image`} alt="수정안 이미지" />
          )}
          <figcaption>{making ? `만드는 중 · ${elapsed}초` : "수정안"}</figcaption>
        </figure>
      </div>

      {problem && <p className="approval-warning" role="alert">{problem}</p>}

      {shown && !making && open && !next && (
        <div className="regen-next">
          {review.status === "revision_requested" && <button type="button" className="regen-button" disabled={busy} onClick={again}>이 이미지로 다시 검사</button>}
          <p>
            수정안에도 새 문제가 생겼을 수 있어 다시 검사가 필요합니다.
            {review.status === "pending" && " 아래에서 수정 요청을 하면 이 이미지로 다시 검사할 수 있습니다."}
          </p>
        </div>
      )}
      <div className="regen-links">
        {open && ready && <button type="button" onClick={create} disabled={busy}>{busy ? "만드는 중…" : "다시 만들기"}</button>}
        {shown && !making && (
          <>
            {open && ready && <span aria-hidden="true">·</span>}
            <a href={`/api/regenerations/${shown.id}/image`} download={`sos-수정안-${review.no}-${index + 1}.jpg`}>내려받기</a>
          </>
        )}
      </div>
    </section>
  );
}
