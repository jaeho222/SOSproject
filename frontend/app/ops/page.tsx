import type { Metadata } from "next";
import { connection } from "next/server";
import Frame from "@/components/Frame";
import { fromApi, type Ops } from "@/lib/api";
import { STAGE } from "@/lib/labels";

export const metadata: Metadata = { title: "운영" };

const CALL: Record<string, string> = { detect: "요소 탐지", zoom: "확대 재확인", judge: "판결", regenerate: "수정안 이미지" };
const usd = (n: number) => `$${n.toFixed(3)}`;
const num = (n: number) => n.toLocaleString("ko-KR");

export default async function OpsPage() {
  await connection();
  const ops = (await fromApi<Ops>("/ops"))!;
  const s = ops.status;
  const ready: [string, boolean][] = [
    ["분석 서버(워커)", s.worker],
    ["글자 읽기 (PaddleOCR)", s.ocr],
    ["요소 탐지 (GEMINI_API_KEY)", s.detect],
    ["판결 (ANTHROPIC_API_KEY)", s.judge],
    ["수정안 이미지 (OPENAI_API_KEY)", s.regenerate],
  ];
  return (
    <Frame path="/ops" title="운영" lead="모델 비용과 지금 켜져 있는 기능입니다.">
      <div className="two-column">
        <section className="approval-panel">
          <h2 className="side-title">오늘 모델 비용</h2>
          <p className="big-number">{usd(ops.spent_today_usd)}</p>
          <progress className="budget" value={ops.spent_today_usd} max={ops.daily_budget_usd} aria-label="오늘 예산 사용량" />
          <p className="approval-meta">{usd(ops.daily_budget_usd)}에 닿으면 새 호출을 막고, 막힌 단계는 실패로 남깁니다.</p>
          <p>작업 대기 {ops.jobs.queued ?? 0} · 진행 {ops.jobs.running ?? 0} · 완료 {ops.jobs.done ?? 0} · 실패 {ops.jobs.failed ?? 0}</p>
          {Object.keys(ops.incomplete_stages).length > 0 && (
            <p className="approval-meta">끝까지 못 한 단계: {Object.entries(ops.incomplete_stages).map(([k, n]) => `${STAGE[k as keyof typeof STAGE]} ${n}건`).join(", ")}</p>
          )}
        </section>
        <section className="approval-panel">
          <h2 className="side-title">지금 할 수 있는 일</h2>
          <table className="data-table">
            <tbody>{ready.map(([name, on]) => <tr key={name}><th scope="row">{name}</th><td>{on ? "켜짐" : "꺼짐"}</td></tr>)}</tbody>
          </table>
        </section>
      </div>
      <h2 className="section-title" id="calls">단계별 모델 호출</h2>
      {ops.stages.length === 0 ? (
        <p className="approval-panel">아직 호출 기록이 없습니다. API 키를 넣고 이미지를 검사하면 단계별 비용과 응답 시간이 쌓입니다.</p>
      ) : (
        <div className="approval-panel table-scroll" tabIndex={0} role="region" aria-labelledby="calls">
          <table className="data-table" style={{ minWidth: 820 }}>
            <thead><tr>{["단계", "모델", "호출", "실패", "입력 토큰", "출력 토큰", "중앙값", "95%", "비용"].map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
            <tbody>
              {ops.stages.map((x) => (
                <tr key={x.stage + x.model}>
                  <th scope="row">{CALL[x.stage] ?? x.stage}</th>
                  <td>{x.model}</td><td>{num(x.calls)}</td><td>{num(x.failures)}</td><td>{num(x.input_tokens)}</td><td>{num(x.output_tokens)}</td>
                  <td>{num(x.p50_ms)}ms</td><td>{num(x.p95_ms)}ms</td><td>{usd(x.cost_usd)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Frame>
  );
}
