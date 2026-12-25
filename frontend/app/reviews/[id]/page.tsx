import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { cache } from "react";
import AutoRefresh from "@/components/AutoRefresh";
import Decision from "@/components/Decision";
import EvidenceItem from "@/components/EvidenceItem";
import Regenerate from "@/components/Regenerate";
import SignBox from "@/components/SignBox";
import StageTable from "@/components/StageTable";
import Workspace from "@/components/Workspace";
import { fromApi, type Review, type Status } from "@/lib/api";
import { dayText, timeText, today, untilText } from "@/lib/date";
import { EVENT, SOURCE, STAGE, STATUS } from "@/lib/labels";

type Props = { params: Promise<{ id: string }> };

const load = cache((id: string) => fromApi<Review>(`/reviews/${encodeURIComponent(id)}`));

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const review = await load((await params).id);
  return { title: review?.title ?? "문서를 찾을 수 없어요" };
}

/** 데모 문서에서 무엇이 실제 결과이고 무엇이 예시인지 */
function Origin({ review }: { review: Review }) {
  if (!review.is_sample) return null;
  const by = (source: string) =>
    review.stages.filter((s) => s.source === source && ["done", "degraded", "failed"].includes(s.status)).map((s) => STAGE[s.key]);
  const parts = (["recorded", "example", "live"] as const).map((k) => [SOURCE[k], by(k)] as const).filter(([, names]) => names.length);
  return (
    <div className="sheet p-4">
      <p>
        <b>가상의 브랜드로 만든 데모 문서예요.</b> 단계마다 결과가 어디에서 왔는지 적어 두었어요.
      </p>
      <ul className="mt-1 text-[14px]">
        {parts.map(([label, names]) => (
          <li key={label}>
            {label}: {names.join(", ")}
          </li>
        ))}
      </ul>
    </div>
  );
}

export default async function ReviewPage({ params }: Props) {
  await connection();
  const [review, server] = await Promise.all([load((await params).id), fromApi<Status>("/status")]);
  if (!review) notFound();
  const now = today();
  const decision = review.events.findLast((e) => ["approved", "rejected", "revision_requested"].includes(e.action));
  const regenerating = review.regenerations.some((r) => r.status === "queued" || r.status === "running");
  const next = review.versions.find((v) => v.revision === review.revision + 1);
  const uncited = review.evidence.filter((e) => !e.cited);

  const facts: [string, React.ReactNode][] = [
    ["게시 예정", review.post_date ? `${dayText(review.post_date)}, ${untilText(review.post_date, now)}` : "미정"],
    ["채널", review.channel ?? "미정"],
    ["대상 국가", review.target_country],
    ["문구", review.copy_text || "입력하지 않음"],
    ["파일", review.file_name],
  ];

  const summary = (
    <>
      <Origin review={review} />
      {review.status === "analyzing" && (
        <section className="sheet p-4" aria-labelledby="progress">
          <h2 id="progress" className="mb-3 text-lg font-bold">
            검수하고 있어요
          </h2>
          <StageTable review={review} worker={server!.worker} />
          <p className="mt-3 text-[14px] text-mute">
            {server!.worker ? "공모전 때 잰 기록으로는 한 장에 2~5분 걸렸어요. 화면을 닫아도 계속 진행돼요." : "워커가 꺼져 있어 기다리고 있어요. docker compose up worker로 켜면 시작돼요."}
          </p>
        </section>
      )}
      {review.status === "failed" && (
        <section className="sheet p-4">
          <h2 className="text-lg font-bold">파일을 읽지 못했어요</h2>
          <p className="mt-1">{review.events.at(-1)?.comment}</p>
        </section>
      )}
      {review.overall && review.status !== "analyzing" && (
        <section aria-labelledby="overall" className="sheet p-4">
          <h2 id="overall" className={`text-[22px] font-bold ${review.overall === "위험 후보" ? "text-pen" : ""}`}>
            {review.overall}
          </h2>
          <p className="mt-1">{review.summary}</p>
          {review.refused && <p className="mt-2 font-semibold">판결 모델이 이 자료의 판단을 거절했어요. 직접 확인해 주세요.</p>}
          {review.notes.length > 0 && (
            <ul className="mt-3 border-t border-line pt-2 text-[14px] text-mute">
              {review.notes.map((n) => (
                <li key={n}>{n}</li>
              ))}
            </ul>
          )}
        </section>
      )}
    </>
  );

  return (
    <main className="mx-auto max-w-[1240px] px-4 pt-6">
      {(review.status === "analyzing" || regenerating) && <AutoRefresh />}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-[26px] leading-tight font-bold">{review.title}</h1>
          <p className="mt-1 text-mute">
            문서 {review.no}번, {review.revision}차 제출
          </p>
          {review.versions.length > 1 && (
            <nav aria-label="제출한 판" className="mt-1 flex flex-wrap gap-x-4">
              {review.versions.map((v) => (
                <Link key={v.id} href={`/reviews/${v.id}`} aria-current={v.id === review.id ? "page" : undefined} className="underline underline-offset-4 aria-[current]:font-bold aria-[current]:no-underline">
                  {v.revision}차 {STATUS[v.status]}
                </Link>
              ))}
            </nav>
          )}
        </div>
        <SignBox review={review} reviewer={decision?.actor} link />
      </div>
      <dl className="sheet mt-4 grid grid-cols-[6rem_1fr] text-[14px] sm:grid-cols-[6rem_1fr_6rem_1fr]">
        {facts.map(([k, v], i) => (
          <div key={k} className={`contents ${i === 4 ? "sm:[&>dd]:col-span-3" : ""}`}>
            <dt className="border-b border-line bg-form px-3 py-1.5 font-semibold">{k}</dt>
            <dd className="border-b border-line px-3 py-1.5">{v}</dd>
          </div>
        ))}
      </dl>

      <Workspace review={review} summary={summary}>
        {review.status === "pending" && <Decision review={review} />}
        {review.status === "revision_requested" && !next && (
          <p className="sheet p-4">
            수정 요청을 받은 문서예요.{" "}
            <Link href={`/new?from=${review.id}`} className="font-semibold underline underline-offset-4">
              고친 파일 올리기
            </Link>
          </p>
        )}
        <Regenerate review={review} ready={server!.regenerate} />
        {uncited.length > 0 && review.status !== "analyzing" && (
          <details className="sheet p-4" open={!review.findings.length && review.overall === "추가 검토 필요"}>
            <summary className="text-lg font-bold">찾았지만 판결에 쓰지 않은 근거 {uncited.length}건</summary>
            <div className="mt-3 space-y-3">
              {uncited.map((e) => (
                <EvidenceItem key={e.id} evidence={e} />
              ))}
            </div>
          </details>
        )}
        <section aria-labelledby="history" className="sheet p-4">
          <h2 id="history" className="text-lg font-bold">
            이력
          </h2>
          <ol className="mt-3 divide-y divide-line border-y border-line">
            {review.events.map((e) => {
              const human = ["approved", "rejected", "revision_requested"].includes(e.action);
              return (
                <li key={e.id} className="grid gap-x-4 py-2.5 text-[14px] sm:grid-cols-[8rem_1fr]">
                  <time dateTime={e.created_at} className="text-mute">
                    {timeText(e.created_at)}
                  </time>
                  <div>
                    <b className={human ? "text-stamp" : ""}>{e.actor}</b> {EVENT[e.action]}
                    {e.comment && <p>{e.action === "rerun_requested" ? `${STAGE[e.comment as keyof typeof STAGE]} 단계부터` : e.comment}</p>}
                  </div>
                </li>
              );
            })}
          </ol>
        </section>
        {review.status !== "analyzing" && (
          <section aria-labelledby="stages" className="sheet p-4">
            <h2 id="stages" className="mb-3 text-lg font-bold">
              검수 과정
            </h2>
            <StageTable review={review} worker={server!.worker} />
          </section>
        )}
        {review.ocr_texts.length > 0 && (
          <details className="sheet p-4">
            <summary className="text-lg font-bold">이미지에서 읽은 글자 {review.ocr_texts.length}줄</summary>
            <ul className="mt-2 text-[14px]">
              {review.ocr_texts.map((t) => (
                <li key={t}>{t}</li>
              ))}
            </ul>
          </details>
        )}
      </Workspace>
    </main>
  );
}
