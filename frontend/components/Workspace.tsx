"use client";
import { useState } from "react";
import type { Review } from "@/lib/api";
import { RISK, verified } from "@/lib/labels";
import DocumentView from "./DocumentView";
import EvidenceItem from "./EvidenceItem";

/** 왼쪽 문서의 표시와 오른쪽 지적을 이어 준다. children은 지적 아래에 온다. */
export default function Workspace({ review, summary, children }: { review: Review; summary: React.ReactNode; children: React.ReactNode }) {
  const [active, setActive] = useState<number | null>(null);
  const evidence = new Map(review.evidence.map((e) => [e.id, e]));

  function pick(i: number) {
    setActive(i);
    const el = document.getElementById(`finding-${i + 1}`);
    el?.scrollIntoView({ behavior: "smooth", block: "center" });
    el?.focus({ preventScroll: true });
  }

  return (
    <div className="mt-5 grid items-start gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
      <section aria-label="검수한 문서" className="sheet p-3 lg:sticky lg:top-4 lg:max-h-[calc(100vh-2rem)] lg:overflow-y-auto" tabIndex={review.pages > 1 ? 0 : undefined}>
        {review.pages ? (
          <DocumentView id={review.id} pages={review.page_images} findings={review.findings} active={active} onPick={pick} />
        ) : (
          <p className="p-6 text-mute">{review.status === "failed" ? "열 수 없는 파일이에요." : "문서를 준비하고 있어요."}</p>
        )}
        {review.findings.length > 0 && <p className="mt-2 px-1 text-[13px] text-mute">실선은 근거가 있는 위험, 점선은 사람이 확인할 부분이에요. 표시를 누르면 설명으로 가요.</p>}
      </section>
      <div className="min-w-0 space-y-5">
        {summary}
        {review.findings.length > 0 && (
          <section aria-labelledby="findings" className="sheet">
            <h2 id="findings" className="border-b border-line p-4 text-lg font-bold">
              지적 {review.findings.length}건
            </h2>
            <ol className="divide-y divide-line">
              {review.findings.map((f, i) => (
                <li
                  key={f.id}
                  id={`finding-${i + 1}`}
                  tabIndex={-1}
                  className={`grid grid-cols-[30px_1fr] gap-x-3 p-4 ${active === i ? "bg-pen-wash" : ""}`}
                  onMouseEnter={() => setActive(i)}
                >
                  <span className={`mt-0.5 h-7 border-2 border-pen text-center text-[14px] leading-6 font-bold text-pen ${verified(f) ? "" : "border-dashed"}`}>{i + 1}</span>
                  <div className="min-w-0">
                    <h3 className="text-[17px] font-bold">{f.title}</h3>
                    <p className="text-[14px]">
                      {verified(f) ? (
                        <span className="font-bold text-pen">위험도 {RISK[f.risk_level]}</span>
                      ) : (
                        <span className="font-bold text-pen">근거를 확인하지 못함</span>
                      )}
                      <span className="text-mute">, 확신 {RISK[f.confidence]}</span>
                    </p>
                    <p className="mt-2 font-semibold">{f.problem}</p>
                    <p className="mt-1">{f.explanation}</p>
                    {f.suggestion && (
                      <p className="mt-3 bg-form p-3">
                        <b>고친다면</b> {f.suggestion}
                      </p>
                    )}
                    {f.evidence.length > 0 && (
                      <details className="mt-3" open={i === 0}>
                        <summary className="font-semibold">근거 {f.evidence.length}건</summary>
                        <div className="mt-2 space-y-3">
                          {f.evidence.map((e) => (
                            <EvidenceItem key={e.id} evidence={evidence.get(e.id)!} />
                          ))}
                        </div>
                      </details>
                    )}
                    {f.notes.map((n) => (
                      <p key={n} className="mt-2 text-[13px] text-mute">
                        {n}
                      </p>
                    ))}
                  </div>
                </li>
              ))}
            </ol>
          </section>
        )}
        {children}
      </div>
    </div>
  );
}
