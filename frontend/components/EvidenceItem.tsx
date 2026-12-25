import type { Evidence } from "@/lib/api";
import { KIND, matchedFrom } from "@/lib/labels";

function SourceText({ source }: { source: string }) {
  if (!source) return <>출처가 등록되지 않았습니다.</>;
  if (!/^https?:\/\//.test(source)) return <>출처: {source}</>;
  return (
    <a href={source} target="_blank" rel="noreferrer" className="text-link">
      출처 기사 보기 ({new URL(source).hostname.replace(/^(www|m|mobile)\./, "")})
    </a>
  );
}

export default function EvidenceItem({ evidence: e }: { evidence: Evidence }) {
  return (
    <div className="evidence-item">
      <p className="evidence-title">
        <span className="evidence-kind">{KIND[e.kind]}</span> {e.title}
        {e.kind === "case" && e.date && <span className="evidence-kind"> ({e.date.slice(0, 4)})</span>}
      </p>
      <p>{e.text}</p>
      {e.result && <p>결과: {e.result}</p>}
      {e.ambiguous && <p>평범한 뜻으로도 쓰이는 말이라 맥락을 봐야 합니다.</p>}
      <p className="approval-meta">{matchedFrom(e.matched_from)}에서 찾음 · <SourceText source={e.source} /></p>
    </div>
  );
}
