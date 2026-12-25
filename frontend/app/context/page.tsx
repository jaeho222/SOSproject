import type { Metadata } from "next";
import { connection } from "next/server";
import Frame from "@/components/Frame";
import { fromApi, type Context } from "@/lib/api";
import { dayText } from "@/lib/date";

export const metadata: Metadata = { title: "맥락 DB" };

export default async function ContextPage() {
  await connection();
  const db = (await fromApi<Context>("/context"))!;
  const checked = db.cases.filter((c) => c.source_checked).length;
  return (
    <Frame path="/context" title="맥락 DB" lead={`SOS가 근거로 쓰는 항목은 여기 있는 것뿐입니다. 과거 사례 ${db.cases.length}건, 기념일 ${db.calendar.length}일, 표현 ${db.lexicon_total}개가 들어 있습니다.`}>
      <h2 className="section-title">과거 사례</h2>
      <p className="lead">보도된 사실만 짧게 적었습니다. 비난하려는 목록이 아니라 비슷한 표현을 미리 알아보기 위한 자료입니다. {checked}건은 출처 기사와 내용을 맞춰 봤습니다.</p>
      <ul className="approval-panel rows">
        {db.cases.map((c) => (
          <li key={c.id}>
            <p className="sub">{c.date.replaceAll("-", ". ")}<br />{c.issuer}</p>
            <div>
              <h3>{c.title}</h3>
              <p>{c.element}</p>
              <p className="sub">{c.description}</p>
              <p className="sub">
                결과: {c.result} · <a href={c.source} target="_blank" rel="noreferrer" className="text-link">출처 기사 보기<span className="sr-only">: {c.title}</span></a>
                {!c.source_checked && " · 2.0에서 원문을 다시 열어 보지 못했습니다"}
              </p>
            </div>
          </li>
        ))}
      </ul>
      <div className="two-column">
        <section>
          <h2 className="section-title">기념일</h2>
          <p className="lead">게시일이 앞뒤 3일 안에 들면 함께 살핍니다.</p>
          <ul className="approval-panel rows">
            {db.calendar.map((d) => (
              <li key={d.date} style={{ gridTemplateColumns: "92px minmax(0, 1fr)" }}>
                <p className="sub">{dayText(`2000-${d.date}`, false).replace(/ \(.*/, "")}</p>
                <div>
                  <h3>{d.name}</h3>
                  <p>{d.description}</p>
                  <p className="sub">{d.source || "출처가 등록되지 않았습니다"}</p>
                </div>
              </li>
            ))}
          </ul>
        </section>
        <section>
          <h2 className="section-title">표현 사전</h2>
          <p className="lead">비하 표현을 걸러 내려고 모은 목록이라 검수에만 씁니다. 여기에는 분류별 개수만 보여 주고, 표현은 문서에서 걸렸을 때 그 문서에만 보입니다.</p>
          <div className="approval-panel">
            <table className="data-table">
              <thead><tr><th scope="col">분류</th><th scope="col">표현 수</th></tr></thead>
              <tbody>{Object.entries(db.lexicon).map(([k, n]) => <tr key={k}><th scope="row">{k}</th><td>{n}</td></tr>)}</tbody>
            </table>
          </div>
          <p className="lead">{db.examples ? `공개 혐오표현 데이터셋의 문장 ${db.examples.toLocaleString("ko-KR")}개도 참고합니다.` : "공개 혐오표현 데이터셋(KOLD, UnSmile, KoSBi)은 넣지 않은 상태입니다."}</p>
        </section>
      </div>
    </Frame>
  );
}
