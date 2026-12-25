import type { Evidence } from "@/lib/api";
import { KIND, matchedFrom } from "@/lib/labels";

function SourceText({ source }: { source: string }) {
  if (!source) return <>출처가 등록되지 않았어요</>;
  if (!/^https?:\/\//.test(source)) return <>출처: {source}</>;
  return (
    <a href={source} target="_blank" rel="noreferrer" className="underline underline-offset-4">
      출처 기사 보기 ({new URL(source).hostname.replace(/^(www|m|mobile)\./, "")})
    </a>
  );
}

export default function EvidenceItem({ evidence: e }: { evidence: Evidence }) {
  return (
    <div className="border-l-2 border-line pl-3">
      <p>
        <span className="text-[13px] text-mute">{KIND[e.kind]}</span> <b>{e.title}</b>
        {e.kind === "case" && e.date && <span className="text-[13px] text-mute"> {e.date.slice(0, 4)}년</span>}
      </p>
      <p className="text-[14px]">{e.text}</p>
      {e.result && <p className="text-[14px]">결과: {e.result}</p>}
      {e.ambiguous && <p className="text-[14px]">평범한 뜻으로도 쓰이는 말이라 맥락을 봐야 해요.</p>}
      <p className="mt-0.5 text-[13px] text-mute">
        {matchedFrom(e.matched_from)}에서 걸림. <SourceText source={e.source} />
      </p>
    </div>
  );
}
