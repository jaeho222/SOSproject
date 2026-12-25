import type { Metadata } from "next";
import Link from "next/link";
import { connection } from "next/server";
import AutoRefresh from "@/components/AutoRefresh";
import Frame from "@/components/Frame";
import { fromApi, type CalendarDay, type List, type Row } from "@/lib/api";
import { dayText, today, untilText } from "@/lib/date";
import { STATUS, verdictCounts, verdictKey } from "@/lib/labels";

export const metadata: Metadata = { title: "결재함" };

const TABS = [
  ["todo", "결재 대기"],
  ["working", "분석 중"],
  ["done", "처리 완료"],
] as const;
const EMPTY: Record<string, string> = {
  todo: "결재를 기다리는 문서가 없습니다.",
  working: "분석 중인 문서가 없습니다.",
  done: "아직 처리한 문서가 없습니다.",
};

function Item({ review: r, now }: { review: Row; now: string }) {
  const counts = verdictCounts(r.findings);
  return (
    <li className="approval-panel inbox-item">
      <div className="inbox-thumb">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        {r.pages > 0 && <img src={`/api/reviews/${r.id}/pages/0?size=thumb`} alt="" />}
      </div>
      <div>
        <h2><Link href={`/reviews/${r.id}`}>{r.title}</Link></h2>
        <p className="approval-meta">
          {[r.post_date ? `${dayText(r.post_date)} 게시, ${untilText(r.post_date, now)}` : "게시일 미정", r.channel, r.requester, r.revision > 1 && `${r.revision}차 제출`].filter(Boolean).join(" · ")}
        </p>
        {r.overall && (
          <div className="approval-counts">
            {counts.length
              ? counts.map(([name, n]) => <span key={name} className={`approval-count is-${verdictKey(name)}`}>{name} {n}</span>)
              : <span className={`approval-count is-${verdictKey(r.overall)}`}>{r.overall}</span>}
          </div>
        )}
        {r.findings[0] && <p className="inbox-finding">{r.findings[0].title}{r.findings.length > 1 && ` 외 ${r.findings.length - 1}건`}</p>}
      </div>
      <span className={`approval-status ${r.status}`}>{STATUS[r.status]}</span>
    </li>
  );
}

export default async function InboxPage({ searchParams }: { searchParams: Promise<{ view?: string }> }) {
  await connection();
  const { view: asked } = await searchParams;
  const view = TABS.some(([k]) => k === asked) ? asked! : "todo";
  const [list, days] = await Promise.all([fromApi<List>(`/reviews?view=${view}`), fromApi<CalendarDay[]>("/calendar")]);
  const now = today();
  const { items, counts } = list!;
  return (
    <Frame path="/inbox" title="결재함" lead="게시일이 가까운 문서부터 보여 줍니다.">
      {counts.working > 0 && <AutoRefresh seconds={5} />}
      <div className="inbox-layout">
        <section aria-label="문서 목록">
          <div className="inbox-top">
            <nav className="inbox-tabs" aria-label="문서 상태">
              {TABS.map(([key, label]) => (
                <Link key={key} href={key === "todo" ? "/inbox" : `/inbox?view=${key}`} aria-current={view === key ? "page" : undefined}>{label} {counts[key]}</Link>
              ))}
            </nav>
          </div>
          {items.some((r) => r.is_sample) && (
            <p className="lead">작성자가 &lsquo;(예시)&rsquo;인 문서는 가상 브랜드로 만든 데모입니다. 직접 승인하거나 반려해 볼 수 있습니다.</p>
          )}
          {items.length ? (
            <ul className="inbox-list">{items.map((r) => <Item key={r.id} review={r} now={now} />)}</ul>
          ) : (
            <p className="approval-panel">{EMPTY[view]} <Link href="/" className="text-link">새 이미지 검사하기</Link></p>
          )}
        </section>
        <aside className="approval-panel" aria-labelledby="days">
          <h2 className="side-title" id="days">게시 전에 살필 날</h2>
          <p className="approval-meta">두 달 안에 오는 날과, 게시일이 앞뒤 3일로 겹치는 문서입니다.</p>
          <ol className="day-list">
            {days!.map((d) => (
              <li key={d.date}>
                <strong>{d.name}</strong>
                <p className="approval-meta">{dayText(d.date)} · {untilText(d.date, now)}</p>
                {d.reviews.map((r) => <Link key={r.id} href={`/reviews/${r.id}`} className="text-link">{r.title}</Link>)}
              </li>
            ))}
          </ol>
        </aside>
      </div>
    </Frame>
  );
}
