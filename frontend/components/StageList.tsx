import { secondsText, type ProgressRow } from "@/lib/progress";

const SPOKEN = { pending: "기다리는 중", running: "진행 중", done: "완료", warn: "일부 실패", error: "실패", skipped: "건너뜀" };

/** 단계별 진행 목록: 기다림(빈 원), 진행 중(도는 고리), 완료(체크), 경고(!), 실패(×), 건너뜀(점선) */
export default function StageList({ rows, live, total }: { rows: ProgressRow[]; live?: Record<string, number>; total?: string }) {
  return (
    <div className="stage-panel">
      <ol className="stage-list">
        {rows.map((r) => {
          const sec = r.seconds ?? (r.status === "running" ? live?.[r.key] : undefined);
          return (
            <li key={r.key} className={`stage is-${r.status}`}>
              <span className="stage-mark" aria-hidden="true" />
              <span className="stage-label">{r.label}<span className="sr-only"> {SPOKEN[r.status]}</span></span>
              <span className="stage-detail">{r.detail}</span>
              <span className="stage-time">{sec != null ? secondsText(sec) : ""}</span>
            </li>
          );
        })}
      </ol>
      {total && <p className="stage-total">{total}</p>}
    </div>
  );
}
