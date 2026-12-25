"use client";
import type { Finding, Review } from "@/lib/api";
import { verified } from "@/lib/labels";

const pct = (v: number) => `${Math.min(1000, Math.max(0, v)) / 10}%`;

/** 문서 그림 위에 지적 위치를 빨간 펜처럼 표시한다. bbox는 [위, 왼쪽, 아래, 오른쪽], 0~1000 비율. */
export default function DocumentView({
  id,
  pages,
  findings,
  active,
  onPick,
}: {
  id: string;
  pages: Review["page_images"];
  findings: Finding[];
  active?: number | null;
  onPick?: (index: number) => void;
}) {
  return (
    <div className="space-y-5">
      {pages.map(({ page, width, height }) => (
        <figure key={page}>
          <div className="relative border border-line" style={{ aspectRatio: `${width} / ${height}` }}>
            {/* 결재자만 보는 원본이라 최적화 서버를 거치지 않는다 */}
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={`/api/reviews/${id}/pages/${page}`} alt={`검수한 문서 ${page + 1}쪽`} width={width} height={height} className="h-full w-full" />
            {findings.flatMap((f, i) =>
              f.locations
                .filter((l) => l.page === page && l.bbox)
                .map((l) => {
                  const [y0, x0, y1, x1] = l.bbox!;
                  return (
                    <button
                      key={`${i}-${l.candidate_id}`}
                      type="button"
                      className="mark"
                      data-verified={verified(f)}
                      data-active={active === i}
                      style={{ top: pct(y0), left: pct(x0), height: pct(y1 - y0), width: pct(x1 - x0) }}
                      onClick={() => onPick?.(i)}
                    >
                      <span className="sr-only">{`${i + 1}번 지적 위치: ${f.title}`}</span>
                      <span aria-hidden="true" className="mark-no" data-above={x0 < 75}>
                        {i + 1}
                      </span>
                    </button>
                  );
                }),
            )}
          </div>
          {pages.length > 1 && (
            <figcaption className="mt-1 text-[13px] text-mute">
              {page + 1} / {pages.length}쪽
            </figcaption>
          )}
        </figure>
      ))}
    </div>
  );
}
