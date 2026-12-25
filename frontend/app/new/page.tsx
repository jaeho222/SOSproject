import type { Metadata } from "next";
import { connection } from "next/server";
import Frame from "@/components/Frame";
import UploadForm from "@/components/UploadForm";
import { fromApi, type Review } from "@/lib/api";

export const metadata: Metadata = { title: "게시 정보와 함께 올리기" };

export default async function NewPage({ searchParams }: { searchParams: Promise<{ from?: string }> }) {
  await connection();
  const { from } = await searchParams;
  const before = from ? await fromApi<Review>(`/reviews/${encodeURIComponent(from)}`) : null;
  const asked = before?.events.findLast((e) => e.action === "revision_requested");
  return (
    <Frame path="/new" title={before ? "고친 파일 올리기" : "게시 정보와 함께 올리기"} lead="게시일과 문구까지 넣으면 기념일과 겹치는 위험도 함께 봅니다.">
      {asked && (
        <div className="approval-panel">
          <p className="approval-eyebrow">{asked.actor}의 수정 요청</p>
          <p className="approval-summary" style={{ margin: "6px 0 0" }}>{asked.comment}</p>
        </div>
      )}
      <UploadForm from={before} />
    </Frame>
  );
}
