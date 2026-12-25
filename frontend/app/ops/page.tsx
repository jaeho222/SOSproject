import type { Metadata } from "next";
import { connection } from "next/server";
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
    ["워커", s.worker],
    ["글자 읽기 (PaddleOCR)", s.ocr],
    ["요소 탐지 (GEMINI_API_KEY)", s.detect],
    ["판결 (ANTHROPIC_API_KEY)", s.judge],
    ["수정안 이미지 (OPENAI_API_KEY)", s.regenerate],
  ];
  return (
    <main className="mx-auto max-w-[1240px] px-4 pt-6">
      <h1 className="text-[26px] font-bold">운영</h1>
      <div className="mt-4 grid items-start gap-6 md:grid-cols-2">
        <section className="sheet p-4" aria-labelledby="cost">
          <h2 id="cost" className="font-bold">오늘 모델 비용</h2>
          <p className="mt-1 text-[26px] font-bold tabular-nums">{usd(ops.spent_today_usd)}</p>
          <progress value={ops.spent_today_usd} max={ops.daily_budget_usd} aria-label="오늘 예산 사용량" className="mt-1 h-3 w-full accent-ink" />
          <p className="mt-1 text-[14px] text-mute">{usd(ops.daily_budget_usd)}에 닿으면 새 호출을 막고, 막힌 단계는 실패로 남겨요.</p>
          <p className="mt-4">
            작업 대기 {ops.jobs.queued ?? 0}, 진행 {ops.jobs.running ?? 0}, 완료 {ops.jobs.done ?? 0}, 실패 {ops.jobs.failed ?? 0}
          </p>
          {Object.keys(ops.incomplete_stages).length > 0 && (
            <p className="mt-1">
              끝까지 못 한 단계: {Object.entries(ops.incomplete_stages).map(([k, n]) => `${STAGE[k as keyof typeof STAGE]} ${n}건`).join(", ")}
            </p>
          )}
        </section>
        <section className="sheet p-4" aria-labelledby="ready">
          <h2 id="ready" className="font-bold">지금 할 수 있는 일</h2>
          <table className="mt-2 w-full">
            <tbody>
              {ready.map(([name, on]) => (
                <tr key={name} className="border-t border-line">
                  <th scope="row" className="py-1.5 text-left font-normal">{name}</th>
                  <td className={`text-right ${on ? "font-bold" : "text-mute"}`}>{on ? "켜짐" : "꺼짐"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      </div>
      <section className="mt-8" aria-labelledby="calls">
        <h2 id="calls" className="text-xl font-bold">단계별 모델 호출</h2>
        {ops.stages.length === 0 ? (
          <p className="sheet mt-3 p-5">아직 호출 기록이 없어요. API 키를 넣고 문서를 검수하면 단계별 비용과 응답 시간이 쌓여요.</p>
        ) : (
          <div className="sheet mt-3 overflow-x-auto" tabIndex={0} role="region" aria-labelledby="calls">
            <table className="w-full min-w-[52rem] text-right tabular-nums">
              <thead className="bg-form">
                <tr>
                  {["단계", "모델", "호출", "실패", "입력 토큰", "출력 토큰", "중앙값", "95%", "비용"].map((h) => (
                    <th key={h} scope="col" className="px-3 py-2 [&:nth-child(-n+2)]:text-left">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {ops.stages.map((x) => (
                  <tr key={x.stage + x.model} className="border-t border-line [&>td]:px-3">
                    <th scope="row" className="px-3 py-2 text-left">{CALL[x.stage] ?? x.stage}</th>
                    <td className="text-left">{x.model}</td>
                    <td>{num(x.calls)}</td>
                    <td>{num(x.failures)}</td>
                    <td>{num(x.input_tokens)}</td>
                    <td>{num(x.output_tokens)}</td>
                    <td>{num(x.p50_ms)}ms</td>
                    <td>{num(x.p95_ms)}ms</td>
                    <td>{usd(x.cost_usd)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </main>
  );
}
