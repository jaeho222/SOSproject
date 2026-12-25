import type { Row } from "@/lib/api";
import { STATUS, countText } from "@/lib/labels";

const STAMP: Partial<Record<Row["status"], string>> = { approved: "승인", rejected: "반려", revision_requested: "수정 요청" };

export function Stamp({ status }: { status: Row["status"] }) {
  const word = STAMP[status];
  // "수정 요청"은 도장 안에서 두 줄로 쓴다
  return word ? <span className="stamp">{word.split(" ").map((w) => <span key={w} className="block">{w} </span>)}</span> : null;
}

/** 결재란. 올린 사람, SOS의 검수, 사람의 결정을 한 칸씩 보여 준다. */
export default function SignBox({ review, reviewer, link }: { review: Row; reviewer?: string; link?: boolean }) {
  const found = countText(review.findings);
  return (
    <table className="sheet w-full max-w-[25rem] table-fixed text-center text-[13px]">
      <caption className="sr-only">결재란</caption>
      <thead>
        <tr className="bg-form">
          {["올림", "검수", "결재"].map((h) => (
            <th key={h} scope="col" className="border border-line py-1 font-semibold">
              {h}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        <tr className="h-[84px]">
          <td className="border border-line px-1.5">{review.requester}</td>
          <td className="border border-line px-1.5">
            {review.overall ? (
              <span className={found ? "font-bold text-pen" : ""}>{found || review.overall}</span>
            ) : (
              STATUS[review.status]
            )}
          </td>
          <td className="border border-line px-1.5">
            {STAMP[review.status] ? (
              <>
                <Stamp status={review.status} />
                {reviewer && <span className="mt-0.5 block">{reviewer}</span>}
              </>
            ) : link && review.status === "pending" ? (
              <a href="#decision" className="font-bold text-stamp underline underline-offset-4">
                결재하기
              </a>
            ) : (
              <span className="text-mute">{review.status === "pending" ? "대기" : "아직"}</span>
            )}
          </td>
        </tr>
      </tbody>
    </table>
  );
}
