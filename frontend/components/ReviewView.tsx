"use client";
import Link from "next/link";
import { useState } from "react";
import type { Review, Status } from "@/lib/api";
import { dayText, timeText, untilText } from "@/lib/date";
import { EVENT, SOURCE, STAGE, STATUS, verdictCounts, verdictKey } from "@/lib/labels";
import { progressRows } from "@/lib/progress";
import Dock from "./Dock";
import EvidenceItem from "./EvidenceItem";
import FindingCard from "./FindingCard";
import Fold from "./Fold";
import { Top } from "./Frame";
import ProcessList from "./ProcessList";
import RegeneratePanel from "./RegeneratePanel";
import StageList from "./StageList";
import UploadPreview from "./UploadPreview";

const DECISIONS = ["approved", "rejected", "revision_requested"];

/** 데모 문서에서 무엇이 실제 결과이고 무엇이 예시인지 */
function originText(review: Review): string {
  const by = (source: string) => review.stages.filter((s) => s.source === source && ["done", "degraded", "failed"].includes(s.status)).map((s) => STAGE[s.key]);
  return (["recorded", "example", "live"] as const)
    .map((k) => [SOURCE[k], by(k)] as const)
    .filter(([, names]) => names.length)
    .map(([label, names]) => `${label}: ${names.join(", ")}`)
    .join(" / ");
}

export default function ReviewView({ review, server, now }: { review: Review; server: Status; now: string }) {
  const [active, setActive] = useState<number | null>(null);   // 이미지 박스 ↔ 세부 항목 강조
  const [opened, setOpened] = useState<ReadonlySet<number>>(new Set());   // '자세히'를 펼친 항목 번호
  const { findings, status } = review;
  const evidence = new Map(review.evidence.map((e) => [e.id, e]));
  const uncited = review.evidence.filter((e) => !e.cited);
  const judged = review.overall && status !== "analyzing";
  const exampleVerdict = review.stages.some((s) => s.key === "judge" && s.source === "example");

  const toggle = (n: number) => setOpened((prev) => {
    const next = new Set(prev);
    if (!next.delete(n)) next.add(n);
    return next;
  });

  // 이미지의 박스를 누르면 그 항목으로 부드럽게 내려간다
  const select = (n: number) => {
    setActive(n);
    const card = document.getElementById(`finding-${n}`);
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    card?.scrollIntoView({ behavior: still ? "auto" : "smooth", block: "center" });
    card?.focus({ preventScroll: true });
  };

  return (
    <main className="approval-page has-dock">
      <Top inbox />
      <div className="approval-container is-wide">
        <div className="approval-heading">
          <div>
            <h1>콘텐츠 검토 및 결재</h1>
            <p>AI 분석 결과를 확인하고 최종 결재를 진행하세요.</p>
          </div>
          <span className={`approval-status ${status}`}>{STATUS[status]}</span>
        </div>

        {/* 데스크톱: 왼쪽 이미지는 고정, 오른쪽 판결·항목만 스크롤 */}
        <div className="approval-layout">
          <aside className="approval-side">
            <section className="approval-panel approval-preview" aria-label="검토한 이미지" tabIndex={review.pages > 1 ? 0 : undefined}>
              <div>
                <p className="approval-eyebrow">검토한 이미지</p>
                <h2 className="review-title">{review.title}</h2>
              </div>
              {review.pages
                ? <UploadPreview id={review.id} pages={review.page_images} findings={findings} active={active} onSelect={select} />
                : <p className="preview-missing">{status === "failed" ? "파일을 열지 못했습니다." : "이미지를 준비하는 중입니다."}</p>}
              <p className="approval-meta">
                {review.post_date ? `${dayText(review.post_date)} 게시 예정, ${untilText(review.post_date, now)}` : "게시일 미정"}
                {review.channel && ` · ${review.channel}`}
                {findings.length > 0 && <><br />번호 박스를 누르면 해당 항목으로 이동합니다.</>}
              </p>
            </section>
          </aside>

          <div className="approval-main">
            {status === "analyzing" && (
              <section className="approval-panel" aria-labelledby="progress">
                <h2 className="panel-title" id="progress">분석 중입니다</h2>
                <StageList rows={progressRows(review)} />
                {!server.worker && <p className="approval-warning">분석 서버가 꺼져 있어 기다리고 있습니다. docker compose up worker로 켜면 이어서 분석합니다.</p>}
              </section>
            )}
            {status === "failed" && (
              <section className="approval-panel">
                <h2 className="approval-overall">분석 실패</h2>
                <p className="approval-summary">파일을 열지 못했습니다. 깨졌거나 암호가 걸려 있는지 확인해 주세요.</p>
                <Link href="/" className="pill-button">다른 이미지 올리기</Link>
              </section>
            )}
            {judged && (
              <section className="approval-panel" aria-labelledby="overall">
                <p className="approval-eyebrow">{exampleVerdict ? "AI 판결 (손으로 쓴 예시)" : "AI 판결"}</p>
                <h2 className="approval-overall" id="overall">{review.overall}</h2>
                {findings.length > 0 && (
                  <div className="approval-counts">
                    {verdictCounts(findings).map(([name, n]) => <span key={name} className={`approval-count is-${verdictKey(name)}`}>{name} {n}</span>)}
                  </div>
                )}
                <p className="approval-summary">{review.summary}</p>
                {review.notes.length > 0 && <ul className="verdict-notes">{review.notes.map((n) => <li key={n}>{n}</li>)}</ul>}
                {review.refused && <p className="approval-warning">AI 분석이 거부되었습니다. 판결 결과를 별도로 확인해 주세요.</p>}
                {review.is_sample && <p className="origin-note">가상 브랜드로 만든 데모 문서입니다. {originText(review)}</p>}
              </section>
            )}

            {judged && (
              <section className="approval-findings">
                <h2>세부 검토 결과</h2>
                {findings.length === 0 && <div className="approval-panel">검토 항목이 없습니다. 전체 판결 요약을 확인해 주세요.</div>}
                {findings.map((f, i) => (
                  <FindingCard key={f.id} finding={f} evidence={evidence} index={i} active={active === i} open={opened.has(i)} onToggle={() => toggle(i)} onHover={(on) => setActive(on ? i : null)} />
                ))}
              </section>
            )}

            {judged && uncited.length > 0 && (
              // 판결이 없을 때는 찾은 근거가 결재자가 볼 수 있는 전부라 펼쳐 둔다
              <Fold title={`판결에 쓰지 않은 근거 ${uncited.length}건`} open={!findings.length && review.overall === "추가 검토 필요"}>
                {uncited.map((e) => <EvidenceItem key={e.id} evidence={e} />)}
              </Fold>
            )}
            {judged && <RegeneratePanel review={review} ready={server.regenerate} />}

            <Fold title="결재 이력" open>
              {review.versions.length > 1 && (
                <nav className="version-links" aria-label="제출한 판">
                  {review.versions.map((v) => v.id === review.id
                    ? <strong key={v.id} aria-current="page">{v.revision}차 {STATUS[v.status]}</strong>
                    : <Link key={v.id} href={`/reviews/${v.id}`} className="text-link">{v.revision}차 {STATUS[v.status]}</Link>)}
                </nav>
              )}
              <ol className="history">
                {review.events.map((e) => (
                  <li key={e.id}>
                    <time dateTime={e.created_at}>{timeText(e.created_at)}</time>
                    <div>
                      {DECISIONS.includes(e.action) ? <strong>{e.actor} · {EVENT[e.action]}</strong> : <>{e.actor} · {EVENT[e.action]}</>}
                      {e.comment && <p>{e.action === "rerun_requested" ? `${STAGE[e.comment as keyof typeof STAGE]} 단계부터` : e.comment}</p>}
                    </div>
                  </li>
                ))}
              </ol>
              <p className="approval-meta">이력은 추가만 되고 고칠 수 없습니다.</p>
            </Fold>

            {status !== "analyzing" && <Fold title="분석 과정"><ProcessList review={review} worker={server.worker} /></Fold>}

            <Fold title="문서 정보">
              <dl className="rows" style={{ marginTop: 14 }}>
                <div><dt className="sub">문구</dt><dd>{review.copy_text || "입력하지 않음"}</dd></div>
                <div><dt className="sub">올린 사람</dt><dd>{review.requester}</dd></div>
                <div><dt className="sub">대상 국가</dt><dd>{review.target_country}</dd></div>
                <div><dt className="sub">파일</dt><dd>{review.file_name} (문서 {review.no}번, {review.revision}차 제출)</dd></div>
                <div><dt className="sub">이미지에서 읽은 글자</dt><dd>{review.ocr_texts.length ? review.ocr_texts.map((t) => <span key={t} style={{ display: "block" }}>{t}</span>) : "없음"}</dd></div>
              </dl>
            </Fold>
          </div>
        </div>
      </div>
      <Dock key={`${review.status}-${review.analysis_no}`} review={review} />
    </main>
  );
}
