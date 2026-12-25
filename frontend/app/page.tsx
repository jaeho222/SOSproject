import type { Metadata } from "next";
import Link from "next/link";
import { connection } from "next/server";
import AutoRefresh from "@/components/AutoRefresh";
import DocumentView from "@/components/DocumentView";
import ReviewTable from "@/components/ReviewTable";
import SignBox from "@/components/SignBox";
import { fromApi, type CalendarDay, type List, type Review } from "@/lib/api";
import { dayText, today, untilText } from "@/lib/date";
import { verified } from "@/lib/labels";

export const metadata: Metadata = { title: { absolute: "SOS 결재함" } };

const TABS = [
  ["todo", "결재할 문서"],
  ["working", "검수 중"],
  ["done", "처리한 문서"],
] as const;

const EMPTY: Record<string, string> = {
  todo: "결재할 문서가 없어요.",
  working: "검수 중인 문서가 없어요.",
  done: "아직 처리한 문서가 없어요.",
};

/** 결재할 문서 중 위험이 표시된 것, 그중 게시일이 가장 가까운 것을 펼쳐 놓는다. */
async function NextUp({ list, now }: { list: List; now: string }) {
  const pick = list.items.find((r) => r.overall === "위험 후보") ?? list.items[0];
  const review = pick && (await fromApi<Review>(`/reviews/${pick.id}`));
  if (!review) return null;
  return (
    <section aria-label="먼저 볼 문서" className="sheet grid gap-x-7 gap-y-5 p-4 md:grid-cols-[minmax(0,300px)_1fr] md:p-5">
      <DocumentView id={review.id} pages={review.page_images.slice(0, 1)} findings={review.findings} />
      <div className="min-w-0">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="text-[22px] leading-snug font-bold">{review.title}</h2>
            {review.post_date && (
              <p className="mt-1">
                {dayText(review.post_date)} {review.channel && `${review.channel}에 `}게시 예정, {untilText(review.post_date, now)}
              </p>
            )}
          </div>
          <SignBox review={review} />
        </div>
        <ol className="mt-5 divide-y divide-line border-y border-line">
          {review.findings.map((f, i) => (
            <li key={f.id} className="grid grid-cols-[28px_1fr] gap-x-3 py-3">
              <span className={`mt-0.5 h-6 border-2 border-pen text-center text-[13px] leading-5 font-bold text-pen ${verified(f) ? "" : "border-dashed"}`}>{i + 1}</span>
              <div>
                <h3 className="font-bold">{f.title}</h3>
                <p>{f.problem}</p>
                <p className="mt-0.5 text-[14px] text-mute">
                  {f.evidence.length ? `근거: ${f.evidence.map((e) => e.title).join(", ")}` : "근거를 찾지 못했어요. 직접 확인해야 해요."}
                </p>
              </div>
            </li>
          ))}
          {!review.findings.length && <li className="py-3">{review.summary}</li>}
        </ol>
        <Link href={`/reviews/${review.id}`} className="btn btn-main mt-5">
          이 문서 결재하기
        </Link>
      </div>
    </section>
  );
}

export default async function Home({ searchParams }: { searchParams: Promise<{ view?: string }> }) {
  await connection();
  const { view: asked } = await searchParams;
  const view = TABS.some(([k]) => k === asked) ? asked! : "todo";
  const [list, days] = await Promise.all([fromApi<List>(`/reviews?view=${view}`), fromApi<CalendarDay[]>("/calendar")]);
  const now = today();
  const risky = list!.items.filter((r) => r.overall === "위험 후보").length;
  return (
    <main className="mx-auto max-w-[1240px] px-4 pt-6">
      {list!.counts.working > 0 && <AutoRefresh seconds={5} />}
      <h1 className="text-[22px] font-bold">
        {TABS.find(([k]) => k === view)![1]} {list!.counts[view]}건
        {view === "todo" && risky > 0 && <span className="text-pen">, 위험이 표시된 것 {risky}건</span>}
      </h1>
      <div className="mt-4 grid items-start gap-6 lg:grid-cols-[1fr_290px]">
        <div className="min-w-0 space-y-6">
          {view === "todo" && <NextUp list={list!} now={now} />}
          <section aria-label="문서 목록">
            <nav aria-label="문서 상태" className="mb-3 flex flex-wrap gap-x-6 gap-y-1">
              {TABS.map(([key, name]) => (
                <Link
                  key={key}
                  href={key === "todo" ? "/" : `/?view=${key}`}
                  aria-current={view === key ? "page" : undefined}
                  className="border-b-[3px] border-transparent pb-1 text-[17px] text-mute aria-[current]:border-ink aria-[current]:font-bold aria-[current]:text-ink"
                >
                  {name} {list!.counts[key]}
                </Link>
              ))}
            </nav>
            {list!.items.length ? (
              <ReviewTable items={list!.items} now={now} />
            ) : (
              <p className="sheet p-6">
                {EMPTY[view]} <Link href="/new" className="font-semibold underline underline-offset-4">새 문서 검수 맡기기</Link>
              </p>
            )}
          </section>
        </div>
        <aside aria-labelledby="days" className="sheet p-4">
          <h2 id="days" className="font-bold">
            게시 전에 살필 날
          </h2>
          <p className="mt-0.5 text-[13px] text-mute">두 달 안에 오는 날과, 게시일이 앞뒤 3일로 겹치는 문서예요.</p>
          <ol className="mt-3 divide-y divide-line border-t border-line">
            {days!.map((d) => (
              <li key={d.date} className="py-2.5">
                <p className="flex justify-between gap-2">
                  <b>{d.name}</b>
                </p>
                <p className="text-[13px] text-mute">
                  {dayText(d.date)}, {untilText(d.date, now)}
                </p>
                {d.reviews.map((r) => (
                  <p key={r.id} className="mt-1 text-[14px]">
                    <Link href={`/reviews/${r.id}`} className="font-semibold text-pen underline underline-offset-4">
                      {r.title}
                    </Link>
                  </p>
                ))}
              </li>
            ))}
          </ol>
        </aside>
      </div>
    </main>
  );
}
