import Link from "next/link";
import type { Row } from "@/lib/api";
import { dayText, untilText } from "@/lib/date";
import { STAGE, STATUS, countText, verified } from "@/lib/labels";
import { Stamp } from "./SignBox";

function Result({ review }: { review: Row }) {
  if (review.status === "analyzing") return <>{review.running_stage ? `${STAGE[review.running_stage]} 단계를 하고 있어요` : "곧 끝나요"}</>;
  if (review.status === "failed") return <>파일을 읽지 못했어요</>;
  if (!review.findings.length) return <>{review.overall}</>;
  return (
    <>
      <b className="text-pen">{countText(review.findings)}</b>
      <ul className="mt-0.5 text-[14px]">
        {review.findings.slice(0, 2).map((f) => (
          <li key={f.id}>
            {f.title}
            {!verified(f) && " (근거 없음)"}
          </li>
        ))}
        {review.findings.length > 2 && <li className="text-mute">그 밖에 {review.findings.length - 2}건</li>}
      </ul>
    </>
  );
}

export default function ReviewTable({ items, now }: { items: Row[]; now: string }) {
  return (
    <ul className="sheet divide-y divide-line">
      {items.map((r) => (
        <li key={r.id} className="relative grid grid-cols-[72px_1fr] gap-x-4 gap-y-2 p-3 hover:bg-form md:grid-cols-[72px_minmax(0,1.1fr)_minmax(0,1.5fr)_11rem_5.5rem] md:items-start">
          <div className="row-span-3 h-[92px] w-[72px] overflow-hidden border border-line bg-form md:row-span-1">
            {r.pages > 0 && (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={`/api/reviews/${r.id}/pages/0?size=thumb`} alt="" className="h-full w-full object-cover object-top" />
            )}
          </div>
          <div className="min-w-0">
            <Link href={`/reviews/${r.id}`} className="font-bold underline-offset-4 after:absolute after:inset-0 hover:underline">
              {r.title}
            </Link>
            <p className="text-[13px] text-mute">
              문서 {r.no}번{r.revision > 1 && `, ${r.revision}차 제출`}
              <br />
              {r.requester}
            </p>
          </div>
          <div className="min-w-0">
            <Result review={r} />
          </div>
          <div className="text-[14px]">
            {r.post_date ? (
              <>
                {dayText(r.post_date)}
                <br />
                <span className="text-mute">
                  {untilText(r.post_date, now)}
                  {r.channel && `, ${r.channel}`}
                </span>
              </>
            ) : (
              <span className="text-mute">게시일 미정</span>
            )}
          </div>
          <div className="col-start-2 md:col-start-auto md:text-center">
            <Stamp status={r.status} />
            {["pending", "analyzing", "failed"].includes(r.status) && <span className="text-[14px]">{STATUS[r.status]}</span>}
          </div>
        </li>
      ))}
    </ul>
  );
}
