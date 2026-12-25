import type { Metadata } from "next";
import { connection } from "next/server";
import { fromApi, type Context } from "@/lib/api";
import { dayText } from "@/lib/date";

export const metadata: Metadata = { title: "맥락 DB" };

export default async function ContextPage() {
  await connection();
  const db = (await fromApi<Context>("/context"))!;
  const checked = db.cases.filter((c) => c.source_checked).length;
  return (
    <main className="mx-auto max-w-[1240px] px-4 pt-6">
      <h1 className="text-[26px] font-bold">맥락 DB</h1>
      <p className="mt-1 max-w-[46rem]">
        SOS가 근거로 쓸 수 있는 것은 여기 있는 항목뿐이에요. 과거 사례 {db.cases.length}건, 기념일 {db.calendar.length}일, 표현 {db.lexicon_total}개가 들어 있어요.
      </p>

      <section aria-labelledby="cases" className="mt-7">
        <h2 id="cases" className="text-xl font-bold">
          과거 사례
        </h2>
        <p className="mt-1 max-w-[46rem] text-mute">
          보도된 사실만 짧게 적었어요. 비난하려는 목록이 아니라 비슷한 표현을 미리 알아보기 위한 자료예요. {checked}건은 출처 기사를 열어 내용을 맞춰 봤어요.
        </p>
        <ul className="sheet mt-3 divide-y divide-line">
          {db.cases.map((c) => (
            <li key={c.id} className="grid gap-x-6 gap-y-1 p-4 md:grid-cols-[9rem_1fr_15rem]">
              <p className="text-[14px] text-mute">
                {c.date.replaceAll("-", ". ")}
                <br />
                {c.issuer}
              </p>
              <div>
                <h3 className="font-bold">{c.title}</h3>
                <p className="mt-0.5">{c.element}</p>
                <p className="mt-1 text-[14px] text-mute">{c.description}</p>
              </div>
              <div className="text-[14px]">
                <p>결과: {c.result}</p>
                <a href={c.source} target="_blank" rel="noreferrer" className="underline underline-offset-4">
                  출처 기사 보기<span className="sr-only">: {c.title}</span>
                </a>
                {!c.source_checked && <p className="text-mute">2.0에서 원문을 다시 열어 보지 못했어요</p>}
              </div>
            </li>
          ))}
        </ul>
      </section>

      <div className="mt-8 grid items-start gap-8 lg:grid-cols-2">
        <section aria-labelledby="calendar">
          <h2 id="calendar" className="text-xl font-bold">
            기념일
          </h2>
          <p className="mt-1 text-mute">게시일이 앞뒤 3일 안에 들면 함께 살펴요.</p>
          <ul className="sheet mt-3 divide-y divide-line">
            {db.calendar.map((d) => (
              <li key={d.date} className="grid grid-cols-[5.5rem_1fr] gap-x-3 p-3">
                <span className="font-semibold">{dayText(`2000-${d.date}`, false).replace(/ \(.*/, "")}</span>
                <div>
                  <b>{d.name}</b>
                  <p className="text-[14px]">{d.description}</p>
                  <p className="text-[13px] text-mute">{d.source || "출처가 등록되지 않았어요"}</p>
                </div>
              </li>
            ))}
          </ul>
        </section>
        <section aria-labelledby="lexicon">
          <h2 id="lexicon" className="text-xl font-bold">
            표현 사전
          </h2>
          <p className="mt-1 text-mute">
            비하 표현을 걸러 내려고 모은 목록이라 검수에만 써요. 여기에는 분류별 개수만 보여 주고, 표현은 문서에서 걸렸을 때 그 문서에만 보여요.
          </p>
          <table className="sheet mt-3 w-full">
            <thead className="bg-form text-left">
              <tr>
                <th scope="col" className="px-3 py-2">분류</th>
                <th scope="col" className="px-3 py-2 text-right">표현 수</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(db.lexicon).map(([k, n]) => (
                <tr key={k} className="border-t border-line">
                  <th scope="row" className="px-3 py-2 text-left font-normal">{k}</th>
                  <td className="px-3 py-2 text-right tabular-nums">{n}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-2 text-[14px] text-mute">
            {db.examples ? `공개 혐오표현 데이터셋의 문장 ${db.examples.toLocaleString("ko-KR")}개도 참고해요.` : "공개 혐오표현 데이터셋(KOLD, UnSmile, KoSBi)은 넣지 않은 상태예요."}
          </p>
        </section>
      </div>
    </main>
  );
}
