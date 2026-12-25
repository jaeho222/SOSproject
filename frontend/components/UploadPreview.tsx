"use client";
import type { Finding, Review } from "@/lib/api";

// 결재 화면 왼쪽: 검사한 이미지 + 지적 위치를 번호 박스로 표시
// bbox 는 [ymin, xmin, ymax, xmax], 이미지 크기 대비 0~1000 비율 (③ 탐지 프롬프트와 같은 형식)
// 박스 번호 = 세부 검토 결과의 번호. active 인 항목의 박스만 진하게.
const pct = (v: number) => `${Math.min(1000, Math.max(0, v)) / 10}%`;

type Props = { id: string; pages: Review["page_images"]; findings: Finding[]; active: number | null; onSelect: (n: number) => void };

export default function UploadPreview({ id, pages, findings, active, onSelect }: Props) {
  return (
    <div className="preview-pages">
      {pages.map(({ page, width, height }) => (
        <figure key={page} className="preview-page">
          <div className="preview-frame" style={{ aspectRatio: `${width} / ${height}`, width: `min(100%, calc(var(--preview-h, min(68vh, 620px)) * ${width / height}))` }}>
            {/* 결재자만 보는 원본이라 최적화 서버를 거치지 않는다 */}
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={`/api/reviews/${id}/pages/${page}`} alt={`검사한 이미지 ${page + 1}쪽`} />
            {findings.flatMap((f, n) =>
              f.locations
                .filter((l) => l.page === page && l.bbox?.length === 4)
                .map(({ candidate_id, bbox }) => {
                  const [y0, x0, y1, x1] = bbox!;
                  return (
                    <button
                      type="button"
                      key={`${n}-${candidate_id}`}
                      className={`preview-box risk-${f.risk_level}${active === n ? " is-active" : ""}${active !== null && active !== n ? " is-dim" : ""}`}
                      style={{ top: pct(y0), left: pct(x0), height: pct(y1 - y0), width: pct(x1 - x0) }}
                      onClick={() => onSelect(n)}
                    >
                      <span className="preview-box-num" aria-hidden="true">{n + 1}</span>
                      <span className="sr-only">{n + 1}번 검토 항목 위치: {f.title}</span>
                    </button>
                  );
                }),
            )}
          </div>
          {pages.length > 1 && <figcaption>{page + 1}쪽</figcaption>}
        </figure>
      ))}
    </div>
  );
}
